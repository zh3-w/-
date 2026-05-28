"""授权服务 — Playwright QR 码登录管理"""
import random
import threading
import time
import logging
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import (
    STATES_DIR, LOGIN_TIMEOUT, QR_POLL_INTERVAL,
    VIEWPORT, LOCALE, USER_AGENT, PAGE_TIMEOUT, AFTER_LOAD_DELAY,
)
from app.models import Account, AuthSession
from app.stealth import _STEALTH_JS_V2, _VIEWPORT_POOL, _USER_AGENT_POOL, _CHROME_ARGS

logger = logging.getLogger("auth_service")

# 并发控制 — 最多同时运行 N 个 Playwright 实例
_MAX_CONCURRENT_LOGINS = 3
_login_semaphore = threading.Semaphore(_MAX_CONCURRENT_LOGINS)


class AuthService:
    """管理小红书扫码授权流程"""

    def __init__(self, db: Session):
        self.db = db

    def create_session(self) -> AuthSession:
        session = AuthSession()
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    def start_playwright_login(self, session_id: int):
        """使用全局 Edge 窗口完成登录（不再新建浏览器）"""
        self.cleanup_expired_sessions()
        import app.config
        app.config.ensure_global_browser()
        from app.database import SessionLocal

        db = SessionLocal()
        try:
            session = db.query(AuthSession).filter(AuthSession.id == session_id).first()
            if not session:
                return

            page = app.config._global_page
            context = app.config._global_context

            # 导航到登录页
            page.goto("https://www.xiaohongshu.com/login", wait_until="load", timeout=PAGE_TIMEOUT)
            session.status = "scanning"
            db.commit()

            # 截 QR 码
            qr_path = str(STATES_DIR / f"{session.token}_qr.png")
            page.screenshot(path=qr_path)
            session.qr_image_path = qr_path
            session.status = "waiting_scan"
            db.commit()

            # 等待用户扫码（检测 URL 离开登录页）
            import time
            for _ in range(LOGIN_TIMEOUT // QR_POLL_INTERVAL):
                time.sleep(QR_POLL_INTERVAL)
                current_url = page.url.lower()
                if "login" not in current_url:
                    # 登录成功 — on_login_success 不传 browser
                    self._on_login_success(None, page, context, session, db)
                    return

            session.status = "failed"
            session.error_msg = "扫码超时"
            db.commit()
        finally:
            db.close()

    # ── 主流程 ──────────────────────────────────────

    def _run_login_flow(self, session_id: int):
        from playwright.sync_api import sync_playwright

        from app.database import SessionLocal

        # 占用并发槽位
        acquired = _login_semaphore.acquire(blocking=False)
        if not acquired:
            logger.warning("并发上限 %d，跳过授权 %d", _MAX_CONCURRENT_LOGINS, session_id)
            db = SessionLocal()
            try:
                session = db.query(AuthSession).filter(AuthSession.id == session_id).first()
                if session:
                    session.status = "failed"
                    session.error_msg = f"系统繁忙，请稍后重试（上限{_MAX_CONCURRENT_LOGINS}人）"
                    db.commit()
            finally:
                db.close()
            return

        db = SessionLocal()
        try:
            session = db.query(AuthSession).filter(AuthSession.id == session_id).first()
            if not session:
                return

            session.status = "scanning"
            db.commit()

            # ── Phase 1: Playwright 开浏览器 → 截图 QR → 等待扫码 → 登录处理 ──
            _pw_ctx = sync_playwright()
            pw = _pw_ctx.__enter__()
            browser = None
            logged_in = False
            try:
                _CHROME_ARGS_CLEAN = [a for a in _CHROME_ARGS if a != "--headless=new"]
                browser = pw.chromium.launch(
                    channel="msedge",
                    headless=False,
                    args=_CHROME_ARGS_CLEAN,
                )
                chosen_viewport = random.choice(_VIEWPORT_POOL)
                chosen_ua = random.choice(_USER_AGENT_POOL)
                context = browser.new_context(
                    viewport=chosen_viewport,
                    locale=LOCALE,
                    user_agent=chosen_ua,
                    timezone_id="Asia/Shanghai",
                    color_scheme="dark",
                    device_scale_factor=1,
                    permissions=["geolocation", "notifications"],
                )
                page = context.new_page()
                page.add_init_script(_STEALTH_JS_V2)
                page.on("dialog", lambda d: d.dismiss())

                page.goto(
                    "https://www.xiaohongshu.com/login",
                    wait_until="load",
                    timeout=PAGE_TIMEOUT,
                )
                time.sleep(3)

                # 尝试切换到扫码登录 tab（小红书默认显示手机号登录）
                for tab_text in ("扫码登录", "扫码", "扫一扫"):
                    try:
                        tab = page.locator(f"text={tab_text}").first
                        if tab.is_visible(timeout=2000):
                            tab.click()
                            logger.info("已切换到扫码登录 tab")
                            time.sleep(2)
                            break
                    except Exception:
                        continue

                # ── 定位 QR 码区域并截图 ──
                qr_path = str(STATES_DIR / f"{session.token}_qr.png")
                qr_box = page.evaluate("""() => {
                    const vw = window.innerWidth;
                    const vh = window.innerHeight;
                    // 找页面中所有可见的 canvas/img/二维码容器
                    const candidates = [];
                    document.querySelectorAll('canvas, img, [class*=qrcode], [class*=qr-code], [id*=qrcode]').forEach(el => {
                        if (el.offsetParent !== null) {
                            const r = el.getBoundingClientRect();
                            // 只考虑 80px 以上的正方形区域（QR 码尺寸）
                            if (r.width > 80 && r.height > 80) {
                                const cx = r.left + r.width / 2;
                                const cy = r.top + r.height / 2;
                                const dist = Math.abs(cx - vw/2) + Math.abs(cy - vh/2);
                                candidates.push({x: r.x, y: r.y, width: r.width, height: r.height, dist: dist, tag: el.tagName});
                            }
                        }
                    });
                    if (!candidates.length) return null;
                    // 选最靠近页面中心的
                    candidates.sort((a, b) => a.dist - b.dist);
                    return candidates[0];
                }""")
                if qr_box:
                    # 加 20px 内边距，避免切掉 QR 码边缘
                    pad = 20
                    qr_box["x"] = max(0, qr_box["x"] - pad)
                    qr_box["y"] = max(0, qr_box["y"] - pad)
                    qr_box["width"] = qr_box["width"] + pad * 2
                    qr_box["height"] = qr_box["height"] + pad * 2
                    page.screenshot(path=qr_path, clip=qr_box)
                    logger.info("QR 区域截图: (%d,%d) %dx%d px", qr_box["x"], qr_box["y"], qr_box["width"], qr_box["height"])
                else:
                    page.screenshot(path=qr_path)
                    logger.warning("未定位到 QR 码元素，使用全屏截图")
                qr_size = Path(qr_path).stat().st_size if Path(qr_path).exists() else 0
                logger.info("QR 截图已保存: %s (%d bytes)", qr_path, qr_size)

                session.status = "waiting_scan"
                session.qr_image_path = qr_path
                db.commit()

                # ── Phase 2: 保持浏览器打开，等待扫码登录 ──
                logger.info("开始等待扫码登录 (session=%d)", session_id)
                logged_in = self._poll_login_playwright(page, qr_path)

                if logged_in:
                    self._on_login_success(browser, page, context, session, db)
            finally:
                from xhs_client import has_shared_browser
                if has_shared_browser():
                    logger.info("共享浏览器已缓存，保持打开供采集复用")
                else:
                    if browser:
                        try:
                            browser.close()
                        except Exception:
                            pass
                    _pw_ctx.__exit__(None, None, None)

            if not logged_in:
                session.status = "failed"
                session.error_msg = "扫码超时"
                db.commit()

        except Exception as e:
            logger.exception("授权流程异常")
            try:
                session = db.query(AuthSession).filter(AuthSession.id == session_id).first()
                if session and session.status != "success":
                    session.status = "failed"
                    session.error_msg = str(e)[:200]
                    db.commit()
            except Exception:
                pass
        finally:
            db.close()
            _login_semaphore.release()

    # ── 轻量轮询 ──────────────────────────────────

    # ── Playwright 登录检测（保持浏览器打开） ──────────

    def _poll_login_playwright(self, page, qr_path=None) -> bool:
        """保持浏览器打开，用 Playwright 检测登录态，间隔刷新 QR 截图"""
        start = time.time()
        last_qr_refresh = 0
        while time.time() - start < LOGIN_TIMEOUT:
            time.sleep(QR_POLL_INTERVAL)

            # 每 10 秒刷新一次 QR 截图，确保显示的二维码是最新的
            elapsed = time.time() - start
            if qr_path and elapsed - last_qr_refresh >= 10:
                last_qr_refresh = elapsed
                try:
                    page.screenshot(path=qr_path)
                    logger.debug("QR 截图已刷新 (%.0fs)", elapsed)
                except Exception:
                    pass

            try:
                # 检查 URL 是否已离开登录页
                current_url = page.url.lower()
                if "login" not in current_url:
                    logger.info("Playwright 检测到已离开登录页: %s", current_url)
                    time.sleep(2)
                    return True

                # 检查页面内容中的登录态标记
                body_text = page.inner_text("body")
                # 检测验证码弹窗
                if any(kw in body_text for kw in ("请完成安全验证", "拖动滑块", "请点击下方按钮", "安全验证", "拼图验证")):
                    logger.warning("检测到验证码弹窗，请在浏览器窗口中手动完成")
                    # 重置超时计时器，给用户更多时间处理验证码
                    start = time.time()
                    continue
                for keyword in ("创作中心", "发布"):
                    if keyword in body_text:
                        logger.info("Playwright 检测到登录态关键词: %s", keyword)
                        time.sleep(2)
                        return True

                # 检查是否还在显示"获取验证码"（未登录的手机号页面）
                if "获取验证码" not in body_text and "请阅读并同意" not in body_text:
                    # 如果登录页内容已经消失，可能是登录成功前的过渡状态
                    pass
            except Exception:
                continue

        logger.warning("Playwright 等待登录超时")
        return False

    # ── 登录成功后的处理 ────────────────────────────

    def _on_login_success(self, browser, page, context, session, db):
        """登录成功后：保存 state、提取账号信息、入库"""
        # 保存登录态
        state_filename = f"{session.token}_state.json"
        state_path = str(STATES_DIR / state_filename)
        context.storage_state(path=state_path)

        # 获取已登录用户的信息
        nickname, xhs_id = self._extract_logged_in_user(page)
        logger.info("登录用户: %s (%s)", nickname, xhs_id)

        account = Account(
            xhs_id=xhs_id or "",
            nickname=nickname or "未命名",
            state_file=state_filename,
            status="active",
        )
        db.add(account)
        db.flush()

        session.account_id = account.id
        session.status = "success"
        db.commit()

        # 缓存浏览器实例供采集复用（避免重启浏览器导致 Cookie 丢失）
        from xhs_client import set_shared_browser
        set_shared_browser(browser, context, page)

        # 非 bind 模式才触发采集 + 分析
        if session.is_bind != "1":
            self._trigger_collection(account.id, state_path)

    def _trigger_collection(self, account_id: int, state_path: str):
        """后台线程执行采集和分析"""
        thread = threading.Thread(
            target=self._run_collection,
            args=(account_id, state_path),
            daemon=True,
        )
        thread.start()

    def _run_collection(self, account_id: int, state_path: str):
        """采集 + 分析数据"""
        from app.database import SessionLocal
        from app.services.collector import DataCollector
        from app.services.analyzer import Analyzer

        db = SessionLocal()
        try:
            collector = DataCollector(db)
            result = collector.collect_one(account_id)
            if result:
                analyzer = Analyzer(db)
                analyzer.analyze_account(account_id)
                logger.info("授权后采集分析完成: account_id=%s", account_id)
        except Exception as e:
            logger.error("授权后采集失败: %s", e)
        finally:
            db.close()

    # ── 提取用户信息 ────────────────────────────────

    def _extract_logged_in_user(self, page) -> tuple[str, str]:
        """从已登录页面提取昵称和 xhs_id"""
        import re

        nickname = ""
        xhs_id = ""
        # 需要跳过的 UI 文本（导航、按钮、标签等），避免误当作昵称
        skip_words = {
            "发现", "发布", "通知", "创作中心", "我", "更多", "登录", "注册",
            "首页", "消息", "业务合作", "内容", "数据分析", "数据", "管理",
            "设置", "退出", "帮助", "反馈", "搜索", "热门", "关注",
            "粉丝", "笔记", "编辑资料", "邀请好友", "创作者中心", "我的创作",
            "放大镜", "扫一扫", "加好友", "创建群聊", "我的名片", "返回",
            "取消", "确定", "保存", "提交", "下一步", "跳过", "知道了",
        }

        try:
            page.goto(
                "https://www.xiaohongshu.com",
                wait_until="domcontentloaded",
                timeout=PAGE_TIMEOUT,
            )
            time.sleep(AFTER_LOAD_DELAY)

            # 尝试进入个人主页
            for sel in ('a[href*="/user/profile/"]', "text=我", "span:has-text('我')"):
                try:
                    link = page.query_selector(sel)
                    if link and link.is_visible():
                        link.click()
                        time.sleep(AFTER_LOAD_DELAY + 1)
                        break
                except Exception:
                    continue

            body = page.inner_text("body")

            # 从页面标题提取昵称（格式："昵称 - 小红书" 或 "昵称的个人主页 - 小红书"）
            try:
                page_title = page.title()
                for sep in (" - 小红书", "的个人主页", " - 小红书APP"):
                    if sep in page_title:
                        candidate = page_title.split(sep)[0].strip()
                        if candidate and candidate not in skip_words and not re.match(r'^\d+$', candidate):
                            nickname = candidate
                            break
            except Exception:
                pass

            # 提取小红书号（支持全角/半角冒号）
            id_match = re.search(r'小红书号[：:]\s*(\w+)', body)
            if id_match:
                xhs_id = id_match.group(1).strip()

            # 如果页面标题没提取到昵称，fallback 到 body 解析
            if not nickname:
                for line in body.split("\n"):
                    line = line.strip()
                    if not line:
                        continue
                    if len(line) >= 20:
                        continue
                    if "：" in line or ":" in line:
                        continue
                    if re.match(r'^\d+$', line):
                        continue
                    if line in skip_words:
                        continue
                    nickname = line
                    break
        except Exception as e:
            logger.warning("提取用户信息失败: %s", e)

        return nickname, xhs_id

    # ── 查询 ────────────────────────────────────────

    def get_session(self, token: str) -> AuthSession | None:
        return self.db.query(AuthSession).filter(AuthSession.token == token).first()

    def get_qr_path(self, token: str) -> str | None:
        session = self.get_session(token)
        if session and session.qr_image_path:
            return session.qr_image_path
        return None

    # ── 清理 ────────────────────────────────────────

    @staticmethod
    def cleanup_expired_sessions(max_age_hours: int = 24):
        """清理过期的授权 session 和关联的临时文件

        1. 删除超过 max_age_hours 小时的失败/过期 session 及 QR 码图片
        2. 删除超过 7 天未使用的 active 账号的 state 文件（将账号标记 expired）
        """
        from app.database import SessionLocal
        from app.models import Account
        from datetime import datetime, timedelta

        db = SessionLocal()
        try:
            cutoff = datetime.now() - timedelta(hours=max_age_hours)
            expired = (
                db.query(AuthSession)
                .filter(
                    AuthSession.created_at < cutoff,
                    AuthSession.status != "success",
                )
                .all()
            )
            cleaned = 0
            for session in expired:
                if session.qr_image_path:
                    qr_path = Path(session.qr_image_path)
                    if qr_path.exists():
                        try:
                            qr_path.unlink()
                        except Exception:
                            pass
                db.delete(session)
                cleaned += 1
            if cleaned:
                db.commit()
                logger.info("清理了 %d 个过期授权 session", cleaned)

            # 清理超过 7 天未使用的 active 账号的 state 文件
            stale_cutoff = datetime.now() - timedelta(days=7)
            stale_accounts = (
                db.query(Account)
                .filter(
                    Account.status == "active",
                    Account.last_collected_at.isnot(None),
                    Account.last_collected_at < stale_cutoff,
                )
                .all()
            )
            for acct in stale_accounts:
                if acct.state_file:
                    state_path = Path(STATES_DIR) / acct.state_file
                    if state_path.exists():
                        try:
                            state_path.unlink()
                        except Exception:
                            pass
                acct.status = "expired"
                logger.info("标记过期账号: %s (%s)", acct.nickname, acct.xhs_id)
            if stale_accounts:
                db.commit()
        except Exception as e:
            logger.warning("清理过期 session 失败: %s", e)
        finally:
            db.close()