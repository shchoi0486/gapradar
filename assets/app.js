/* GapRadar front-end — vanilla JS, no build step. Data from data/apps.json + data/meta.json + data/reviews/<appId>.json */
(function () {
  "use strict";
  const CFG = window.GAPRADAR_CONFIG;
  const I18N = window.GAPRADAR_I18N;
  const LANGS = ["ko", "en", "ja"];
  const PRODUCT_NEG = ["c_missing", "c_bug", "c_design", "c_ux", "c_data", "c_notif", "c_update", "c_compat", "c_accuracy", "c_privacy"];
  const MONO_NEG = ["m_ads", "m_paywall", "m_billing", "m_account"];
  const PRODUCT_POS = ["c_feature_pos", "c_design_pos", "c_ux_pos", "c_speed_pos", "c_data_pos", "c_support_pos", "c_custom_pos", "c_offline_pos"];
  const MONO_POS = ["m_ads_pos", "m_price_pos"];
  const PRODUCT_NEG_ALL = PRODUCT_NEG.concat(["c_other"]);
  const GENRE_ORDER = ["productivity", "health", "finance", "lifestyle", "family", "media", "daily", "other"];

  const state = {
    lang: "ko",
    view: "explorer",
    apps: [],
    meta: null,
    tagMeta: {},
    filters: { q: "", lang: "", genre: "", installs: 0, score: "", productPain: "", monoPain: "", onlyProduct: false, savedOnly: false, sort: "opportunity", sortDir: "desc" },
    drawer: { appId: null, tab: "overview", star: "all", q: "", tag: "", sort: "helpful", limit: 40, data: null, loading: false },
    bookmarks: {},
    compare: [],
    modal: null,
    trendMode: "product",
    loading: true,
    error: null
  };
  const reviewCache = new Map();
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  // ---------- i18n helpers ----------
  function L(obj) { return obj && (obj[state.lang] != null ? obj[state.lang] : (obj.ko != null ? obj.ko : "")); }
  function T() { return I18N[state.lang] || I18N.ko; }
  function t(key) {
    let cur = T();
    for (const k of key.split(".")) { if (cur == null) return key; cur = cur[k]; }
    return cur == null ? key : cur;
  }
  function tagMeta(id) { return state.tagMeta[id] || { id, family: id[0] === "m" ? "m" : "c", pol: id.endsWith("_pos") ? "pos" : "neg" }; }
  function tagLabel(id) { const m = T().tags[id]; return m ? m.label : id; }
  function tagText(id) { const m = T().tags[id]; if (!m) return ""; return tagMeta(id).pol === "pos" ? (m.copy || m.fix || "") : (m.fix || m.copy || ""); }
  function isPos(id) { return tagMeta(id).pol === "pos"; }
  function isMono(id) { return tagMeta(id).family === "m"; }
  function sent(s) { s = (s || "").trim(); if (!s) return ""; return /[.!?。！？]$/.test(s) ? s : s + "."; }

  // ---------- format helpers ----------
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function fmt(n) { return (Number(n) || 0).toLocaleString("en-US"); }
  function pct(x, digits) { return ((Number(x) || 0) * 100).toFixed(digits == null ? 0 : digits) + "%"; }
  function fmtInstalls(n) {
    n = Number(n) || 0;
    if (n >= 1e6) { const v = n / 1e6; return (v >= 10 ? Math.round(v) : Math.round(v * 10) / 10) + "M+"; }
    if (n >= 1e3) { const v = n / 1e3; return (v >= 100 ? Math.round(v) : Math.round(v * 10) / 10) + "K+"; }
    return fmt(n);
  }
  function shortTitle(s, n) { s = String(s || ""); return s.length > n ? s.slice(0, n - 1) + "…" : s; }
  function hashColor(str) {
    let h = 0; for (let i = 0; i < str.length; i++) h = (h * 31 + str.charCodeAt(i)) >>> 0;
    const pal = ["#1d4ed8", "#0f766e", "#7c3aed", "#b45309", "#be123c", "#0369a1", "#4d7c0f", "#4338ca", "#9a3412", "#155e75"];
    return pal[h % pal.length];
  }
  function initial(title) { const s = String(title || "?").trim(); return (s[0] || "?").toUpperCase(); }
  function stars(score) {
    const s = Number(score) || 0; const full = Math.round(s);
    return "★".repeat(Math.max(0, Math.min(5, full))) + "☆".repeat(Math.max(0, 5 - full));
  }
  function ggLabel(id) {
    const m = (state.meta && state.meta.aggregate.genreGroups || []).find(g => g.id === id);
    return m ? L(m) : id;
  }
  function appById(id) { return state.apps.find(a => a.id === id); }
  function starBadge(s) { return `<span class="score-b s${s}">${s}★</span>`; }
  function chipTag(id, extra) {
    const m = tagMeta(id);
    const cls = m.pol === "pos" ? "c-pos" : (m.family === "m" ? "c-mono" : "c-product");
    return `<span class="chip ${cls} ${extra || ""}">${esc(tagLabel(id))}</span>`;
  }
  function chipPain(id, share, family) {
    if (!id) return `<span class="cell-empty">${esc(t("table.noPain"))}</span>`;
    const cls = family === "m" ? "c-mono" : "c-product";
    const lab = id === "c_other" ? t("tags.c_other.label") : tagLabel(id);
    return `<span class="chip ${cls}"><span>${esc(lab)}</span>${share != null ? `<span class="pct">${pct(share)}</span>` : ""}</span>`;
  }

  // ---------- storage ----------
  function loadStorage() {
    try { state.bookmarks = JSON.parse(localStorage.getItem(CFG.STORAGE_BOOKMARKS) || "{}") || {}; } catch (e) { state.bookmarks = {}; }
    try { const c = JSON.parse(localStorage.getItem(CFG.STORAGE_COMPARE) || "[]"); state.compare = Array.isArray(c) ? c.filter(id => typeof id === "string").slice(0, 4) : []; } catch (e) { state.compare = []; }
    try { const lg = localStorage.getItem(CFG.STORAGE_LANG); if (LANGS.includes(lg)) state.lang = lg; } catch (e) { /* ignore */ }
  }
  function saveBookmarks() { try { localStorage.setItem(CFG.STORAGE_BOOKMARKS, JSON.stringify(state.bookmarks)); } catch (e) { /* ignore */ } }
  function saveCompare() { try { localStorage.setItem(CFG.STORAGE_COMPARE, JSON.stringify(state.compare)); } catch (e) { /* ignore */ } }
  function saveLang() { try { localStorage.setItem(CFG.STORAGE_LANG, state.lang); } catch (e) { /* ignore */ } }

  let toastTimer = null;
  function toast(msg) {
    const el = $("#toast"); if (!el) return;
    el.textContent = msg; el.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(() => { el.hidden = true; }, 2200);
  }

  // ---------- chrome ----------
  function renderChrome() {
    const Tt = T();
    document.documentElement.lang = state.lang;
    document.title = state.meta ? (state.lang === "ko" ? CFG.APP_NAME + " — Play 스토어 리뷰 틈새 레이더" : state.lang === "ja" ? CFG.APP_NAME + " — Playストアのレビュー隙間レーダー" : CFG.APP_NAME + " — Play Store review niche radar") : Tt.meta.title;
    $("#brandName").textContent = CFG.APP_NAME;
    $("#brandTag").textContent = Tt.meta.tagline;
    $("#packloopLink").href = CFG.PACKLOOP_URL;
    const nav = $("#nav");
    nav.innerHTML = [
      ["explorer", "nav.explorer"], ["trends", "nav.trends"], ["weekly", "nav.weekly"]
    ].map(([v, k]) => `<button class="nav-item ${state.view === v ? "active" : ""}" type="button" data-action="go" data-view="${v}">${esc(t(k))}${v === "weekly" ? `<span class="pro-dot">${esc(t("nav.pro"))}</span>` : ""}</button>`).join("");
    const ls = $("#langSwitch");
    ls.innerHTML = LANGS.map(l => `<button type="button" class="${state.lang === l ? "on" : ""}" data-action="lang" data-lang="${l}">${l.toUpperCase()}</button>`).join("");
    $("#bkCount").textContent = Object.keys(state.bookmarks).length;
    $("#cmpCount").textContent = state.compare.length;
    renderKpi();
    renderFooter();
  }
  function renderKpi() {
    const el = $("#kpi"); const m = state.meta; const Tt = T();
    if (!m) { el.innerHTML = ""; return; }
    const tt = m.totals;
    el.innerHTML = `
      <div class="kpi-cell"><span class="k">${esc(Tt.kpi.apps)}</span><span class="v accent">${fmt(tt.apps)}</span></div>
      <div class="kpi-cell"><span class="k">${esc(Tt.kpi.reviews)}</span><span class="v">${fmt(tt.reviews)}</span></div>
      <div class="kpi-cell"><span class="k">${esc(Tt.kpi.low)}</span><span class="v">${fmt(tt.low)}</span></div>
      <div class="kpi-cell"><span class="k">${esc(Tt.kpi.mid)}</span><span class="v" style="color:#7c3aed">${fmt(tt.mid)}</span></div>
      <div class="kpi-cell"><span class="k">${esc(Tt.kpi.high)}</span><span class="v" style="color:#15803d">${fmt(tt.high)}</span></div>
      <div class="kpi-cell"><span class="k">${esc(Tt.kpi.updated)}</span><span class="v">${esc(m.generatedDay)}</span></div>
      <div class="kpi-spacer"></div>
      <div class="kpi-cell"><span class="k">${esc(Tt.kpi.method)}</span></div>`;
  }
  function renderFooter() {
    const Tt = T();
    $("#footer").innerHTML = `<div class="fl"><b>${esc(CFG.COMPANY)}</b> · <a href="mailto:${esc(CFG.EMAIL)}">${esc(CFG.EMAIL)}</a></div><div class="fr">${esc(Tt.footer.source)}<br>${esc(Tt.footer.disclaimer)}</div>`;
  }

  // ---------- filtering & sorting ----------
  function filteredApps() {
    const f = state.filters;
    const q = f.q.trim().toLowerCase();
    const prodFilterSet = f.productPain === "c_other" ? ["c_other"] : (f.productPain ? [f.productPain] : null);
    let list = state.apps.filter(a => {
      if (f.lang && a.locale !== f.lang) return false;
      if (f.genre && a.gg !== f.genre) return false;
      if (f.installs && a.installs < f.installs) return false;
      if (f.score) {
        if (f.score === "low" && !(a.score != null && a.score < 3.2)) return false;
        if (f.score === "mid" && !(a.score != null && a.score >= 3.2 && a.score < 3.6)) return false;
        if (f.score === "high" && !(a.score != null && a.score >= 3.6)) return false;
      }
      if (prodFilterSet) {
        const hit = (a.lowTags || []).some(([id]) => prodFilterSet.includes(id));
        if (!hit) return false;
      }
      if (f.monoPain) {
        const hit = (a.lowTags || []).some(([id]) => id === f.monoPain);
        if (!hit) return false;
      }
      if (f.onlyProduct) {
        if ((a.productShare || 0) < 0.3 || (a.nLow || 0) < 10) return false;
      }
      if (f.savedOnly && !state.bookmarks[a.id]) return false;
      if (q) {
        const hay = [a.title, a.dev, a.id, a.genre, ggLabel(a.gg)].join(" ").toLowerCase();
        const tagHay = (a.lowTags || []).map(([id]) => tagLabel(id)).join(" ").toLowerCase();
        if (!hay.includes(q) && !tagHay.includes(q)) return false;
      }
      return true;
    });
    const dir = f.sortDir === "asc" ? 1 : -1;
    const keyCanon = (f.onlyProduct && (f.sort === "opportunity" || f.sort === "product")) ? "product" : f.sort;
    const getters = {
      opportunity: a => a.legacyScore || 0,
      product: a => a.productScore || 0,
      density: a => a.productScoreDensity || 0,
      score: a => a.score || 0,
      installs: a => a.installs || 0,
      lowShare: a => a.lowShare || 0,
      productPain: a => a.topProductShare || 0,
      monoPain: a => a.topMonoShare || 0,
      strength: a => a.topStrengthShare || 0,
      midNeg: a => ((a.midNegTags && a.midNegTags[0] && a.midNegTags[0][1]) || 0) / Math.max(1, a.n3 || 1),
      fresh: a => a.fresh || 0,
      title: a => String(a.title || "").toLowerCase(),
      rank: a => f.onlyProduct ? (a.productRank || 999) : (a.legacyRank || 999)
    };
    const g = getters[keyCanon] || getters.opportunity;
    list.sort((a, b) => {
      const va = g(a), vb = g(b);
      if (typeof va === "string") return va.localeCompare(vb) * (f.sortDir === "desc" ? -1 : 1);
      if (va === vb) return (a.legacyRank || 999) - (b.legacyRank || 999);
      return (va - vb) * dir;
    });
    return list;
  }

  // ---------- Explorer ----------
  function renderMain() {
    const main = $("#main");
    if (state.loading) { main.innerHTML = `<div class="empty">Loading…</div>`; return; }
    if (state.error) { main.innerHTML = `<div class="empty">${esc(t("mics.dataError"))}</div>`; return; }
    if (state.view === "explorer") renderExplorer(main);
    else if (state.view === "trends") renderTrends(main);
    else if (state.view === "weekly") renderWeekly(main);
  }

  function renderExplorer(main) {
    const Tt = T(); const f = state.filters;
    const top5 = (state.meta.top5 || []).map(e => {
      const app = appById(e.appId); if (!app) return "";
      return `<div class="top5-card" role="button" tabindex="0" data-action="openApp" data-id="${esc(e.appId)}">
        <span class="rk">${esc(t("labels.top5"))} ${e.rank} · ${esc(shortTitle(app.title, 26))}</span>
        <span class="tt">${esc(L(e.theme) || app.title)}</span>
        <span class="th">${esc(tagLabel(app.topMonoPain) || "")} ${app.topMonoShare ? pct(app.topMonoShare) : ""} · ${esc(fmtInstalls(app.installs))}</span>
        <span class="pos">${esc(L(e.pos) || positioning(app))}</span>
      </div>`;
    }).join("");
    const opt = (v, label, cur) => `<option value="${esc(v)}" ${String(cur) === String(v) ? "selected" : ""}>${esc(label)}</option>`;
    const genreOpts = GENRE_ORDER.filter(g => g !== "other" || (state.meta.totals.genres || {}).other).map(g => opt(g, ggLabel(g), f.genre)).join("");
    const scoreOpts = opt("", t("filters.anyRating"), f.score) + opt("low", t("filters.rLow"), f.score) + opt("mid", t("filters.rMid"), f.score) + opt("high", t("filters.rHigh"), f.score);
    const prodOpts = opt("", t("filters.anyProduct"), f.productPain) + PRODUCT_NEG_ALL.map(id => opt(id, tagLabel(id), f.productPain)).join("");
    const monoOpts = opt("", t("filters.anyMono"), f.monoPain) + MONO_NEG.map(id => opt(id, tagLabel(id), f.monoPain)).join("");
    const sortOpts = [
      ["opportunity", "filters.sortOpportunity"], ["product", "filters.sortProduct"], ["density", "filters.sortDensity"], ["strength", "filters.sortStrength"],
      ["lowShare", "filters.sortLowScore"], ["installs", "filters.sortInstalls"], ["fresh", "filters.sortFresh"]
    ].map(([v, k]) => opt(v, t(k), f.sort)).join("");
    main.innerHTML = `
      <div class="page-head">
        <div><h1>${esc(Tt.nav.explorer)}</h1><div class="sub">${state.lang === "ko" ? `${fmt(state.meta.totals.apps)}개 진입 가능 앱 · 별점별 리뷰 ${fmt(state.meta.totals.reviews)}건을 기능·디자인(제품 본질)과 광고·구독(수익화·운영)으로 나눠 비교합니다.` : state.lang === "ja" ? `${fmt(state.meta.totals.apps)}の参入可能アプリ · 評価帯別レビュー${fmt(state.meta.totals.reviews)}件を機能・デザインと広告・サブスクに分けて比較。` : `${fmt(state.meta.totals.apps)} addressable apps · ${fmt(state.meta.totals.reviews)} reviews by star bucket, split into product core vs monetization.`}</div></div>
      </div>
      <div class="top5-strip">${top5}</div>
      <div class="toolbar" id="ex-toolbar">
        <div class="search">
          <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="m16 16 4.2 4.2" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/></svg>
          <input class="inp" id="f-q" type="search" placeholder="${esc(t("filters.search"))}" value="${esc(f.q)}" autocomplete="off">
        </div>
        <label class="lens sm ${f.onlyProduct ? "on" : ""}" title="${esc(t("filters.lensDesc"))}">
          <input type="checkbox" id="f-lens" ${f.onlyProduct ? "checked" : ""}>
          <span class="t">${esc(t("filters.lensTitle"))}</span>
        </label>
        <div class="f"><select class="sel" id="f-lang" aria-label="${esc(t("filters.language"))}">${opt("", t("filters.allLang"), f.lang)}${opt("ko", t("filters.ko"), f.lang)}${opt("en", "English", f.lang)}</select></div>
        <div class="f"><select class="sel" id="f-genre" aria-label="${esc(t("filters.genre"))}">${opt("", t("filters.allGenre"), f.genre)}${genreOpts}</select></div>
        <div class="f"><select class="sel" id="f-installs" aria-label="${esc(t("filters.minInstalls"))}">${opt(0, t("filters.any"), f.installs)}${opt(100000, "100K+", f.installs)}${opt(500000, "500K+", f.installs)}${opt(1000000, "1M+", f.installs)}${opt(5000000, "5M+", f.installs)}${opt(10000000, "10M+", f.installs)}</select></div>
        <div class="f"><select class="sel" id="f-score" aria-label="${esc(t("filters.scoreRange"))}">${scoreOpts}</select></div>
        <div class="f"><select class="sel" id="f-prodpain" aria-label="${esc(t("filters.productPain"))}">${prodOpts}</select></div>
        <div class="f"><select class="sel" id="f-monopain" aria-label="${esc(t("filters.monoPain"))}">${monoOpts}</select></div>
        <div class="f"><select class="sel" id="f-sort" aria-label="${esc(t("filters.sort"))}">${sortOpts}</select></div>
        <label class="lens sm ${f.savedOnly ? "on" : ""}" title="${esc(t("filters.savedOnly"))}"><input type="checkbox" id="f-saved" ${f.savedOnly ? "checked" : ""}><span class="t">★ ${esc(t("filters.savedOnly"))}</span></label>
        <button class="btn sm ghost" type="button" data-action="resetFilters">${esc(t("filters.reset"))}</button>
      </div>
      <div class="tb-row2" id="ex-row2"></div>
      <div id="ex-results"></div>`;
    renderExplorerResults();
  }

  function activeFilterChips() {
    const f = state.filters; const out = [];
    if (f.onlyProduct) out.push(`<span class="chip c-product"><span>${esc(t("filters.lensTitle"))}</span><button type="button" data-action="clearFilter" data-k="onlyProduct">✕</button></span>`);
    if (f.productPain) out.push(`<span class="chip c-product"><span>${esc(tagLabel(f.productPain))}</span><button type="button" data-action="clearFilter" data-k="productPain">✕</button></span>`);
    if (f.monoPain) out.push(`<span class="chip c-mono"><span>${esc(tagLabel(f.monoPain))}</span><button type="button" data-action="clearFilter" data-k="monoPain">✕</button></span>`);
    if (f.lang) out.push(`<span class="chip plain"><span>${esc(f.lang.toUpperCase())}</span><button type="button" data-action="clearFilter" data-k="lang">✕</button></span>`);
    if (f.genre) out.push(`<span class="chip plain"><span>${esc(ggLabel(f.genre))}</span><button type="button" data-action="clearFilter" data-k="genre">✕</button></span>`);
    if (f.installs) out.push(`<span class="chip plain"><span>${esc(fmtInstalls(f.installs))}</span><button type="button" data-action="clearFilter" data-k="installs">✕</button></span>`);
    if (f.score) out.push(`<span class="chip plain"><span>${esc(t("filters.scoreRange"))} ${esc({ low: t("filters.rLow"), mid: t("filters.rMid"), high: t("filters.rHigh") }[f.score])}</span><button type="button" data-action="clearFilter" data-k="score">✕</button></span>`);
    if (f.q) out.push(`<span class="chip plain"><span>“${esc(shortTitle(f.q, 22))}”</span><button type="button" data-action="clearFilter" data-k="q">✕</button></span>`);
    if (f.savedOnly) out.push(`<span class="chip plain"><span>★ ${esc(t("filters.savedOnly"))}</span><button type="button" data-action="clearFilter" data-k="savedOnly">✕</button></span>`);
    return out.join("");
  }

  function renderExplorerResults() {
    const list = filteredApps(); const f = state.filters; const Tt = T();
    const row2 = $("#ex-row2"); if (!row2) return;
    row2.innerHTML = `
      <span class="count">${esc(Tt.filters.showing)} <b>${fmt(list.length)}</b> ${esc(Tt.filters.of)} ${fmt(state.apps.length)} ${esc(Tt.labels.appsFound)}</span>
      ${activeFilterChips()}
      ${f.onlyProduct ? `<span class="chip c-product" title="${esc(Tt.filters.lensOnNote)}">${esc(Tt.filters.lensOnNote)}</span>` : ""}
      <span style="flex:1"></span>
      <span class="muted" style="font-size:11px">${esc(Tt.filters.export)}</span>
      <button class="btn sm" type="button" data-action="exportCsv">${esc(Tt.filters.exportCsv)}</button>
      <button class="btn sm" type="button" data-action="exportJson">${esc(Tt.filters.exportJson)}</button>
      <button class="btn sm" type="button" data-action="exportMd">${esc(Tt.filters.exportMd)}</button>`;
    const res = $("#ex-results"); if (!res) return;
    if (!list.length) { res.innerHTML = `<div class="panel empty">${esc(Tt.filters.noResults)} <button class="btn sm" type="button" data-action="resetFilters" style="margin-left:6px">${esc(Tt.filters.clear)}</button></div>`; return; }
    res.innerHTML = renderTable(list) + `<div class="card-list">${list.map(renderCard).join("")}</div>`;
  }

  function sortArrow(key) {
    const f = state.filters;
    const cur = (f.onlyProduct && (f.sort === "opportunity" || f.sort === "product")) ? "product" : f.sort;
    return cur === key ? `<span class="arr">${f.sortDir === "asc" ? "▲" : "▼"}</span>` : "";
  }

  function renderTable(list) {
    const f = state.filters; const Tt = T();
    const op = f.onlyProduct;
    const head = op
      ? `<th data-sort="rank">${esc(Tt.table.rank)}${sortArrow("product")}</th><th data-sort="title">${esc(Tt.table.app)}${sortArrow("title")}</th><th data-sort="score" class="nosort">${esc(Tt.table.rating)}</th><th data-sort="installs" style="text-align:right">${esc(Tt.table.installs)}${sortArrow("installs")}</th><th data-sort="productPain">${esc(Tt.table.productPain)}${sortArrow("productPain")}</th><th data-sort="midNeg">${esc(Tt.table.midSignal)}${sortArrow("midNeg")}</th><th data-sort="strength">${esc(Tt.table.strength)}${sortArrow("strength")}</th><th data-sort="lowShare">${esc(Tt.table.lowShare)}${sortArrow("lowShare")}</th><th class="nosort">${esc(Tt.table.saved)}</th>`
      : `<th data-sort="rank">${esc(Tt.table.rank)}${sortArrow("opportunity")}</th><th data-sort="title">${esc(Tt.table.app)}${sortArrow("title")}</th><th class="nosort">${esc(Tt.table.rating)}</th><th data-sort="installs" style="text-align:right">${esc(Tt.table.installs)}${sortArrow("installs")}</th><th data-sort="lowShare">${esc(Tt.table.lowShare)}${sortArrow("lowShare")}</th><th data-sort="productPain">${esc(Tt.table.productPain)}${sortArrow("productPain")}</th><th data-sort="monoPain">${esc(Tt.table.monoPain)}${sortArrow("monoPain")}</th><th data-sort="strength">${esc(Tt.table.strength)}${sortArrow("strength")}</th><th data-sort="midNeg">${esc(Tt.table.midSignal)}${sortArrow("midNeg")}</th><th class="nosort">${esc(Tt.table.saved)}</th>`;
    const rows = list.map((a, i) => {
      const rank = op ? a.productRank : a.legacyRank;
      const saved = !!state.bookmarks[a.id];
      const str = a.topStrength ? `<span class="chip c-pos"><span>${esc(tagLabel(a.topStrength))}</span><span class="pct">${pct(a.topStrengthShare)}</span></span>` : `<span class="cell-empty">${esc(Tt.labels.none)}</span>`;
      const midTop = (a.midNegTags || [])[0];
      const mid = midTop ? `<span class="chip c-mid"><span>${esc(tagLabel(midTop[0]))}</span><span class="pct">${pct(midTop[1] / Math.max(1, a.n3))}</span></span>` : `<span class="cell-empty">—</span>`;
      const lowCell = `<div class="v">${a.lowShare != null ? pct(a.lowShare) : "—"}</div><div class="mini-bar"><i style="width:${Math.min(100, (a.lowShare || 0) * 100)}%"></i></div>`;
      const prodCell = `<div class="cell-pain">${chipPain(a.topProductPain, a.topProductShare, "c")}${op && (a.productShare != null) ? `<span class="muted" style="font-size:10px">${esc(Tt.labels.productCore)} ${pct(a.productShare)}</span>` : ""}</div>`;
      const monoCell = `<div class="cell-pain"><span class="chip c-mono" style="opacity:.86"><span>${esc(a.topMonoPain ? tagLabel(a.topMonoPain) : "—")}</span>${a.topMonoPain ? `<span class="pct">${pct(a.topMonoShare)}</span>` : ""}</span></div>`;
      const cells = op
        ? `<td class="col-rank">${rank}</td>${appCell(a)}<td class="col-score"><div class="sc">${a.score != null ? a.score.toFixed(2) : "—"}</div><div class="rc">${fmt(a.ratings)}</div></td><td class="col-installs">${fmtInstalls(a.installs)}</td><td class="col-pain">${prodCell}</td><td class="col-mid">${mid}</td><td class="col-str">${str}</td><td class="col-low">${lowCell}</td>${actCell(a, saved)}`
        : `<td class="col-rank">${rank}</td>${appCell(a)}<td class="col-score"><div class="sc">${a.score != null ? a.score.toFixed(2) : "—"}</div><div class="rc">${fmt(a.ratings)} <span class="stars">${stars(a.score)}</span></div></td><td class="col-installs">${fmtInstalls(a.installs)}</td><td class="col-low">${lowCell}</td><td class="col-pain">${prodCell}</td><td class="col-mono">${monoCell}</td><td class="col-str">${str}</td><td class="col-mid">${mid}</td>${actCell(a, saved)}`;
      return `<tr class="row ${state.drawer.appId === a.id ? "active" : ""}" tabindex="0" data-action="openApp" data-id="${esc(a.id)}">${cells}</tr>`;
    }).join("");
    return `<div class="table-wrap"><table class="grid"><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  function appCell(a) {
    return `<td class="col-app"><div class="app-cell"><div class="app-ico" style="background:${hashColor(a.id)}">${esc(initial(a.title))}</div><div class="app-txt"><div class="app-title">${a.top5 ? `<span class="chip top5" style="height:17px;padding:0 4px;font-size:9.5px">${esc(t("labels.top5"))}${a.top5}</span>` : ""}<span>${esc(a.title)}</span></div><div class="app-sub"><span class="mini-flag">${esc(a.locale.toUpperCase())}</span> ${esc(a.dev || "")} · ${esc(ggLabel(a.gg))}</div></div></div></td>`;
  }
  function actCell(a, saved) {
    return `<td class="col-actions"><button class="icon-btn ${saved ? "on" : ""}" type="button" data-action="toggleBookmark" data-id="${esc(a.id)}" title="${esc(saved ? t("labels.saved") : t("labels.save"))}" aria-pressed="${saved ? "true" : "false"}"><svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><path d="M6 3.5h12a1 1 0 0 1 1 1V21l-7-4.2L5 21V4.5a1 1 0 0 1 1-1Z" fill="${saved ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg></button></td>`;
  }
  function renderCard(a) {
    const saved = !!state.bookmarks[a.id]; const Tt = T(); const op = state.filters.onlyProduct;
    const midTop = (a.midNegTags || [])[0];
    return `<div class="app-card" role="button" tabindex="0" data-action="openApp" data-id="${esc(a.id)}">
      <div class="ac-top"><div class="app-ico" style="background:${hashColor(a.id)}">${esc(initial(a.title))}</div><div class="app-txt"><div class="app-title">${a.top5 ? `<span class="chip top5" style="height:17px;padding:0 4px;font-size:9.5px">TOP${a.top5}</span>` : ""}<span>${esc(a.title)}</span></div><div class="app-sub"><span class="mini-flag">${esc(a.locale.toUpperCase())}</span> ${esc(a.dev || "")} · ${esc(ggLabel(a.gg))}</div></div><button class="icon-btn ${saved ? "on" : ""}" type="button" data-action="toggleBookmark" data-id="${esc(a.id)}" aria-label="bookmark" aria-pressed="${saved ? "true" : "false"}"><svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M6 3.5h12a1 1 0 0 1 1 1V21l-7-4.2L5 21V4.5a1 1 0 0 1 1-1Z" fill="${saved ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg></button></div>
      <div class="ac-metrics"><span>#${op ? a.productRank : a.legacyRank}</span><span>${esc(Tt.labels.rating)} <b>${a.score != null ? a.score.toFixed(2) : "—"}</b></span><span>${esc(Tt.labels.installs)} <b>${fmtInstalls(a.installs)}</b></span><span>${esc(Tt.labels.lowShare)} <b>${a.lowShare != null ? pct(a.lowShare) : "—"}</b></span></div>
      <div class="ac-rows">
        <div class="tag-chips"><span class="muted">${esc(Tt.labels.productPain)}</span> ${chipPain(a.topProductPain, a.topProductShare, "c")}</div>
        ${op ? "" : `<div class="tag-chips"><span class="muted">${esc(Tt.labels.monoPain)}</span> <span class="chip c-mono"><span>${esc(a.topMonoPain ? tagLabel(a.topMonoPain) : "—")}</span>${a.topMonoPain ? `<span class="pct">${pct(a.topMonoShare)}</span>` : ""}</span></div>`}
        <div class="tag-chips"><span class="muted">${esc(Tt.labels.strengthTop)}</span> ${a.topStrength ? `<span class="chip c-pos"><span>${esc(tagLabel(a.topStrength))}</span><span class="pct">${pct(a.topStrengthShare)}</span></span>` : "—"}</div>
        ${midTop ? `<div class="tag-chips"><span class="muted">${esc(Tt.labels.midSignal)}</span> <span class="chip c-mid"><span>${esc(tagLabel(midTop[0]))}</span><span class="pct">${pct(midTop[1] / Math.max(1, a.n3))}</span></span></div>` : ""}
      </div>
    </div>`;
  }

  // ---------- positioning & insight text ----------
  function positioning(app) {
    if (app.pos) return L(app.pos);
    const tt = T();
    const strength = app.topStrength ? tagLabel(app.topStrength) : null;
    const pain = app.topProductPain && app.topProductPain !== "c_other" ? tagLabel(app.topProductPain) : null;
    const fix = pain ? sent(tagText(app.topProductPain)) : sent(tt.positioning.noPain);
    const mono = app.topMonoPain ? sent(tagText(app.topMonoPain)) : sent(tt.positioning.noMono);
    const price = tt.positioning.price[app.gg] || tt.positioning.price.other;
    let tpl = tt.positioning.tpl;
    if (!strength) tpl = tt.positioning.noStrength + ". " + fix + " " + mono + " " + (state.lang === "ja" ? "価格は" : state.lang === "ko" ? "가격은 " : "Pricing: ") + price + ".";
    return tpl
      .replace("{strength}", strength || "")
      .replace("{pain}", pain || "")
      .replace("{fix}", fix)
      .replace("{mono}", mono)
      .replace("{price}", price);
  }
  function feasibilityBlock(app) {
    const tt = T(); const lv = app.feas ? app.feas.level : "caution"; const note = app.feas && tt.feas[app.feas.key] ? tt.feas[app.feas.key] : tt.feas.generic;
    return `<div class="feas"><span class="badge ${esc(lv)}">${esc(tt.labels[lv] || lv)}</span><span>${esc(note)}</span></div>`;
  }

  // ---------- drawer ----------
  function parseRows(data) {
    return (data.reviews || []).map(r => ({ s: r[0], d: r[1], t: r[2], tags: r[3] ? r[3].split(" ") : [], c: r[4], rep: !!r[5] }));
  }
  function countTags(rows, subset) {
    const c = new Map();
    rows.forEach(r => r.tags.forEach(tg => { if (!subset || subset.includes(tg)) c.set(tg, (c.get(tg) || 0) + 1); }));
    return Array.from(c.entries()).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  }
  function quotesFor(rows, tag, n, prefer) {
    const cand = rows.filter(r => r.tags.includes(tag) && (r.c || "").trim());
    const penalty = r => {
      if (prefer === "product") return r.tags.some(x => MONO_NEG.includes(x)) ? 1 : 0;
      if (prefer === "mono") return r.tags.some(x => PRODUCT_NEG.includes(x)) ? 1 : 0;
      return 0;
    };
    cand.sort((a, b) => (penalty(a) - penalty(b)) || (b.t - a.t) || String(b.d).localeCompare(String(a.d)));
    const out = [], seen = new Set();
    for (const r of cand) {
      const k = r.c.slice(0, 40); if (seen.has(k)) continue; seen.add(k);
      out.push(r); if (out.length >= (n || 3)) break;
    }
    return out;
  }
  function bundlesFor(rows, subset, nq, prefer) {
    const denom = rows.length || 1;
    return countTags(rows, subset).map(([id, n]) => ({ id, n, sh: n / denom, q: quotesFor(rows, id, nq || 3, prefer) }));
  }
  function quoteHtml(r) {
    return `<div class="quote"><div class="q-meta">${starBadge(r.s)}<span>${esc(r.d || "")}</span>${r.t ? `<span class="thumbs">${esc(t("drawer.reviews.thumbs"))} ${fmt(r.t)}</span>` : ""}${r.rep ? `<span class="reply">${esc(t("drawer.reviews.reply"))}</span>` : ""}</div><div class="q-txt">${esc(r.c)}</div></div>`;
  }
  function tagCardHtml(b, kind, opts) {
    const o = opts || {};
    const label = b.id === "c_other" ? t("tags.c_other.label") : tagLabel(b.id);
    const text = tagText(b.id);
    return `<div class="tag-card ${kind}">
      <div class="tc-h"><span class="nm">${esc(label)}</span>${o.chip || ""}<span class="cnt">${fmt(b.n)}${o.totalLabel ? " / " + fmt(o.totalLabel) : ""} · ${pct(b.sh)}</span></div>
      ${o.showPlay !== false && text ? `<div class="play">${esc(text)}</div>` : ""}
      ${b.q && b.q.length ? `<div class="quotes">${b.q.slice(0, o.maxQ || 3).map(quoteHtml).join("")}</div>` : ""}
    </div>`;
  }

  function openApp(appId, tab) {
    const app = appById(appId); if (!app) return;
    state.drawer.appId = appId;
    state.drawer.tab = tab || "overview";
    state.drawer.star = "all"; state.drawer.q = ""; state.drawer.tag = ""; state.drawer.sort = "helpful"; state.drawer.limit = 40;
    state.drawer.data = reviewCache.get(appId) || null;
    state.drawer.loading = !state.drawer.data;
    $("#overlay").hidden = false;
    const dr = $("#drawer"); dr.hidden = false;
    renderDrawer();
    if (!state.drawer.data) {
      const url = CFG.DATA_BASE + "reviews/" + encodeURIComponent(appId) + ".json";
      fetch(url).then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
        .then(data => { reviewCache.set(appId, data); if (state.drawer.appId === appId) { state.drawer.data = data; state.drawer.loading = false; renderDrawer(); } })
        .catch(() => { if (state.drawer.appId === appId) { state.drawer.loading = false; state.drawer.data = { reviews: [] }; renderDrawer(); } });
    }
    // keep explorer row highlight synced
    if (state.view === "explorer") { $$("#ex-results tr.row").forEach(tr => tr.classList.toggle("active", tr.dataset.id === appId)); }
    document.body.style.overflow = "hidden";
  }
  function closeDrawer() {
    state.drawer.appId = null; state.drawer.data = null;
    $("#drawer").hidden = true; $("#overlay").hidden = true;
    document.body.style.overflow = "";
    if (state.view === "explorer") $$("#ex-results tr.row").forEach(tr => tr.classList.remove("active"));
  }

  function renderDrawer() {
    const dr = $("#drawer"); const app = appById(state.drawer.appId);
    if (!app) { dr.innerHTML = ""; return; }
    const Tt = T(); const d = state.drawer;
    const saved = !!state.bookmarks[app.id]; const inCmp = state.compare.includes(app.id);
    const rows = d.data ? parseRows(d.data) : [];
    const low = rows.filter(r => r.s <= 2), mid = rows.filter(r => r.s === 3), high = rows.filter(r => r.s >= 4);
    const tabs = [
      ["overview", t("labels.overview"), ""],
      ["strengths", "🌟 " + t("labels.strengths"), high.length ? fmt(high.length) : ""],
      ["balanced", "⚖️ " + t("labels.balanced"), mid.length ? fmt(mid.length) : ""],
      ["pain", "⚠️ " + t("labels.pain"), low.length ? fmt(low.length) : ""],
      ["reviews", t("labels.reviews"), rows.length ? fmt(rows.length) : ""]
    ];
    const head = `<div class="drawer-head">
      <div class="dh-top">
        <div class="app-ico" style="background:${hashColor(app.id)};flex:0 0 34px;width:34px;height:34px;font-size:14px;border-radius:8px">${esc(initial(app.title))}</div>
        <div style="min-width:0"><div class="dh-title">${esc(app.title)}</div>
          <div class="dh-sub"><span>${esc(app.dev || "")}</span><span>·</span><span class="mini-flag">${esc(app.locale.toUpperCase())}</span><span>${esc(ggLabel(app.gg))}</span><span>·</span><a href="${esc(app.url)}" target="_blank" rel="noopener">${esc(t("labels.openPlay"))}</a>${app.devSite ? `<span>·</span><a href="${esc(app.devSite)}" target="_blank" rel="noopener">Web ↗</a>` : ""}</div></div>
        <div class="dh-actions">
          <button class="btn sm ${saved ? "primary" : ""}" type="button" data-action="toggleBookmark" data-id="${esc(app.id)}">${esc(saved ? "★ " + t("labels.saved") : "☆ " + t("labels.save"))}</button>
          <button class="btn sm ${inCmp ? "primary" : ""}" type="button" data-action="toggleCompare" data-id="${esc(app.id)}">${esc(inCmp ? "⇄ " + t("labels.compareIn") : "⇄ " + t("labels.compareAdd"))}</button>
          <button class="icon-btn" type="button" data-action="closeDrawer" aria-label="${esc(t("labels.close"))}">✕</button>
        </div>
      </div>
      <div class="dh-chips">
        ${app.top5 ? `<span class="chip top5">${esc(t("labels.top5"))} ${app.top5}</span>` : ""}
        <span class="chip c-product">${esc(Tt.labels.productCore)} ${pct(app.productShare)}</span>
        <span class="chip c-mono">${esc(Tt.labels.monoOps)} ${pct(app.monoShare)}</span>
        <span class="chip c-pos">${esc(t("drawer.starBucketN"))} ${fmt(rows.length)}</span>
        ${app.containsAds ? `<span class="chip plain">Ads</span>` : ""}${app.offersIAP ? `<span class="chip plain">IAP${app.iap ? " " + esc(app.iap) : ""}</span>` : ""}
        <span class="chip plain">${esc(Tt.labels.updated)} ${esc(app.updated || "—")}</span>
      </div>
      <div class="drawer-tabs">${tabs.map(([id, label, n]) => `<button class="dtab ${d.tab === id ? "active" : ""}" type="button" data-action="drawerTab" data-tab="${id}">${esc(label)}${n ? `<span class="n">${n}</span>` : ""}</button>`).join("")}</div>
    </div>`;
    let body = "";
    if (d.loading) body = `<div class="empty">Loading…</div>`;
    else if (d.tab === "overview") body = drawerOverview(app, { low, mid, high, rows });
    else if (d.tab === "strengths") body = drawerStrengths(app, { low, mid, high, rows });
    else if (d.tab === "balanced") body = drawerBalanced(app, { low, mid, high, rows });
    else if (d.tab === "pain") body = drawerPain(app, { low, mid, high, rows });
    else if (d.tab === "reviews") body = drawerReviews(app, { low, mid, high, rows });
    dr.innerHTML = head + `<div class="drawer-body" id="drawer-body">${body}</div>`;
    if (d.tab === "reviews") renderReviewList();
  }

  function scoreMetricsHtml(app, rows) {
    const Tt = T();
    return `<div class="metric-grid">
      <div class="metric"><div class="k">${esc(Tt.labels.rating)}</div><div class="v">${app.score != null ? app.score.toFixed(2) : "—"}</div><div class="s">${fmt(app.ratings)} ratings</div></div>
      <div class="metric"><div class="k">${esc(Tt.labels.installs)}</div><div class="v">${fmtInstalls(app.installs)}</div><div class="s">${fmt(app.reviewsText)} text</div></div>
      <div class="metric"><div class="k">${esc(Tt.labels.lowShare)}</div><div class="v">${app.lowShare != null ? pct(app.lowShare) : "—"}</div><div class="s">1~2★ ${fmt(Math.round((app.lowShare || 0) * (app.histogram || []).reduce((s, x) => s + x, 0)))}</div></div>
      <div class="metric"><div class="k">${esc(Tt.labels.productScore)}</div><div class="v">${(app.productScore || 0).toFixed(3)}</div><div class="s">#${app.productRank} · ${esc(Tt.labels.opportunityScore)} #${app.legacyRank}</div></div>
    </div>`;
  }
  function histogramHtml(app) {
    const h = app.histogram || [0, 0, 0, 0, 0]; const total = h.reduce((s, x) => s + x, 0) || 1;
    const colors = { 5: "#16a34a", 4: "#65a30d", 3: "#7c3aed", 2: "#ea580c", 1: "#dc2626" };
    let out = "";
    for (let s = 5; s >= 1; s--) {
      const n = h[s - 1] || 0; const w = Math.max(1, (n / total) * 100);
      out += `<div class="hist-row"><span class="lab">${s}★</span><span class="bar"><i style="width:${w}%;background:${colors[s]}"></i></span><span class="cnt">${fmt(n)} · ${pct(n / total, 1)}</span></div>`;
    }
    return `<div class="hist">${out}</div>`;
  }
  function splitBarHtml(app) {
    const Tt = T();
    const pp = app.pureProdShare || 0, both = app.bothShare || 0, pm = app.pureMonoShare || 0;
    const other = Math.max(0, 1 - pp - both - pm);
    const seg = (v, color, label) => v > 0 ? `<i style="width:${(v * 100).toFixed(1)}%;background:${color}" title="${esc(label)} ${pct(v)}"></i>` : "";
    return `<div class="split-bar">${seg(pp, "#2563eb", Tt.drawer.splitProduct)}${seg(both, "#7c3aed", Tt.drawer.splitBoth)}${seg(pm, "#d97706", Tt.drawer.splitMono)}${seg(other, "#cbd5e1", Tt.drawer.splitOther)}</div>
      <div class="split-leg"><span><i class="dot" style="background:#2563eb"></i>${esc(Tt.drawer.splitProduct)} ${pct(pp)}</span><span><i class="dot" style="background:#7c3aed"></i>${esc(Tt.drawer.splitBoth)} ${pct(both)}</span><span><i class="dot" style="background:#d97706"></i>${esc(Tt.drawer.splitMono)} ${pct(pm)}</span><span><i class="dot" style="background:#cbd5e1"></i>${esc(Tt.drawer.splitOther)} ${pct(other)}</span></div>`;
  }
  function tagBarsHtml(items, colorClass, total) {
    if (!items.length) return `<div class="cell-empty">—</div>`;
    const max = items[0][1] || 1;
    return `<div class="tag-bars">${items.slice(0, 6).map(([id, n]) => `<div class="tag-bar"><div class="tb-top"><span class="nm">${esc(id === "c_other" ? t("tags.c_other.label") : tagLabel(id))}</span><span class="n">${fmt(n)} · ${pct(n / Math.max(1, total))}</span></div><div class="track ${colorClass}"><i style="width:${Math.max(4, (n / max) * 100)}%"></i></div></div>`).join("")}</div>`;
  }

  function drawerOverview(app, { low, mid, high, rows }) {
    const Tt = T();
    const highPos = bundlesFor(high, PRODUCT_POS.concat(MONO_POS), 1);
    const midPos = bundlesFor(mid, PRODUCT_POS.concat(MONO_POS), 1);
    const midNeg = bundlesFor(mid, PRODUCT_NEG_ALL.concat(MONO_NEG), 1);
    const lowProd = bundlesFor(low, PRODUCT_NEG_ALL, 1);
    const lowMono = bundlesFor(low, MONO_NEG, 1);
    const topPos = highPos[0], topMidNeg = midNeg[0], topLowProd = lowProd.find(b => b.id !== "c_other") || lowProd[0];
    const prodPct = app.productShare || 0, monoPct = app.monoShare || 0;
    let painSummary;
    if (!topLowProd || topLowProd.id === "c_other") painSummary = t("insights.painSummaryNoProd");
    else painSummary = t("insights.painSummary").replace("{pct}", pct(prodPct)).replace("{mpct}", pct(monoPct)).replace("{tag}", tagLabel(topLowProd.id));
    let balSummary;
    if (topPos && topMidNeg) balSummary = t("insights.balancedSummary").replace("{pos}", tagLabel(topPos.id)).replace("{neg}", tagLabel(topMidNeg.id));
    else if (topMidNeg) balSummary = t("insights.balancedSummaryNegOnly").replace("{neg}", tagLabel(topMidNeg.id));
    else if (topPos) balSummary = t("insights.balancedSummaryPosOnly").replace("{pos}", tagLabel(topPos.id));
    else balSummary = t("insights.midNoPos");
    const strSummary = topPos ? t("insights.strengthSummary").replace("{n}", fmt(high.length)).replace("{tag}", tagLabel(topPos.id)).replace("{pct}", pct(topPos.sh)) : t("drawer.strengths.empty");
    const sigs = app.signals || [];
    return `
      ${scoreMetricsHtml(app, rows)}
      <div class="grid-2">
        <div>
          <div class="panel" style="margin-bottom:10px">
            <div class="panel-h"><h3>${esc(Tt.drawer.scoreDist)}</h3></div>
            ${histogramHtml(app)}
          </div>
          <div class="panel" style="margin-bottom:10px">
            <div class="panel-h"><h3>${esc(Tt.drawer.complaintSplit)}</h3><span class="sub">${fmt(low.length)} ${esc(Tt.labels.lowStar)}</span></div>
            ${splitBarHtml(app)}
            <div class="muted" style="font-size:11px;margin-top:6px">${esc(t("insights.topMonoShare").replace("{pct}", pct(monoPct)))}</div>
          </div>
          <div class="panel">
            <div class="panel-h"><h3>${esc(Tt.drawer.overviewLeft)}</h3></div>
            <div style="font-size:10.5px;font-weight:700;color:var(--accent-d);margin:4px 0 3px;text-transform:uppercase;letter-spacing:.03em">${esc(Tt.labels.productCore)}</div>
            ${tagBarsHtml((app.lowTags || []).filter(([id]) => PRODUCT_NEG_ALL.includes(id)), "bar-product", low.length || 1)}
            <div style="font-size:10.5px;font-weight:700;color:var(--amber);margin:9px 0 3px;text-transform:uppercase;letter-spacing:.03em">${esc(Tt.labels.monoOps)}</div>
            ${tagBarsHtml((app.lowTags || []).filter(([id]) => MONO_NEG.includes(id)), "bar-mono", low.length || 1)}
          </div>
        </div>
        <div>
          <div class="insight-box green"><div class="k">🌟 ${esc(Tt.drawer.benchmarkTitle)}</div><p>${esc(strSummary)}</p></div>
          <div class="insight-box purple"><div class="k">⚖️ ${esc(Tt.drawer.balancedTitle)}</div><p>${esc(balSummary)}</p></div>
          <div class="insight-box amber"><div class="k">⚠️ ${esc(Tt.labels.pain12)}</div><p>${esc(painSummary)}</p></div>
          <div class="pos-box"><div class="k">${esc(Tt.drawer.positioning)}</div><p>${esc(positioning(app))}</p></div>
          <div class="pos-box"><div class="k">${esc(Tt.drawer.demand)}</div>${sigs.length ? `<div class="tag-chips">${sigs.map(s => `<span class="chip plain">${esc(s)}</span>`).join("")}</div>` : `<div class="cell-empty">—</div>`}</div>
          <div class="pos-box"><div class="k">${esc(Tt.drawer.feasibility)}</div>${feasibilityBlock(app)}</div>
        </div>
      </div>`;
  }

  function drawerStrengths(app, { high, rows }) {
    const Tt = T(); const tt = Tt.drawer.strengths;
    if (!high.length) return `<div class="empty">${esc(tt.empty)}</div>`;
    const prod = bundlesFor(high, PRODUCT_POS, 3, "product");
    const mono = bundlesFor(high, MONO_POS, 2, "mono");
    const top = prod[0];
    const summary = top ? t("insights.strengthSummary").replace("{n}", fmt(high.length)).replace("{tag}", tagLabel(top.id)).replace("{pct}", pct(top.sh)) : "";
    return `<div class="insight-box green"><div class="k">🌟 ${esc(Tt.drawer.benchmarkTitle)}</div><p>${esc(tt.intro)}</p></div>
      ${summary ? `<div class="pos-box"><div class="k">${esc(tt.copy)}</div><p>${esc(summary)}</p></div>` : ""}
      ${prod.map(b => tagCardHtml(b, "pos", { totalLabel: high.length, maxQ: 3 })).join("")}
      ${mono.length ? `<div class="section-head" style="margin-top:14px"><h2 style="font-size:12px">${esc(tt.monoPraise)}</h2></div>` + mono.map(b => tagCardHtml(b, "mono", { totalLabel: high.length, maxQ: 2 })).join("") : ""}`;
  }
  function drawerBalanced(app, { mid, rows }) {
    const tt = T().drawer.balanced;
    if (!mid.length) return `<div class="empty">${esc(tt.empty)}</div>`;
    const pos = bundlesFor(mid, PRODUCT_POS.concat(MONO_POS), 1);
    const neg = bundlesFor(mid, PRODUCT_NEG_ALL.concat(MONO_NEG), 1);
    const topPos = pos[0], topNeg = neg[0];
    let summary;
    if (topPos && topNeg) summary = t("insights.balancedSummary").replace("{pos}", tagLabel(topPos.id)).replace("{neg}", tagLabel(topNeg.id));
    else if (topNeg) summary = t("insights.balancedSummaryNegOnly").replace("{neg}", tagLabel(topNeg.id));
    else if (topPos) summary = t("insights.balancedSummaryPosOnly").replace("{pos}", tagLabel(topPos.id));
    else summary = t("insights.midNoPos");
    const reps = mid.slice().sort((a, b) => (b.t - a.t) || String(b.d).localeCompare(String(a.d))).slice(0, 6);
    return `<div class="insight-box purple"><div class="k">⚖️ ${esc(T().drawer.balancedTitle)}</div><p>${esc(tt.intro)}</p><p style="margin-top:4px"><b>${esc(summary)}</b></p></div>
      <div class="grid-2">
        <div><div class="section-head"><h2 style="font-size:12px">👍 ${esc(tt.posTitle)}</h2></div>
          ${pos.length ? pos.map(b => tagCardHtml(b, "pos", { totalLabel: mid.length, maxQ: 1, showPlay: false })).join("") : `<div class="cell-empty">—</div>`}</div>
        <div><div class="section-head"><h2 style="font-size:12px">🔧 ${esc(tt.negTitle)}</h2></div>
          ${neg.length ? neg.map(b => tagCardHtml(b, isMono(b.id) ? "mono" : "midp", { totalLabel: mid.length, maxQ: 1 })).join("") : `<div class="cell-empty">—</div>`}</div>
      </div>
      <div class="section-head" style="margin-top:14px"><h2 style="font-size:12px">${esc(tt.quotesTitle)}</h2><span class="sub">${fmt(mid.length)}</span></div>
      <div class="quotes">${reps.map(quoteHtml).join("")}</div>`;
  }
  function drawerPain(app, { low, rows }) {
    const Tt = T(); const tt = Tt.drawer.pain;
    if (!low.length) return `<div class="empty">${esc(tt.empty)}</div>`;
    const prod = bundlesFor(low, PRODUCT_NEG, 3, "product");
    const other = low.filter(r => r.tags.length && r.tags.every(x => x === "c_other")).length;
    const mono = bundlesFor(low, MONO_NEG, 2, "mono");
    return `<div class="insight-box amber"><div class="k">⚠️ ${esc(Tt.drawer.painTitle)}</div><p>${esc(tt.intro)}</p></div>
      <div class="section-head"><h2 style="font-size:12.5px;color:var(--accent-d)">🔧 ${esc(tt.productTitle)}</h2><span class="sub">${fmt(low.length)} ${esc(Tt.labels.lowStar)}</span></div>
      ${prod.length ? prod.map(b => tagCardHtml(b, "prod", { totalLabel: low.length, maxQ: 3 })).join("") : `<div class="cell-empty">—</div>`}
      ${other ? `<div class="muted" style="font-size:11px;margin:4px 0 8px">${esc(tt.otherNote)}: ${fmt(other)}</div>` : ""}
      <div class="section-head" style="margin-top:14px"><h2 style="font-size:12.5px;color:var(--amber)">💳 ${esc(tt.monoTitle)}</h2></div>
      ${mono.length ? mono.map(b => tagCardHtml(b, "mono", { totalLabel: low.length, maxQ: 2 })).join("") : `<div class="cell-empty">—</div>`}`;
  }

  function drawerReviews(app, { rows }) {
    const Tt = T(); const d = state.drawer; const tr = Tt.drawer.reviews;
    const tagSet = countTags(rows, null);
    const tagOpts = `<option value="">${esc(tr.allTags)}</option>` + tagSet.map(([id, n]) => `<option value="${esc(id)}" ${d.tag === id ? "selected" : ""}>${esc(tagLabel(id))} (${n})</option>`).join("");
    return `<div class="review-tools">
        <div class="star-tabs" id="dr-stars">${[["all", tr.allStars], ["5", tr.s5], ["4", tr.s4], ["3", tr.s3], ["low", tr.low]].map(([v, l]) => `<button type="button" class="${d.star === v ? "on" : ""}" data-action="drawerStar" data-star="${v}">${esc(l)}</button>`).join("")}</div>
        <input class="inp" id="dr-q" type="search" placeholder="${esc(tr.search)}" value="${esc(d.q)}" style="flex:1 1 160px;min-width:140px" autocomplete="off">
        <select class="sel" id="dr-tag" aria-label="${esc(tr.tagFilter)}">${tagOpts}</select>
        <select class="sel" id="dr-sort" aria-label="sort"><option value="helpful" ${d.sort === "helpful" ? "selected" : ""}>${esc(tr.sortHelpful)}</option><option value="newest" ${d.sort === "newest" ? "selected" : ""}>${esc(tr.sortNewest)}</option><option value="oldest" ${d.sort === "oldest" ? "selected" : ""}>${esc(tr.sortOld)}</option></select>
      </div>
      <div id="dr-review-list"></div>`;
  }
  function currentDrawerRows() {
    if (!state.drawer.data) return [];
    const d = state.drawer;
    let rows = parseRows(state.drawer.data);
    if (d.star === "low") rows = rows.filter(r => r.s <= 2);
    else if (d.star !== "all") rows = rows.filter(r => String(r.s) === d.star);
    if (d.tag) rows = rows.filter(r => r.tags.includes(d.tag));
    const q = d.q.trim().toLowerCase();
    if (q) rows = rows.filter(r => (r.c || "").toLowerCase().includes(q) || r.tags.some(tg => tagLabel(tg).toLowerCase().includes(q)));
    if (d.sort === "helpful") rows.sort((a, b) => (b.t - a.t) || String(b.d).localeCompare(String(a.d)));
    else if (d.sort === "newest") rows.sort((a, b) => String(b.d).localeCompare(String(a.d)));
    else rows.sort((a, b) => String(a.d).localeCompare(String(b.d)));
    return rows;
  }
  function renderReviewList() {
    const wrap = $("#dr-review-list"); if (!wrap) return;
    const Tt = T(); const d = state.drawer; const tr = Tt.drawer.reviews;
    const all = currentDrawerRows();
    const shown = all.slice(0, d.limit);
    if (!all.length) { wrap.innerHTML = `<div class="empty">${esc(tr.empty)}</div>`; return; }
    wrap.innerHTML = `<div class="muted" style="font-size:11px;margin-bottom:4px">${esc(tr.showing)} ${fmt(shown.length)} / ${fmt(all.length)}${esc(tr.of ? " " + tr.of : "")}</div>` +
      shown.map(r => `<div class="review-item"><div class="ri-top">${starBadge(r.s)}<span>${esc(r.d || "")}</span>${r.t ? `<span class="thumbs">${esc(tr.thumbs)} ${fmt(r.t)}</span>` : ""}${r.rep ? `<span class="reply">${esc(tr.reply)}</span>` : ""}</div><div class="ri-txt">${esc(r.c)}</div><div class="ri-tags">${r.tags.map(tg => `<button type="button" class="chip" data-action="drawerTag" data-tag="${esc(tg)}">${esc(tagLabel(tg))}</button>`).join("")}</div></div>`).join("") +
      (all.length > shown.length ? `<div style="text-align:center;padding:10px 0"><button class="btn sm" type="button" data-action="reviewMore">${esc(tr.loadMore)} (${fmt(all.length - shown.length)})</button></div>` : "");
  }

  // ---------- Trends ----------
  function topAppsForTag(tag, bucket, n, gg) {
    const key = bucket === "low" ? "lowTags" : bucket === "high" ? "highPosTags" : bucket === "midNeg" ? "midNegTags" : "midPosTags";
    const arr = state.apps.filter(a => !gg || a.gg === gg).map(a => ({ a, n: ((a[key] || []).find(([id]) => id === tag) || [])[1] || 0 })).filter(x => x.n > 0).sort((x, y) => y.n - x.n || (y.a.ratings || 0) - (x.a.ratings || 0));
    return arr.slice(0, n || 3);
  }
  function renderTrends(main) {
    const Tt = T(); const tt = Tt.trends; const agg = state.meta.aggregate;
    const tags = agg.tags; const maxTag = Math.max(...Object.values(tags).map(v => Math.max(v.low, v.mid, v.high) || 0), 1);
    const tagRow = (id) => {
      const v = tags[id] || { low: 0, mid: 0, high: 0, appsLow: 0, appsMid: 0, appsHigh: 0 };
      const m = tagMeta(id); const tot = v.low + v.mid + v.high;
      return `<tr><td><span class="chip ${m.pol === "pos" ? "c-pos" : (m.family === "m" ? "c-mono" : "c-product")}">${esc(tagLabel(id))}</span></td>
        <td class="mono" style="text-align:right">${v.high ? fmt(v.high) : "—"}</td><td class="mono" style="text-align:right">${v.mid ? fmt(v.mid) : "—"}</td><td class="mono" style="text-align:right">${v.low ? fmt(v.low) : "—"}</td>
        <td class="mono" style="text-align:right">${fmt(Math.max(v.appsLow, v.appsMid, v.appsHigh))}</td>
        <td style="width:180px"><div class="mini-bar" style="min-width:120px"><i style="width:${Math.max(3, Math.min(100, (Math.max(v.low, v.mid, v.high) / maxTag) * 100))}%;background:${m.pol === "pos" ? "#15803d" : (m.family === "m" ? "#d97706" : "#2563eb")}"></i></div></td></tr>`;
    };
    const groupSection = (title, ids, color) => `<div class="section"><div class="section-head"><h2 style="font-size:12.5px;color:${color}">${esc(title)}</h2></div>
      <div class="table-wrap"><table class="grid"><thead><tr><th>${esc(tt.tagCol)}</th><th style="text-align:right">${esc(tt.highCol)}</th><th style="text-align:right">${esc(tt.midCol)}</th><th style="text-align:right">${esc(tt.lowCol)}</th><th style="text-align:right">${esc(tt.coverCol)}</th><th></th></tr></thead><tbody>${ids.map(tagRow).join("")}</tbody></table></div></div>`;

    // Heatmap
    const modes = [["product", "trends.heatModes.product", "low", "lowTags"], ["strength", "trends.heatModes.strength", "high", "highPosTags"], ["mid", "trends.heatModes.mid", "midNeg", "midNegTags"], ["mono", "trends.heatModes.mono", "low", "lowTags"]];
    const mode = state.trendMode;
    const modeDef = modes.find(m => m[0] === mode) || modes[0];
    let rowIds;
    if (mode === "product") rowIds = PRODUCT_NEG.filter(id => (tags[id] || {}).low > 0).sort((a, b) => tags[b].low - tags[a].low).slice(0, 10);
    else if (mode === "mono") rowIds = MONO_NEG.slice();
    else if (mode === "strength") rowIds = PRODUCT_POS.concat(MONO_POS).filter(id => (tags[id] || {}).high > 0).sort((a, b) => tags[b].high - tags[a].high).slice(0, 9);
    else rowIds = PRODUCT_NEG.filter(id => (tags[id] || {}).mid > 0).sort((a, b) => tags[b].mid - tags[a].mid).slice(0, 8);
    const ggs = GENRE_ORDER.filter(g => agg.heatmap[g]);
    const bucketKey = modeDef[2]; // low | high | midNeg
    const heatVal = (g, id) => {
      const h = agg.heatmap[g]; if (!h) return 0;
      const src = bucketKey === "low" ? h.low : bucketKey === "high" ? h.high : h.mid;
      return (src && src[id]) || 0;
    };
    const denomFor = g => bucketKey === "low" ? agg.heatmap[g].nLow : bucketKey === "high" ? agg.heatmap[g].nHigh : agg.heatmap[g].nMid;
    const maxPctCell = Math.max(0.001, ...rowIds.flatMap(id => ggs.map(g => heatVal(g, id) / Math.max(1, denomFor(g)))));
    const baseColor = mode === "mono" ? "217,119,6" : mode === "strength" ? "21,128,61" : mode === "mid" ? "109,40,217" : "37,99,235";
    const heatRows = rowIds.map(id => {
      const cells = ggs.map(g => {
        const n = heatVal(g, id); const p = n / Math.max(1, denomFor(g));
        const alpha = n ? 0.06 + 0.55 * (p / maxPctCell) : 0;
        const bg = n ? `rgba(${baseColor},${alpha.toFixed(2)})` : "transparent";
        const top = n ? topAppsForTag(id, bucketKey, 1, g)[0] : null;
        return `<td data-action="heatCell" data-gg="${g}" data-tag="${id}" data-mode="${mode}" title="${esc(tagLabel(id))} · ${esc(ggLabel(g))} · ${fmt(n)} (${pct(p, 1)})"><div class="heat-cell" style="background:${bg}">${n ? `<span class="hn">${fmt(n)}</span><span class="hp">${pct(p, 1)}</span>${top ? `<span class="ht">${esc(tt.topApp)} ${esc(shortTitle(top.a.title, 14))}</span>` : ""}` : `<span class="muted">·</span>`}</div></td>`;
      }).join("");
      return `<tr><th class="rowh">${esc(tagLabel(id))}</th>${cells}</tr>`;
    }).join("");
    const heatHead = `<tr><th class="rowh">${esc(tt.tagCol)}</th>${ggs.map(g => `<th>${esc(ggLabel(g))}<br><span class="muted" style="font-weight:500">${agg.heatmap[g].apps} ${esc(tt.cellApps)}</span></th>`).join("")}</tr>`;
    const heatTable = `<div class="heat-wrap"><table class="heat"><thead>${heatHead}</thead><tbody>${heatRows}</tbody></table></div>
      <div class="heat-legend"><span>0%</span><i style="background:rgba(${baseColor},.06)"></i><i style="background:rgba(${baseColor},.2)"></i><i style="background:rgba(${baseColor},.4)"></i><i style="background:rgba(${baseColor},.61)"></i><span>${pct(maxPctCell, 1)}</span></div>`;

    // Locale comparison
    const locs = agg.locales || {};
    const localeBlock = (code, title) => {
      const v = locs[code]; if (!v) return "";
      const n = v.nLow || 1;
      const prod = PRODUCT_NEG_ALL.map(id => [id, v.low[id] || 0]).filter(x => x[1] > 0).sort((a, b) => b[1] - a[1]).slice(0, 6);
      const mono = MONO_NEG.map(id => [id, v.low[id] || 0]).filter(x => x[1] > 0).sort((a, b) => b[1] - a[1]);
      const rowsHtml = arr => arr.map(([id, c]) => `<div class="stat-row"><span class="nm">${esc(id === "c_other" ? t("tags.c_other.label") : tagLabel(id))}</span><span class="tr"><i style="width:${Math.min(100, (c / n) * 100 * 2.5)}%;background:${isMono(id) ? "#d97706" : "#2563eb"}"></i></span><span class="v">${pct(c / n, 1)} · ${fmt(c)}</span></div>`).join("");
      return `<div class="panel"><div class="panel-h"><h3>${esc(title)}</h3><span class="sub">${v.apps} apps · 1~2★ ${fmt(v.nLow)} · 4~5★ ${fmt(v.nHigh)}</span></div>
        <div class="muted" style="font-size:10.5px;font-weight:700;margin:4px 0 2px">${esc(tt.familyProduct)}</div>${rowsHtml(prod)}
        <div class="muted" style="font-size:10.5px;font-weight:700;margin:8px 0 2px">${esc(tt.familyMono)}</div>${rowsHtml(mono)}</div>`;
    };

    // Learn cards
    const topHighTags = PRODUCT_POS.concat(MONO_POS).filter(id => (tags[id] || {}).high > 0).sort((a, b) => tags[b].high - tags[a].high).slice(0, 5);
    const topMidNeg = PRODUCT_NEG.filter(id => (tags[id] || {}).mid > 0).sort((a, b) => tags[b].mid - tags[a].mid).slice(0, 5);
    const topLowProd = PRODUCT_NEG.filter(id => (tags[id] || {}).low > 0).sort((a, b) => tags[b].low - tags[a].low).slice(0, 5);
    const learnCard = (title, ids, bucket, action) => `<div class="panel"><div class="panel-h"><h3>${esc(title)}</h3></div>${ids.map(id => {
      const v = tags[id] || {}; const cnt = bucket === "high" ? v.high : bucket === "mid" ? v.mid : v.low;
      const apps = topAppsForTag(id, bucket, 3);
      return `<div class="wk-item" ${action ? `data-action="${action}" data-tag="${esc(id)}"` : `data-action="jumpGenreSort" data-sort="${bucket === "high" ? "strength" : "midNeg"}"`}><div class="wi-h"><span class="wi-t">${esc(tagLabel(id))}</span><span class="wi-m">${fmt(cnt)}</span></div><p>${esc(tagText(id))}</p><div class="tag-chips" style="margin-top:4px">${apps.map(x => `<button type="button" class="chip plain" data-action="openApp" data-id="${esc(x.a.id)}">${esc(shortTitle(x.a.title, 24))} · ${fmt(x.n)}</button>`).join("")}</div></div>`;
    }).join("")}</div>`;

    main.innerHTML = `
      <div class="page-head"><div><h1>${esc(tt.title)}</h1><div class="sub">${esc(tt.sub)}</div></div><div class="grow"></div>
        <button class="btn sm" type="button" data-action="exportCsv">${esc(Tt.filters.exportCsv)}</button><button class="btn sm" type="button" data-action="exportJson">${esc(Tt.filters.exportJson)}</button><button class="btn sm" type="button" data-action="exportMd">${esc(Tt.filters.exportMd)}</button></div>
      <div class="section-head"><h2>${esc(tt.learnTitle)}</h2><span class="sub">${esc(tt.learnSub)}</span></div>
      <div class="grid-3">
        ${learnCard("🌟 " + tt.posTags, topHighTags, "high", "")}
        ${learnCard("⚖️ " + tt.midTags, topMidNeg, "mid", "")}
        ${learnCard("🔧 " + tt.negTags, topLowProd, "low", "jumpTag")}
      </div>
      <div class="section">
        <div class="section-head"><h2>${esc(tt.heatTitle)}</h2><span class="sub">${esc(tt.heatSub)}</span><div class="grow"></div>
          <div class="seg" id="heat-seg">${modes.map(([id, k]) => `<button type="button" class="${mode === id ? "on" : ""}" data-action="trendMode" data-mode="${id}">${esc(t(k))}</button>`).join("")}</div></div>
        ${heatTable}
      </div>
      <div class="section">
        <div class="section-head"><h2>${esc(tt.tagTable)}</h2><span class="sub">${esc(tt.tagTableSub)}</span></div>
        ${groupSection("🌟 " + tt.familyPos, PRODUCT_POS.concat(MONO_POS).filter(id => tags[id] && (tags[id].high || tags[id].mid)).sort((a, b) => tags[b].high - tags[a].high), "#15803d")}
        ${groupSection("🔧 " + tt.familyProduct, PRODUCT_NEG, "#1d4ed8")}
        ${groupSection("💳 " + tt.familyMono, MONO_NEG.concat(MONO_POS), "#b45309")}
      </div>
      <div class="section">
        <div class="section-head"><h2>${esc(tt.localeTitle)}</h2><span class="sub">${esc(tt.localeSub)}</span></div>
        <div class="bars-loc">${localeBlock("ko", "🇰🇷 " + T().filters.ko)}${localeBlock("en", "🌐 English")}</div>
      </div>`;
  }

  // ---------- Weekly ----------
  function isoWeek(d) {
    const date = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    const day = date.getUTCDay() || 7; date.setUTCDate(date.getUTCDate() + 4 - day);
    const y0 = new Date(Date.UTC(date.getUTCFullYear(), 0, 1));
    const w = Math.ceil((((date - y0) / 86400000) + 1) / 7);
    return { year: date.getUTCFullYear(), week: w };
  }
  function nextMondayKst() {
    const now = new Date(); const kstNow = new Date(now.getTime() + (9 * 60 - now.getTimezoneOffset()) * -60000); // rough UTC+9
    const d = new Date(); const day = d.getUTCDay(); // 0 Sun
    const add = ((8 - day) % 7) || 7;
    const nd = new Date(d.getTime() + add * 86400000);
    const y = nd.getUTCFullYear(), m = String(nd.getUTCMonth() + 1).padStart(2, "0"), dd = String(nd.getUTCDate()).padStart(2, "0");
    return `${y}-${m}-${dd} 09:00 KST`;
  }
  function renderWeekly(main) {
    const Tt = T(); const tt = Tt.weekly; const m = state.meta;
    const gen = new Date((m.generatedDay || "2026-12-25") + "T00:00:00+09:00");
    const wk = isoWeek(gen);
    const issue = `${wk.year}-W${String(wk.week).padStart(2, "0")}`;
    const topProd = state.apps.slice().sort((a, b) => (b.productScore || 0) - (a.productScore || 0)).slice(0, 5);
    const topHigh = PRODUCT_POS.filter(id => (m.aggregate.tags[id] || {}).high > 0).sort((a, b) => m.aggregate.tags[b].high - m.aggregate.tags[a].high).slice(0, 5);
    const topMid = PRODUCT_NEG.filter(id => (m.aggregate.tags[id] || {}).mid > 0).sort((a, b) => m.aggregate.tags[b].mid - m.aggregate.tags[a].mid).slice(0, 5);
    const monoWatch = state.apps.filter(a => (a.nLow >= 30) && MONO_NEG.includes(a.topMonoPain) && (a.topMonoShare || 0) >= 0.35).sort((a, b) => b.topMonoShare - a.topMonoShare).slice(0, 5);
    const opportunityHtml = topProd.map((a, i) => `<div class="wk-item" data-action="openApp" data-id="${esc(a.id)}"><div class="wi-h"><span class="wi-r">#${i + 1}</span><span class="wi-t">${esc(a.title)}</span><span class="wi-m">${(a.productScore || 0).toFixed(3)}</span></div>
      <p>${esc(positioning(a))}</p><div class="tag-chips" style="margin-top:4px">${chipPain(a.topProductPain, a.topProductShare, "c")}<span class="chip c-pos">🌟 ${esc(a.topStrength ? tagLabel(a.topStrength) : "—")} ${pct(a.topStrengthShare)}</span><span class="chip plain">${esc(fmtInstalls(a.installs))} · ${esc(Tt.labels.rating)} ${a.score != null ? a.score.toFixed(2) : "—"}</span></div></div>`).join("");
    const copyHtml = topHigh.map(id => {
      const apps = topAppsForTag(id, "high", 2);
      return `<div class="wk-item" data-action="jumpViewSort" data-sort="strength"><div class="wi-h"><span class="wi-t">${esc(tagLabel(id))}</span><span class="wi-m">${fmt(m.aggregate.tags[id].high)}</span></div><p>${esc(tagText(id))}</p><div class="tag-chips" style="margin-top:4px">${apps.map(x => `<button type="button" class="chip plain" data-action="openApp" data-id="${esc(x.a.id)}">${esc(shortTitle(x.a.title, 22))}</button>`).join("")}</div></div>`;
    }).join("");
    const midHtml = topMid.map(id => `<div class="wk-item" data-action="jumpViewSort" data-sort="midNeg"><div class="wi-h"><span class="wi-t">${esc(tagLabel(id))}</span><span class="wi-m">${fmt(m.aggregate.tags[id].mid)}</span></div><p>${esc(tagText(id))}</p></div>`).join("");
    const monoHtml = monoWatch.map(a => `<div class="wk-item" data-action="openApp" data-id="${esc(a.id)}"><div class="wi-h"><span class="wi-t">${esc(a.title)}</span><span class="wi-m">${pct(a.topMonoShare)}</span></div><p>${esc(tagLabel(a.topMonoPain))} · ${esc(fmtInstalls(a.installs))}</p></div>`).join("");
    main.innerHTML = `
      <div class="issue-hero">
        <div class="ih-main"><div class="k">${esc(tt.title)} · ${esc(tt.issue)} ${esc(issue)} · ${esc(m.generatedDay)}</div>
          <h1>${esc(tt.heroTitle)}</h1><div class="sub">${esc(tt.heroSub)}</div></div>
        <div style="display:flex;flex-direction:column;gap:6px;align-items:flex-end">
          <span class="pro-pill">PRO · ${esc(tt.preview)}</span>
          <div style="display:flex;gap:5px;flex-wrap:wrap;justify-content:flex-end">
            <button class="btn sm" type="button" data-action="exportWeeklyMd">${esc(tt.download)}</button>
            <button class="btn sm" type="button" data-action="exportCsv">${esc(tt.downloadCsv)}</button>
          </div>
        </div>
      </div>
      <div class="weekly-grid">
        <div>
          <div class="section-head"><h2>${esc(tt.topOpportunities)}</h2><span class="sub">${esc(tt.topOpportunitiesSub)}</span></div>
          ${opportunityHtml}
          <div class="section-head" style="margin-top:12px"><h2>🌟 ${esc(tt.copyBlock)}</h2><span class="sub">${esc(tt.copyBlockSub)}</span></div>
          ${copyHtml}
          <div class="section-head" style="margin-top:12px"><h2>⚖️ ${esc(tt.midBlock)}</h2><span class="sub">${esc(tt.midBlockSub)}</span></div>
          ${midHtml}
        </div>
        <div>
          <div class="panel" style="margin-bottom:10px">
            <div class="panel-h"><span class="pro-pill">${esc(tt.pro)}</span><h3>${esc(tt.proTitle)}</h3></div>
            <p style="font-size:11.5px;color:var(--txt-2);margin-bottom:8px">${esc(tt.proDesc)}</p>
            <button class="btn sm primary" type="button" data-action="proCta">${esc(tt.proCta)}</button>
          </div>
          <div class="packloop-card" style="margin-bottom:10px">
            <h3>${esc(tt.packTitle)}</h3><p>${esc(tt.packDesc)}</p>
            <a class="btn sm primary" href="${esc(CFG.PACKLOOP_URL)}" target="_blank" rel="noopener">${esc(tt.packBtn)}</a>
          </div>
          <div class="panel" style="margin-bottom:10px">
            <div class="panel-h"><h3>💳 ${esc(tt.monoBlock)}</h3></div>
            <p class="muted" style="font-size:11px;margin-bottom:5px">${esc(tt.monoBlockSub)}</p>
            ${monoHtml || `<div class="cell-empty">—</div>`}
          </div>
          <div class="panel">
            <div class="panel-h"><h3>⚙️ ${esc(tt.pipelineTitle)}</h3></div>
            <p style="font-size:11.5px;color:var(--txt-2);margin-bottom:7px">${esc(tt.pipelineDesc)}</p>
            <div class="metric-grid" style="grid-template-columns:1fr 1fr;margin-bottom:6px">
              <div class="metric"><div class="k">${esc(tt.pipelineSchedule)}</div><div class="s">${esc(tt.pipelineNext)}: ${esc(nextMondayKst())}</div></div>
              <div class="metric"><div class="k">0 KRW / mo</div><div class="s">GitHub Actions + Pages</div></div>
            </div>
            <div class="code">${esc(tt.pipelineFiles)}\nschedule: cron "0 0 * * 1"   # Mon 09:00 KST\npython scripts/weekly-update.py --commit</div>
          </div>
        </div>
      </div>`;
  }

  // ---------- modals ----------
  function openModal(kind) { state.modal = kind; renderModal(); }
  function closeModal() { state.modal = null; const m = $("#modal"); m.hidden = true; m.innerHTML = ""; }
  function renderModal() {
    const m = $("#modal"); if (!state.modal) { m.hidden = true; m.innerHTML = ""; return; }
    const Tt = T();
    let inner = "";
    if (state.modal === "bookmarks") {
      const ids = Object.keys(state.bookmarks).filter(id => appById(id));
      const b = Tt.bookmarks;
      inner = `<div class="modal-head"><h3>★ ${esc(b.title)} (${ids.length})</h3><span class="grow"></span><button class="btn sm" type="button" data-action="exportBookmarks">${esc(b.export)}</button><button class="icon-btn" type="button" data-action="closeModal">✕</button></div>
        <div class="modal-body">${ids.length ? ids.map(id => { const a = appById(id); const bm = state.bookmarks[id] || {}; return `<div class="bm-item"><div class="app-ico" style="background:${hashColor(a.id)}">${esc(initial(a.title))}</div><div class="bm-main"><div class="app-title">${esc(a.title)} <span class="mini-flag">${esc(a.locale.toUpperCase())}</span></div><div class="app-sub">${esc(a.dev || "")} · ${esc(ggLabel(a.gg))} · ${esc(Tt.labels.rating)} ${a.score != null ? a.score.toFixed(2) : "—"} · ${esc(fmtInstalls(a.installs))}</div>
          <textarea class="inp bm-note" data-note-app="${esc(id)}" placeholder="${esc(b.note)}">${esc(bm.note || "")}</textarea>
          <div style="display:flex;gap:5px;margin-top:5px"><button class="btn sm" type="button" data-action="openAppFromModal" data-id="${esc(id)}">${esc(b.open)}</button><button class="btn sm danger" type="button" data-action="removeBookmark" data-id="${esc(id)}">${esc(b.remove)}</button></div></div></div>`; }).join("") : `<div class="empty">${esc(b.empty)}</div>`}</div>`;
    } else if (state.modal === "compare") {
      const ids = state.compare.filter(id => appById(id)); const c = Tt.compare; const row = c.row;
      const appCol = a => `<a href="#" data-action="openAppFromModal" data-id="${esc(a.id)}" style="font-weight:700">${esc(a.title)}</a><div class="muted" style="font-size:10.5px">${esc(a.dev || "")} · ${esc(ggLabel(a.gg))}</div>`;
      inner = `<div class="modal-head"><h3>⇄ ${esc(c.title)} (${ids.length}/4)</h3><span class="grow"></span><button class="icon-btn" type="button" data-action="closeModal">✕</button></div>
        <div class="modal-body">${ids.length ? `<div style="overflow:auto"><table class="cmp-table"><thead><tr><th></th>${ids.map(id => `<th>${appCol(appById(id))}<div style="margin-top:4px"><button class="btn sm danger" type="button" data-action="toggleCompare" data-id="${esc(id)}">${esc(c.remove)}</button></div></th>`).join("")}</tr></thead><tbody>
          <tr><th>${esc(row.score)}</th>${ids.map(id => { const a = appById(id); return `<td class="mono">${a.score != null ? a.score.toFixed(2) : "—"} (${fmt(a.ratings)})</td>`; }).join("")}</tr>
          <tr><th>${esc(row.installs)}</th>${ids.map(id => `<td class="mono">${esc(fmtInstalls(appById(id).installs))}</td>`).join("")}</tr>
          <tr><th>${esc(row.lowShare)}</th>${ids.map(id => `<td class="mono">${pct(appById(id).lowShare)}</td>`).join("")}</tr>
          <tr><th>${esc(row.productScore)}</th>${ids.map(id => { const a = appById(id); return `<td class="mono">${(a.productScore || 0).toFixed(3)} <span class="muted">#${a.productRank}</span></td>`; }).join("")}</tr>
          <tr><th>${esc(row.productPain)}</th>${ids.map(id => { const a = appById(id); return `<td>${chipPain(a.topProductPain, a.topProductShare, "c")}</td>`; }).join("")}</tr>
          <tr><th>${esc(row.monoPain)}</th>${ids.map(id => { const a = appById(id); return `<td>${chipPain(a.topMonoPain, a.topMonoShare, "m")}</td>`; }).join("")}</tr>
          <tr><th>${esc(row.strength)}</th>${ids.map(id => { const a = appById(id); return `<td>${a.topStrength ? `<span class="chip c-pos">${esc(tagLabel(a.topStrength))} ${pct(a.topStrengthShare)}</span>` : "—"}</td>`; }).join("")}</tr>
          <tr><th>${esc(row.midSignal)}</th>${ids.map(id => { const a = appById(id); const mt = (a.midNegTags || [])[0]; return `<td>${mt ? `<span class="chip c-mid">${esc(tagLabel(mt[0]))} ${pct(mt[1] / Math.max(1, a.n3))}</span>` : "—"}</td>`; }).join("")}</tr>
          <tr><th>${esc(row.positioning)}</th>${ids.map(id => `<td style="font-size:11.5px">${esc(positioning(appById(id)))}</td>`).join("")}</tr>
          <tr><th>${esc(row.open)}</th>${ids.map(id => `<td><a href="${esc(appById(id).url)}" target="_blank" rel="noopener">${esc(Tt.labels.openPlay)}</a></td>`).join("")}</tr>
        </tbody></table></div>` : `<div class="empty">${esc(c.empty)}</div>`}</div>`;
    }
    m.innerHTML = `<div class="modal-inner">${inner}</div>`;
    m.hidden = false;
  }

  // ---------- actions ----------
  function toggleBookmark(id) {
    if (state.bookmarks[id]) { delete state.bookmarks[id]; toast(t("bookmarks.removed")); }
    else { state.bookmarks[id] = { note: "", at: new Date().toISOString() }; toast(t("bookmarks.saved")); }
    saveBookmarks(); renderChrome();
    if (state.view === "explorer") renderExplorerResults();
    if (state.drawer.appId) renderDrawer();
    if (state.modal === "bookmarks") renderModal();
  }
  function toggleCompare(id) {
    const i = state.compare.indexOf(id);
    if (i >= 0) { state.compare.splice(i, 1); toast(t("compare.removed")); }
    else { if (state.compare.length >= 4) { toast(t("compare.full")); return; } state.compare.push(id); toast(t("compare.added")); }
    saveCompare(); renderChrome();
    if (state.view === "explorer") renderExplorerResults();
    if (state.drawer.appId) renderDrawer();
    if (state.modal === "compare") renderModal();
  }
  function resetFilters() {
    state.filters = { q: "", lang: "", genre: "", installs: 0, score: "", productPain: "", monoPain: "", onlyProduct: false, savedOnly: false, sort: "opportunity", sortDir: "desc" };
    renderMain();
  }
  function clearFilter(k) {
    const f = state.filters;
    if (k === "onlyProduct" || k === "savedOnly") f[k] = false;
    else if (k === "installs") f.installs = 0;
    else f[k] = "";
    if (state.view === "explorer") renderExplorerResults();
    // sync toolbar controls
    const map = { q: "#f-q", lang: "#f-lang", genre: "#f-genre", installs: "#f-installs", score: "#f-score", productPain: "#f-prodpain", monoPain: "#f-monopain", onlyProduct: "#f-lens", savedOnly: "#f-saved" };
    const el = $(map[k] || ""); if (el) { if (el.type === "checkbox") el.checked = false; else el.value = k === "installs" ? "0" : ""; }
    if (k === "onlyProduct" || k === "savedOnly") { const lab = el && el.closest(".lens"); if (lab) lab.classList.remove("on"); }
  }
  function setLang(lang) { if (!LANGS.includes(lang)) return; state.lang = lang; saveLang(); renderChrome(); renderMain(); if (state.drawer.appId) renderDrawer(); if (state.modal) renderModal(); }

  // ---------- exports ----------
  function download(filename, text, mime) {
    const blob = new Blob([text], { type: mime || "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob); const a = document.createElement("a");
    a.href = url; a.download = filename; document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 400);
  }
  function csvCell(v) { s = String(v == null ? "" : v); return `"${s.replace(/"/g, '""')}"`; }
  var s;
  function exportCsv(listArg) {
    const list = listArg || filteredApps(); const Tt = T(); const c = Tt.export.csvCols;
    const mk = (a, i) => {
      const mt = (a.midNegTags || [])[0];
      return [i + 1, a.id, a.title, a.dev, a.locale, ggLabel(a.gg), a.score, a.ratings, a.installs, a.lowShare,
        a.productScore, a.topProductPain ? tagLabel(a.topProductPain) : "", a.topProductShare,
        a.topMonoPain ? tagLabel(a.topMonoPain) : "", a.topMonoShare,
        a.topStrength ? tagLabel(a.topStrength) : "", a.topStrengthShare,
        mt ? tagLabel(mt[0]) : "", a.nLow, a.n3, a.n4 + a.n5, positioning(a), a.url];
    };
    const header = [c.rank, c.appId, c.title, c.developer, c.locale, c.genre, c.score, c.ratings, c.installs, c.lowShare, c.productScore, c.productPain, c.productShare, c.monoPain, c.monoShare, c.strength, "strengthShare", c.midNeg, c.nLow, c.n3, c.n45, c.positioning, c.url];
    const rows = list.map((a, i) => mk(a, i).map(csvCell).join(","));
    download(`gapradar-${state.meta.generatedDay}.csv`, "\ufeff" + header.map(csvCell).join(",") + "\r\n" + rows.join("\r\n"), "text/csv;charset=utf-8");
    toast(t("export.csvDone"));
  }
  function exportJson(listArg) {
    const list = listArg || filteredApps();
    const payload = { generator: CFG.APP_NAME, generatedAt: state.meta.generatedAt, exportedAt: new Date().toISOString(), lang: state.lang, filters: state.filters, count: list.length, apps: list.map(a => ({ ...a, positioning: positioning(a) })) };
    download(`gapradar-${state.meta.generatedDay}.json`, JSON.stringify(payload, null, 2), "application/json;charset=utf-8");
    toast(t("export.jsonDone"));
  }
  function markdownReport(listArg, opts) {
    const list = listArg || filteredApps(); const Tt = T(); const m = state.meta; const w = Tt.weekly;
    const lines = [];
    const gen = new Date((m.generatedDay || "2026-12-25") + "T00:00:00+09:00"); const wk = isoWeek(gen); const issue = `${wk.year}-W${String(wk.week).padStart(2, "0")}`;
    lines.push(`# ${CFG.APP_NAME} — ${Tt.weekly.title} (${issue})`);
    lines.push("");
    lines.push(`- ${Tt.labels.updated}: ${m.generatedAt}`);
    lines.push(`- ${Tt.kpi.apps}: ${m.totals.apps} · ${Tt.kpi.reviews}: ${m.totals.reviews} (1~2★ ${m.totals.low} / 3★ ${m.totals.mid} / 4~5★ ${m.totals.high})`);
    lines.push(`- ${Tt.trends.learnSub}`);
    lines.push("");
    lines.push(`## ${Tt.weekly.topOpportunities}`);
    lines.push(`_${Tt.weekly.topOpportunitiesSub}_`);
    lines.push("");
    lines.push(`| # | ${Tt.table.app} | ${Tt.labels.rating} | ${Tt.labels.installs} | ${Tt.labels.lowShare} | ${Tt.labels.productScore} | ${Tt.labels.productPain} | ${Tt.labels.strength45} | ${Tt.labels.midSignal} |`);
    lines.push("|---|---|---:|---:|---:|---:|---|---|---|");
    const top = list.slice().sort((a, b) => (b.productScore || 0) - (a.productScore || 0)).slice(0, Math.min(list.length, opts && opts.topN || 15));
    top.forEach((a, i) => {
      const mt = (a.midNegTags || [])[0];
      lines.push(`| ${i + 1} | ${String(a.title).replace(/\|/g, "/")} | ${a.score != null ? a.score.toFixed(2) : "—"} | ${fmtInstalls(a.installs)} | ${pct(a.lowShare)} | ${(a.productScore || 0).toFixed(3)} | ${a.topProductPain ? tagLabel(a.topProductPain) + " " + pct(a.topProductShare) : "—"} | ${a.topStrength ? tagLabel(a.topStrength) + " " + pct(a.topStrengthShare) : "—"} | ${mt ? tagLabel(mt[0]) + " " + pct(mt[1] / Math.max(1, a.n3)) : "—"} |`);
    });
    lines.push("");
    lines.push(`## ${Tt.weekly.heroTitle}`);
    top.slice(0, 10).forEach((a, i) => {
      lines.push(`### ${i + 1}. ${a.title}`);
      lines.push(`- ${Tt.labels.rating} ${a.score != null ? a.score.toFixed(2) : "—"} · ${Tt.labels.installs} ${fmtInstalls(a.installs)} · ${Tt.labels.lowShare} ${pct(a.lowShare)} · ${Tt.labels.productScore} ${(a.productScore || 0).toFixed(3)} (#${a.productRank})`);
      lines.push(`- ${Tt.labels.productPain}: ${a.topProductPain ? tagLabel(a.topProductPain) + " " + pct(a.topProductShare) : "—"}`);
      lines.push(`- ${Tt.labels.monoPain}: ${a.topMonoPain ? tagLabel(a.topMonoPain) + " " + pct(a.topMonoShare) : "—"}`);
      lines.push(`- 🌟 ${Tt.labels.strengthTop}: ${a.topStrength ? tagLabel(a.topStrength) + " " + pct(a.topStrengthShare) : "—"}`);
      const mn = (a.midNegTags || [])[0], mp = (a.midPosTags || [])[0];
      lines.push(`- ⚖️ ${Tt.labels.midSignal}: ${mn ? tagLabel(mn[0]) + " " + pct(mn[1] / Math.max(1, a.n3)) : "—"}${mp ? " / +" + tagLabel(mp[0]) : ""}`);
      lines.push(`- ${Tt.drawer.positioning}: ${positioning(a)}`);
      lines.push(`- ${Tt.drawer.demand}: ${(a.signals || []).join(", ") || "—"}`);
      lines.push(`- ${Tt.drawer.feasibility}: ${Tt.labels[a.feas.level]} — ${(Tt.feas[a.feas.key] || Tt.feas.generic)}`);
      lines.push(`- Play: ${a.url}`);
      lines.push("");
    });
    lines.push(`## ${Tt.weekly.copyBlock}`);
    PRODUCT_POS.concat(MONO_POS).filter(id => (m.aggregate.tags[id] || {}).high > 0).sort((a, b) => m.aggregate.tags[b].high - m.aggregate.tags[a].high).slice(0, 8).forEach(id => {
      lines.push(`- **${tagLabel(id)}** (${fmt(m.aggregate.tags[id].high)}): ${tagText(id)}`);
    });
    lines.push("");
    lines.push(`## ${Tt.weekly.midBlock}`);
    PRODUCT_NEG.filter(id => (m.aggregate.tags[id] || {}).mid > 0).sort((a, b) => m.aggregate.tags[b].mid - m.aggregate.tags[a].mid).slice(0, 8).forEach(id => {
      lines.push(`- **${tagLabel(id)}** (${fmt(m.aggregate.tags[id].mid)}): ${tagText(id)}`);
    });
    lines.push("");
    lines.push(`---`);
    lines.push(`${CFG.COMPANY} · ${CFG.EMAIL} · ${CFG.PACKLOOP_URL}`);
    return lines.join("\n");
  }
  function exportMd(listArg) {
    download(`gapradar-weekly-${state.meta.generatedDay}.md`, markdownReport(listArg), "text/markdown;charset=utf-8");
    toast(t("export.mdDone"));
  }
  function exportBookmarks() {
    const payload = Object.keys(state.bookmarks).map(id => { const a = appById(id); return a ? { ...a, positioning: positioning(a), bookmark: state.bookmarks[id] } : { id, bookmark: state.bookmarks[id] }; });
    download(`gapradar-bookmarks-${state.meta.generatedDay}.json`, JSON.stringify({ exportedAt: new Date().toISOString(), bookmarks: payload }, null, 2), "application/json;charset=utf-8");
    toast(t("export.jsonDone"));
  }

  // ---------- events ----------
  function onActionClick(e) {
    const el = e.target.closest("[data-action]"); if (!el) return;
    const act = el.dataset.action;
    if (act === "toggleBookmark" || act === "toggleCompare" || act === "openAppFromModal") e.stopPropagation();
    switch (act) {
      case "go": state.view = el.dataset.view; if (state.view !== "explorer") { closeDrawer(); } renderChrome(); renderMain(); window.scrollTo({ top: 0 }); break;
      case "lang": setLang(el.dataset.lang); break;
      case "openApp": openApp(el.dataset.id); break;
      case "openAppFromModal": closeModal(); openApp(el.dataset.id); break;
      case "closeDrawer": closeDrawer(); break;
      case "closeOverlay": closeDrawer(); break;
      case "drawerTab": state.drawer.tab = el.dataset.tab; state.drawer.limit = 40; renderDrawer(); $("#drawer-body") && ($("#drawer-body").scrollTop = 0); break;
      case "drawerStar": state.drawer.star = el.dataset.star; state.drawer.limit = 40; syncDrawerReviewTools(); renderReviewList(); break;
      case "drawerTag": state.drawer.tag = el.dataset.tag; state.drawer.star = "all"; state.drawer.limit = 40; renderDrawer(); break;
      case "reviewMore": state.drawer.limit += 40; renderReviewList(); break;
      case "toggleBookmark": toggleBookmark(el.dataset.id); break;
      case "toggleCompare": toggleCompare(el.dataset.id); break;
      case "openBookmarks": closeModal(); openModal("bookmarks"); break;
      case "openCompare": closeModal(); openModal("compare"); break;
      case "closeModal": closeModal(); break;
      case "removeBookmark": delete state.bookmarks[el.dataset.id]; saveBookmarks(); renderChrome(); if (state.view === "explorer") renderExplorerResults(); renderModal(); toast(t("bookmarks.removed")); break;
      case "exportBookmarks": exportBookmarks(); break;
      case "exportCsv": exportCsv(); break;
      case "exportJson": exportJson(); break;
      case "exportMd": exportMd(); break;
      case "exportWeeklyMd": exportMd(state.apps.slice().sort((a, b) => (b.productScore || 0) - (a.productScore || 0))); break;
      case "resetFilters": resetFilters(); break;
      case "clearFilter": clearFilter(el.dataset.k); break;
      case "trendMode": state.trendMode = el.dataset.mode; renderMain(); break;
      case "heatCell": jumpFromHeat(el.dataset.gg, el.dataset.tag, el.dataset.mode); break;
      case "jumpTag": state.view = "explorer"; state.filters = { ...state.filters, productPain: el.dataset.tag, monoPain: "", onlyProduct: false, q: "", savedOnly: false, sort: "product" }; renderChrome(); renderMain(); window.scrollTo({ top: 0 }); break;
      case "jumpGenreSort": jumpSort(el.dataset.sort); break;
      case "jumpViewSort": jumpSort(el.dataset.sort); break;
      case "proCta": toast(T().weekly.proCta); break;
      default: break;
    }
  }
  function syncDrawerReviewTools() {
    $$("#dr-stars button").forEach(b => b.classList.toggle("on", b.dataset.star === state.drawer.star));
  }
  function jumpSort(sort) {
    state.view = "explorer"; state.filters = { ...state.filters, sort, sortDir: "desc", productPain: "", monoPain: "", onlyProduct: false, q: "", savedOnly: false };
    renderChrome(); renderMain(); window.scrollTo({ top: 0 });
  }
  function jumpFromHeat(gg, tag, mode) {
    state.view = "explorer";
    const base = { q: "", lang: "", genre: gg, installs: 0, score: "", productPain: "", monoPain: "", onlyProduct: false, savedOnly: false, sort: "opportunity", sortDir: "desc" };
    if (mode === "product") { base.productPain = tag; base.sort = "product"; }
    else if (mode === "mono") { base.monoPain = tag; }
    else if (mode === "strength") { base.sort = "strength"; }
    else if (mode === "mid") { base.sort = "midNeg"; }
    state.filters = base; renderChrome(); renderMain(); window.scrollTo({ top: 0 }); toast(t("mics.filtering"));
  }

  function bindEvents() {
    document.addEventListener("click", onActionClick);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { if (state.modal) closeModal(); else if (state.drawer.appId) closeDrawer(); }
      if ((e.key === "Enter" || e.key === " ") && e.target && e.target.matches && e.target.matches(".top5-card, .wk-item")) { e.preventDefault(); e.target.click(); }
    });
    // modal backdrop click
    $("#modal").addEventListener("click", (e) => { if (e.target.id === "modal") closeModal(); });
    // delegated input/change handlers (explorer toolbar + drawer tools)
    document.addEventListener("input", (e) => {
      const el = e.target;
      if (!el) return;
      if (el.id === "f-q") { state.filters.q = el.value; renderExplorerResults(); }
      else if (el.id === "dr-q") { state.drawer.q = el.value; state.drawer.limit = 40; renderReviewList(); }
      else if (el.dataset && el.dataset.noteApp) { const id = el.dataset.noteApp; if (state.bookmarks[id]) { state.bookmarks[id].note = el.value; saveBookmarks(); } }
    });
    document.addEventListener("change", (e) => {
      const el = e.target; if (!el || !el.id) return;
      const f = state.filters;
      if (el.id === "f-lens") { f.onlyProduct = el.checked; const lab = el.closest(".lens"); if (lab) lab.classList.toggle("on", el.checked); if (el.checked && f.sort === "opportunity") { f.sort = "product"; const s = $("#f-sort"); if (s) s.value = "product"; } renderExplorerResults(); }
      else if (el.id === "f-saved") { f.savedOnly = el.checked; const lab = el.closest(".lens"); if (lab) lab.classList.toggle("on", el.checked); renderExplorerResults(); }
      else if (el.id === "f-lang") { f.lang = el.value; renderExplorerResults(); }
      else if (el.id === "f-genre") { f.genre = el.value; renderExplorerResults(); }
      else if (el.id === "f-installs") { f.installs = Number(el.value) || 0; renderExplorerResults(); }
      else if (el.id === "f-score") { f.score = el.value; renderExplorerResults(); }
      else if (el.id === "f-prodpain") { f.productPain = el.value; renderExplorerResults(); }
      else if (el.id === "f-monopain") { f.monoPain = el.value; renderExplorerResults(); }
      else if (el.id === "f-sort") { f.sort = el.value; f.sortDir = "desc"; renderExplorerResults(); }
      else if (el.id === "dr-tag") { state.drawer.tag = el.value; state.drawer.limit = 40; renderReviewList(); }
      else if (el.id === "dr-sort") { state.drawer.sort = el.value; state.drawer.limit = 40; renderReviewList(); }
    });
    // sortable table headers (event delegation)
    document.addEventListener("click", (e) => {
      const th = e.target.closest("th[data-sort]"); if (!th) return;
      const key = th.dataset.sort; const f = state.filters;
      const map = { rank: f.onlyProduct ? "product" : "opportunity" };
      const k = map[key] || key;
      if (f.sort === k || (k === "product" && f.sort === "product") || (k === "opportunity" && f.sort === "opportunity")) {
        f.sortDir = f.sortDir === "desc" ? "asc" : "desc";
      } else { f.sort = k; f.sortDir = (key === "title" || key === "score") ? "asc" : "desc"; }
      renderExplorerResults();
    });
  }

  // ---------- init ----------
  function init() {
    loadStorage();
    bindEvents();
    renderChrome();
    const base = CFG.DATA_BASE;
    Promise.all([fetch(base + "apps.json").then(r => r.json()), fetch(base + "meta.json").then(r => r.json())])
      .then(([apps, meta]) => {
        state.apps = apps; state.meta = meta; state.loading = false;
        (meta.tags || []).forEach(tm => { state.tagMeta[tm.id] = tm; });
        // top5 fallback if meta.top5 missing
        if (!state.meta.top5) state.meta.top5 = [];
        renderChrome(); renderMain();
      })
      .catch(err => { state.loading = false; state.error = err; renderMain(); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
