#!/bin/bash
# 小红书授权分析系统 — 启动脚本
cd "$(dirname "$0")"
source venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
