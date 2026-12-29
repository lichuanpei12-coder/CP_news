"""路线 1（Antigravity 本地引擎）发布工具。

仅在你主动打开 Antigravity 并下达指令时由 Antigravity 调用，绝不自动启动 Antigravity。
职责：
1. 读取 Antigravity 深度调研后产出的草稿 JSON；
2. 标准化写入 docs/data/briefings/ 并更新 docs/data/index.json（同时写防重标记，避免云端重复推同场次）；
3. 推送到你的微信服务号（PushPlus / WxPusher）；
4. 可选自动 git commit & push，让云端防重状态与安卓 PWA 页面同步生效。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.common import ROOT_DIR, load_dotenv, load_preferences, normalize_briefing, today_str
from scripts.notifier import send_wechat_notification
from scripts.storage import save_briefing, sync_preferences_to_frontend


def _auto_git_sync(message: str) -> None:
    """若当前目录已初始化 Git 且存在 remote，自动提交并推送数据与偏好变更。"""
    if not (ROOT_DIR / ".git").exists():
        print("[Git 同步] 当前目录尚未 git init，跳过推送。")
        return
    remotes = subprocess.run(
        ["git", "remote"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=False,
    )
    if not remotes.stdout.strip():
        print("[Git 同步] 尚未绑定 GitHub 远程仓库（remote），已保留本地更新。")
        return

    subprocess.run(["git", "add", "docs/data", "config/preferences.json"], cwd=ROOT_DIR, check=True)
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=ROOT_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    if not status.stdout.strip():
        print("[Git 同步] 无新增变更需要提交。")
        return

    subprocess.run(["git", "commit", "-m", message], cwd=ROOT_DIR, check=True)
    subprocess.run(["git", "push"], cwd=ROOT_DIR, check=True)
    print("[Git 同步] 已推送到远程仓库，云端防重状态与安卓 PWA 将自动更新。")


def _enrich_sections(raw_sections: list[dict[str, Any]], prefs: dict[str, Any]) -> list[dict[str, Any]]:
    cat_map = {c["id"]: c for c in (prefs.get("categories") or [])}
    enriched = []
    for sec in raw_sections:
        cid = sec.get("category_id", "general")
        meta = cat_map.get(cid) or {}
        enriched.append(
            {
                "category_id": cid,
                "category_name": sec.get("category_name") or meta.get("name", "深度精选"),
                "icon": sec.get("icon") or meta.get("icon", "📰"),
                "items": sec.get("items") or [],
            }
        )
    return enriched


def main() -> int:
    parser = argparse.ArgumentParser(description="PulseBrief Antigravity 本地深度发布工具（路线 1）")
    parser.add_argument("--input", help="Antigravity 生成的草稿 JSON 文件路径")
    parser.add_argument(
        "--slot",
        choices=["morning", "evening", "special"],
        default="evening",
        help="发布场次：evening（晚报，默认）、morning（早报）或 special（深度加餐，不占防重槽）",
    )
    parser.add_argument("--date", default="", help="可选覆盖日期（YYYY-MM-DD）")
    parser.add_argument("--dry-run", action="store_true", help="试运行：只写文件与生成微信 HTML 预览，不真实推送")
    parser.add_argument("--skip-push", action="store_true", help="写入站点数据，跳过微信推送")
    parser.add_argument("--git-push", action="store_true", help="发布完成后自动 git commit & push 同步到云端")
    parser.add_argument(
        "--sync-prefs-only",
        action="store_true",
        help="仅将最新 config/preferences.json 同步到前端 index.json（改偏好后使用）",
    )
    args = parser.parse_args()

    load_dotenv()
    prefs = load_preferences()

    if args.sync_prefs_only:
        sync_preferences_to_frontend(prefs)
        if args.git_push:
            _auto_git_sync("chore: sync preferences to PWA")
        return 0

    if not args.input:
        parser.error("请通过 --input 指定草稿 JSON 文件，或使用 --sync-prefs-only 同步偏好。")

    draft_path = Path(args.input)
    if not draft_path.exists():
        raise FileNotFoundError(f"找不到草稿文件：{draft_path}")

    draft = json.loads(draft_path.read_text(encoding="utf-8"))
    date_str = args.date.strip() or draft.get("date") or today_str()
    slot = args.slot or draft.get("slot") or "evening"
    sections = _enrich_sections(draft.get("sections") or [], prefs)

    briefing = normalize_briefing(
        date_str=date_str,
        slot=slot,
        engine="antigravity",
        title=draft.get("title") or f"{date_str} 深度简报",
        tldr=draft.get("tldr") or [],
        sections=sections,
        prefs=prefs,
        stats={
            "raw_fetched": draft.get("raw_fetched", 0),
            "estimated_tokens": 0,
            "mode_note": "由你打开 Antigravity 主动触发，0 外部 API 费用",
        },
        briefing_id=draft.get("id"),
    )

    save_briefing(briefing, prefs)

    if not args.skip_push:
        send_wechat_notification(briefing, prefs, dry_run=args.dry_run)
    else:
        print("[微信推送] 已跳过推送。")

    if args.git_push:
        _auto_git_sync(f"briefing: publish {briefing['id']} via Antigravity")

    print(f"[发布完成] {briefing['title']}（共 {briefing['stats']['total_items']} 条）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
