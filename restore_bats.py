# encoding: utf-8
import os

content = """@echo off
title 小红书数据分析系统 - 一键安装

echo ============================================
echo   小红书数据分析系统 - 一键安装
echo ============================================
echo.

:: 检查 Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未检测到 Python，请先安装 Python 3.10 或更高版本
    echo        下载地址: https://www.python.org/downloads/
    echo.
    echo   安装时请勾选 "Add Python to PATH"
    pause
    exit /b 1
)
echo [OK] 检测到 Python:
python --version

echo.
echo [1/3] 创建虚拟环境...
if exist venv (
    echo   虚拟环境已存在，跳过
) else (
    python -m venv venv
    echo   虚拟环境创建完成
)

echo.
echo [2/3] 安装 Python 依赖包...
call venv\Scripts\pip.exe install -q -r requirements.txt
if %errorlevel% neq 0 (
    echo [错误] 依赖安装失败，请检查网络连接后重试
    pause
    exit /b 1
)
echo   依赖安装完成

echo.
echo [3/3] 安装 Chromium 浏览器（Playwright）...
call venv\Scripts\python.exe -m playwright install chromium
if %errorlevel% neq 0 (
    echo [警告] Chromium 安装失败
    echo       可后续手动运行: venv\Scripts\python -m playwright install chromium
) else (
    dir /b "%USERPROFILE%\AppData\Local\ms-playwright\chromium-*" >nul 2>&1
    if errorlevel 1 (
        echo [WARN] Chromium 文件未找到，安装可能不完整
        echo       手动重试: venv\Scripts\python -m playwright install chromium
    ) else (
        echo   Chromium 安装完成
    )
)

if not exist states mkdir states

echo.
echo ============================================
echo   安装完成！
echo ============================================
echo.
echo 使用方法:
echo.
echo   双击 start_server.bat 启动 Web 管理后台
echo   然后在浏览器打开 http://localhost:8000/admin
echo.
echo   同一局域网的其他电脑，打开 http://本机IP:8000/admin
echo.
pause
"""

with open('setup.bat', 'w', encoding='gbk') as f:
    f.write(content)
sz = os.path.getsize('setup.bat')
print(f'setup.bat: {sz} bytes written in GBK')

# Verify
with open('setup.bat', 'rb') as f:
    raw = f.read()
assert b'\xd0\xa1\xba\xec\xca\xe9' in raw, '小红书 NOT found in GBK!'
print('Verification: 小红书 found in GBK - OK')
