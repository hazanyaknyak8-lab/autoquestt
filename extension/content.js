// content.js — runs on discord.com
// Two jobs:
//   1. Passive poll: check chrome.storage for a pending link job (legacy / fallback)
//   2. Active: respond to background SW "do_link" message → grab token → POST

const ENDPOINT = "https://erzaautoquest.vercel.app/api/link";

function getToken() {
  try {
    if (typeof window.webpackChunkdiscord_app === "undefined") return null;
    const req = window.webpackChunkdiscord_app.push([[Symbol()], {}, r => r]);
    window.webpackChunkdiscord_app.pop();
    for (const id in req.c) {
      const m = req.c[id]?.exports;
      if (!m) continue;
      for (const cand of [m, m.A, m.Ay, m.ZP, m.default]) {
        if (cand && typeof cand.getToken === "function") {
          const t = cand.getToken();
          if (t) return t;
        }
      }
    }
  } catch (_) {}
  return null;
}

async function doLink(state, endpoint) {
  // Retry up to ~10s for webpack to be ready
  let token = null;
  for (let i = 0; i < 7; i++) {
    token = getToken();
    if (token) break;
    await new Promise(r => setTimeout(r, 1500));
  }
  if (!token) return { ok: false, error: "Could not get token — are you logged in to Discord?" };

  try {
    const r = await fetch(endpoint || ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ state, token }),
    });
    const d = await r.json();
    if (d.ok) {
      chrome.runtime.sendMessage({ type: "linked_ok" });
      return { ok: true };
    }
    return { ok: false, error: d.error || "unknown" };
  } catch (e) {
    return { ok: false, error: String(e) };
  }
}

// Listen for background SW messages
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "do_link") {
    doLink(msg.state, msg.endpoint).then(sendResponse);
    return true; // async
  }
});
