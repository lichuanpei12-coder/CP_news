# Antigravity 协作指南（PulseBrief）

> 本文件供未来你在工作区打开 Antigravity 时直接协作使用。
> **核心铁律**：严禁配置任何开机自启或后台自动拉起 Antigravity 的机制（`never_auto_launch_antigravity: true`）。路线 1 永远只在用户手动打开 Antigravity 并下达指令时执行。

---

## 场景 A：用户说“推一期晚报 / 深度简报 / 加餐特刊”

1. 先读取 `config/preferences.json`，了解当前启用的板块（`categories`）、权重、关注重点（`focus`）、加权关键词（`boost_keywords`）、屏蔽词（`mute_keywords`）及写作风格（`style`）。
2. 使用联网搜索工具，围绕启用板块抓取当天/近期最重磅、有信息增量的新闻并交叉核实来源。
3. 将结果写成符合统一结构的临时草稿 JSON（例如放入系统 scratch 目录或临时路径，不要把临时草稿提交进仓库）：
   ```json
   {
     "title": "2026-12-29 晚报 · 今日大事深度盘点",
     "tldr": ["核心要点 1", "核心要点 2", "核心要点 3"],
     "sections": [
       {
         "category_id": "ai",
         "items": [
           {
             "title": "标题",
             "summary": "60~110字精炼总结",
             "source": "来源媒体",
             "url": "https://...",
             "published_at": "2026-12-29T18:00:00+08:00",
             "tags": ["AI", "模型"]
           }
         ]
       }
     ]
   }
   ```
4. 运行本地发布命令（场次按用户意图选 `evening` / `morning` / `special`）：
   ```powershell
   python scripts/publish_local.py --input <draft.json> --slot evening --git-push
   ```
   - 会自动更新 `docs/data/briefings/` 与 `docs/data/index.json`；
   - 自动记录防重标记 `slots_done["YYYY-MM-DD:evening"]`（这样云端 21:30 兜底任务会跳过，绝不重复推送）；
   - 若 `.env` 已配置 `PUSHPLUS_TOKEN` 或 `WXPUSHER_APP_TOKEN`，立即推送到用户微信；
   - 若已绑定 GitHub 远程仓库，`--git-push` 自动同步到 GitHub Pages。

---

## 场景 B：用户通过对话修改偏好

例如用户说：
- “把 AI 板块调到最高优先级，多关注 Agent 和芯片，屏蔽明星八卦和汽车价格战”
- “关闭晚报云端兜底，以后晚上只有我打开你时才推”
- “把早报改成每天 07:30”
- “加一个新板块：出海独立开发”

执行步骤：
1. 编辑 `config/preferences.json`，同时在 `changelog` 中追加一条简短变更记录。
2. 如果用户修改了云端定时时间（`morning.target_time` 或 `evening.fallback_time`），同步更新 `.github/workflows/daily-briefing.yml` 中对应的 UTC cron 表达式（北京时间减 8 小时）。
3. 运行同步命令，让安卓 PWA 里的“偏好总览”卡片立即更新并同步到云端：
   ```powershell
   python scripts/publish_local.py --sync-prefs-only --git-push
   ```
4. 简要回复用户已修改的字段以及下次生效时间。
