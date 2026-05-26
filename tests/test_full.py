# -*- coding: utf-8 -*-
"""完整单元测试 -- 覆盖本次改动涉及的核心逻辑"""
import sys
from pathlib import Path
from datetime import date, timedelta

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pytest


# ═══════════════════════════════════════════════════════
# 模块导入
# ═══════════════════════════════════════════════════════

def test_import_xhs_profile():
    from xhs_profile import ProfileExtractor, NoteItem, ProfileData
    assert ProfileExtractor is not None
    assert NoteItem is not None


def test_import_collector():
    from app.services.collector import DataCollector, QuotaExceededError
    assert DataCollector is not None


def test_import_analyzer():
    from app.services.analyzer import Analyzer
    assert Analyzer is not None


def test_import_stealth():
    from app.stealth import _STEALTH_JS_V2, _VIEWPORT_POOL, _USER_AGENT_POOL
    assert len(_STEALTH_JS_V2) > 100
    assert len(_VIEWPORT_POOL) >= 2
    assert len(_USER_AGENT_POOL) >= 2


def test_import_data_modules():
    from app.data.cities import ALL_CITIES, CITY_DB_PREFECTURE
    from app.data.categories import STORE_CATEGORIES
    assert len(ALL_CITIES) > 100
    assert len(CITY_DB_PREFECTURE) > 50
    assert len(STORE_CATEGORIES) > 5


# ═══════════════════════════════════════════════════════
# 纯函数
# ═══════════════════════════════════════════════════════

def test_to_int():
    from xhs_profile import _to_int
    assert _to_int("99") == 99
    assert _to_int("1.2万") == 12000
    assert _to_int("1,234") == 1234
    assert _to_int("0") == 0
    assert _to_int("abc") == 0
    assert _to_int("") == 0


def test_split_concatenated():
    from xhs_profile import _split_concatenated
    assert _split_concatenated(6715) == (67, 15)
    assert _split_concatenated(12345) == (12, 345)
    assert _split_concatenated(100) is None
    assert _split_concatenated(5) is None


def test_is_footer():
    from xhs_profile import _is_footer
    assert _is_footer("沪ICP备12345号") is True
    assert _is_footer("行吟信息科技") is True
    assert _is_footer("这是一篇笔记标题") is False
    assert _is_footer("") is False


def test_validate_interaction_data():
    from xhs_profile import ProfileExtractor
    func = ProfileExtractor._validate_interaction_data

    # 正常数据
    likes, comments, collects, quality = func(100, 5, 10)
    assert likes == 100
    assert comments == 5
    assert collects == 10
    assert quality in ("high", "medium")

    # 评论数为 0 应标 low
    _, _, _, quality = func(100, 0, 0)
    assert quality == "low"

    # 异常：评论超过赞 10 倍
    likes, comments, collects, _ = func(10, 200, 0)
    assert comments < likes * 10  # 被修正

    # 负数
    likes, comments, collects, _ = func(-1, -5, -3)
    assert likes == 0
    assert comments == 0
    assert collects == 0


def test_extract_city_from_bio():
    from xhs_profile import _extract_city_from_bio

    # 显式坐标
    assert _extract_city_from_bio(["坐标：广州"], "广东") == "广州"
    assert _extract_city_from_bio(["杭州"], "浙江") == "杭州"

    # 回退 IP 属地
    assert _extract_city_from_bio(["美食博主"], "成都") == "成都"

    # 空输入
    assert _extract_city_from_bio([], "北京") == "北京"


# ═══════════════════════════════════════════════════════
# 数据模块
# ═══════════════════════════════════════════════════════

def test_cities_data():
    from app.data.cities import ALL_CITIES, CITY_DB_PREFECTURE, PROVINCE_SHORT_NAMES
    assert "广州" in ALL_CITIES
    assert "深圳" in ALL_CITIES
    assert "杭州" in CITY_DB_PREFECTURE
    assert "浙" in PROVINCE_SHORT_NAMES
    assert PROVINCE_SHORT_NAMES["浙"] == "浙江"


def test_categories_data():
    from app.data.categories import STORE_CATEGORIES
    categories_str = str(STORE_CATEGORIES)
    assert "火锅" in categories_str  # 至少有一个类目包含"火锅"


# ═══════════════════════════════════════════════════════
# SSR 合并逻辑
# ═══════════════════════════════════════════════════════

