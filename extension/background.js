// background.js — service worker
// Finds/opens a Discord tab, asks content_discord.js for the token, returns it

async function getDiscordTab() {
  // Try existing open Discord tabs first
  var tabs = await chrome.tabs.query({ url: 'https://discord.com/*' });
  if (tabs.length) {
    // Prefer active tab, else first
    return tabs.find(function(t) { return t.active; }) || tabs[0];
  }
  // Open discord.com/channels/@me and wait for load
  var tab = await chrome.tabs.create({ url: 'https://discord.com/channels/@me', active: false });
  for (var i = 0; i < 40; i++) {
    await new Promise(function(r) { setTimeout(r, 500); });
    try {
      var t = await chrome.tabs.get(tab.id);
      if (t.status === 'complete') return t;
    } catch(e) { break; }
  }
  return tab;
}

async function getTokenFromTab(tabId) {
  // Try messaging existing content script first
  try {
    return await chrome.tabs.sendMessage(tabId, { type: 'GET_TOKEN' });
  } catch(e) {}

  // Inject content script if not running
  try {
    await chrome.scripting.executeScript({
      target: { tabId: tabId },
      files: ['content_discord.js'],
      world: 'MAIN',
    });
    await new Promise(function(r) { setTimeout(r, 1200); });
    return await chrome.tabs.sendMessage(tabId, { type: 'GET_TOKEN' });
  } catch(e) {
    return { ok: false, error: 'inject_failed: ' + e.message };
  }
}

chrome.runtime.onMessage.addListener(function(msg, _sender, sendResponse) {
  if (msg.type !== 'LINK_REQUEST') return;

  (async function() {
    var tab;
    try {
      tab = await getDiscordTab();
    } catch(e) {
      sendResponse({ ok: false, error: 'Could not open Discord: ' + e.message });
      return;
    }

    // Small wait if tab was just created
    if (tab.status !== 'complete') {
      await new Promise(function(r) { setTimeout(r, 2000); });
    }

    var res = await getTokenFromTab(tab.id);
    sendResponse(res);
  })();

  return true; // async sendResponse
});
