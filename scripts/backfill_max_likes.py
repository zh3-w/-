"""回填脚本：为已有达人计算 max_likes/max_likes_30d/max_likes_7d"""
import json
import sys
from pathlib import Path

# 确保能找到 app 包
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal
from app.models import Influencer, Collection, ManualCollection
from app.services.collector_utils import compute_max_likes


def main():
    db = SessionLocal()
    try:
        influencers = db.query(Influencer).all()
        print(f"总达人数量: {len(influencers)}")

        updated_count = 0
        skipped_count = 0

        for inf in influencers:
            notes = []

            # 根据 source_collection_id 查找对应的采集记录
            if inf.source_collection_id:
                # 先查 ManualCollection
                manual = db.query(ManualCollection).filter(
                    ManualCollection.id == inf.source_collection_id
                ).first()
                if manual and manual.notes_data:
                    notes = json.loads(manual.notes_data)
                else:
                    # 再查 Collection（被动采集）
                    coll = db.query(Collection).filter(
                        Collection.id == inf.source_collection_id
                    ).first()
                    if coll and coll.notes_data:
                        notes = json.loads(coll.notes_data)

            if not notes:
                print(f"  [跳过] ID={inf.id} {inf.nickname} — 无笔记数据")
                skipped_count += 1
                continue

            ml = compute_max_likes(notes)
            inf.max_likes = ml["max_likes"]
            inf.max_likes_30d = ml["max_likes_30d"]
            inf.max_likes_7d = ml["max_likes_7d"]
            updated_count += 1
            print(f"  [更新] ID={inf.id} {inf.nickname} — max={ml['max_likes']} 30d={ml['max_likes_30d']} 7d={ml['max_likes_7d']} ({len(notes)} 条笔记)")

        db.commit()
        print(f"\n完成！更新: {updated_count}, 跳过: {skipped_count}")

    finally:
        db.close()


if __name__ == "__main__":
    main()
