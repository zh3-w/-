# 部署方案：小红书达人自助报名平台 → 腾讯云

> 版本：v1.0 | 日期：2026-05-20 | 状态：待审批

---

## 一、服务器信息清单

| 项目 | 值 |
|------|----|
| 操作系统 | Ubuntu 22.04 LTS (Jammy) |
| 内存 | 2 GB |
| CPU | 2 核 |
| 公网 IP | 81.71.99.94 |
| Python | 3.10.12 |
| 域名 | zhuojiankaidian.cn（已备案） |
| 当前 Nginx | 未安装 |

---

## 二、部署总步骤（6 步）

```
1. DNS 解析配置       → 域名指向服务器 IP
2. 服务器基础环境安装   → Nginx + Chromium 依赖
3. 代码上传           → 本地项目传到服务器
4. Python 环境搭建     → venv + pip install + Playwright Chromium
5. Nginx + HTTPS 配置  → 反向代理 + SSL 证书
6. systemd 服务注册    → 开机自启 + 挂了自动重启
```

---

## 三、各步骤详解

### 第 1 步：DNS 解析配置

在腾讯云 DNSPod（DNS 解析控制台）添加一条 A 记录：

| 记录类型 | 主机记录 | 记录值 | TTL |
|---------|---------|--------|-----|
| A | @ | 81.71.99.94 | 600 |
| A | www | 81.71.99.94 | 600 |

**效果**：`zhuojiankaidian.cn` 和 `www.zhuojiankaidian.cn` 都指向服务器。

> ⏱ DNS 生效时间：约 1-10 分钟

---

### 第 2 步：服务器基础环境安装

在服务器上执行，需要安装：
- **Nginx** — 反向代理，处理 HTTPS
- **Chromium 系统依赖** — Playwright 需要这些库才能运行浏览器
- **Git**（可选）— 用于拉取代码

依赖清单：
```bash
# Nginx
apt update && apt install -y nginx

# Chromium 运行所需系统库
apt install -y libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 \
  libcups2 libdrm2 libdbus-1-3 libxkbcommon0 libxcomposite1 \
  libxdamage1 libxfixes3 libxrandr2 libgbm1 libpango-1.0-0 \
  libcairo2 libasound2 libatspi2.0-0

# Git（可选）
apt install -y git
```

---

### 第 3 步：代码上传

**两种方式选一种：**

#### 方式 A：scp 直接上传（推荐，无需额外配置）

在开发机（Windows）上执行：
```bash
# 把整个项目上传到服务器的 /opt/xhs-platform/
scp -r C:\Users\Administrator\Desktop\爬虫 ubuntu@81.71.99.94:/opt/xhs-platform/
```

#### 方式 B：git + GitHub（适合后续更新）

在开发机创建 git repo，推送到 GitHub，然后在服务器 git clone。

---

### 第 4 步：Python 环境搭建

在服务器上执行：
```bash
cd /opt/xhs-platform

# 创建虚拟环境
python3 -m venv venv

# 激活并安装依赖
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# 安装 Playwright Chromium 浏览器
playwright install chromium
```

**注意**：如果 `requirements.txt` 不是最新的（缺少某些包），需要在开发机上重新生成：
```bash
pip freeze > requirements.txt
```

---

### 第 5 步：Nginx + HTTPS 配置

#### 5.1 获取 SSL 证书

选择方案 A（推荐）或方案 B：

**方案 A：腾讯云免费 SSL 证书**（推荐，一年有效期）
- 腾讯云控制台 → 搜索"SSL 证书" → 申请免费证书
- 域名验证：DNS 验证（在 DNSPod 自动添加 TXT 记录）
- 下载 Nginx 版本证书文件

**方案 B：Let's Encrypt（90 天续期，需自动化）**
- 用 certbot 自动申请和续期

#### 5.2 Nginx 配置

```nginx
# /etc/nginx/sites-available/xhs-platform
server {
    listen 80;
    server_name zhuojiankaidian.cn www.zhuojiankaidian.cn;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name zhuojiankaidian.cn www.zhuojiankaidian.cn;

    ssl_certificate     /etc/ssl/certs/zhuojiankaidian.cn.pem;
    ssl_certificate_key /etc/ssl/private/zhuojiankaidian.cn.key;

    # 安全头
    add_header Strict-Transport-Security "max-age=31536000" always;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket 支持（如果后续需要）
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }

    # 静态文件缓存
    location /static/ {
        proxy_pass http://127.0.0.1:8000;
        expires 7d;
    }
}
```

启用配置：
```bash
ln -sf /etc/nginx/sites-available/xhs-platform /etc/nginx/sites-enabled/
nginx -t && systemctl restart nginx
```

---

### 第 6 步：systemd 服务注册

```ini
# /etc/systemd/system/xhs-platform.service
[Unit]
Description=小红书达人自助报名平台
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/xhs-platform
Environment=PATH=/opt/xhs-platform/venv/bin:/usr/bin
ExecStart=/opt/xhs-platform/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

启用服务：
```bash
sudo systemctl daemon-reload
sudo systemctl enable xhs-platform
sudo systemctl start xhs-platform
sudo systemctl status xhs-platform
```

---

## 四、安全性考虑

| 措施 | 说明 |
|------|------|
| 防火墙（腾讯云安全组） | 只开放 22(SSH)、80(HTTP)、443(HTTPS) |
| Nginx 反代 | 不直接暴露 uvicorn 端口 8000 |
| HTTPS | 全站强制加密 |
| 非 root 用户运行 | 用 ubuntu 用户跑服务 |
| 日志轮转 | uvicorn 自带 RotatingFileHandler（10MB × 3） |

---

## 五、验证步骤（部署后检查）

1. **HTTPS 连通性**：浏览器访问 `https://zhuojiankaidian.cn` → 跳转到管理后台首页
2. **HTTP 自动跳转**：访问 `http://zhuojiankaidian.cn` → 自动跳转到 HTTPS
3. **扫码页面能打开**：访问 `https://zhuojiankaidian.cn/admin/scraper` → 页面正常
4. **服务自动重启**：`sudo systemctl restart xhs-platform` → 服务自动恢复
5. **开机自启**：`sudo reboot` 后 → 服务自动启动

---

## 六、需要用户提前准备

- [ ] **服务器已就绪**：Ubuntu 22.04，已备案域名 ✅
- [ ] **SSL 证书**：在腾讯云申请免费 SSL 证书（控制台 → SSL 证书 → 申请免费证书）
- [ ] **AI API Key**：DeepSeek 或 Claude 的 API Key（用于达人 AI 分析功能）
- [ ] **requirements.txt**：需在开发机重新生成（`pip freeze > requirements.txt`），确保包含所有依赖

---

*本文档由 PM 产出，后续拆分为工单交由执行 agent。*
