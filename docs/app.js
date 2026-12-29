(() => {
  const BOOKMARKS_KEY = "pulsebrief_bookmarks_v1";
  const THEME_KEY = "pulsebrief_theme_v1";

  const state = {
    index: null,
    currentBriefing: null,
    activeCategory: "all",
    searchQuery: "",
    bookmarks: loadBookmarks(),
  };

  function loadBookmarks() {
    try {
      return JSON.parse(localStorage.getItem(BOOKMARKS_KEY) || "[]");
    } catch {
      return [];
    }
  }

  function saveBookmarks() {
    localStorage.setItem(BOOKMARKS_KEY, JSON.stringify(state.bookmarks));
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showToast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => el.classList.remove("show"), 2200);
  }

  function initTheme() {
    const saved = localStorage.getItem(THEME_KEY);
    const preferDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    const theme = saved || (preferDark ? "dark" : "light");
    document.documentElement.setAttribute("data-theme", theme);
  }

  function toggleTheme() {
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    const next = cur === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem(THEME_KEY, next);
    showToast(next === "dark" ? "已切换深色护眼模式" : "已切换浅色模式");
  }

  function switchView(viewName) {
    document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
    const target = document.getElementById(`view-${viewName}`);
    if (target) target.classList.add("active");
    const btn = document.querySelector(`.nav-btn[data-view="${viewName}"]`);
    if (btn) btn.classList.add("active");

    if (viewName === "bookmarks") renderBookmarks();
    if (viewName === "archive") renderArchive();
    if (viewName === "prefs") renderPrefs();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function isBookmarked(item) {
    const key = item.url || item.title;
    return state.bookmarks.some((b) => (b.url || b.title) === key);
  }

  function toggleBookmark(item, categoryName) {
    const key = item.url || item.title;
    const idx = state.bookmarks.findIndex((b) => (b.url || b.title) === key);
    if (idx >= 0) {
      state.bookmarks.splice(idx, 1);
      showToast("已取消收藏");
    } else {
      state.bookmarks.unshift({
        ...item,
        category_name: categoryName || "",
        saved_at: new Date().toISOString().slice(0, 10),
      });
      showToast("已加入收藏夹");
    }
    saveBookmarks();
    renderBriefingSections();
    renderBookmarks();
  }

  function engineBadgeHtml(engine, label) {
    const cls = ["antigravity", "cloud_ai", "cloud_rules"].includes(engine)
      ? `badge-${engine}`
      : "badge-cloud_ai";
    return `<span class="badge ${cls}">${escapeHtml(label || engine)}</span>`;
  }

  function renderHero() {
    const b = state.currentBriefing;
    const el = document.getElementById("briefing-hero");
    if (!b) {
      el.innerHTML = `<div class="hero-title">暂无简报</div><p>请运行云端任务或在 Antigravity 中说「推一期简报」。</p>`;
      return;
    }
    const timeLabel = (b.created_at || "").slice(0, 16).replace("T", " ");
    const total = (b.stats && b.stats.total_items) || 0;
    const tldrHtml = (b.tldr || []).length
      ? `<div class="tldr-box">
           <div class="tldr-label">📌 30 秒核心速览</div>
           <ul class="tldr-list">${b.tldr.map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
         </div>`
      : "";

    el.innerHTML = `
      <div class="hero-meta">
        ${engineBadgeHtml(b.engine, b.engine_label)}
        <span>${escapeHtml(b.slot_label || "")}</span>
        <span>· ${escapeHtml(timeLabel)}</span>
        <span>· ${total} 条要闻</span>
      </div>
      <h2 class="hero-title">${escapeHtml(b.title)}</h2>
      ${tldrHtml}
    `;
  }

  function renderCategoryTabs() {
    const b = state.currentBriefing;
    const bar = document.getElementById("category-tabs");
    if (!b || !(b.sections || []).length) {
      bar.innerHTML = "";
      return;
    }
    const tabs = [{ id: "all", label: "全部板块" }].concat(
      b.sections.map((s) => ({
        id: s.category_id,
        label: `${s.icon || "📰"} ${s.category_name}`,
      }))
    );

    bar.innerHTML = tabs
      .map(
        (t) =>
          `<button class="pill ${state.activeCategory === t.id ? "active" : ""}" data-cat="${escapeHtml(t.id)}">${escapeHtml(t.label)}</button>`
      )
      .join("");

    bar.querySelectorAll(".pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.activeCategory = btn.getAttribute("data-cat");
        renderCategoryTabs();
        renderBriefingSections();
      });
    });
  }

  function createNewsCard(item, categoryName) {
    const card = document.createElement("article");
    card.className = "news-card";
    const saved = isBookmarked(item);
    const titleInner = item.url
      ? `<a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.title)}</a>`
      : escapeHtml(item.title);
    const tagsHtml = (item.tags || [])
      .map((t) => `<span class="tag">${escapeHtml(t)}</span>`)
      .join("");
    const linkHtml = item.url
      ? `<a class="source-link" href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">阅读原文 ↗</a>`
      : "";

    card.innerHTML = `
      <div class="news-title-row">
        <h3 class="news-title">${titleInner}</h3>
        <button class="star-btn ${saved ? "saved" : ""}" title="收藏" aria-label="收藏">${saved ? "⭐" : "☆"}</button>
      </div>
      <p class="news-summary">${escapeHtml(item.summary)}</p>
      <div class="news-footer">
        <div class="tags">
          <span>${escapeHtml(item.source || "综合资讯")}</span>
          ${tagsHtml}
        </div>
        ${linkHtml}
      </div>
    `;

    card.querySelector(".star-btn").addEventListener("click", () => {
      toggleBookmark(item, categoryName);
    });
    return card;
  }

  function renderBriefingSections() {
    const b = state.currentBriefing;
    const wrap = document.getElementById("briefing-content");
    wrap.innerHTML = "";
    if (!b) return;

    const q = state.searchQuery.trim().toLowerCase();
    let renderedCount = 0;

    (b.sections || []).forEach((sec) => {
      if (state.activeCategory !== "all" && sec.category_id !== state.activeCategory) {
        return;
      }
      const items = (sec.items || []).filter((item) => {
        if (!q) return true;
        const blob = `${item.title} ${item.summary} ${item.source} ${(item.tags || []).join(" ")}`.toLowerCase();
        return blob.includes(q);
      });
      if (!items.length) return;

      const block = document.createElement("div");
      block.className = "section-block";
      block.innerHTML = `
        <div class="section-heading">
          <span>${escapeHtml(sec.icon || "📰")} ${escapeHtml(sec.category_name)}</span>
          <span class="muted">${items.length} 条</span>
        </div>
      `;
      items.forEach((item) => {
        renderedCount += 1;
        block.appendChild(createNewsCard(item, sec.category_name));
      });
      wrap.appendChild(block);
    });

    if (renderedCount === 0) {
      wrap.innerHTML = `<div class="empty-state">当前筛选条件下没有匹配的新闻</div>`;
    }
  }

  function renderArchive() {
    const listEl = document.getElementById("archive-list");
    const countEl = document.getElementById("archive-count");
    const briefings = (state.index && state.index.briefings) || [];
    countEl.textContent = `共 ${briefings.length} 期`;

    if (!briefings.length) {
      listEl.innerHTML = `<div class="empty-state">还没有历史简报</div>`;
      return;
    }

    listEl.innerHTML = "";
    briefings.forEach((entry) => {
      const card = document.createElement("div");
      card.className = "archive-card";
      const preview = (entry.tldr && entry.tldr[0]) || "点击查看本期完整简报";
      card.innerHTML = `
        <div class="news-footer">
          ${engineBadgeHtml(entry.engine, entry.engine_label)}
          <span>${escapeHtml((entry.created_at || "").slice(0, 16).replace("T", " "))} · ${entry.total_items || 0} 条</span>
        </div>
        <h3>${escapeHtml(entry.title)}</h3>
        <p>${escapeHtml(preview)}</p>
      `;
      card.addEventListener("click", () => {
        loadBriefingByEntry(entry);
        switchView("briefing");
      });
      listEl.appendChild(card);
    });
  }

  function renderBookmarks() {
    const wrap = document.getElementById("bookmarks-list");
    wrap.innerHTML = "";
    if (!state.bookmarks.length) {
      wrap.innerHTML = `<div class="empty-state">还没有收藏的新闻，点击卡片右上角的 ☆ 即可收藏</div>`;
      return;
    }
    state.bookmarks.forEach((item) => {
      wrap.appendChild(createNewsCard(item, item.category_name));
    });
  }

  function renderPrefs() {
    const wrap = document.getElementById("prefs-panel");
    const snap = (state.index && state.index.preferences_snapshot) || {};
    const slots = snap.slots || {};
    const morning = slots.morning || {};
    const evening = slots.evening || {};
    const cats = snap.categories || [];
    const boost = (snap.filters && snap.filters.boost_keywords) || [];
    const mute = (snap.filters && snap.filters.mute_keywords) || [];

    wrap.innerHTML = `
      <div class="pref-card">
        <h3>⚙️ 当前运行模式：分时段双引擎</h3>
        <div class="muted">绝不自动启动 Antigravity：只有你手动打开 Antigravity 时才触发深度版。</div>
        <div class="pref-grid">
          <div class="mini-box">
            <strong>🌅 早报（${escapeHtml(morning.target_time || "08:00")}）</strong>
            <span class="muted">云端自动运行（关机也能收）</span>
          </div>
          <div class="mini-box">
            <strong>🌙 晚报（${escapeHtml(evening.target_time || "21:00")}）</strong>
            <span class="muted">优先你打开 Antigravity 深度推${evening.cloud_fallback ? " · 21:30 云端兜底" : " · 仅手动触发"}</span>
          </div>
        </div>
      </div>

      <div class="pref-card">
        <h3>📚 已关注板块与权重</h3>
        ${cats
          .map(
            (c) => `
            <div class="mini-box" style="margin-bottom:8px;">
              <strong>${escapeHtml(c.icon || "📰")} ${escapeHtml(c.name)} · 权重 ${c.weight} ${c.enabled ? "✅" : "⏸️已暂停"}</strong>
              <span class="muted">${escapeHtml(c.focus || "")}</span>
            </div>`
          )
          .join("")}
      </div>

      <div class="pref-card">
        <h3>🎯 关键词加权与屏蔽</h3>
        <div class="muted">优先加权词：</div>
        <div class="kw-list">${boost.map((k) => `<span class="kw-chip">${escapeHtml(k)}</span>`).join("")}</div>
        <div class="muted" style="margin-top:10px;">自动屏蔽词：</div>
        <div class="kw-list">${mute.map((k) => `<span class="kw-chip mute">${escapeHtml(k)}</span>`).join("")}</div>
      </div>

      <div class="pref-card">
        <h3>💬 想调偏好？下次打开 Antigravity 直接发这句话</h3>
        <div class="muted">你可以在这里随手记下想改的内容，点下方按钮一键复制发给我，我会自动修改配置并同步到云端：</div>
        <textarea id="pref-prompt-input" class="prompt-helper">帮我更新 PulseBrief 的 preferences.json 偏好：
1. 新增关注关键词：
2. 屏蔽内容：
3. 板块或时间调整：</textarea>
        <button id="copy-pref-prompt" class="primary-btn">📋 一键复制偏好修改指令</button>
      </div>
    `;

    document.getElementById("copy-pref-prompt").addEventListener("click", async () => {
      const text = document.getElementById("pref-prompt-input").value;
      try {
        await navigator.clipboard.writeText(text);
        showToast("已复制，打开 Antigravity 直接粘贴发送即可");
      } catch {
        showToast("请长按输入框手动复制");
      }
    });
  }

  async function loadBriefingByEntry(entry) {
    try {
      const res = await fetch(`./${entry.file}?t=${Date.now()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.currentBriefing = await res.json();
      state.activeCategory = "all";
      renderHero();
      renderCategoryTabs();
      renderBriefingSections();
    } catch (err) {
      showToast("加载简报失败：" + err.message);
    }
  }

  async function boot() {
    initTheme();
    try {
      const res = await fetch(`./data/index.json?t=${Date.now()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      state.index = await res.json();

      const app = state.index.app || {};
      if (app.name) document.getElementById("app-title").textContent = app.name;
      if (app.subtitle) document.getElementById("app-subtitle").textContent = app.subtitle;

      const briefings = state.index.briefings || [];
      const params = new URLSearchParams(window.location.search);
      const requestedId = params.get("id");
      const target = (requestedId && briefings.find((b) => b.id === requestedId)) || briefings[0];

      if (target) {
        await loadBriefingByEntry(target);
      } else {
        renderHero();
      }
    } catch (err) {
      document.getElementById("briefing-hero").innerHTML =
        `<div class="hero-title">尚未加载到简报数据</div><p>请确认通过 HTTP 服务或 GitHub Pages 打开（${escapeHtml(err.message)}）。</p>`;
    }
  }

  // 事件绑定
  document.getElementById("theme-btn").addEventListener("click", toggleTheme);
  document.getElementById("refresh-btn").addEventListener("click", () => {
    boot().then(() => showToast("已刷新到最新内容"));
  });
  document.getElementById("search-input").addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    renderBriefingSections();
  });
  document.getElementById("clear-bookmarks-btn").addEventListener("click", () => {
    state.bookmarks = [];
    saveBookmarks();
    renderBookmarks();
    renderBriefingSections();
    showToast("已清空收藏夹");
  });
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.getAttribute("data-view")));
  });

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("./sw.js").catch(() => {});
    });
  }

  boot();
})();
