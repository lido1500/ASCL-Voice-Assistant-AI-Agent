/* ============================================================================
 * ASCL Kiosk GUI v3 — app.js
 * Stable public surface: window.ASCL.{ submitText, openConversation,
 *   tr, setLanguage, state }
 *
 * Design choices:
 *  - All strings live in I18N below; toggling language just re-renders.
 *  - The full UI translates, including header, status pill, mic CTA caption,
 *    chips, modals, footer, and badge labels — not just the input direction.
 *  - localStorage-persisted preferences (dark by default, lang=auto by default).
 *  - Health polling every 15s; pill turns green when ChromaDB is loaded.
 *  - No build step. No CDN runtime dependencies (fonts only).
 * ============================================================================ */

(function () {
  'use strict';

  // ====================================================================
  // 1. I18N
  // ====================================================================
  const I18N = {
    en: {
      'brand.sub':           'AI Assistance Tool',
      'status.connecting':   'connecting…',
      'status.ready':        'ready',
      'status.error':        'offline',
      'status.chunks':       'chunks',
      'lang.auto':           'Auto',
      'mic.tap':             'TAP TO SPEAK',
      'chips.title':         'Or try one of these questions',
      'composer.placeholder':'Ask about ASCL...  ·  اسأل عن المعمل…',
      'footer.text':         'Automated Systems & Computing Lab — Prince Sultan University · Riyadh',

      'about.title':         'Automated Systems & Computing Lab',
      'about.subtitle':      'Prince Sultan University · College of Computer & Information Sciences · Riyadh',
      'about.leader':        'Lab Leader',
      'about.email':         'Email',
      'about.website':       'Website',
      'about.phone':         'Phone',
      'about.founded':       'Established',
      'about.grant':         'Active Grant',
      'about.mission':       'ASCL advances applied research in robotics, edge AI, computer vision, and autonomous systems, in alignment with Saudi Vision 2030.',
      'about.tech':          'This assistant runs entirely on a single NVIDIA Jetson AGX Orin — no cloud, no external APIs. Speech, retrieval, and generation execute on-device.',

      'help.title':          'How to use this assistant',
      'help.voice':          'Voice mode',
      'help.voice.1':        'Tap the large microphone in the centre, or press and hold the small mic in the composer.',
      'help.voice.2':        'Speak naturally in Arabic or English — the system detects your language.',
      'help.voice.3':        'After three failed attempts the assistant will ask you to type instead.',
      'help.shortcuts':      'Keyboard shortcuts',
      'help.kb.space':       'hold to talk',
      'help.kb.enter':       'send the typed message',
      'help.kb.esc':         'close any open panel',
      'help.kb.f':           'toggle fullscreen',
      'help.kb.t':           'toggle dark / light theme',
      'help.kb.lang':        'switch Auto / English / Arabic',
      'help.badges':         'Decision-path badges',
      'help.b.grounded':     'answer drawn from the lab knowledge base',
      'help.b.cached':       'previously answered, served instantly',
      'help.b.unknown':      'the assistant could not find an answer',
      'help.b.rejected':     'request out of scope',

      'badge.grounded':      'Grounded',
      'badge.cached':        'Cached',
      'badge.unknown':       'Unknown',
      'badge.rejected':      'Rejected',

      'qr.title':            'Use this assistant on your phone',
      'qr.body':             'Scan the code below to open this assistant in your browser. Both devices must be on the same lab network.',

      'msg.error':           'Something went wrong contacting the agent. Please try again.',
      'msg.you':             'you',

      'banner.reconnecting': 'Reconnecting to the assistant…',
      'idle.message':        'Returning to home in',
      'idle.seconds':        's',
      'idle.cancel':         'Stay',
      'toolbar.export':      'Export chat',
      'latency.title':       'Recent response times (last 20 queries)',
      'latency.count':       'samples',
      'latency.empty':       'No queries yet — ask the assistant something to populate this chart.',
      'export.filename':     'ASCL-conversation',
      'export.heading':      'ASCL Assistant — Conversation Transcript',
      'export.you':          'You',
      'export.bot':          'Assistant',
      'export.timestamp':    'Saved on',

      'voice.recording':           'Recording…',
      'voice.tap_to_record':        'Tap to record voice message',
      'voice.tap_to_stop_send':     'Tap ✓ to send · ✕ to discard',
      'voice.message':              'Voice message',
      'voice.transcribed':          'Transcribed',
      'voice.permission_denied':    'Microphone permission denied. Please allow microphone access in your browser.',
      'voice.no_mic':               'No microphone detected. Please connect one and reload the page.',
      'voice.unsupported':          'Voice messages need a secure context (HTTPS or localhost). Open the kiosk via http://localhost:8080/kiosk/.',
      'voice.too_short':            'Recording too short — try again and speak for at least 1 second.',
      'voice.upload_failed':        'Could not send voice message — connection problem. Please try again.',
      'voice.replay':              'Replay',
      'voice.not_heard':            "I didn't catch that — please try speaking louder, closer to the microphone, or check that your browser microphone is working.",
      'voice.silent_recording':     '(silent recording — please try again)',
      'voice.no_reply':             'No reply was generated. Please try rephrasing your question.',
      'voice.processing':           'Processing voice message…',
    },
    ar: {
      'brand.sub':           'أداة المساعد الذكي',
      'status.connecting':   'جارٍ الاتصال…',
      'status.ready':        'جاهز',
      'status.error':        'غير متصل',
      'status.chunks':       'مقاطع',
      'lang.auto':           'تلقائي',
      'mic.tap':             'تحدّث الآن',
      'chips.title':         'أو جرّب أحد هذه الأسئلة',
      'composer.placeholder':'اسأل عن المعمل…  ·  Ask about ASCL...',
      'footer.text':         'معمل الأنظمة الآلية والحوسبة — جامعة الأمير سلطان · الرياض',

      'about.title':         'معمل الأنظمة الآلية والحوسبة',
      'about.subtitle':      'جامعة الأمير سلطان · كلية الحاسب وعلوم المعلومات · الرياض',
      'about.leader':        'قائد المعمل',
      'about.email':         'البريد الإلكتروني',
      'about.website':       'الموقع الإلكتروني',
      'about.phone':         'الهاتف',
      'about.founded':       'تأسس في',
      'about.grant':         'المنحة الحالية',
      'about.mission':       'يُقدّم معمل الأنظمة الآلية والحوسبة الأبحاث التطبيقية في الروبوتات والذكاء الاصطناعي الطرفي والرؤية الحاسوبية والأنظمة المستقلة، بما يتوافق مع رؤية المملكة 2030.',
      'about.tech':          'يعمل هذا المساعد بالكامل على جهاز NVIDIA Jetson AGX Orin واحد — دون أي اعتماد على السحابة أو واجهات خارجية. التعرّف على الكلام والاسترجاع والتوليد كلها تجري على الجهاز.',

      'help.title':          'كيفية استخدام المساعد',
      'help.voice':          'الوضع الصوتي',
      'help.voice.1':        'انقر على الميكروفون الكبير في الوسط، أو اضغط مع الاستمرار على الميكروفون الصغير في شريط الإدخال.',
      'help.voice.2':        'تحدّث بشكل طبيعي بالعربية أو الإنجليزية — يكتشف النظام لغتك تلقائياً.',
      'help.voice.3':        'بعد ثلاث محاولات فاشلة، سيطلب منك المساعد الكتابة بدلاً من ذلك.',
      'help.shortcuts':      'اختصارات لوحة المفاتيح',
      'help.kb.space':       'اضغط للتحدث',
      'help.kb.enter':       'إرسال الرسالة المكتوبة',
      'help.kb.esc':         'إغلاق أي نافذة مفتوحة',
      'help.kb.f':           'تبديل ملء الشاشة',
      'help.kb.t':           'تبديل الوضع الداكن / الفاتح',
      'help.kb.lang':        'تبديل بين تلقائي / إنجليزي / عربي',
      'help.badges':         'شارات مسار القرار',
      'help.b.grounded':     'إجابة مستخرجة من قاعدة معرفة المعمل',
      'help.b.cached':       'سؤال سبق الإجابة عنه، يُقدّم فوراً',
      'help.b.unknown':      'لم يستطع المساعد إيجاد إجابة',
      'help.b.rejected':     'الطلب خارج النطاق',

      'badge.grounded':      'موثّق',
      'badge.cached':        'محفوظ',
      'badge.unknown':       'غير معروف',
      'badge.rejected':      'مرفوض',

      'qr.title':            'استخدم المساعد على هاتفك',
      'qr.body':             'امسح الرمز أدناه لفتح المساعد في متصفحك. يجب أن يكون الجهازان على نفس شبكة المعمل.',

      'msg.error':           'حدث خطأ أثناء الاتصال بالمساعد. حاول مرة أخرى.',
      'msg.you':             'أنت',

      'banner.reconnecting': 'جارٍ إعادة الاتصال بالمساعد…',
      'idle.message':        'العودة إلى الصفحة الرئيسية خلال',
      'idle.seconds':        'ث',
      'idle.cancel':         'إبقاء',
      'toolbar.export':      'تصدير المحادثة',
      'latency.title':       'أزمنة الاستجابة الأخيرة (آخر 20 سؤال)',
      'latency.count':       'عينات',
      'latency.empty':       'لم تبدأ المحادثة بعد — اسأل المساعد شيئاً لتعبئة هذا الرسم.',
      'export.filename':     'محادثة-ASCL',
      'export.heading':      'مساعد ASCL — نسخة من المحادثة',
      'export.you':          'أنت',
      'export.bot':          'المساعد',
      'export.timestamp':    'حُفظت في',

      'voice.recording':           'جارٍ التسجيل…',
      'voice.tap_to_record':        'اضغط لتسجيل رسالة صوتية',
      'voice.tap_to_stop_send':     'اضغط ✓ للإرسال · ✕ للإلغاء',
      'voice.message':              'رسالة صوتية',
      'voice.transcribed':          'النص المُستخرج',
      'voice.permission_denied':    'تم رفض إذن الميكروفون. يرجى السماح بالوصول إلى الميكروفون من إعدادات المتصفح.',
      'voice.no_mic':               'لم يتم العثور على ميكروفون. يرجى توصيل ميكروفون وإعادة تحميل الصفحة.',
      'voice.unsupported':          'الرسائل الصوتية تتطلب سياقاً آمناً (HTTPS أو localhost). افتح الكشك عبر http://localhost:8080/kiosk/.',
      'voice.too_short':            'التسجيل قصير جداً — حاول التحدث لمدة ثانية على الأقل.',
      'voice.upload_failed':        'تعذّر إرسال الرسالة الصوتية — مشكلة في الاتصال. يرجى المحاولة مرة أخرى.',
      'voice.replay':              'إعادة التشغيل',
      'voice.not_heard':            'لم أسمع رسالتك — يرجى التحدّث بصوت أعلى، أو الاقتراب من الميكروفون، أو التحقّق من إعدادات الميكروفون في المتصفح.',
      'voice.silent_recording':     '(تسجيل صامت — يرجى المحاولة مرة أخرى)',
      'voice.no_reply':             'لم يتم توليد إجابة. يرجى إعادة صياغة سؤالك.',
      'voice.processing':           'جارٍ معالجة الرسالة الصوتية…',
    }
  };

  const SOURCE_LABELS = {
    'en/01_lab_overview':         'Lab Overview',
    'en/02_lab_leader':           'Lab Leader',
    'en/03_researchers':          'Researchers',
    'en/04_staff':                'Staff',
    'en/05_research_tracks':      'Research Tracks',
    'en/06_projects':             'Projects',
    'en/07_software_platforms':   'Software & Platforms',
    'en/08_achievements':         'Achievements',
    'en/09_partnerships':         'Partnerships',
    'en/10_infrastructure_awards':'Infrastructure & Awards',
    'ar/01_lab_overview':         'نظرة عامة على المعمل',
    'ar/02_lab_leader':           'قائد المعمل',
    'ar/03_researchers':          'الباحثون',
    'ar/04_staff':                'الموظفون',
    'ar/05_research_tracks':      'المسارات البحثية',
    'ar/06_projects':             'المشاريع',
    'ar/07_software_platforms':   'البرمجيات والمنصات',
    'ar/08_achievements':         'الإنجازات',
    'ar/09_partnerships':         'الشراكات',
    'ar/10_infrastructure_awards':'البنية التحتية والجوائز',
  };

  // ====================================================================
  // 2. STATE
  // ====================================================================
  const STORAGE_KEY = 'ascl.kiosk.prefs.v3';

  const state = {
    pref: { lang: 'auto', theme: 'dark' },
    pending: false,
    sessionId: 'kiosk-' + Math.random().toString(36).slice(2, 10),
    lastLatency: [],
    failedVoiceAttempts: 0,
    healthFailStreak: 0,
    healthOk: false,
    history: [],
    idleTimer: null,
    idleCountdownInterval: null,
    idleCountdownTimer: null,
  };

  const IDLE_GRACE_MS = 75 * 1000;
  const IDLE_COUNTDOWN_S = 15;
  const HEALTH_FAIL_THRESHOLD = 3;

  function loadPrefs() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const data = JSON.parse(raw);
        if (['auto','en','ar'].includes(data.lang)) state.pref.lang = data.lang;
        if (['dark','light'].includes(data.theme))  state.pref.theme = data.theme;
      }
    } catch (e) { /* corrupt prefs */ }
  }
  function savePrefs() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state.pref)); }
    catch (e) {}
  }

  // ====================================================================
  // 3. DOM REFERENCES
  // ====================================================================
  const els = {};
  function bindDom() {
    els.body         = document.body;
    els.html         = document.documentElement;
    els.statusPill   = document.getElementById('status-pill');
    els.statusLabel  = document.getElementById('status-label');
    els.brandBtn     = document.getElementById('brand-btn');
    els.themeBtn     = document.getElementById('theme-btn');
    els.helpBtn      = document.getElementById('help-btn');
    els.qrBtn        = document.getElementById('qr-btn');
    els.fullscreenBtn= document.getElementById('fullscreen-btn');
    els.aboutBtn     = document.getElementById('about-btn');
    els.aboutModal   = document.getElementById('about-modal');
    els.helpModal    = document.getElementById('help-modal');
    els.qrModal      = document.getElementById('qr-modal');
    els.qrCanvas     = document.getElementById('qr-canvas');
    els.qrUrl        = document.getElementById('qr-url');
    els.langOpts     = document.querySelectorAll('.lang-opt');
    els.landing      = document.getElementById('landing');
    els.conversation = document.getElementById('conversation');
    els.composerForm = document.getElementById('composer-form');
    els.composerInput= document.getElementById('composer-input');
    els.composerSend = document.getElementById('composer-send');
    els.composerMic  = document.getElementById('composer-mic');
    els.micCta       = document.getElementById('mic-cta');
    els.chips        = document.querySelectorAll('.chip');
    // v3.1
    els.homeBtn          = document.getElementById('home-btn');
    els.banner           = document.getElementById('connection-banner');
    els.idleToast        = document.getElementById('idle-toast');
    els.idleCountdown    = document.getElementById('idle-countdown');
    els.idleCancel       = document.getElementById('idle-cancel');
    els.exportBtn        = document.getElementById('export-btn');
    els.convToolbar      = document.getElementById('conversation-toolbar');
    els.micWaveform      = document.getElementById('mic-waveform');
    els.latP50           = document.getElementById('lat-p50');
    els.latP95           = document.getElementById('lat-p95');
    els.latN             = document.getElementById('lat-n');
    els.latBars          = document.getElementById('lat-bars');
  }

  // ====================================================================
  // 4. I18N APPLICATION
  // ====================================================================
  function tr(key) {
    const lang = state.pref.lang === 'ar' ? 'ar' : 'en';
    return (I18N[lang] && I18N[lang][key]) || I18N.en[key] || key;
  }

  function applyI18n() {
    const lang = state.pref.lang === 'ar' ? 'ar' : 'en';

    document.querySelectorAll('[data-i18n]').forEach(el => {
      const key = el.getAttribute('data-i18n');
      const v = (I18N[lang] && I18N[lang][key]);
      if (v != null) el.textContent = v;
    });
    document.querySelectorAll('[data-i18n-placeholder]').forEach(el => {
      const key = el.getAttribute('data-i18n-placeholder');
      const v = (I18N[lang] && I18N[lang][key]);
      if (v != null) el.placeholder = v;
    });

    document.title = (lang === 'ar')
      ? 'ASCL · أداة المساعد الذكي'
      : 'ASCL · AI Assistance Tool';
  }

  function setLanguage(lang) {
    if (!['auto','en','ar'].includes(lang)) lang = 'auto';
    state.pref.lang = lang;
    els.body.dataset.lang = lang;

    if (lang === 'ar') {
      els.html.lang = 'ar';
      els.html.dir  = 'rtl';
    } else {
      els.html.lang = 'en';
      els.html.dir  = 'ltr';
    }

    if (lang === 'ar') els.composerInput.setAttribute('dir', 'rtl');
    else               els.composerInput.removeAttribute('dir');

    els.langOpts.forEach(b =>
      b.classList.toggle('is-active', b.dataset.lang === lang));

    applyI18n();
    savePrefs();
  }

  function setTheme(theme) {
    if (!['dark','light'].includes(theme)) theme = 'dark';
    state.pref.theme = theme;
    els.body.dataset.theme = theme;
    savePrefs();
  }
  function toggleTheme() {
    setTheme(state.pref.theme === 'dark' ? 'light' : 'dark');
  }

  // ====================================================================
  // 5. HEALTH POLL
  // ====================================================================
  async function pollHealth() {
    try {
      const r = await fetch('/healthz', { cache: 'no-store' });
      if (!r.ok) throw new Error('not ok');
      const data = await r.json();
      const det = data.details || data;
      const ok = (data.status === 'ok' || data.status === 'healthy')
                  && (det.chroma_ok !== false);
      els.statusPill.dataset.state = ok ? 'ready' : 'error';
      const count = det.chroma_count ?? det.chunks ?? '';
      els.statusLabel.textContent = ok
        ? (count ? `${tr('status.ready')} · ${count} ${tr('status.chunks')}` : tr('status.ready'))
        : tr('status.error');
      // success: clear the failure streak and hide the banner
      state.healthFailStreak = 0;
      state.healthOk = ok;
      hideBanner();
    } catch (e) {
      state.healthFailStreak += 1;
      state.healthOk = false;
      els.statusPill.dataset.state = 'error';
      els.statusLabel.textContent = tr('status.error');
      if (state.healthFailStreak >= HEALTH_FAIL_THRESHOLD) {
        showBanner();
      }
    }
  }

  function showBanner() {
    if (!els.banner) return;
    els.banner.querySelector('span').textContent = tr('banner.reconnecting');
    els.banner.classList.add('is-visible');
  }
  function hideBanner() {
    if (els.banner) els.banner.classList.remove('is-visible');
  }

  // ====================================================================
  // 6. MODALS
  // ====================================================================
  function openModal(modal) {
    modal.hidden = false;
    if (modal.id === 'qr-modal') renderQr();
  }
  function closeModal(modal) { modal.hidden = true; }
  function closeAllModals() {
    [els.aboutModal, els.helpModal, els.qrModal].forEach(m => m && (m.hidden = true));
  }
  function bindModals() {
    [els.aboutBtn, els.brandBtn].forEach(b => b && b.addEventListener('click', () => openModal(els.aboutModal)));
    els.brandBtn && els.brandBtn.addEventListener('keydown', e => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openModal(els.aboutModal); }
    });
    els.helpBtn  && els.helpBtn.addEventListener('click', () => openModal(els.helpModal));
    els.qrBtn    && els.qrBtn.addEventListener('click',   () => openModal(els.qrModal));

    document.querySelectorAll('[data-close]').forEach(btn =>
      btn.addEventListener('click', () => closeModal(btn.closest('.modal-backdrop'))));

    [els.aboutModal, els.helpModal, els.qrModal].forEach(m => m && m.addEventListener('click', e => {
      if (e.target === m) closeModal(m);
    }));
  }

  // ====================================================================
  // 7. QR CODE
  // ====================================================================
  function renderQr() {
    const url = window.location.href;
    els.qrUrl.textContent = url;
    if (window.QR && typeof window.QR.draw === 'function') {
      window.QR.draw(els.qrCanvas, url, 240);
    }
  }

  // ====================================================================
  // 8. FULLSCREEN
  // ====================================================================
  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(()=>{});
    } else {
      document.exitFullscreen().catch(()=>{});
    }
  }

  // ====================================================================
  // 9. CONVERSATION RENDERING
  // ====================================================================
  function openConversation() {
    if (!els.landing.hidden) {
      els.landing.hidden = true;
      els.conversation.hidden = false;
      document.body.classList.add('has-conversation');
    }
  }

  function detectLang(text) {
    return /[\u0600-\u06ff]/.test(text) ? 'ar' : 'en';
  }

  function appendUser(text) {
    openConversation();
    const dir = detectLang(text) === 'ar' ? 'rtl' : 'ltr';
    const div = document.createElement('div');
    div.className = 'msg is-user';
    div.innerHTML = `
      <div class="msg-avatar">${tr('msg.you').slice(0,3)}</div>
      <div class="msg-content">
        <div class="msg-bubble" dir="${dir}"></div>
      </div>`;
    div.querySelector('.msg-bubble').textContent = text;
    els.conversation.appendChild(div);
    div.scrollIntoView({ behavior: 'smooth', block: 'end' });
    state.history.push({ role: 'user', text, lang: detectLang(text), ts: Date.now() });
    return div;
  }

  function appendBotTyping() {
    const div = document.createElement('div');
    div.className = 'msg is-bot is-typing';
    div.innerHTML = `
      <div class="msg-avatar">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
      </div>
      <div class="msg-content">
        <div class="msg-bubble">
          <div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div>
        </div>
      </div>`;
    els.conversation.appendChild(div);
    div.scrollIntoView({ behavior: 'smooth', block: 'end' });
    return div;
  }

  function fillBotMessage(div, payload) {
    div.classList.remove('is-typing');
    const reply = payload.reply || payload.answer || '';
    const lang = payload.language || detectLang(reply);
    const dir = lang === 'ar' ? 'rtl' : 'ltr';

    const decisionPath = (payload.decision_path || '').toLowerCase();
    const grounded = payload.grounded ?? (decisionPath.includes('ground') || decisionPath.includes('judged'));
    let badgeKind = 'grounded';
    if (payload.cache_hit || decisionPath === 'cache_hit') badgeKind = 'cached';
    else if (decisionPath.includes('reject')) badgeKind = 'rejected';
    else if (!grounded) badgeKind = 'unknown';

    const sources = (payload.sources || []).slice(0, 4);
    const latency = payload.latency_ms;
    if (latency) state.lastLatency = (state.lastLatency.concat([latency])).slice(-20);

    div.innerHTML = `
      <div class="msg-avatar">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
      </div>
      <div class="msg-content">
        <div class="msg-bubble" dir="${dir}"></div>
        <div class="msg-meta">
          <span class="badge badge-${badgeKind}">${tr('badge.' + badgeKind)}</span>
          ${latency ? `<span class="latency-pill">${latency} ms</span>` : ''}
          ${sources.map(s => {
            const label = SOURCE_LABELS[s] || s;
            return `<span class="cite-pill">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
              ${label}
            </span>`;
          }).join('')}
        </div>
      </div>`;
    div.querySelector('.msg-bubble').textContent = reply;
    div.scrollIntoView({ behavior: 'smooth', block: 'end' });
    state.history.push({
      role: 'bot', text: reply, lang,
      decision: badgeKind, latency, sources, ts: Date.now(),
    });
    refreshLatencyPanel();
  }

  function fillBotError(div) {
    div.classList.remove('is-typing');
    const lang = state.pref.lang === 'ar' ? 'ar' : 'en';
    const dir = lang === 'ar' ? 'rtl' : 'ltr';
    div.innerHTML = `
      <div class="msg-avatar">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
      </div>
      <div class="msg-content">
        <div class="msg-bubble" dir="${dir}"></div>
        <div class="msg-meta">
          <span class="badge badge-rejected">${tr('badge.rejected')}</span>
        </div>
      </div>`;
    div.querySelector('.msg-bubble').textContent = tr('msg.error');
  }

  // ====================================================================
  // 10. SUBMIT
  // ====================================================================
  async function submitText(text) {
    text = (text || '').trim();
    if (!text || state.pending) return;
    state.pending = true;
    els.composerSend.disabled = true;
    els.composerInput.value = '';

    appendUser(text);
    const botDiv = appendBotTyping();

    try {
      const lang = state.pref.lang === 'auto' ? detectLang(text) : state.pref.lang;
      const r = await fetch('/v1/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: text,
          language: lang,
          session_id: state.sessionId,
        }),
      });
      if (!r.ok) throw new Error('http ' + r.status);
      const data = await r.json();
      fillBotMessage(botDiv, data);
    } catch (e) {
      fillBotError(botDiv);
    } finally {
      state.pending = false;
      els.composerSend.disabled = false;
      els.composerInput.focus();
    }
  }

  // ====================================================================
  // 11A. v3.1 — RESET / HOME
  // ====================================================================
  function resetToHome() {
    // Clear conversation surface and history
    els.conversation.innerHTML = '';
    els.conversation.hidden = true;
    els.landing.hidden = false;
    document.body.classList.remove('has-conversation');
    state.history = [];
    state.sessionId = 'kiosk-' + Math.random().toString(36).slice(2, 10);
    state.failedVoiceAttempts = 0;
    if (els.composerInput) els.composerInput.value = '';
    closeAllModals();
    cancelIdleCountdown();
  }

  // ====================================================================
  // 11B. v3.1 — IDLE AUTO-RESET WITH COUNTDOWN
  // ====================================================================
  function bumpIdle() {
    cancelIdleCountdown();
    if (state.idleTimer) clearTimeout(state.idleTimer);
    // Only schedule the idle reset when there is something to reset
    if (state.history.length === 0) return;
    state.idleTimer = setTimeout(startIdleCountdown, IDLE_GRACE_MS);
  }
  function startIdleCountdown() {
    if (state.history.length === 0) return;
    let remaining = IDLE_COUNTDOWN_S;
    els.idleCountdown.textContent = String(remaining);
    els.idleToast.classList.add('is-visible');
    state.idleCountdownInterval = setInterval(() => {
      remaining -= 1;
      els.idleCountdown.textContent = String(Math.max(remaining, 0));
      if (remaining <= 0) {
        cancelIdleCountdown();
        resetToHome();
      }
    }, 1000);
  }
  function cancelIdleCountdown() {
    if (state.idleCountdownInterval) {
      clearInterval(state.idleCountdownInterval);
      state.idleCountdownInterval = null;
    }
    if (state.idleTimer) {
      clearTimeout(state.idleTimer);
      state.idleTimer = null;
    }
    if (els.idleToast) els.idleToast.classList.remove('is-visible');
  }

  // ====================================================================
  // 11C. v3.1 — LATENCY STATS PANEL (in About modal)
  // ====================================================================
  function refreshLatencyPanel() {
    const samples = state.lastLatency.filter(n => Number.isFinite(n));
    if (!els.latP50) return;
    if (samples.length === 0) {
      els.latP50.innerHTML = '—<span class="latency-stat-unit"> ms</span>';
      els.latP95.innerHTML = '—<span class="latency-stat-unit"> ms</span>';
      els.latN.textContent = '0';
      els.latBars.innerHTML = `<div class="latency-bars-empty">${tr('latency.empty')}</div>`;
      return;
    }
    const sorted = samples.slice().sort((a, b) => a - b);
    const pct = (p) => {
      const idx = Math.min(sorted.length - 1, Math.floor(p * (sorted.length - 1)));
      return sorted[idx];
    };
    const p50 = Math.round(pct(0.50));
    const p95 = Math.round(pct(0.95));
    els.latP50.innerHTML = `${p50}<span class="latency-stat-unit"> ms</span>`;
    els.latP95.innerHTML = `${p95}<span class="latency-stat-unit"> ms</span>`;
    els.latN.textContent = String(samples.length);
    // Render the histogram-like bars (chronological, latest right-most for LTR)
    const peak = Math.max.apply(null, samples);
    const isRtl = state.pref.lang === 'ar';
    const ordered = isRtl ? samples.slice().reverse() : samples;
    els.latBars.innerHTML = ordered.map(v => {
      const h = Math.max(4, Math.round((v / peak) * 48));
      return `<div class="bar" style="height:${h}px" title="${v} ms"></div>`;
    }).join('');
  }

  // ====================================================================
  // 11D. v3.1 — CONVERSATION EXPORT
  // ====================================================================
  function exportConversation() {
    if (state.history.length === 0) return;
    const fileBase = tr('export.filename');
    const heading = tr('export.heading');
    const youLabel = tr('export.you');
    const botLabel = tr('export.bot');
    const tsLabel = tr('export.timestamp');
    const now = new Date();
    const iso = now.toISOString().replace(/[:.]/g, '-').slice(0, 19);

    // 1. JSON for machine readers
    const json = {
      app: 'ASCL AI Assistance Tool',
      session_id: state.sessionId,
      exported_at: now.toISOString(),
      messages: state.history.map(m => ({
        role: m.role, text: m.text, lang: m.lang,
        decision: m.decision || null,
        latency_ms: m.latency || null,
        sources: m.sources || [],
        timestamp: new Date(m.ts).toISOString(),
      })),
    };
    download(`${fileBase}-${iso}.json`,
             JSON.stringify(json, null, 2),
             'application/json;charset=utf-8');

    // 2. HTML for humans (printable, opens in any browser)
    const lang = state.pref.lang === 'ar' ? 'ar' : 'en';
    const dir = lang === 'ar' ? 'rtl' : 'ltr';
    const rows = state.history.map(m => {
      const safe = m.text.replace(/[&<>]/g, c =>
        ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
      const role = m.role === 'user' ? youLabel : botLabel;
      const meta = (m.role === 'bot' && (m.decision || m.latency)) ?
        `<div class="meta">${m.decision || ''}${m.latency ? ` · ${m.latency} ms` : ''}</div>` : '';
      return `<div class="msg ${m.role}">
        <div class="role">${role}</div>
        <div class="bubble" dir="${m.lang === 'ar' ? 'rtl' : 'ltr'}">${safe}</div>
        ${meta}
      </div>`;
    }).join('\n');
    const html = `<!DOCTYPE html>
<html lang="${lang}" dir="${dir}">
<head><meta charset="UTF-8"><title>${heading}</title>
<style>
  body { font-family: 'Segoe UI', system-ui, sans-serif; max-width: 760px;
         margin: 32px auto; padding: 0 24px; color:#222; line-height: 1.6; }
  h1 { color: #0a3d62; border-bottom: 2px solid #c8a951; padding-bottom: 8px; }
  .ts { color:#777; font-size: 12px; margin-bottom: 24px; }
  .msg { margin: 16px 0; padding: 12px 16px; border-radius: 8px; }
  .msg.user { background: #e8f8f4; border-inline-start: 3px solid #2dd4bf; }
  .msg.bot  { background: #f4f6fa; border-inline-start: 3px solid #0a3d62; }
  .role { font-size: 11px; text-transform: uppercase; letter-spacing: 1px;
          color: #666; margin-bottom: 4px; }
  .bubble { white-space: pre-wrap; }
  .meta { font-size: 11px; color: #888; margin-top: 6px; font-family: monospace; }
  @media print { body { margin: 0; } .msg { page-break-inside: avoid; } }
</style></head>
<body>
<h1>${heading}</h1>
<div class="ts">${tsLabel} ${now.toLocaleString(lang === 'ar' ? 'ar-SA' : 'en-US')}</div>
${rows}
</body></html>`;
    download(`${fileBase}-${iso}.html`, html, 'text/html;charset=utf-8');
  }

  function download(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  // ====================================================================
  // 11E. v3.1 — WAVEFORM ANIMATION (driven externally by voice.js)
  // ====================================================================
  let waveformBars = null;
  function startWaveform() {
    if (!els.micWaveform) return;
    waveformBars = els.micWaveform.querySelectorAll('.bar');
  }
  function setWaveformLevel(rms) {
    if (!waveformBars) return;
    // Map RMS [0..0.4] to height 4..40 px with smoothing per bar
    const peak = Math.min(1, rms * 5);
    waveformBars.forEach((bar, i) => {
      const phase = (Date.now() / 80 + i * 0.6) % (2 * Math.PI);
      const noise = 0.4 + 0.6 * Math.abs(Math.sin(phase));
      const h = 4 + Math.round(peak * 36 * noise);
      bar.style.height = `${h}px`;
    });
  }
  function stopWaveform() {
    if (!waveformBars) return;
    waveformBars.forEach(bar => bar.style.height = '8px');
    waveformBars = null;
  }
  // Expose so voice.js can drive it
  window.ASCLWaveform = { start: startWaveform, set: setWaveformLevel, stop: stopWaveform };


  function bindEvents() {
    els.langOpts.forEach(b =>
      b.addEventListener('click', () => setLanguage(b.dataset.lang)));

    els.themeBtn.addEventListener('click', toggleTheme);
    els.fullscreenBtn.addEventListener('click', toggleFullscreen);

    els.composerForm.addEventListener('submit', e => {
      e.preventDefault();
      submitText(els.composerInput.value);
    });

    els.chips.forEach(c =>
      c.addEventListener('click', () => submitText(c.dataset.q)));

    // v3.1 — Home button
    if (els.homeBtn) els.homeBtn.addEventListener('click', resetToHome);

    // v3.1 — Export
    if (els.exportBtn) els.exportBtn.addEventListener('click', exportConversation);

    // v3.1 — Idle cancellation
    if (els.idleCancel) els.idleCancel.addEventListener('click', () => {
      cancelIdleCountdown();
      bumpIdle();
    });

    // v3.1 — Activity tracking for idle reset
    ['click', 'keydown', 'pointerdown', 'touchstart'].forEach(ev =>
      document.addEventListener(ev, bumpIdle, { passive: true }));

    document.addEventListener('keydown', e => {
      const inField = ['INPUT','TEXTAREA'].includes(document.activeElement.tagName);
      if (e.key === 'Escape') { closeAllModals(); cancelIdleCountdown(); return; }
      if (inField) return;
      if (e.key === 'f' || e.key === 'F') { toggleFullscreen(); e.preventDefault(); }
      else if (e.key === 't' || e.key === 'T') { toggleTheme();   e.preventDefault(); }
      else if (e.key === 'h' || e.key === 'H') { resetToHome();   e.preventDefault(); }
      else if (e.key === '1') setLanguage('auto');
      else if (e.key === '2') setLanguage('en');
      else if (e.key === '3') setLanguage('ar');
    });
  }

  // ====================================================================
  // 12. INIT
  // ====================================================================
  function init() {
    bindDom();
    loadPrefs();
    setTheme(state.pref.theme);
    setLanguage(state.pref.lang);
    bindModals();
    bindEvents();
    refreshLatencyPanel();
    pollHealth();
    setInterval(pollHealth, 15000);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  // Public surface
  window.ASCL = {
    submitText, openConversation, tr, setLanguage, state,
    resetToHome, exportConversation,
    SOURCE_LABELS, refreshLatencyPanel,
  };
})();
