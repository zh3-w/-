"""授权路由 — 达人扫码授权"""
import json
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from jinja2 import Environment, FileSystemLoader
from sqlalchemy.orm import Session

from app.config import TEMPLATES_DIR
from app.database import get_db
from app.models import Account, AnalysisResult, Collection
from app.schemas import AuthStatusOut
from app.services.auth_service import AuthService

_jinja_env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))

router = APIRouter()


@router.get("/auth/{token}", response_class=HTMLResponse)
def auth_page(token: str, db: Session = Depends(get_db)):
    """达人授权页面（HTML）"""
    svc = AuthService(db)
    session = svc.get_session(token)
    if not session:
        raise HTTPException(404, "授权链接无效或已过期")
    html = _jinja_env.get_template("auth_page.html").render(TOKEN=token)
    return HTMLResponse(html)


@router.post("/api/auth/bind")
def create_bind_link(db: Session = Depends(get_db)):
    """创建仅绑定的授权链接（不触发采集分析）"""
    from app.services.auth_service import AuthService
    svc = AuthService(db)
    session = svc.create_session()
    session.is_bind = "1"
    db.commit()
    return {"token": session.token, "auth_url": f"/auth/{session.token}?bind=1"}


@router.post("/api/auth/{token}/start", response_model=AuthStatusOut)
def start_auth(token: str, db: Session = Depends(get_db)):
    """开始授权 — 启动 Playwright 生成二维码"""
    svc = AuthService(db)
    session = svc.get_session(token)
    if not session:
        raise HTTPException(404, "授权链接无效")

    session.status = "pending"
    db.commit()
    svc.start_playwright_login(session.id)
    return AuthStatusOut(status="scanning")


@router.get("/api/auth/{token}/qr")
def get_qr(token: str, db: Session = Depends(get_db)):
    """获取二维码图片"""
    svc = AuthService(db)
    path = svc.get_qr_path(token)
    if not path:
        raise HTTPException(404, "二维码尚未生成")
    return FileResponse(path, media_type="image/png")


@router.get("/api/auth/{token}/status", response_model=AuthStatusOut)
def get_auth_status(token: str, db: Session = Depends(get_db)):
    """轮询授权状态"""
    svc = AuthService(db)
    session = svc.get_session(token)
    if not session:
        raise HTTPException(404, "授权链接无效")

    account = None
    if session.status == "success" and session.account_id:
        acct = db.query(Account).filter(Account.id == session.account_id).first()
        if acct:
            from app.schemas import AccountOut
            account = AccountOut.model_validate(acct)

    return AuthStatusOut(
        status=session.status,
        account=account,
        error_msg=session.error_msg or "",
    )


@router.get("/api/auth/{token}/report")
def get_auth_report(token: str, db: Session = Depends(get_db)):
    """授权后获取分析报告（供前端展示）"""
    svc = AuthService(db)
    session = svc.get_session(token)
    if not session or not session.account_id:
        raise HTTPException(404, "未找到授权信息")

    # 合并所有分析结果到一个 report
    results = (
        db.query(AnalysisResult)
        .filter(AnalysisResult.account_id == session.account_id)
        .order_by(AnalysisResult.created_at.desc())
        .all()
    )
    if results:
        merged = {}
        for r in results:
            data = json.loads(r.result_data) if r.result_data else {}
            merged.update(data)
            # 顶层展开：把 content_keywords 的 keywords/categories 带到顶层
            if r.result_type == "content_keywords":
                merged["keywords"] = data.get("keywords", [])
                merged["categories"] = data.get("categories", [])
            elif r.result_type == "engagement":
                merged["engagement"] = data
            elif r.result_type == "summary":
                merged["profile_summary"] = data.get("profile_summary", {})
                merged["notes_summary"] = data.get("notes_summary", {})
        return {"ready": True, "data": merged}

    # 再看是否有采集数据
    collection = (
        db.query(Collection)
        .filter(Collection.account_id == session.account_id)
        .order_by(Collection.collected_at.desc())
        .first()
    )
    if collection:
        notes = json.loads(collection.notes_data) if collection.notes_data else []
        return {
            "ready": False,
            "progress": "analyzing",
            "notes_count": len(notes),
        }

    return {"ready": False, "progress": "collecting"}


