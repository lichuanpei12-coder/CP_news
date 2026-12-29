"""云端摘要引擎：优先调用 OpenAI 兼容轻量大模型 API；若未配置 Key，自动降级为 0-Token 规则简报。"""

from __future__ import annotations

import json
import os
import re
import ssl
import urllib.error
import urllib.request
from typing import Any

from scripts.common import normalize_briefing


def _extract_json_block(text: str) -> dict[str, Any]:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    return json.loads(text)


def _call_openai_compatible(
    *,
    api_key: str,
    base_url: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.3,
    timeout: int = 60,
) -> tuple[str, int]:
    endpoint = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    choices = raw.get("choices") or []
    content = ""
    if choices:
        content = (choices[0].get("message") or {}).get("content") or ""
    usage = raw.get("usage") or {}
    total_tokens = int(usage.get("total_tokens") or 0)
    return content, total_tokens


def build_rule_briefing(
    *,
    date_str: str,
    slot: str,
    fetched_by_cat: dict[str, list[dict[str, Any]]],
    raw_count: int,
    prefs: dict[str, Any],
) -> dict[str, Any]:
    """0-Token 规则模式：零 API 消耗，直接整理精选资讯卡片。"""
    slot_label = ((prefs.get("modes") or {}).get("slots") or {}).get(slot, {}).get("label", slot)
    max_per_cat = int(((prefs.get("modes") or {}).get("slots") or {}).get(slot, {}).get("max_items_per_category", 4))

    sections: list[dict[str, Any]] = []
    tldr: list[str] = []

    for cat in prefs.get("categories") or []:
        if not cat.get("enabled", True):
            continue
        items = (fetched_by_cat.get(cat["id"]) or [])[:max_per_cat]
        if not items:
            continue
        sections.append(
            {
                "category_id": cat["id"],
                "category_name": cat["name"],
                "icon": cat.get("icon", "📰"),
                "items": items,
            }
        )
        if len(tldr) < 4:
            tldr.append(f"{cat.get('icon', '')} {items[0]['title']}")

    return normalize_briefing(
        date_str=date_str,
        slot=slot,
        engine="cloud_rules",
        title=f"{date_str} {slot_label} · 精选快讯",
        tldr=tldr or ["今日暂未抓取到符合条件的更新，可稍后重试或使用 Antigravity 深度版。"],
        sections=sections,
        prefs=prefs,
        stats={"raw_fetched": raw_count, "estimated_tokens": 0},
    )


def summarize_with_cloud_llm(
    *,
    date_str: str,
    slot: str,
    fetched_by_cat: dict[str, list[dict[str, Any]]],
    raw_count: int,
    prefs: dict[str, Any],
) -> dict[str, Any]:
    """优先走云端轻量 LLM；若未提供 LLM_API_KEY 或调用异常，优雅降级为 0-Token 规则版。"""
    llm_cfg = prefs.get("cloud_llm") or {}
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    base_url = os.environ.get("LLM_BASE_URL", "").strip() or llm_cfg.get("base_url", "")
    model = os.environ.get("LLM_MODEL", "").strip() or llm_cfg.get("model", "gemini-2.5-flash")
    fallback_allowed = bool(llm_cfg.get("fallback_to_rule_mode_if_no_key", True))

    if not api_key or not base_url:
        if fallback_allowed:
            print("[摘要引擎] 未检测到 LLM_API_KEY，自动降级为 0-Token 规则简报模式。")
            return build_rule_briefing(
                date_str=date_str,
                slot=slot,
                fetched_by_cat=fetched_by_cat,
                raw_count=raw_count,
                prefs=prefs,
            )
        raise RuntimeError("未配置 LLM_API_KEY，且已关闭规则降级。")

    slot_label = ((prefs.get("modes") or {}).get("slots") or {}).get(slot, {}).get("label", slot)
    max_per_cat = int(((prefs.get("modes") or {}).get("slots") or {}).get(slot, {}).get("max_items_per_category", 4))
    style = prefs.get("style") or {}

    # 仅打包精简后的候选素材（控制输入 Token 在极低范围）
    compact_input = []
    cat_meta_map: dict[str, dict[str, Any]] = {}
    for cat in prefs.get("categories") or []:
        if not cat.get("enabled", True):
            continue
        cat_meta_map[cat["id"]] = cat
        items = fetched_by_cat.get(cat["id"]) or []
        if not items:
            continue
        compact_input.append(
            {
                "category_id": cat["id"],
                "category_name": cat["name"],
                "focus": cat.get("focus", ""),
                "max_pick": max_per_cat,
                "candidates": [
                    {
                        "title": it["title"],
                        "snippet": it["summary"][:220],
                        "source": it["source"],
                        "url": it["url"],
                        "published_at": it["published_at"],
                    }
                    for it in items
                ],
            }
        )

    if not compact_input:
        return build_rule_briefing(
            date_str=date_str,
            slot=slot,
            fetched_by_cat=fetched_by_cat,
            raw_count=raw_count,
            prefs=prefs,
        )

    system_prompt = (
        "你是一位专业、克制、高效的中文私人资讯研究员。"
        f"写作风格：{style.get('tone', '客观精炼')}；"
        f"摘要长度：{style.get('summary_length', '每条60-110字')}。"
        "你必须严格基于给定素材输出简体中文 JSON，禁止编造未提供的事实和链接。"
        "输出格式必须是纯 JSON 对象，结构为："
        '{"title": "...", "tldr": ["要点1", "要点2", "要点3"], '
        '"sections": [{"category_id": "ai", "items": [{"title": "中文标题", "summary": "精炼中文摘要", "source": "原来源", "url": "原链接", "published_at": "原时间", "tags": ["标签1", "标签2"]}]}]}'
    )

    user_prompt = (
        f"今天是 {date_str}，请为「{slot_label}」从以下候选资讯中筛选最具信息增量的内容并输出 JSON：\n"
        + json.dumps(compact_input, ensure_ascii=False)
    )

    try:
        print(f"[摘要引擎] 调用云端模型 {model} ...")
        content, total_tokens = _call_openai_compatible(
            api_key=api_key,
            base_url=base_url,
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=float(llm_cfg.get("temperature", 0.3)),
        )
        parsed = _extract_json_block(content)
        enriched_sections = []
        for sec in parsed.get("sections") or []:
            cid = sec.get("category_id", "")
            meta = cat_meta_map.get(cid) or {"name": sec.get("category_name", "精选"), "icon": "📰"}
            enriched_sections.append(
                {
                    "category_id": cid or "general",
                    "category_name": meta.get("name", "精选"),
                    "icon": meta.get("icon", "📰"),
                    "items": sec.get("items") or [],
                }
            )
        return normalize_briefing(
            date_str=date_str,
            slot=slot,
            engine="cloud_ai",
            title=parsed.get("title") or f"{date_str} {slot_label}",
            tldr=parsed.get("tldr") or [],
            sections=enriched_sections,
            prefs=prefs,
            stats={"raw_fetched": raw_count, "estimated_tokens": total_tokens, "model": model},
        )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError, KeyError, OSError) as exc:
        print(f"[摘要引擎警告] 云端 LLM 调用失败，自动降级为 0-Token 规则简报：{exc}")
        return build_rule_briefing(
            date_str=date_str,
            slot=slot,
            fetched_by_cat=fetched_by_cat,
            raw_count=raw_count,
            prefs=prefs,
        )
