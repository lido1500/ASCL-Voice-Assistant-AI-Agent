// Minimal kiosk UI client. Talks to the same FastAPI origin.
(function () {
  const log = document.getElementById('log');
  const form = document.getElementById('f');
  const q = document.getElementById('q');
  const sendBtn = document.getElementById('send');
  const status = document.getElementById('status');

  let sessionId = null;

  const isArabic = (s) => /[\u0600-\u06FF]/.test(s);

  function append(role, text) {
    const d = document.createElement('div');
    d.className = 'msg ' + (role === 'user' ? 'me' : (role === 'sys' ? 'sys' : 'bot'));
    if (isArabic(text)) d.setAttribute('dir', 'rtl');
    d.textContent = text;
    log.appendChild(d);
    log.scrollTop = log.scrollHeight;
  }

  async function checkHealth() {
    try {
      const r = await fetch('/healthz');
      const data = await r.json();
      if (data.status === 'ok') {
        status.textContent = 'ready';
        status.className = 'status ok';
      } else {
        status.textContent = 'degraded';
        status.className = 'status bad';
      }
    } catch (e) {
      status.textContent = 'offline';
      status.className = 'status bad';
    }
  }

  async function send(message) {
    append('user', message);
    sendBtn.disabled = true;
    try {
      const r = await fetch('/v1/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: sessionId,
          message: message,
          language: 'auto',
        }),
      });
      if (!r.ok) {
        throw new Error('HTTP ' + r.status);
      }
      const data = await r.json();
      sessionId = data.session_id;
      append('bot', data.reply);
      if (!data.grounded) {
        append('sys', '(answer not found in lab knowledge base)');
      }
    } catch (err) {
      append('sys', 'Network error: ' + err.message);
    } finally {
      sendBtn.disabled = false;
      q.focus();
    }
  }

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const message = q.value.trim();
    if (!message) return;
    q.value = '';
    send(message);
  });

  checkHealth();
  setInterval(checkHealth, 15000);
  q.focus();
})();
