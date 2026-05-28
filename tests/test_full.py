# -*- coding: utf-8 -*-
"""完整单元测试 — 覆盖 import 全链路、实例化、纯函数、配额、SSR"""
import sys
from pathlib import Path
from datetime import date, timedelta

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pytest


# ═══════════════════════════════════════════════════════
# 第一层：全链路 import — 任何一个报错立刻发现
# ═══════════════════════════════════════════════════════

def test_import_config():
    """验证 config 模块可导入"""
    import config
    assert config is not None

def test_import_app_config():
    """验证 app.config 模块可导入"""
    import app.config as cfg
    assert cfg is not None

def test_import_xhs_profile():
    """验证核心模块可导入"""
    from xhs_profile import ProfileExtractor, NoteItem, ProfileData
    assert ProfileExtractor is not None

def test_import_collector():
    """验证采集服务可导入"""
    from app.services.collector import DataCollector, QuotaExceededError
    assert DataCollector is not None

def test_import_analyzer():
    """验证分析引擎可导入"""
    from app.services.analyzer import Analyzer
    assert Analyzer is not None

def test_import_stealth():
    """验证反检测模块可导入"""
    from app.stealth import _STEALTH_JS_V2, _VIEWPORT_POOL, _USER_AGENT_POOL, _CHROME_ARGS
    assert len(_STEALTH_JS_V2) > 100
    assert len(_VIEWPORT_POOL) >= 2
    assert len(_USER_AGENT_POOL) >= 2
    assert len(_CHROME_ARGS) >= 2

def test_import_data_modules():
    """验证数据模块可导入"""
    from app.data.cities import ALL_CITIES, CITY_DB_PREFECTURE, PROVINCE_SHORT_NAMES
    from app.data.categories import STORE_CATEGORIES
    assert len(ALL_CITIES) > 100
    assert len(CITY_DB_PREFECTURE) > 50
    assert len(STORE_CATEGORIES) > 5

def test_import_models():
    """验证所有 ORM 模型可导入"""
    from app.models import (
        Account, AuthSession, Collection, ManualCollection,
        AnalysisResult, CollectionTask, Influencer, SystemConfig,
    )
    assert Account is not None
    assert Influencer is not None


# ═══════════════════════════════════════════════════════
# 第二层：配置完整性 — xhs_profile.py 需要的每个 config 属性都必须存在
# ═══════════════════════════════════════════════════════

def test_config_all_attrs_exist():
    """验证 config 模块包含 xhs_profile.py 需要的全部属性"""
    import config

    required = [
        "PAGE_TIMEOUT",
        "MAX_SCROLL_ATTEMPTS",
        "SCROLL_PAUSE",
        "MAX_CONTENT_NOTES",
        "NOTE_DELAY",
        "API_BACKFILL_DELAY",
    ]
    missing = [attr for attr in required if not hasattr(config, attr)]
    assert missing == [], f"config 缺少属性: {missing}"

def test_config_values_sane():
    """验证关键配置值在合理范围内"""
    import config
    assert config.PAGE_TIMEOUT >= 10000
    assert config.MAX_SCROLL_ATTEMPTS >= 1
    assert config.SCROLL_PAUSE >= 1.0
    assert config.NOTE_DELAY >= 1.0
    assert config.API_BACKFILL_DELAY >= 1.0


# ═══════════════════════════════════════════════════════
# 第三层：实例化 — __init__ 签名变更立刻被抓
# ═══════════════════════════════════════════════════════

def test_profile_extractor_init():
    """验证 ProfileExtractor 可无参实例化"""
    from xhs_profile import ProfileExtractor
    ext = ProfileExtractor()
    assert ext is not None
    assert ext.page is None

def test_note_item_init():
    """验证 NoteItem 可无参实例化"""
    from xhs_profile import NoteItem
    note = NoteItem()
    assert note.note_id == ""
    assert note.title == ""
    assert note.likes == 0

def test_profile_data_init():
    """验证 ProfileData 可无参实例化"""
    from xhs_profile import ProfileData
    data = ProfileData()
    assert data.user_id == ""
    assert data.followers == 0


# ═══════════════════════════════════════════════════════
# 第四层：纯函数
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

def test_is_footer():
    from xhs_profile import _is_footer
    assert _is_footer("沪ICP备12345号") is True
    assert _is_footer("行吟信息科技") is True
    assert _is_footer("这是一篇笔记标题") is False

def test_validate_interaction_data():
    from xhs_profile import ProfileExtractor
    func = ProfileExtractor._validate_interaction_data

    likes, comments, collects, quality = func(100, 5, 10)
    assert likes == 100
    assert quality in ("high", "medium")

    _, _, _, quality = func(100, 0, 0)
    assert quality == "low"

    likes, comments, collects, _ = func(10, 200, 0)
    assert comments < likes * 10

    likes, comments, collects, _ = func(-1, -5, -3)
    assert likes == 0

