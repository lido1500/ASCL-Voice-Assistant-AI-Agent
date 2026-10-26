/* =============================================================================
 * voice.js — ASCL kiosk chat-voice module (v3.2)
 *
 * What this does:
 *   1. Tap composer mic → start recording
 *   2. Show recording bar with live waveform + elapsed timer
 *   3. Tap ✓ to encode WAV (16 kHz mono PCM) and POST to /v1/voice
 *   4. Render a voice bubble in the chat with playback controls
 *   5. Render bot reply bubble + auto-play TTS audio if returned
 *
 *   Tap ✕ to discard the recording without sending.
 *
 * Public surface (window.ASCLVoice):
 *   - startRecording()       : begin capture
 *   - stopAndSend()          : encode + upload + render
 *   - cancelRecording()      : drop the buffer, return to idle
 *   - isRecording()          : bool
 *
 * Architecture decisions:
 *   - Uses Web Audio API + ScriptProcessorNode for cross-browser support
 *     (works on all modern Chromium/Firefox without Worklet boilerplate).
 *   - Resamples capture rate (typically 48kHz) → 16kHz mono on the fly.
 *     Whisper expects 16kHz, and 16kHz keeps uploads small (~32 KB/s).
 *   - WAV encoding is done in-browser as PCM16; no external codec needed.
 *   - Maximum recording duration: 30 seconds. Hard ceiling, auto-stops.
 *   - Minimum duration to send: 600 ms. Below that, sending is blocked.
 *   - Audio context is created lazily on the first user gesture
 *     (browser autoplay policy compliance).
 * ============================================================================= */

