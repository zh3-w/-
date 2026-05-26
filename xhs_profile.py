# -*- coding: utf-8 -*-
"""达人主页数据提取 — 资料 + 笔记列表"""
import random
import re
import time
import logging
from dataclasses import dataclass, field, asdict

import json

import config

logger = logging.getLogger("xhs_profile")


class NotePageRedirectError(Exception):
    """笔记页导航时发生重定向（xsec_token 过期/无效）"""
    pass


# ── 中国城市数据库（用于从简介提取城市信息）──

# 省级行政区
CITY_DB_PROVINCES = {
    "北京", "上海", "天津", "重庆", "香港", "澳门",
}

# 地级市（含省会、计划单列市、主要地级市）
CITY_DB_PREFECTURE = {
    # 广东
    "广州", "深圳", "珠海", "汕头", "佛山", "韶关", "湛江", "肇庆", "江门",
    "茂名", "惠州", "梅州", "汕尾", "河源", "阳江", "清远", "东莞", "中山",
    "潮州", "揭阳", "云浮",
    # 浙江
    "杭州", "宁波", "温州", "嘉兴", "湖州", "绍兴", "金华", "衢州", "舟山",
    "台州", "丽水",
    # 江苏
    "南京", "无锡", "徐州", "常州", "苏州", "南通", "连云港", "淮安", "盐城",
    "扬州", "镇江", "泰州", "宿迁",
    # 福建
    "福州", "厦门", "莆田", "三明", "泉州", "漳州", "南平", "龙岩", "宁德",
    # 山东
    "济南", "青岛", "淄博", "枣庄", "东营", "烟台", "潍坊", "济宁", "泰安",
    "威海", "日照", "临沂", "德州", "聊城", "滨州", "菏泽",
    # 四川
    "成都", "自贡", "攀枝花", "泸州", "德阳", "绵阳", "广元", "遂宁", "内江",
    "乐山", "南充", "眉山", "宜宾", "广安", "达州", "雅安", "巴中", "资阳",
    # 湖北
    "武汉", "黄石", "十堰", "宜昌", "襄阳", "鄂州", "荆门", "孝感", "荆州",
    "黄冈", "咸宁", "随州",
    # 湖南
    "长沙", "株洲", "湘潭", "衡阳", "邵阳", "岳阳", "常德", "张家界", "益阳",
    "郴州", "永州", "怀化", "娄底",
    # 河南
    "郑州", "开封", "洛阳", "平顶山", "安阳", "鹤壁", "新乡", "焦作", "濮阳",
    "许昌", "漯河", "三门峡", "南阳", "商丘", "信阳", "周口", "驻马店",
    # 安徽
    "合肥", "芜湖", "蚌埠", "淮南", "马鞍山", "淮北", "铜陵", "安庆", "黄山",
    "滁州", "阜阳", "宿州", "六安", "亳州", "池州", "宣城",
    # 河北
    "石家庄", "唐山", "秦皇岛", "邯郸", "邢台", "保定", "张家口", "承德",
    "沧州", "廊坊", "衡水",
    # 江西
    "南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春",
    "抚州", "上饶",
    # 陕西
    "西安", "铜川", "宝鸡", "咸阳", "渭南", "延安", "汉中", "榆林", "安康", "商洛",
    # 辽宁
    "沈阳", "大连", "鞍山", "抚顺", "本溪", "丹东", "锦州", "营口", "阜新",
    "辽阳", "盘锦", "铁岭", "朝阳", "葫芦岛",
    # 山西
    "太原", "大同", "阳泉", "长治", "晋城", "朔州", "晋中", "运城", "忻州",
    "临汾", "吕梁",
    # 吉林
    "长春", "吉林", "四平", "辽源", "通化", "白山", "松原", "白城",
    # 黑龙江
    "哈尔滨", "齐齐哈尔", "鸡西", "鹤岗", "双鸭山", "大庆", "伊春", "佳木斯",
    "七台河", "牡丹江", "黑河", "绥化",
    # 广西
    "南宁", "柳州", "桂林", "梧州", "北海", "防城港", "钦州", "贵港", "玉林",
    "百色", "贺州", "河池", "来宾", "崇左",
    # 云南
    "昆明", "曲靖", "玉溪", "保山", "昭通", "丽江", "普洱", "临沧",
    # 贵州
    "贵阳", "六盘水", "遵义", "安顺", "毕节", "铜仁",
    # 甘肃
    "兰州", "嘉峪关", "金昌", "白银", "天水", "武威", "张掖", "平凉", "酒泉",
    "庆阳", "定西", "陇南",
    # 内蒙古
    "呼和浩特", "包头", "乌海", "赤峰", "通辽", "鄂尔多斯", "呼伦贝尔",
    "巴彦淖尔", "乌兰察布",
    # 新疆
    "乌鲁木齐", "克拉玛依", "吐鲁番", "哈密",
    # 西藏
    "拉萨", "日喀则",
    # 海南
    "海口", "三亚", "三沙", "儋州",
    # 宁夏
    "银川", "石嘴山", "吴忠", "固原", "中卫",
    # 青海
    "西宁", "海东",
    # 台湾
    "台北", "高雄", "台中", "台南", "基隆", "新竹", "嘉义",
    # 海外常用
    "首尔", "东京", "大阪", "京都", "曼谷", "新加坡", "纽约", "洛杉矶",
    "旧金山", "伦敦", "巴黎", "悉尼", "墨尔本", "多伦多", "温哥华",
}

# 省份简称到全称映射（用于识别"浙台州"类表达）
PROVINCE_SHORT_NAMES = {
    "京": "北京", "津": "天津", "沪": "上海", "渝": "重庆",
    "冀": "河北", "豫": "河南", "云": "云南", "辽": "辽宁",
    "黑": "黑龙江", "湘": "湖南", "皖": "安徽", "鲁": "山东",
    "新": "新疆", "苏": "江苏", "浙": "浙江", "赣": "江西",
    "鄂": "湖北", "桂": "广西", "甘": "甘肃", "晋": "山西",
    "蒙": "内蒙古", "陕": "陕西", "吉": "吉林", "闽": "福建",
    "黔": "贵州", "粤": "广东", "青": "青海", "藏": "西藏",
    "川": "四川", "琼": "海南", "宁": "宁夏",
}

# 全部城市名（合并）
ALL_CITIES = CITY_DB_PROVINCES | CITY_DB_PREFECTURE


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

    # ── 2. "省份+城市" 模式（如 "浙江台州"） ──
    for b in bio_buf:
        for province in CITY_DB_PROVINCES:
            for city in CITY_DB_PREFECTURE:
                if province + city in b:
                    return province + city

    # ── 3. "省份简称+城市" 模式（如 "浙台州" / "浙台"） ──
    for b in bio_buf:
        for short, province in PROVINCE_SHORT_NAMES.items():
            for city in CITY_DB_PREFECTURE:
                # 处理"浙台州" → "浙江台州"
                if short + city in b:
                    return province + city

    # ── 4. 逐行匹配城市名（按长度降序匹配，优先精确匹配） ──
    # 按城市名长度降序排序（避免"吉林"匹配city但实际是province）
    sorted_cities = sorted(ALL_CITIES, key=len, reverse=True)
    for b in bio_buf:
        # 只取简短行（城市标注通常不会很长）
        if len(b) > 20:
            continue
        for city in sorted_cities:
            if city in b:
                return city

    # ── 5. 从较长行中查找城市名 ──
    for b in bio_buf:
        if len(b) > 20:
            for city in sorted_cities:
                if city in b:
                    return city

    # ── 6. 回退到 IP 归属地 ──
    if ip_location:
        return ip_location

    return ""


@dataclass
class ProfileData:
    """达人主页公开资料"""
    user_id: str = ""
    nickname: str = ""
    xhs_id: str = ""
    bio: str = ""
    location: str = ""
    ip_location: str = ""
    followers: int = 0
    following: int = 0
    likes_received: int = 0
    tags: list[str] = field(default_factory=list)
    is_enterprise: bool = False
    raw_text: str = ""
    saved_notes: list["NoteItem"] = field(default_factory=list)
    liked_notes: list["NoteItem"] = field(default_factory=list)


