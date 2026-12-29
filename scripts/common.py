"""公共工具：路径、偏好配置、.env 读取、时间与防重辅助函数。"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "config" / "preferences.json"
DOCS_DIR = ROOT_DIR / "docs"
DATA_DIR = DOCS_DIR / "data"
BRIEFINGS_DIR = DATA_DIR / "briefings"
INDEX_PATH = DATA_DIR / "index.json"
ENV_PATH = ROOT_DIR / ".env"

CST = timezone(timedelta(hours=8))

ENGINE_LABELS = {
    "antigravity": "🧠 Antigravity 深度版",
    "cloud_ai": "⚡ 云端 AI 版",
    "cloud_rules": "📡 云端规则版",
}


def now_cst() -> datetime:
    """返回北京时间（UTC+8）。"""
    return datetime.now(CST)


def today_str() -> str:
    return now_cst().strftime("%Y-%m-%d")


def load_dotenv(env_path: Path = ENV_PATH) -> None:
    """轻量读取本地 .env 文件（不覆盖已存在的系统环境变量）。"""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_preferences(config_path: Path = CONFIG_PATH) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_index(index_path: Path = INDEX_PATH) -> dict[str, Any]:
    if not index_path.exists():
        return {
            "app": {},
            "updated_at": "",
            "preferences_snapshot": {},
            "slots_done": {},
            "briefings": [],
        }
    with index_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def slot_key(date_str: str, slot: str) -> str:
    return f"{date_str}:{slot}"


def is_slot_already_done(index_data: dict[str, Any], date_str: str, slot: str) -> dict[str, Any] | None:
    slots_done = index_data.get("slots_done") or {}
    return slots_done.get(slot_key(date_str, slot))


def get_site_url(prefs: dict[str, Any]) -> str:
    env_url = os.environ.get("SITE_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")
    cfg_url = (prefs.get("app") or {}).get("site_url", "").strip()
    return cfg_url.rstrip("/")


def normalize_briefing(
    *,
    date_str: str,
    slot: str,
    engine: str,
    title: str,
    tldr: list[str],
    sections: list[dict[str, Any]],
    prefs: dict[str, Any],
    stats: dict[str, Any] | None = None,
    briefing_id: str | None = None,
) -> dict[str, Any]:
    """构建符合统一结构的简报字典，确保本地 Antigravity 与云端输出格式 100% 一致。"""
    slot_cfg = ((prefs.get("modes") or {}).get("slots") or {}).get(slot) or {}
    slot_label = slot_cfg.get("label") or slot
    engine_label = ENGINE_LABELS.get(engine, engine)
    created_at = now_cst().isoformat(timespec="seconds")

    if not briefing_id:
        suffix = now_cst().strftime("%H%M") if slot == "special" else engine
        briefing_id = f"{date_str}-{slot}-{suffix}"

    cleaned_sections: list[dict[str, Any]] = []
    total_items = 0
    for sec in sections:
        items = sec.get("items") or []
        if not items:
            continue
        norm_items = []
        for item in items:
            t = str(item.get("title", "")).strip()
            s = str(item.get("summary", "")).strip()
            if not t:
                continue
            norm_items.append(
                {
                    "title": t,
                    "summary": s or t,
                    "source": str(item.get("source", "综合资讯")).strip() or "综合资讯",
                    "url": str(item.get("url", "")).strip(),
                    "published_at": str(item.get("published_at", "")).strip(),
                    "tags": [str(tag).strip() for tag in (item.get("tags") or []) if str(tag).strip()][:4],
                }
            )
        if norm_items:
            total_items += len(norm_items)
            cleaned_sections.append(
                {
                    "category_id": sec.get("category_id", "general"),
                    "category_name": sec.get("category_name", "精选资讯"),
                    "icon": sec.get("icon", "📰"),
                    "items": norm_items,
                }
            )

    final_stats = dict(stats or {})
    final_stats["total_items"] = total_items

    return {
        "id": briefing_id,
        "date": date_str,
        "slot": slot,
        "slot_label": slot_label,
        "engine": engine,
        "engine_label": engine_label,
        "created_at": created_at,
        "title": title.strip() or f"{date_str} {slot_label}",
        "tldr": [str(x).strip() for x in (tldr or []) if str(x).strip()][:5],
        "sections": cleaned_sections,
        "stats": final_stats,
    }
