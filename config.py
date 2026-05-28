# -*- coding: utf-8 -*-
"""config.py — 根级配置，桥接到 app.config，供 CLI 脚本使用"""
import sys
import os
from pathlib import Path

# --- 优先尝试从 app.config 导入（web 应用上下文） ---
try:
    from app.config import (
        BASE_DIR,
        STATES_DIR,
        OUTPUT_DIR,
        VIEWPORT,
        LOCALE,
        USER_AGENT,
        PAGE_TIMEOUT,
        AFTER_LOAD_DELAY,
        LOGIN_TIMEOUT,
        NOTE_DELAY,
        MAX_CONTENT_NOTES,
        API_BACKFILL_DELAY,
        BATCH_ACCOUNT_DELAY_MIN,
        BATCH_ACCOUNT_DELAY_MAX,
    )

    # xhs_client.py / batch_runner.py 需要的额外属性
    STATE_FILE = str(STATES_DIR / "state.json")
    SCREENSHOT_DIR = str(STATES_DIR)
    SEARCH_DELAY = AFTER_LOAD_DELAY
    BATCH_DELAY = (BATCH_ACCOUNT_DELAY_MIN, BATCH_ACCOUNT_DELAY_MAX)

except ImportError:
    # --- 独立运行（CLI 环境），手动定义 ---
    BASE_DIR = Path(__file__).resolve().parent
    STATES_DIR = BASE_DIR / "states"
    OUTPUT_DIR = BASE_DIR / "output"
    SCREENSHOT_DIR = str(STATES_DIR)

    STATES_DIR.mkdir(exist_ok=True)
    OUTPUT_DIR.mkdir(exist_ok=True)

    STATE_FILE = str(STATES_DIR / "state.json")

    VIEWPORT = {"width": 1280, "height": 720}
    LOCALE = "zh-CN"
    USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    )
    PAGE_TIMEOUT = 30000
    AFTER_LOAD_DELAY = 4
    SEARCH_DELAY = 4
    LOGIN_TIMEOUT = 180
    BATCH_ACCOUNT_DELAY_MIN = 120
    BATCH_ACCOUNT_DELAY_MAX = 300
    BATCH_DELAY = (BATCH_ACCOUNT_DELAY_MIN, BATCH_ACCOUNT_DELAY_MAX)
    NOTE_DELAY = 12.0
    # [DEPRECATED] 正文提取已关闭，笔记间隔抖动不再使用。保留定义避免引用报错。
    NOTE_DELAY_JITTER = 0.4
    # [DEPRECATED] 正文提取已关闭（fetch_content=False），此参数不再生效。保留定义避免引用报错。
    MAX_CONTENT_NOTES = 15
    API_BACKFILL_DELAY = 4.0

# 滚动加载
MAX_SCROLL_ATTEMPTS = 5           # 最大滚动次数
SCROLL_PAUSE = 3.0                # 滚动后等待（秒）

# 采集模式 — True=无头静默，False=可见窗口（验证码时可手动处理）
COLLECT_HEADLESS = False


