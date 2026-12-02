// background.js — service worker

async function findOrOpenDiscordTab() {
  var tabs = await chrome.tabs.query({ url: 'https://discord.com/*' });
  if (tabs.length) return tabs.find(function (t) { return t.active; }) || tabs[0];

  var tab = await chrome.tabs.create({ url: 'https://discord.com/app', active: false });
  for (var i = 0; i < 30; i++) {
    await new Promise(function (r) { setTimeout(r, 500); });
    var t = await chrome.tabs.get(tab.id);
    if (t.status === 'complete') return t;
  }
  return tab;
}

chrome.runtime.onMessage.addListener(function (msg, sender, sendResponse) {
  if (msg.type === 'link_request') {
    (async function () {
      var discordTab;
      try {
        discordTab = await findOrOpenDiscordTab();
      } catch (e) {
        sendResponse({ ok: false, error: 'Could not open Discord: ' + e.message });
        return;
      }

      var result;
      try {
        result = await chrome.tabs.sendMessage(discordTab.id, { type: 'do_link' });
      } catch (e) {
        // inject content.js if not yet running
        try {
          await chrome.scripting.executeScript({ target: { tabId: discordTab.id }, files: ['content.js'] });
          await new Promise(function (r) { setTimeout(r, 1000); });
          result = await chrome.tabs.sendMessage(discordTab.id, { type: 'do_link' });
        } catch (e2) {
          sendResponse({ ok: false, error: 'Could not reach Discord tab: ' + e2.message });
          return;
        }
      }
      sendResponse(result);
    })();
    return true;
  }

  if (msg.type === 'linked_ok') {
    chrome.tabs.query({ url: 'https://erzaautoquest.vercel.app/*' }, function (tabs) {
      tabs.forEach(function (t) { chrome.tabs.sendMessage(t.id, { type: 'linked_ok' }).catch(function(){}); });
    });
  }
});
