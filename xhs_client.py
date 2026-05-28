# -*- coding: utf-8 -*-
"""小红书浏览器客户端 — 登录管理、Token 获取、页面访问"""
import logging
import random
import time
from playwright.sync_api import sync_playwright

import config
from app.stealth import _STEALTH_JS_V2, _VIEWPORT_POOL, _USER_AGENT_POOL, _CHROME_ARGS

# 共享浏览器实例缓存（登录后复用，避免 Cookie 迁移失败）
_shared_browser = None
_shared_page = None
_shared_context = None

def get_shared_browser():
    return _shared_browser

def get_shared_page():
    return _shared_page

def get_shared_context():
    return _shared_context

def set_shared_browser(browser, context, page):
    global _shared_browser, _shared_page, _shared_context
    _shared_browser = browser
    _shared_page = page
    _shared_context = context

def has_shared_browser():
    return _shared_browser is not None


class XiaoHongShuClient:
    """浏览器客户端，管理 Playwright 实例、登录态、token 获取"""

    def __init__(self, headless=True, storage_state=None):
        self.headless = headless
        self.storage_state = storage_state or config.STATE_FILE
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None

    # ── 生命周期 ──────────────────────────────────

    def start(self):
        """启动浏览器（CDP 模式连接系统 Chrome，或 launch Chromium）"""
        logger = logging.getLogger("xhs_client")

        self._playwright = sync_playwright().__enter__()

        # 直接启动系统 Edge（channel 模式，非 CDP）
        if not self.headless:
            _CHROME_ARGS_CLEAN = [a for a in _CHROME_ARGS if a != "--headless=new"]
        else:
            _CHROME_ARGS_CLEAN = _CHROME_ARGS

        chosen_viewport = random.choice(_VIEWPORT_POOL)
        chosen_ua = random.choice(_USER_AGENT_POOL)

        self._browser = self._playwright.chromium.launch(
            channel="msedge",
            headless=self.headless,
            args=_CHROME_ARGS_CLEAN,
        )

        # 尝试加载已保存的登录态
        try:
            self._context = self._browser.new_context(
                storage_state=self.storage_state,
                viewport=chosen_viewport,
                locale=config.LOCALE,
                user_agent=chosen_ua,
                timezone_id="Asia/Shanghai",
                color_scheme="dark",
                device_scale_factor=1,
                permissions=["geolocation", "notifications"],
            )
        except Exception:
            self._context = self._browser.new_context(
                viewport=chosen_viewport,
                locale=config.LOCALE,
                user_agent=chosen_ua,
                timezone_id="Asia/Shanghai",
                color_scheme="dark",
                device_scale_factor=1,
                permissions=["geolocation", "notifications"],
            )

        logger.info("浏览器启动: viewport=%dx%d, UA=Chrome/…%s",
                    chosen_viewport["width"], chosen_viewport["height"],
                    chosen_ua.split("Chrome/")[1].split(" ")[0] if "Chrome/" in chosen_ua else "?")

        self._page = self._context.new_page()
        self._page.add_init_script(_STEALTH_JS_V2)
        self._page.on("dialog", lambda d: d.dismiss())
        return self

    def close(self):
        """关闭浏览器"""
        if self._browser:
            self._browser.close()
            self._browser = None
        if self._playwright:
            self._playwright.stop()
            self._playwright = None

    @property
    def page(self):
        return self._page

    # ── 登录态 ──────────────────────────────────

    def is_logged_in(self):
        """检测是否已登录 — 访问首页综合判断

        Returns:
            True 确定已登录，False 未登录或不确定
        """
        self._page.goto("https://www.xiaohongshu.com",
                         timeout=config.PAGE_TIMEOUT)
        time.sleep(4)

        # 获取可见文本（排除 SSR script/hidden 中的文本）
        body = self._page.inner_text("body")

        # ── 正面检测：已登录特征 ──
        has_logged_in = "创作中心" in body

        # ── 反面检测：未登录特征（优先级高于正面检测） ──
        NOT_LOGGED_IN_MARKERS = (
            "登录后推荐更懂你的笔记",  # 首页未登录提示
            "登录后推荐",              # 同上短版
            "登录小红书",              # 登录页标题
            "注册",                    # 注册按钮/提示
        )
        has_not_logged_in = any(m in body for m in NOT_LOGGED_IN_MARKERS)

        # ── 增强检测：JS 查找登录后特有的可见 DOM 元素 ──
        try:
            js_confirm = self._page.evaluate("""() => {
                // 查找包含"消息"的可见链接（登录后导航栏必有）
                for (const a of document.querySelectorAll('a')) {
                    if (a.textContent.includes('消息') && a.offsetParent !== null)
                        return true;
                }
                // 查找通知图标
                for (const el of document.querySelectorAll('[class*=notice], [class*=notification]')) {
                    if (el.offsetParent !== null) return true;
                }
                // 查找"创作中心"可见链接
                for (const a of document.querySelectorAll('a')) {
                    if (a.textContent.includes('创作中心') && a.offsetParent !== null)
                        return true;
                }
                return false;
            }""")
        except Exception:
            js_confirm = False

        # 综合判定：有登录特征 AND 无未登录特征
        return (has_logged_in or js_confirm) and not has_not_logged_in

    def ensure_login(self):
        """确保已登录，登录态失效则自动打开扫码页等待扫码（180s 超时）

        Returns:
            True 登录成功/已有有效态，False 扫码超时
        """
        if self.is_logged_in():
            print("[OK] 登录态有效")
            return True

        print("[INFO] 登录态已失效，打开扫码登录页...")
        self._page.goto("https://www.xiaohongshu.com/login",
                         timeout=config.PAGE_TIMEOUT)
        time.sleep(4)

        print(f"[INFO] 请在浏览器中扫码登录（{config.LOGIN_TIMEOUT} 秒超时）...")

        # 轮询等待用户扫码（复用 is_logged_in 检测，更可靠）
        for i in range(config.LOGIN_TIMEOUT // 2):
            time.sleep(2)
            if self.is_logged_in():
                print("[OK] 扫码登录成功！")
                self.save_state()
                return True
            if i % 30 == 0 and i > 0:
                print(f"[INFO] 等待扫码中... ({i * 2}秒)")

        print("[WARN] 扫码登录超时")
        return False

    def save_state(self):
        """保存当前登录态到文件"""
        self._context.storage_state(path=self.storage_state)
        print(f"[OK] 登录态已保存: {self.storage_state}")

    # ── Token 获取 ──────────────────────────────────

    def get_user_token_url(self, user_id: str) -> str | None:
        """搜索用户 → 获取 xsec_token → 返回完整可访问的 URL"""
        search_url = (
            f"https://www.xiaohongshu.com/search_result"
            f"?keyword={user_id}&type=1"
        )
        print(f"[INFO] 搜索用户: {user_id}")
        self._page.goto(search_url, wait_until="domcontentloaded", timeout=config.PAGE_TIMEOUT)
        try:
            self._page.wait_for_load_state("networkidle", timeout=10000)
        except Exception:
            pass
        time.sleep(config.SEARCH_DELAY)

        # 提取含 xsec_token 的用户链接
        try:
            links = self._page.query_selector_all('a[href*="/user/profile/"]')
            for link in links:
                href = link.get_attribute("href") or ""
                if "xsec_token" in href:
                    full = f"https://www.xiaohongshu.com{href}"
                    print(f"[OK] 获取到 xsec_token")
                    return full
        except Exception as e:
            print(f"[WARN] 搜索链接提取失败: {e}")

        print(f"[WARN] 搜索未找到用户 {user_id} 的 token")
        return None

    def goto_profile(self, user_id: str) -> bool:
        """访问用户主页，成功返回 True（先试带 token 的 URL，失败后试直接 URL）"""
        # 优先尝试带 token 的 URL
        url = self.get_user_token_url(user_id)
        if url:
            try:
                self._page.goto(url, timeout=config.PAGE_TIMEOUT)
                time.sleep(config.AFTER_LOAD_DELAY)
                body = self._page.inner_text("body")
                if "未连接到服务器" not in body:
                    return True
            except Exception:
                pass

        # 备用：直接访问主页（已登录状态可能不需要 token）
        print(f"[INFO] 尝试直接访问主页: {user_id}")
        direct_url = f"https://www.xiaohongshu.com/user/profile/{user_id}"
        try:
            self._page.goto(direct_url, timeout=config.PAGE_TIMEOUT)
            time.sleep(config.AFTER_LOAD_DELAY)
            body = self._page.inner_text("body")
            if "未连接到服务器" not in body and "小红书号" in body:
                return True
        except Exception:
            pass

        print(f"[WARN] 无法访问用户 {user_id} 的主页")
        return False
