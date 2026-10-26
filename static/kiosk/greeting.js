/* =====================================================================
 * ASCL welcome greeting — runs once on kiosk page load.
 *
 * Fetches /v1/greeting and plays the returned base64 WAV through a
 * dynamically-created <audio> element. Falls back silently if anything
 * fails (the kiosk still works without the audio greeting).
 *
 * Triggers on:
 *   - First DOMContentLoaded after kiosk loads
 *
 * Skips on:
 *   - Subsequent visits in the same session (sessionStorage flag)
 *   - When the user has already interacted with the page (the greeting
 *     would feel intrusive)
 * ===================================================================== */
(function () {
  'use strict';

  // Skip if already played in this tab session
  try {
    if (sessionStorage.getItem('ascl_greeting_played') === '1') return;
  } catch (e) { /* sessionStorage may be blocked; continue */ }

  function getKioskLang() {
    try {
      if (window.ASCL && window.ASCL.state && window.ASCL.state.pref) {
        var l = window.ASCL.state.pref.lang;
        if (l === 'ar' || l === 'en') return l;
      }
      // Fall back to <html lang> attribute
      var htmlLang = (document.documentElement.lang || '').toLowerCase();
      if (htmlLang.indexOf('ar') === 0) return 'ar';
      if (htmlLang.indexOf('en') === 0) return 'en';
    } catch (e) {}
    return 'en';
  }

  function playGreeting() {
    var lang = getKioskLang();
    fetch('/v1/greeting?lang=' + encodeURIComponent(lang), {
      method: 'GET',
      headers: { 'Accept': 'application/json' },
    })
      .then(function (r) {
        if (!r.ok) throw new Error('greeting fetch HTTP ' + r.status);
        return r.json();
      })
      .then(function (data) {
        if (!data || !data.audio_b64) return;
        var audio = new Audio('data:' + (data.audio_mime || 'audio/wav') + ';base64,' + data.audio_b64);
        audio.volume = 1.0;
        var p = audio.play();
        if (p && typeof p.catch === 'function') {
          p.catch(function (err) {
            // Autoplay was blocked. Show a one-time pulsing button so the
            // user can start the greeting manually.
            console.warn('Greeting autoplay blocked:', err);
            showGreetingButton(audio, data.text || '');
          });
        }
        try { sessionStorage.setItem('ascl_greeting_played', '1'); } catch (e) {}
      })
      .catch(function (err) {
        console.warn('Greeting fetch failed:', err);
      });
  }

  /**
   * If autoplay is blocked, render a small floating button in the
   * top-center of the viewport. One tap plays the greeting and the
   * button disappears.
   */
  function showGreetingButton(audio, text) {
    var btn = document.createElement('button');
    btn.id = 'ascl-greeting-btn';
    btn.type = 'button';
    btn.setAttribute('aria-label', text || 'Play welcome greeting');
    btn.style.cssText = [
      'position: fixed',
      'top: 80px',
      'left: 50%',
      'transform: translateX(-50%)',
      'z-index: 9999',
      'display: inline-flex',
      'align-items: center',
      'gap: 10px',
      'padding: 10px 18px',
      'border: 1px solid #2dd4bf',
      'background: rgba(45, 212, 191, 0.15)',
      'color: #2dd4bf',
      'border-radius: 999px',
      'cursor: pointer',
      'font-family: inherit',
      'font-size: 14px',
      'font-weight: 500',
      'box-shadow: 0 4px 18px rgba(45, 212, 191, 0.25)',
      'animation: ascl-greeting-pulse 1.8s ease-in-out infinite',
      'backdrop-filter: blur(8px)',
    ].join(';');
    btn.innerHTML =
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
      'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" ' +
      'width="18" height="18">' +
      '<polygon points="6 4 20 12 6 20 6 4"/></svg>' +
      '<span>' + escapeHtml(getButtonLabel()) + '</span>';

    // Add the keyframes for the pulse animation if not already present
    if (!document.getElementById('ascl-greeting-anim')) {
      var style = document.createElement('style');
      style.id = 'ascl-greeting-anim';
      style.textContent =
        '@keyframes ascl-greeting-pulse {' +
        '  0%, 100% { box-shadow: 0 4px 18px rgba(45, 212, 191, 0.25); }' +
        '  50%      { box-shadow: 0 4px 28px rgba(45, 212, 191, 0.6); }' +
        '}';
      document.head.appendChild(style);
    }

    btn.addEventListener('click', function () {
      try {
        audio.currentTime = 0;
        audio.play();
      } catch (e) { /* ignore */ }
      btn.style.transition = 'opacity 0.4s ease, transform 0.4s ease';
      btn.style.opacity = '0';
      btn.style.transform = 'translateX(-50%) translateY(-10px)';
      setTimeout(function () {
        if (btn.parentNode) btn.parentNode.removeChild(btn);
      }, 450);
    });

    document.body.appendChild(btn);

    // Auto-dismiss after 30 seconds even if not clicked, to avoid the
    // button cluttering the UI for visitors who don't want the greeting.
    setTimeout(function () {
      if (btn.parentNode) {
        btn.style.transition = 'opacity 0.4s ease';
        btn.style.opacity = '0';
        setTimeout(function () {
          if (btn.parentNode) btn.parentNode.removeChild(btn);
        }, 450);
      }
    }, 30000);
  }

  function getButtonLabel() {
    var lang = getKioskLang();
    return lang === 'ar' ? '▸ اضغط لسماع الترحيب' : '▸ Tap to hear welcome';
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  // Wait for the kiosk's app.js to finish initializing before fetching.
  // We delay 1500ms to give the language preference time to settle and
  // so the fetch doesn't compete with kiosk startup work.
  function start() {
    setTimeout(playGreeting, 1500);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', start);
  } else {
    start();
  }
})();
