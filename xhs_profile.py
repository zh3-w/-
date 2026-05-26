# -*- coding: utf-8 -*-
"""达人主页数据提取 — 资料 + 笔记列表"""
import random
from app.data.cities import CITY_DB_PROVINCES, CITY_DB_PREFECTURE, PROVINCE_SHORT_NAMES, ALL_CITIES
import re
import time
import logging
from dataclasses import dataclass, field, asdict

import json

import config

logger = logging.getLogger("xhs_profile")


def _extract_city_from_bio(bio_buf: list[str], ip_location: str) -> str:
    """从简介文本行中提取所在城市

    优先级（从高到低）：
    1. "坐标：X" / "📍X" 类显式标注
    2. "省份+城市" 模式（如"浙江台州"）
    3. 简介行中包含城市名
    4. 回退到 ip_location
    """
    if not bio_buf:
        return ip_location or ""

    bio_text = " ".join(bio_buf)

    # ── 1. 显式坐标标注 ──
    coord_patterns = [
        r"(?:坐标|位于|在|📍|📌)\s*[：:]\s*([一-鿿]{2,4})",
        r"(?:坐标|位于|在|📍|📌)\s*([一-鿿]{2,4})",
    ]
    for pat in coord_patterns:
        m = re.search(pat, bio_text)
        if m:
            candidate = m.group(1)
            if candidate in ALL_CITIES:
                return candidate

    # ── 2. 简介行本身就是城市名 ──
    for b in bio_buf:
        b_stripped = b.strip()
        if b_stripped in ALL_CITIES:
            return b_stripped

    # ── 3. 简介行中包含城市名 ──
    for b in bio_buf:
        for city in CITY_DB_PREFECTURE:
            if city in b:
                return city

    return ip_location or ""


def _to_int(s: str) -> int:
    """将字符串转换为整数，支持万/千/逗号格式"""
    if not s:
        return 0
    s = s.strip()
    if not s:
        return 0
    try:
        s = s.replace(",", "").replace("，", "")
        if "万" in s:
            return int(float(s.replace("万", "")) * 10000)
        if "千" in s:
            return int(float(s.replace("千", "")) * 1000)
        return int(s)
    except (ValueError, TypeError):
        return 0


def _split_concatenated(n: int) -> tuple[int, int] | None:
    """拆分连写数字，如 6715 -> (67, 15)"""
    s = str(n)
    if len(s) < 3:
        return None
    first = int(s[:2])
    rest = int(s[2:])
    if first == 0 or rest == 0:
        return None
    return (first, rest)


def _is_footer(s: str) -> bool:
    """判断行是否为页脚信息（ICP 备案、公司信息等）"""
    if not s:
        return False
    footers = {"沪ICP备", "行吟信息科技", "上海行吟", "增值电信业务经营许可证",
               "营业性演出许可证", "网络文化经营许可证", "广播电视节目制作经营许可证"}
    for f in footers:
        if f in s:
            return True
    return False


@dataclass
class NoteItem:
    """笔记数据项"""
    note_id: str = ""
    note_url: str = ""
    title: str = ""
    desc: str = ""
    likes: int = 0
    comments_count: int = 0
    collections_count: int = 0
    shares_count: int = 0
    images: list = field(default_factory=list)
    video: str = ""
    tags: list = field(default_factory=list)
    note_loaded: bool = False
    data_quality: str = None  # "high" / "medium" / "low"
    collected_at: str = ""  # "2024-01-01" 格式，仅 SSR 模式有
    author: str = ""
    avatar: str = ""


@dataclass
class ProfileData:
    """达人资料"""
    user_id: str = ""
    nickname: str = ""
    avatar: str = ""
    desc: str = ""
    followers: int = 0
    following: int = 0
    notes_count: int = 0
    ip_location: str = ""
    gender: str = ""
    city: str = ""
    raw_text: str = ""
    saved_notes: list = field(default_factory=list)
    liked_notes: list = field(default_factory=list)


