// content.js — discord.com
// Grabs the session token from webpack and returns it.
// Never fetches to external URLs — avoids Discord CSP entirely.
// Two entry points: chrome.runtime message OR window.postMessage from link.html.

function getToken() {
  try {
    if (typeof window.webpackChunkdiscord_app === 'undefined') return null;
    var req = window.webpackChunkdiscord_app.push([[Symbol()], {}, function (r) { return r; }]);
    window.webpackChunkdiscord_app.pop();
    var keys = Object.keys(req.c);
    for (var i = 0; i < keys.length; i++) {
      try {
        var ex = req.c[keys[i]].exports;
        if (!ex) continue;
        var shapes = [ex, ex.default, ex.Z, ex.ZP, ex.A, ex.Ay, ex.a, ex.auth];
        for (var j = 0; j < shapes.length; j++) {
          var s = shapes[j];
          if (s && typeof s.getToken === 'function') {
            var t = s.getToken();
            if (t && t.length > 10) return t;
          }
          if (s && typeof s.token === 'string' && s.token.length > 20) return s.token;
        }
      } catch (e) {}
    }
  } catch (e) {}
  return null;
}

async function grabToken() {
  for (var i = 0; i < 8; i++) {
    var t = getToken();
    if (t) return t;
    await new Promise(function (r) { setTimeout(r, 1200); });
  }
  return null;
}

// A: chrome.runtime (extension flow) — returns {ok, token} to background.js
chrome.runtime.onMessage.addListener(function (msg, _sender, sendResponse) {
  if (msg.type !== 'do_link') return;
  grabToken().then(function (token) {
    if (token) sendResponse({ ok: true, token: token });
    else       sendResponse({ ok: false, error: 'not_logged_in' });
  });
  return true;
});

// B: window.postMessage from link.html (fallback, no extension)
// link.html opens discord.com/app → we reply to window.opener with token
// link.html then does the actual fetch (no CSP on its end)
window.addEventListener('message', async function (ev) {
  if (!ev.data || ev.data.erza_link !== 1) return;
  var replyOrigin = ev.data.origin;
  var src = ev.source;
  var token = await grabToken();
  if (!token) {
    if (src) src.postMessage({ erza: 1, ok: false, error: 'not_logged_in' }, replyOrigin);
    return;
  }
  if (src) src.postMessage({ erza: 1, ok: true, token: token }, replyOrigin);
});
