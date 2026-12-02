// background.js — service worker
// Extension flow:
//   link.html → erza:link_request → content_vercel.js → SW "link_request"
//   → find/open discord.com tab → content.js grabs token → returns token to SW
//   → SW sends token back to content_vercel.js → link.html does the fetch itself
//
// The fetch to /api/link ALWAYS happens in link.html. Never on discord.com.
// This keeps us clear of Discord's CSP entirely.

async function findOrOpenDiscordTab() {
  const tabs = await chrome.tabs.query({ url: 'https://discord.com/*' });
  if (tabs.length) return tabs.find(t => t.active) || tabs[0];

  // Open discord.com/app and wait for it to finish loading
  const tab = await chrome.tabs.create({ url: 'https://discord.com/app', active: false });
  for (let i = 0; i < 30; i++) {
    await new Promise(r => setTimeout(r, 500));
    const t = await chrome.tabs.get(tab.id);
    if (t.status === 'complete') return t;
  }
  return tab; // return anyway, content.js will retry internally
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === 'link_request') {
    (async () => {
      let discordTab;
      try {
        discordTab = await findOrOpenDiscordTab();
      } catch (e) {
        sendResponse({ ok: false, error: 'Could not open Discord tab: ' + e.message });
        return;
      }

      // Try sending to content.js
      let result;
      try {
        result = await chrome.tabs.sendMessage(discordTab.id, {
          type: 'do_link',
          state: msg.state,
          endpoint: msg.endpoint,
        });
      } catch (e) {
        // Content script not injected yet — inject programmatically and retry once
        try {
          await chrome.scripting.executeScript({
            target: { tabId: discordTab.id },
            files: ['content.js'],
          });
          await new Promise(r => setTimeout(r, 1000));
          result = await chrome.tabs.sendMessage(discordTab.id, {
            type: 'do_link',
            state: msg.state,
            endpoint: msg.endpoint,
          });
        } catch (e2) {
          sendResponse({ ok: false, error: 'Could not reach Discord tab: ' + e2.message });
          return;
        }
      }

      // result = { ok, token } or { ok, error }
      // Send token back to content_vercel.js → link.html does the fetch
      sendResponse(result);
    })();
    return true;
  }

  if (msg.type === 'linked_ok') {
    chrome.tabs.query({ url: 'https://erzaautoquest.vercel.app/*' }, (tabs) => {
      tabs.forEach(t => chrome.tabs.sendMessage(t.id, { type: 'linked_ok' }).catch(() => {}));
    });
  }
});
