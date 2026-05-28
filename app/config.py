"""小红书授权分析系统 — 配置"""
import os
import threading
from pathlib import Path

# 路径
BASE_DIR = Path(__file__).resolve().parent.parent
STATES_DIR = BASE_DIR / "states"
OUTPUT_DIR = BASE_DIR / "output"
TEMPLATES_DIR = BASE_DIR / "app" / "templates"

STATES_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# 数据库
DATABASE_URL = f"sqlite:///{BASE_DIR / 'app.db'}"

# 服务器
HOST = "0.0.0.0"
PORT = 8000

# Playwright 配置（复用现有采集工具的参数）
VIEWPORT = {"width": 1280, "height": 720}
LOCALE = "zh-CN"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)

PAGE_TIMEOUT = 30000
AFTER_LOAD_DELAY = 4
SEARCH_DELAY = 4
LOGIN_TIMEOUT = 180  # 登录超时（秒）— 3分钟足够扫码
QR_POLL_INTERVAL = 2  # QR 状态轮询间隔（秒）
AUTH_EXPIRE_MINUTES = 30  # 授权链接有效期

# 采集 — 频率控制（风控核心参数）
NOTE_DELAY = 12.0               # 笔记间基准间隔（秒），含随机抖动后实际 ≈7-17s
# [DEPRECATED] 正文提取已关闭（fetch_content=False），此参数不再生效。保留定义避免引用报错。
NOTE_DELAY_JITTER = 0.4         # 笔记间隔抖动比例
# [DEPRECATED] 正文提取已关闭（fetch_content=False），此参数不再生效。保留定义避免引用报错。
MAX_CONTENT_NOTES = 15          # 单次采集最多获取正文的笔记数
BATCH_ACCOUNT_DELAY_MIN = 120   # 账号间最小间隔（秒）= 2 分钟
BATCH_ACCOUNT_DELAY_MAX = 300   # 账号间最大间隔（秒）= 5 分钟
MAX_RETRIES = 1
API_BACKFILL_DELAY = 4.0        # API 补充请求间隔（秒）

# 滚动加载
MAX_SCROLL_ATTEMPTS = 5           # 最大滚动次数
SCROLL_PAUSE = 3.0                # 滚动后等待（秒）

# 采集模式 — True=无头静默，False=可见窗口（验证码时可手动处理）
COLLECT_HEADLESS = False

# 全局浏览器实例（懒加载 — 首次调用时通过 CDP 连接系统 Edge）
_global_browser = None
_global_page = None
_global_context = None
_global_pw = None
_global_connected = False


_ensure_lock = threading.Lock()


def ensure_global_browser():
    """确保已连接到 Edge CDP，未连接时自动尝试一次（线程安全）"""
    global _global_connected, _global_browser, _global_page, _global_context, _global_pw
    with _ensure_lock:
        if _global_connected and _global_page is not None:
            # 验证 page 仍可用
            try:
                _global_page.url
                return
            except Exception:
                _global_connected = False  # page 已失效，重新连接
        from playwright.sync_api import sync_playwright
        try:
            _pw = sync_playwright().__enter__()
            _global_browser = _pw.chromium.connect_over_cdp("http://127.0.0.1:9222")
            contexts = _global_browser.contexts
            if contexts:
                _global_context = contexts[0]
                pages = _global_context.pages
                _global_page = pages[0] if pages else _global_context.new_page()
            else:
                _global_context = _global_browser.new_context()
                _global_page = _global_context.new_page()
            _global_page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {get: () => false});
            """)
            _global_pw = _pw
            _global_connected = True
            import logging
            logging.getLogger("xhs_profile").info("已连接到 Edge 浏览器")
        except Exception as e:
            raise RuntimeError(
                f"无法连接 Edge CDP ({e})。请先运行: "
                f'start "" "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe" --remote-debugging-port=9222'
            )

# 分析
ANALYSIS_TOP_N = 20  # 关键词/标签 TOP N

# Obscura 轻量级浏览器（可选，优先用项目目录下的，回退到 Windows 路径）
OBSCURA_CANDIDATES = [
    str(BASE_DIR / "obscura"),                              # Linux: ./obscura
    str(BASE_DIR / "obscura.exe"),                          # Windows: ./obscura.exe
    "E:/obscura/obscura.exe",                               # Windows 备选
]
OBSCURA_PATH = next((p for p in OBSCURA_CANDIDATES if Path(p).exists()), "")

# AI 分析 API
AI_API_PROVIDER = os.getenv("AI_API_PROVIDER", "deepseek")  # deepseek / claude
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = "https://api.deepseek.com/v1/chat/completions"
CLAUDE_API_KEY = os.getenv("CLAUDE_API_KEY", "")
CLAUDE_API_URL = "https://api.anthropic.com/v1/messages"
AI_ANALYSIS_MODEL = os.getenv("AI_ANALYSIS_MODEL", "deepseek-chat")
