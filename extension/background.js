// background.js — service worker
// Bridges link.html (vercel) ↔ discord.com content script.
// link.html fires erza:link_request → content_vercel.js → SW message → discord.com content.js → grabs token → POSTs → link.html gets result

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === "link_request") {
    // Find discord.com tabs
    chrome.tabs.query({ url: "https://discord.com/*" }, async (tabs) => {
      if (!tabs.length) {
        sendResponse({ ok: false, error: "Discord tab not found — open discord.com first" });
        return;
      }
      // Try the first active discord.com tab
      const tab = tabs.find(t => t.active) || tabs[0];
      try {
        const result = await chrome.tabs.sendMessage(tab.id, {
          type: "do_link",
          state: msg.state,
          endpoint: msg.endpoint,
        });
        sendResponse(result);
      } catch (e) {
        sendResponse({ ok: false, error: "Could not reach Discord tab: " + e.message });
      }
    });
    return true; // keep channel open for async response
  }

  if (msg.type === "linked_ok") {
    // Notify all vercel tabs that linking succeeded
    chrome.tabs.query({ url: "https://erzaautoquest.vercel.app/*" }, (tabs) => {
      tabs.forEach(t => {
        chrome.tabs.sendMessage(t.id, { type: "linked_ok" }).catch(() => {});
      });
    });
  }
});
