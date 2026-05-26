"""分析结果路由"""
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Account, AnalysisResult, Collection, ManualCollection, Influencer, SystemConfig
from app.services.analyzer import Analyzer
from app.services.ai_analyzer import analyze_influencer

router = APIRouter()


@router.post("/api/analysis/{account_id}")
def run_analysis(account_id: int, db: Session = Depends(get_db)):
    """对指定账号执行分析"""
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(404, "账号不存在")

    analyzer = Analyzer(db)
    results = analyzer.analyze_account(account_id)
    return {"message": f"分析完成", "result_count": len(results)}


@router.post("/api/analysis/all")
def run_analysis_all(db: Session = Depends(get_db)):
    """分析所有活跃账号"""
    analyzer = Analyzer(db)
    results = analyzer.analyze_all()
    return {"message": f"分析完成", "result_count": len(results)}


@router.get("/api/analysis/{account_id}/results")
def get_analysis_results(account_id: int, db: Session = Depends(get_db)):
    """获取账号的分析结果（每个类型只返回最新一条）"""
    results = (
        db.query(AnalysisResult)
        .filter(AnalysisResult.account_id == account_id)
        .order_by(AnalysisResult.created_at.desc())
        .all()
    )
    # 每个 result_type 只保留最新的那条
    seen_types: set[str] = set()
    deduped = []
    for r in results:
        if r.result_type not in seen_types:
            seen_types.add(r.result_type)
            deduped.append(r)
    return [
        {
            "id": r.id,
            "result_type": r.result_type,
            "data": r.result_data,
            "created_at": r.created_at.isoformat(),
        }
        for r in deduped
    ]


@router.post("/api/analysis/{account_id}/ai")
async def ai_analysis(account_id: int, db: Session = Depends(get_db)):
    """对指定账号执行 AI 深度分析"""
    account = db.query(Account).filter(Account.id == account_id).first()
    if not account:
        raise HTTPException(404, "账号不存在")

    # 获取最新采集数据
    collection = (
        db.query(Collection)
        .filter(Collection.account_id == account_id)
        .order_by(Collection.collected_at.desc())
        .first()
    )
    if not collection:
        raise HTTPException(400, "该账号没有采集数据，请先采集")

    profile = json.loads(collection.profile_data) if collection.profile_data else {}
    notes = json.loads(collection.notes_data) if collection.notes_data else []

    if not notes:
        raise HTTPException(400, "没有笔记数据，无法 AI 分析")

    # 从 DB 读取 API 配置
    def _cfg(key: str, default: str = "") -> str:
        entry = db.query(SystemConfig).filter(SystemConfig.key == key).first()
        return entry.value if entry else default

    provider = _cfg("ai_api_provider", "deepseek")
    api_key = _cfg(f"{provider}_api_key", "")
    model = _cfg(f"{provider}_model", "")

    if not api_key:
        raise HTTPException(400, "未配置 AI API Key，请先在系统设置中配置")

    # 调 AI API
    result = await analyze_influencer(profile, notes, provider=provider, api_key=api_key, model=model)

    if "error" in result:
        raise HTTPException(502, result["error"])

    # 保存 AI 结果 — 创建/更新达人库记录
    xhs_id = account.xhs_id or profile.get("xhs_id", "")
    if xhs_id:
        influencer = db.query(Influencer).filter(Influencer.xhs_id == xhs_id).first()
        if not influencer:
            likes_list = [n.get("likes", 0) for n in notes]
            avg_likes = round(sum(likes_list) / len(likes_list)) if likes_list else 0
            followers = profile.get("followers", 0) or 1
            influencer = Influencer(
                xhs_id=xhs_id,
                nickname=account.nickname,
                followers=followers,
                notes_count=len(notes),
                avg_likes=avg_likes,
                engagement_rate=f"{round(avg_likes/followers*100,2)}%" if followers else "0%",
                source_collection_id=collection.id,
            )
            db.add(influencer)
            db.flush()

        influencer.ai_summary = result.get("summary", "")
        influencer.ai_insights = json.dumps(result, ensure_ascii=False)
        influencer.ai_updated_at = datetime.now()

        categories = result.get("categories", [])
        if categories:
            existing = json.loads(influencer.categories) if influencer.categories else []
            influencer.categories = json.dumps(list(dict.fromkeys(existing + categories)), ensure_ascii=False)

        db.commit()

    return {
        "message": "AI 分析完成",
        "summary": result.get("summary", ""),
        "categories": result.get("categories", []),
        "content_style": result.get("content_style", {}),
        "audience": result.get("audience", {}),
        "engagement_analysis": result.get("engagement_analysis", {}),
        "brand_value": result.get("brand_value", {}),
    }


