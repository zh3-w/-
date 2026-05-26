"""小红书授权分析系统 — 配置"""
import os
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
