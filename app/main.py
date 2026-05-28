"""小红书授权分析系统 — FastAPI 入口"""
import sys
import io
import os
from contextlib import asynccontextmanager
from pathlib import Path

# 仅在非测试环境下重封装 stdout（pytest 会替换 sys.stdout，导致 buffer 不存在）
if "PYTEST_CURRENT_TEST" not in os.environ:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from jinja2 import Environment, FileSystemLoader

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.config import TEMPLATES_DIR
from app.database import init_db
import app.config as cfg
from app.routers import auth, accounts, collection, analysis, influencers, settings


jinja_env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))


def _render(name: str, **context) -> str:
    """渲染 Jinja2 模板"""
    template = jinja_env.get_template(name)
    return template.render(**context)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()

    # 应用启动时清理过期授权 session
    from app.services.auth_service import AuthService
    AuthService.cleanup_expired_sessions()
    yield


app = FastAPI(title="小红书授权分析系统", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── 全局异常处理 ──────────────────────────────


class _APIError(Exception):
    """通用 API 错误（可携带状态码）"""
    def __init__(self, message: str, status_code: int = 500):
        self.message = message
        self.status_code = status_code


@app.exception_handler(_APIError)
async def api_error_handler(request: Request, exc: _APIError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    import logging
    logger = logging.getLogger("uvicorn")
    logger.exception("未捕获的服务器异常: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "服务器内部错误"})


# 注册路由
app.include_router(auth.router)
app.include_router(accounts.router)
app.include_router(collection.router)
app.include_router(analysis.router)
app.include_router(influencers.router)
app.include_router(settings.router)


@app.get("/")
def root():
    return RedirectResponse(url="/admin")


@app.get("/admin")
def admin_dashboard():
    html = _render("dashboard.html", active="dashboard")
    return HTMLResponse(html)


@app.get("/admin/accounts")
def admin_accounts():
    html = _render("accounts.html", active="accounts")
    return HTMLResponse(html)


@app.get("/admin/analysis")
def admin_analysis():
    html = _render("analysis.html", active="analysis")
    return HTMLResponse(html)


@app.get("/admin/scraper")
def admin_scraper():
    html = _render("scraper.html", active="scraper")
    return HTMLResponse(html)


@app.get("/admin/manual-analysis")
def admin_manual_analysis():
    html = _render("manual_analysis.html", active="manual_analysis")
    return HTMLResponse(html)