(function () {
  'use strict';

  const TARGET_SR = 16000;
  const MAX_DURATION_MS = 30_000;
  const MIN_DURATION_MS = 600;

  const els = {};
  let audioCtx = null;
  let mediaStream = null;
  let sourceNode = null;
  let processor = null;
  let captureSr = 48000;
  let buffers = [];
  let recording = false;
  let startTs = 0;
  let timerInterval = null;
  let recBars = null;

  function $(id) { return document.getElementById(id); }

  let peakSinceLastPaint = 0;

  function bindDom() {
    els.composerMic     = $('composer-mic');
    els.recBar          = $('composer-recording');
    els.recTimer        = $('rec-timer');
    els.recWaveform     = $('rec-waveform');
    els.recCancel       = $('rec-cancel');
    els.recSend         = $('rec-send');
    els.composerInput   = $('composer-input');
    els.composerSend    = $('composer-send');
    els.toast           = $('voice-toast');
    els.conversation    = $('conversation');
    els.micCta          = $('mic-cta');
    if (els.recWaveform) {
      recBars = els.recWaveform.querySelectorAll('.bar');
    }

    // Inject a peak-level meter beside the timer if it's not already there.
    // We do this defensively so the polish bundle works without touching
    // index.html.
    if (els.recTimer && !$('rec-level')) {
      const lvl = document.createElement('span');
      lvl.id = 'rec-level';
      lvl.className = 'rec-level';
      lvl.textContent = '-∞ dB';
      lvl.style.cssText = (
        'font-family: var(--font-mono, monospace);' +
        'font-size: 11px;' +
        'color: var(--text-2, #94a3b8);' +
        'min-width: 56px;' +
        'flex-shrink: 0;' +
        'font-variant-numeric: tabular-nums;' +
        'opacity: 0.85;'
      );
      // Insert after the timer
      els.recTimer.parentNode.insertBefore(lvl, els.recTimer.nextSibling);
      els.recLevel = lvl;
    } else {
      els.recLevel = $('rec-level');
    }
  }

  // ===========================================================================
  // 1. CAPABILITY CHECKS
  // ===========================================================================
  function isSecureContext() {
    return window.isSecureContext || location.hostname === 'localhost'
      || location.hostname === '127.0.0.1' || location.hostname.endsWith('.localhost');
  }
  function hasGetUserMedia() {
    return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
  }

  // ===========================================================================
  // 2. TOAST
  // ===========================================================================
  function showToast(msg, ms) {
    ms = ms || 4000;
    if (!els.toast) return;
    els.toast.textContent = msg;
    els.toast.classList.add('is-visible');
    clearTimeout(els.toast._t);
    els.toast._t = setTimeout(function () {
      els.toast.classList.remove('is-visible');
    }, ms);
  }
  function tr(key) {
    return (window.ASCL && window.ASCL.tr) ? window.ASCL.tr(key) : key;
  }

  // ===========================================================================
  // 3. AUDIO GRAPH — start, stop, drain
  // ===========================================================================
  async function startAudio() {
    if (!isSecureContext()) {
      showToast(tr('voice.unsupported'), 6000);
      return false;
    }
    if (!hasGetUserMedia()) {
      showToast(tr('voice.no_mic'));
      return false;
    }
    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
        video: false,
      });
    } catch (err) {
      const name = err && err.name;
      if (name === 'NotAllowedError' || name === 'SecurityError') {
        showToast(tr('voice.permission_denied'), 6000);
      } else if (name === 'NotFoundError' || name === 'OverconstrainedError') {
        showToast(tr('voice.no_mic'));
      } else {
        showToast((err && err.message) || 'Microphone error');
      }
      return false;
    }

    const Ctx = window.AudioContext || window.webkitAudioContext;
    audioCtx = new Ctx();
    captureSr = audioCtx.sampleRate;
    sourceNode = audioCtx.createMediaStreamSource(mediaStream);
    processor = audioCtx.createScriptProcessor(4096, 1, 1);
    buffers = [];

    processor.onaudioprocess = function (e) {
      if (!recording) return;
      const ch = e.inputBuffer.getChannelData(0);
      const buf = new Float32Array(ch.length);
      buf.set(ch);
      buffers.push(buf);

      // RMS for live waveform
      let sum = 0;
      let peak = 0;
      for (let i = 0; i < ch.length; i++) {
        const v = ch[i];
        sum += v * v;
        const a = v < 0 ? -v : v;
        if (a > peak) peak = a;
      }
      const rms = Math.sqrt(sum / ch.length);
      drawLiveWaveform(rms);

      // Track peak across paints for the dB meter
      if (peak > peakSinceLastPaint) peakSinceLastPaint = peak;

      // Hard ceiling on duration
      if (Date.now() - startTs > MAX_DURATION_MS) {
        stopAndSend();
      }
    };

    sourceNode.connect(processor);
    processor.connect(audioCtx.destination);
    return true;
  }

  function stopAudioGraph() {
    if (processor) { try { processor.disconnect(); } catch (e) {} processor = null; }
    if (sourceNode) { try { sourceNode.disconnect(); } catch (e) {} sourceNode = null; }
    if (mediaStream) {
      mediaStream.getTracks().forEach(function (t) { try { t.stop(); } catch (e) {} });
      mediaStream = null;
    }
    if (audioCtx) {
      try { audioCtx.close(); } catch (e) {}
      audioCtx = null;
    }
  }

  // ===========================================================================
  // 4. UI STATE
  // ===========================================================================
  function enterRecordingUI() {
    document.body.classList.add('is-recording');
    if (els.composerMic) els.composerMic.classList.add('is-armed');
    if (els.micCta) els.micCta.classList.add('is-recording');
    startTs = Date.now();
    updateTimer();
    timerInterval = setInterval(updateTimer, 100);
  }
  function exitRecordingUI() {
    document.body.classList.remove('is-recording');
    if (els.composerMic) els.composerMic.classList.remove('is-armed');
    if (els.micCta) els.micCta.classList.remove('is-recording');
    clearInterval(timerInterval);
    timerInterval = null;
    if (recBars) recBars.forEach(function (b) { b.style.height = '4px'; });
    if (els.recLevel) {
      els.recLevel.textContent = '-∞ dB';
      els.recLevel.style.color = 'var(--text-3, #64748b)';
    }
    peakSinceLastPaint = 0;
  }
  function updateTimer() {
    if (!els.recTimer) return;
    const ms = Date.now() - startTs;
    const s = Math.floor(ms / 1000);
    const m = Math.floor(s / 60);
    els.recTimer.textContent = m + ':' + String(s % 60).padStart(2, '0');

    // Paint the dB meter and reset the running peak
    if (els.recLevel) {
      const peak = peakSinceLastPaint;
      peakSinceLastPaint = 0;
      let txt, color;
      if (peak < 0.0005) {
        // Effectively silent — the most likely failure mode for this kiosk
        txt = '-∞ dB';
        color = '#ef4444';   // red — "your mic isn't working"
      } else {
        const db = 20 * Math.log10(peak);
        txt = (db >= 0 ? '0' : Math.round(db)) + ' dB';
        if (db < -50)      color = '#ef4444';      // very quiet → red
        else if (db < -30) color = '#f59e0b';      // quiet → amber
        else               color = 'var(--accent, #2dd4bf)';  // good → teal
      }
      els.recLevel.textContent = txt;
      els.recLevel.style.color = color;
    }
  }
  function drawLiveWaveform(rms) {
    if (!recBars) return;
    const peak = Math.min(1, rms * 8);
    recBars.forEach(function (bar, i) {
      const phase = (Date.now() / 60 + i * 0.5) % (2 * Math.PI);
      const noise = 0.3 + 0.7 * Math.abs(Math.sin(phase));
      const h = Math.max(4, Math.round(peak * 26 * noise));
      bar.style.height = h + 'px';
    });
  }

  // ===========================================================================
  // 5. WAV ENCODING (browser-side, PCM16 16kHz mono)
  // ===========================================================================
  function flattenBuffers(chunks) {
    let total = 0;
    for (const c of chunks) total += c.length;
    const out = new Float32Array(total);
    let off = 0;
    for (const c of chunks) { out.set(c, off); off += c.length; }
    return out;
  }
  function resampleTo16k(src, srcSr) {
    if (srcSr === TARGET_SR) return src;
    const ratio = srcSr / TARGET_SR;
    const outLen = Math.floor(src.length / ratio);
    const out = new Float32Array(outLen);
    for (let i = 0; i < outLen; i++) {
      const srcIdx = i * ratio;
      const i0 = Math.floor(srcIdx);
      const i1 = Math.min(i0 + 1, src.length - 1);
      const frac = srcIdx - i0;
      out[i] = src[i0] * (1 - frac) + src[i1] * frac;
    }
    return out;
  }
  function encodeWav(samples, sr) {
    const numSamples = samples.length;
    const buffer = new ArrayBuffer(44 + numSamples * 2);
    const view = new DataView(buffer);
    function wstr(off, str) {
      for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i));
    }
    wstr(0, 'RIFF');
    view.setUint32(4, 36 + numSamples * 2, true);
    wstr(8, 'WAVE');
    wstr(12, 'fmt ');
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sr, true);
    view.setUint32(28, sr * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    wstr(36, 'data');
    view.setUint32(40, numSamples * 2, true);
    let off = 44;
    for (let i = 0; i < numSamples; i++) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(off, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
      off += 2;
    }
    return new Blob([view], { type: 'audio/wav' });
  }

  // ===========================================================================
  // 6. PUBLIC ENTRY POINTS
  // ===========================================================================
  async function startRecording() {
    if (recording) return;
    const ok = await startAudio();
    if (!ok) return;
    recording = true;
    buffers = [];
    enterRecordingUI();
  }

  function cancelRecording() {
    if (!recording) return;
    recording = false;
    buffers = [];
    stopAudioGraph();
    exitRecordingUI();
  }

  async function stopAndSend() {
    if (!recording) return;
    recording = false;
    const elapsed = Date.now() - startTs;
    const sr = captureSr;
    stopAudioGraph();
    exitRecordingUI();

    if (elapsed < MIN_DURATION_MS || buffers.length === 0) {
      showToast(tr('voice.too_short'));
      return;
    }

    const flat = flattenBuffers(buffers);
    const resampled = resampleTo16k(flat, sr);
    const wavBlob = encodeWav(resampled, TARGET_SR);
    const durationS = resampled.length / TARGET_SR;
    buffers = [];

    const userBlobUrl = URL.createObjectURL(wavBlob);
    if (window.ASCL && window.ASCL.openConversation) window.ASCL.openConversation();
    const userMsgEl = renderVoiceBubble({
      role: 'user',
      audioUrl: userBlobUrl,
      durationS: durationS,
      transcript: null,
      placeholder: true,
    });

    try {
      const res = await uploadVoice(wavBlob);
      // If the server returned a silent / empty response (no transcript, no
      // reply), don't render an empty "Unknown" bubble — instead show a
      // friendly toast and update the user's bubble caption to indicate
      // the recording was silent. This usually means the browser captured
      // dead audio (microphone contention or wrong device).
      const transcript = (res.transcript || '').trim();
      const reply = (res.reply || '').trim();
      const decision = (res.decision_path || '').toLowerCase();

      if (!transcript && !reply) {
        // Empty response — silence/garbage on the wire
        showToast(tr('voice.not_heard'), 5000);
        if (userMsgEl) {
          const cap = userMsgEl.querySelector('.voice-transcript-caption');
          if (cap) {
            cap.textContent = tr('voice.silent_recording');
            cap.style.color = 'var(--warn, #f59e0b)';
          }
        }
        // Don't render a bot reply bubble at all
        return;
      }

      updateVoiceBubbleTranscript(userMsgEl, transcript);

      // If transcript exists but reply is empty, the LLM/verifier returned
      // nothing to say — render a minimal status bubble rather than an
      // empty one with confusing badges.
      if (!reply) {
        showToast(tr('voice.no_reply'), 4000);
        return;
      }

      renderBotReply(res);
    } catch (err) {
      console.error('voice upload failed:', err);
      showToast(tr('voice.upload_failed'));
      if (userMsgEl && userMsgEl.parentNode) userMsgEl.parentNode.removeChild(userMsgEl);
    }
  }

  function isRecording() { return recording; }

  // ===========================================================================
  // 7. UPLOAD
  // ===========================================================================
  async function uploadVoice(wavBlob) {
    const sid = (window.ASCL && window.ASCL.state && window.ASCL.state.sessionId) || '';
    const lang = (window.ASCL && window.ASCL.state && window.ASCL.state.pref && window.ASCL.state.pref.lang) || 'auto';
    const form = new FormData();
    form.append('audio', wavBlob, 'message.wav');
    form.append('language', lang);
    form.append('session_id', sid);

    // 60-second hard timeout. If the agent is dead or Whisper cold-starts
    // for too long, abort and let the catch handler clean up the
    // placeholder bubble instead of leaving it hanging forever.
    const ctrl = new AbortController();
    const timeoutId = setTimeout(function () {
      try { ctrl.abort(); } catch (e) {}
    }, 60000);

    try {
      const r = await fetch('/v1/voice', {
        method: 'POST',
        body: form,
        signal: ctrl.signal,
      });
      if (!r.ok) {
        let detail = '';
        try { detail = (await r.json()).detail || ''; } catch (e) {}
        throw new Error('HTTP ' + r.status + ' ' + detail);
      }
      return await r.json();
    } catch (err) {
      if (err && err.name === 'AbortError') {
        throw new Error('TIMEOUT: the assistant did not respond within 60 seconds.');
      }
      throw err;
    } finally {
      clearTimeout(timeoutId);
    }
  }

  // ===========================================================================
  // 8. CHAT BUBBLE RENDERING
  // ===========================================================================
  function renderVoiceBubble(opts) {
    const role = opts.role;
    const audioUrl = opts.audioUrl;
    const durationS = opts.durationS;
    const transcript = opts.transcript;
    const placeholder = opts.placeholder;
    const conversation = els.conversation;
    if (!conversation) return null;

    const div = document.createElement('div');
    div.className = 'msg is-' + role;
    const youLabel = tr('msg.you');
    const dir = (window.ASCL && window.ASCL.state && window.ASCL.state.pref.lang === 'ar') ? 'rtl' : 'ltr';

    const totalBars = 24;
    let barsHtml = '';
    for (let i = 0; i < totalBars; i++) {
      const h = 6 + Math.round(10 * Math.abs(Math.sin(i * 0.6)) + 4 * Math.abs(Math.cos(i * 0.3)));
      barsHtml += '<div class="bar" style="height:' + Math.min(h, 22) + 'px"></div>';
    }

    const captionHtml = transcript
      ? '<div class="voice-transcript-caption" dir="' + dir + '">' + escapeHtml(transcript) + '</div>'
      : (placeholder ? '<div class="voice-transcript-caption">' + tr('voice.processing') + '</div>' : '');

    div.innerHTML =
      '<div class="msg-avatar">' + (role === 'user' ? youLabel.slice(0, 3) : '') + '</div>' +
      '<div class="msg-content">' +
        '<div class="msg-voice" data-role="' + role + '">' +
          '<button class="voice-play-btn" type="button" aria-label="Play">' +
            '<svg viewBox="0 0 24 24" fill="currentColor"><polygon points="6 4 20 12 6 20 6 4"/></svg>' +
          '</button>' +
          '<div class="voice-bars">' + barsHtml + '</div>' +
          '<div class="voice-meta">' +
            '<span class="voice-duration">' + formatDuration(durationS) + '</span>' +
          '</div>' +
          '<audio class="voice-audio" preload="metadata" src="' + audioUrl + '"></audio>' +
        '</div>' +
        captionHtml +
      '</div>';

    conversation.appendChild(div);
    div.scrollIntoView({ behavior: 'smooth', block: 'end' });

    wireBubblePlayback(div);

    if (window.ASCL && window.ASCL.state && Array.isArray(window.ASCL.state.history)) {
      window.ASCL.state.history.push({
        role: role,
        text: transcript || (role === 'user' ? '[voice message]' : ''),
        lang: dir === 'rtl' ? 'ar' : 'en',
        ts: Date.now(),
        kind: 'voice',
        durationS: durationS,
      });
    }
    return div;
  }

  function updateVoiceBubbleTranscript(msgEl, transcript) {
    if (!msgEl) return;
    const cap = msgEl.querySelector('.voice-transcript-caption');
    if (cap) cap.textContent = transcript || '';
    if (window.ASCL && window.ASCL.state && window.ASCL.state.history) {
      const h = window.ASCL.state.history;
      for (let i = h.length - 1; i >= 0; i--) {
        if (h[i].kind === 'voice' && h[i].role === 'user') {
          h[i].text = transcript;
          break;
        }
      }
    }
  }

  function renderBotReply(res) {
    if (!els.conversation) return;
    const dir = res.language === 'ar' ? 'rtl' : 'ltr';
    const div = document.createElement('div');
    div.className = 'msg is-bot';

    // Decision badge — match the existing app.js convention
    const decisionPath = (res.decision_path || '').toLowerCase();
    const grounded = res.grounded != null ? res.grounded : (decisionPath.includes('ground') || decisionPath.includes('judged'));
    let badgeKind = 'grounded';
    if (res.cache_hit || decisionPath === 'cache_hit') badgeKind = 'cached';
    else if (decisionPath.includes('reject')) badgeKind = 'rejected';
    else if (!grounded) badgeKind = 'unknown';
    const badgeLabel = tr('badge.' + badgeKind);
    const decisionBadge = '<span class="badge badge-' + badgeKind + '">' + badgeLabel + '</span>';

    const latencyBadge = res.latency_ms
      ? '<span class="latency-pill">' + res.latency_ms + ' ms</span>'
      : '';

    const sources = (res.sources || []).slice(0, 4);
    let sourcePills = '';
    for (let i = 0; i < sources.length; i++) {
      const label = formatSource(sources[i]);
      sourcePills += '<span class="cite-pill">' +
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>' +
        escapeHtml(label) + '</span>';
    }

    const audioHtml = res.audio_b64
      ? '<div class="bot-tts-wrap">' +
          '<audio class="bot-tts" controls preload="auto" ' +
            'src="data:' + (res.audio_mime || 'audio/wav') + ';base64,' + res.audio_b64 + '">' +
          '</audio>' +
          '<button class="bot-tts-replay" title="' + escapeHtml(tr('voice.replay') || 'Replay') + '" type="button">' +
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" width="18" height="18">' +
              '<polygon points="6 4 20 12 6 20 6 4"/>' +
            '</svg>' +
          '</button>' +
        '</div>'
      : '';

    div.innerHTML =
      '<div class="msg-avatar">' +
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>' +
      '</div>' +
      '<div class="msg-content">' +
        '<div class="msg-bubble" dir="' + dir + '"></div>' +
        '<div class="msg-meta">' +
          decisionBadge + latencyBadge + sourcePills +
        '</div>' +
        audioHtml +
      '</div>';
    div.querySelector('.msg-bubble').textContent = res.reply || '';
    els.conversation.appendChild(div);
    div.scrollIntoView({ behavior: 'smooth', block: 'end' });

    // Force-play the bot reply audio. Autoplay can be rejected by the
    // browser in some contexts; if so, the visible <audio controls> bar
    // and the replay button below give the user a way to start it.
    const audioEl = div.querySelector('audio.bot-tts');
    const replayBtn = div.querySelector('.bot-tts-replay');
    if (audioEl) {
      audioEl.volume = 1.0;
      const tryPlay = function () {
        try {
          const p = audioEl.play();
          if (p && typeof p.catch === 'function') {
            p.catch(function (err) {
              console.warn('TTS autoplay blocked or failed:', err);
              // Mark the replay button so the user notices it
              if (replayBtn) replayBtn.classList.add('is-blocked');
            });
          }
        } catch (e) {
          console.warn('TTS play() threw:', e);
          if (replayBtn) replayBtn.classList.add('is-blocked');
        }
      };
      // Defer one frame so the element is in the DOM and the data URI
      // is fully attached before play() is called.
      requestAnimationFrame(tryPlay);
    }
    if (replayBtn && audioEl) {
      replayBtn.addEventListener('click', function () {
        try {
          audioEl.currentTime = 0;
          audioEl.play();
          replayBtn.classList.remove('is-blocked');
        } catch (e) {
          console.warn('replay failed:', e);
        }
      });
    }

    if (window.ASCL && window.ASCL.state) {
      const s = window.ASCL.state;
      if (Array.isArray(s.history)) {
        s.history.push({
          role: 'bot',
          text: res.reply || '',
          lang: res.language,
          decision: badgeKind,
          latency: res.latency_ms,
          sources: res.sources || [],
          ts: Date.now(),
          kind: 'voice-reply',
        });
      }
      if (typeof res.latency_ms === 'number' && Array.isArray(s.lastLatency)) {
        s.lastLatency = s.lastLatency.concat([res.latency_ms]).slice(-20);
        // Refresh latency panel if app.js exposes it
        if (typeof window.ASCL.refreshLatencyPanel === 'function') {
          window.ASCL.refreshLatencyPanel();
        }
      }
    }
  }

  function formatSource(src) {
    if (typeof src !== 'string') src = String(src);
    // Use the same label map as app.js when available
    if (window.ASCL && window.ASCL.SOURCE_LABELS && window.ASCL.SOURCE_LABELS[src]) {
      return window.ASCL.SOURCE_LABELS[src];
    }
    return src.replace(/^\w+\//, '').replace(/\.md$/, '').replace(/_/g, ' ').replace(/\b\d+\s*/, '').trim() || src;
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;' })[c];
    });
  }

  function formatDuration(s) {
    const total = Math.round(s);
    const m = Math.floor(total / 60);
    const sec = total % 60;
    return m + ':' + String(sec).padStart(2, '0');
  }

  // ===========================================================================
  // 9. BUBBLE PLAYBACK
  // ===========================================================================
  function wireBubblePlayback(msgEl) {
    const audio = msgEl.querySelector('.voice-audio');
    const btn = msgEl.querySelector('.voice-play-btn');
    const bars = msgEl.querySelectorAll('.voice-bars .bar');
    const dur = msgEl.querySelector('.voice-duration');
    if (!audio || !btn) return;

    btn.addEventListener('click', function () {
      document.querySelectorAll('.voice-audio').forEach(function (a) {
        if (a !== audio && !a.paused) { a.pause(); a.currentTime = 0; }
      });
      if (audio.paused) audio.play(); else audio.pause();
    });

    function resetPlayBtn() {
      btn.classList.remove('is-playing');
      btn.innerHTML = '<svg viewBox="0 0 24 24" fill="currentColor"><polygon points="6 4 20 12 6 20 6 4"/></svg>';
    }
    audio.addEventListener('play', function () {
      btn.classList.add('is-playing');
      btn.innerHTML = '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg>';
    });
    audio.addEventListener('pause', resetPlayBtn);
    audio.addEventListener('ended', function () {
      resetPlayBtn();
      bars.forEach(function (b) { b.classList.remove('played'); });
      audio.currentTime = 0;
    });

    audio.addEventListener('timeupdate', function () {
      const total = audio.duration || 1;
      const pct = audio.currentTime / total;
      const playedCount = Math.round(pct * bars.length);
      bars.forEach(function (b, i) {
        b.classList.toggle('played', i < playedCount);
      });
      if (dur) dur.textContent = formatDuration(audio.currentTime);
    });

    audio.addEventListener('loadedmetadata', function () {
      if (dur && Number.isFinite(audio.duration)) {
        dur.textContent = formatDuration(audio.duration);
      }
    });
  }

  // ===========================================================================
  // 10. EVENT BINDINGS
  // ===========================================================================
  function bindEvents() {
    if (els.composerMic) {
      els.composerMic.addEventListener('click', function (e) {
        e.preventDefault();
        if (recording) stopAndSend(); else startRecording();
      });
    }
    if (els.recCancel) {
      els.recCancel.addEventListener('click', function (e) {
        e.preventDefault();
        cancelRecording();
      });
    }
    if (els.recSend) {
      els.recSend.addEventListener('click', function (e) {
        e.preventDefault();
        stopAndSend();
      });
    }
    if (els.micCta) {
      els.micCta.addEventListener('click', function (e) {
        e.preventDefault();
        if (recording) stopAndSend(); else startRecording();
      });
    }
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && recording) {
        e.preventDefault();
        cancelRecording();
      }
    });
  }

  function init() {
    bindDom();
    bindEvents();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  window.ASCLVoice = {
    startRecording: startRecording,
    stopAndSend: stopAndSend,
    cancelRecording: cancelRecording,
    isRecording: isRecording,
  };
})();