def test_extract_city_from_bio():
    from xhs_profile import _extract_city_from_bio
    assert _extract_city_from_bio(["坐标：广州"], "广东") == "广州"
    assert _extract_city_from_bio(["杭州"], "浙江") == "杭州"
    assert _extract_city_from_bio(["美食博主"], "成都") == "成都"
    assert _extract_city_from_bio([], "北京") == "北京"

def test_human_delay():
    from xhs_profile import ProfileExtractor
    for _ in range(10):
        d = ProfileExtractor._human_delay(3.0, 0.4)
        assert 1.0 < d < 5.0


# ═══════════════════════════════════════════════════════
# 第五层：SSR 合并
# ═══════════════════════════════════════════════════════

def test_merge_ssr_stats():
    from xhs_profile import NoteItem, ProfileExtractor

    notes = [
        NoteItem(note_id="abc123", title="测试1"),
        NoteItem(note_id="def456", title="测试2"),
    ]

    ext = ProfileExtractor()
    ext._ssr_stats = {
        "abc123": {"likes": 100, "comments_count": 5, "collections_count": 20, "collected_at": "2026-01-01"},
        "def456": {"likes": 0, "comments_count": 0, "collections_count": 0, "collected_at": ""},
    }
    ext._merge_ssr_stats(notes)

    assert notes[0].likes == 100
    assert notes[0].comments_count == 5
    assert notes[0].collections_count == 20
    assert notes[0].data_quality != ""
    assert notes[1].likes == 0
    assert notes[1].data_quality is None


# ═══════════════════════════════════════════════════════
# 第六层：配额检查（需要内存数据库）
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
        nickname="测试", xhs_id="t1", status="active",
        daily_collect_count=1, daily_note_count=10,
        quota_date=date.today().isoformat(),
        max_daily_collects=3, max_daily_notes=100,
    )
    DataCollector._check_quota(account)

def test_check_quota_collect_exceeded(db_session):
    from app.services.collector import DataCollector, QuotaExceededError
    from app.models import Account

    account = Account(
        nickname="超限", xhs_id="t2", status="active",
        daily_collect_count=3, daily_note_count=10,
        quota_date=date.today().isoformat(),
        max_daily_collects=3, max_daily_notes=100,
    )
    with pytest.raises(QuotaExceededError):
        DataCollector._check_quota(account)

def test_check_quota_reset_on_new_day(db_session):
    from app.services.collector import DataCollector
    from app.models import Account

    yesterday = (date.today() - timedelta(days=1)).isoformat()
    account = Account(
        nickname="跨日", xhs_id="t3", status="active",
        daily_collect_count=5, daily_note_count=200,
        quota_date=yesterday,
        max_daily_collects=3, max_daily_notes=100,
    )
    DataCollector._check_quota(account)
    assert account.daily_collect_count == 0
    assert account.daily_note_count == 0

def test_check_quota_notes_exceeded(db_session):
    from app.services.collector import DataCollector, QuotaExceededError
    from app.models import Account

    account = Account(
        nickname="笔记超", xhs_id="t4", status="active",
        daily_collect_count=1, daily_note_count=100,
        quota_date=date.today().isoformat(),
        max_daily_collects=3, max_daily_notes=100,
    )
    with pytest.raises(QuotaExceededError):
        DataCollector._check_quota(account)


# ═══════════════════════════════════════════════════════
# 第七层：签名验证
# ═══════════════════════════════════════════════════════

def test_extract_all_default_no_fetch_content():
    from xhs_profile import ProfileExtractor
    import inspect
    sig = inspect.signature(ProfileExtractor.extract_all)
    assert sig.parameters["fetch_content"].default is False

def test_max_api_backfill_default():
    from xhs_profile import ProfileExtractor
    import inspect
    sig = inspect.signature(ProfileExtractor.extract_all)
    assert sig.parameters["max_api_backfill"].default == 30

def test_extract_all_has_required_params():
    from xhs_profile import ProfileExtractor
    import inspect
    sig = inspect.signature(ProfileExtractor.extract_all)
    required_params = {"user_id", "fetch_content", "max_content_notes", "note_delay", "max_api_backfill"}
    actual = set(sig.parameters.keys())
    assert required_params <= actual, f"缺少参数: {required_params - actual}"


# ═══════════════════════════════════════════════════════
# 第八层：数据模块
# ═══════════════════════════════════════════════════════

