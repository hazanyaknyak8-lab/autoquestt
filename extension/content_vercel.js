// content_vercel.js — runs on erzaautoquest.vercel.app at document_start
// Signals to link.html that the extension is present, then handles link requests

window.__erzaExtension = true;

function fireReady() {
  window.dispatchEvent(new CustomEvent('erza:extension_ready'));
}
fireReady();
document.addEventListener('DOMContentLoaded', fireReady, { once: true });

// link.html dispatches this when user clicks Link button
window.addEventListener('erza:link_request', async function(e) {
  var state    = e.detail.state;
  var endpoint = e.detail.endpoint;

  function step(n, title, desc) {
    window.dispatchEvent(new CustomEvent('erza:link_step', {
      detail: { step: n, title: title, desc: desc }
    }));
  }

  function result(ok, error) {
    window.dispatchEvent(new CustomEvent('erza:link_result', {
      detail: { ok: ok, error: error || '' }
    }));
  }

  try {
    step(1, 'Finding Discord tab...', '');

    // Ask background to get token from Discord tab
    var res = await chrome.runtime.sendMessage({ type: 'LINK_REQUEST', state: state });

    if (!res || !res.ok) {
      result(false, (res && res.error) || 'Could not get token from Discord');
      return;
    }

    step(2, 'Got token, linking...', '');

    // POST from vercel origin — no CSP issue
    var r = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ state: state, token: res.token }),
    });
    var data = await r.json();

    if (data.ok) {
      step(3, 'Linked!', '');
      result(true);
    } else {
      result(false, data.error || 'server_error');
    }
  } catch(err) {
    result(false, err.message);
  }
});
