# 部署执行工单：小红书达人自助报名平台 → 腾讯云

> 工单编号：DEP-001
> 优先级：P0
> 执行角色：工程师 agent

---

## 一、准备工作

### 前置条件（需先确认）
- [ ] `C:\Users\Administrator\Desktop\爬虫\requirements.txt` 已在开发机重新生成（`pip freeze > requirements.txt`）
- [ ] 服务器 `ubuntu@81.71.99.94` SSH 可连
- [ ] 开发机已安装 scp 或 git

### 执行方式
以下所有命令，SSH 到服务器上执行。全部一次性执行完，不需要分批次。

---

## 二、执行步骤

### 第 1 步：SSH 登录服务器

```bash
ssh ubuntu@81.71.99.94
```

> 如果提示输入密码，找用户确认。

---

### 第 2 步：安装系统依赖

```bash
sudo apt update && sudo apt install -y nginx certbot python3-certbot-nginx

# Chromium 运行所需系统库
sudo apt install -y libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 \
  libcups2 libdrm2 libdbus-1-3 libxkbcommon0 libxcomposite1 \
  libxdamage1 libxfixes3 libxrandr2 libgbm1 libpango-1.0-0 \
  libcairo2 libasound2 libatspi2.0-0
```

---

### 第 3 步：创建项目目录

```bash
sudo mkdir -p /opt/xhs-platform
sudo chown ubuntu:ubuntu /opt/xhs-platform
```

---

### 第 4 步：上传代码

在**开发机（Windows）**上执行以下命令（不是在服务器上）：

```bash
scp -r C:\Users\Administrator\Desktop\爬虫\run_server.py ubuntu@81.71.99.94:/opt/xhs-platform/
scp -r C:\Users\Administrator\Desktop\爬虫\config.py ubuntu@81.71.99.94:/opt/xhs-platform/
scp -r C:\Users\Administrator\Desktop\爬虫\requirements.txt ubuntu@81.71.99.94:/opt/xhs-platform/
scp -r C:\Users\Administrator\Desktop\爬虫\app ubuntu@81.71.99.94:/opt/xhs-platform/app
```

创建空目录（后续运行时会自动填充）：
```bash
ssh ubuntu@81.71.99.94 "mkdir -p /opt/xhs-platform/states /opt/xhs-platform/output"
```

---

### 第 5 步：Python 环境搭建

```bash
cd /opt/xhs-platform

python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
playwright install chromium
```

---

### 第 6 步：配置 Nginx（先 HTTP，用于申请证书）

```bash
sudo tee /etc/nginx/sites-available/xhs-platform << 'EOF'
server {
    listen 80;
    server_name zhuojiankaidian.cn www.zhuojiankaidian.cn;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
EOF

sudo ln -sf /etc/nginx/sites-available/xhs-platform /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl restart nginx
```

---

### 第 7 步：申请 Let's Encrypt SSL 证书

```bash
sudo certbot --nginx -d zhuojiankaidian.cn -d www.zhuojiankaidian.cn --non-interactive --agree-tos --email admin@zhuojiankaidian.cn
```

> ⚠️ 如果 `admin@zhuojiankaidian.cn` 不是有效邮箱，替换为用户的真实邮箱。

certbot 会自动：
1. 验证域名所有权
2. 申请证书
3. 修改 Nginx 配置添加 HTTPS
4. 设置 90 天自动续期（certbot-renew 已内置 systemd timer）

验证续期定时器：
```bash
systemctl list-timers | grep certbot
```

---

### 第 8 步：验证应用能启动



```bash
cd /opt/xhs-platform
source venv/bin/activate

# 手动启动测试（按 Ctrl+C 停止）
python run_server.py
```

确认输出包含：
```
小红书授权分析系统 — 生产服务器
本机访问:    http://localhost:8000
```

测试后按 Ctrl+C 停止。

---

### 第 9 步：注册 systemd 服务

```bash
sudo tee /etc/systemd/system/xhs-platform.service << 'EOF'
[Unit]
Description=小红书达人自助报名平台
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/xhs-platform
Environment=PATH=/opt/xhs-platform/venv/bin:/usr/bin
ExecStart=/opt/xhs-platform/venv/bin/python run_server.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable xhs-platform
sudo systemctl start xhs-platform
sudo systemctl status xhs-platform
```

确认输出显示 `active (running)`。

---

### 第 10 步：验证部署

```bash
# 测试 HTTP → HTTPS 跳转
curl -I http://localhost 2>&1 | head -5

# 测试本地 uvicorn 返回
curl -s http://127.0.0.1:8000/admin | head -5

# 查看服务日志
sudo journalctl -u xhs-platform -n 30 --no-pager
```

**外部验证**（在浏览器中手动访问）：
- `https://zhuojiankaidian.cn` → 应跳转到管理后台
- `http://zhuojiankaidian.cn` → 应自动跳转到 HTTPS
- `https://zhuojiankaidian.cn/admin/scraper` → 数据采集页面正常

---

## 三、成功标准

| 检查项 | 预期结果 |
|--------|---------|
| HTTPS 可访问 | 浏览器打开 `https://zhuojiankaidian.cn` 显示小锁 |
| HTTP 跳转 | `http://` 自动 301 到 `https://` |
| Nginx 反代 | 页面正常渲染，非纯文本 |
| systemd 服务 | `systemctl status` 显示 `active (running)` |
| 开机自启 | `systemctl is-enabled` 返回 `enabled` |
| Certbot 续期 | `systemctl list-timers` 显示 certbot 定时器 |

---

## 四、回滚方案

若部署失败需回滚到服务器初始状态：

```bash
# 停止并禁用服务
sudo systemctl stop xhs-platform
sudo systemctl disable xhs-platform

# 删除项目文件
sudo rm -rf /opt/xhs-platform

# 恢复 Nginx 默认配置
sudo rm /etc/nginx/sites-enabled/xhs-platform
sudo systemctl restart nginx

# 卸载 certbot（可选）
sudo apt remove -y certbot python3-certbot-nginx
```

---

## 五、注意事项

- 服务器 2GB 内存，部署期间不要同时跑其他大型任务
- `workers=1` 不能改，Playwright 不支持多进程
- 所有 `.bat`、`.sh`、`venv/`、`__pycache__/`、`*.db`、`*.log` **不上传**
- `states/` 和 `output/` 先创建空目录，运行时自动填充
- 服务器上首次启动会自动创建 `app.db`（SQLite 数据库）
- 不要修改 `app/` 下的任何业务代码

---

*工单由 PM 产出，工程师 agent 按步骤执行。*
