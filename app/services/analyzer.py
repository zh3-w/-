"""内容分析服务 — 基于采集数据分析达人内容"""
import json
import re
from collections import Counter

import jieba
from sqlalchemy.orm import Session

from app.config import ANALYSIS_TOP_N
from app.models import Account, Collection, ManualCollection, AnalysisResult

_EMOJI_PATTERN = re.compile(
    "[\U0001F000-\U0001FFFF\U00002000-\U00002BFF\U0000E000-\U0000FFFF]"
)


class Analyzer:
    """分析采集的数据，生成报告"""

    def __init__(self, db: Session):
        self.db = db

    def analyze_account(self, account_id: int) -> list[dict]:
        """对指定账号所有采集记录做分析，返回分析结果列表"""
        collections = (
            self.db.query(Collection)
            .filter(Collection.account_id == account_id)
            .order_by(Collection.collected_at.desc())
            .all()
        )
        if not collections:
            return []

        latest = collections[0]
        notes = json.loads(latest.notes_data) if latest.notes_data else []
        profile = json.loads(latest.profile_data) if latest.profile_data else {}

        results = []

        # 1. 内容关键词分析
        kw_result = self._analyze_content_keywords(notes, latest.id, account_id)
        if kw_result:
            results.append(kw_result)

        # 2. 互动分析
        engagement = self._analyze_engagement(notes, profile, latest.id, account_id)
        if engagement:
            results.append(engagement)

        # 3. 概览报告
        account = self.db.query(Account).filter(Account.id == account_id).first()
        account_nickname = account.nickname if account else ""
        summary = self._generate_summary(profile, notes, latest.id, account_id,
                                         account_nickname=account_nickname)
        if summary:
            results.append(summary)

        # 4. 发布时间分析
        pub_result = self._analyze_publishing_time(notes, latest.id, account_id)
        if pub_result:
            results.append(pub_result)

        # 5. 内容特征分析
        feature_result = self._analyze_content_features(notes, latest.id, account_id)
        if feature_result:
            results.append(feature_result)

        # 6. 互动趋势分析
        trend_result = self._analyze_engagement_trends(notes, latest.id, account_id)
        if trend_result:
            results.append(trend_result)

        # 7. 话题标签分析
        tag_result = self._analyze_hashtags(notes, latest.id, account_id)
        if tag_result:
            results.append(tag_result)

        return results

    def analyze_all(self) -> list[dict]:
        """分析所有活跃账号"""
        accounts = self.db.query(Account).filter(Account.status == "active").all()
        all_results = []
        for account in accounts:
            results = self.analyze_account(account.id)
            all_results.extend(results)
        return all_results

    def analyze_manual(self, manual_id: int) -> list[dict]:
        """分析指定手动采集记录（复用全部 7 种分析方法，account_id=-1 隔离）"""
        manual = self.db.query(ManualCollection).filter(ManualCollection.id == manual_id).first()
        if not manual:
            return []

        # 清除该记录之前的分析结果，支持重新分析
        self.db.query(AnalysisResult).filter(
            AnalysisResult.collection_id == manual_id,
            AnalysisResult.account_id == -1,
        ).delete()
        self.db.commit()

        notes = json.loads(manual.notes_data) if manual.notes_data else []
        profile = json.loads(manual.profile_data) if manual.profile_data else {}
        if not notes:
            return []

        results = []
        cid, aid = manual_id, -1

        kw = self._analyze_content_keywords(notes, cid, aid)
        if kw: results.append(kw)

        eng = self._analyze_engagement(notes, profile, cid, aid)
        if eng: results.append(eng)

        summary = self._generate_summary(profile, notes, cid, aid,
                                         account_nickname=manual.target_nickname or "")
        if summary: results.append(summary)

        pub = self._analyze_publishing_time(notes, cid, aid)
        if pub: results.append(pub)

        feat = self._analyze_content_features(notes, cid, aid)
        if feat: results.append(feat)

        trend = self._analyze_engagement_trends(notes, cid, aid)
        if trend: results.append(trend)

        tag = self._analyze_hashtags(notes, cid, aid)
        if tag: results.append(tag)

        return results

    def analyze_all_manual(self) -> list[dict]:
        """批量分析所有有笔记数据的手动采集记录"""
        manuals = self.db.query(ManualCollection).filter(
            ManualCollection.notes_data.isnot(None),
            ManualCollection.notes_data != "",
            ManualCollection.notes_data != "[]",
        ).all()
        all_results = []
        for manual in manuals:
            results = self.analyze_manual(manual.id)
            all_results.extend(results)
        return all_results

    def _save_result(self, collection_id: int, account_id: int,
                     result_type: str, data: dict) -> AnalysisResult:
        """保存分析结果"""
        result = AnalysisResult(
            collection_id=collection_id,
            account_id=account_id,
            result_type=result_type,
            result_data=json.dumps(data, ensure_ascii=False),
        )
        self.db.add(result)
        self.db.commit()
        self.db.refresh(result)
        return result

    def _analyze_content_keywords(self, notes: list[dict], collection_id: int,
                                  account_id: int) -> dict | None:
        """基于标题 + 正文做关键词提取，聚焦地区 + 探店品类"""
        if not notes:
            return None

        titles = [n.get("title", "") for n in notes if n.get("title")]
        if not titles:
            return None

        # ── 地区关键词（中国主要城市及区域）──
        LOCATION_WORDS = [
            # 直辖市
            "北京", "上海", "天津", "重庆",
            # 省会/副省级城市
            "广州", "深圳", "杭州", "成都", "武汉", "西安", "南京", "长沙",
            "沈阳", "大连", "青岛", "宁波", "厦门", "济南", "哈尔滨", "长春",
            "郑州", "合肥", "福州", "昆明", "贵阳", "南宁", "海口", "石家庄",
            "太原", "呼和浩特", "乌鲁木齐", "兰州", "西宁", "银川", "拉萨",
            # 热门城市
            "苏州", "无锡", "佛山", "东莞", "珠海", "中山", "惠州", "温州",
            "嘉兴", "绍兴", "泉州", "烟台", "威海", "洛阳", "桂林", "丽江",
            "大理", "三亚", "汕头", "九江", "扬州", "镇江", "南通", "徐州",
            "常州", "湖州", "金华", "台州", "漳州", "顺德", "涪陵",
            # 区域概念
            "江浙沪", "长三角", "珠三角", "大湾区", "北方", "南方",
            "东北", "西北", "西南", "江南",
            # 境外热门
            "香港", "澳门", "台北", "高雄", "东京", "大阪", "京都",
            "首尔", "济州岛", "曼谷", "清迈", "巴厘岛", "新加坡", "普吉岛",
        ]

        # ── 探店品类关键词 ──
        STORE_CATEGORIES = {
            "火锅": {"火锅", "麻辣烫", "串串", "打边炉", "涮肉", "涮羊肉",
                     "毛肚", "冒菜", "九宫格", "重庆火锅", "四川火锅"},
            "烧烤/烤肉": {"烧烤", "烤肉", "烤串", "烧肉", "烤鱼", "烤鸭",
                         "烧鸟", "烤鸡", "新疆烤肉", "韩式烤肉", "日式烧肉"},
            "日料": {"日料", "寿司", "刺身", "居酒屋", "拉面", "鳗鱼饭",
                    "丼饭", "定食", "天妇罗", "三文鱼", "烧鸟"},
            "咖啡": {"咖啡", "拿铁", "美式", "手冲", "卡布奇诺", "冷萃",
                    "澳白", "dirty", "咖啡馆", "精品咖啡", "冰美式"},
            "奶茶/茶饮": {"奶茶", "果茶", "柠檬茶", "奶绿", "波霸", "茶饮",
                          "喜茶", "霸王茶姬", "奈雪", "古茗", "茶百道"},
            "川菜/湘菜": {"川菜", "湘菜", "酸菜鱼", "水煮鱼", "毛血旺",
                          "麻辣", "麻婆豆腐", "回锅肉"},
            "粤菜/港式": {"粤菜", "早茶", "茶餐厅", "烧腊", "煲仔饭",
                          "点心", "烧鹅", "叉烧", "云吞面"},
            "西餐/轻食": {"西餐", "牛排", "意面", "披萨", "沙拉", "轻食",
                          "brunch", "班尼迪克", "三明治"},
            "甜品/烘焙": {"甜品", "蛋糕", "冰淇淋", "面包", "烘焙",
                          "舒芙蕾", "可颂", "马卡龙", "泡芙", "提拉米苏"},
            "酒吧/小酒馆": {"酒吧", "清吧", "小酒馆", "精酿", "鸡尾酒",
                            "威士忌", "微醺", "啤酒"},
            "韩餐": {"韩餐", "韩料", "炸鸡", "泡菜", "韩国料理", "韩式"},
            "东南亚菜": {"泰餐", "越南粉", "冬阴功", "东南亚", "咖喱",
                         "新加坡", "海南鸡饭"},
            "小吃/夜市": {"小吃", "夜市", "路边摊", "大排档", "街边",
                          "小吃街", "庙会"},
            "中餐/家常": {"中餐", "家常菜", "私房菜", "本帮菜", "江浙菜",
                          "鲁菜", "徽菜", "东北菜"},
            "自助餐": {"自助餐", "放题", "自助", "all you can eat"},
            "粉面/主食": {"米粉", "米线", "螺蛳粉", "热干面", "炸酱面",
                          "拌面", "河粉", "凉皮", "刀削面"},
        }

        # ── 扩展停用词 ──
        STOP_WORDS = {
            # 基础停用词
            "的", "了", "是", "在", "我", "有", "和", "就", "不", "人",
            "都", "一", "个", "上", "也", "很", "到", "说", "要", "去",
            "你", "会", "着", "看", "好", "自己", "这", "他", "她",
            "它", "那", "为", "与", "及", "但", "可", "被", "把", "让",
            "对", "从", "能", "做", "想", "还", "而", "或", "所", "等",
            "之", "么", "吧", "吗", "呢", "啊", "哦", "嗯", "哇", "哈",
            "呀", "啦", "嘿", "噢",
            # 常见无意义词
            "我们", "欢迎", "回复", "展开",
            "可以", "真的", "什么", "喜欢", "因为", "所以", "但是", "如果",
            "虽然", "然后", "非常", "特别", "比较", "觉得", "这个", "那个",
            "不是", "就是", "还是", "只是", "已经", "可能", "没有",
            "一些", "有点", "一直", "一起", "一下", "东西",
            "大家", "小时", "分钟", "一次", "之后", "之前", "今天", "明天",
            "昨天", "最后", "开始", "发现", "知道", "看到", "听到", "拿到",
            "不会", "不要", "不能", "怎么", "为什么",
            "直接", "完全", "感觉", "再来", "每次", "很多",
            "一定", "两个", "一家", "每个", "哪些",
            "成为", "进行", "通过", "使用", "进入", "选择", "提供",
            "还有", "又来", "全是", "必须", "应该", "需要",
            "晚上", "中午", "早上", "下午", "时候", "位置", "地方",
            "朋友", "姐妹", "第一", "第二", "一个",
            "位于", "环境", "口味", "服务", "价格", "口感", "整体",
            "这家", "那家", "目前", "现在", "当时",
            "公里", "左右", "大概", "约", "附近",
            "算是", "知道", "听到",
            "作为", "其实", "的话", "来说",
            "以上", "以下", "之间", "之一", "所有", "全部",
            # 采集数据中常见的报错词 / UI 词
            "请求", "频繁", "稍后", "再试", "反馈", "评论",
            "问题", "情人节", "收藏", "本地", "推荐", "分享",
            "信息", "查看", "鼠标悬停", "Ta", "选择", "请输入",
            "置顶", "说点", "添加", "收藏夹", "编辑", "删除",
            "LIVE", "直播", "全新", "上线", "发布", "更新",
        }

        all_words = []
        title_store_scores = Counter()
        title_location_counts = Counter()

        # ---- 1. 标题处理 ----
        for title in titles:
            words = jieba.lcut(title)
            all_words.extend(words)

            # 匹配探店品类
            for cat, kws in STORE_CATEGORIES.items():
                if any(kw in title for kw in kws):
                    title_store_scores[cat] += 1

            # 匹配地区
            for loc in LOCATION_WORDS:
                if loc in title:
                    title_location_counts[loc] += 1

        # ---- 2. 正文处理（更高权重） ----
        has_content = any(n.get("content") for n in notes)
        content_store_scores = Counter()
        content_location_counts = Counter()

        if has_content:
            for n in notes:
                content = (n.get("content") or "").strip()
                if content:
                    words = jieba.lcut(content)
                    all_words.extend(words * 3)  # 正文词 x3 权重

                    for cat, kws in STORE_CATEGORIES.items():
                        if any(kw in content for kw in kws):
                            content_store_scores[cat] += 3

                    for loc in LOCATION_WORDS:
                        if loc in content:
                            content_location_counts[loc] += 3

        # ---- 3. 合并探店品类得分 ----
        store_scores = Counter()
        for cat in STORE_CATEGORIES:
            store_scores[cat] = title_store_scores.get(cat, 0) + content_store_scores.get(cat, 0)

        # ── 优先保留的领域词 ──
        domain_words = set(LOCATION_WORDS)
        for kws in STORE_CATEGORIES.values():
            domain_words.update(kws)

        import string
        _PUNCTUATION = set(string.punctuation + "…、。，？！：；""''【】《》～·「」『』—－")
        # 只含标点符号的 token
        def _is_punct_only(w: str) -> bool:
            return all(ch in _PUNCTUATION for ch in w)

        # ---- 4. 词频统计（双阈值策略） ----
        word_freq = Counter(all_words)
        keywords = []
        seen = set()

        for w, c in word_freq.most_common(ANALYSIS_TOP_N * 5):
            if len(keywords) >= ANALYSIS_TOP_N:
                break
            if w in STOP_WORDS or len(w) <= 1 or w.isdigit() or _is_punct_only(w):
                continue
            # 领域词（品类/地区）直接保留
            if w in domain_words:
                keywords.append({"word": w, "count": c})
                seen.add(w)
            # 非领域词：至少出现 2 次且未被同义领域词覆盖
            elif c >= 2 and w not in seen:
                keywords.append({"word": w, "count": c})
                seen.add(w)

        # ---- 5. 探店品类分布 ----
        total = sum(store_scores.values()) or 1
        categories = [
            {"category": cat, "count": cnt, "ratio": round(cnt / total * 100, 1)}
            for cat, cnt in store_scores.most_common() if cnt > 0
        ]

        # ---- 6. 地区分布 ----
        location_total = sum(title_location_counts.values()) or 1
        locations = [
            {"location": loc, "count": cnt, "ratio": round(cnt / location_total * 100, 1)}
            for loc, cnt in title_location_counts.most_common(15)
        ]

        # ---- 7. 输出 ----
        data = {
            "total_notes": len(notes),
            "has_content": has_content,
            "keywords": keywords,
            "categories": categories,
            "locations": locations,
        }
        self._save_result(collection_id, account_id, "content_keywords", data)
        return data

    def _analyze_engagement(self, notes: list[dict], profile: dict,
                            collection_id: int, account_id: int,
                            exclude_low_quality: bool = False) -> dict | None:
        """分析互动数据（点赞、评论、收藏、互动率等）

        Args:
            exclude_low_quality: 是否排除 data_quality="low" 的笔记
        """
        if not notes:
            return None

        if exclude_low_quality:
            filtered = [n for n in notes if n.get("data_quality") != "low"]
            n_low = len(notes) - len(filtered)
            if n_low:
                logger.info("互动分析: 排除 %d 条低质量笔记", n_low)
            notes = filtered
            if not notes:
                return None

        likes_list = [n.get("likes", 0) for n in notes]
        comments_list = [n.get("comments_count", 0) for n in notes]
        collects_list = [n.get("collections_count", 0) for n in notes]

        total_likes = sum(likes_list)
        total_comments = sum(comments_list)
        total_collects = sum(collects_list)
        avg_likes = round(total_likes / len(likes_list), 1) if likes_list else 0
        max_likes = max(likes_list) if likes_list else 0
        min_likes = min(likes_list) if likes_list else 0

        followers = profile.get("followers", 0) or 1
        engagement_rate = round(avg_likes / followers * 100, 2) if followers else 0

        # 热门笔记 TOP 5（按综合互动排序）
        def _engagement_score(n):
            return (n.get("likes", 0) * 1
                    + n.get("comments_count", 0) * 3
                    + n.get("collections_count", 0) * 2)

        sorted_notes = sorted(notes, key=_engagement_score, reverse=True)
        all_notes = [
            {
                "title": n.get("title", ""),
                "likes": n.get("likes", 0),
                "comments": n.get("comments_count", 0),
                "collections": n.get("collections_count", 0),
                "images": n.get("images_count", 0),
                "collected_at": n.get("collected_at", ""),
            }
            for n in sorted_notes
        ]

        # 有正文的笔记占比
        has_content_count = sum(1 for n in notes if n.get("content"))
        avg_images = round(
            sum(n.get("images_count", 0) for n in notes) / len(notes), 1
        ) if notes else 0

        data = {
            "total_notes": len(notes),
            "total_likes": total_likes,
            "total_comments": total_comments,
            "total_collects": total_collects,
            "avg_likes": avg_likes,
            "max_likes": max_likes,
            "min_likes": min_likes,
            "engagement_rate": engagement_rate,
            "followers": followers,
            "all_notes": all_notes,
            "avg_images": avg_images,
            "notes_with_content": has_content_count,
        }
        self._save_result(collection_id, account_id, "engagement", data)
        return data

    def _generate_summary(self, profile: dict, notes: list[dict],
                          collection_id: int, account_id: int,
                          account_nickname: str = "") -> dict | None:
        """生成达人概览报告"""
        # 优先使用采集到的昵称，无效时回退到 Account 表的昵称
        raw_nickname = (profile.get("nickname") or "").strip()
        if raw_nickname and not re.match(r"^\d+\+$", raw_nickname):
            nickname = raw_nickname
        else:
            nickname = account_nickname or raw_nickname
        # 数据质量分布统计
        high_q = sum(1 for n in notes if n.get("data_quality") == "high")
        med_q = sum(1 for n in notes if n.get("data_quality") == "medium")
        low_q = sum(1 for n in notes if n.get("data_quality") == "low")
        no_q = sum(1 for n in notes if not n.get("data_quality"))

        data = {
            "profile_summary": {
                "nickname": nickname,
                "xhs_id": profile.get("xhs_id", ""),
                "bio": profile.get("bio", ""),
                "followers": profile.get("followers", 0),
                "following": profile.get("following", 0),
                "likes_received": profile.get("likes_received", 0),
                "ip_location": profile.get("ip_location", ""),
            },
            "notes_summary": {
                "total_notes": len(notes),
                "total_likes": sum(n.get("likes", 0) for n in notes),
                "data_quality_distribution": {
                    "high": high_q,
                    "medium": med_q,
                    "low": low_q,
                    "unrated": no_q,
                },
            },
            "analysis_time": str(collection_id),  # placeholder
        }
        self._save_result(collection_id, account_id, "summary", data)
        return data

    def _analyze_publishing_time(self, notes: list[dict], collection_id: int,
                                 account_id: int) -> dict | None:
        """分析笔记发布时间分布"""
        from datetime import datetime

        time_data = []
        for n in notes:
            raw = n.get("collected_at", "")
            if not raw:
                continue
            for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%m/%d"):
                try:
                    dt = datetime.strptime(raw, fmt)
                    # "%m/%d" 无年份，用当前年（如果日期在未来则用去年）
                    if fmt == "%m/%d":
                        now = datetime.now()
                        dt = dt.replace(year=now.year)
                        if dt > now:
                            dt = dt.replace(year=now.year - 1)
                    time_data.append(dt)
                    break
                except ValueError:
                    continue

        if not time_data:
            return None

        # 按小时分布
        hourly_counter = Counter(dt.hour for dt in time_data)
        hourly = [{"hour": h, "count": hourly_counter.get(h, 0)} for h in range(24)]

        # 按星期分布
        week_days = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        weekly_counter = Counter(dt.weekday() for dt in time_data)
        weekly = [{"day": week_days[d], "count": weekly_counter.get(d, 0)} for d in range(7)]

        # 按月份分布
        monthly_counter = Counter(dt.month for dt in time_data)
        monthly = [{"month": m, "count": monthly_counter.get(m, 0)} for m in range(1, 13)]

        # 时段分析：早(6-12)、中(12-18)、晚(18-23)、深夜(23-6)
        period = {"morning": 0, "afternoon": 0, "evening": 0, "night": 0}
        for dt in time_data:
            h = dt.hour
            if 6 <= h < 12:
                period["morning"] += 1
            elif 12 <= h < 18:
                period["afternoon"] += 1
            elif 18 <= h < 23:
                period["evening"] += 1
            else:
                period["night"] += 1

        data = {
            "hourly": hourly,
            "weekly": weekly,
            "monthly": monthly,
            "period": period,
            "total_notes_with_time": len(time_data),
            "has_time_data": True,
        }
        self._save_result(collection_id, account_id, "publishing_time", data)
        return data

    def _analyze_content_features(self, notes: list[dict], collection_id: int,
                                  account_id: int) -> dict | None:
        """分析笔记内容特征（标题模式、图片数、内容长度等）"""
        if not notes:
            return None

        titles = [n.get("title", "") for n in notes if n.get("title")]

        # ---- 标题统计 ----
        title_lengths = [len(t) for t in titles]
        avg_title_length = round(sum(title_lengths) / len(title_lengths), 1) if title_lengths else 0
        min_title_length = min(title_lengths) if title_lengths else 0
        max_title_length = max(title_lengths) if title_lengths else 0

        # ---- Emoji 使用 ----
        emoji_count = sum(1 for t in titles if _EMOJI_PATTERN.search(t))
        emoji_ratio = round(emoji_count / len(titles) * 100, 1) if titles else 0

        # ---- 问号/感叹号标题占比 ----
        question_count = sum(
            1 for t in titles
            if "?" in t or "？" in t or "!" in t or "！" in t
        )
        question_ratio = round(question_count / len(titles) * 100, 1) if titles else 0

        # ---- 图片统计 ----
        images_counts = [n.get("images_count", 0) for n in notes]
        avg_images = round(sum(images_counts) / len(images_counts), 1) if images_counts else 0
        max_images = max(images_counts) if images_counts else 0
        min_images = min(images_counts) if images_counts else 0

        # ---- 笔记类型分布（图文 vs 视频） ----
        image_text_count = 0
        video_count = 0
        for n in notes:
            note_url = n.get("note_url", "") or ""
            note_type = n.get("type", "")
            if note_type == "video" or "/video" in note_url:
                video_count += 1
            else:
                image_text_count += 1

        # ---- 内容长度 ----
        contents = [n.get("content", "") for n in notes if n.get("content")]
        has_content = len(contents) > 0
        content_lengths = [len(c) for c in contents]
        avg_content_chars = round(sum(content_lengths) / len(content_lengths)) if content_lengths else 0

        data = {
            "title_stats": {
                "avg_length": avg_title_length,
                "min_length": min_title_length,
                "max_length": max_title_length,
            },
            "emoji_usage": {"count": emoji_count, "ratio": emoji_ratio},
            "question_titles": {"count": question_count, "ratio": question_ratio},
            "images_stats": {"avg": avg_images, "max": max_images, "min": min_images},
            "note_type": {"image_text": image_text_count, "video": video_count},
            "content_length": {"has_content": has_content, "avg_chars": avg_content_chars},
        }
        self._save_result(collection_id, account_id, "content_features", data)
        return data

    def _analyze_engagement_trends(self, notes: list[dict], collection_id: int,
                                   account_id: int) -> dict | None:
        """分析互动数据趋势（按时间排序后分析点赞、互动率变化）"""
        from datetime import datetime

        # 获取有时间戳的笔记
        notes_with_time = []
        for n in notes:
            raw = n.get("collected_at", "")
            if not raw:
                continue
            for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                try:
                    dt = datetime.strptime(raw, fmt)
                    notes_with_time.append((dt, n))
                    break
                except ValueError:
                    continue

        if len(notes_with_time) < 2:
            return None

        # 按时间排序
        notes_with_time.sort(key=lambda x: x[0])
        sorted_notes = [n for _, n in notes_with_time]

        # 前后半段对比
        mid = len(sorted_notes) // 2
        early_notes = sorted_notes[:mid]
        recent_notes = sorted_notes[mid:]

        early_avg_likes = round(
            sum(n.get("likes", 0) for n in early_notes) / len(early_notes), 1
        )
        recent_avg_likes = round(
            sum(n.get("likes", 0) for n in recent_notes) / len(recent_notes), 1
        )

        diff = recent_avg_likes - early_avg_likes
        threshold = early_avg_likes * 0.05 if early_avg_likes else 0
        if abs(diff) < threshold:
            trend_direction = "stable"
        elif diff > 0:
            trend_direction = "up"
        else:
            trend_direction = "down"

        # ---- 高互动笔记特征（top 25%） ----
        def _engagement_score(n):
            return (n.get("likes", 0) * 1
                    + n.get("comments_count", 0) * 3
                    + n.get("collections_count", 0) * 2)

        sorted_by_engagement = sorted(notes, key=_engagement_score, reverse=True)
        top_count = max(3, len(sorted_by_engagement) // 4)
        top_notes = sorted_by_engagement[:top_count]

        top_title_lengths = [len(n.get("title", "")) for n in top_notes if n.get("title")]
        top_avg_title_length = round(
            sum(top_title_lengths) / len(top_title_lengths), 1
        ) if top_title_lengths else 0

        top_images = [n.get("images_count", 0) for n in top_notes]
        top_avg_images = round(
            sum(top_images) / len(top_images), 1
        ) if top_images else 0

        # 高互动笔记的常见发布时间
        top_hours = []
        top_note_set = set(id(n) for n in top_notes)
        for dt, n in notes_with_time:
            if id(n) in top_note_set:
                top_hours.append(dt.hour)
        common_hours_counter = Counter(top_hours)
        common_hours = [h for h, _ in common_hours_counter.most_common(3)]

        data = {
            "trend": {
                "early_avg_likes": early_avg_likes,
                "recent_avg_likes": recent_avg_likes,
                "trend_direction": trend_direction,
            },
            "high_engagement_patterns": {
                "avg_title_length": top_avg_title_length,
                "avg_images": top_avg_images,
                "common_hours": common_hours,
            },
            "has_trend_data": len(notes_with_time) > 5,
        }
        self._save_result(collection_id, account_id, "engagement_trends", data)
        return data

    def _analyze_hashtags(self, notes: list[dict], collection_id: int,
                          account_id: int) -> dict | None:
        """分析笔记中的话题标签（从标题和正文提取#话题）"""
        if not notes:
            return None

        tag_pattern = re.compile(r"[#＃](\w+)")
        all_tags = []

        for n in notes:
            title = n.get("title", "") or ""
            content = n.get("content", "") or ""
            text = title + " " + content
            tags = tag_pattern.findall(text)
            all_tags.extend(tags)

        if not all_tags:
            return None

        tag_counter = Counter(all_tags)
        total_tags = len(all_tags)
        unique_tags = len(tag_counter)
        avg_tags = round(total_tags / len(notes), 1)

        top_tags = [
            {"tag": tag, "count": cnt}
            for tag, cnt in tag_counter.most_common(ANALYSIS_TOP_N)
        ]

        data = {
            "top_hashtags": top_tags,
            "total_tags": total_tags,
            "unique_tags": unique_tags,
            "avg_tags_per_note": avg_tags,
        }
        self._save_result(collection_id, account_id, "hashtags", data)
        return data
