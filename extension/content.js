const BRIDGE = "http://127.0.0.1:19527";

// 每 1 秒轮询 Python 服务器
(async function poll() {
  while (true) {
    try {
      const resp = await fetch(BRIDGE + "/poll", {method: "POST"});
      const cmd = await resp.json();
      if (cmd && cmd.action) {
        let result;
        try {
          switch (cmd.action) {
            case "getPageText":
              result = {text: document.body.innerText, url: location.href};
              break;
            case "getProfileHtml":
              result = {html: document.documentElement.outerHTML, url: location.href};
              break;
            case "scrollDown":
              window.scrollBy(0, cmd.pixels || 600 + Math.random() * 400);
              result = {done: true};
              break;
            case "navigate":
              location.href = cmd.url;
              result = {done: true};
              break;
            case "evaluate":
              result = {result: eval(cmd.code)};
              break;
            default:
              result = {error: "unknown action"};
          }
        } catch (e) {
          result = {error: e.message};
        }
        await fetch(BRIDGE + "/result", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({id: cmd.id, ...result})
        });
      }
    } catch (e) {}
    await new Promise(r => setTimeout(r, 1000));
  }
})();

// 心跳
setInterval(() => {
  fetch(BRIDGE + "/ping", {method: "POST"}).catch(() => {});
}, 5000);
fetch(BRIDGE + "/ping", {method: "POST"}).catch(() => {});
