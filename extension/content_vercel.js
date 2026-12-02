// content_vercel.js — runs on erzaautoquest.vercel.app/link.html at document_start

window.__erzaExtension = true;
window.dispatchEvent(new CustomEvent('erza:extension_ready'));
document.addEventListener('DOMContentLoaded', function () {
  window.dispatchEvent(new CustomEvent('erza:extension_ready'));
}, { once: true });

// link.html fires erza:link_request → we ask the background SW for the token
// → SW → content.js on discord.com grabs token → SW sends it back here
// → we fire erza:link_result with the token so link.html can POST to /api/link
window.addEventListener('erza:link_request', async function (e) {
  const { state, endpoint } = e.detail;
  try {
    const result = await chrome.runtime.sendMessage({
      type: 'link_request',
      state,
      endpoint,
    });

    if (!result.ok) {
      window.dispatchEvent(new CustomEvent('erza:link_result', { detail: result }));
      return;
    }

    // We have the token — do the fetch HERE (same origin as link.html, no CSP)
    const r = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ state, token: result.token }),
    });
    const data = await r.json();
    if (data.ok) {
      chrome.runtime.sendMessage({ type: 'linked_ok' });
      window.dispatchEvent(new CustomEvent('erza:link_result', { detail: { ok: true } }));
    } else {
      window.dispatchEvent(new CustomEvent('erza:link_result', {
        detail: { ok: false, error: data.error || 'server_error' },
      }));
    }
  } catch (err) {
    window.dispatchEvent(new CustomEvent('erza:link_result', {
      detail: { ok: false, error: err.message },
    }));
  }
});

chrome.runtime.onMessage.addListener(function (msg) {
  if (msg.type === 'linked_ok') {
    window.dispatchEvent(new CustomEvent('erza:link_result', { detail: { ok: true } }));
  }
});
