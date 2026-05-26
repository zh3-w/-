"""采集工具函数 — 从路由中提取的独立采集逻辑"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import STATES_DIR
from app.models import ManualCollection, Influencer
# DataCollector 引用改为函数内懒加载，避免与 collector.py 循环导入

logger = logging.getLogger("collector_utils")


def compute_max_likes(notes: list[dict], exclude_low_quality: bool = False) -> dict:
    """从笔记数据计算最高点赞统计

    Args:
        notes: 笔记列表
        exclude_low_quality: 是否排除 data_quality="low" 的笔记
    """
    now = datetime.now()
    cutoff_30d = now - timedelta(days=30)
    cutoff_7d = now - timedelta(days=7)

    max_likes = 0
    max_likes_30d = 0
    max_likes_7d = 0
    filtered = 0

    for n in notes:
        if exclude_low_quality and n.get("data_quality") == "low":
            filtered += 1
            continue
        likes = n.get("likes", 0) or 0
        if likes > max_likes:
            max_likes = likes

        # collected_at 作为近似发布时间
        raw = (n.get("collected_at") or "").strip()
        note_date = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                note_date = datetime.strptime(raw, fmt)
                break
            except (ValueError, TypeError):
                continue

        if note_date:
            if note_date >= cutoff_30d and likes > max_likes_30d:
                max_likes_30d = likes
            if note_date >= cutoff_7d and likes > max_likes_7d:
                max_likes_7d = likes

    return {
        "max_likes": max_likes,
        "max_likes_30d": max_likes_30d,
        "max_likes_7d": max_likes_7d,
    }

# 收集结果中应被视为"采集无效"的昵称（页面未正常加载时的占位文案）
_INVALID_NICKNAMES = {
    "登录后推荐更懂你的笔记",
    "未连接到服务器",
    "页面加载失败",
    "找不到该页面",
    "小红书",
}


def _validate_collection_data(data: dict) -> None:
    """校验采集结果是否有效，无效则抛出 RuntimeError"""
    profile = data.get("profile", {})
    notes = data.get("notes", [])
    notes_count = data.get("notes_count", 0)
    nickname = profile.get("nickname", "") or (
        notes[0].get("author", "") if notes else ""
    )

    # 1. 昵称为空
    if not nickname:
        raise RuntimeError("采集结果异常：未获取到用户昵称，数据已丢弃")

    # 2. 昵称是占位文案（页面未正常加载）
    if nickname in _INVALID_NICKNAMES:
        raise RuntimeError(f"采集结果异常：页面未正常加载（昵称={nickname}），数据已丢弃")

    # 3. 没有任何笔记
    if notes_count == 0:
        raise RuntimeError(f"采集结果异常：未采集到任何笔记，数据已丢弃")

    # 4. 粉丝数为 0 且无笔记（典型的空页面）
    followers = profile.get("followers", 0)
    if followers == 0 and notes_count == 0:
        raise RuntimeError("采集结果异常：粉丝数和笔记数均为 0，数据已丢弃")


def _sync_to_influencer(target_id: str, record: ManualCollection, db: Session,
                        exclude_low_quality: bool = False) -> None:
    """将 ManualCollection 中的采集结果同步到达人库（Influencer 表）

    Args:
        target_id: 目标小红书号
        record: 采集记录
        db: 数据库 session
        exclude_low_quality: 是否排除 data_quality="low" 的笔记后计算统计量
    """
    profile = json.loads(record.profile_data) if record.profile_data else {}
    notes_raw = json.loads(record.notes_data) if record.notes_data else []

    if not profile and notes_raw:
        profile = {"nickname": notes_raw[0].get("author", "")}

    # 可选过滤低质量笔记
    notes = [n for n in notes_raw
             if not (exclude_low_quality and n.get("data_quality") == "low")]
    filtered_count = len(notes_raw) - len(notes)

    # 去重键优先使用 profile 中的真实 xhs_id（小红书号），
    # 其次 fallback 到搜索时的 target_id，最后才用 URL user_id
    target_xhs_id = profile.get("xhs_id", "") or target_id or profile.get("user_id", "")
    if not target_xhs_id:
        logger.warning("无法确定小红书号，跳过达人库同步")
        return

    # 计算互动指标
    likes_list = [n.get("likes", 0) for n in notes]
    avg_likes = round(sum(likes_list) / len(likes_list)) if likes_list else 0
    followers = profile.get("followers", 0) or 1
    engagement_rate = f"{round(avg_likes / followers * 100, 2)}%" if followers else "0%"

    # 最高点赞（同样过滤低质量）
    ml = compute_max_likes(notes_raw, exclude_low_quality=exclude_low_quality)

    if filtered_count:
        logger.info("同步达人库时过滤了 %d 条低质量笔记", filtered_count)

    # 查重
    existing = db.query(Influencer).filter(Influencer.xhs_id == target_xhs_id).first()

    if existing:
        existing.nickname = profile.get("nickname", existing.nickname)
        existing.avatar = profile.get("avatar", existing.avatar)
        existing.bio = profile.get("bio", existing.bio)
        existing.ip_location = profile.get("ip_location", existing.ip_location)
        existing.location = profile.get("location", existing.location)
        existing.followers = followers
        existing.following = profile.get("following", existing.following)
        existing.likes_received = profile.get("likes_received", existing.likes_received)
        existing.notes_count = len(notes)
        existing.avg_likes = avg_likes
        existing.engagement_rate = engagement_rate
        existing.max_likes = ml["max_likes"]
        existing.max_likes_30d = ml["max_likes_30d"]
        existing.max_likes_7d = ml["max_likes_7d"]
        existing.last_collected_at = datetime.now()
        existing.source_collection_id = record.id
        logger.info("达人库更新: %s (%s)", existing.nickname, target_xhs_id)
    else:
        influencer = Influencer(
            xhs_id=target_xhs_id,
            nickname=profile.get("nickname", ""),
            avatar=profile.get("avatar", ""),
            bio=profile.get("bio", ""),
            ip_location=profile.get("ip_location", ""),
            location=profile.get("location", ""),
            followers=followers,
            following=profile.get("following", 0),
            likes_received=profile.get("likes_received", 0),
            notes_count=len(notes),
            avg_likes=avg_likes,
            engagement_rate=engagement_rate,
            max_likes=ml["max_likes"],
            max_likes_30d=ml["max_likes_30d"],
            max_likes_7d=ml["max_likes_7d"],
            source_collection_id=record.id,
            first_collected_at=datetime.now(),
            last_collected_at=datetime.now(),
        )
        db.add(influencer)
        logger.info("达人库新增: %s (%s)", profile.get("nickname", ""), target_xhs_id)

    db.commit()


def do_manual_collect_standalone(
    target_id: str, state_account, db: Session
) -> dict:
    """执行一次主动采集并保存记录，返回摘要 dict

    这是从 collection.py 的 _do_manual_collect 提取的独立版本，
    供 task_worker 和路由共同使用。
    采集完成后自动同步到达人库（Influencer 表）。
    """
    state_path = str(STATES_DIR / Path(state_account.state_file))

    # 检查每日采集配额（手动采集也需要遵守配额限制）
    from app.services.collector import DataCollector
    DataCollector._check_quota(state_account)

    from xhs_client import XiaoHongShuClient
    from xhs_profile import ProfileExtractor

    client = XiaoHongShuClient(headless=True, storage_state=state_path).start()
    try:
        logged_in = client.ensure_login()
        if not logged_in:
            raise RuntimeError(f"账号 {state_account.nickname} 的登录态已过期")

        extractor = ProfileExtractor(client)
        if "user/profile" in client.page.url:
            extractor._loaded_user_id = target_id
        data = extractor.extract_all(
            target_id, fetch_content=True
        )
        if not data:
            raise RuntimeError("采集返回为空")
    finally:
        client.close()

    # 记录实际抓取的笔记详情数量（用于配额统计）
    content_fetched = data.get("content_fetched_count", 0) or 0
    if content_fetched == 0:
        content_fetched = data.get("notes_count", 0) or 0

    # ── 校验采集结果是否有效 ──
    _validate_collection_data(data)

    # 保存
    profile = data.get("profile", {})
    notes = data.get("notes", [])
    # 根据互动数据标记质量
    for n in notes:
        if not n.get("data_quality"):
            if n.get("likes") or n.get("comments_count") or n.get("collections_count"):
                n["data_quality"] = "medium"
            else:
                n["data_quality"] = "low"
    notes_count = data.get("notes_count", 0)

    nickname = profile.get("nickname", "") or (
        notes[0].get("author", "") if notes else ""
    )
    record = ManualCollection(
        target_xhs_id=target_id,
        target_nickname=nickname,
        state_account_id=state_account.id,
        profile_data=json.dumps(profile, ensure_ascii=False),
        notes_data=json.dumps(notes, ensure_ascii=False),
        notes_count=notes_count,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    # 更新每日配额
    state_account.daily_collect_count = (state_account.daily_collect_count or 0) + 1
    DataCollector._update_note_quota(state_account, content_fetched)

    # ── 自动同步到达人库 ──
    try:
        _sync_to_influencer(target_id, record, db)
    except Exception as e:
        logger.warning("同步到达人库失败（不影响采集结果）: %s", e)

    return {
        "id": record.id,
        "target_xhs_id": target_id,
        "target_nickname": nickname,
        "notes_count": notes_count,
        "profile_summary": {
            "nickname": profile.get("nickname", ""),
            "followers": profile.get("followers", 0),
            "following": profile.get("following", 0),
            "likes_received": profile.get("likes_received", 0),
            "ip_location": profile.get("ip_location", ""),
        },
        "top_notes": [
            {
                "title": n.get("title", "")[:40],
                "likes": n.get("likes", 0),
                "comments": n.get("comments_count", 0),
                "collects": n.get("collections_count", 0),
                "collected_at": n.get("collected_at", ""),
            }
            for n in notes[:5]
        ],
    }