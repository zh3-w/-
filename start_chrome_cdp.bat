@echo off
echo ========================================
echo  启动 Chrome（CDP 调试模式）
echo ========================================
echo.
echo 启动后会打开一个 Chrome 窗口。
echo 保持这个窗口开着，不要关。
echo 然后启动服务器即可。
echo.
echo 按任意键继续...
pause >nul

start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="%USERPROFILE%\chrome_cdp_profile"