def test_merge_ssr_stats():
    from xhs_profile import NoteItem

    # 构造两条空笔记
    notes = [
        NoteItem(note_id="abc123", title="测试1"),
        NoteItem(note_id="def456", title="测试2"),
    ]

    # 模拟 SSR 数据
    ssr_stats = {
        "abc123": {"likes": 100, "comments_count": 5, "collections_count": 20, "collected_at": "2026-01-01"},
        "def456": {"likes": 0, "comments_count": 0, "collections_count": 0, "collected_at": ""},
    }

    # 把 ssr_stats 注入到一个假 extractor 上
    from xhs_profile import ProfileExtractor
    ext = ProfileExtractor.__new__(ProfileExtractor)
    ext._ssr_stats = ssr_stats

    ext._merge_ssr_stats(notes)

    # 验证：有数据的笔记被填充
    assert notes[0].likes == 100
    assert notes[0].comments_count == 5
    assert notes[0].collections_count == 20
    assert notes[0].collected_at == "2026-01-01"
    assert notes[0].data_quality is not None

    # 验证：无数据的笔记保持空
    assert notes[1].likes == 0
    assert notes[1].data_quality is None or notes[1].data_quality == ""


# ═══════════════════════════════════════════════════════
# 配额检查
# ═══════════════════════════════════════════════════════

@pytest.fixture
def db_session():
    import app.config as cfg
    cfg.DATABASE_URL = "sqlite:///:memory:"
    from app.database import engine, SessionLocal
    from app.models import Base
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    yield db
    db.close()


def test_check_quota_in_limit(db_session):
    from app.services.collector import DataCollector, QuotaExceededError
    from app.models import Account

    account = Account(
        nickname="测试账号",
        xhs_id="test001",
        status="active",
        daily_collect_count=1,
        daily_note_count=10,
        quota_date=date.today().isoformat(),
        max_daily_collects=3,
        max_daily_notes=100,
    )
    # 不抛异常即为通过
    DataCollector._check_quota(account)


def test_check_quota_collect_exceeded(db_session):
    from app.services.collector import DataCollector, QuotaExceededError
    from app.models import Account

    account = Account(
        nickname="超限账号",
        xhs_id="test002",
        status="active",
        daily_collect_count=3,
        daily_note_count=10,
        quota_date=date.today().isoformat(),
        max_daily_collects=3,
        max_daily_notes=100,
    )
    with pytest.raises(QuotaExceededError):
        DataCollector._check_quota(account)


def test_check_quota_reset_on_new_day(db_session):
    from app.services.collector import DataCollector
    from app.models import Account

    yesterday = (date.today() - timedelta(days=1)).isoformat()
    account = Account(
        nickname="跨日账号",
        xhs_id="test003",
        status="active",
        daily_collect_count=5,
        daily_note_count=200,
        quota_date=yesterday,
        max_daily_collects=3,
        max_daily_notes=100,
    )
    # 日期变了，应该自动重置
    DataCollector._check_quota(account)
    assert account.daily_collect_count == 0
    assert account.daily_note_count == 0
    assert account.quota_date == date.today().isoformat()


def test_check_quota_notes_exceeded(db_session):
    from app.services.collector import DataCollector, QuotaExceededError
    from app.models import Account

    account = Account(
        nickname="笔记超限",
        xhs_id="test004",
        status="active",
        daily_collect_count=1,
        daily_note_count=100,
        quota_date=date.today().isoformat(),
        max_daily_collects=3,
        max_daily_notes=100,
    )
    with pytest.raises(QuotaExceededError):
        DataCollector._check_quota(account)


# ═══════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════

def test_config_deprecated_params_exist():
    import app.config as cfg
    assert cfg.MAX_CONTENT_NOTES == 15
    assert cfg.NOTE_DELAY_JITTER == 0.4


def test_config_critical_params():
    import app.config as cfg
    assert cfg.NOTE_DELAY > 0
    assert cfg.MAX_RETRIES >= 0
    assert cfg.API_BACKFILL_DELAY > 0
    assert cfg.BATCH_ACCOUNT_DELAY_MIN > 0
    assert cfg.BATCH_ACCOUNT_DELAY_MAX >= cfg.BATCH_ACCOUNT_DELAY_MIN


def test_extract_all_default_no_fetch_content():
    """验证 extract_all 默认不提取正文"""
    from xhs_profile import ProfileExtractor
    import inspect
    sig = inspect.signature(ProfileExtractor.extract_all)
    assert sig.parameters["fetch_content"].default is False


def test_max_api_backfill_default():
    """验证 API 补充提取默认 30 条"""
    from xhs_profile import ProfileExtractor
    import inspect
    sig = inspect.signature(ProfileExtractor.extract_all)
    assert sig.parameters["max_api_backfill"].default == 30
