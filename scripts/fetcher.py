"""0-Token RSS/Atom 抓取器：清洗 HTML、按关键词打分、屏蔽垃圾词并基于标题相似度去重。"""

from __future__ import annotations

import html
import re
import ssl
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from typing import Any

from scripts.common import CST, now_cst

USER_AGENT = "PulseBriefBot/1.0 (+https://github.com/pulsebrief; RSS Reader)"
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
TOKEN_RE = re.compile(r"[\u4e00-\u9fff]|[a-z0-9]+", re.IGNORECASE)


def clean_text(raw: str, max_len: int = 360) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = TAG_RE.sub(" ", text)
    text = WS_RE.sub(" ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text


def parse_pub_date(raw: str) -> datetime | None:
    if not raw:
        return None
    raw = raw.strip()
    # 1) RFC 2822 (RSS 2.0)
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CST)
        return dt.astimezone(CST)
    except Exception:
        pass
    # 2) ISO 8601 (Atom)
    try:
        normalized = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CST)
        return dt.astimezone(CST)
    except Exception:
        return None


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1].lower()
    return tag.lower()


def _child_text(elem: ET.Element, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for child in elem:
        if _local_name(child.tag) in wanted:
            if child.text and child.text.strip():
                return child.text.strip()
    return ""


def _atom_link(entry: ET.Element) -> str:
    fallback = ""
    for child in entry:
        if _local_name(child.tag) == "link":
            href = child.attrib.get("href", "").strip()
            rel = child.attrib.get("rel", "alternate").strip()
            if href and rel == "alternate":
                return href
            if href and not fallback:
                fallback = href
            if child.text and child.text.strip() and not fallback:
                fallback = child.text.strip()
    return fallback


def parse_feed_xml(xml_bytes: bytes, source_name: str) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_bytes)
    root_name = _local_name(root.tag)
    articles: list[dict[str, Any]] = []

    if root_name == "feed":
        # Atom
        for entry in root:
            if _local_name(entry.tag) != "entry":
                continue
            title = clean_text(_child_text(entry, "title"), max_len=160)
            link = _atom_link(entry)
            summary = clean_text(_child_text(entry, "summary", "content"), max_len=360)
            pub_raw = _child_text(entry, "published", "updated")
            pub_dt = parse_pub_date(pub_raw)
            if title:
                articles.append(
                    {
                        "title": title,
                        "summary": summary or title,
                        "url": link,
                        "source": source_name,
                        "published_dt": pub_dt,
                        "published_at": pub_dt.isoformat(timespec="seconds") if pub_dt else "",
                    }
                )
    else:
        # RSS 2.0 / RDF
        for elem in root.iter():
            if _local_name(elem.tag) != "item":
                continue
            title = clean_text(_child_text(elem, "title"), max_len=160)
            link = _child_text(elem, "link")
            desc = clean_text(_child_text(elem, "description", "encoded", "summary"), max_len=360)
            pub_raw = _child_text(elem, "pubdate", "date", "updated")
            pub_dt = parse_pub_date(pub_raw)
            if title:
                articles.append(
                    {
                        "title": title,
                        "summary": desc or title,
                        "url": link,
                        "source": source_name,
                        "published_dt": pub_dt,
                        "published_at": pub_dt.isoformat(timespec="seconds") if pub_dt else "",
                    }
                )
    return articles


def fetch_single_feed(url: str, source_name: str, timeout: int = 12) -> list[dict[str, Any]]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    ctx = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            data = resp.read()
        return parse_feed_xml(data, source_name)
    except (urllib.error.URLError, TimeoutError, ET.ParseError, OSError) as exc:
        print(f"  [跳过源] {source_name} ({url}): {exc}")
        return []


def _title_tokens(title: str) -> set[str]:
    return {m.group(0).lower() for m in TOKEN_RE.finditer(title)}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def fetch_and_filter_news(prefs: dict[str, Any], max_per_category: int = 6) -> tuple[dict[str, list[dict[str, Any]]], int]:
    """按偏好抓取各板块 RSS，执行屏蔽词过滤、时间窗口过滤、关键词加权与跨源去重。"""
    filters = prefs.get("filters") or {}
    boost_kw = [k.lower() for k in (filters.get("boost_keywords") or [])]
    mute_kw = [k.lower() for k in (filters.get("mute_keywords") or [])]
    sim_threshold = float(filters.get("dedupe_similarity_threshold", 0.55))
    max_age_hours = float(filters.get("max_article_age_hours", 36))

    cutoff = now_cst() - timedelta(hours=max_age_hours)
    categories = [c for c in (prefs.get("categories") or []) if c.get("enabled", True)]
    categories.sort(key=lambda c: c.get("weight", 5), reverse=True)

    global_seen_tokens: list[set[str]] = []
    global_seen_urls: set[str] = set()
    results: dict[str, list[dict[str, Any]]] = {}
    total_raw = 0

    for cat in categories:
        cat_id = cat["id"]
        cat_candidates: list[dict[str, Any]] = []
        print(f"[抓取板块] {cat.get('icon', '')} {cat['name']}")

        for feed in cat.get("feeds") or []:
            items = fetch_single_feed(feed["url"], feed["name"])
            total_raw += len(items)
            for item in items:
                blob = f"{item['title']} {item['summary']}".lower()
                if any(bad in blob for bad in mute_kw):
                    continue
                pub_dt: datetime | None = item.get("published_dt")
                if pub_dt and pub_dt < cutoff:
                    continue

                # 评分：基础分 + 关键词命中分 + 新鲜度加分
                score = float(cat.get("weight", 5))
                matched_tags: list[str] = []
                for kw in boost_kw:
                    if kw in blob:
                        score += 2.5
                        if len(matched_tags) < 3:
                            matched_tags.append(kw.upper() if len(kw) <= 3 else kw)
                if pub_dt:
                    age_h = max(0.0, (now_cst() - pub_dt).total_seconds() / 3600.0)
                    score += max(0.0, (24.0 - age_h) * 0.15)

                item["score"] = round(score, 2)
                item["tags"] = matched_tags
                cat_candidates.append(item)

        # 按得分降序 + 去重
        cat_candidates.sort(key=lambda x: x["score"], reverse=True)
        selected: list[dict[str, Any]] = []
        for item in cat_candidates:
            url = item.get("url", "")
            if url and url in global_seen_urls:
                continue
            tokens = _title_tokens(item["title"])
            if any(_jaccard(tokens, seen) >= sim_threshold for seen in global_seen_tokens):
                continue
            global_seen_tokens.append(tokens)
            if url:
                global_seen_urls.add(url)
            item.pop("published_dt", None)
            selected.append(item)
            if len(selected) >= max_per_category:
                break

        results[cat_id] = selected
        print(f"  -> 筛选保留 {len(selected)} 条")

    return results, total_raw
