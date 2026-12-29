"""统一存储层：保存简报 JSON、维护防重状态 slots_done，并同步偏好快照供安卓 PWA 展示。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.common import BRIEFINGS_DIR, DATA_DIR, INDEX_PATH, load_index, now_cst, slot_key


def build_preferences_snapshot(prefs: dict[str, Any]) -> dict[str, Any]:
    """提取前端需要展示的安全偏好快照（不含任何密钥）。"""
    return {
        "strategy": (prefs.get("modes") or {}).get("strategy", "split_schedule"),
        "never_auto_launch_antigravity": bool(
            (prefs.get("modes") or {}).get("never_auto_launch_antigravity", True)
        ),
        "slots": (prefs.get("modes") or {}).get("slots") or {},
        "style": prefs.get("style") or {},
        "filters": {
            "boost_keywords": (prefs.get("filters") or {}).get("boost_keywords") or [],
            "mute_keywords": (prefs.get("filters") or {}).get("mute_keywords") or [],
        },
        "categories": [
            {
                "id": c["id"],
                "name": c["name"],
                "icon": c.get("icon", "📰"),
                "enabled": bool(c.get("enabled", True)),
                "weight": c.get("weight", 5),
                "focus": c.get("focus", ""),
            }
            for c in (prefs.get("categories") or [])
        ],
    }


def save_briefing(
    briefing: dict[str, Any],
    prefs: dict[str, Any],
    *,
    max_history: int = 90,
) -> Path:
    """将简报写入 docs/data/briefings/ 并原子更新 docs/data/index.json。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BRIEFINGS_DIR.mkdir(parents=True, exist_ok=True)

    filename = f"{briefing['id']}.json"
    briefing_path = BRIEFINGS_DIR / filename
    briefing_path.write_text(json.dumps(briefing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    index_data = load_index()
    index_data["app"] = prefs.get("app") or {}
    index_data["updated_at"] = now_cst().isoformat(timespec="seconds")
    index_data["preferences_snapshot"] = build_preferences_snapshot(prefs)

    slots_done = index_data.setdefault("slots_done", {})
    key = slot_key(briefing["date"], briefing["slot"])
    if briefing["slot"] != "special":
        slots_done[key] = {
            "id": briefing["id"],
            "engine": briefing["engine"],
            "engine_label": briefing["engine_label"],
            "created_at": briefing["created_at"],
        }

    # 清理 30 天之前的老防重键，避免 index.json 无限增长
    if len(slots_done) > 120:
        for old_key in sorted(slots_done.keys())[:-90]:
            slots_done.pop(old_key, None)

    summary_entry = {
        "id": briefing["id"],
        "date": briefing["date"],
        "slot": briefing["slot"],
        "slot_label": briefing["slot_label"],
        "engine": briefing["engine"],
        "engine_label": briefing["engine_label"],
        "title": briefing["title"],
        "tldr": briefing.get("tldr") or [],
        "total_items": (briefing.get("stats") or {}).get("total_items", 0),
        "created_at": briefing["created_at"],
        "file": f"data/briefings/{filename}",
    }

    existing = [b for b in (index_data.get("briefings") or []) if b.get("id") != briefing["id"]]
    existing.insert(0, summary_entry)
    existing.sort(key=lambda b: b.get("created_at", ""), reverse=True)
    index_data["briefings"] = existing[:max_history]

    INDEX_PATH.write_text(json.dumps(index_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[存储完成] 已保存简报：{briefing_path}，索引已同步至 {INDEX_PATH}")
    return briefing_path


def sync_preferences_to_frontend(prefs: dict[str, Any]) -> None:
    """仅同步最新偏好快照到 docs/data/index.json（用于对话改偏好后立即更新页面显示）。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    index_data = load_index()
    index_data["app"] = prefs.get("app") or {}
    index_data["updated_at"] = now_cst().isoformat(timespec="seconds")
    index_data["preferences_snapshot"] = build_preferences_snapshot(prefs)
    INDEX_PATH.write_text(json.dumps(index_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[偏好同步] 已将最新偏好写入 {INDEX_PATH}")
