// 在 offscreen 页面中保持 WebSocket 长连接
const WS_URL = "ws://127.0.0.1:19527";
let ws = null;

function connect() {
  if (ws && ws.readyState === WebSocket.OPEN) return;
  try {
    ws = new WebSocket(WS_URL);
    ws.onopen = () => {
      console.log("[采集助手] WebSocket 已连接");
      chrome.runtime.sendMessage({type: "ws_connected"});
    };
    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      handleCommand(msg);
    };
    ws.onclose = () => {
      console.warn("[采集助手] 断开，3秒后重连");
      ws = null;
      setTimeout(connect, 3000);
    };
    ws.onerror = () => {};
  } catch (e) {
    setTimeout(connect, 3000);
  }
}

async function handleCommand(msg) {
  // 通过 background.js 中转（offscreen 无 tabs 权限）
  chrome.runtime.sendMessage(msg, (resp) => {
    if (resp) {
      ws.send(JSON.stringify({type: "response", id: msg.id, ...resp}));
    } else {
      ws.send(JSON.stringify({type: "response", id: msg.id, error: "中转失败"}));
    }
  });
}

chrome.runtime.onMessage.addListener((msg) => {
  if (msg.type === "start") connect();
});

connect();
