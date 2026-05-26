"""数据采集路由"""
import csv
import io
import json
import logging
import time
import traceback
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Account, Collection, ManualCollection, CollectionTask
from app.schemas import (
    CollectionOut, ManualCollectIn, ManualCollectOut, ManualCollectDetailOut,
    TaskCreateOut, TaskStatusOut, TaskListOut,
)
from app.services.collector import DataCollector
from app.services.collector_utils import do_manual_collect_standalone
from app.config import STATES_DIR, NOTE_DELAY

logger = logging.getLogger("collection_router")

router = APIRouter()


# ── 主动采集（手动输入小红书号） ──────────────────────
# 注意：静态路由需定义在参数化路由之前，否则 Starlette 1.0 会错误匹配


@router.post("/api/collect/manual/preview")
def manual_collect_preview(file: UploadFile = File(...)):
    """解析上传文件，返回预览数据（不执行采集）"""
    try:
        rows = _parse_upload_file(file)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, f"文件解析失败: {e}")
    return {"total": len(rows), "rows": rows}


@router.post("/api/collect/manual")
def manual_collect(body: ManualCollectIn, db: Session = Depends(get_db)):
    """主动采集：单个小红书号"""
    target_id = body.xhs_id.strip()
    if not target_id:
        raise HTTPException(400, "请输入小红书号")

    state_account = _pick_state_account(db, body.state_account_id)
    if not state_account:
        raise HTTPException(400, "没有可用的采集账号，请先完成授权登录")

    try:
        return do_manual_collect_standalone(target_id, state_account, db)
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.error("主动采集失败 %s: %s", target_id, e)
        raise HTTPException(500, f"采集失败: {e}")


@router.post("/api/collect/manual/batch")
def manual_collect_batch(
    file: UploadFile = File(...),
    state_account_id: int = Form(0),
    delay: int = Form(120),
    db: Session = Depends(get_db),
):
    """批量主动采集：上传 CSV 或 Excel，逐行采集

    CSV 格式：第一列是小红书号，第二列可选备注
    Excel 格式：第一个 sheet 的 A 列是小红书号
    """
    state_account = _pick_state_account(db, state_account_id or None)
    if not state_account:
        raise HTTPException(400, "没有可用的采集账号，请先完成授权登录")

    # 解析文件
    targets = _parse_upload_file(file)
    if not targets:
        raise HTTPException(400, "文件中未识别到有效小红书号")
    if len(targets) > 50:
        raise HTTPException(400, f"单次最多 50 个，文件中有 {len(targets)} 个")

    total = len(targets)
    results = []
    errors = []

    for i, item in enumerate(targets):
        xhs_id = item["xhs_id"]
        note = item.get("note", "")
        logger.info("批量采集 [%d/%d] %s %s", i + 1, total, xhs_id, note)

        try:
            result = do_manual_collect_standalone(xhs_id, state_account, db)
            result["note"] = note
            results.append(result)
        except Exception as e:
            logger.warning("批量采集失败 [%d/%d] %s: %s", i + 1, total, xhs_id, e)
            errors.append({"xhs_id": xhs_id, "note": note, "error": str(e)})

        if i < total - 1 and delay > 0:
            time.sleep(delay)

    return {
        "total": total,
        "success": len(results),
        "fail": len(errors),
        "results": results,
        "errors": errors,
    }


@router.post("/api/collect/{account_id}")
def collect_account(account_id: int, delay: float = NOTE_DELAY, db: Session = Depends(get_db)):
    """采集指定账号的数据（被动 — 授权账号）

    Args:
        account_id: 账号 ID
        delay: 每条笔记间的间隔秒数（防封）
    """
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(404, "账号不存在")
    if account.status != "active":
        raise HTTPException(400, f"账号状态不是 active: {account.status}")

    collector = DataCollector(db)
    result = collector.collect_one(account_id, note_delay=delay)
    if not result:
        return {"message": "采集失败"}

    # 获取刚采集的数据详情
    collection = db.query(Collection).filter(Collection.id == result["collection_id"]).first()
    profile = json.loads(collection.profile_data) if collection and collection.profile_data else {}
    notes = json.loads(collection.notes_data) if collection and collection.notes_data else []

    likes_list = [n.get("likes", 0) for n in notes]
    avg_likes = round(sum(likes_list) / len(likes_list)) if likes_list else 0

    return {
        "message": "采集完成",
        "collection_id": result["collection_id"],
        "notes_count": result["notes_count"],
        "profile_summary": {
            "nickname": profile.get("nickname", account.nickname),
            "followers": profile.get("followers", 0),
            "following": profile.get("following", 0),
            "likes_received": profile.get("likes_received", 0),
            "ip_location": profile.get("ip_location", ""),
            "bio": profile.get("bio", ""),
        },
        "avg_likes": avg_likes,
        "top_notes": [
            {
                "title": n.get("title", "")[:40],
                "likes": n.get("likes", 0),
                "comments": n.get("comments_count", 0),
                "collects": n.get("collections_count", 0),
                "collected_at": n.get("collected_at", ""),
                "note_loaded": n.get("note_loaded", False),
            }
            for n in sorted(notes, key=lambda x: x.get("likes", 0), reverse=True)[:20]
        ],
    }


