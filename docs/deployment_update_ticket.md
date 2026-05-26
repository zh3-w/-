# 部署更新工单：新版项目替换（达人扫码报名工具）

> 工单编号：DEP-002
> 优先级：P0
> 前置条件：旧版已部署在 `/opt/xhs-platform/`，新版在开发机 `C:\Users\Administrator\Desktop\达人扫码报名工具`

---

## 一、变更概述

| 项目 | 旧版 | 新版 |
|------|------|------|
| 轻量采集 | httpx | **curl_cffi**（TLS 指纹伪装） |
| 防检测补丁 | 6 个 JS 补丁 | **11 个 JS 补丁** |
| 同步逻辑 | 3 份重复文件 | 合并为 `sync_influencer.py` |
| 锁机制 | `threading.Lock` | `asyncio.Lock` |
| `engagement_rate` 类型 | String（存 "5.23%"） | **Float（存 5.23）** |
| 新增依赖 | 无 | `curl_cffi>=0.7.0` |
| 自动化标志 | 7 个 Chrome flags | **已全部删除** |

---

## 二、执行步骤

### 第 1 步：登录服务器

```bash
ssh ubuntu@81.71.99.94
```

### 第 2 步：备份旧项目 + 数据库

```bash
sudo systemctl stop xhs-platform

# 备份整个旧项目
sudo cp -a /opt/xhs-platform /opt/xhs-platform.bak.$(date +%Y%m%d)

# 确认备份成功
ls -la /opt/xhs-platform.bak.*/app.db
```

### 第 3 步：清理旧代码（保留 states/output 运行数据）

```bash
cd /opt/xhs-platform
sudo rm -rf app/ config.py requirements.txt run_server.py
```

### 第 4 步：上传新代码

在**开发机（Windows）**上执行：

```bash
scp -r "/c/Users/Administrator/Desktop/达人扫码报名工具/run_server.py" ubuntu@81.71.99.94:/opt/xhs-platform/
scp -r "/c/Users/Administrator/Desktop/达人扫码报名工具/config.py" ubuntu@81.71.99.94:/opt/xhs-platform/
scp -r "/c/Users/Administrator/Desktop/达人扫码报名工具/requirements.txt" ubuntu@81.71.99.94:/opt/xhs-platform/
scp -r "/c/Users/Administrator/Desktop/达人扫码报名工具/app" ubuntu@81.71.99.94:/opt/xhs-platform/app
```

### 第 5 步：安装新依赖 + 更新 Playwright

```bash
cd /opt/xhs-platform
source venv/bin/activate
pip install -r requirements.txt
playwright install --force chromium
```

> `curl_cffi` 安装可能需要编译，耗时约 1-2 分钟，属正常现象。

### 第 6 步：数据库迁移（engagement_rate String → Float）

```bash
# 先确认旧数据格式
python -c "
import sqlite3
conn = sqlite3.connect('app.db')
cur = conn.execute(\"SELECT id, engagement_rate FROM influencer LIMIT 5\")
for row in cur:
    print(row)
conn.close()
"
```

如果 `engagement_rate` 显示为 `"5.23%"` 带百分号格式，执行迁移：

```bash
python -c "
import sqlite3, re
conn = sqlite3.connect('app.db')
cur = conn.cursor()

# 查询所有记录
rows = cur.execute('SELECT id, engagement_rate FROM influencer').fetchall()
for rid, val in rows:
    if val is not None:
        # 去百分号转浮点
        val_str = str(val).replace('%', '').strip()
        try:
            new_val = float(val_str)
            cur.execute('UPDATE influencer SET engagement_rate = ? WHERE id = ?', (new_val, rid))
        except ValueError:
            pass

conn.commit()
conn.close()
print('迁移完成')
"
```

> 如果服务器是全新部署（没有旧数据），这步跳过。

### 第 7 步：重启服务

```bash
sudo systemctl daemon-reload
sudo systemctl start xhs-platform
sudo systemctl status xhs-platform
```

### 第 8 步：验证

```bash
# 确认应用正常
curl -s http://127.0.0.1:8000/admin | head -5

# 查看日志是否有错误
sudo journalctl -u xhs-platform -n 30 --no-pager
```

---

## 三、成功标准

| 检查项 | 预期结果 |
|--------|---------|
| 服务启动 | `systemctl status` 显示 `active (running)` |
| 管理后台 | `https://zhuojiankaidian.cn/admin` 正常显示 |
| 扫码流程 | 点"+ 绑定账号" → 二维码正常弹出 |
| 数据库 | `engagement_rate` 存 Float（如 5.23）而非 String（如 "5.23%"） |
| 新依赖 | `curl_cffi` 已安装，轻量采集使用新版 |

---

## 四、回滚方案

```bash
sudo systemctl stop xhs-platform
sudo rm -rf /opt/xhs-platform/app /opt/xhs-platform/config.py /opt/xhs-platform/requirements.txt /opt/xhs-platform/run_server.py
sudo cp -a /opt/xhs-platform.bak.20260522/* /opt/xhs-platform/
sudo systemctl start xhs-platform
```