class ProfileExtractor:
    """小红书达人主页数据提取器"""

    def __init__(self) -> None:
        self.page = None
        self._driver = None
        self._ssr_stats: dict = {}
        self._state_notes: list = []
        self._xsec_tokens: dict = {}

    def set_page(self, page) -> None:
        """设置当前浏览器页面对象"""
        self.page = page

    def _load(self, user_id: str) -> None:
        """已登录状态打开主页"""
        url = f"https://www.xiaohongshu.com/user/profile/{user_id}"
        logger.info("打开主页: %s", url)
        self.page.goto(url, wait_until="domcontentloaded", timeout=config.PAGE_TIMEOUT)
        # 等额外渲染
        time.sleep(5)

    def _extract_xsec_from_page_state(self) -> None:
        """从页面 __INITIAL_STATE__ 中提取所有笔记的 xsec_token"""
        try:
            js = """() => {
                if (!window.__INITIAL_STATE__) return null;
                const state = window.__INITIAL_STATE__;
                const result = {};
                // SSR 结构：state.note.noteDetailMap
                if (state.note?.noteDetailMap) {
                    for (const [nid, nd] of Object.entries(state.note.noteDetailMap)) {
                        if (nd?.note?.xsec_token) result[nid] = nd.note.xsec_token;
                    }
                }
                // SSR 结构：state.user.userPageData.notes
                if (state.user?.userPageData?.notes) {
                    for (const n of state.user.userPageData.notes) {
                        if (n?.id && n?.xsec_token) result[n.id] = n.xsec_token;
                    }
                }
                // SSR 结构：state.user.notes 数组
                if (state.user?.notes) {
                    for (const n of state.user.notes) {
                        if (n?.id && n?.xsec_token) result[n.id] = n.xsec_token;
                    }
                }
                return Object.keys(result).length ? result : null;
            }"""
            tokens = self.page.evaluate(js)
            if tokens:
                self._xsec_tokens.update(tokens)
                logger.info("从 __INITIAL_STATE__ 提取到 %d 个 xsec_token", len(tokens))
        except Exception as e:
            logger.debug("__INITIAL_STATE__ xsec_token 提取失败: %s", e)

    def _parse_profile(self, data: ProfileData, lines: list[str]) -> None:
        """从文本行解析个人资料"""
        nickname = ""
        for line in lines:
            if line.startswith("昵称："):
                nickname = line.replace("昵称：", "").strip()
                data.nickname = nickname
            elif line.startswith("小红书号："):
                data.user_id = line.replace("小红书号：", "").strip()
            elif line.startswith("简介："):
                data.desc = line.replace("简介：", "").strip()
            elif "关注" in line and "粉丝" in line:
                parts = line.replace(",", "").split()
                for i, p in enumerate(parts):
                    if p == "关注" and i > 0:
                        try:
                            data.following = int(parts[i - 1])
                        except ValueError:
                            pass
                    elif p == "粉丝" and i > 0:
                        try:
                            data.followers = int(parts[i - 1])
                        except ValueError:
                            pass
                    elif "笔记" in p and i > 0:
                        try:
                            data.notes_count = int(parts[i - 1])
                        except ValueError:
                            pass
            elif "IP" in line and "：" in line:
                data.ip_location = line.split("：")[-1].strip()

        # 如果没有说明书提取 IP
        if not data.ip_location:
            for line in lines:
                m = re.search(r'IP\s*[：:]\s*(\S+)', line)
                if m:
                    data.ip_location = m.group(1)

        # 性别推断
        if not data.gender:
            gender_hints = {
                "男": "male", "先生": "male", "boy": "male",
                "女": "female", "女士": "female", "girl": "female",
            }
            bio_text = (data.desc or "") + " " + (nickname or "")
            for zh, en in gender_hints.items():
                if zh in bio_text:
                    data.gender = en
                    break

    def _parse_notes(self, lines: list[str], tab_name: str = "笔记") -> list[NoteItem]:
        """从文本行解析笔记列表（仅限主页"笔记"Tab 的内容）"""
        notes = []
        current = None
        in_target_tab = False

        for line in lines:
            if line.startswith("#") and tab_name in line:
                in_target_tab = True
                continue
            if line.startswith("#") and "收藏" in line:
                in_target_tab = False
                continue
            if not in_target_tab:
                continue

            if line.startswith("标题：") or (current and line.startswith("标题")):
                # 新笔记
                if current:
                    notes.append(current)
                title = line.replace("标题：", "").replace("标题", "").strip()
                current = NoteItem(title=title)

            elif current:
                if line.startswith("点赞"):
                    try:
                        current.likes = int(re.sub(r'\D', '', line))
                    except ValueError:
                        pass
                elif "评论" in line:
                    try:
                        current.comments_count = int(re.sub(r'\D', '', line))
                    except ValueError:
                        pass
                elif "收藏" in line:
                    try:
                        current.collections_count = int(re.sub(r'\D', '', line))
                    except ValueError:
                        pass
                elif line.startswith("描述："):
                    current.desc = line.replace("描述：", "").strip()
                elif "http" in line or "xhslink" in line:
                    current.note_url = line.strip()

        if current:
            notes.append(current)
        return notes

    def _attach_note_urls(self, notes: list[NoteItem]) -> None:
        """通过 SSR 数据或页面元素给笔记附加可访问 URL"""
        # 方法1: 从 __INITIAL_STATE__ SSR 数据提取
        try:
            js = """() => {
                const state = window.__INITIAL_STATE__;
                if (!state) return null;
                const result = {};
                // SSR: state.user.userPageData.notes
                if (state.user?.userPageData?.notes) {
                    for (const n of state.user.userPageData.notes) {
                        if (n?.id) result[n.id] = {
                            note_id: n.id,
                            note_url: n.note_url || '',
                            xsec_token: n.xsec_token || '',
                            title: n.display_title || n.title || '',
                            likes: n.liked_count || 0,
                            comments: n.commented_count || 0,
                            collects: n.collected_count || 0,
                            collected_at: n.time_desc || '',
                            author: n.user?.nickname || '',
                            avatar: n.user?.avatar || '',
                        };
                    }
                }
                // SSR: state.user.notes (数组)
                if (state.user?.notes) {
                    for (const n of state.user.notes) {
                        if (n?.id) result[n.id] = {
                            note_id: n.id,
                            note_url: n.note_url || '',
                            xsec_token: n.xsec_token || '',
                            title: n.display_title || n.title || '',
                            likes: n.liked_count || 0,
                            comments: n.commented_count || 0,
                            collects: n.collected_count || 0,
                            collected_at: n.time_desc || '',
                            author: n.user?.nickname || '',
                            avatar: n.user?.avatar || '',
                        };
                    }
                }
                return Object.keys(result).length ? result : null;
            }"""
            ssr_data = self.page.evaluate(js)
            if ssr_data:
                self._ssr_stats = {}
                for n in notes:
                    sid = n.note_id
                    info = ssr_data.get(sid)
                    if info:
                        if not n.note_url and info.get('note_url'):
                            n.note_url = info['note_url']
                        if not n.note_id and info.get('note_id'):
                            n.note_id = info['note_id']
                        if not n.title and info.get('title'):
                            n.title = info['title']
                        if not n.author and info.get('author'):
                            n.author = info['author']
                        if not n.avatar and info.get('avatar'):
                            n.avatar = info['avatar']
                        self._ssr_stats[sid] = {
                            'likes': info.get('likes', 0),
                            'comments_count': info.get('comments', 0),
                            'collections_count': info.get('collects', 0),
                            'collected_at': info.get('collected_at', ''),
                        }
                # 存储 SSR notes 用于后备
                state_notes = []
                for sid, info in ssr_data.items():
                    if not any(n.note_id == sid for n in notes):
                        note = NoteItem(
                            note_id=sid,
                            note_url=info.get('note_url', ''),
                            title=info.get('title', ''),
                            likes=info.get('likes', 0),
                            comments_count=info.get('comments', 0),
                            collections_count=info.get('collects', 0),
                            collected_at=info.get('collected_at', ''),
                            author=info.get('author', ''),
                            avatar=info.get('avatar', ''),
                        )
                        state_notes.append(note)
                if len(state_notes) > len(notes):
                    self._state_notes = state_notes

                logger.info("SSR 数据提取: %d 条笔记信息, collected_at 样本: %s",
                           len(ssr_data),
                           next((v.get('collected_at', '') for v in ssr_data.values() if v.get('collected_at')), '无'))
        except Exception as e:
            logger.debug("SSR url 提取失败: %s", e)

    def _scroll_for_more(self, notes: list[NoteItem], tab_name: str = "笔记") -> list[NoteItem]:
        """滚动加载更多笔记"""
        prev_count = len(notes)
        max_scroll = config.MAX_SCROLL_ATTEMPTS
        scroll_pause = config.SCROLL_PAUSE
        uid = id(notes)

        for i in range(max_scroll):
            self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(scroll_pause)

            body = self.page.inner_text("body")
            lines = [l.strip() for l in body.split("\n") if l.strip()]
            notes = self._parse_notes(lines, tab_name=tab_name)
            if len(notes) > prev_count:
                logger.info("滚动 %d: %d → %d 条笔记", i + 1, prev_count, len(notes))
                prev_count = len(notes)
                self._attach_note_urls(notes)
                notes = self._scroll_for_more(notes, tab_name=tab_name)
            else:
                logger.info("滚动完成: %d 条笔记", len(notes))
                break

        return notes

    # ── 人机模拟 ─────────────────────────────────────

    @staticmethod
    def _human_delay(base: float = 3.0, jitter: float = 0.4) -> float:
        """返回带随机抖动的延迟秒数，模拟人类操作间隔

        Args:
            base: 基准延迟秒数
            jitter: 抖动比例（0.0~1.0），实际延迟在 [base*(1-jitter), base*(1+jitter)] 范围内
        """
        return base * (1 + random.uniform(-jitter, jitter))

    @staticmethod
    def _validate_interaction_data(likes: int, comments: int, collects: int) -> tuple[int, int, int, str]:
        """校验并修复互动数据异常值

        规则：
        1. 任一字段不超过 999999
        2. comments 不应大于 likes 的 10 倍
        3. collects 不应大于 likes 的 10 倍
        4. 任一字段不小于 0

        Returns:
            (likes, comments, collects, quality)
            quality: "high"（三字段均有值且未修正）/
                     "medium"（部分字段缺失但未修正异常）/
                     "low"（仅0-1个有效值或存在异常修正）
        """
        corrections = 0

        # 规则 1: 上限 999999
        if likes > 999999:
            likes = 999999; corrections += 1
        if comments > 999999:
            comments = 999999; corrections += 1
        if collects > 999999:
            collects = 999999; corrections += 1

        # 规则 2: comments 不应 > likes * 10
        if likes > 0 and comments > likes * 10:
            orig_comments = comments
            comments = 0; corrections += 1
            logger.warning("互动数据校验: comments(%d) > likes(%d)*10，已重置为 0", orig_comments, likes)

        # 规则 3: collects 不应 > likes * 10
        if likes > 0 and collects > likes * 10:
            orig_collects = collects
            collects = 0; corrections += 1
            logger.warning("互动数据校验: collects(%d) > likes(%d)*10，已重置为 0", orig_collects, likes)

        # 规则 4: 非负
        if likes < 0:
            likes = 0; corrections += 1
        if comments < 0:
            comments = 0; corrections += 1
        if collects < 0:
            collects = 0; corrections += 1

        # 质量评级
        non_zero = sum(1 for v in (likes, comments, collects) if v > 0)
        if non_zero >= 3 and corrections == 0:
            quality = "high"
        elif non_zero >= 2:
            quality = "medium"
        else:
            quality = "low"

        return likes, comments, collects, quality

    def _merge_ssr_stats(self, notes: list[NoteItem]):
        """用 SSR 数据补充 DOM 提取失败的笔记（SSR 来自 API，仅填充缺失值）

        JS 从 note 详情页 DOM 提取的个别互动数是准确的。
        SSR 数据仅作为后备：当 DOM 提取未找到值时用 API 数据补充。
        避免 SSR 的非零值覆盖 JS 已正确提取的值。
        """
        if not self._ssr_stats:
            return
        merged = 0
        coll_filled = 0
        likes_filled = 0
        comments_filled = 0
        likes_upgraded = 0
        quality_downgraded = 0
        for n in notes:
            if not n.note_id:
                continue
            ssr = self._ssr_stats.get(n.note_id)
            if not ssr:
                continue
            fields_supplemented = []
            # 仅当笔记尚未有值时用 SSR 补充（不覆盖 JS 已提取的正确值）
            if not n.comments_count and ssr.get("comments_count") is not None and ssr["comments_count"] > 0:
                n.comments_count = ssr["comments_count"]
                comments_filled += 1
                fields_supplemented.append("comments")
            if not n.collections_count and ssr.get("collections_count") is not None and ssr["collections_count"] > 0:
                n.collections_count = ssr["collections_count"]
                coll_filled += 1
                fields_supplemented.append("collections")
            # 点赞：保留最大值（可能存在多条数据源不一致）
            if ssr.get("likes") and ssr["likes"] > (n.likes or 0):
                if n.likes == 0:
                    likes_filled += 1
                    fields_supplemented.append("likes")
                else:
                    likes_upgraded += 1
                    fields_supplemented.append("likes(upgraded)")
                n.likes = ssr["likes"]
            if not n.collected_at and ssr.get("collected_at"):
                n.collected_at = ssr["collected_at"]
                fields_supplemented.append("collected_at")
            merged += 1
            # SSR 补充后重新校验并更新 data_quality
            if fields_supplemented:
                old_quality = n.data_quality
                n.likes, n.comments_count, n.collections_count, n.data_quality = \
                    self._validate_interaction_data(n.likes, n.comments_count, n.collections_count)
                if old_quality and old_quality != n.data_quality:
                    quality_downgraded += 1
                logger.info("SSR 补充 [%s]: %s (quality: %s→%s)",
                           n.note_id[:12], ",".join(fields_supplemented),
                           old_quality or "none", n.data_quality)
        if merged:
            logger.warning("SSR stats 合并完成: %d/%d 条笔记 (likes_filled=%d, comments_filled=%d, coll_filled=%d, likes_upgraded=%d, quality_downgraded=%d)",
                          merged, len(notes), likes_filled, comments_filled, coll_filled, likes_upgraded, quality_downgraded)
        # Debug: check _ssr_stats content for collections_count
        nonzero_coll = sum(1 for s in self._ssr_stats.values() if s.get("collections_count", 0))
        if nonzero_coll:
            logger.warning("SSR stats 中有 %d 条笔记含非零 collections_count", nonzero_coll)
            for nid, s in self._ssr_stats.items():
                if s.get("collections_count", 0):
                    logger.warning("  SSR coll: note=%s likes=%s coll=%s", nid[:12], s.get("likes"), s.get("collections_count"))

    # ── API 直接提取（绕过页面重定向） ────────────────

    def _api_fetch_interaction_data(self, note_id: str) -> dict | None:
        """通过当前浏览器上下文调用小红书 API 获取笔记互动数据

        利用已登录的浏览器 cookies/session，通过 fetch() 直接调用
        小红书内部 API 获取笔记的完整 interactInfo（含 collectedCount），
        完全绕过页面导航，避免被重定向到 /explore。

        尝试多个 API 端点：
          1. /api/sns/web/v1/feed?source_note_id=X  （主 feed 端点）
          2. /api/sns/web/v1/note/X                   （笔记详情端点）
          3. /api/sns/web/v1/note_info?note_id=X       （H5 笔记信息端点）

        Returns:
            {likes, comments, collects} | None
        """
        if not note_id:
            return None

        js = """
        async (noteId) => {
            const endpoints = [
                `/api/sns/web/v1/feed?source_note_id=${noteId}&page_size=1`,
                `/api/sns/web/v1/note/${noteId}`,
                `/api/sns/web/v1/note_info?note_id=${noteId}`,
            ];
            for (const url of endpoints) {
                try {
                    const resp = await fetch(url, {
                        credentials: 'include',
                        headers: {
                            'Accept': 'application/json, text/plain, */*',
                        },
                    });
                    if (!resp.ok) continue;
                    const data = await resp.json();

                    // 从各种可能的路径提取 interactInfo
                    const extractors = [
                        () => data?.data?.items?.[0]?.noteCard?.interactInfo,
                        () => data?.data?.items?.[0]?.noteCard?.interact_info,
                        () => data?.data?.items?.[0]?.interactInfo,
                        () => data?.data?.note?.interactInfo,
                        () => data?.data?.interactInfo,
                        () => data?.data?.interact_info,
                        () => data?.items?.[0]?.noteCard?.interactInfo,
                        () => data?.note?.interactInfo,
                        () => data?.note?.interact_info,
                        () => data?.interactInfo,
                        () => data?.interact_info,
                    ];
                    let info = null;
                    for (const fn of extractors) {
                        try { const r = fn(); if (r) { info = r; break; } } catch(e) {}
                    }
                    if (info) {
                        const likes = parseInt(info.likedCount) || parseInt(info.liked_count) || 0;
                        const comments = parseInt(info.commentCount) || parseInt(info.comment_count) || 0;
                        const collects = parseInt(info.collectedCount) || parseInt(info.collected_count) || 0;
                        if (likes || comments || collects) {
                            return {likes, comments, collects, _src: url.split('?')[0].split('/').pop()};
                        }
                    }
                } catch(e) {}
            }
            return null;
        }
        """

        try:
            result = self.page.evaluate(js, note_id)
            if result and isinstance(result, dict):
                lk = result.get('likes', 0) or 0
                cm = result.get('comments', 0) or 0
                cl = result.get('collects', 0) or 0
                if lk or cm or cl:
                    src = result.get('_src', '?')
                    logger.warning("API_FETCH [%s]: likes=%d comments=%d collects=%d src=%s",
                                  note_id[:12], lk, cm, cl, src)
                    return {"likes": lk, "comments": cm, "collects": cl}
        except Exception as e:
            logger.debug("API fetch 互动数据获取失败: %s", e)
        return None

    def _apply_xsec_token(self, note: NoteItem):
        """构造带 xsec_token 的笔记 URL"""
        if not note.note_id:
            return
        token = self._xsec_tokens.get(note.note_id)
        if not token:
            return
        if not note.note_url:
            note.note_url = (
                f"https://www.xiaohongshu.com/explore/{note.note_id}"
                f"?xsec_token={token}&xsec_source=pc_feed"
            )
        elif 'xsec_token=' not in note.note_url:
            sep = '&' if '?' in note.note_url else '?'
            note.note_url = f"{note.note_url}{sep}xsec_token={token}&xsec_source=pc_feed"

    # ── 综合提取 ──────────────────────────────────

    def extract_all(self, user_id: str, fetch_content: bool = False,
                    max_content_notes: int = None,
                    note_delay: float = None,
                    extract_saved: bool = False,
                    extract_liked: bool = False,
                    max_api_backfill: int = 30) -> dict:
        """综合提取：资料 + 笔记列表 + 可选正文 + 可选收藏/点赞

        Args:
            user_id: 小红书号
            fetch_content: 是否获取笔记正文
            max_content_notes: 最多获取多少条笔记的正文（按点赞排序取前N）
            note_delay: 每条笔记间的间隔秒数（防封）
            extract_saved: 是否提取收藏笔记（在他人主页会获取登录账号自身的数据）
            extract_liked: 是否提取点赞笔记（在他人主页会获取登录账号自身的数据）
            max_api_backfill: SSR 合并后最多对多少条缺失收藏数的笔记进行 API 补充提取
        """
        if max_content_notes is None:
            max_content_notes = config.MAX_CONTENT_NOTES
        if note_delay is None:
            note_delay = config.NOTE_DELAY

        self._load(user_id)
        # 从页面原始 HTML 提取 xsec_token（在 parse_notes 之前执行，供 _attach_note_urls 使用）
        self._extract_xsec_from_page_state()
        body = self.page.inner_text("body")
        lines = [l.strip() for l in body.split("\n") if l.strip()]

        data = ProfileData(user_id=user_id, raw_text=body)
        self._parse_profile(data, lines)
        notes = self._parse_notes(lines)
        # 如果文本解析失败（页面结构变化），使用 SSR 数据中的笔记
        if not notes and self._state_notes:
            notes = self._state_notes[:]
            logger.info("文本解析未找到笔记，使用 SSR 数据 (%d 条)", len(notes))
        else:
            self._attach_note_urls(notes)
            notes = self._scroll_for_more(notes)
        # 确保滚动后所有笔记都有 xsec_token
        if self._xsec_tokens:
            for n in notes:
                self._apply_xsec_token(n)

        content_fetched_count = 0

        # 用 SSR API 数据填充 DOM 提取失败的统计数据
        self._merge_ssr_stats(notes)

        # ── API 补充提取：对缺失收藏数且未加载详情页的笔记进行 API 提取 ──
        if max_api_backfill > 0:
            need_api = [n for n in notes
                       if n.note_id and not n.note_loaded and not n.collections_count]
            if need_api:
                # 按点赞排序，优先补充高热笔记
                need_api.sort(key=lambda n: n.likes, reverse=True)
                backfill_targets = need_api[:max_api_backfill]
                logger.info("API 补充提取: %d 条笔记缺失收藏数，将补充 %d 条",
                           len(need_api), len(backfill_targets))
                for i, note in enumerate(backfill_targets):
                    try:
                        api_stats = self._api_fetch_interaction_data(note.note_id)
                        if api_stats:
                            lk = api_stats.get('likes', 0)
                            cm = api_stats.get('comments', 0)
                            cl = api_stats.get('collects', 0)
                            # 只补充缺失的字段
                            if lk and not note.likes:
                                note.likes = lk
                            if cm and not note.comments_count:
                                note.comments_count = cm
                            if cl and not note.collections_count:
                                note.collections_count = cl
                                logger.warning("API 补充 [%s/%d]: note=%s coll=%d",
                                              i + 1, len(backfill_targets), note.note_id[:12], cl)
                            note.likes, note.comments_count, note.collections_count, note.data_quality = \
                                self._validate_interaction_data(note.likes, note.comments_count, note.collections_count)
                    except Exception as e:
                        logger.warning("API 补充失败 [%s]: %s", note.note_id[:12], e)
                    time.sleep(self._human_delay(config.API_BACKFILL_DELAY, jitter=0.3))  # 短间隔防限

        # ── 提取收藏笔记 ──
        saved_notes = []
        if extract_saved:
            logger.info("开始提取收藏笔记...")
            saved_notes = self._extract_tab_notes("收藏")
            data.saved_notes = saved_notes
            logger.info("提取到 %d 条收藏笔记", len(saved_notes))

        # ── 提取点赞笔记 ──
        liked_notes = []
        if extract_liked:
            logger.info("开始提取点赞笔记...")
            liked_notes = self._extract_tab_notes("点赞")
            data.liked_notes = liked_notes
            logger.info("提取到 %d 条点赞笔记", len(liked_notes))

        return {
            "profile": asdict(data),
            "notes": [asdict(n) for n in notes],
            "notes_count": len(notes),
            "content_fetched_count": content_fetched_count,
            "saved_notes": [asdict(n) for n in saved_notes],
            "saved_notes_count": len(saved_notes),
            "liked_notes": [asdict(n) for n in liked_notes],
            "liked_notes_count": len(liked_notes),
        }