@router.post("/api/collect/all")
def collect_all(db: Session = Depends(get_db)):
    """采集所有活跃账号（被动）"""
    collector = DataCollector(db)
    results = collector.collect_all()
    return {"message": f"采集完成: {len(results)} 个账号", "results": results}


@router.get("/api/collections/{account_id}", response_model=list[CollectionOut])
def list_collections(account_id: int, db: Session = Depends(get_db)):
    """查看采集历史"""
    collections = (
        db.query(Collection)
        .filter(Collection.account_id == account_id)
        .order_by(Collection.collected_at.desc())
        .all()
    )
    return [CollectionOut.model_validate(c) for c in collections]


# ── 任务队列路由 ──────────────────────────────


@router.post("/api/tasks/manual")
def create_manual_task(body: ManualCollectIn, db: Session = Depends(get_db)):
    """创建单个采集任务"""
    from app.services.task_worker import worker
    worker.start()
    state_account = _pick_state_account(db, body.state_account_id)
    if not state_account:
        raise HTTPException(400, "没有可用的采集账号，请先完成授权登录")
    task = CollectionTask(
        task_type="manual",
        target_ids=json.dumps([body.xhs_id.strip()]),
        batch_notes="[]",
        account_id=state_account.id,
        total_count=1,
        delay_seconds=0,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return TaskCreateOut(id=task.id, task_type=task.task_type, status=task.status, total_count=1, created_at=task.created_at)


@router.post("/api/tasks/batch")
def create_batch_task(
    file: UploadFile = File(...),
    state_account_id: int = Form(0),
    delay: int = Form(120),
    db: Session = Depends(get_db),
):
    """创建批量采集任务"""
    from app.services.task_worker import worker
    worker.start()
    state_account = _pick_state_account(db, state_account_id or None)
    if not state_account:
        raise HTTPException(400, "没有可用的采集账号")
    targets = _parse_upload_file(file)
    if not targets:
        raise HTTPException(400, "文件中未识别到有效小红书号")
    if len(targets) > 50:
        raise HTTPException(400, f"单次最多 50 个")
    task = CollectionTask(
        task_type="batch",
        target_ids=json.dumps([t["xhs_id"] for t in targets]),
        batch_notes=json.dumps([t.get("note", "") for t in targets]),
        account_id=state_account.id,
        total_count=len(targets),
        delay_seconds=delay,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return TaskCreateOut(id=task.id, task_type=task.task_type, status=task.status, total_count=task.total_count, created_at=task.created_at)


@router.get("/api/tasks", response_model=list[TaskListOut])
def list_tasks(limit: int = 20, db: Session = Depends(get_db)):
    """查看任务列表"""
    tasks = db.query(CollectionTask).order_by(CollectionTask.created_at.desc()).limit(limit).all()
    return [TaskListOut(
        id=t.id, task_type=t.task_type, status=t.status,
        total_count=t.total_count, success_count=t.success_count,
        fail_count=t.fail_count, created_at=t.created_at,
    ) for t in tasks]


@router.get("/api/tasks/{task_id}", response_model=TaskStatusOut)
def get_task_status(task_id: int, db: Session = Depends(get_db)):
    """获取任务状态"""
    task = db.query(CollectionTask).filter(CollectionTask.id == task_id).first()
    if not task:
        raise HTTPException(404, "任务不存在")
    return TaskStatusOut(
        id=task.id, task_type=task.task_type, status=task.status,
        current_index=task.current_index, total_count=task.total_count,
        success_count=task.success_count, fail_count=task.fail_count,
        result_data=task.result_data or "[]",
        error_data=task.error_data or "[]", error_msg=task.error_msg or "",
        created_at=task.created_at, updated_at=task.updated_at or task.created_at,
    )


@router.post("/api/tasks/{task_id}/cancel")
def cancel_task(task_id: int, db: Session = Depends(get_db)):
    """取消任务"""
    from app.services.task_worker import worker
    if worker.cancel_task(task_id):
        return {"message": "任务已取消"}
    raise HTTPException(400, "任务无法取消")


# ── 辅助函数 ──────────────────────────────────


_HEADER_KEYWORDS = {"小红书号", "xhs_id", "小红书id", "用户id", "user_id", "账号", "账号id",
                    "备注", "note", "备注信息", "说明", "昵称", "名称", "姓名"}


def _is_header_row(values: list) -> bool:
    """判断一行是否为表头（全部字段都是常见表头关键词或空值）"""
    if not values:
        return True
    non_empty = [str(v).strip() for v in values if v is not None and str(v).strip()]
    if not non_empty:
        return True
    # 如果所有非空值都匹配表头关键词，认为是表头
    return all(v.lower() in _HEADER_KEYWORDS for v in non_empty)


def _normalize_cell_value(val) -> str:
    """将 Excel 单元格值转为干净的字符串"""
    if val is None:
        return ""
    if isinstance(val, float):
        # 处理 Excel 科学记数法 / 浮点 xhs_id：3856837639.0 → "3856837639"
        if val == int(val):
            return str(int(val))
    if isinstance(val, int):
        return str(val)
    return str(val).strip()


def _parse_upload_file(file: UploadFile) -> list[dict]:
    """解析上传文件为 [{xhs_id, note}, ...]"""
    filename = file.filename.lower() if file.filename else ""
    content = file.file.read()

    rows = []

    if filename.endswith(".csv"):
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(text))
        for row in reader:
            if not row or not row[0].strip():
                continue
            if _is_header_row(row):
                continue
            rows.append({
                "xhs_id": row[0].strip(),
                "note": row[1].strip() if len(row) > 1 else "",
            })

    elif filename.endswith(".xlsx"):
        import openpyxl
        try:
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True)
        except Exception:
            raise HTTPException(400, "无法解析 .xlsx 文件，请确认文件未被损坏，或另存为 .csv 后重试")
        ws = wb.active
        for row in ws.iter_rows(values_only=True):
            if not row or not row[0]:
                continue
            if _is_header_row(list(row)):
                continue
            val = _normalize_cell_value(row[0])
            if val:
                rows.append({
                    "xhs_id": val,
                    "note": _normalize_cell_value(row[1]) if len(row) > 1 else "",
                })
        wb.close()
    else:
        raise HTTPException(400, f"不支持的文件格式: {filename}，请上传 .csv 或 .xlsx 文件")

    # 过滤无效行
    rows = [r for r in rows if r["xhs_id"]]
    return rows


