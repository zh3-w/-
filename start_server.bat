@echo off
title 小红书数据分析系统 - 服务器

echo ============================================
echo   小红书数据分析系统 — 启动服务器
echo ============================================
echo.

if not exist venv\Scripts\python.exe (
    echo [错误] 未检测到虚拟环境，请先运行 setup.bat
    pause
    exit /b 1
)

echo 正在启动服务...
echo.
echo 本机访问:    http://localhost:8000/admin
echo 局域网访问:  http://本机IP:8000/admin
echo.
echo 浏览器打开上面的地址即可使用
echo 按 Ctrl+C 可停止服务器
echo.
echo ============================================

call venv\Scripts\python.exe run_server.py
if %errorlevel% neq 0 (
    echo.
    echo [错误] 服务器启动失败
    pause
    exit /b 1
)
