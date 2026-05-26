# 代码审查报告 — 反爬风控工单实施审查结果 (2026-05-14)

## 审查方式
- 第 1 遍：逐文件通读所有改动（config / collector / xhs_client / xhs_profile / models）
- 第 2 遍：交叉验证实现与工单要求的匹配度
- 规则对照：搜索 2025-2026 年小红书反爬检测手段，逐条对标

---

## 总体评价

4 个工单的功能性改动基本到位，**但存在 1 个致命 Bug 和 3 个重要遗漏**。致命 Bug 导致服务器崩溃无法启动，必须先修。

---

## 🔴 致命 Bug：`app/config.py` 删除了 `BATCH_DELAY_MIN/MAX`，但两个文件仍引用

**影响**：服务器启动即崩溃，所有采集/任务相关功能不可用。

**根因**：

`app/config.py` 中将 `BATCH_DELAY_MIN=5` / `BATCH_DELAY_MAX=8` 替换为新的 `BATCH_ACCOUNT_DELAY_MIN=120` / `BATCH_ACCOUNT_DELAY_MAX=300`，但**没有删除旧名**。旧名不存在后，以下 2 个文件的 import 直接崩溃：

| 文件 | 行号 | 效果 |
|------|:---:|------|
| `app/services/collector.py` | 第 12 行 | `DataCollector` 类无法加载 → 采集 API 全部 500 |
| `app/services/task_worker.py` | 第 13 行 | `TaskWorker` 类无法加载 → 后台任务队列崩溃 |

**验证**：
```python
from app.config import BATCH_DELAY_MIN  # ❌ ImportError
```

**修复**：两行 import 中的 `BATCH_DELAY_MIN, BATCH_DELAY_MAX` 替换为 `BATCH_ACCOUNT_DELAY_MIN, BATCH_ACCOUNT_DELAY_MAX`。

---

## 🟡 工单 3 遗漏：`auth_service.py` 未同步更新

`app/services/auth_service.py` 有自己的独立 `_STEALTH_JS`（第 18 行）和 `_CHROME_ARGS`（第 44 行），未被更新：

| 缺失项 | `xhs_client.py`（已更新） | `auth_service.py`（未更新） |
|--------|--------------------------|---------------------------|
| `--headless=new` | ✅ 第 86 行 | ❌ 仍然用旧的参数 |
| 随机 Viewport 池 | ✅ 5 组 | ❌ 固定 `1280x720` |
| 随机 UA 池 | ✅ 4 个 | ❌ 固定 UA |
| WebGL 覆盖方式 | ✅ Canvas `getContext` 拦截 | ✅ 另一种方式（同样有效） |

`auth_service.py` 仅用于扫码登录流程（一次性操作），风险较采集低，但建议同步更新保持一致性。

---

## 🟡 工单 4 遗漏：笔记配额检查未实现

工单 3 验收标准第 2 条："每个账号每日最大笔记详情页访问量限制，默认 100 次/天"。

当前实现：

```python
# collector.py:52-57
if account.daily_collect_count >= account.max_daily_collects:
    raise QuotaExceededError(...)
```

只检查了 `daily_collect_count`（采集次数），**`daily_note_count` 从未被检查**。`models.py` 中 `max_daily_notes=100` 字段存在但不生效。

另外 `daily_note_count` 的计数逻辑也有问题：`_save_collection()` 传的是 `notes_count`（个人主页笔记总数，如 200 篇），而非实际访问的详情页数（如 15 篇）。即使补上检查也会计数不准确。

---

## 🟡 新发现风险：Playwright `launch()` 注入 `--enable-automation`

对照 2025-2026 年最新的反爬研究，当前方案存在 3 个**当前代码未覆盖**的风险：

### 1. `--enable-automation` 标记（高危）
Playwright 的 `chromium.launch()` 会自动添加 `--enable-automation` 启动参数，这是反爬系统最直接的检测信号。`_STEALTH_JS_V2` 通过 JS 隐藏了 `navigator.webdriver`，但：
- Chrome 进程命令行中仍然可见 `--enable-automation`
- 某些 JS 检测可以通过 `window.navigator.webdriver` 属性描述符检测是否被修改过

### 2. 同 IP 无代理（中高危）
所有请求从同一 IP 发出。一旦 IP 被标记，所有账号一起遭殃——这正是用户遇到的情况。

### 3. `add_init_script()` 注入可被检测（中危）
Playwright 的 `page.add_init_script()` 会在 `window` 上留下可检测的引用（`__pwInitScripts`、`__playwright_binding__`），高级反爬引擎可检测这些。

---

## 📊 完整检测点对照表

| 检测手段 | 风险等级 | 当前覆盖 | 建议方案 |
|---------|:-------:|:--------:|---------|
| **频率控制** — 笔记访问间隔、单次总量 | 🔴 高 | ✅ 12s/15条 | — |
| **频率控制** — 账号间间隔 | 🔴 高 | ✅ 2-5min | — |
| **频率控制** — 每日配额 | 🟡 中 | ⚠️ 仅采集次数 | 补充笔记数检查 |
| **行为模拟** — 滚动随机化 | 🔴 高 | ✅ 200-800px/3-8s | — |
| **行为模拟** — 鼠标轨迹 | 🟡 中 | ✅ 有 | — |
| **浏览器指纹** — webdriver | 🔴 高 | ✅ `_STEALTH_JS_V2` | — |
| **浏览器指纹** — 随机 UA/Viewport | 🟡 中 | ✅ 池化 | — |
| **浏览器指纹** — WebGL | 🟡 中 | ✅ 有覆盖 | — |
| **浏览器指纹** — 字体/Canvas 指纹 | 🟡 中 | ❌ 未覆盖 | 可选增强 |
| **启动参数** — `--enable-automation` | 🔴 高 | ❌ Playwright 默认行为 | 需用 CDP 模式或 Patchright |
| **启动参数** — `--headless` | 🟡 中 | ✅ `--headless=new` | — |
| **CDP 协议** — Runtime.enable 检测 | 🟡 中 | ❌ 未覆盖 | Patchright 或有头浏览器 |
| **IP 信誉** — 同 IP 连续请求 | 🔴 高 | ❌ 无代理 | 需新增住宅代理 |
| **JS 注入检测** — `__pwInitScripts` | 🟡 中 | ❌ 未清理 | 在 V2 末尾加上 `delete` |

---

## 总结：需要修复的问题

| 优先级 | 问题 | 类型 | 涉及文件 |
|:------:|------|:----:|---------|
| 🔴 P0 | `BATCH_DELAY_MIN/MAX` import 崩溃 | Bug | `collector.py:12`, `task_worker.py:13` |
| 🟡 P1 | 笔记配额检查未实现 | 遗漏 | `collector.py:_check_quota()` |
| 🟡 P1 | `auth_service.py` 反检测未同步 | 遗漏 | `auth_service.py` |
| 🟡 P2 | `daily_note_count` 计数逻辑错误（传递的是笔记总数而非实际访问数） | Bug | `collector.py:294` |
| 🔴 P0 | 底层风险：`--enable-automation` + 无代理 + CDP 检测 | 架构 | `xhs_client.py` launch 模式 |
