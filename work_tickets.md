# 工单

---

## 工单 1：setup.bat 安装 Chromium 后增加校验

**优先级**：🔴 P0
**状态**：已完成（待验收）

### 改动
- `setup.bat`：`playwright install chromium` 执行后，检查 `ms-playwright/chromium-*` 目录是否存在
- 不存在则提示手动运行命令

### 验收方法
1. 在没装过 Chromium 的电脑上跑 `setup.bat`，看安装失败后是否有提示
2. 在已装好的电脑上跑，不影响正常流程

---

## 工单 2：setup.bat 中文显示乱码

**优先级**：🔴 P0 — 开发机当前无法正常安装

### 问题描述
当前开发机（`C:\Users\Administrator\Desktop\爬虫`）的 `setup.bat` 因之前编码转换操作，文件内容已损坏（同一文件混合了 GBK 和 UTF-8 字节）。运行后中文全显示为"锟斤拷"。

其他 `.bat` 文件（`start_server.bat`、`打包.bat` 等）同理。

### 修复方法

**方案：用 Python 脚本重新生成全部 .bat 文件**

已写好恢复脚本 `restore_bats.py`，执行方式：
```bash
cd C:\Users\Administrator\Desktop\爬虫
python restore_bats.py
```

该脚本会用正确的 GBK 编码重新生成 `setup.bat`，覆盖损坏文件。如需修复其他 `.bat` 文件（`start_server.bat`、`打包.bat`、`start.bat`、`run.bat`），可扩展该脚本。

### 验收标准
1. 双击 `setup.bat`，中文显示正常，无"锟斤拷"乱码
2. 所有 `.bat` 文件（setup / start_server / start / run / 打包）中文均正常显示

---

## 工单 3：扫码失败时前端展示具体错误

**优先级**：🟡 P1
**状态**：已完成（待验收）

### 改动
- `app/templates/auth_page.html`：轮询 `/status` 接口时检测 `error_msg` 字段
  - `waiting_scan` 状态有 `error_msg`：显示在红色提示框中
  - `failed` 状态：调用 `showError(msg)` 展示具体错误

### 验收方法
1. 模拟后端返回带 `error_msg` 的 `waiting_scan` 响应，看提示框是否出现
2. 模拟 `failed` 状态，看是否显示具体错误而非通用"授权超时"

---

## 工单 4：修复 QR 码截图黑屏 + 电脑卡顿（Chrome 启动参数修复）

**优先级**：🔴 P0
**状态**：待开发

### 问题描述
`app/services/auth_service.py` 中 Chrome 启动配置有三处问题：

1. `--headless=new` 与 `headless=False` 矛盾 → 页面不渲染，截图全黑
2. `--disable-gpu` 关闭 GPU → 进一步破坏渲染
3. `headless=False` 导致 Chrome 以有头模式运行（弹出可见窗口）→ 消耗大量内存，电脑变卡

**三轮修改后已验证的事实**：
- 只删 `--headless=new` 和 `--disable-gpu` → QR 能扫了，但 Chrome 弹窗导致电脑卡顿
- 数据库 schema 迁移已完成（工单 5）

### 改动
**文件**：`app/services/auth_service.py`

两处修改：

**修改 1**：第 147 行，`headless=False` → `headless=True`
```python
# 修改前
browser = pw.chromium.launch(
    headless=False,
    args=_CHROME_ARGS,
)

# 修改后
browser = pw.chromium.launch(
    headless=True,
    args=_CHROME_ARGS,
)
```

**修改 2**：第 53、56 行（已删除），确认 `--headless=new` 和 `--disable-gpu` 不在 `_CHROME_ARGS` 中。

修改后 `_CHROME_ARGS` 如下：
```python
_CHROME_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-infobars",
    "--disable-dev-shm-usage",
    "--disable-accelerated-2d-canvas",
    "--window-size=1280,720",
    "--lang=zh-CN",
    "--disable-web-security",
    "--disable-features=IsolateOrigins,site-per-process",
    "--disable-site-isolation-trials",
    "--disable-blink-features=AutomationControlled",
    "--disable-features=ChromeWhatsNewUI",
]
```

