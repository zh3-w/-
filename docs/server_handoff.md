# 服务器交接文档 — 小红书达人自助报名平台

> 版本：v2.0 | 2026-05-20
> 状态：**已部署运行中**
> 用途：服务器运维参考，含部署后全部信息

---

## 一、项目性质

**这是达人自助报名工具，不是爬虫。**

核心逻辑：达人自愿扫码授权 → 系统代为采集其公开数据 → 生成分析报告作为赠品。

**账号安全第一**：系统控制采集频率、单次采集上限、每日额度，防止因过度采集导致达人小红书账号受限。

---

## 二、服务器信息

| 项目 | 值 |
|------|-----|
| 操作系统 | Ubuntu 22.04 LTS (Jammy) |
| 内存 | 2 GB |
| CPU | 2 核 |
| Python | 3.10.12 |
| 公网 IP | 81.71.99.94 |
| 域名 | zhuojiankaidian.cn（已备案） |
| Nginx | ✅ 已安装运行中 |
| SSL | ✅ Let's Encrypt，自动续期 |
| 部署目录 | `/opt/xhs-platform/` |
| 服务管理 | systemd：`xhs-platform.service` |
| 进程 | uvicorn 单进程，监听 127.0.0.1:8000 |

---

## 三、访问方式

| 入口 | 地址 | 说明 |
|------|------|------|
| 管理后台 | `https://zhuojiankaidian.cn/admin` | 运营人员使用 |
| 达人扫码页 | `https://zhuojiankaidian.cn/auth/{token}` | 达人接收链接后打开 |
| HTTP 跳转 | `http://zhuojiankaidian.cn` | 自动 301 → HTTPS |
| 内网后端 | `127.0.0.1:8000` | 仅本地可访问，经 Nginx 反代 |

---

## 四、运行方式

### 当前运行状态

```bash
sudo systemctl status xhs-platform.service    # 查看服务状态
sudo journalctl -u xhs-platform -n 50          # 查看最近 50 条日志
```

### systemd 服务管理

```bash
sudo systemctl start xhs-platform       # 启动
sudo systemctl stop xhs-platform        # 停止
sudo systemctl restart xhs-platform     # 重启
sudo systemctl enable xhs-platform      # 设置开机自启
sudo systemctl disable xhs-platform     # 取消开机自启
```

### 关键参数（已固定）
- **单进程（workers=1）** — Playwright 浏览器自动化不支持多进程
- **监听 127.0.0.1:8000** — 仅本地，Nginx 反代对外暴露
- **数据库** — SQLite 单文件（`/opt/xhs-platform/app.db`）
- **开机自启** — 已启用
- **崩溃自动重启** — `Restart=always`，间隔 10 秒

---

## 五、系统依赖

### 5.1 Python 环境
- Python 3.10.12
- 虚拟环境：`/opt/xhs-platform/venv/`
- 依赖：`/opt/xhs-platform/requirements.txt`

### 5.2 Playwright Chromium
- 已安装并验证可运行（安装耗时约 15 分钟，Chrome 170MB + headless shell 112MB）
- 缓存路径：`/home/ubuntu/.cache/ms-playwright/`
- 版本：Playwright 1.59.0

> ⚠️ **内存要求**：Playwright 启动 Chromium 无头浏览器需要约 500MB-1GB 额外内存。服务器 2GB 内存刚好够用，不建议跑额外的大型服务。

### 5.3 已安装的系统包
```bash
# Nginx + Let's Encrypt
nginx certbot python3-certbot-nginx

# Chromium 系统库
libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2
libdbus-1-3 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3
libxrandr2 libgbm1 libpango-1.0-0 libcairo2 libasound2 libatspi2.0-0
```

---

## 六、两套采集路径

| 特性 | 轻量采集（默认） | 深度采集（手动触发） |
|------|-----------------|-------------------|
| 技术栈 | httpx（HTTP 请求） | Playwright + Chromium |
| 速度 | 5-10 秒 | 2-5 分钟 |
| 风控风险 | 极低（模拟 App API 请求） | 有风险（模拟浏览器操作） |
| 触发方式 | 自动执行 | 运营手动点击"深度采集" |
| 数据量 | 基础资料 + 部分笔记 | 完整笔记 + 互动数据 |

---

## 七、关键配置

