"""系统设置路由 — API 密钥等配置管理"""
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader
from sqlalchemy.orm import Session

from app.config import TEMPLATES_DIR
from app.database import get_db
from app.models import SystemConfig

logger = logging.getLogger("settings_router")

_jinja_env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))

router = APIRouter()


# ── 页面 ─────────────────────────────────────


@router.get("/admin/settings", response_class=HTMLResponse)
def settings_page():
    """系统设置页面"""
    html = _jinja_env.get_template("settings.html").render(active="settings")
    return HTMLResponse(html)


# ── API ──────────────────────────────────────


def _get_config(db: Session, key: str) -> str:
    """获取配置值"""
    entry = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    return entry.value if entry else ""


def _set_config(db: Session, key: str, value: str):
    """设置配置值"""
    entry = db.query(SystemConfig).filter(SystemConfig.key == key).first()
    if entry:
        entry.value = value
        entry.updated_at = datetime.now()
    else:
        entry = SystemConfig(key=key, value=value)
        db.add(entry)
    db.commit()


def get_ai_api_key(db: Session) -> dict:
    """获取 AI API 配置（供其他模块调用）"""
    provider = _get_config(db, "ai_api_provider") or "deepseek"
    key = _get_config(db, f"{provider}_api_key") or ""
    return {"provider": provider, "api_key": key}


@router.get("/api/settings")
def list_settings(db: Session = Depends(get_db)):
    """获取所有可读设置（不返回密钥原文，只返回是否已配置）"""
    keys = [
        "ai_api_provider",
        "deepseek_api_key",
        "claude_api_key",
        "deepseek_model",
        "claude_model",
    ]
    result = {}
    for key in keys:
        value = _get_config(db, key)
        if key.endswith("_api_key"):
            result[key] = bool(value)  # 只返回是否已配置
        else:
            result[key] = value
    # 默认值
    if not result["ai_api_provider"]:
        result["ai_api_provider"] = "deepseek"
    if not result["deepseek_model"]:
        result["deepseek_model"] = "deepseek-chat"
    if not result["claude_model"]:
        result["claude_model"] = "claude-sonnet-4-20250514"
    return result


@router.post("/api/settings")
def update_settings(body: dict, db: Session = Depends(get_db)):
    """更新设置"""
    allowed_keys = {
        "ai_api_provider", "deepseek_api_key", "claude_api_key",
        "deepseek_model", "claude_model",
    }
    updated = []
    for key, value in body.items():
        if key in allowed_keys:
            _set_config(db, key, str(value))
            updated.append(key)
    return {"message": f"已更新 {len(updated)} 项设置", "updated": updated}
