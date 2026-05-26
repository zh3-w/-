"""Pydantic 请求/响应模型"""
from datetime import datetime
from pydantic import BaseModel, computed_field


class AccountOut(BaseModel):
    id: int
    xhs_id: str
    nickname: str
    status: str
    notes_count: int
    followers: int
    created_at: datetime
    last_collected_at: datetime | None = None

    class Config:
        from_attributes = True


class AuthSessionOut(BaseModel):
    token: str
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class AuthStatusOut(BaseModel):
    status: str
    account: AccountOut | None = None
    error_msg: str = ""


class CreateAccountIn(BaseModel):
    pass


class CollectionOut(BaseModel):
    id: int
    account_id: int
    notes_count: int
    collected_at: datetime

    class Config:
        from_attributes = True


class AnalysisOut(BaseModel):
    id: int
    result_type: str
    result_data: str
    created_at: datetime

    class Config:
        from_attributes = True


class AnalysisSummaryOut(BaseModel):
    total_accounts: int
    active_accounts: int
    total_collections: int
    total_notes: int
    manual_collections: int = 0
    manual_notes: int = 0


class ManualCollectIn(BaseModel):
    xhs_id: str  # 目标小红书号
    state_account_id: int | None = None  # 使用哪个账号的 state 文件，默认自动选


class ManualCollectOut(BaseModel):
    id: int
    target_xhs_id: str
    target_nickname: str
    notes_count: int
    created_at: datetime

    class Config:
        from_attributes = True


class ManualCollectDetailOut(BaseModel):
    id: int
    target_xhs_id: str
    target_nickname: str
    profile_data: str
    notes_data: str
    notes_count: int
    created_at: datetime

    class Config:
        from_attributes = True


# ── 任务队列 ──────────────────────────────────


class TaskCreateOut(BaseModel):
    id: int
    task_type: str
    status: str
    total_count: int
    created_at: datetime


class TaskStatusOut(BaseModel):
    id: int
    task_type: str
    status: str
    current_index: int
    total_count: int
    success_count: int
    fail_count: int
    result_data: str = ""
    error_data: str = ""
    error_msg: str = ""
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def progress_pct(self) -> int:
        return round(self.current_index / self.total_count * 100) if self.total_count > 0 else 0


class TaskListOut(BaseModel):
    id: int
    task_type: str
    status: str
    total_count: int
    success_count: int
    fail_count: int
    created_at: datetime


# ── 达人库 ──────────────────────────────────


class InfluencerOut(BaseModel):
    id: int
    xhs_id: str
    nickname: str
    bio: str
    ip_location: str
    location: str = ""
    followers: int
    following: int
    likes_received: int
    notes_count: int
    avg_likes: int
    engagement_rate: str
    max_likes: int = 0
    max_likes_30d: int = 0
    max_likes_7d: int = 0
    categories: str
    tags: str
    notes: str
    contact_status: str
    ai_summary: str
    ai_insights: str
    ai_updated_at: datetime | None = None
    first_collected_at: datetime
    last_collected_at: datetime | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class InfluencerListItem(BaseModel):
    """达人库列表项（精简）"""
    id: int
    xhs_id: str
    nickname: str
    ip_location: str = ""
    location: str = ""
    followers: int
    notes_count: int
    avg_likes: int
    engagement_rate: str
    max_likes: int = 0
    max_likes_30d: int = 0
    max_likes_7d: int = 0
    categories: str = ""
    tags: str = ""
    contact_status: str
    ai_summary: str
    ai_updated_at: datetime | None = None
    categories: str
    tags: str
    last_collected_at: datetime | None = None

    class Config:
        from_attributes = True


class InfluencerUpdateIn(BaseModel):
    notes: str = ""
    contact_status: str = ""
    tags: str = ""
    categories: str = ""
