"""Chrome 扩展通信桥 — HTTP 服务端

content.js 将页面文本通过 HTTP POST 推送给此服务器。
提供 Playwright page 兼容接口供 xhs_profile.py 调用。
"""
import json
import logging
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler

logger = logging.getLogger("chrome_bridge")

# 全局状态
_last_text = ""
_last_html = ""
_last_url = ""
_connected = False
_last_ping = 0


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        global _last_text, _last_html, _last_url, _connected, _last_ping
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length)) if length else {}
        action = body.get("action", "")

        if action == "ping":
            _connected = True
            _last_ping = time.time()
            resp = {"ok": True}

        elif action == "page_text":
            _last_text = body.get("text", "")
            _last_url = body.get("url", "")
            _connected = True
            resp = {"ok": True}

        elif action == "page_html":
            _last_html = body.get("html", "")
            _last_url = body.get("url", "")
            _connected = True
            resp = {"ok": True}

        else:
            resp = {"error": f"unknown action: {action}"}

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(resp).encode())

    def do_GET(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def log_message(self, fmt, *args):
        pass  # 静默


class ChromeBridge:
    """与 Chrome 扩展通信的 HTTP 桥 — 兼容 Playwright page 接口"""

    def __init__(self, host="127.0.0.1", port=19527):
        self.host = host
        self.port = port
        self._server = None

    def start(self):
        self._server = HTTPServer((self.host, self.port), _Handler)
        t = threading.Thread(target=self._server.serve_forever, daemon=True)
        t.start()
        logger.info("扩展桥已启动: http://%s:%d", self.host, self.port)
        # 等扩展心跳（最多30秒）
        for _ in range(60):
            if _connected:
                logger.info("扩展已连接")
                break
            time.sleep(0.5)
        else:
            logger.warning("等待扩展连接超时，请确认扩展已加载并在小红书页面中")
        return self

    # ── Playwright page 兼容接口 ──

    def inner_text(self, selector="body"):
        return _last_text

    def get_page_text(self):
        return _last_text

    def get_profile_html(self):
        return _last_html

    def goto(self, url, **kw):
        logger.info("导航请求暂存，请在 Chrome 中手动打开: %s", url)
        time.sleep(3)

    @property
    def url(self):
        return _last_url

    def query_selector_all(self, css):
        return []

    def evaluate(self, js, *args):
        return self.evaluate_js(js)

    def evaluate_js(self, code):
        # 当前页面已加载时，text/html 已包含 SSR 数据
        return None

    def scroll_down(self, px=None):
        pass

    def navigate(self, url):
        self.goto(url)

    def stop(self):
        if self._server:
            self._server.shutdown()
