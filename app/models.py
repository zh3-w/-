"""数据库 ORM 模型"""
import uuid
from datetime import datetime, timedelta

from sqlalchemy import Column, Integer, String, Text, DateTime, create_engine
from sqlalchemy.orm import declarative_base

from app.config import DATABASE_URL

Base = declarative_base()


def _token():
    return uuid.uuid4().hex[:16]


class Account(Base):
    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    xhs_id = Column(String(64), default="")  # 小红书号
    nickname = Column(String(128), default="")
    avatar = Column(String(256), default="")
    state_file = Column(String(256), default="")
    status = Column(String(16), default="pending")  # pending / active / expired
    notes_count = Column(Integer, default=0)
    followers = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now)
    last_collected_at = Column(DateTime, nullable=True)

    # ── 每日采集配额 ──
    daily_collect_count = Column(Integer, default=0)    # 当日已采集次数
    daily_note_count = Column(Integer, default=0)       # 当日已访问笔记数
    quota_date = Column(String(10), default="")          # 配额日期 "YYYY-MM-DD"
    max_daily_collects = Column(Integer, default=3)      # 每日最大采集次数
    max_daily_notes = Column(Integer, default=100)       # 每日最大笔记访问数


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(Integer, nullable=True)  # 关联 Account，授权成功后才填充
    token = Column(String(64), unique=True, default=_token)
    status = Column(String(16), default="pending")  # pending / scanning / waiting_scan / success / failed / expired
    qr_image_path = Column(String(256), default="")
    error_msg = Column(String(256), default="")
    is_bind = Column(String(1), default="0")  # "1"=仅绑定不采集
    created_at = Column(DateTime, default=datetime.now)
    expires_at = Column(DateTime, default=lambda: datetime.now() + timedelta(minutes=30))


class Collection(Base):
    __tablename__ = "collections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(Integer, index=True)
    profile_data = Column(Text, default="")  # JSON
    notes_data = Column(Text, default="")  # JSON
    notes_count = Column(Integer, default=0)
    collected_at = Column(DateTime, default=datetime.now)


class ManualCollection(Base):
    """手动采集记录 — 输入小红书号主动拉取"""
    __tablename__ = "manual_collections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    target_xhs_id = Column(String(64), index=True)  # 被采集的目标小红书号
    target_nickname = Column(String(128), default="")
    state_account_id = Column(Integer, default=0)  # 使用的 state 账号 ID
    profile_data = Column(Text, default="")  # JSON
    notes_data = Column(Text, default="")  # JSON
    notes_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now)


class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    collection_id = Column(Integer, index=True)
    account_id = Column(Integer, index=True)
    result_type = Column(String(32))  # content_keywords / engagement / publishing / summary
    result_data = Column(Text, default="")  # JSON
    created_at = Column(DateTime, default=datetime.now)


class CollectionTask(Base):
    """采集任务队列 — 后台异步执行"""
    __tablename__ = "collection_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_type = Column(String(16), default="manual")  # manual / batch
    status = Column(String(16), default="pending")  # pending / running / completed / failed / cancelled
    target_ids = Column(Text, default="[]")  # JSON array of target xhs_ids
    batch_notes = Column(Text, default="[]")  # JSON array of note/remarks
    account_id = Column(Integer, default=0)  # 使用的采集账号 ID
    current_index = Column(Integer, default=0)
    total_count = Column(Integer, default=0)
    success_count = Column(Integer, default=0)
    fail_count = Column(Integer, default=0)
    result_data = Column(Text, default="[]")  # JSON array of results
    error_data = Column(Text, default="[]")  # JSON array of errors
    delay_seconds = Column(Integer, default=120)
    error_msg = Column(String(512), default="")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class Influencer(Base):
    """达人库 — 管理采集到的达人数据与AI分析"""
    __tablename__ = "influencers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    xhs_id = Column(String(64), unique=True, index=True)  # 小红书号
    nickname = Column(String(128), default="")
    avatar = Column(String(256), default="")
    bio = Column(Text, default="")
    ip_location = Column(String(64), default="")
    location = Column(String(64), default="")  # 城市（从简介提取）
    followers = Column(Integer, default=0)
    following = Column(Integer, default=0)
    likes_received = Column(Integer, default=0)
    notes_count = Column(Integer, default=0)
    avg_likes = Column(Integer, default=0)
    engagement_rate = Column(String(16), default="0%")

    # 最高点赞
    max_likes = Column(Integer, default=0)       # 历史最高
    max_likes_30d = Column(Integer, default=0)   # 近 30 日最高
    max_likes_7d = Column(Integer, default=0)    # 近 7 日最高

    # 分类标签
    categories = Column(Text, default="[]")  # JSON ["美妆","穿搭"]
    tags = Column(Text, default="[]")  # JSON ["平价","学生党"]
    notes = Column(Text, default="")  # 人工备注

    # 联系状态
    contact_status = Column(String(16), default="new")  # new / contacted / negotiating / cooperated / archived

    # AI 分析结果
    ai_summary = Column(Text, default="")      # 一句话总结
    ai_insights = Column(Text, default="[]")   # JSON 细分洞察
    ai_updated_at = Column(DateTime, nullable=True)

    # 数据来源
    source_collection_id = Column(Integer, nullable=True)  # 关联的采集记录

    first_collected_at = Column(DateTime, default=datetime.now)
    last_collected_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class SystemConfig(Base):
    """系统配置 — 键值对存储"""
    __tablename__ = "system_config"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(64), unique=True, index=True)
    value = Column(String(1024), default="")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
