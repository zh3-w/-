"""后台采集任务执行器"""
import json
import time
import logging
import threading
from datetime import datetime

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import CollectionTask, Account
from app.services.collector_utils import do_manual_collect_standalone
from app.config import NOTE_DELAY

logger = logging.getLogger("task_worker")


class TaskWorker:
    """采集任务后台执行器 — 单线程 Worker 模式"""

    _instance = None
    _lock = threading.Lock()
    _running = False

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def start(self):
        if self._running:
            return
        self._running = True
        thread = threading.Thread(target=self._loop, daemon=True)
        thread.start()
        logger.info("任务 Worker 已启动")

    def stop(self):
        self._running = False

    def _loop(self):
        while self._running:
            try:
                db = SessionLocal()
                try:
                    task = db.query(CollectionTask).filter(
                        CollectionTask.status == "pending"
                    ).order_by(CollectionTask.created_at.asc()).first()

                    if task:
                        self._execute_task(task, db)
                finally:
                    db.close()
            except Exception as e:
                logger.error("Worker 循环异常: %s", e)
            time.sleep(2)

    def _execute_task(self, task: CollectionTask, db: Session):
        """执行单个任务，按 type 分发"""
        task.status = "running"
        task.updated_at = datetime.now()
        db.commit()

        targets = json.loads(task.target_ids)

        if task.task_type == "recollect":
            self._execute_recollect(task, db, targets)
        else:
            self._execute_manual(task, db, targets)

        # 标记完成
        if task.status != "cancelled":
            task.status = "completed"
        task.updated_at = datetime.now()
        db.commit()

    # ── 手动采集（外部达人） ──────────────────────────

    def _execute_manual(self, task: CollectionTask, db: Session, targets: list):
        """执行手动采集任务（targets = xhs_id 列表）"""
        notes = json.loads(task.batch_notes or "[]")
        results = []
        errors = []

        for i, target_id in enumerate(targets):
            db.refresh(task)
            if task.status == "cancelled":
                break

            task.current_index = i + 1
            task.total_count = len(targets)
            task.updated_at = datetime.now()
            db.commit()

            note = notes[i] if i < len(notes) else ""

            try:
                # 获取采集账号
                account = db.query(Account).filter(
                    Account.id == task.account_id,
                    Account.status == "active",
                ).first() if task.account_id else None

                if not account:
                    account = db.query(Account).filter(
                        Account.status == "active",
                        Account.state_file.isnot(None),
                        Account.state_file != "",
                    ).order_by(Account.last_collected_at.desc()).first()

                if not account:
                    raise RuntimeError("没有可用的采集账号")

                result = do_manual_collect_standalone(target_id, account, db)
                result["note"] = note
                results.append(result)
                task.success_count += 1
            except Exception as e:
                logger.warning("采集失败 [%d/%d] %s: %s", i+1, len(targets), target_id, e)
                errors.append({"xhs_id": target_id, "note": note, "error": str(e)[:200]})
                task.fail_count += 1

            task.result_data = json.dumps(results, ensure_ascii=False)
            task.error_data = json.dumps(errors, ensure_ascii=False)
            db.commit()

            if i < len(targets) - 1 and task.delay_seconds > 0:
                time.sleep(task.delay_seconds)

    # ── 全量重新采集（绑定账号自身） ───────────────────

    def _execute_recollect(self, task: CollectionTask, db: Session, targets: list):
        """执行全量重新采集（targets = account_id 列表）"""
        from app.services.collector import DataCollector

        collector = DataCollector(db)
        results = []
        errors = []

        for i, account_id in enumerate(targets):
            db.refresh(task)
            if task.status == "cancelled":
                break

            task.current_index = i + 1
            task.total_count = len(targets)
            task.updated_at = datetime.now()
            db.commit()

            # 获取账号信息（仅用于日志）
            account = db.query(Account).filter(Account.id == account_id).first()
            nickname = account.nickname if account else f"ID#{account_id}"

            try:
                logger.info("[重新采集 %d/%d] %s (ID=%d)", i+1, len(targets), nickname, account_id)
                # 笔记级间隔引用 config 设定值，账号级间隔由 delay_seconds 控制
                result = collector.collect_one(account_id, note_delay=NOTE_DELAY)
                if result:
                    results.append({"account_id": account_id, "nickname": nickname, **result})
                    task.success_count += 1
                else:
                    errors.append({"account_id": account_id, "nickname": nickname, "error": "采集无返回"})
                    task.fail_count += 1
            except Exception as e:
                logger.warning("重新采集失败 [%d/%d] %s: %s", i+1, len(targets), nickname, e)
                errors.append({"account_id": account_id, "nickname": nickname, "error": str(e)[:200]})
                task.fail_count += 1

            task.result_data = json.dumps(results, ensure_ascii=False)
            task.error_data = json.dumps(errors, ensure_ascii=False)
            db.commit()

            # 账号间间隔
            if i < len(targets) - 1:
                delay = task.delay_seconds if task.delay_seconds > 0 else 5
                time.sleep(delay)

    # ── 任务控制 ──────────────────────────────────

    def cancel_task(self, task_id: int) -> bool:
        db = SessionLocal()
        try:
            task = db.query(CollectionTask).filter(CollectionTask.id == task_id).first()
            if task and task.status in ("pending", "running"):
                task.status = "cancelled"
                task.updated_at = datetime.now()
                db.commit()
                return True
        finally:
            db.close()
        return False


# 全局单例
worker = TaskWorker()
