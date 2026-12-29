"""微信服务号推送模块：同时支持 PushPlus 与 WxPusher，并生成高颜值移动端 HTML 卡片。"""

from __future__ import annotations

import html
import json
import os
import ssl
import urllib.error
import urllib.request
from typing import Any

from scripts.common import DATA_DIR, get_site_url


def render_wechat_html(briefing: dict[str, Any], prefs: dict[str, Any]) -> str:
    """将统一简报渲染为适合微信服务号直接阅读的移动端 HTML 卡片。"""
    site_url = get_site_url(prefs)
    notif_cfg = prefs.get("notification") or {}
    max_items = int(notif_cfg.get("max_items_in_wechat_card", 12))

    title = html.escape(briefing.get("title", "每日简报"))
    engine_label = html.escape(briefing.get("engine_label", ""))
    created_at = html.escape(briefing.get("created_at", "")[:16].replace("T", " "))

    parts: list[str] = [
        '<div style="font-family:-apple-system,BlinkMacSystemFont,PingFang SC,Microsoft YaHei,sans-serif;color:#1f2937;line-height:1.65;max-width:680px;margin:0 auto;">',
        '<div style="background:linear-gradient(135deg,#0f172a,#1e293b);color:#f8fafc;padding:18px 18px 16px;border-radius:14px;margin-bottom:14px;">',
        f'<div style="font-size:12px;opacity:.85;margin-bottom:6px;">{engine_label} · {created_at}</div>',
        f'<div style="font-size:18px;font-weight:700;line-height:1.35;">{title}</div>',
        "</div>",
    ]

    tldr = briefing.get("tldr") or []
    if tldr:
        parts.append(
            '<div style="background:#f1f5f9;border-left:4px solid #2563eb;padding:12px 14px;border-radius:8px;margin-bottom:16px;">'
            '<div style="font-size:13px;font-weight:700;color:#1e40af;margin-bottom:6px;">📌 30 秒速览</div>'
        )
        for point in tldr:
            parts.append(f'<div style="font-size:13.5px;margin:4px 0;">• {html.escape(point)}</div>')
        parts.append("</div>")

    shown = 0
    for sec in briefing.get("sections") or []:
        if shown >= max_items:
            break
        sec_title = html.escape(f"{sec.get('icon', '📰')} {sec.get('category_name', '')}".strip())
        parts.append(
            f'<div style="font-size:15px;font-weight:700;color:#0f172a;margin:16px 0 8px;padding-bottom:4px;border-bottom:1px solid #e2e8f0;">{sec_title}</div>'
        )
        for item in sec.get("items") or []:
            if shown >= max_items:
                break
            shown += 1
            item_title = html.escape(item.get("title", ""))
            item_summary = html.escape(item.get("summary", ""))
            item_source = html.escape(item.get("source", ""))
            item_url = item.get("url", "").strip()

            title_html = (
                f'<a href="{html.escape(item_url)}" style="color:#0f172a;text-decoration:none;font-weight:600;">{item_title}</a>'
                if item_url
                else f'<span style="color:#0f172a;font-weight:600;">{item_title}</span>'
            )
            parts.append(
                '<div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:10px;padding:11px 13px;margin-bottom:9px;">'
                f'<div style="font-size:14.5px;margin-bottom:5px;">{title_html}</div>'
                f'<div style="font-size:13px;color:#4b5563;">{item_summary}</div>'
                f'<div style="font-size:11.5px;color:#9ca3af;margin-top:6px;">来源：{item_source}</div>'
                "</div>"
            )

    if site_url:
        read_link = f"{site_url}/?id={briefing['id']}"
        parts.append(
            '<div style="text-align:center;margin:18px 0 6px;">'
            f'<a href="{html.escape(read_link)}" style="display:inline-block;background:#2563eb;color:#ffffff;padding:10px 22px;border-radius:999px;text-decoration:none;font-size:14px;font-weight:600;">📱 打开专属阅读 App（看全部与往期）</a>'
            "</div>"
        )

    parts.append(
        '<div style="font-size:11.5px;color:#94a3b8;text-align:center;margin-top:12px;">'
        "PulseBrief 双引擎私人简报 · 如需调整关注板块或屏蔽词，打开 Antigravity 对话即可修改"
        "</div></div>"
    )
    return "".join(parts)


def _post_json(url: str, payload: dict[str, Any], timeout: int = 15) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_wechat_notification(
    briefing: dict[str, Any],
    prefs: dict[str, Any],
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """自动检测并发送微信服务号推送（PushPlus / WxPusher）。"""
    html_content = render_wechat_html(briefing, prefs)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    preview_path = DATA_DIR / "last_wechat_preview.html"
    preview_path.write_text(
        f"<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{html.escape(briefing['title'])}</title></head><body style='background:#f8fafc;padding:12px;'>{html_content}</body></html>",
        encoding="utf-8",
    )

    if dry_run:
        print(f"[微信推送] Dry-run 模式，跳过真实发送。已生成预览：{preview_path}")
        return {"sent": False, "channel": "dry_run", "preview": str(preview_path)}

    pushplus_token = os.environ.get("PUSHPLUS_TOKEN", "").strip()
    wxpusher_token = os.environ.get("WXPUSHER_APP_TOKEN", "").strip()
    wxpusher_uids = [u.strip() for u in os.environ.get("WXPUSHER_UIDS", "").split(",") if u.strip()]
    channel_pref = ((prefs.get("notification") or {}).get("channel") or "auto").lower()

    use_pushplus = bool(pushplus_token) and channel_pref in ("auto", "pushplus")
    use_wxpusher = bool(wxpusher_token and wxpusher_uids) and channel_pref in ("auto", "wxpusher")

    if use_pushplus:
        print("[微信推送] 正在通过 PushPlus 发送微信服务号通知...")
        try:
            res = _post_json(
                "https://www.pushplus.plus/send",
                {
                    "token": pushplus_token,
                    "title": briefing["title"],
                    "content": html_content,
                    "template": "html",
                },
            )
            ok = res.get("code") == 200
            print(f"[微信推送] PushPlus 返回：{res}")
            return {"sent": ok, "channel": "pushplus", "response": res}
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            print(f"[微信推送失败] PushPlus 异常：{exc}")
            return {"sent": False, "channel": "pushplus", "error": str(exc)}

    if use_wxpusher:
        print("[微信推送] 正在通过 WxPusher 发送微信服务号通知...")
        site_url = get_site_url(prefs)
        payload: dict[str, Any] = {
            "appToken": wxpusher_token,
            "content": html_content,
            "summary": briefing["title"][:95],
            "contentType": 2,
            "uids": wxpusher_uids,
        }
        if site_url:
            payload["url"] = f"{site_url}/?id={briefing['id']}"
        try:
            res = _post_json("https://wxpusher.zjiecode.com/api/send/message", payload)
            ok = res.get("code") == 1000
            print(f"[微信推送] WxPusher 返回：{res}")
            return {"sent": ok, "channel": "wxpusher", "response": res}
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            print(f"[微信推送失败] WxPusher 异常：{exc}")
            return {"sent": False, "channel": "wxpusher", "error": str(exc)}

    print(f"[微信推送] 未检测到 PUSHPLUS_TOKEN 或 WXPUSHER_APP_TOKEN，已跳过真实推送并保留本地预览：{preview_path}")
    return {"sent": False, "channel": "unconfigured", "preview": str(preview_path)}
