@echo off
title 打包系统

echo ============================================
echo   正在打包系统...
echo ============================================
echo.

where 7z >nul 2>&1
if %errorlevel% equ 0 (
    7z a -tzip -mx5 小红书数据分析系统_打包.zip ^
        *.py *.bat *.txt *.md *.sh ^
        app\* -r! ^
        -xr!venv -xr!__pycache__ -xr!.pytest_cache -xr!states -xr!*.log -xr!.claude
    echo.
    echo 打包完成: 小红书数据分析系统_打包.zip
    echo.
    echo 把这个 zip 文件发给其他人即可。
    echo 对方收到后解压，双击 setup.bat 安装，然后双击 start_server.bat 启动。
    goto end
)

echo 未检测到 7-Zip，使用 PowerShell 打包（较慢）...
echo 请确保已清理 venv 文件夹
echo.

powershell -Command "& {
    $exclude = @('venv', '__pycache__', '.pytest_cache', '.claude');
    Get-ChildItem -Path '.' -Exclude $exclude | Compress-Archive -DestinationPath '小红书数据分析系统_打包.zip' -Force;
}"

if %errorlevel% equ 0 (
    echo.
    echo 打包完成: 小红书数据分析系统_打包.zip
) else (
    echo.
    echo PowerShell 打包失败。请手动复制文件夹
)

:end
echo.
pause