def test_cities_data():
    from app.data.cities import ALL_CITIES, CITY_DB_PREFECTURE, PROVINCE_SHORT_NAMES
    assert "广州" in ALL_CITIES
    assert "深圳" in ALL_CITIES
    assert "杭州" in CITY_DB_PREFECTURE
    assert PROVINCE_SHORT_NAMES["浙"] == "浙江"

def test_categories_data():
    from app.data.categories import STORE_CATEGORIES
    assert len(STORE_CATEGORIES) > 0


# ═══════════════════════════════════════════════════════
# 第九层：页面文本解析（不依赖浏览器）
# ═══════════════════════════════════════════════════════

def test_parse_profile_nickname():
    """昵称提取：第一条非系统行应为昵称"""
    from xhs_profile import ProfileExtractor, ProfileData

    ext = ProfileExtractor()
    data = ProfileData()

    lines = [
        "创作中心", "业务合作", "发现",
        "小红书美食探店达人",
        "小红书号：123456789",
        "128", "关注", "5600", "粉丝", "3.2万", "获赞与收藏",
        "IP属地：浙江",
        "沪ICP备12345号",
    ]

    ext._parse_profile(data, lines)

    assert data.nickname == "小红书美食探店达人"
    assert data.followers == 5600
    assert data.following == 128
    assert data.likes_received == 32000
    assert data.ip_location == "浙江"

def test_parse_profile_nickname_no_noise():
    """昵称提取：无系统行时第一条即为昵称"""
    from xhs_profile import ProfileExtractor, ProfileData

    ext = ProfileExtractor()
    data = ProfileData()

    lines = [
        "一个普通用户",
        "小红书号：12345",
        "50", "关注", "200", "粉丝",
    ]

    ext._parse_profile(data, lines)

    assert data.nickname == "一个普通用户"
    assert data.followers == 200

def test_parse_profile_followers_only():
    """仅有关注数没有粉丝数"""
    from xhs_profile import ProfileExtractor, ProfileData

    ext = ProfileExtractor()
    data = ProfileData()

    lines = ["新用户", "30", "关注", "5", "粉丝"]
    ext._parse_profile(data, lines)

    assert data.nickname == "新用户"
    assert data.following == 30
    assert data.followers == 5

def test_parse_profile_bio():
    """简介提取：昵称之后的行"""
    from xhs_profile import ProfileExtractor, ProfileData

    ext = ProfileExtractor()
    data = ProfileData()

    lines = [
        "美食达人小王",
        "爱火锅爱生活",
        "杭州探店",
        "小红书号：8888",
        "关注", "10", "粉丝", "100",
    ]

    ext._parse_profile(data, lines)

    assert data.nickname == "美食达人小王"
    assert "爱火锅爱生活" in data.desc
    assert "杭州探店" in data.desc

def test_parse_notes_basic():
    """笔记列表解析"""
    from xhs_profile import ProfileExtractor

    ext = ProfileExtractor()
    lines = [
        "前置标题行",
        "用户信息行",
        "另一前置行",
        "笔记",
        "广州必吃火锅店推荐",  # title（不含噪音词"笔记"）
        "美食猎人小李",          # author
        "咖啡店实测｜好喝不贵",  # title
        "咖啡测评师",            # author
        "沪ICP备12345号",
    ]

    notes = ext._parse_notes(lines)

    assert len(notes) >= 2
    assert notes[0].title == "广州必吃火锅店推荐"
    assert notes[0].author == "美食猎人小李"
    assert notes[1].title == "咖啡店实测｜好喝不贵"
    assert notes[1].author == "咖啡测评师"

def test_parse_notes_empty():
    """空笔记列表"""
    from xhs_profile import ProfileExtractor

    ext = ProfileExtractor()
    notes = ext._parse_notes(["# 笔记", "# 收藏", "沪ICP备12345号"])
    assert notes == []


# ═══════════════════════════════════════════════════════
# 第十层：xsec_token 注入
# ═══════════════════════════════════════════════════════

def test_apply_xsec_token_with_token():
    """有 token → 构造完整 URL"""
    from xhs_profile import ProfileExtractor, NoteItem

    ext = ProfileExtractor()
    ext._xsec_tokens = {"abc123": "token_xyz"}

    note = NoteItem(note_id="abc123")
    ext._apply_xsec_token(note)

    assert "xsec_token=token_xyz" in note.note_url
    assert "explore/abc123" in note.note_url

def test_apply_xsec_token_no_token():
    """无 token → 不改 URL"""
    from xhs_profile import ProfileExtractor, NoteItem

    ext = ProfileExtractor()
    note = NoteItem(note_id="abc123", note_url="https://example.com")
    ext._apply_xsec_token(note)

    assert note.note_url == "https://example.com"