@dataclass
class NoteItem:
    """笔记摘要"""
    title: str = ""
    author: str = ""
    likes: int = 0
    is_pinned: bool = False
    is_private: bool = False
    note_id: str = ""
    note_url: str = ""
    content: str = ""          # 正文内容
    images_count: int = 0      # 图片数
    comments_count: int = 0    # 评论数
    collections_count: int = 0 # 收藏数
    shares_count: int = 0      # 分享数
    collected_at: str = ""     # 发布时间
    note_loaded: bool = False  # 笔记详情页是否成功加载
    data_quality: str = ""     # 互动数据可信度: high/medium/low


NAV_LINES = {
    "创作中心", "业务合作", "发现", "直播", "发布", "通知", "我", "更多",
}
SECTION_TABS = {"笔记", "收藏", "点赞", "专辑", "文件"}
SKIP_LINES = NAV_LINES | SECTION_TABS | {
    "活动", "关注", "粉丝", "获赞与收藏", "置顶", "仅自己可见", "赞",
    "推荐", "穿搭", "美食", "彩妆", "影视", "职场", "情感", "家居",
    "游戏", "旅行", "健身",
}
# 笔记标题过滤模式：包含这些关键词的都不是真实笔记
NOISE_TITLE_PATTERNS = {
    "你还没有", "还没有任何", "暂无", "加载中", "没有更多",
    "收藏", "点赞", "笔记", "发现", "全部", "内容哦",
}
# 匹配 "笔记・2"、"文件・0" 这类 tab 计数字样
TAB_COUNT_RE = re.compile(r"^(笔记|收藏|点赞|专辑|文件)\s*[・·]\s*\d+$")
FOOTER_KEYWORDS = {"行吟信息", "沪ICP备", "©", "地址：", "电话：", "营业执照",
                   "增值电信", "医疗器械", "互联网药品", "违法不良",
                   "上海市", "网上有害", "自营经营者", "网络文化",
                   "个性化推荐", "网信算备"}


def _is_footer(line: str) -> bool:
    return any(k in line for k in FOOTER_KEYWORDS)


def _to_int(text: str) -> int:
    text = text.strip().replace(",", "").replace(" ", "")
    try:
        if "万" in text:
            return int(float(text.replace("万", "")) * 10000)
        if "亿" in text:
            return int(float(text.replace("亿", "")) * 100000000)
        # 仅匹配 ASCII 数字，避免 Unicode 数字导致 float() 解析失败
        m = re.search(r"[0-9]+(?:\.[0-9]+)?", text)
        return int(float(m.group())) if m else 0
    except (ValueError, TypeError):
        return 0


def _split_concatenated(val: int) -> tuple[int, int] | None:
    """尝试拆分粘合数值，如 6715 → (67, 15)"""
    s = str(val)
    m = re.match(r'^(\d+)(\d{2,3})$', s)
    if m:
        return (int(m.group(1)), int(m.group(2)))
    return None


