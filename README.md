# PulseBrief · 双引擎个人专属资讯简报系统

专为个人打造的 **安卓 PWA 轻应用 + 微信服务号推送** 私人资讯系统，兼顾 **Antigravity 本地深度版（0 API Key）** 与 **云端自动版（电脑关机不断更）**，后端采用纯 Python 标准库编写，**零第三方依赖、零服务器成本**。

---

## 核心设计亮点

1. **绝不自动启动 Antigravity**：没有任何开机自启或后台拉起脚本，只有**你自己打开 Antigravity** 并主动发指令时，才会运行 Antigravity 深度版。
2. **分时段双模式 + 自动防重**：
   - **早报（默认 08:00）**：由 GitHub Actions 云端自动抓取、总结并推送到你微信（手机、电脑都不用开 VPN，电脑关机照常准点收）。
   - **晚报（默认 21:00）**：优先留给你晚上打开 Antigravity 时说一句「推一期晚报」来生成深度版；如果今晚你没开电脑，云端可在 **21:30 自动兜底补发**（也可在偏好里随时关闭晚报云端兜底）。
   - **绝不重复打扰**：同一天同一场次一旦由任一引擎发布，系统自动写下防重标记 `slots_done`，另一个引擎会自动跳过。
3. **无 API Key 也能跑通**：云端若暂未填写 `LLM_API_KEY`，会自动优雅降级为 **0-Token 规则简报模式**（RSS 去重打分 + 关键词加权 + 屏蔽词过滤），填上免费额度 API Key 后立刻升级为 AI 精炼版。
4. **对话一句话就能调偏好**：所有板块、权重、加权关键词、屏蔽词、风格、模式开关都集中在 `config/preferences.json`，以后打开 Antigravity 直接用自然语言告诉我要怎么改，系统自动修改并同步到云端与安卓页面。

---

## 5 分钟上线步骤

### 第 1 步：1 分钟开通免费微信服务号推送（二选一）
* **推荐方式 A（PushPlus）**：
  1. 微信搜索并关注公众号「**pushplus 推送加**」，进入其官网微信扫码登录；
  2. 复制你的一对一推送 `Token`（个人日常使用免费）。
* **备选方式 B（WxPusher）**：
  1. 访问 `wxpusher.zjiecode.com` 创建应用拿到 `appToken`；
  2. 扫码关注后拿到自己的 `UID`。

### 第 2 步：上传到 GitHub 并开启安卓 PWA 站点
1. 在 GitHub 新建一个仓库（比如 `pulsebrief`）。
2. 在本目录初始化并推送：
   ```powershell
   git init
   git add .
   git commit -m "feat: init PulseBrief dual-engine news app"
   git branch -M main
   git remote add origin https://github.com/<你的用户名>/pulsebrief.git
   git push -u origin main
   ```
3. 打开 GitHub 仓库 → **Settings → Pages**：
   - Source 选择 `Deploy from a branch`
   - Branch 选择 `main`，目录选择 `/docs` → 保存。
   - 约 1 分钟后就会得到你的专属网址：`https://<你的用户名>.github.io/pulsebrief`
   > 💡 如果你的安卓网络直连 GitHub Pages 偏慢，也可以用免费的 **Cloudflare Pages** 绑定同一个仓库（输出目录填 `docs`），访问会更快更稳。

### 第 3 步：在 GitHub 填入推送与模型密钥（Secrets）
打开 GitHub 仓库 → **Settings → Secrets and variables → Actions → New repository secret**，按需填入：

| Secret 名称 | 是否必填 | 说明 |
| :--- | :---: | :--- |
| `PUSHPLUS_TOKEN` | 微信推送二选一 | PushPlus 拿到的 Token |
| `WXPUSHER_APP_TOKEN` | 微信推送二选一 | WxPusher 的 appToken |
| `WXPUSHER_UIDS` | 若用 WxPusher 必填 | 你的 UID（多个用逗号分隔） |
| `LLM_API_KEY` | 可选（不填走 0-Token 规则版） | 免费额度或低价 OpenAI 兼容 API Key（如 Gemini / 智谱 `glm-4-flash` / DeepSeek） |
| `LLM_BASE_URL` | 可选 | 覆盖默认接口地址，如 `https://open.bigmodel.cn/api/paas/v4` |
| `LLM_MODEL` | 可选 | 覆盖默认模型名，如 `glm-4-flash` 或 `deepseek-chat` |
| `SITE_URL` | 推荐填写 | 你的 PWA 网址（填完后微信推送底部会出现「打开专属阅读 App」按钮） |

> 如果想在你自己电脑运行路线 1（Antigravity 本地深度发布）时也能顺便直推微信，把 `.env.example` 复制为本地 `.env`，填入同样的 `PUSHPLUS_TOKEN`（或 WxPusher）和 `SITE_URL` 即可（`.env` 已被 `.gitignore` 忽略，不会上传）。

### 第 4 步：把专属网页变成安卓“独立 App”
1. 用安卓手机浏览器（Chrome / Edge / 夸克等）打开你的 `SITE_URL`；
2. 点击浏览器菜单里的 **「添加到主屏幕」/「安装应用」**；
3. 桌面就会出现 **PulseBrief** 独立图标，点开全屏沉浸阅读，支持暗色模式、离线缓存、收藏与往期归档。

---

## 日常怎么用？

* **早起直接看微信**：每天 08:00 左右云端自动推早报到微信，点开通知直接在微信里看完，或点按钮进专属 App 看更多。
* **打开 Antigravity 推深度晚报 / 加餐**：
  * 对我说：`帮我推一期今晚的深度晚报`
  * 或者说：`帮我深挖一下今天 AI 圈和半导体的大事，发一期特别加餐到我手机`
* **随时对话改偏好**：
  * 对我说：`把 AI 和芯片权重调高，屏蔽所有汽车价格战新闻，关闭晚报云端兜底`
  * 我会直接改好 `config/preferences.json` 并同步到云端，下一期立刻生效。

---

## 本地调试命令速查

```powershell
# 1. 本地预览安卓 PWA（运行后浏览器打开 http://localhost:8080）
python -m http.server 8080 --directory docs

# 2. 试运行云端抓取引擎（不真实发微信，但会生成微信 HTML 预览到 docs/data/last_wechat_preview.html）
python scripts/run_cloud.py --slot morning --dry-run --force

# 3. 测试晚报兜底防重逻辑
python scripts/run_cloud.py --slot evening --fallback-only --dry-run

# 4. 仅同步 config/preferences.json 到前端页面
python scripts/publish_local.py --sync-prefs-only
```
