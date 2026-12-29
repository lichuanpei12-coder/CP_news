"""路线 3（云端引擎）入口：用于 GitHub Actions 定时跑早报或晚报兜底，绝不依赖本地开机。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# 允许直接 `python scripts/run_cloud.py` 运行
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.common import (
    is_slot_already_done,
    load_dotenv,
    load_index,
    load_preferences,
    today_str,
)
from scripts.fetcher import fetch_and_filter_news
from scripts.notifier import send_wechat_notification
from scripts.storage import save_briefing
from scripts.summarizer import summarize_with_cloud_llm


def main() -> int:
    parser = argparse.ArgumentParser(description="PulseBrief 云端引擎（路线 3）")
    parser.add_argument(
        "--slot",
        choices=["morning", "evening"],
        default="morning",
        help="推送场次：morning（早报）或 evening（晚报兜底）",
    )
    parser.add_argument(
        "--fallback-only",
        action="store_true",
        help="兜底模式：仅当配置开启 cloud_fallback 且今日该场次尚未由 Antigravity 发布时才执行",
    )
    parser.add_argument("--force", action="store_true", help="忽略今日防重标记，强制重新生成")
    parser.add_argument("--dry-run", action="store_true", help="试运行：只抓取和生成，不发送真实微信推送")
    parser.add_argument("--skip-push", action="store_true", help="写入站点数据，但跳过微信推送")
    parser.add_argument("--date", default="", help="可选覆盖日期（YYYY-MM-DD）")
    args = parser.parse_args()

    load_dotenv()
    prefs = load_preferences()
    index_data = load_index()
    date_str = args.date.strip() or today_str()

    strategy = (prefs.get("modes") or {}).get("strategy", "split_schedule")
    slot_cfg = ((prefs.get("modes") or {}).get("slots") or {}).get(args.slot) or {}

    if strategy == "local_only" and not args.force:
        print("[云端跳过] 当前策略为 local_only，云端不自动执行。")
        return 0

    if args.fallback_only and not slot_cfg.get("cloud_fallback", False) and not args.force:
        print(f"[云端跳过] 场次 {args.slot} 的 cloud_fallback 为关闭状态，今晚留给本地按需触发。")
        return 0

    existing = is_slot_already_done(index_data, date_str, args.slot)
    if existing and not args.force:
        print(
            f"[防重跳过] {date_str}:{args.slot} 已由 {existing.get('engine_label', existing.get('engine'))} "
            f"在 {existing.get('created_at')} 发布过，绝不重复推送。"
        )
        return 0

    max_per_cat = int(slot_cfg.get("max_items_per_category", 4))
    fetched, raw_count = fetch_and_filter_news(prefs, max_per_category=max_per_cat + 2)
    briefing = summarize_with_cloud_llm(
        date_str=date_str,
        slot=args.slot,
        fetched_by_cat=fetched,
        raw_count=raw_count,
        prefs=prefs,
    )

    save_briefing(briefing, prefs)

    if not args.skip_push:
        send_wechat_notification(briefing, prefs, dry_run=args.dry_run)
    else:
        print("[微信推送] 已按参数跳过推送。")

    print(f"[完成] {briefing['title']}（共 {briefing['stats']['total_items']} 条，引擎：{briefing['engine']}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
