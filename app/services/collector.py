"""数据采集服务 — 使用已授权的账号采集数据"""
import json
import re
import time
import random
import logging
from datetime import datetime, date
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import STATES_DIR, MAX_RETRIES, OBSCURA_PATH, NOTE_DELAY, MAX_CONTENT_NOTES, BATCH_ACCOUNT_DELAY_MIN, BATCH_ACCOUNT_DELAY_MAX
from app.models import Account, Collection, Influencer
from app.services.collector_utils import _validate_collection_data, compute_max_likes

logger = logging.getLogger("collector")


class QuotaExceededError(RuntimeError):
    """每日采集配额超限"""
    pass


class LoginExpiredError(RuntimeError):
    """登录态过期且扫码超时，账号应标记为 expired"""
    pass


class DataCollector:
    """采集调度 — 遍历活跃账号，采集资料+笔记"""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _check_quota(account: Account) -> None:
        """检查并重置账号的每日采集配额

        如果日期变更则自动重置计数。如果当前计数超限则抛出 QuotaExceededError。

        Raises:
            QuotaExceededError: 采集次数或笔记访问数超限
        """
        today = date.today().isoformat()  # "2026-05-14"

        # 日期变更 → 重置每日计数
        if account.quota_date != today:
            account.daily_collect_count = 0
            account.daily_note_count = 0
            account.quota_date = today

        # 检查采集次数配额
        if account.daily_collect_count >= account.max_daily_collects:
            raise QuotaExceededError(
                f"账号 {account.nickname} 今日采集次数已达上限 "
                f"({account.daily_collect_count}/{account.max_daily_collects})"
            )

        # 检查笔记访问配额
        if account.daily_note_count >= account.max_daily_notes:
            raise QuotaExceededError(
                f"账号 {account.nickname} 今日笔记访问已达上限 "
                f"({account.daily_note_count}/{account.max_daily_notes})"
            )

    @staticmethod
    def _update_note_quota(account: Account, notes_count: int) -> None:
        """更新笔记访问配额计数"""
        account.daily_note_count = (account.daily_note_count or 0) + notes_count
        logger.info("账号 %s 配额更新: 采集=%d/%d, 笔记=%d/%d",
                    account.nickname,
                    account.daily_collect_count, account.max_daily_collects,
                    account.daily_note_count, account.max_daily_notes)

    def collect_all(self) -> list[dict]:
        """采集所有 active 账号，返回结果列表"""
        accounts = self.db.query(Account).filter(Account.status == "active").all()
        if not accounts:
            logger.info("无活跃账号需要采集")
            return []

        results = []
        for i, account in enumerate(accounts):
            logger.info("[%d/%d] 采集 %s", i + 1, len(accounts), account.nickname)
            result = self.collect_one(account.id)
            if result:
                results.append(result)
            if i < len(accounts) - 1:
                delay = random.uniform(BATCH_ACCOUNT_DELAY_MIN, BATCH_ACCOUNT_DELAY_MAX)
                logger.info("账号间隔 %.0f 秒（%.1f-%.1f 分）", delay, delay/60, delay/60)
                time.sleep(delay)
        return results

    def collect_one(self, account_id: int, note_delay: float | None = None) -> dict | None:
        """采集单个账号数据，带重试和超时

        Args:
            account_id: 账号 ID
            note_delay: 每条笔记间的间隔秒数（默认使用 config.NOTE_DELAY）
        """
        if note_delay is None:
            note_delay = NOTE_DELAY
        account = self.db.query(Account).filter(Account.id == account_id).first()
        if not account:
            logger.warning("账号不存在: %d", account_id)
            return None
        if account.status != "active":
            logger.warning("账号状态非活跃: %s (%s)", account.nickname, account.status)
            return None

        # 检查每日配额（超限则跳过，不报错）
        try:
            self._check_quota(account)
        except QuotaExceededError as e:
            logger.warning("跳过采集（配额超限）: %s", e)
            return None

        state_path = str(STATES_DIR / account.state_file) if account.state_file else None

        for attempt in range(1 + MAX_RETRIES):
            try:
                data = self._do_collect(state_path, account, note_delay)
                if data:
                    return self._save_collection(account, data)
            except LoginExpiredError:
                # 登录态过期 → 立即标记 expired，不重试
                account.status = "expired"
                self.db.commit()
                return None
            except Exception as e:
                logger.error("采集失败 %s (尝试 %d/%d): %s",
                             account.nickname, attempt + 1, 1 + MAX_RETRIES, e)
                if attempt < MAX_RETRIES:
                    time.sleep(5)
                else:
                    account.status = "expired"
                    self.db.commit()
        return None

    def _do_collect(self, state_path: str | None, account: Account, note_delay: float | None = None) -> dict | None:
        """执行采集 — Playwright 模式

        Args:
            note_delay: 每条笔记间的间隔秒数（默认使用 config.NOTE_DELAY）
        """
        if note_delay is None:
            note_delay = NOTE_DELAY
        from xhs_client import XiaoHongShuClient
        from xhs_profile import ProfileExtractor

        if not state_path:
            logger.error("无 state 文件: %s", account.nickname)
            return None

        client = XiaoHongShuClient(headless=True, storage_state=state_path).start()
        try:
            try:
                logged_in = client.ensure_login()
            except Exception as e:
                logger.error("登录态检查失败: %s", e)
                return None

            if not logged_in:
                logger.warning("登录态已过期且扫码超时: %s", account.nickname)
                raise LoginExpiredError(f"账号 {account.nickname} 登录态过期")

            target_id = account.xhs_id or self._extract_own_xhs_id(client)
            if not target_id:
                logger.error("无法获取小红书号: %s", account.nickname)
                return None

            extractor = ProfileExtractor(client)
            if "user/profile" in client.page.url:
                extractor._loaded_user_id = target_id
            data = extractor.extract_all(target_id, max_content_notes=MAX_CONTENT_NOTES, note_delay=note_delay)
            return data
        finally:
            client.close()

    def _do_collect_obscura(self, account: Account) -> dict | None:
        """执行采集 — Obscura 轻量模式（只采集公开资料 + SSR token）"""
        from app.services.obscura_fetcher import ObscuraFetcher

        profile_url = f"https://www.xiaohongshu.com/user/profile/{account.xhs_id}"
        fetcher = ObscuraFetcher(binary_path=OBSCURA_PATH)
        tokens = fetcher.extract_ssr_tokens(profile_url)

        if not tokens:
            logger.warning("Obscura 未提取到 SSR token: %s", account.nickname)
            return None

        # 构建笔记列表（有 token 但可能无法获取正文 — xsec_token 需要同 session）
        notes = []
        for note_id, token in tokens.items():
            notes.append({
                "note_id": note_id,
                "note_url": f"https://www.xiaohongshu.com/explore/{note_id}?xsec_token={token}&xsec_source=pc_feed",
                "title": "",
                "content": "",
            })

        logger.info("Obscura 采集完成: %s — %d tokens", account.nickname, len(tokens))
        return {
            "profile": {},
            "notes": notes,
            "notes_count": len(notes),
        }

    def _extract_own_xhs_id(self, client) -> str | None:
        """从导航栏提取当前登录用户的 profile URL，访问后获取小红书号"""
        try:
            page = client.page
            # 确保在 explore 页面
            if "explore" not in page.url:
                page.goto("https://www.xiaohongshu.com/explore",
                          wait_until="domcontentloaded", timeout=15000)
                time.sleep(3)

            # 从页面提取当前用户的 profile 链接（导航栏中"我"指向的 URL）
            profile_url = page.evaluate("""
                () => {
                    const links = document.querySelectorAll('a[href*="/user/profile/"]');
                    for (const a of links) {
                        const href = a.getAttribute('href') || '';
                        // 不含 xsec_token 的 profile 链接就是当前登录用户的"我"按钮
                        if (!href.includes('xsec_token') && a.offsetParent !== null) {
                            return href.startsWith('http') ? href : 'https://www.xiaohongshu.com' + href;
                        }
                    }
                    return null;
                }
            """)

            if profile_url:
                page.goto(profile_url, wait_until="domcontentloaded", timeout=15000)
                time.sleep(3)
            else:
                # 备用：点击"我"按钮
                try:
                    sel = page.query_selector('a[href*="/user/profile/"]')
                    if sel:
                        sel.click(force=True, timeout=5000)
                        time.sleep(3)
                except Exception:
                    return None

            body = page.inner_text("body")
            for line in body.split("\n"):
                line = line.strip()
                if "小红书号：" in line:
                    return line.replace("小红书号：", "").strip()

            # 从 URL 提取 user_id
            import re
            m = re.search(r"/user/profile/([a-f0-9]+)", page.url)
            if m:
                return m.group(1)
        except Exception as e:
            logger.warning("提取 xhs_id 失败: %s", e)
        return None

    def _save_collection(self, account: Account, data: dict) -> dict:
        """保存采集结果到数据库，并自动同步到达人库（Influencer 表）"""
        # ── 校验采集结果是否有效 ──
        try:
            _validate_collection_data(data)
        except RuntimeError as e:
            logger.warning("被动采集结果异常，跳过保存: %s (account=%s)", e, account.nickname)
            account.status = "expired" if "登录态" in str(e) else account.status
            self.db.commit()
            return None

        profile_json = json.dumps(data.get("profile", {}), ensure_ascii=False)
        notes = data.get("notes", [])
        # 根据互动数据标记质量
        for n in notes:
            if not n.get("data_quality"):
                if n.get("likes") or n.get("comments_count") or n.get("collections_count"):
                    n["data_quality"] = "medium"
                else:
                    n["data_quality"] = "low"
        notes_json = json.dumps(notes, ensure_ascii=False)
        notes_count = data.get("notes_count", 0)

        collection = Collection(
            account_id=account.id,
            profile_data=profile_json,
            notes_data=notes_json,
            notes_count=notes_count,
        )
        self.db.add(collection)

        profile = data.get("profile", {})
        account.notes_count = notes_count
        account.followers = profile.get("followers", 0)
        # 从采集到的资料更新昵称（跳过 "99+" 等无效昵称）
        profile_nickname = (profile.get("nickname") or "").strip()
        if profile_nickname and not re.match(r"^\d+\+$", profile_nickname):
            account.nickname = profile_nickname
        account.last_collected_at = datetime.now()

        # 更新每日配额（笔记数以实际访问的详情页数为准，非主页总数）
        account.daily_collect_count = (account.daily_collect_count or 0) + 1
        content_fetched = data.get("content_fetched_count", 0) or 0
        if content_fetched == 0:
            content_fetched = data.get("notes_count", 0) or 0
        self._update_note_quota(account, content_fetched)

        self.db.commit()
        self.db.refresh(collection)

        # ── 同步到达人库 ──
        try:
            self._sync_collection_to_influencer(account, profile, collection)
        except Exception as e:
            logger.warning("同步到达人库失败（不影响采集结果）: %s", e)

        logger.info("采集完成: %s — %d 条笔记", account.nickname, notes_count)
        return {
            "account_id": account.id,
            "collection_id": collection.id,
            "notes_count": notes_count,
        }

    def _sync_collection_to_influencer(self, account: Account, profile: dict, collection: Collection,
                                       exclude_low_quality: bool = False):
        """将被动采集结果同步到达人库

        Args:
            exclude_low_quality: 是否排除 data_quality="low" 的笔记后计算统计量
        """
        notes_raw = json.loads(collection.notes_data) if collection.notes_data else []
        # 可选过滤低质量笔记
        notes = [n for n in notes_raw
                 if not (exclude_low_quality and n.get("data_quality") == "low")]
        filtered_count = len(notes_raw) - len(notes)

        likes_list = [n.get("likes", 0) for n in notes]
        avg_likes = round(sum(likes_list) / len(likes_list)) if likes_list else 0
        followers = profile.get("followers", account.followers) or 1
        engagement_rate = f"{round(avg_likes / followers * 100, 2)}%" if followers else "0%"

        # 去重键优先使用 profile 中的真实 xhs_id（小红书号），
        # 其次 fallback 到 account.xhs_id，最后才用 URL user_id
        target_xhs_id = profile.get("xhs_id", "") or account.xhs_id or profile.get("user_id", "")
        if not target_xhs_id:
            return

        ml = compute_max_likes(notes_raw, exclude_low_quality=exclude_low_quality)

        if filtered_count:
            logger.info("同步达人库时过滤了 %d 条低质量笔记", filtered_count)

        existing = self.db.query(Influencer).filter(Influencer.xhs_id == target_xhs_id).first()
        if existing:
            existing.nickname = profile.get("nickname", account.nickname)
            existing.avatar = profile.get("avatar", existing.avatar)
            existing.bio = profile.get("bio", existing.bio)
            existing.ip_location = profile.get("ip_location", existing.ip_location)
            existing.location = profile.get("location", existing.location)
            existing.followers = followers
            existing.following = profile.get("following", existing.following)
            existing.likes_received = profile.get("likes_received", existing.likes_received)
            existing.notes_count = len(notes)
            existing.avg_likes = avg_likes
            existing.engagement_rate = engagement_rate
            existing.max_likes = ml["max_likes"]
            existing.max_likes_30d = ml["max_likes_30d"]
            existing.max_likes_7d = ml["max_likes_7d"]
            existing.last_collected_at = datetime.now()
            existing.source_collection_id = collection.id
            logger.info("达人库更新（被动）: %s", existing.nickname)
        else:
            influencer = Influencer(
                xhs_id=target_xhs_id,
                nickname=profile.get("nickname", account.nickname),
                avatar=profile.get("avatar", ""),
                bio=profile.get("bio", ""),
                ip_location=profile.get("ip_location", ""),
                location=profile.get("location", ""),
                followers=followers,
                following=profile.get("following", 0),
                likes_received=profile.get("likes_received", 0),
                notes_count=len(notes),
                avg_likes=avg_likes,
                engagement_rate=engagement_rate,
                max_likes=ml["max_likes"],
                max_likes_30d=ml["max_likes_30d"],
                max_likes_7d=ml["max_likes_7d"],
                source_collection_id=collection.id,
                first_collected_at=datetime.now(),
                last_collected_at=datetime.now(),
            )
            self.db.add(influencer)
            logger.info("达人库新增（被动）: %s", profile.get("nickname", account.nickname))

        self.db.commit()