class ProfileExtractor:
    """从达人主页提取公开数据"""

    def __init__(self, client):
        self.client = client
        self.page = client.page
        self._loaded_user_id = None
        self._xsec_tokens: dict[str, str] = {}
        self._state_notes: list[NoteItem] = []
        self._ssr_stats: dict[str, dict] = {}  # note_id → {likes, comments_count, collections_count, collected_at}
        self._setup_response_interceptor()

    # ── xsec_token 拦截 ────────────────────────────

    def _setup_response_interceptor(self):
        """拦截 API 响应，提取笔记 xsec_token

        在加载达人主页时，页面会通过 API 拉取笔记列表，
        响应中包含每个笔记的 xsec_token（防爬虫必备参数）。
        拦截后存入 _xsec_tokens 字典，供后续提取正文时使用。
        """
        def on_response(response):
            try:
                url = response.url
                if response.status != 200:
                    return
                # 只匹配笔记相关的 API 端点
                if not any(k in url for k in (
                    '/api/sns/web/v1/user_posted',
                    '/api/sns/web/v1/feed',
                    '/api/sns/h5/v1/note_info',
                    '/api/sns/web/v1/search/notes',
                    '/api/sns/web/v1/feed/',
                    '/api/sns/web/v1/note/',
                    '/api/sns/web/v2/feed',
                    '/api/sns/web/v2/note',
                    '/api/sns/web/v1/homefeed',
                    '/api/sns/web/v1/notes',
                    '/note/',
                )):
                    return
                ct = (response.headers.get('content-type') or '')
                if 'json' not in ct:
                    return
                data = response.json()
                captured = self._extract_xsec_tokens(data)
                if captured:
                    logger.debug("拦截到 %d 个 xsec_token (API: %s)", captured, url.split('?')[0][-40:])
                # Debug: log ALL intercepted API URLs (first 60 chars)
                ep = url.split('?')[0][-60:]
                logger.warning("API_HIT: %s status=%d ct=%s", ep, response.status, (response.headers.get('content-type') or '')[:30])
            except Exception:
                pass

        try:
            self.page.on("response", on_response)
            logger.info("xsec_token 响应拦截器已启动")
        except Exception as e:
            logger.warning("设置响应拦截器失败: %s", e)

    def _extract_xsec_tokens(self, data) -> int:
        """从 API 响应 JSON 中递归提取 xsec_token，返回本次新捕获的数量"""
        count = 0
        if isinstance(data, dict):
            nid = data.get('note_id') or data.get('noteId') or ''

            # 匹配含 note_id 的对象，提取 xsec_token + interact_info
            if nid:
                token = data.get('xsec_token') or data.get('xsecToken') or ''
                if token and nid not in self._xsec_tokens:
                    self._xsec_tokens[nid] = token
                    count += 1
                # 提取 interact_info（兼容 SSR __INITIAL_STATE__ 和 H5 note_info 格式）
                if data.get('interact_info') or data.get('interactInfo'):
                    self._capture_interact_info(nid, data)

            # 匹配 noteCard 格式（API /feed 响应格式）
            nc = data.get('noteCard') or data.get('note_card')
            if nc:
                nid = nc.get('noteId') or nc.get('note_id') or ''
                token = nc.get('xsecToken') or nc.get('xsec_token') or ''
                if nid and token and nid not in self._xsec_tokens:
                    self._xsec_tokens[nid] = token
                    count += 1
                if nid:
                    self._capture_interact_info(nid, nc)

            # 检查常见容器字段
            for key in ('items', 'notes', 'feeds', 'data'):
                if key in data:
                    count += self._extract_xsec_tokens(data[key])
            # 递归进所有 value
            for v in data.values():
                count += self._extract_xsec_tokens(v)
        elif isinstance(data, list):
            for item in data:
                count += self._extract_xsec_tokens(item)
        return count

    def _capture_interact_info(self, note_id: str, data: dict):
        """从 note 数据中提取互动信息存入 _ssr_stats

        SSR 提取可能先跑，但 SSR 数据可能缺失 interactInfo（如评论/收藏）。
        API 拦截器的数据更新、更完整，不应被 SSR 的空数据覆盖跳过。
        """
        interact = data.get('interactInfo') or data.get('interact_info') or {}
        col_at = (data.get('time') or data.get('collected_at') or '').strip()
        likes = interact.get('likedCount') or interact.get('liked_count') or 0
        comments = interact.get('commentCount') or interact.get('comment_count') or 0
        collects = interact.get('collectedCount') or interact.get('collected_count') or 0
        if not (likes or comments or collects or col_at):
            return
        if note_id in self._ssr_stats:
            # SSR 已有条目，但可能为空；用 API 数据补充
            old = self._ssr_stats[note_id]
            if likes and likes > (old.get("likes") or 0):
                old["likes"] = likes
            if comments and not old.get("comments_count"):
                old["comments_count"] = comments
            if collects and not old.get("collections_count"):
                old["collections_count"] = collects
                logger.warning("CAPTURE: note=%s coll updated to %d (from API interceptor)", note_id[:12], collects)
            if col_at and not old.get("collected_at"):
                old["collected_at"] = col_at
        else:
            self._ssr_stats[note_id] = {
                "likes": likes,
                "comments_count": comments,
                "collections_count": collects,
                "collected_at": col_at,
            }
            if collects:
                logger.warning("CAPTURE: note=%s coll stored as %d (from API interceptor, new entry)", note_id[:12], collects)

    # ── xsec_token 备份提取：从原始 HTML 的 __INITIAL_STATE__ ──

    def _extract_xsec_from_page_state(self) -> int:
        """从原始 HTML 中提取 __INITIAL_STATE__，获取 xsec_token 和笔记元数据

        window.__INITIAL_STATE__ 在运行时被 Vue 3 reactive proxy 封装，
        通过 JS 访问字段为空。因此需要直接从 document 的 outerHTML 中提取原始 JSON。

        注意：SSR JSON 中包含 JS 特有的 "undefined" 值，标准 json 库无法解析，
        因此需要先在 JS 侧清洗、提取所需字段，再返回干净的 JSON。
        """
        count = 0
        try:
            # 在 JS 侧：提取 state → 替换 undefined → 提取笔记数据 → 返回干净 JSON
            results_json = self.page.evaluate("""
                () => {
                    const html = document.documentElement.outerHTML;
                    const idx = html.indexOf('__INITIAL_STATE__=');
                    if (idx < 0) return '[]';
                    const start = html.indexOf('{', idx);
                    if (start < 0) return '[]';
                    let depth = 0, inStr = false, esc = false;
                    let end = start;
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
                        const found = [];
                        // user.notes (达人主页)
                        // 实际结构是 2D 数组: [[stringified_json, ...], [stringified_json, ...]]
                        // 每个 stringified JSON 有 {id, noteCard: {noteId, xsec_token, displayTitle, interactInfo}}
                        const notes = state.user?.notes;
                        if (Array.isArray(notes)) {
                            for (const row of notes) {
                                if (Array.isArray(row)) {
                                    for (const item of row) {
                                        if (typeof item === 'string') {
                                            try {
                                                const obj = JSON.parse(item);
                                                const nc = obj.noteCard || obj;
                                                const nid = nc.noteId || obj.id || '';
                                                if (nid) {
                                                    found.push({
                                                        note_id: nid,
                                                        token: nc.xsecToken || nc.xsec_token || '',
                                                        title: nc.displayTitle || nc.title || '',
                                                        likes: parseInt(nc.interactInfo?.likedCount || nc.liked_count || 0),
                                                        comment_count: parseInt(nc.interactInfo?.commentCount || nc.comment_count || 0),
                                                        collect_count: parseInt(nc.interactInfo?.collectedCount || nc.collected_count || 0),
                                                        share_count: parseInt(nc.interactInfo?.shareCount || nc.share_count || 0),
                                                        author: nc.user?.nickname || '',
                                                        collected_at: nc.time || '',
                                                    });
                                                }
                                            } catch(e) {}
                                        } else if (item && typeof item === 'object' && item.noteCard) {
                                            // 非 stringified 格式（部分页面）
                                            const nc = item.noteCard;
                                            if (nc.note_id || nc.noteId) {
                                                found.push({
                                                    note_id: nc.note_id || nc.noteId,
                                                    token: nc.xsecToken || nc.xsec_token || '',
                                                    title: nc.display_title || nc.displayTitle || '',
                                                    likes: parseInt(nc.liked_count || nc.interactInfo?.likedCount || 0),
                                                    comment_count: parseInt(nc.comment_count || nc.interactInfo?.commentCount || 0),
                                                    collect_count: parseInt(nc.collected_count || nc.interactInfo?.collectedCount || 0),
                                                    share_count: parseInt(nc.share_count || nc.interactInfo?.shareCount || 0),
                                                    author: nc.user?.nickname || '',
                                                    collected_at: nc.time || '',
                                                });
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        // board.boardFeedsMap (收藏/专辑页面)
                        const feeds = state.board?.boardFeedsMap;
                        if (feeds && typeof feeds === 'object') {
                            Object.keys(feeds).forEach(k => {
                                const list = feeds[k];
                                if (Array.isArray(list)) {
                                    list.forEach(item => {
                                        const nc = item?.noteCard;
                                        if (nc && (nc.note_id || nc.noteId)) {
                                            found.push({
                                                note_id: nc.note_id || nc.noteId,
                                                token: nc.xsecToken || nc.xsec_token || '',
                                                title: nc.display_title || nc.displayTitle || '',
                                                likes: parseInt(nc.liked_count || nc.interactInfo?.likedCount || 0),
                                                comment_count: parseInt(nc.comment_count || nc.interactInfo?.commentCount || 0),
                                                collect_count: parseInt(nc.collected_count || nc.interactInfo?.collectedCount || 0),
                                                share_count: parseInt(nc.share_count || nc.interactInfo?.shareCount || 0),
                                                author: nc.user?.nickname || '',
                                                collected_at: nc.time || '',
                                            });
                                        }
                                    });
                                }
                            });
                        }
                        // search results (搜索页面)
                        const search = state.search;
                        if (search) {
                            for (const key of ['notes', 'items']) {
                                const arr = search[key];
                                if (Array.isArray(arr)) {
                                    arr.forEach(item => {
                                        const nc = item?.noteCard || item;
                                        const nid = nc.note_id || nc.noteId || nc.id || '';
                                        if (nid) {
                                            found.push({
                                                note_id: nid,
                                                token: nc.xsecToken || nc.xsec_token || '',
                                                title: nc.display_title || nc.displayTitle || '',
                                                likes: parseInt(nc.liked_count || nc.interactInfo?.likedCount || 0),
                                                comment_count: parseInt(nc.comment_count || nc.interactInfo?.commentCount || 0),
                                                collect_count: parseInt(nc.collected_count || nc.interactInfo?.collectedCount || 0),
                                                share_count: parseInt(nc.share_count || nc.interactInfo?.shareCount || 0),
                                                author: nc.user?.nickname || '',
                                                collected_at: nc.time || '',
                                            });
                                        }
                                    });
                                }
                            }
                        }
                        return JSON.stringify(found);
                    } catch(e) {
                        return JSON.stringify({error: e.message});
                    }
                }
            """)
            if not results_json or results_json in ('[]', '{}'):
                logger.debug("未从 __INITIAL_STATE__ 提取到数据")
                return 0
            if results_json.startswith('{"error"'):
                err_info = json.loads(results_json)
                logger.debug("JS 解析 state 失败: %s", err_info.get('error', ''))
                return 0

            items = json.loads(results_json)
            # 同时存入 xsec_token 和笔记元数据
            self._state_notes = []
            for it in items:
                nid = it.get('note_id', '')
                token = it.get('token', '')
                if nid and token and nid not in self._xsec_tokens:
                    self._xsec_tokens[nid] = token
                    count += 1
                if nid:
                    # 构建 NoteItem
                    note = NoteItem(
                        note_id=nid,
                        title=it.get('title', ''),
                        author=it.get('author', ''),
                        likes=it.get('likes', 0),
                        comments_count=it.get('comment_count', 0),
                        collections_count=it.get('collect_count', 0),
                        shares_count=it.get('share_count', 0),
                        collected_at=it.get('collected_at', ''),
                    )
                    self._apply_xsec_token(note)
                    self._state_notes.append(note)
                    # 同步存入 SSR stats 映射表（用于后续合并到文本解析的笔记）
                    self._ssr_stats[nid] = {
                        "likes": it.get('likes', 0),
                        "comments_count": it.get('comment_count', 0),
                        "collections_count": it.get('collect_count', 0),
                        "collected_at": it.get('collected_at', ''),
                    }

            if count:
                logger.info("从原始 HTML __INITIAL_STATE__ 提取到 %d 个 xsec_token, %d 条笔记",
                            count, len(self._state_notes))
        except Exception as e:
            logger.debug("从原始 HTML 提取失败: %s", e)
        return count

    def _apply_xsec_token(self, note):
        """为笔记的 note_url 注入 xsec_token"""
        if not note.note_id:
            return
        token = self._xsec_tokens.get(note.note_id)
        if not token:
            return
        # 检查 URL 是否已包含 token
        if note.note_url and 'xsec_token=' in note.note_url:
            return
        note.note_url = (
            f"https://www.xiaohongshu.com/explore/{note.note_id}"
            f"?xsec_token={token}&xsec_source=pc_feed"
        )

    # ── 页面加载 ──────────────────────────────────

    def _load(self, user_id: str):
        """确保当前页面是指定用户的主页"""
        if self._loaded_user_id == user_id:
            return

        # 尝试带 token 的方式访问
        if self.client.goto_profile(user_id):
            self._loaded_user_id = user_id
            time.sleep(1)
            return

        # 备用：从当前页面找 profile 链接直接访问
        logger.info("尝试从页面提取 profile 链接...")
        try:
            # 先回到首页
            self.page.goto("https://www.xiaohongshu.com",
                           wait_until="domcontentloaded", timeout=30000)
            time.sleep(3)

            # 方法1: 找 profile 链接
            profile_links = self.page.query_selector_all(
                'a[href*="/user/profile/"]'
            )
            for link in profile_links:
                href = link.get_attribute("href") or ""
                if link.is_visible():
                    link.click(force=True)
                    time.sleep(3)
                    self._loaded_user_id = user_id
                    logger.info("通过 profile 链接进入主页")
                    return

            # 方法2: 找用户头像点击
            for sel in ("text=我", "[class*=avatar]", "[class*=user] img",
                        "a[class*=user]", "div[class*=user-info]"):
                try:
                    el = self.page.query_selector(sel)
                    if el and el.is_visible():
                        el.click(force=True)
                        time.sleep(3)
                        if "user/profile" in self.page.url:
                            self._loaded_user_id = user_id
                            logger.info("通过 '%s' 进入主页", sel)
                            return
                except Exception:
                    continue

        except Exception as e:
            logger.warning("导航到个人主页失败: %s", e)

        raise RuntimeError(f"无法访问用户 {user_id} 的主页")

    # ── 资料提取 ──────────────────────────────────

    def extract_profile(self, user_id: str) -> ProfileData:
        self._load(user_id)
        body = self.page.inner_text("body")
        lines = [l.strip() for l in body.split("\n") if l.strip()]
        data = ProfileData(user_id=user_id, raw_text=body)
        self._parse_profile(data, lines)
        return data

    @staticmethod
    def _parse_profile(data: ProfileData, lines: list[str]):
        """从文本行解析资料字段"""
        # 找到笔记列表起始位置
        notes_start = len(lines)
        for i, line in enumerate(lines):
            if line == "笔记" and i > 2:
                notes_start = i
                break

        profile_lines = lines[:notes_start]
        content = [l for l in profile_lines
                   if l not in NAV_LINES and not _is_footer(l) and l != "更多"]

        for i, line in enumerate(content):
            if "小红书号：" in line:
                data.xhs_id = line.replace("小红书号：", "").strip()
            elif "IP属地：" in line:
                data.ip_location = line.replace("IP属地：", "").strip()

            if i + 1 < len(content):
                nl = content[i + 1]
                v = _to_int(line)
                if v > 0:
                    if nl == "关注":
                        data.following = v
                    elif nl == "粉丝":
                        data.followers = v
                    elif nl == "获赞与收藏":
                        data.likes_received = v

        # 昵称和简介
        bio_buf = []
        for line in content:
            if (line.startswith("小红书号") or line.startswith("IP属地")
                    or line in NAV_LINES or line == "更多"
                    or _is_footer(line) or line in {"关注", "粉丝", "获赞与收藏"}
                    or line.replace(",", "").replace(".", "").isdigit()
                    or re.match(r"^[\d.]+[万亿]$", line)
                    # 过滤通知角标（如 "99+"、"3+" 等）
                    or re.match(r"^\d+\+$", line)
                    # 过滤纯数字 + 单位（如 "100篇"）
                    or re.match(r"^\d+篇$", line)):
                continue
            if not data.nickname:
                data.nickname = line
            else:
                bio_buf.append(line)

        # 分离 location 和 bio
        data.location = _extract_city_from_bio(bio_buf, data.ip_location)
        for b in bio_buf:
            if b not in (data.location or "", data.nickname or ""):
                data.bio = (data.bio + " / " + b) if data.bio else b

    # ── 笔记提取 ──────────────────────────────────

    def extract_notes(self, user_id: str) -> list[NoteItem]:
        self._load(user_id)
        body = self.page.inner_text("body")
        lines = [l.strip() for l in body.split("\n") if l.strip()]
        notes = self._parse_notes(lines)
        self._attach_note_urls(notes)
        notes = self._scroll_for_more(notes)
        return notes

    def _attach_note_urls(self, notes: list[NoteItem]):
        """从页面中提取笔记链接并匹配到对应的 NoteItem"""
        if not notes:
            return
        note_links = self.page.query_selector_all('a[href*="/explore/"]')
        url_map = {}
        for link in note_links:
            href = link.get_attribute("href") or ""
            m = re.search(r"/explore/([a-f0-9]+)", href)
            if m:
                nid = m.group(1)
                if nid not in url_map:
                    full = href if href.startswith("http") else f"https://www.xiaohongshu.com{href}"
                    url_map[nid] = full

        matched = 0
        for note in notes:
            nid_found = None
            # 用标题去匹配 URL 顺序（DOM 顺序 = 笔记列表顺序）
            for nid, url in list(url_map.items()):
                if not any(n.note_id == nid for n in notes):
                    note.note_id = nid
                    note.note_url = url
                    matched += 1
                    break
        # 如果还有笔记没有匹配到 URL（notes 数量多于 url_map）
        if matched < len(notes) and url_map:
            url_items = list(url_map.items())
            for i in range(matched, min(len(notes), len(url_items))):
                notes[i].note_id = url_items[i][0]
                notes[i].note_url = url_items[i][1]
                matched += 1

        # 注入 xsec_token（覆盖为带 token 的完整 URL）
        for note in notes:
            self._apply_xsec_token(note)

    @staticmethod
    def _parse_notes(lines: list[str], tab_name: str = "笔记") -> list[NoteItem]:
        """解析指定 tab 的笔记列表

        Args:
            lines: 页面文本行列表
            tab_name: 标签页名称（"笔记"/"收藏"/"点赞"），用于定位 feed 起始行
        """
        # 找到对应 tab 的 feed 起始行
        feed_start = None
        for i, line in enumerate(lines):
            if line == tab_name and i > 2:
                feed_start = i + 1
                break
        if feed_start is None:
            return []

        # 截取 feed 区，到 footer 前
        feed = []
        for line in lines[feed_start:]:
            if _is_footer(line):
                break
            feed.append(line)

        notes = []
        i = 0
        while i < len(feed):
            line = feed[i]
            # 跳过干扰行
            if (line in SKIP_LINES or _is_footer(line) or TAB_COUNT_RE.match(line)
                    or line.replace(",", "").replace(".", "").isdigit()
                    or line.startswith("http") or "：" in line
                    or len(line) > 120 or len(line) < 2
                    or any(p in line for p in NOISE_TITLE_PATTERNS)):
                i += 1
                continue

            if i + 1 < len(feed):
                nx = feed[i + 1]
                if (nx not in SKIP_LINES and not _is_footer(nx)
                        and not nx.startswith("http") and "：" not in nx
                        and len(nx) < 30
                        and not nx.replace(",", "").isdigit()
                        and not any(p in nx for p in NOISE_TITLE_PATTERNS)):
                    note = NoteItem(title=line, author=nx)
                    if i > 0 and feed[i - 1] == "置顶":
                        note.is_pinned = True
                    if i > 0 and feed[i - 1] == "仅自己可见":
                        note.is_private = True
                    # 点赞数
                    if i + 2 < len(feed):
                        lv = _to_int(feed[i + 2])
                        if lv > 0:
                            note.likes = lv
                    notes.append(note)
                    i += 2
                    continue
            i += 1
        return notes

    def _scroll_for_more(self, notes: list[NoteItem], max_scrolls=5,
                         tab_name: str = "笔记") -> list[NoteItem]:
        """随机化滚动加载更多笔记（模拟人类行为）

        滚动特征：
          - 步长随机 200-800px（非固定 1200px）
          - 间隔随机 3-8 秒（非固定 2 秒）
          - 30% 概率向上回滚 100-300px（"回头再看"）
          - 总滚动次数在 4-8 次间随机
          - 每次滚动后随机鼠标移动
        """
        scroll_count = random.randint(4, 8)  # 随机滚动次数
        logger.info("开始滚动加载（计划 %d 次，随机步长/间隔）", scroll_count)

        seen = {n.title for n in notes}
        for _ in range(scroll_count):
            # 随机步长
            scroll_px = random.randint(200, 800)
            self.page.evaluate(f"window.scrollBy(0, {scroll_px})")

            # 随机间隔 3-8 秒
            delay = random.uniform(3.0, 8.0)
            time.sleep(delay)

            # 30% 概率向上回滚（模拟"回头再看看"）
            if random.random() < 0.3:
                back_px = random.randint(100, 300)
                self.page.evaluate(f"window.scrollBy(0, -{back_px})")
                time.sleep(random.uniform(1.0, 2.0))

            # 随机鼠标移动
            try:
                vp = self.page.viewport_size
                if vp:
                    mx = random.randint(100, vp['width'] - 100)
                    my = random.randint(100, vp['height'] - 100)
                    self.page.mouse.move(mx, my, steps=random.randint(5, 12))
            except Exception:
                pass

            # 解析新出现的笔记
            body = self.page.inner_text("body")
            lines = [l.strip() for l in body.split("\n") if l.strip()]
            new_notes = self._parse_notes(lines, tab_name=tab_name)
            added = 0
            for n in new_notes:
                if n.title not in seen:
                    self._apply_xsec_token(n)
                    notes.append(n)
                    seen.add(n.title)
                    added += 1
            if added == 0:
                logger.debug("滚动 %d 次后无新笔记，提前停止", _ + 1)
                break
        # 重新匹配 URL
        self._attach_note_urls(notes)
        return notes

    # ── Tab 切换 ──────────────────────────────────────

    def _switch_to_tab(self, tab_name: str) -> bool:
        """切换到指定 tab（收藏/点赞）

        Args:
            tab_name: 标签页名称（"收藏"/"点赞"）

        Returns:
            True 表示切换成功，False 表示未找到 tab 或切换失败
        """
        try:
            tab = self.page.query_selector(f'text="{tab_name}"')
            if not tab:
                logger.warning("未找到 tab: %s", tab_name)
                return False
            tab.click(force=True)
            time.sleep(2)
            # 等待内容加载完成（检测"加载中"消失）
            try:
                self.page.wait_for_selector('text=加载中', state="hidden", timeout=5000)
            except Exception:
                pass
            logger.info("成功切换到 [%s] tab", tab_name)
            return True
        except Exception as e:
            logger.warning("切换 tab [%s] 失败: %s", tab_name, e)
            return False

    def _extract_tab_notes(self, tab_name: str) -> list[NoteItem]:
        """切换到指定 tab 并提取笔记列表

        注意：在他人主页点击"收藏"/"点赞"会导航到登录账号自身的数据。
        """
        if not self._switch_to_tab(tab_name):
            return []
        time.sleep(1)
        body = self.page.inner_text("body")
        lines = [l.strip() for l in body.split("\n") if l.strip()]
        notes = self._parse_notes(lines, tab_name=tab_name)
        self._attach_note_urls(notes)
        notes = self._scroll_for_more(notes, tab_name=tab_name)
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

    def _simulate_human_behavior(self):
        """模拟人类浏览行为（鼠标随机移动 + 小幅滚动 + 微暂停）

        在页面导航、点击等操作前调用，插入自然行为干扰。
        """
        try:
            vp = self.page.viewport_size
            if vp:
                w, h = vp['width'], vp['height']
                # 1. 鼠标随机移动到页面不同位置（带平滑步进）
                x = random.randint(100, w - 100)
                y = random.randint(100, h - 100)
                self.page.mouse.move(x, y, steps=random.randint(8, 20))

                # 2. 小幅随机滚动
                scroll_dir = random.choice([1, 1, 1, -1])  # 75% 向下, 25% 向上
                scroll_amt = random.randint(50, 300) * scroll_dir
                self.page.evaluate(f"window.scrollBy(0, {scroll_amt})")

                # 3. 微暂停（模拟"正在看"）
                pause = random.uniform(0.3, 1.2)
                time.sleep(pause)

                # 4. 再次移动鼠标（模拟阅读视线跟随）
                x2 = random.randint(100, w - 100)
                y2 = random.randint(100, h - 100)
                self.page.mouse.move(x2, y2, steps=random.randint(4, 10))
        except Exception:
            pass

    # ── 正文提取 ──────────────────────────────────

    def _check_note_redirect(self, note_id: str) -> bool:
        """检查当前页面是否被重定向到非笔记页

        Returns:
            True 表示当前页面对应期望的笔记页（无重定向）

        Raises:
            NotePageRedirectError: 检测到重定向
        """
        current = self.page.url
        if note_id not in current:
            logger.warning("笔记页重定向: 期望 %s, 实际 %s", note_id[:12], current.split('?')[0])
            raise NotePageRedirectError(
                f"笔记页重定向: note_id={note_id[:12]} url={current.split('?')[0]}"
            )
        return True

    def extract_note_content(self, note: NoteItem, delay: float = 3.0) -> NoteItem:
        """进入笔记详情页，提取正文、互动数据

        策略（重要：API 优先于页面导航）：
          1. 先通过 API fetch 获取互动数据（likes/comments/collects）— 绕过反爬重定向
          2. 再尝试页面导航获取正文内容 — 即使失败也已有了互动数据
          3. 若页面导航成功，用页面数据补充/验证 API 数据
        """
        if not note.note_id and not note.note_url:
            return note

        # 优先使用拦截到的 xsec_token 构造 URL
        self._apply_xsec_token(note)

        # ═══ 阶段 1: API 预提取（不依赖页面导航，绕过重定向） ═══
        api_stats = self._api_fetch_interaction_data(note.note_id)
        if api_stats:
            note.likes = api_stats.get('likes', 0)
            note.comments_count = api_stats.get('comments', 0)
            note.collections_count = api_stats.get('collects', 0)
            note.likes, note.comments_count, note.collections_count, note.data_quality = \
                self._validate_interaction_data(note.likes, note.comments_count, note.collections_count)
            logger.warning("NOTE [%s]: API 预提取 likes=%d comments=%d collects=%d",
                          note.note_id[:12], note.likes, note.comments_count, note.collections_count)

        was_on_profile = "user/profile" in self.page.url
        page_loaded = False

        # 模拟人类行为：随机鼠标移动 + 小延迟
        self._simulate_human_behavior()
        human_delay = self._human_delay(delay)

        # ═══ 阶段 2: 页面导航（获取正文内容） ═══
        # 方法1: 如果在个人主页，点击笔记链接（SPA 路由自动处理 xsec_token）
        if was_on_profile and note.note_id:
            try:
                link = self.page.query_selector(f'a[href*="/explore/{note.note_id}"]')
                if link:
                    # 鼠标移动到链接上再点击
                    box = link.bounding_box()
                    if box:
                        cx = box['x'] + box['width'] / 2
                        cy = box['y'] + box['height'] / 2
                        self.page.mouse.move(cx, cy, steps=random.randint(8, 20))
                        time.sleep(random.uniform(0.1, 0.4))
                    link.click(force=True, timeout=5000)
                    time.sleep(human_delay)
                    self._check_note_redirect(note.note_id)
                    body_text = self.page.inner_text("body")
                    page_loaded = "无法浏览" not in body_text and "404" not in self.page.url
                    if page_loaded:
                        logger.debug("点击笔记链接加载成功: %s", note.note_id[:12])
            except NotePageRedirectError:
                page_loaded = False
            except Exception:
                pass

        # 方法2: 直接 goto 笔记 URL（优先使用带 xsec_token 的）
        if not page_loaded:
            # 构造尝试列表：token URL → note_url → bare URL
            urls_to_try = []
            if note.note_url and 'xsec_token=' in note.note_url:
                urls_to_try.append(note.note_url)
            if note.note_id:
                token = self._xsec_tokens.get(note.note_id)
                if token:
                    tok_url = (
                        f"https://www.xiaohongshu.com/explore/{note.note_id}"
                        f"?xsec_token={token}&xsec_source=pc_feed"
                    )
                    if tok_url not in urls_to_try:
                        urls_to_try.append(tok_url)
                bare = f"https://www.xiaohongshu.com/explore/{note.note_id}"
                if bare not in urls_to_try:
                    urls_to_try.append(bare)

            for url in urls_to_try:
                try:
                    # 每次 goto 前模拟人类行为
                    self._simulate_human_behavior()
                    goto_delay = self._human_delay(delay, jitter=0.3)
                    self.page.goto(url, wait_until="domcontentloaded", timeout=config.PAGE_TIMEOUT)
                    time.sleep(goto_delay)
                    self._check_note_redirect(note.note_id)
                    body_text = self.page.inner_text("body")
                    if "无法浏览" not in body_text and "404" not in self.page.url:
                        page_loaded = True
                        logger.debug("goto 加载成功 (xsec_token=%s)", 'YES' if 'xsec_token=' in url else 'NO')
                        break
                except NotePageRedirectError:
                    continue
                except Exception:
                    continue

        if not page_loaded:
            # 页面加载失败，但 API 数据已经提取，只需标记并返回
            if not api_stats:
                logger.warning("笔记页加载失败且 API 也无数据: %s", note.note_id)
            note.note_loaded = False
            if was_on_profile:
                try:
                    self.page.go_back(wait_until="domcontentloaded", timeout=15000)
                except Exception:
                    pass
            return note

        note.note_loaded = True

        # URL 验证守卫：确认当前页面仍在笔记详情页（未被重定向）
        try:
            self._check_note_redirect(note.note_id)
        except NotePageRedirectError:
            # 页面被重定向，API 数据已在阶段 1 提取
            if not api_stats:
                # 阶段 1 可能没有 API 数据（如 note_id 为空），再试一次
                api_stats = self._api_fetch_interaction_data(note.note_id)
                if api_stats:
                    note.likes = api_stats.get('likes', 0)
                    note.comments_count = api_stats.get('comments', 0)
                    note.collections_count = api_stats.get('collects', 0)
                    note.likes, note.comments_count, note.collections_count, note.data_quality = \
                        self._validate_interaction_data(note.likes, note.comments_count, note.collections_count)
            logger.warning("提取前检测到重定向，跳过笔记提取: %s", note.note_id)
            note.note_loaded = False
            if was_on_profile:
                try:
                    self.page.go_back(wait_until="domcontentloaded", timeout=15000)
                except Exception:
                    pass
            return note

        try:
            body = self.page.inner_text("body")
            lines = [l.strip() for l in body.split("\n") if l.strip()]

            # 找到标题行位置（全程复用）— 模糊匹配
            title_idx = None
            clean_title = note.title.strip().rstrip("…").rstrip(".")
            for i, line in enumerate(lines):
                cl = line.strip().rstrip("…").rstrip(".")
                if cl == clean_title or cl.startswith(clean_title[:20]) or clean_title.startswith(cl[:20]):
                    title_idx = i
                    break

            # 正文一般在笔记标题下方、互动按钮上方
            content_lines = []
            stop_words = {"赞", "收藏", "评论", "分享", "关注", "更多", "笔记",
                          "推荐", "首页", "发现", "举报", "不感兴趣", "刚刚",
                          "分钟前", "小时前", "天前", "周前"}
            nav_keywords = {"创作中心", "业务合作", "更多", "发现", "直播", "发布", "通知"}
            if title_idx is not None:
                in_content = False
                for i, line in enumerate(lines):
                    if i == title_idx:
                        in_content = True
                        continue
                    if in_content:
                        if (line in stop_words or _is_footer(line) or line.startswith("http")
                                or line in nav_keywords or len(line) < 3):
                            continue
                        if line.replace(",", "").strip().isdigit() and len(line.strip()) < 10:
                            continue
                        if "：" in line and sum(1 for c in line if c == "：") >= 2:
                            continue
                        content_lines.append(line)
                note.content = "\n".join(content_lines).strip()[:2000]

            # 备用：标题行没找到时宽松提取（遇 footer 停止）
            if not note.content:
                seen = set()
                for l in lines:
                    if _is_footer(l):
                        break
                    if (l not in stop_words and l not in nav_keywords
                            and not l.startswith("http")
                            and len(l) > 3 and l not in seen
                            and not (l.replace(",", "").strip().isdigit() and len(l) < 10)):
                        seen.add(l)
                        content_lines.append(l)
                note.content = "\n".join(content_lines).strip()[:2000]

            # 提取互动数据（标题行附近区域）
            liked_val = collections_val = comments_val = shares_val = 0
            if title_idx is not None:
                scan_start = title_idx + 1
                scan_end = min(title_idx + 30, len(lines))  # 缩小扫描范围
                for i in range(scan_start, scan_end - 1):
                    val = _to_int(lines[i])
                    nxt = lines[i + 1]
                    if not (0 < val <= 999999 and len(lines[i]) < 12):
                        continue
                    # 检测数值粘合：val > 100000 时尝试拆分
                    if val > 100000:
                        parts = _split_concatenated(val)
                        if parts:
                            # 用拆分后的值匹配标签行
                            if nxt in ("赞", "点赞"):
                                liked_val = parts[0]
                            elif nxt == "收藏":
                                collections_val = parts[0]
                            elif nxt == "评论":
                                comments_val = parts[0]
                        continue  # 无论是否能拆分，原始大值都跳过
                    if nxt in ("赞", "点赞"):
                        liked_val = val
                    elif nxt == "收藏":
                        collections_val = val
                    elif nxt == "评论":
                        comments_val = val
                    elif nxt == "分享":
                        shares_val = val

            # 全局 fallback：仅当标题未找到时执行，遇 footer 停止
            if title_idx is None and (liked_val == 0 or comments_val == 0 or collections_val == 0):
                max_scan = min(len(lines), 300) - 1
                for i in range(max_scan):
                    if _is_footer(lines[i]):
                        break
                    val = _to_int(lines[i])
                    nxt = lines[i + 1]
                    if not (0 < val <= 999999 and len(lines[i]) < 12):
                        continue
                    if val > 100000:
                        parts = _split_concatenated(val)
                        if parts:
                            if nxt in ("赞", "点赞") and not liked_val:
                                liked_val = parts[0]
                            elif nxt == "收藏" and not collections_val:
                                collections_val = parts[0]
                            elif nxt == "评论" and not comments_val:
                                comments_val = parts[0]
                        continue
                    if nxt in ("赞", "点赞") and not liked_val:
                        liked_val = val
                    elif nxt == "收藏" and not collections_val:
                        collections_val = val
                    elif nxt == "评论" and not comments_val:
                        comments_val = val

            if liked_val:
                note.likes = liked_val
            if comments_val:
                note.comments_count = comments_val
            if collections_val:
                note.collections_count = collections_val
            if shares_val:
                note.shares_count = shares_val

            # 校验文本提取结果
            note.likes, note.comments_count, note.collections_count, _ = \
                self._validate_interaction_data(note.likes, note.comments_count, note.collections_count)

            # Debug: log where collections value came from
            if collections_val:
                logger.warning("NOTE [%s]: text_extract coll=%d likes=%d", note.note_id[:12] if note.note_id else '?', collections_val, liked_val)

            # JS 4-策略互动数据提取（重构版：多重后备 + 对比验证）
            try:
                js_stats = self._js_extract_interaction_data(note.note_id)
                if js_stats:
                    lv = js_stats.get('likes')
                    if lv and isinstance(lv, (int, float)) and lv > 0:
                        note.likes = int(lv)
                    cv = js_stats.get('comments')
                    if cv and isinstance(cv, (int, float)) and cv > 0:
                        note.comments_count = int(cv)
                    cv = js_stats.get('collects')
                    if cv and isinstance(cv, (int, float)) and cv > 0:
                        note.collections_count = int(cv)
                        logger.warning("NOTE [%s]: JS_found coll=%d (likes=%d, com=%d) src=%s",
                                    note.note_id[:12] if note.note_id else '?',
                                    note.collections_count, note.likes or 0, note.comments_count or 0,
                                    js_stats.get('_source', '?'))
                    # 校验 JS 提取结果
                    note.likes, note.comments_count, note.collections_count, _ = \
                        self._validate_interaction_data(note.likes, note.comments_count, note.collections_count)
            except Exception as e:
                logger.warning("NOTE [%s]: JS evaluate error: %s", note.note_id[:12] if note.note_id else '?', str(e)[:200])

            # 正则 fallback：逐行扫描"共 X 条评论/收藏"格式（仅在单行内匹配，避免跨行误抓）
            if not note.comments_count or not note.collections_count:
                for line in lines:
                    cl = line.lower()
                    # 评论：共 92 条评论 / 92 条评论 / 92 评论
                    comm_m = re.search(r'(\d[\d,]*)\s*条?\s*评论', cl)
                    if comm_m and not note.comments_count:
                        note.comments_count = int(comm_m.group(1).replace(",", ""))
                    # 收藏：优先匹配 "收藏夹 X" (收藏数在收藏夹之后)
                    # 然后匹配 "X 条收藏" 但排除 "收藏夹" (使用负向前瞻)
                    coll_m = re.search(r'收藏夹\s*(\d[\d,]*)', cl)
                    if not coll_m:
                        coll_m = re.search(r'(\d[\d,]*)\s*条?\s*收藏(?!夹)', cl)
                    if coll_m and not note.collections_count:
                        note.collections_count = int(coll_m.group(1).replace(",", ""))
                        logger.warning("NOTE [%s]: regex_fallback coll=%d", note.note_id[:12] if note.note_id else '?', note.collections_count)

            # 最终校验与质量评级
            note.likes, note.comments_count, note.collections_count, note.data_quality = \
                self._validate_interaction_data(note.likes, note.comments_count, note.collections_count)

            # 提取图片数
            imgs = self.page.query_selector_all(".carousel img, .swiper img, [class*=slide] img, .note-image img")
            note.images_count = len(imgs)

            # 提取发布时间（精确匹配，避免误抓标题/正文）
            for line in lines:
                cl = line.strip()
                # 只允许短行（日期行通常不超过 30 字符）
                if len(cl) > 30:
                    continue
                # 格式1: "2024年1月15日" — 必须同时包含年和月 或 月和日
                has_year = "年" in cl
                has_month = "月" in cl
                has_day = "日" in cl
                if (has_year and has_month) or (has_month and has_day):
                    # 纯度检查：去掉数字和日期关键词后，剩余字符应 <= 2（避免误抓正文）
                    leftover = re.sub(r'[\d年月日\-/]', '', cl).strip()
                    if len(leftover) <= 2 and not any(kw in cl for kw in ("创业", "笔记", "收藏", "粉丝", "关注", "点赞", "评论", "分享", "推荐", "首页", "发现")):
                        note.collected_at = cl
                        break
                # 格式2: "2024-01-15" 或 "2024/01/15" — 纯日期格式
                if re.match(r'^\d{4}[-/]\d{1,2}[-/]\d{1,2}$', cl):
                    note.collected_at = cl
                    break
                # 格式3: "1/4" "01-15" 等短日期（纯数字+分隔符，无其他字符）
                if re.match(r'^\d{1,2}[-/]\d{1,2}$', cl):
                    note.collected_at = cl
                    break

        except Exception as e:
            logger.warning("提取正文失败: %s — %s", note.note_url, e)

        return note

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

    # ── JS 4-策略互动数据提取 ─────────────────────────

    def _js_extract_interaction_data(self, note_id: str = "") -> dict | None:
        """4-策略 JS 互动数据提取（增强鲁棒性）

        策略 A: __INITIAL_STATE__ SSR 数据（最高优先级）
        策略 B: <meta name="description"> SEO 元数据
        策略 C: DOM count/num 元素暴力搜索 + 上下文推断角色
        策略 D: XPath 搜索标签文字附近的数字容器

        多策略对比验证：如果任一字段分歧 > 50%，取中位数。
        重定向页面返回 None。

        Returns:
            dict {likes, comments, collects} | None
            附加 _source 字段标记数据来源（A/B/C/D/median）
        """
        js = """
        (noteId) => {
            const S = {A: null, B: null, C: null, D: null};

            // ── Helper: get __INITIAL_STATE__ ──
            function getInitState() {
                // Prefer window global (always available after React mounts)
                if (window.__INITIAL_STATE__) return window.__INITIAL_STATE__;
                // Fallback: parse from inline script in raw HTML
                try {
                    const html = document.documentElement.outerHTML;
                    const idx = html.indexOf('__INITIAL_STATE__=');
                    if (idx < 0) return null;
                    const start = html.indexOf('{', idx);
                    let depth = 0, inStr = false, esc = false, end = start;
                    const maxLen = Math.min(start + 150000, html.length);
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
                    let raw = html.substring(start, end);
                    // Replace bare undefined with null (avoid Python \\b escaping issue)
                    raw = raw.replace(/undefined/g, 'null');
                    return JSON.parse(raw);
                } catch(e) { return null; }
            }

            // ── Strategy A: __INITIAL_STATE__ ──
            S.A = (() => {
                try {
                    const state = getInitState();
                    if (!state || !state.note) return null;
                    const note = state.note;

                    // Path 1: noteDetailMap[nid].note.interactInfo (主流)
                    if (note.noteDetailMap) {
                        const map = note.noteDetailMap;
                        // 优先按 noteId 匹配
                        if (noteId && map[noteId]) {
                            const obj = map[noteId];
                            if (obj && obj.note && obj.note.interactInfo) {
                                const inf = obj.note.interactInfo;
                                const l = parseInt(inf.likedCount) || 0;
                                const c = parseInt(inf.commentCount) || 0;
                                const cl = parseInt(inf.collectedCount) || 0;
                                if (l || c || cl) return {likes: l, comments: c, collects: cl};
                            }
                        }
                        // fallback: 第一个 key
                        const keys = Object.keys(map);
                        if (keys.length > 0) {
                            const obj = map[keys[0]];
                            if (obj && obj.note && obj.note.interactInfo) {
                                const inf = obj.note.interactInfo;
                                const l = parseInt(inf.likedCount) || 0;
                                const c = parseInt(inf.commentCount) || 0;
                                const cl = parseInt(inf.collectedCount) || 0;
                                if (l || c || cl) return {likes: l, comments: c, collects: cl};
                            }
                        }
                    }
                    // Path 2: note.interactInfo (直接路径)
                    if (note.interactInfo) {
                        const inf = note.interactInfo;
                        const l = parseInt(inf.likedCount) || 0;
                        const c = parseInt(inf.commentCount) || 0;
                        const cl = parseInt(inf.collectedCount) || 0;
                        if (l || c || cl) return {likes: l, comments: c, collects: cl};
                    }
                    // Path 3: state.noteDetail?.interactInfo
                    if (state.noteDetail && state.noteDetail.interactInfo) {
                        const inf = state.noteDetail.interactInfo;
                        const l = parseInt(inf.likedCount) || 0;
                        const c = parseInt(inf.commentCount) || 0;
                        const cl = parseInt(inf.collectedCount) || 0;
                        if (l || c || cl) return {likes: l, comments: c, collects: cl};
                    }
                    // Path 4: note.noteCard?.interactInfo
                    if (note.noteCard && note.noteCard.interactInfo) {
                        const inf = note.noteCard.interactInfo;
                        const l = parseInt(inf.likedCount) || 0;
                        const c = parseInt(inf.commentCount) || 0;
                        const cl = parseInt(inf.collectedCount) || 0;
                        if (l || c || cl) return {likes: l, comments: c, collects: cl};
                    }
                    return null;
                } catch(e) { return null; }
            })();

            // ── Strategy B: <meta name="description"> ──
            S.B = (() => {
                try {
                    const meta = document.querySelector('meta[name="description"]');
                    if (!meta || !meta.content) return null;
                    const c = meta.content;
                    const l = c.match(/(\\d+)\\s*赞/);
                    const cm = c.match(/(\\d+)\\s*评论/);
                    const cl = c.match(/(\\d+)\\s*收藏/);
                    if (l && cm && cl) {
                        return {
                            likes: parseInt(l[1]) || 0,
                            comments: parseInt(cm[1]) || 0,
                            collects: parseInt(cl[1]) || 0,
                        };
                    }
                    return null;
                } catch(e) { return null; }
            })();

            // ── Strategy C: Interact bar .left container direct extraction ──
            S.C = (() => {
                try {
                    // Find the interact bar .left container
                    const containers = document.querySelectorAll('.left, [class*="interact"], [class*="button"]');
                    let interactLeft = null;
                    for (const c of containers) {
                        const cls = (typeof c.className === 'string') ? c.className.toLowerCase() : '';
                        if (cls === 'left' || cls.startsWith('left ')) {
                            interactLeft = c;
                            break;
                        }
                    }
                    if (!interactLeft) return null;

                    // Extract numbers from children
                    const nums = [];
                    for (const el of interactLeft.children) {
                        const text = (el.textContent || '').trim();
                        const num = parseInt(text.replace(/,/g, ''));
                        if (!isNaN(num) && num >= 0 && num < 9999999) {
                            const cls = (typeof el.className === 'string') ? el.className.toLowerCase() : '';
                            nums.push({num, cls: cls.substring(0, 40)});
                        }
                    }
                    if (nums.length < 3) return null;

                    // Match by class patterns (preferred)
                    const like = nums.find(x => x.cls.includes('like') || x.cls.includes('zan'));
                    const collect = nums.find(x => x.cls.includes('collect') || x.cls.includes('star'));
                    const comment = nums.find(x => x.cls.includes('chat') || x.cls.includes('comment'));
                    if (like && collect && comment) {
                        return {likes: like.num, comments: comment.num, collects: collect.num};
                    }
                    // Positional fallback: likes, collects, comments
                    return {likes: nums[0].num, collects: nums[1].num, comments: nums[2].num};
                } catch(e) { return null; }
            })();

            // ── Strategy D: XPath label-text → parent number extraction ──
            S.D = (() => {
                try {
                    const found = {};
                    // Find number associated with a label element
                    const findNumberForLabel = (labelEl) => {
                        // Some pages: "67赞" within same element — extract leading digits
                        const ownText = (labelEl.textContent || '').trim();
                        const ownMatch = ownText.match(/^(\\d+)/);
                        if (ownMatch) return parseInt(ownMatch[1]);

                        // Next: parent's textContent may have leading number
                        const parent = labelEl.parentElement;
                        if (parent) {
                            const parentText = (parent.textContent || '').trim();
                            const parentMatch = parentText.match(/^(\\d+)/);
                            if (parentMatch) return parseInt(parentMatch[1]);

                            // Check siblings of parent
                            const gp = parent.parentElement;
                            if (gp) {
                                for (const sib of gp.children) {
                                    if (sib === parent) continue;
                                    const t = (sib.textContent || '').trim();
                                    if (/^\\d+$/.test(t.replace(/,/g, ''))) {
                                        const n = parseInt(t.replace(/,/g, ''));
                                        if (!isNaN(n) && n > 0 && n < 9999999) return n;
                                    }
                                }
                            }
                        }
                        return null;
                    };
                    // Exact match XPath: text()="X"
                    const queries = [
                        {xpath: '//*[text()="赞"]', role: 'likes'},
                        {xpath: '//*[text()="点赞"]', role: 'likes'},
                        {xpath: '//*[text()="收藏"]', role: 'collects'},
                        {xpath: '//*[text()="评论"]', role: 'comments'},
                    ];
                    for (const q of queries) {
                        if (found[q.role]) continue;
                        try {
                            const iter = document.evaluate(q.xpath, document, null,
                                XPathResult.FIRST_ORDERED_NODE_TYPE, null);
                            const node = iter.singleNodeValue;
                            if (!node) continue;
                            const n = findNumberForLabel(node);
                            if (n !== null) found[q.role] = n;
                        } catch(e) {}
                    }
                    if (found.likes && found.collects && found.comments) {
                        return {likes: found.likes, comments: found.comments, collects: found.collects};
                    }
                    return null;
                } catch(e) { return null; }
            })();

            return S;
        }
        """

        raw = self.page.evaluate(js, note_id)
        if not raw or not isinstance(raw, dict):
            return None

        # 收集非空策略结果
        valid = []
        for key in ('A', 'B', 'C', 'D'):
            r = raw.get(key)
            if r and isinstance(r, dict):
                lk = r.get('likes')
                cm = r.get('comments')
                cl = r.get('collects')
                if (isinstance(lk, (int, float)) and lk >= 0 and
                    isinstance(cm, (int, float)) and cm >= 0 and
                    isinstance(cl, (int, float)) and cl >= 0 and
                    (lk > 0 or cm > 0 or cl > 0)):
                    valid.append({
                        'likes': int(lk), 'comments': int(cm), 'collects': int(cl),
                        '_source': key,
                    })

        if not valid:
            return None

        if len(valid) == 1:
            return valid[0]

        # 多策略对比验证
        def _median(vals):
            s = sorted(vals)
            n = len(s)
            if n % 2 == 1:
                return s[n // 2]
            return (s[n // 2 - 1] + s[n // 2]) // 2

        likes_list = [v['likes'] for v in valid]
        comments_list = [v['comments'] for v in valid]
        collects_list = [v['collects'] for v in valid]

        def _has_divergence(values):
            mx = max(values)
            mn = min(values)
            diff = mx - mn
            if diff <= 3:  # 小幅度差异视为一致
                return False
            if mn == 0:
                return mx > 0
            return diff / mn > 0.5

        if (_has_divergence(likes_list) or
            _has_divergence(comments_list) or
            _has_divergence(collects_list)):
            median_result = {
                'likes': _median(likes_list),
                'comments': _median(comments_list),
                'collects': _median(collects_list),
                '_source': 'median:' + '+'.join(v['_source'] for v in valid),
            }
            logger.warning("JS 策略分歧 > 50%%，取中位数: likes=%s comments=%s collects=%s sources=%s",
                          likes_list, comments_list, collects_list,
                          [v['_source'] for v in valid])
            return median_result

        # 无显著分歧，返回最高优先级结果
        return valid[0]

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

    # ── 综合提取 ──────────────────────────────────

    def extract_all(self, user_id: str, fetch_content: bool = True,
                    max_content_notes: int = None,
                    note_delay: float = None,
                    extract_saved: bool = False,
                    extract_liked: bool = False,
                    max_api_backfill: int = 15) -> dict:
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

        # 提取正文（所有有 URL 的笔记都提，时间有限则先提点赞高的）
        content_fetched_count = 0
        if fetch_content and notes:
            notes_with_url = [n for n in notes if n.note_url]
            # 去重（按 note_id）
            seen_ids = set()
            unique_notes = []
            for n in notes_with_url:
                nid = n.note_id or n.title
                if nid not in seen_ids:
                    seen_ids.add(nid)
                    unique_notes.append(n)
            unique_notes.sort(key=lambda n: n.likes, reverse=True)
            target = unique_notes[:max_content_notes] if max_content_notes > 0 else unique_notes
            content_fetched_count = len(target)
            logger.info("开始提取 %d 条笔记正文...", content_fetched_count)
            for i, note in enumerate(target):
                logger.info("  [%d/%d] %s...", i + 1, len(target), note.title[:30])
                try:
                    self.extract_note_content(note, delay=note_delay)
                except Exception as e:
                    logger.warning("提取笔记正文异常: %s — %s", note.title[:20], e)
                # 随机化间隔防封（基准 delay 的 ±30%）
                actual_delay = self._human_delay(note_delay, jitter=0.3)
                time.sleep(actual_delay)
                logger.debug("笔记间隔 %.1fs", actual_delay)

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
