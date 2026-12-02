// background.js — service worker

const DISCORD_URL = 'https://discord.com/channels/@me';

// Token grabber script — injected directly into MAIN world via executeScript
// so it has access to window.webpackChunkdiscord_app
const TOKEN_SCRIPT = `
(function() {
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

  // Retry up to 10 times with 800ms gap
  var attempts = 0;
  function tryGet() {
    var t = getToken();
    if (t) { chrome.runtime.sendMessage({ type: 'TOKEN_RESULT', token: t }); return; }
    attempts++;
    if (attempts < 10) setTimeout(tryGet, 800);
    else chrome.runtime.sendMessage({ type: 'TOKEN_RESULT', token: null });
  }
  tryGet();
})();
`;

async function waitForTabLoad(tabId, maxWaitMs = 15000) {
  var start = Date.now();
  while (Date.now() - start < maxWaitMs) {
    try {
      var t = await chrome.tabs.get(tabId);
      if (t.status === 'complete') return true;
    } catch(e) { return false; }
    await new Promise(r => setTimeout(r, 300));
  }
  return false;
}

async function getOrOpenDiscordTab() {
  var tabs = await chrome.tabs.query({ url: 'https://discord.com/*' });
  if (tabs.length) {
    var active = tabs.find(t => t.active) || tabs[0];
    await waitForTabLoad(active.id, 5000);
    return active;
  }
  var tab = await chrome.tabs.create({ url: DISCORD_URL, active: false });
  await waitForTabLoad(tab.id, 20000);
  return tab;
}

async function grabTokenFromTab(tabId) {
  return new Promise(async (resolve) => {
    // Listen for TOKEN_RESULT message from injected script
    var listener = function(msg) {
      if (msg.type !== 'TOKEN_RESULT') return;
      chrome.runtime.onMessage.removeListener(listener);
      clearTimeout(timeout);
      if (msg.token) resolve({ ok: true, token: msg.token });
      else           resolve({ ok: false, error: 'not_logged_in' });
    };
    chrome.runtime.onMessage.addListener(listener);

    var timeout = setTimeout(() => {
      chrome.runtime.onMessage.removeListener(listener);
      resolve({ ok: false, error: 'timeout — make sure you are logged in to Discord' });
    }, 12000);

    // Inject token grabber directly into MAIN world
    try {
      await chrome.scripting.executeScript({
        target: { tabId: tabId },
        func: function() {
          // This runs in MAIN world via func injection
          if (typeof window.webpackChunkdiscord_app === 'undefined') {
            chrome.runtime.sendMessage({ type: 'TOKEN_RESULT', token: null });
            return;
          }
          try {
            var req = window.webpackChunkdiscord_app.push([[Symbol()], {}, function(r) { return r; }]);
            window.webpackChunkdiscord_app.pop();
            var token = null;
            var keys = Object.keys(req.c);
            for (var i = 0; i < keys.length && !token; i++) {
              try {
                var ex = req.c[keys[i]].exports;
                if (!ex) continue;
                var shapes = [ex, ex.default, ex.Z, ex.ZP, ex.A, ex.Ay, ex.a, ex.auth];
                for (var j = 0; j < shapes.length; j++) {
                  var s = shapes[j];
                  if (s && typeof s.getToken === 'function') {
                    try { var t = s.getToken(); if (t && t.length > 10) { token = t; break; } } catch(e) {}
                  }
                  if (s && typeof s.token === 'string' && s.token.length > 20) { token = s.token; break; }
                }
              } catch(e) {}
            }
            chrome.runtime.sendMessage({ type: 'TOKEN_RESULT', token: token });
          } catch(e) {
            chrome.runtime.sendMessage({ type: 'TOKEN_RESULT', token: null });
          }
        },
        world: 'MAIN',
      });
    } catch(e) {
      chrome.runtime.onMessage.removeListener(listener);
      clearTimeout(timeout);
      resolve({ ok: false, error: 'inject_failed: ' + e.message });
    }
  });
}

chrome.runtime.onMessage.addListener(function(msg, sender, sendResponse) {
  if (msg.type !== 'LINK_REQUEST') return;

  (async function() {
    var tab;
    try {
      tab = await getOrOpenDiscordTab();
    } catch(e) {
      sendResponse({ ok: false, error: 'Could not open Discord: ' + e.message });
      return;
    }

    // Extra wait if tab was just created
    await new Promise(r => setTimeout(r, 1000));

    var result = await grabTokenFromTab(tab.id);
    sendResponse(result);
  })();

  return true; // keep channel open for async sendResponse
});
