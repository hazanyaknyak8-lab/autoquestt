// background.js — service worker
// Bridges link.html (vercel) ↔ discord.com content script.

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === "link_request") {
    chrome.tabs.query({ url: "https://discord.com/*" }, async (tabs) => {
      let discordTab = tabs.find(t => t.active) || tabs[0];

      if (!discordTab) {
        // No discord tab open — open one, wait for it to load, then inject
        try {
          const newTab = await chrome.tabs.create({ url: "https://discord.com/app", active: false });
          // Poll until tab is ready (up to 15s)
          let ready = false;
          for (let i = 0; i < 30; i++) {
            await new Promise(r => setTimeout(r, 500));
            const tab = await chrome.tabs.get(newTab.id);
            if (tab.status === "complete") { ready = true; break; }
          }
          if (!ready) {
            sendResponse({ ok: false, error: "Discord tab took too long to load" });
            return;
          }
          discordTab = await chrome.tabs.get(newTab.id);
        } catch (e) {
          sendResponse({ ok: false, error: "Could not open Discord tab: " + e.message });
          return;
        }
      }

      try {
        const result = await chrome.tabs.sendMessage(discordTab.id, {
          type: "do_link",
          state: msg.state,
          endpoint: msg.endpoint,
        });
        sendResponse(result);
      } catch (e) {
        // Content script not injected yet — inject it programmatically then retry
        try {
          await chrome.scripting.executeScript({
            target: { tabId: discordTab.id },
            files: ["content.js"],
          });
          await new Promise(r => setTimeout(r, 800));
          const result = await chrome.tabs.sendMessage(discordTab.id, {
            type: "do_link",
            state: msg.state,
            endpoint: msg.endpoint,
          });
          sendResponse(result);
        } catch (e2) {
          sendResponse({ ok: false, error: "Could not reach Discord tab: " + e2.message });
        }
      }
    });
    return true;
  }

  if (msg.type === "linked_ok") {
    chrome.tabs.query({ url: "https://erzaautoquest.vercel.app/*" }, (tabs) => {
      tabs.forEach(t => {
        chrome.tabs.sendMessage(t.id, { type: "linked_ok" }).catch(() => {});
      });
    });
  }
});