@router.get("/api/collect/manual/list", response_model=list[ManualCollectOut])
def list_manual_collections(target_xhs_id: str = "", db: Session = Depends(get_db)):
    """查看主动采集历史，可按小红书号筛选"""
    q = db.query(ManualCollection)
    if target_xhs_id:
        q = q.filter(ManualCollection.target_xhs_id == target_xhs_id)
    records = q.order_by(ManualCollection.created_at.desc()).limit(50).all()
    return [ManualCollectOut.model_validate(r) for r in records]


@router.get("/api/collect/manual/{record_id}", response_model=ManualCollectDetailOut)
def get_manual_collection(record_id: int, db: Session = Depends(get_db)):
    """获取主动采集详情"""
    record = db.query(ManualCollection).filter(ManualCollection.id == record_id).first()
    if not record:
        raise HTTPException(404, "记录不存在")
    return ManualCollectDetailOut.model_validate(record)


def _pick_state_account(db: Session, preferred_id: int | None = None) -> Account | None:
    """挑一个 state 文件有效的活跃账号（同时校验文件在磁盘上存在）"""
    from pathlib import Path
    from app.config import STATES_DIR

    def _valid(acct: Account) -> bool:
        return bool(acct.state_file and (STATES_DIR / acct.state_file).exists())

    if preferred_id:
        acct = db.query(Account).filter(
            Account.id == preferred_id,
            Account.status == "active",
        ).first()
        if acct and _valid(acct):
            return acct
    for acct in (
        db.query(Account)
        .filter(Account.status == "active")
        .order_by(Account.last_collected_at.desc())
        .all()
    ):
        if _valid(acct):
            return acct
    return None
