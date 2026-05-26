# -*- coding: utf-8 -*-
"""反检测共享模块 — 浏览器指纹池、Stealth JS、Chrome 启动参数

供 auth_service.py（扫码登录）和 xhs_client.py（采集）共用，
确保两阶段的反检测配置一致。
"""

import sys

# ── 浏览器指纹池 ─────────────────────────────────

# 多组 viewport 随机选取（不同分辨率降低指纹关联）
_VIEWPORT_POOL = [
    {"width": 1440, "height": 900},
    {"width": 1366, "height": 768},
    {"width": 1536, "height": 864},
    {"width": 1280, "height": 720},
    {"width": 1920, "height": 1080},
]

# 多个 User-Agent 随机选取（不同 Chrome 次版本/build）
_USER_AGENT_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.6367.91 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36",
]

# 增强反检测 JS（覆盖 10+ 检测点）
_STEALTH_JS_V2 = """
// 1. webdriver
Object.defineProperty(navigator, 'webdriver', { get: () => false });
// 2. plugins
Object.defineProperty(navigator, 'plugins', {
    get: () => [1,2,3,4,5].map(()=>({name:'Chrome PDF Plugin', filename:'internal-pdf-viewer'}))
});
// 3. languages
Object.defineProperty(navigator, 'languages', { get: () => ['zh-CN','zh'] });
// 4. hardwareConcurrency
Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 8 });
// 5. deviceMemory
Object.defineProperty(navigator, 'deviceMemory', { get: () => 8 });
// 6. chrome.runtime — 隐藏自动化特征
try { window.chrome.runtime = undefined; } catch(e) {}
// 7. webgl vendor/renderer — 避免无头 WebGL 特征
try {
    const getExt = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function(...args) {
        const ctx = getExt.apply(this, args);
        if (ctx && args[0] === 'webgl') {
            const getParam = ctx.getParameter;
            ctx.getParameter = function(p) {
                if (p === 37445) return 'Intel Inc.';          // UNMASKED_VENDOR_WEBGL
                if (p === 37446) return 'Intel Iris OpenGL Engine'; // UNMASKED_RENDERER_WEBGL
                try { return getParam.apply(this, arguments); } catch(e) {}
            };
        }
        return ctx;
    };
} catch(e) {}
// 8. permissions
try {
    const origQuery = navigator.permissions.query;
    navigator.permissions.query = function(p) {
        if (p.name === 'notifications') return Promise.resolve({state: 'prompt'});
        return origQuery.apply(this, arguments);
    };
} catch(e) {}
// 9. 清除 Playwright 注入痕迹
try {
    delete window.__pwInitScripts;
    delete window.__playwright__binding__;
    delete window.__pwBuiltins__;
    delete window.__pw_hook_init;
} catch(e) {}
// 10. navigator.platform
Object.defineProperty(navigator, 'platform', { get: () => 'Win32' });
// 11. screen 防检测（避免无头浏览器暴露 0 值）
try {
    if (!screen.width || !screen.height) {
        Object.defineProperty(screen, 'width', { get: () => 1440 });
        Object.defineProperty(screen, 'height', { get: () => 900 });
    }
} catch(e) {}
"""

# Chrome 启动参数 — 降低被检测概率
_CHROME_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--disable-infobars",
    "--disable-dev-shm-usage",
    "--lang=zh-CN",
    "--headless=new",
    "--fingerprinting-canvas-image-data-noise",
    "--force-color-profile=srgb",
    "--blink-settings=primaryHoverType=2,availableHoverTypes=2,primaryPointerType=4,availablePointerTypes=4",
    "--disable-cookie-encryption",
    "--window-position=0,0",
    "--enable-features=NetworkService,NetworkServiceInProcess,TrustTokens,TrustTokensAlwaysAllowIssuance",
]

if sys.platform == "linux":
    _CHROME_ARGS.insert(0, "--no-sandbox")
    _CHROME_ARGS.insert(0, "--disable-setuid-sandbox")