### 原理
- `headless=True`：Playwright 以标准无头模式启动 Chrome，没有可见窗口
- 不使用 `--headless=new`：Playwright 自动处理 headless 参数
- 不使用 `--disable-gpu`：Chrome 正常使用 GPU 渲染页面，二维码不再黑屏
- 结果：QR 正常渲染 + 无可见窗口 + 低资源占用

### 验收方法
1. 修改代码后重启服务器
2. 打开授权页面扫码，确认：
   - QR 码能正常显示（不黑屏）
   - 桌面不弹出 Chrome 浏览器窗口
   - 电脑不卡顿
3. 扫码后账号能正常入库到采集账号列表

---

## 工单 5：数据库缺少 daily_collect_count 等列，导致扫码后账号无法入库

**优先级**：🔴 P0
**状态**：已完成（已验证）

### 问题描述
扫码登录成功后在服务端日志中发现以下错误：

```
sqlalchemy.exc.OperationalError: (sqlite3.OperationalError)
table accounts has no column named daily_collect_count
```

现场数据已验证：
- ✅ 扫码成功（状态文件已保存，含 16 个 cookies，`a1` 登录态存在）
- ✅ 用户信息提取成功（昵称"小鹿"、小红书号 26762553502）
- ✅ 账号状态文件已写入磁盘（`4d6fb9bc8b764467_state.json`，51KB）
- ❌ `db.add(Account)` 执行 INSERT 时报错，导致 Account 记录未创建
- ❌ 异常处理中的查询也因同一 schema 问题失败，session 状态卡在 `waiting_scan`

当前 `accounts` 表有 10 列，但 `Account` 模型有 15 列。缺少以下 5 列：

| 列名 | 类型 | 默认值 | 用途 |
|------|------|--------|------|
| `daily_collect_count` | Integer | 0 | 当日已采集账号数 |
| `daily_note_count` | Integer | 0 | 当日已访问笔记数 |
| `quota_date` | String(10) | "" | 额度日期 "YYYY-MM-DD" |
| `max_daily_collects` | Integer | 3 | 每日最大采集账号数 |
| `max_daily_notes` | Integer | 100 | 每日最大笔记访问数 |

### 改动
**文件**：无需改代码，直接在数据库上执行 SQL 迁移。

在命令行中执行以下命令（使用项目 venv 的 Python）：

```bash
cd C:\Users\Administrator\Desktop\爬虫
venv\Scripts\python -c "
import sqlite3
conn = sqlite3.connect('app.db')
cur = conn.cursor()
cur.execute('ALTER TABLE accounts ADD COLUMN daily_collect_count INTEGER DEFAULT 0')
cur.execute('ALTER TABLE accounts ADD COLUMN daily_note_count INTEGER DEFAULT 0')
cur.execute('ALTER TABLE accounts ADD COLUMN quota_date VARCHAR(10) DEFAULT \"\"')
cur.execute('ALTER TABLE accounts ADD COLUMN max_daily_collects INTEGER DEFAULT 3')
cur.execute('ALTER TABLE accounts ADD COLUMN max_daily_notes INTEGER DEFAULT 100')
conn.commit()
conn.close()
print('Schema migration completed')
"
```

### 验收方法
1. 在上述 Python 命令执行完毕后，重启服务器（关掉当前窗口，双击 `start_server.bat`）
2. 打开授权页面，扫码登录
3. 扫码成功后，进入 **数据采集 → 采集账号** 页面，应能看到刚才扫码的账号（"小鹿"、小红书号 26762553502）已出现在列表中
4. 检查服务器日志（`server.log`），不应再出现 `no such column: accounts.daily_collect_count` 的错误
