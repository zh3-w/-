// Service Worker — offscreen 管理 + 消息中转
async function ensureOffscreen() {
  const clients = await chrome.offscreen?.hasDocument?.();
  if (!clients) {
    await chrome.offscreen.createDocument({
      url: "offscreen.html",
      reasons: ["BLOBS"],
      justification: "保持 WebSocket 连接"
    });
  }
}

// 中转 offscreen → 标签页 → offscreen
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (sender.url?.includes("offscreen.html")) {
    // 来自 offscreen，转发到当前标签页
    chrome.tabs.query({active: true, currentWindow: true}, (tabs) => {
      if (!tabs.length) {
        sendResponse({error: "no tab"});
        return;
      }
      chrome.tabs.sendMessage(tabs[0].id, msg, (resp) => {
        sendResponse(resp || {error: "no response"});
      });
    });
    return true; // 保持异步
  }
});

chrome.runtime.onStartup.addListener(ensureOffscreen);
chrome.runtime.onInstalled.addListener(ensureOffscreen);
ensureOffscreen();
