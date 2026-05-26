# -*- coding: utf-8 -*-
"""数据导出 — JSON / CSV"""
import json
import csv
import os
from datetime import datetime

import config


def export_json(data: dict, filepath: str = None):
    """导出为 JSON 文件"""
    if filepath is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = os.path.join(config.OUTPUT_DIR, f"profile_{ts}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"[OK] JSON 已导出: {filepath}")
    return filepath


def export_csv(profiles: list[dict], notes: list[dict], dirpath: str = None):
    """导出为 CSV 文件（profiles.csv + notes.csv）"""
    if dirpath is None:
        dirpath = config.OUTPUT_DIR
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    # 用户资料
    if profiles:
        p_path = os.path.join(dirpath, f"profiles_{ts}.csv")
        with open(p_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=profiles[0].keys())
            writer.writeheader()
            writer.writerows(profiles)
        print(f"[OK] 用户资料 CSV: {p_path}")

    # 笔记
    if notes:
        n_path = os.path.join(dirpath, f"notes_{ts}.csv")
        with open(n_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=notes[0].keys())
            writer.writeheader()
            writer.writerows(notes)
        print(f"[OK] 笔记 CSV: {n_path}")

    return dirpath


def print_report(data: dict):
    """控制台打印格式化报告"""
    p = data.get("profile", {})
    notes = data.get("notes", [])

    print("\n" + "=" * 50)
    print("【达人主页数据报告】")
    print("=" * 50)
    print(f"  昵称:       {p.get('nickname', '-')}")
    print(f"  小红书号:   {p.get('xhs_id', '-')}")
    print(f"  简介:       {p.get('bio', '-')}")
    print(f"  IP属地:     {p.get('ip_location', '-')}")
    print(f"  关注:       {p.get('following', 0)}")
    print(f"  粉丝:       {p.get('followers', 0)}")
    print(f"  获赞与收藏: {p.get('likes_received', 0)}")
    print(f"  笔记数:     {data.get('notes_count', 0)}")
    print("-" * 50)
    if notes:
        print(f"  最近笔记:")
        for n in notes[:5]:
            pin = "📌 " if n.get("is_pinned") else "   "
            print(f"    {pin}{n.get('title', '-')}  (by {n.get('author', '-')})")
    print("=" * 50)
