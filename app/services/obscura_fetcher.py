"""Obscura 轻量级浏览器封装 — SSR 提取 + 笔记正文获取

Obscura 是一个 Rust 编写的轻量级 headless 浏览器（单 exe），
支持 stealth 模式防检测、JS 执行、CDP 协议。

本模块将 Obscura 作为 Playwright 的轻量化替代方案，
用于：
  1. 从达人主页提取 SSR __INITIAL_STATE__ 中的 xsec_token
  2. 获取笔记详情页的正文内容
  3. 批量 scrape（通过 Obscura 的 scrape 命令）
"""
import json
import subprocess
import tempfile
import re
import time
import logging
from pathlib import Path
from typing import Optional

from app.config import OBSCURA_PATH as CFG_OBSCURA_PATH

logger = logging.getLogger("obscura_fetcher")

# Obscura 可执行文件路径（优先使用 config 中的搜索逻辑）
OBSCURA_PATH = Path(CFG_OBSCURA_PATH) if CFG_OBSCURA_PATH else None


class ObscuraFetcher:
    """Obscura 浏览器封装"""

    def __init__(self, binary_path: str | Path = None, stealth: bool = True):
        self.binary = Path(binary_path or OBSCURA_PATH)
        if not self.binary.exists():
            raise FileNotFoundError(f"Obscura 未找到: {self.binary}")
        self.stealth = stealth
        self._xsec_tokens: dict[str, str] = {}

    def fetch_html(self, url: str, wait: int = 8, timeout: int = 30,
                   eval_js: str = None) -> str:
        """使用 Obscura fetch 获取页面 HTML，可选执行 JS

        Args:
            url: 目标 URL
            wait: 等待秒数（让 JS 渲染完成）
            timeout: 超时秒数
            eval_js: 可选的 JS 表达式，执行后返回其值

        Returns:
            HTML 内容或 JS 执行结果
        """
        cmd = [str(self.binary), "fetch", "--dump", "html",
               "--wait", str(wait), "--timeout", str(timeout),
               "--quiet"]
        if self.stealth:
            cmd.append("--stealth")
        if eval_js:
            cmd.extend(["-e", eval_js])
        cmd.append(url)

        logger.debug("Obscura fetch: %s", url[:60])
        result = subprocess.run(cmd, capture_output=True, timeout=timeout + 10)
        if result.returncode != 0:
            stderr_text = result.stderr.decode('utf-8', errors='replace')[:200]
            logger.warning("Obscura fetch 失败 (%d): %s",
                           result.returncode, stderr_text)
            return ""

        output = result.stdout.decode('utf-8', errors='replace')
        if eval_js:
            # JS eval 模式下，最后一行是结果
            lines = output.strip().split("\n")
            for line in reversed(lines):
                line = line.strip()
                if line and not line.startswith("Fetching") and \
                   not line.startswith("Page loaded") and \
                   not line.startswith("\x1b["):
                    return line
            return ""
        else:
            # HTML 模式：直接找 DOCTYPE 或 <html 标签
            html_start = output.find("<!DOCTYPE")
            if html_start < 0:
                html_start = output.find("<html")
            if html_start >= 0:
                return output[html_start:]
            return output

    def fetch_text(self, url: str, wait: int = 8, timeout: int = 30) -> str:
        """使用 Obscura fetch --dump text 获取页面纯文本"""
        cmd = [str(self.binary), "fetch", "--dump", "text",
               "--wait", str(wait), "--timeout", str(timeout),
               "--quiet"]
        if self.stealth:
            cmd.append("--stealth")
        cmd.append(url)

        result = subprocess.run(cmd, capture_output=True, timeout=timeout + 10)
        if result.returncode != 0:
            return ""
        output = result.stdout.decode('utf-8', errors='replace')
        return output.strip()

    # ── SSR xsec_token 提取 ────────────────────────

    def extract_ssr_tokens(self, profile_url: str) -> dict[str, str]:
        """从达人主页 SSR 中提取 xsec_token

        Args:
            profile_url: 达人主页 URL (如 https://www.xiaohongshu.com/user/profile/{user_id})

        Returns:
            {note_id: xsec_token, ...}
        """
        eval_js = """
            (() => {
                const html = document.documentElement.outerHTML;
                const idx = html.indexOf('__INITIAL_STATE__=');
                if (idx < 0) return '[]';
                const start = html.indexOf('{', idx);
                if (start < 0) return '[]';
                let depth = 0, inStr = false, esc = false, end = start;
                const maxLen = Math.min(start + 200000, html.length);
                for (let i = start; i < maxLen; i++) {
                    const c = html[i];
                    if (esc) { esc = false; continue; }
                    if (c === '\\\\' && inStr) { esc = true; continue; }
                    if (c === '"' && !esc) { inStr = !inStr; continue; }
                    if (!inStr) {
                        if (c === '{') depth++;
                        else if (c === '}') { depth--; if (depth === 0) { end = i + 1; break; } }
                    }
                }
                if (depth !== 0) return '[]';
                try {
                    let raw = html.substring(start, end);
                    raw = raw.replace(/\\bundefined\\b/g, 'null');
                    const state = JSON.parse(raw);
                    const tokens = {};
                    // user.notes (2D array: [[{id, noteCard:{noteId,xsecToken,...}},...], ...])
                    const notes = state.user?.notes;
                    if (Array.isArray(notes)) {
                        for (const row of notes) {
                            if (Array.isArray(row)) {
                                for (const item of row) {
                                    const nc = item?.noteCard;
                                    if (nc && nc.noteId && nc.xsecToken) {
                                        tokens[nc.noteId] = nc.xsecToken;
                                    }
                                }
                            }
                        }
                    }
                    // board.boardFeedsMap (收藏)
                    const feeds = state.board?.boardFeedsMap;
                    if (feeds && typeof feeds === 'object') {
                        Object.keys(feeds).forEach(k => {
                            const list = feeds[k];
                            if (Array.isArray(list)) {
                                list.forEach(item => {
                                    const nc = item?.noteCard;
                                    if (nc && nc.noteId && nc.xsecToken) {
                                        tokens[nc.noteId] = nc.xsecToken;
                                    }
                                });
                            }
                        });
                    }
                    return JSON.stringify(tokens);
                } catch(e) {
                    return JSON.stringify({error: e.message});
                }
            })()
        """

        result = self.fetch_html(profile_url, wait=8, eval_js=eval_js)
        if not result:
            logger.warning("SSR 提取失败: 页面未加载")
            return {}

        try:
            data = json.loads(result)
            if isinstance(data, dict) and "error" in data:
                logger.warning("SSR eval 错误: %s", data["error"])
                return {}
            if isinstance(data, dict):
                self._xsec_tokens.update(data)
                logger.info("Obscura SSR 提取到 %d 个 xsec_token", len(data))
                return data
        except json.JSONDecodeError:
            logger.warning("SSR 结果解析失败: %s", result[:100])
        return {}

    # ── 笔记正文提取 ────────────────────────────────

    def fetch_note_text(self, note_id: str, xsec_token: str = None) -> str:
        """获取笔记正文（纯文本）

        Args:
            note_id: 笔记 ID
            xsec_token: xsec_token（防爬参数）

        Returns:
            笔记正文文本
        """
        if xsec_token:
            url = (f"https://www.xiaohongshu.com/explore/{note_id}"
                   f"?xsec_token={xsec_token}&xsec_source=pc_feed")
        else:
            url = f"https://www.xiaohongshu.com/explore/{note_id}"

        text = self.fetch_text(url, wait=8)
        if not text:
            return ""

        # 尝试定位正文内容：标题之后、互动按钮之前
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        content_start = False
        content_lines = []
        stop_words = {"赞", "收藏", "评论", "分享", "关注", "更多",
                      "推荐", "首页", "发现", "举报", "不感兴趣"}

        for line in lines:
            if line == note_id:
                # 标题行前可能有 location 信息
                continue
            if not content_start and len(line) > 5 and not any(
                    s in line for s in stop_words):
                content_start = True
            if content_start:
                if line in stop_words or len(line) < 2:
                    break
                if line.replace(",", "").strip().isdigit() and len(line) < 10:
                    continue
                content_lines.append(line)

        return "\n".join(content_lines).strip()[:2000]

    def batch_fetch_notes(self, note_urls: list[tuple[str, str]]) -> dict[str, str]:
        """批量获取笔记正文

        Args:
            note_urls: [(note_id, xsec_token), ...] 列表

        Returns:
            {note_id: content_text, ...}
        """
        results = {}
        for i, (note_id, token) in enumerate(note_urls):
            logger.info("  Obscura [%d/%d] %s...", i + 1, len(note_urls), note_id[:12])
            content = self.fetch_note_text(note_id, token)
            if content:
                results[note_id] = content
            time.sleep(3)  # 间隔防封
        return results

    # ── 账号验证 ────────────────────────────────────

    def check_login_status(self) -> bool:
        """粗略检查登录态：访问首页看是否包含登录后元素"""
        html = self.fetch_html("https://www.xiaohongshu.com", wait=5)
        return "创作中心" in html or "通知" in html
