// content.js — runs on discord.com
// Two entry points:
//   A) chrome.runtime message "do_link"  — triggered by background.js (extension flow)
//   B) window.postMessage {erza_link:1}  — triggered by link.html opening this tab (no-extension flow)
// In both cases: grab token, postMessage result back to window.opener (link.html).
// The fetch to /api/link happens in link.html, NOT here — avoids Discord's CSP entirely.

function getToken() {
  try {
    if (typeof window.webpackChunkdiscord_app === 'undefined') return null;
    const req = window.webpackChunkdiscord_app.push([[Symbol()], {}, r => r]);
    window.webpackChunkdiscord_app.pop();
    for (const id in req.c) {
      const m = req.c[id]?.exports;
      if (!m) continue;
      for (const cand of [m, m.default, m.Z, m.ZP, m.A, m.Ay, m.a, m.auth]) {
        if (cand && typeof cand.getToken === 'function') {
          const t = cand.getToken();
          if (t && t.length > 10) return t;
        }
        if (cand && typeof cand.token === 'string' && cand.token.length > 20) return cand.token;
      }
    }
  } catch (_) {}
  return null;
}

async function grabToken(retries = 8, interval = 1200) {
  for (let i = 0; i < retries; i++) {
    const t = getToken();
    if (t) return t;
    await new Promise(r => setTimeout(r, interval));
  }
  return null;
}

// ── A: postMessage from link.html (window.opener) ───────────────────────────
// link.html opens discord.com/app → this content script picks up the message
// and replies to window.opener. No cross-origin fetch needed anywhere.
window.addEventListener('message', async function handler(ev) {
  // only accept from our vercel origin
  if (!ev.data || ev.data.erza_link !== 1) return;
  const replyOrigin = ev.data.origin; // e.g. https://erzaautoquest.vercel.app

  const token = await grabToken();
  if (!token) {
    ev.source?.postMessage({ erza: 1, ok: false, error: 'not_logged_in' }, replyOrigin);
    return;
  }
  ev.source?.postMessage({ erza: 1, ok: true, token }, replyOrigin);
  window.removeEventListener('message', handler);
});

// ── B: chrome.runtime message from background.js (extension flow) ───────────
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type !== 'do_link') return;

  grabToken().then(token => {
    if (!token) {
      sendResponse({ ok: false, error: 'Could not get token — are you logged in?' });
      return;
    }
    // Send token back to background.js; link.html does the actual fetch
    sendResponse({ ok: true, token });
  });
  return true; // async
});
