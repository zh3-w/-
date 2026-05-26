"""AI 内容分析服务 — 调 DeepSeek/Claude API 做深度分析"""
import json
import logging

import httpx

from app.config import DEEPSEEK_API_URL, CLAUDE_API_URL

logger = logging.getLogger("ai_analyzer")


def _build_prompt(profile: dict, notes: list[dict]) -> str:
    """构建 AI 分析 prompt"""
    note_lines = []
    for i, n in enumerate(notes[:30], 1):
        title = n.get("title", "") or ""
        likes = n.get("likes", 0)
        comments = n.get("comments_count", 0)
        collects = n.get("collections_count", 0)
        content = (n.get("content", "") or "")[:150]
        note_lines.append(
            f"  [{i}] 标题: {title}\n"
            f"      互动: {likes}赞 / {comments}评 / {collects}藏\n"
            f"      正文预览: {content}\n"
        )

    notes_text = "\n".join(note_lines) if note_lines else "  无笔记数据"

    return f"""你是一个专业的小红书内容分析师。分析以下达人数据，输出结构化JSON分析报告。

## 达人资料
- 昵称: {profile.get('nickname', '')}
- 小红书号: {profile.get('xhs_id', '')}
- 简介: {profile.get('bio', '')}
- IP属地: {profile.get('ip_location', '')}
- 粉丝: {profile.get('followers', 0)}
- 关注: {profile.get('following', 0)}
- 获赞与收藏: {profile.get('likes_received', 0)}

## 笔记列表（前{min(len(notes), 30)}条）
{notes_text}

## 要求
请输出严格的 JSON 格式（不要 markdown 代码块），包含以下字段：

1. "summary": 一句话总结达人的内容定位（20字以内）
2. "content_style": 内容风格分析，包含:
   - "style_tags": 3-5个风格标签（如"干货型"、"种草型"、"日记型"）
   - "strengths": 2-3个内容优势
   - "weaknesses": 2-3个可改进点
3. "audience": 受众分析，包含:
   - "estimated_fan_type": 粉丝画像（如"年轻女性"、"学生党"）
   - "appeal_points": 2-3个吸引粉丝的内容切入点
4. "engagement_analysis": 互动分析，包含:
   - "best_performing_titles": 高互动笔记的标题模式总结
   - "content_tips": 2-3条提升互动的具体建议
5. "categories": 1-3个内容分类标签（如"美妆"、"穿搭"、"生活记录"）
6. "brand_value": 商业价值评估，包含:
   - "suitable_brands": 适合合作的品牌类型
   - "notes": 对品牌方的建议"""


async def analyze_influencer(
    profile: dict,
    notes: list[dict],
    provider: str = "deepseek",
    api_key: str = "",
    model: str = "",
) -> dict:
    """调用 AI API 分析达人内容，返回结构化洞察"""
    prompt = _build_prompt(profile, notes)

    if not api_key:
        return {"error": "未配置 API Key，请先在系统设置中配置"}

    if provider == "deepseek":
        return await _call_deepseek(prompt, api_key, model or "deepseek-chat")
    elif provider == "claude":
        return await _call_claude(prompt, api_key, model or "claude-sonnet-4-20250514")
    else:
        return {"error": f"不支持的 AI 供应商: {provider}"}


async def _call_deepseek(prompt: str, api_key: str, model: str) -> dict:
    """调 DeepSeek API"""
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                DEEPSEEK_API_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 2000,
                },
            )
            if resp.status_code != 200:
                logger.error("DeepSeek API 错误: %d %s", resp.status_code, resp.text[:200])
                return {"error": f"API 请求失败 ({resp.status_code})"}

            result = resp.json()
            content = result["choices"][0]["message"]["content"]
            return _parse_ai_response(content)

    except Exception as e:
        logger.exception("DeepSeek API 调用异常")
        return {"error": str(e)}


async def _call_claude(prompt: str, api_key: str, model: str) -> dict:
    """调 Claude API"""
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(
                CLAUDE_API_URL,
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "max_tokens": 2000,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            if resp.status_code != 200:
                logger.error("Claude API 错误: %d %s", resp.status_code, resp.text[:200])
                return {"error": f"API 请求失败 ({resp.status_code})"}

            result = resp.json()
            content = result["content"][0]["text"]
            return _parse_ai_response(content)

    except Exception as e:
        logger.exception("Claude API 调用异常")
        return {"error": str(e)}


def _parse_ai_response(content: str) -> dict:
    """从 AI 返回文本中提取 JSON"""
    # 尝试直接解析
    content = content.strip()
    # 去掉 markdown 代码块标记
    if content.startswith("```"):
        content = content.split("\n", 1)[-1]
        if "```" in content:
            content = content.rsplit("```", 1)[0]
    content = content.strip()

    try:
        return json.loads(content)
    except json.JSONDecodeError:
        # 尝试找 JSON 大括号
        start = content.find("{")
        end = content.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(content[start:end + 1])
            except json.JSONDecodeError:
                pass
        return {"error": "AI 返回格式异常，无法解析", "raw": content[:500]}
