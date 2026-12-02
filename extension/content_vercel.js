// content_vercel.js — runs on erzaautoquest.vercel.app/link.html
// Runs at document_start so __erzaExtension is set before the page script checks it.

window.__erzaExtension = true;

// Fire event for the page script (runs before DOMContentLoaded so dispatch after a tick)
document.addEventListener('DOMContentLoaded', function(){
  window.dispatchEvent(new CustomEvent('erza:extension_ready'));
}, { once: true });
// Also fire immediately in case link.html checked after load
window.dispatchEvent(new CustomEvent('erza:extension_ready'));

// Bridge link requests → background SW
window.addEventListener('erza:link_request', async function(e){
  var detail = e.detail;
  try {
    var result = await chrome.runtime.sendMessage({
      type: 'link_request',
      state: detail.state,
      endpoint: detail.endpoint,
    });
    window.dispatchEvent(new CustomEvent('erza:link_result', { detail: result }));
  } catch(err) {
    window.dispatchEvent(new CustomEvent('erza:link_result', {
      detail: { ok: false, error: err.message }
    }));
  }
});

// Listen for success from background SW
chrome.runtime.onMessage.addListener(function(msg){
  if (msg.type === 'linked_ok') {
    window.dispatchEvent(new CustomEvent('erza:link_result', { detail: { ok: true } }));
  }
});
