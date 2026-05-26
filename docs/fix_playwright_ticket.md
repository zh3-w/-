# Playwright Chromium 修复工单

## 问题
启动报错：`Executable doesn't exist at /home/ubuntu/.cache/ms-playwright/chromium_headless_shell-1217/chrome-headless-shell`

## 修复步骤

SSH 到服务器，执行：

```bash
# 1. 先看装了哪些浏览器
ls -la /home/ubuntu/.cache/ms-playwright/

# 2. 重新安装 Chromium（强制）
cd /opt/xhs-platform
source venv/bin/activate
playwright install --force chromium

# 3. 重启服务
sudo systemctl restart xhs-platform

# 4. 查看日志确认正常
sudo journalctl -u xhs-platform -n 30 --no-pager
```

如果第 2 步后问题依旧，改用以下命令安装全部浏览器：

```bash
playwright install --force
```
