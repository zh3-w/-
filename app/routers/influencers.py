"""达人库路由 — 管理采集数据与 AI 分析"""
import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from jinja2 import Environment, FileSystemLoader

from app.config import TEMPLATES_DIR
from app.database import get_db
from app.models import Account, Influencer, Collection, ManualCollection, SystemConfig
from app.schemas import (
    InfluencerOut, InfluencerListItem, InfluencerUpdateIn,
)
from app.services.ai_analyzer import analyze_influencer
from app.services.collector_utils import compute_max_likes

_jinja_env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))

logger = logging.getLogger("influencer_router")

router = APIRouter()


# ── 页面 ─────────────────────────────────────


@router.get("/admin/influencers", response_class=HTMLResponse)
def influencer_page():
    """达人库管理页面"""
    html = _jinja_env.get_template("influencers.html").render(active="influencers")
    return HTMLResponse(html)


# ── API ──────────────────────────────────────


@router.get("/api/influencers", response_model=list[InfluencerListItem])
def list_influencers(
    search: str = "",
    contact_status: str = "",
    category: str = "",
    tag: str = "",
    city: str = "",
    has_ai: str = "",
    min_followers: int = 0,
    max_followers: int = 0,
    min_avg_likes: int = 0,
    max_avg_likes: int = 0,
    min_notes: int = 0,
    max_notes: int = 0,
    min_max_likes: int = 0,
    max_likes_dim: str = "all",  # all / 30d / 7d
    sort: str = "-followers",
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """达人库列表，支持搜索和筛选"""
    q = db.query(Influencer)

    if search:
        like = f"%{search}%"
        q = q.filter(
            Influencer.nickname.ilike(like) |
            Influencer.xhs_id.ilike(like) |
            Influencer.bio.ilike(like)
        )

    if contact_status:
        q = q.filter(Influencer.contact_status == contact_status)

    if category:
        q = q.filter(Influencer.categories.ilike(f"%{category}%"))

    if tag:
        q = q.filter(Influencer.tags.ilike(f"%{tag}%"))

    if city:
        q = q.filter(Influencer.location == city)

    if has_ai == "yes":
        q = q.filter(Influencer.ai_updated_at.isnot(None))
    elif has_ai == "no":
        q = q.filter(Influencer.ai_updated_at.is_(None))

    if min_followers > 0:
        q = q.filter(Influencer.followers >= min_followers)
    if max_followers > 0:
        q = q.filter(Influencer.followers <= max_followers)

    if min_avg_likes > 0:
        q = q.filter(Influencer.avg_likes >= min_avg_likes)
    if max_avg_likes > 0:
        q = q.filter(Influencer.avg_likes <= max_avg_likes)

    if min_notes > 0:
        q = q.filter(Influencer.notes_count >= min_notes)
    if max_notes > 0:
        q = q.filter(Influencer.notes_count <= max_notes)

    if min_max_likes > 0:
        if max_likes_dim == "30d":
            q = q.filter(Influencer.max_likes_30d >= min_max_likes)
        elif max_likes_dim == "7d":
            q = q.filter(Influencer.max_likes_7d >= min_max_likes)
        else:
            q = q.filter(Influencer.max_likes >= min_max_likes)

    # 排序
    if sort == "-followers":
        q = q.order_by(Influencer.followers.desc())
    elif sort == "followers":
        q = q.order_by(Influencer.followers.asc())
    elif sort == "-avg_likes":
        q = q.order_by(Influencer.avg_likes.desc())
    elif sort == "-notes_count":
        q = q.order_by(Influencer.notes_count.desc())
    elif sort == "-engagement_rate":
        q = q.order_by(Influencer.engagement_rate.desc().nullslast())
    elif sort == "-last_collected_at":
        q = q.order_by(Influencer.last_collected_at.desc().nullslast())
    else:
        q = q.order_by(Influencer.followers.desc())

    q = q.offset(offset).limit(limit)
    return [InfluencerListItem.model_validate(i) for i in q.all()]


@router.get("/api/influencers/options")
def influencer_options(db: Session = Depends(get_db)):
    """获取分类、标签、城市的选项列表（用于前端下拉框）"""
    # 省级名称（从城市下拉中排除，只保留市级）
    PROVINCES = {
        "河北", "山西", "辽宁", "吉林", "黑龙江", "江苏", "浙江", "安徽",
        "福建", "江西", "山东", "河南", "湖北", "湖南", "广东", "海南",
        "四川", "贵州", "云南", "陕西", "甘肃", "青海", "台湾",
        "内蒙古", "广西", "西藏", "宁夏", "新疆",
    }

    rows = db.query(Influencer.categories, Influencer.tags, Influencer.location).all()
    categories, tags, cities = set(), set(), set()
    for cats_str, tags_str, city in rows:
        if cats_str:
            try:
                for c in json.loads(cats_str):
                    if c.strip():
                        categories.add(c.strip())
            except (json.JSONDecodeError, TypeError):
                pass
        if tags_str:
            try:
                for t in json.loads(tags_str):
                    if t.strip():
                        tags.add(t.strip())
            except (json.JSONDecodeError, TypeError):
                pass
        if city and city.strip() and city.strip() not in PROVINCES:
            cities.add(city.strip())
    return {
        "categories": sorted(categories),
        "tags": sorted(tags),
        "cities": sorted(cities),
    }


@router.get("/api/influencers/count")
def count_influencers(db: Session = Depends(get_db)):
    """达人库统计"""
    total = db.query(Influencer).count()
    by_status = {}
    for status in ("new", "contacted", "negotiating", "cooperated", "archived"):
        count = db.query(Influencer).filter(Influencer.contact_status == status).count()
        if count:
            by_status[status] = count
    return {"total": total, "by_status": by_status}


@router.get("/api/influencers/{influencer_id}", response_model=InfluencerOut)
def get_influencer(influencer_id: int, db: Session = Depends(get_db)):
    """达人详情"""
    influencer = db.query(Influencer).filter(Influencer.id == influencer_id).first()
    if not influencer:
        raise HTTPException(404, "达人不存在")
    return InfluencerOut.model_validate(influencer)


@router.put("/api/influencers/{influencer_id}")
def update_influencer(
    influencer_id: int,
    body: InfluencerUpdateIn,
    db: Session = Depends(get_db),
):
    """更新达人信息（标签/备注/联系状态）"""
    influencer = db.query(Influencer).filter(Influencer.id == influencer_id).first()
    if not influencer:
        raise HTTPException(404, "达人不存在")

    if body.notes:
        influencer.notes = body.notes
    if body.contact_status:
        influencer.contact_status = body.contact_status
    if body.tags:
        influencer.tags = body.tags
    if body.categories:
        influencer.categories = body.categories

    influencer.updated_at = datetime.now()
    db.commit()
    return {"message": "更新成功"}


@router.post("/api/influencers/{influencer_id}/ai-analyze")
async def ai_analyze(influencer_id: int, db: Session = Depends(get_db)):
    """对达人执行 AI 深度分析"""
    influencer = db.query(Influencer).filter(Influencer.id == influencer_id).first()
    if not influencer:
        raise HTTPException(404, "达人不存在")

    # 获取采集数据
    profile = {}
    notes = []

    if influencer.source_collection_id:
        collection = db.query(Collection).filter(
            Collection.id == influencer.source_collection_id
        ).first()
        if collection:
            profile = json.loads(collection.profile_data) if collection.profile_data else {}
            notes = json.loads(collection.notes_data) if collection.notes_data else []
        else:
            # source_collection_id 可能是 manual_collections 的 ID
            manual = db.query(ManualCollection).filter(
                ManualCollection.id == influencer.source_collection_id
            ).first()
            if manual:
                profile = json.loads(manual.profile_data) if manual.profile_data else {}
                notes = json.loads(manual.notes_data) if manual.notes_data else []
    else:
        # 从 manual_collection 找（通过 xhs_id）
        manual = (
            db.query(ManualCollection)
            .filter(ManualCollection.target_xhs_id == influencer.xhs_id)
            .order_by(ManualCollection.created_at.desc())
            .first()
        )
        if manual:
            profile = json.loads(manual.profile_data) if manual.profile_data else {}
            notes = json.loads(manual.notes_data) if manual.notes_data else []

    if not notes:
        raise HTTPException(400, "该达人没有笔记数据，无法分析")

    # 从 DB 读取 API 配置
    def _cfg(key: str, default: str = "") -> str:
        entry = db.query(SystemConfig).filter(SystemConfig.key == key).first()
        return entry.value if entry else default

    provider = _cfg("ai_api_provider", "deepseek")
    api_key = _cfg(f"{provider}_api_key", "")
    model = _cfg(f"{provider}_model", "")

    # 调 AI API
    result = await analyze_influencer(profile, notes, provider=provider, api_key=api_key, model=model)

    if "error" in result:
        raise HTTPException(502, result["error"])

    # 保存 AI 结果到达人库
    influencer.ai_summary = result.get("summary", "")
    influencer.ai_insights = json.dumps(result, ensure_ascii=False)
    influencer.ai_updated_at = datetime.now()

    # 同步更新分类标签
    categories = result.get("categories", [])
    if categories:
        existing = json.loads(influencer.categories) if influencer.categories else []
        merged = list(dict.fromkeys(existing + categories))
        influencer.categories = json.dumps(merged, ensure_ascii=False)

    db.commit()

    return {
        "message": "AI 分析完成",
        "summary": result.get("summary", ""),
        "categories": result.get("categories", []),
        "content_style": result.get("content_style", {}),
    }


@router.delete("/api/influencers/{influencer_id}", status_code=204)
def delete_influencer(influencer_id: int, db: Session = Depends(get_db)):
    """删除达人"""
    influencer = db.query(Influencer).filter(Influencer.id == influencer_id).first()
    if not influencer:
        raise HTTPException(404, "达人不存在")
    db.delete(influencer)
    db.commit()


# ── 从采集结果导入 ────────────────────────────


@router.post("/api/influencers/import/{collection_id}")
def import_from_collection(collection_id: int, db: Session = Depends(get_db)):
    """从采集记录导入到达人库（手动采集或被动采集均可）"""
    # 先查 ManualCollection
    manual = db.query(ManualCollection).filter(
        ManualCollection.id == collection_id
    ).first()
    if manual:
        return _save_to_influencer(manual.target_xhs_id, manual, db)

    # 再查 Collection（被动采集记录）
    collection = db.query(Collection).filter(
        Collection.id == collection_id
    ).first()
    if collection:
        return _save_to_influencer(None, collection, db)

    raise HTTPException(404, "采集记录不存在")


def _save_to_influencer(xhs_id, record, db):
    """保存或更新达人库记录"""
    profile = json.loads(record.profile_data) if hasattr(record, 'profile_data') and record.profile_data else {}
    notes = json.loads(record.notes_data) if hasattr(record, 'notes_data') and record.notes_data else []

    if not profile and notes:
        profile = {"nickname": notes[0].get("author", "")}

    target_xhs_id = xhs_id or profile.get("xhs_id", "") or profile.get("user_id", "")

    if not target_xhs_id:
        raise HTTPException(400, "无法确定小红书号")

    # 计算互动指标
    likes_list = [n.get("likes", 0) for n in notes]
    avg_likes = round(sum(likes_list) / len(likes_list)) if likes_list else 0
    followers = profile.get("followers", 0) or 1
    engagement_rate = f"{round(avg_likes / followers * 100, 2)}%" if followers else "0%"
    ml = compute_max_likes(notes)

    # 查重
    existing = db.query(Influencer).filter(Influencer.xhs_id == target_xhs_id).first()

    collection_id = record.id if hasattr(record, 'id') else None

    if existing:
        existing.nickname = profile.get("nickname", existing.nickname)
        existing.avatar = profile.get("avatar", existing.avatar)
        existing.ip_location = profile.get("ip_location", existing.ip_location)
        existing.location = profile.get("location", existing.location)
        existing.followers = followers
        existing.avg_likes = avg_likes
        existing.engagement_rate = engagement_rate
        existing.max_likes = ml["max_likes"]
        existing.max_likes_30d = ml["max_likes_30d"]
        existing.max_likes_7d = ml["max_likes_7d"]
        existing.notes_count = len(notes)
        existing.last_collected_at = datetime.now()
        existing.source_collection_id = collection_id
        db.commit()
        db.refresh(existing)
        return {"message": "更新达人库成功", "id": existing.id, "is_new": False}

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
        source_collection_id=collection_id,
        first_collected_at=datetime.now(),
        last_collected_at=datetime.now(),
    )
    db.add(influencer)
    db.commit()
    db.refresh(influencer)
    return {"message": "导入达人库成功", "id": influencer.id, "is_new": True}
