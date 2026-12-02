// content_discord.js — runs on discord.com in MAIN world
// MAIN world = access to real window.webpackChunkdiscord_app
// No fetch to external here — just grabs token and sends to background via chrome.runtime

function getToken() {
  try {
    if (typeof window.webpackChunkdiscord_app === 'undefined') return null;
    var req = window.webpackChunkdiscord_app.push([[Symbol()], {}, function(r) { return r; }]);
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
            try { var t = s.getToken(); if (t && t.length > 10) return t; } catch(e) {}
          }
          if (s && typeof s.token === 'string' && s.token.length > 20) return s.token;
        }
      } catch(e) {}
    }
  } catch(e) {}
  return null;
}

async function grabToken() {
  for (var i = 0; i < 10; i++) {
    var t = getToken();
    if (t) return t;
    await new Promise(function(r) { setTimeout(r, 800); });
  }
  return null;
}

// Listen for message from background
chrome.runtime.onMessage.addListener(function(msg, _sender, sendResponse) {
  if (msg.type !== 'GET_TOKEN') return;
  grabToken().then(function(token) {
    if (token) sendResponse({ ok: true, token: token });
    else       sendResponse({ ok: false, error: 'not_logged_in' });
  });
  return true; // async
});
