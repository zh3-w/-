#!/bin/bash
# 小红书授权分析系统 — Linux 一键部署脚本
set -e

echo "============================================"
echo "  小红书授权分析系统 - 安装"
echo "============================================"
echo ""

# 检查 Python
PYTHON=""
for cmd in python3 python; do
    if command -v $cmd &>/dev/null; then
        PYTHON=$cmd
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo "[错误] 未检测到 Python，请先安装 Python 3.10+"
    exit 1
fi
echo "[OK] Python: $($PYTHON --version)"

# 检查 venv
if [ ! -d "venv" ]; then
    echo "[1/3] 创建虚拟环境..."
    $PYTHON -m venv venv
else
    echo "[1/3] 虚拟环境已存在"
fi

# 激活 venv
source venv/bin/activate

# 安装依赖
echo "[2/3] 安装 Python 依赖..."
pip install -q -r requirements.txt

# 安装 Playwright 浏览器
echo "[3/4] 安装 Chromium 浏览器..."
playwright install chromium
playwright install-deps chromium 2>/dev/null || true

# 下载 Obscura 轻量级浏览器（可选）
echo "[4/4] 下载 Obscura 轻量级浏览器..."
if [ ! -f "obscura" ]; then
    # 自动检测架构并下载
    ARCH="x86_64"
    if [ "$(uname -m)" = "aarch64" ] || [ "$(uname -m)" = "arm64" ]; then
        ARCH="aarch64"
    fi
    OBSCURA_URL="https://github.com/obscura-browser/obscura/releases/latest/download/obscura-linux-${ARCH}"
    echo "  下载 $OBSCURA_URL ..."
    curl -L -o obscura "$OBSCURA_URL" 2>/dev/null && chmod +x obscura && echo "  [OK] Obscura 已下载" || echo "  [忽略] Obscura 下载失败（不影响主功能）"
else
    echo "  [OK] Obscura 已存在"
fi

echo ""
echo "============================================"
echo "  安装完成！"
echo "============================================"
echo ""
echo "启动方式:"
echo "  bash start.sh"
echo ""
echo "管理后台: http://服务器IP:8000/admin"
echo ""