以下参数定义在 `/opt/xhs-platform/app/config.py`：

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `HOST` | 0.0.0.0 | 监听所有网络接口 |
| `PORT` | 8000 | 服务端口 |
| `LOGIN_TIMEOUT` | 180 秒 | 达人扫码登录超时 |
| `AUTH_EXPIRE_MINUTES` | 30 分钟 | 授权链接有效期 |
| `QR_POLL_INTERVAL` | 2 秒 | 前端轮询扫码状态间隔 |
| `NOTE_DELAY` | 12 秒 | 深度采集笔记间隔（防反爬） |
| `NOTE_DELAY_JITTER` | 0.4 | 间隔抖动比例，实际 ≈7-17s |
| `MAX_CONTENT_NOTES` | 15 条 | 单次深度采集最多获取正文的笔记数 |
| `MAX_RETRIES` | 1 | 采集失败重试次数 |

### 并发限制
系统通过数据库行级锁控制扫码并发，**最多同时 3 人扫码**。

---

## 八、环境变量

当前状态：**AI API Key 尚未配置**（系统其他功能不受影响）

如需启用 AI 分析功能，编辑 systemd service 文件：

```bash
sudo tee -a /etc/systemd/system/xhs-platform.service << 'EOF'
# 在 [Service] 段添加：
Environment="AI_API_PROVIDER=deepseek"
Environment="DEEPSEEK_API_KEY=你的key"
EOF

sudo systemctl daemon-reload
sudo systemctl restart xhs-platform
```

| 变量 | 用途 | 备注 |
|------|------|------|
| `AI_API_PROVIDER` | AI 提供商 | `deepseek`（默认）或 `claude` |
| `DEEPSEEK_API_KEY` | DeepSeek API 密钥 | 推荐用于基础分析 |
| `CLAUDE_API_KEY` | Claude API 密钥 | 分析质量更高 |
| `AI_ANALYSIS_MODEL` | 模型名称 | 默认 `deepseek-chat` |

---

## 九、Nginx 反代配置

```
客户端 → zhuojiankaidian.cn:443 (HTTPS)
              ↕
         Nginx (SSL 终止 + 反向代理)
              ↕
    127.0.0.1:8000 (uvicorn)
```

SSL 证书：Let's Encrypt（certbot），90 天自动续期。

验证续期定时器：
```bash
systemctl list-timers | grep certbot
```

Nginx 配置路径：`/etc/nginx/sites-available/xhs-platform`

---

## 十、目录结构（部署后）

```
/opt/xhs-platform/
├── run_server.py          # 启动入口
├── config.py              # 根级配置
├── requirements.txt       # 依赖清单
├── app/
│   ├── main.py            # FastAPI 应用
│   ├── config.py          # 详细配置
│   ├── database.py        # SQLite 初始化
│   ├── models.py          # ORM 模型
│   ├── schemas.py         # Pydantic 模型
│   ├── routers/           # 路由（6 个模块）
│   ├── services/          # 业务逻辑（8 个模块）
│   └── templates/         # HTML 模板
├── states/                # 运行时：QR 码截图 + 登录态
├── output/                # 运行时：导出文件
├── app.db                 # SQLite 数据库（首次启动自动创建）
├── server.log             # 应用日志（RotatingFileHandler，10MB×3）
└── venv/                  # Python 虚拟环境
```

---

## 十一、部署记录

| 事项 | 日期 | 备注 |
|------|------|------|
| DNS 解析配置 | 2026-05-20 | zhuojiankaidian.cn → 81.71.99.94 |
| 系统依赖安装 | 2026-05-20 | Nginx + certbot + Chromium 库 |
| 代码上传 | 2026-05-20 | scp 从开发机上传 |
| Python 环境 | 2026-05-20 | venv + pip + playwright |
| Nginx 配置 | 2026-05-20 | HTTP → HTTPS 反代 |
| SSL 证书 | 2026-05-20 | Let's Encrypt，自动续期 |
| systemd 服务 | 2026-05-20 | xhs-platform.service |
| Chromium 修复 | 2026-05-20 | CDN 超时，重装耗时 15 分钟 |

---

## 十二、注意事项

1. **开发机 IP 已被封**：当前开发机（Windows）IP 已被小红书风控封禁（error_code=300012），服务器使用新 IP 正常。
2. **不要改 `--enable-automation`**：浏览器自动化标记当前不做处理。
3. **不要启用代理/IP 轮换**：当前不上代理方案。
4. **频率控制参数不要调低**：风控安全线，不应调低。
5. **腾讯云安全组**：已开放端口 22（SSH）、80（HTTP）、443（HTTPS）。8000 端口未开放（Nginx 反代到本地）。
6. **日志轮转**：`run_server.py` 已配置 RotatingFileHandler（10MB × 3 个文件）。
7. **AI API Key 待配置**：当前环境变量未设置，AI 分析功能不可用。
