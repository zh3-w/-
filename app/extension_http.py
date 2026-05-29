"""Chrome 扩展 HTTP 通信 — 简单 HTTP 服务端"""
import json
import logging
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler

logger = logging.getLogger("extension_http")

_pending_cmd = None
_pending_id = None
_last_result = None
_last_result_id = None
_connected = False
_last_ping = 0


class _Handler(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_OPTIONS(self):
        self._cors()

    def do_GET(self):
        global _connected, _last_ping
        if self.path == "/ping":
            _connected = True
            _last_ping = time.time()
            self._cors()
            self.wfile.write(b'{"status":"ok"}')
        else:
            self._cors()

    def do_POST(self):
        global _connected, _last_ping, _pending_cmd, _pending_id, _last_result, _last_result_id
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length)) if length else {}

        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Type", "application/json")
        self.end_headers()

        if self.path == "/ping":
            _connected = True
            _last_ping = time.time()
            self.wfile.write(b'{"status":"ok"}')
        elif self.path == "/poll":
            # 返回待处理命令
            cmd = _pending_cmd
            _pending_cmd = None
            self.wfile.write(json.dumps(cmd or {}).encode())
        elif self.path == "/result":
            _last_result = body
            _last_result_id = body.get("id", "")
            self.wfile.write(b'{"status":"ok"}')

    def log_message(self, format, *args):
        pass


def start_server(port=19527):
    global _server
    try:
        _server = HTTPServer(("127.0.0.1", port), _Handler)
        _server.allow_reuse_address = True
        t = threading.Thread(target=_server.serve_forever, daemon=True)
        t.start()
        logger.info("扩展 HTTP 服务已启动: http://127.0.0.1:%d", port)
    except OSError:
        logger.warning("扩展 HTTP 服务端口 %d 被占用，跳过", port)


def send_cmd(action, **params):
    """发送命令给扩展（轮询模式）"""
    global _pending_cmd, _pending_id, _last_result, _last_result_id
    import uuid
    cmd_id = str(uuid.uuid4())[:8]
    _pending_cmd = {"id": cmd_id, "action": action, **params}
    _pending_id = cmd_id
    _last_result = None
    # 等待扩展轮询取走命令并返回结果
    deadline = time.time() + 30
    while time.time() < deadline:
        if _last_result and _last_result_id == cmd_id:
            res = _last_result
            _last_result = None
            if "error" in res and res["error"]:
                raise RuntimeError(str(res["error"]))
            return res
        time.sleep(0.5)
    raise TimeoutError(f"命令 {action} 超时")


def is_connected():
    global _connected, _last_ping
    return _connected and (time.time() - _last_ping < 10)
