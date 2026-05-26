"""账号管理路由"""
import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import STATES_DIR
from app.database import get_db
from app.models import Account, AuthSession, Collection, CollectionTask
from app.schemas import AccountOut, CreateAccountIn
from app.services.auth_service import AuthService

logger = logging.getLogger("accounts_router")

router = APIRouter()


@router.get("/api/accounts/{account_id}/check-login")
def check_account_login(account_id: int, db: Session = Depends(get_db)):
    """检测指定账号的登录态（初始化浏览器 + 检测，不触发采集）

    Returns:
        {"logged_in": true/false, "error": "错误信息（可选）"}
    """
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(404, "账号不存在")
    if not account.state_file:
        return {"logged_in": False, "error": "无 state 文件"}

    state_path = str(STATES_DIR / account.state_file)
    from xhs_client import XiaoHongShuClient
    client = XiaoHongShuClient(headless=True, storage_state=state_path).start()
    try:
        logged_in = client.ensure_login()
        logger.info("登录态检测 account=%s (%s): %s", account.nickname, account.xhs_id, logged_in)
        return {"logged_in": logged_in}
    except Exception as e:
        logger.warning("登录态检测异常 account=%s: %s", account.nickname, e)
        return {"logged_in": False, "error": str(e)}
    finally:
        client.close()


@router.get("/api/accounts", response_model=list[AccountOut])
def list_accounts(db: Session = Depends(get_db)):
    """账号列表"""
    accounts = db.query(Account).order_by(Account.created_at.desc()).all()
    return [AccountOut.model_validate(a) for a in accounts]


@router.post("/api/accounts")
def create_account_link(body: CreateAccountIn, db: Session = Depends(get_db)):
    """创建授权链接，返回 URL"""
    svc = AuthService(db)
    session = svc.create_session()
    link = f"/auth/{session.token}"
    return {"token": session.token, "auth_url": link}


@router.delete("/api/accounts/{account_id}", status_code=204)
def delete_account(account_id: int, db: Session = Depends(get_db)):
    """删除账号及相关数据"""
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(404, "账号不存在")
    db.delete(account)
    db.commit()


@router.get("/api/accounts/with-data")
def accounts_with_latest_data(db: Session = Depends(get_db)):
    """账号列表（含最新采集资料摘要）"""
    accounts = db.query(Account).order_by(Account.created_at.desc()).all()
    result = []
    for a in accounts:
        latest = (
            db.query(Collection)
            .filter(Collection.account_id == a.id)
            .order_by(Collection.collected_at.desc())
            .first()
        )
        profile = {}
        if latest and latest.profile_data:
            try:
                profile = json.loads(latest.profile_data)
            except (json.JSONDecodeError, TypeError):
                profile = {}
        result.append({
            "id": a.id,
            "xhs_id": a.xhs_id,
            "nickname": a.nickname,
            "status": a.status,
            "followers": a.followers,
            "notes_count": a.notes_count,
            "last_collected_at": a.last_collected_at.isoformat() if a.last_collected_at else None,
            "bio": profile.get("bio", ""),
            "ip_location": profile.get("ip_location", ""),
            "following": profile.get("following", 0),
            "likes_received": profile.get("likes_received", 0),
        })
    return result


@router.get("/api/accounts/{account_id}", response_model=AccountOut)
def get_account(account_id: int, db: Session = Depends(get_db)):
    """账号详情"""
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(404, "账号不存在")
    return AccountOut.model_validate(account)


@router.post("/api/accounts/recollect-all")
def recollect_all_accounts(delay: int = 8, db: Session = Depends(get_db)):
    """全量重新采集所有活跃账号 — 后台异步执行

    创建一个 recollect 类型的 CollectionTask，由 TaskWorker 在后台依次采集所有活跃账号。
    返回值中的 task_id 可用于轮询进度。

    Args:
        delay: 账号间采集间隔（秒）
    """
    # 检查是否有正在运行的重采集任务
    running = db.query(CollectionTask).filter(
        CollectionTask.task_type == "recollect",
        CollectionTask.status.in_(["pending", "running"]),
    ).first()
    if running:
        return {"status": "already_running", "task_id": running.id,
                "message": "已有重新采集任务正在运行"}

    # 获取所有活跃账号
    accounts = db.query(Account).filter(Account.status == "active").all()
    if not accounts:
        raise HTTPException(400, "没有活跃账号需要采集")

    account_ids = [a.id for a in accounts]
    nicknames = {a.id: a.nickname or f"ID#{a.id}" for a in accounts}

    task = CollectionTask(
        task_type="recollect",
        status="pending",
        target_ids=json.dumps(account_ids),
        total_count=len(account_ids),
        batch_notes=json.dumps([nicknames[a_id] for a_id in account_ids]),
        delay_seconds=delay,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # 启动 Worker（如果尚未启动）
    from app.services.task_worker import worker
    worker.start()

    logger.info("创建重新采集任务: id=%d, 账号数=%d, 间隔=%ds",
                task.id, len(account_ids), delay)

    return {
        "status": "created",
        "task_id": task.id,
        "total_accounts": len(account_ids),
        "accounts": [{"id": aid, "nickname": nicknames[aid]} for aid in account_ids],
    }


@router.get("/api/accounts/recollect-progress")
def recollect_progress(db: Session = Depends(get_db)):
    """获取最新的重新采集任务进度"""
    task = db.query(CollectionTask).filter(
        CollectionTask.task_type == "recollect",
    ).order_by(CollectionTask.created_at.desc()).first()

    if not task:
        return {"status": "none", "message": "暂无重新采集任务"}

    return {
        "task_id": task.id,
        "status": task.status,  # pending / running / completed / cancelled
        "current_index": task.current_index,
        "total_count": task.total_count,
        "success_count": task.success_count,
        "fail_count": task.fail_count,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "updated_at": task.updated_at.isoformat() if task.updated_at else None,
    }