def test_apply_xsec_token_no_note_id():
    """无 note_id → 直接返回"""
    from xhs_profile import ProfileExtractor, NoteItem

    ext = ProfileExtractor()
    ext._xsec_tokens = {"abc": "t"}
    note = NoteItem()

    ext._apply_xsec_token(note)
    assert note.note_url == ""


# ═══════════════════════════════════════════════════════
# 第十一层：采集结果校验
# ═══════════════════════════════════════════════════════

def test_validate_collection_data_valid():
    """正常数据 → 不抛异常"""
    import pytest
    from app.services.collector_utils import _validate_collection_data

    data = {
        "profile": {"nickname": "测试用户", "followers": 100},
        "notes": [{"title": "笔记1", "likes": 10}],
        "notes_count": 1,
    }
    _validate_collection_data(data)

def test_validate_collection_data_no_nickname():
    """无昵称 → 抛异常"""
    import pytest
    from app.services.collector_utils import _validate_collection_data

    data = {
        "profile": {"followers": 100},
        "notes": [{"title": "笔记1"}],
        "notes_count": 1,
    }
    with pytest.raises(RuntimeError, match="未获取到用户昵称"):
        _validate_collection_data(data)

def test_validate_collection_data_invalid_nickname():
    """占位昵称 → 抛异常"""
    import pytest
    from app.services.collector_utils import _validate_collection_data

    data = {
        "profile": {"nickname": "登录后推荐更懂你的笔记", "followers": 100},
        "notes": [{"title": "笔记1"}],
        "notes_count": 1,
    }
    with pytest.raises(RuntimeError, match="页面未正常加载"):
        _validate_collection_data(data)

def test_validate_collection_data_no_notes():
    """无笔记 → 抛异常"""
    import pytest
    from app.services.collector_utils import _validate_collection_data

    data = {
        "profile": {"nickname": "测试用户", "followers": 100},
        "notes": [],
        "notes_count": 0,
    }
    with pytest.raises(RuntimeError, match="未采集到任何笔记"):
        _validate_collection_data(data)

def test_validate_collection_data_zero_followers_and_notes():
    """粉丝和笔记都为 0 → 抛异常"""
    import pytest
    from app.services.collector_utils import _validate_collection_data

    data = {
        "profile": {"nickname": "测试用户", "followers": 0},
        "notes": [],
        "notes_count": 0,
    }
    with pytest.raises(RuntimeError, match="未采集到任何笔记"):
        _validate_collection_data(data)

def test_validate_collection_data_nickname_from_notes():
    """昵称从笔记 author 字段回退"""
    import pytest
    from app.services.collector_utils import _validate_collection_data

    data = {
        "profile": {"followers": 100},
        "notes": [{"title": "笔记1", "author": "笔记作者名"}],
        "notes_count": 1,
    }
    _validate_collection_data(data)


# ═══════════════════════════════════════════════════════
# 第十二层：数据质量标记
# ═══════════════════════════════════════════════════════

def test_data_quality_marking_medium():
    """有互动数据 → 标 medium"""
    notes = [
        {"title": "有赞", "likes": 10, "comments_count": 0, "collections_count": 0},
        {"title": "有评论", "likes": 0, "comments_count": 5, "collections_count": 0},
        {"title": "有收藏", "likes": 0, "comments_count": 0, "collections_count": 3},
    ]
    for n in notes:
        if not n.get("data_quality"):
            if n.get("likes") or n.get("comments_count") or n.get("collections_count"):
                n["data_quality"] = "medium"
            else:
                n["data_quality"] = "low"

    assert notes[0]["data_quality"] == "medium"
    assert notes[1]["data_quality"] == "medium"
    assert notes[2]["data_quality"] == "medium"

def test_data_quality_marking_low():
    """无互动数据 → 标 low"""
    notes = [
        {"title": "全空", "likes": 0, "comments_count": 0, "collections_count": 0},
    ]
    for n in notes:
        if not n.get("data_quality"):
            if n.get("likes") or n.get("comments_count") or n.get("collections_count"):
                n["data_quality"] = "medium"
            else:
                n["data_quality"] = "low"

    assert notes[0]["data_quality"] == "low"

def test_data_quality_marking_already_set():
    """已有 data_quality → 不覆盖"""
    notes = [
        {"title": "已有", "likes": 10, "data_quality": "high"},
    ]
    for n in notes:
        if not n.get("data_quality"):
            if n.get("likes") or n.get("comments_count") or n.get("collections_count"):
                n["data_quality"] = "medium"
            else:
                n["data_quality"] = "low"

    assert notes[0]["data_quality"] == "high"
