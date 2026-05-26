# 小红书数据采集分析系统

基于 Playwright 浏览器自动化，批量抓取小红书达人公开主页数据（资料、笔记、互动数据），并进行 AI 内容分析。

## 功能

- 扫码授权绑定小红书账号作为采集器
- 单人或批量采集达人主页数据（CSV/Excel 上传）
- 自动提取笔记标题、点赞、评论、收藏、分享、发布时间
- 达人库管理（搜索、筛选、分类、联系状态追踪）
- AI 深度分析（关键词、内容风格、受众画像、商业价值）
- 每日采集配额控制 + 反爬检测

## 技术栈

Python 3.11+ / FastAPI / Playwright / SQLite / DeepSeek API / Tailwind CSS

## 快速开始

### 安装

双击运行 `setup.bat`，自动创建虚拟环境并安装依赖。

或手动：

```bash
pip install -r requirements.txt
playwright install chromium
```

### 启动

双击运行 `start_server.bat`。

或手动：

```bash
venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 访问

打开浏览器访问 http://localhost:8000/admin

## 命令行工具

登录（获取登录态）：

```bash
python main.py login
```

采集单个达人：

```bash
python main.py profile <小红书号>
```

## 运行测试

```bash
pytest tests/ -v
```

## 项目结构

```
爬虫/
├── app/
│   ├── main.py              FastAPI 入口
│   ├── config.py            应用配置
│   ├── models.py            数据库模型（7 张表）
│   ├── routers/             6 个路由模块
│   ├── services/            7 个服务模块
│   ├── data/                城市/品类数据
│   └── templates/           前端页面
├── xhs_profile.py           主页数据提取核心
├── xhs_client.py            浏览器客户端 + 反检测
├── tests/                   测试
└── docs/                    文档
```

## 配置

AI API Key 请在系统设置页面（/admin/settings）中配置，或设置环境变量：

- `DEEPSEEK_API_KEY`
- `CLAUDE_API_KEY`