@router.get("/api/analysis/summary")
def get_summary(db: Session = Depends(get_db)):
    """整体分析摘要"""
    total_accounts = db.query(Account).count()
    active_accounts = db.query(Account).filter(Account.status == "active").count()
    from app.models import Collection, ManualCollection
    total_collections = db.query(Collection).count()
    total_notes = db.query(Collection).with_entities(
        Collection.notes_count
    ).all()
    notes_sum = sum(c.notes_count or 0 for c in total_notes)

    manual_count = db.query(ManualCollection).count()
    manual_notes = db.query(ManualCollection).with_entities(
        ManualCollection.notes_count
    ).all()
    manual_notes_sum = sum(c.notes_count or 0 for c in manual_notes)

    return {
        "total_accounts": total_accounts,
        "active_accounts": active_accounts,
        "total_collections": total_collections,
        "total_notes": notes_sum,
        "manual_collections": manual_count,
        "manual_notes": manual_notes_sum,
    }


# ── 手动采集数据分析 ──────────────────────────────


@router.get("/api/analysis/manual-list")
def list_manual_collections_for_analysis(db: Session = Depends(get_db)):
    """返回有笔记数据的手动采集记录列表（含 has_analysis 标记）"""
    records = (
        db.query(ManualCollection)
        .filter(
            ManualCollection.notes_data.isnot(None),
            ManualCollection.notes_data != "",
            ManualCollection.notes_data != "[]",
        )
        .order_by(ManualCollection.created_at.desc())
        .all()
    )
    analyzed_ids = set(
        row[0] for row in db.query(AnalysisResult.collection_id)
        .filter(AnalysisResult.account_id == -1)
        .distinct()
        .all()
    )
    return [
        {
            "id": r.id,
            "target_xhs_id": r.target_xhs_id,
            "target_nickname": r.target_nickname or "",
            "notes_count": r.notes_count,
            "has_analysis": r.id in analyzed_ids,
            "created_at": r.created_at.isoformat(),
        }
        for r in records
    ]


@router.post("/api/analysis/manual/all")
def run_all_manual_analysis(db: Session = Depends(get_db)):
    """批量分析所有手动采集记录"""
    analyzer = Analyzer(db)
    results = analyzer.analyze_all_manual()
    return {"message": f"全部手动采集分析完成", "result_count": len(results)}


@router.post("/api/analysis/manual/{manual_id}")
def run_manual_analysis(manual_id: int, db: Session = Depends(get_db)):
    """对手动采集记录执行分析"""
    analyzer = Analyzer(db)
    results = analyzer.analyze_manual(manual_id)
    return {"message": "手动采集分析完成", "result_count": len(results)}


@router.get("/api/analysis/manual/{manual_id}/results")
def get_manual_analysis_results(manual_id: int, db: Session = Depends(get_db)):
    """获取手动采集记录的分析结果"""
    results = (
        db.query(AnalysisResult)
        .filter(
            AnalysisResult.collection_id == manual_id,
            AnalysisResult.account_id == -1,
        )
        .order_by(AnalysisResult.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "result_type": r.result_type,
            "data": r.result_data,
            "created_at": r.created_at.isoformat(),
        }
        for r in results
    ]
