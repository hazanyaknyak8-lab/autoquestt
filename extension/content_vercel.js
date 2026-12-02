// content_vercel.js — erzaautoquest.vercel.app — document_start

window.__erzaExtension = true;
window.dispatchEvent(new CustomEvent('erza:extension_ready'));
document.addEventListener('DOMContentLoaded', function () {
  window.dispatchEvent(new CustomEvent('erza:extension_ready'));
}, { once: true });

window.addEventListener('erza:link_request', async function (e) {
  var state    = e.detail.state;
  var endpoint = e.detail.endpoint;

  function step(n, title, desc) {
    window.dispatchEvent(new CustomEvent('erza:link_step', { detail: { step: n, title: title, desc: desc } }));
  }

  try {
    step(1, 'Opening Discord...', '');

    var result = await chrome.runtime.sendMessage({
      type: 'link_request',
      state: state,
      endpoint: endpoint,
    });

    if (!result || !result.ok) {
      window.dispatchEvent(new CustomEvent('erza:link_result', {
        detail: { ok: false, error: (result && result.error) || 'extension_error' },
      }));
      return;
    }

    step(2, 'Got token', 'Sending to server...');

    // fetch happens HERE on vercel origin — no Discord CSP issue
    var r = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ state: state, token: result.token }),
    });
    var data = await r.json();

    if (data.ok) {
      chrome.runtime.sendMessage({ type: 'linked_ok' });
      step(3, 'Linked!', '');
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
