// content_vercel.js — runs on erzaautoquest.vercel.app/link.html
// Sets the detection flag and bridges events to the background SW.

// 1. Signal to link.html that the extension is present
window.__erzaExtension = true;

// Also fire a DOM event in case the page already checked before this ran
window.dispatchEvent(new CustomEvent("erza:extension_ready"));

// 2. Listen for link requests from link.html
window.addEventListener("erza:link_request", async (e) => {
  const { state, endpoint } = e.detail;
  try {
    const result = await chrome.runtime.sendMessage({
      type: "link_request",
      state,
      endpoint,
    });
    window.dispatchEvent(new CustomEvent("erza:link_result", { detail: result }));
  } catch (err) {
    window.dispatchEvent(new CustomEvent("erza:link_result", {
      detail: { ok: false, error: err.message }
    }));
  }
});

// 3. Listen for success broadcast from background SW
chrome.runtime.onMessage.addListener((msg) => {
  if (msg.type === "linked_ok") {
    window.dispatchEvent(new CustomEvent("erza:link_result", { detail: { ok: true } }));
  }
});
