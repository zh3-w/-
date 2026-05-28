# -*- coding: utf-8 -*-
"""批量调度 — 逐个处理用户，间隔控制，进度追踪"""
import time
import random
import os
import sys
from datetime import datetime

import config
from xhs_client import XiaoHongShuClient
from xhs_profile import ProfileExtractor
from xhs_export import export_json, export_csv, print_report


class BatchRunner:
    """批量采集调度器"""

    def __init__(self, headless=True, storage_state=None):
        self.headless = headless
        self.storage_state = storage_state or config.STATE_FILE
        self.client = None
        self.results = []

    def run(self, user_ids: list[str], min_delay: int = None):
        """逐个处理用户列表"""
        if min_delay is None:
            min_delay = config.BATCH_DELAY[0]
        max_delay = config.BATCH_DELAY[1]

        print(f"\n{'=' * 50}")
        print(f"批量采集: {len(user_ids)} 个用户")
        print(f"{'=' * 50}\n")

        # 连接全局 Edge（方案 B — 需预先启动 CDP 端口）
        from playwright.sync_api import sync_playwright
        _pw_batch = sync_playwright().__enter__()
        try:
            _browser_batch = _pw_batch.chromium.connect_over_cdp("http://127.0.0.1:9222")
            _ctx_batch = _browser_batch.contexts[0] if _browser_batch.contexts else _browser_batch.new_context()
            _page_batch = _ctx_batch.pages[0] if _ctx_batch.pages else _ctx_batch.new_page()
        except Exception as e:
            print(f"[ERROR] 无法连接 Edge CDP: {e}。请先运行 start_chrome_cdp.bat")
            return

        extractor = ProfileExtractor()
        extractor.set_page(_page_batch)
        total = len(user_ids)

        for idx, uid in enumerate(user_ids, 1):
            print(f"\n[{idx}/{total}] 处理用户: {uid}")
            print("-" * 40)

            try:
                data = extractor.extract_all(uid)
                self.results.append(data)
                print_report(data)

                # 逐个保存
                export_json(data)

            except Exception as e:
                print(f"[ERROR] 用户 {uid} 采集失败: {e}")
                self.results.append({
                    "profile": {"user_id": uid, "error": str(e)},
                    "notes": [],
                    "notes_count": 0,
                })

            # 用户间延迟（最后一个不延迟）
            if idx < total:
                delay = random.uniform(min_delay, max_delay)
                print(f"[INFO] 等待 {delay:.0f} 秒后处理下一个...")
                time.sleep(delay)

        self.client.close()
        self._save_summary()

    def run_from_file(self, filepath: str):
        """从文件读取用户 ID 列表（每行一个）"""
        if not os.path.exists(filepath):
            print(f"[ERROR] 文件不存在: {filepath}")
            return
        with open(filepath, "r", encoding="utf-8") as f:
            ids = [line.strip() for line in f if line.strip()]
        if not ids:
            print(f"[ERROR] 文件为空: {filepath}")
            return
        # 去重
        ids = list(dict.fromkeys(ids))
        self.run(ids)

    def _save_summary(self):
        """汇总保存"""
        profiles = [r["profile"] for r in self.results]
        all_notes = []
        for r in self.results:
            all_notes.extend(r["notes"])

        export_csv(profiles, all_notes)

        # 汇总 JSON
        summary = {
            "time": datetime.now().isoformat(),
            "total": len(self.results),
            "results": self.results,
        }
        export_json(summary, os.path.join(
            config.OUTPUT_DIR, f"summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        ))

        success = sum(1 for r in self.results if r.get("notes_count", 0) > 0
                      or r["profile"].get("xhs_id"))
        print(f"\n{'=' * 50}")
        print(f"批量完成: 成功 {success}/{len(self.results)}")
        print(f"{'=' * 50}")
