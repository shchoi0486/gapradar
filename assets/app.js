/* AppRadar front-end — vanilla JS, no build step. Data from data/apps.json + data/meta.json + data/reviews/<appId>.json */
(function () {
  "use strict";
  const CFG = window.APPRADAR_CONFIG;
  const I18N = window.APPRADAR_I18N;
  const LANGS = ["ko", "en", "ja"];
  const VIEWS = ["explore", "popular", "trends", "saved", "report"];
  const DEFAULT_VIEW = "popular";
  const VIEW_ALIAS = { gap: "explore" };
  function canonicalView(v) { return VIEW_ALIAS[v] || v; }
  const FILTER_VIEWS = ["explore", "popular"];
  const MULTI_KEYS = ["role", "lang", "genre", "score", "productPain", "monoPain"];
  const SCORE_BUCKETS = { "45plus": [4.5, Infinity], "42to45": [4.2, 4.5], "36to42": [3.6, 4.2], "32to36": [3.2, 3.6], "25to32": [2.5, 3.2] };
  const PRODUCT_NEG = ["c_missing", "c_bug", "c_design", "c_ux", "c_data", "c_notif", "c_update", "c_compat", "c_accuracy", "c_privacy"];
  const MONO_NEG = ["m_ads", "m_paywall", "m_billing", "m_account"];
  const PRODUCT_POS = ["c_feature_pos", "c_design_pos", "c_ux_pos", "c_speed_pos", "c_data_pos", "c_support_pos", "c_custom_pos", "c_offline_pos"];
  const MONO_POS = ["m_ads_pos", "m_price_pos"];
  const PRODUCT_NEG_ALL = PRODUCT_NEG.concat(["c_other"]);
  const GENRE_ORDER = ["productivity", "health", "finance", "lifestyle", "family", "media", "daily", "other"];

  function defaultFilters() {
    return { q: "", lang: [], genre: [], role: [], installs: 0, minReviews: 0, score: [], productPain: [], monoPain: [], onlyProduct: false, savedOnly: false, sort: "rank", sortDir: "desc" };
  }
  function asArr(v) { return Array.isArray(v) ? v.filter(Boolean).map(String) : (v == null || v === "" ? [] : [String(v)]); }
  function makeFilters(patch) {
    const f = defaultFilters();
    if (patch) Object.keys(patch).forEach(k => { f[k] = MULTI_KEYS.includes(k) ? asArr(patch[k]) : patch[k]; });
    return f;
  }
  function defaultPopularFilters() { return makeFilters({ role: "benchmark", sort: "benchmark" }); }
  function defaultGapFilters() { return makeFilters({ role: "gap", sort: "opportunity" }); }
  function defaultFiltersFor(view) { return view === "popular" ? defaultPopularFilters() : defaultGapFilters(); }
  function scoreInBucket(sc, key) {
    const b = SCORE_BUCKETS[key]; if (!b) return true;
    return sc >= b[0] && sc < b[1];
  }
  const filterStore = { explore: defaultGapFilters(), popular: defaultPopularFilters() };

  const state = {
    lang: "ko",
    view: DEFAULT_VIEW,
    apps: [],
    meta: null,
    tagMeta: {},
    filters: filterStore.popular,
    detail: null,
    sheetOpen: false,
    sheetBound: false,
    savedTab: "bookmarks",
    modal: null,
    report: null,
    trendMode: "product",
    bookmarks: {},
    compare: [],
    loading: true,
    error: null,
    lastRoute: null
  };
  const reviewCache = new Map();
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  // ---------- icons ----------
  const ICONS = {
    explore: `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="m15.6 8.4-2.3 5-4.9 2.2 2.3-5z" fill="currentColor"/></svg>`,
    popular: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.4 14.8 9l6.1.9-4.4 4.3 1 6.1L12 17.4l-5.5 2.9 1-6.1L3.1 9.9 9.2 9z" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round"/></svg>`,
    trends: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19.5V5M4 19.5h16M8 15l3.4-4 3 2.6L19 8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    saved: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 3.5h11a1 1 0 0 1 1 1V21l-6.5-4-6.5 4V4.5a1 1 0 0 1 1-1Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>`,
    report: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 3.5h7l4 4V20a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4.5a1 1 0 0 1 1-1Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M9 12.5h6M9 16h6M13.5 3.5V8H18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    search: `<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" stroke-width="2"/><path d="m16 16 4.2 4.2" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>`,
    filter: `<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M4 7h10M18 7h2M4 17h2M10 17h10M4 12h4M12 12h8" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/><circle cx="16" cy="7" r="2" fill="#fff" stroke="currentColor" stroke-width="1.9"/><circle cx="8" cy="12" r="2" fill="#fff" stroke="currentColor" stroke-width="1.9"/><circle cx="8" cy="17" r="2" fill="#fff" stroke="currentColor" stroke-width="1.9"/></svg>`,
    back: `<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    close: `<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>`,
    download: `<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M12 4v11m0 0 4-4m-4 4-4-4M5 19h14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    doc: `<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M7 3.5h7l4 4V20a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4.5a1 1 0 0 1 1-1Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><path d="M9 12.5h6M9 16h6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>`,
    print: `<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M7 9V4.5h10V9M7 17H5.5A1.5 1.5 0 0 1 4 15.5v-4A1.5 1.5 0 0 1 5.5 10h13A1.5 1.5 0 0 1 20 11.5v4A1.5 1.5 0 0 1 18.5 17H17" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/><rect x="7" y="14" width="10" height="6.5" rx="1.2" fill="none" stroke="currentColor" stroke-width="1.9"/></svg>`,
    share: `<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M12 15.5V4m0 0L8.4 7.6M12 4l3.6 3.6M5.5 13.5V19a1.5 1.5 0 0 0 1.5 1.5h10a1.5 1.5 0 0 0 1.5-1.5v-5.5" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    copy: `<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><rect x="8.5" y="8.5" width="11" height="11" rx="2.2" fill="none" stroke="currentColor" stroke-width="1.9"/><path d="M15.5 5.5H6.7A1.7 1.7 0 0 0 5 7.2v8.8" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"/></svg>`,
    compare: `<svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path d="M4 7h13m0 0-3.2-3.2M17 7l-3.2 3.2M20 17H7m0 0 3.2-3.2M7 17l3.2 3.2" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    bookmark: (filled) => `<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M6.5 3.5h11a1 1 0 0 1 1 1V21l-6.5-4-6.5 4V4.5a1 1 0 0 1 1-1Z" fill="${filled ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round"/></svg>`
  };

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
  function stripEmoji(s) { return String(s == null ? "" : s).replace(/^[\s\u2600-\u27BF\uFE0F\u{1F300}-\u{1FAFF}]+/u, "").trim(); }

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
  function fmtCompact(n) {
    n = Number(n) || 0;
    if (n >= 1e9) return (n / 1e9).toFixed(1).replace(/\.0$/, "") + "B";
    if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + "M";
    if (n >= 1e3) return (n >= 1e5 ? Math.round(n / 1e3) : (n / 1e3).toFixed(1).replace(/\.0$/, "")) + "K";
    return fmt(n);
  }
  function roleOf(a) { return a && a.role === "benchmark" ? "benchmark" : "gap"; }
  function shortTagLabel(id) { const l = tagLabel(id || ""); return String(l).split("·")[0].trim() || l; }
  function roleLabel(a) { return roleOf(a) === "benchmark" ? T().labels.roleBenchmark : T().labels.roleGap; }
  function ratingClass(sc) { if (sc == null) return ""; return sc >= 4.2 ? "hi" : (sc < 3.6 ? "lo" : "mid"); }
  function shortTitle(s, n) { s = String(s || ""); return s.length > n ? s.slice(0, n - 1) + "…" : s; }
  function hashColor(str) {
    let h = 0; for (let i = 0; i < str.length; i++) h = (h * 31 + str.charCodeAt(i)) >>> 0;
    const pal = ["#111111", "#2563eb", "#0e7490", "#4d7c0f", "#4338ca", "#52525b", "#be123c", "#b45309", "#155e75", "#0f766e"];
    return pal[h % pal.length];
  }
  function initial(title) { const s = String(title || "?").trim(); return (s[0] || "?").toUpperCase(); }
  function ggLabel(id) {
    const m = (state.meta && state.meta.aggregate.genreGroups || []).find(g => g.id === id);
    return m ? L(m) : id;
  }
  function appById(id) { return state.apps.find(a => a.id === id); }
  function starBadge(s) { return `<span class="score-b s${s}">${s}★</span>`; }
  function chipPain(id, share, family) {
    if (!id) return `<span class="cell-empty">${esc(t("table.noPain"))}</span>`;
    const cls = family === "m" ? "c-mono" : "c-product";
    const lab = id === "c_other" ? t("tags.c_other.label") : tagLabel(id);
    return `<span class="chip ${cls}"><span>${esc(lab)}</span>${share != null ? `<span class="pct">${pct(share)}</span>` : ""}</span>`;
  }

  // ---------- storage ----------
  function getStored(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function loadStorage() {
    let bm = getStored(CFG.STORAGE_BOOKMARKS); if (!bm) bm = getStored("gapradar.bookmarks.v1");
    try { state.bookmarks = JSON.parse(bm || "{}") || {}; } catch (e) { state.bookmarks = {}; }
    let cp = getStored(CFG.STORAGE_COMPARE); if (!cp) cp = getStored("gapradar.compare.v1");
    try { const c = JSON.parse(cp || "[]"); state.compare = Array.isArray(c) ? c.filter(id => typeof id === "string").slice(0, 4) : []; } catch (e) { state.compare = []; }
    let lg = getStored(CFG.STORAGE_LANG); if (!lg) lg = getStored("gapradar.lang.v1");
    if (LANGS.includes(lg)) state.lang = lg;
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
    document.title = Tt.meta.title;
    const bn = $("#brandName"); if (bn) bn.textContent = CFG.APP_NAME;
    const ls = $("#langSwitch");
    if (ls) ls.innerHTML = LANGS.map(l => `<button type="button" class="${state.lang === l ? "on" : ""}" data-action="lang" data-lang="${l}">${l.toUpperCase()}</button>`).join("");
    renderFooter();
    renderNav();
  }
  function renderFooter() {
    const Tt = T(); const el = $("#footer"); if (!el) return;
    const day = (state.meta && state.meta.generatedDay) || "";
    el.innerHTML = `<div class="footer-in"><div class="fl"><b>${esc(CFG.COMPANY)}</b> · <a href="mailto:${esc(CFG.EMAIL)}">${esc(CFG.EMAIL)}</a></div><div class="fr">${esc(Tt.footer.source.replace("{day}", day))} ${esc(Tt.footer.disclaimer)}</div></div>`;
  }
  function renderNav() {
    const Tt = T(); const el = $("#bottomNav"); if (!el) return;
    const bmCount = Object.keys(state.bookmarks).length;
    const items = [
      ["popular", Tt.nav.popular, ICONS.popular, ""],
      ["explore", Tt.nav.explore, ICONS.explore, ""],
      ["trends", Tt.nav.trends, ICONS.trends, ""],
      ["saved", Tt.nav.saved, ICONS.saved, bmCount ? `<span class="nav-badge">${bmCount}</span>` : ""],
      ["report", Tt.nav.report, ICONS.report, ""]
    ];
    el.innerHTML = items.map(([v, label, icon, badge]) => `<button type="button" class="nav-item ${state.view === v ? "active" : ""}" data-action="go" data-view="${v}" aria-current="${state.view === v ? "page" : "false"}">${icon}<span>${esc(label)}</span>${badge}</button>`).join("");
  }

  // ---------- routing ----------
  function parseRoute() {
    const h = (location.hash || "").replace(/^#\/?/, "");
    const parts = h.split("/").filter(Boolean);
    if (parts[0] === "app" && parts[1]) return { type: "app", id: decodeURIComponent(parts[1]) };
    const v = canonicalView(parts[0]);
    if (VIEWS.includes(v)) return { type: "view", view: v };
    return { type: "view", view: DEFAULT_VIEW };
  }
  function viewHash(view) { return "#/" + (view === "explore" ? "gap" : view); }
  function syncViewFilters(nextView) {
    if (FILTER_VIEWS.includes(state.view) && state.view !== nextView) filterStore[state.view] = state.filters;
    state.view = nextView;
    if (FILTER_VIEWS.includes(nextView)) {
      if (!filterStore[nextView]) filterStore[nextView] = defaultFiltersFor(nextView);
      state.filters = filterStore[nextView];
    } else {
      state.filters = filterStore.explore;
    }
  }
  function applyRoute() {
    if (state.loading) return;
    if (state.report) closeReport(true);
    const h = location.hash || "";
    if (h === state.lastRoute) return;
    const r = parseRoute();
    if (r.type === "app") {
      if (!appById(r.id)) { changeView(DEFAULT_VIEW); return; }
      if (state.detail && state.detail.appId === r.id) { state.lastRoute = h; return; }
      openDetail(r.id, { push: false });
      state.lastRoute = h;
      return;
    }
    closeDetailUI();
    syncViewFilters(r.view || DEFAULT_VIEW);
    state.lastRoute = h;
    renderNav(); renderView(); window.scrollTo({ top: 0 });
  }
  function changeView(view) {
    view = canonicalView(view);
    if (!VIEWS.includes(view)) view = DEFAULT_VIEW;
    closeDetailUI();
    syncViewFilters(view);
    const target = viewHash(view);
    if ((location.hash || "") !== target) history.pushState({ view }, "", target);
    state.lastRoute = location.hash;
    renderChrome(); renderView(); window.scrollTo({ top: 0 });
  }

  // ---------- filtering & sorting ----------
  function filteredApps() {
    const f = state.filters;
    const q = f.q.trim().toLowerCase();
    let list = state.apps.filter(a => {
      if (f.role.length && !f.role.includes(roleOf(a))) return false;
      if (f.lang.length && !f.lang.includes(a.locale)) return false;
      if (f.genre.length && !f.genre.includes(a.gg)) return false;
      if (f.installs && (a.installs || 0) < f.installs) return false;
      if (f.minReviews && (a.ratings || 0) < f.minReviews) return false;
      if (f.score.length) {
        const sc = a.score;
        if (!(sc != null && f.score.some(k => scoreInBucket(sc, k)))) return false;
      }
      if (f.productPain.length) {
        const hit = (a.lowTags || []).some(([id]) => f.productPain.includes(id));
        if (!hit) return false;
      }
      if (f.monoPain.length) {
        const hit = (a.lowTags || []).some(([id]) => f.monoPain.includes(id));
        if (!hit) return false;
      }
      if (f.onlyProduct) {
        if ((a.productShare || 0) < 0.3 || (a.nLow || 0) < 10) return false;
      }
      if (f.savedOnly && !state.bookmarks[a.id]) return false;
      if (q) {
        const hay = [a.title, a.dev, a.id, a.genre, ggLabel(a.gg), roleLabel(a)].join(" ").toLowerCase();
        const tagHay = (a.lowTags || []).map(([id]) => tagLabel(id)).join(" ").toLowerCase();
        const posHay = (a.highPosTags || []).map(([id]) => tagLabel(id)).join(" ").toLowerCase();
        if (!hay.includes(q) && !tagHay.includes(q) && !posHay.includes(q)) return false;
      }
      return true;
    });
    const keyCanon = (f.onlyProduct && (f.sort === "rank" || f.sort === "opportunity")) ? "product" : f.sort;
    const getters = {
      rank: a => a.rankScore || 0,
      benchmark: a => a.benchmarkScore || 0,
      opportunity: a => a.legacyScore || 0,
      product: a => a.productScore || 0,
      density: a => a.productScoreDensity || 0,
      reviews: a => a.ratings || 0,
      installs: a => a.installs || 0,
      scoreDesc: a => a.score || 0,
      scoreAsc: a => a.score || 0,
      strength: a => a.strengthTopShare || 0,
      top: a => Math.log10((a.ratings || 0) + 10) * Math.log10((a.installs || 0) + 10),
      lowShare: a => a.lowShare || 0,
      productPain: a => a.topProductShare || 0,
      monoPain: a => a.topMonoShare || 0,
      midNeg: a => ((a.midNegTags && a.midNegTags[0] && a.midNegTags[0][1]) || 0) / Math.max(1, a.n3 || 1),
      fresh: a => a.fresh || 0
    };
    const g = getters[keyCanon] || getters.rank;
    const asc = f.sort === "scoreAsc" ? true : f.sortDir === "asc";
    list.sort((a, b) => {
      const va = g(a), vb = g(b);
      if (va === vb) return (a.rank || 999) - (b.rank || 999) || ((b.score || 0) - (a.score || 0));
      return asc ? (va - vb) : (vb - va);
    });
    return list;
  }
  function sheetFilterCount() {
    const f = state.filters; let n = 0;
    const defRole = state.view === "popular" ? ["benchmark"] : (state.view === "explore" ? ["gap"] : []);
    const roleSame = f.role.length === defRole.length && f.role.every((r, i) => r === defRole[i]);
    n += roleSame ? 0 : (f.role.length || 1);
    n += f.lang.length + f.genre.length + f.score.length + f.productPain.length + f.monoPain.length;
    if (f.installs) n++; if (f.minReviews) n++;
    if (f.savedOnly) n++;
    const baseSort = state.view === "popular" ? "benchmark" : "opportunity";
    if (f.sort !== baseSort) n++;
    return n;
  }
  function hasAnyActiveFilter() {
    const f = state.filters;
    return !!(f.q || sheetFilterCount() || f.onlyProduct || f.sortDir !== "desc");
  }

  // ---------- views ----------
  function renderView() {
    const main = $("#main"); if (!main) return;
    if (state.loading) { main.innerHTML = `<div class="empty">…</div>`; return; }
    if (state.error) { main.innerHTML = `<div class="empty">${esc(t("mics.dataError"))}</div>`; return; }
    if (state.view === "explore" || state.view === "popular") renderExplorer(main);
    else if (state.view === "trends") renderTrends(main);
    else if (state.view === "saved") renderSaved(main);
    else if (state.view === "report") renderReport(main);
    renderNav();
  }

  // ---------- Popular (인기앱) / Gap (틈새기회) ----------
  function quickState() {
    const f = state.filters;
    const base = !f.lang.length && !f.genre.length && !f.installs && !f.minReviews && !f.score.length && !f.productPain.length && !f.monoPain.length && !f.savedOnly && !f.q;
    const isPop = state.view === "popular";
    if (base && !f.onlyProduct && f.role.length === 1 && f.role[0] === (isPop ? "benchmark" : "gap")) {
      if (isPop) {
        if (f.sort === "benchmark") return "recommend";
        if (f.sort === "scoreDesc" || f.sort === "reviews" || f.sort === "installs") return f.sort;
      } else {
        if (f.sort === "opportunity") return "recommend";
        if (f.sort === "lowShare" || f.sort === "productPain" || f.sort === "installs") return f.sort;
      }
    }
    return "";
  }
  function renderExplorer(main) {
    const Tt = T(); const f = state.filters;
    const isPopular = state.view === "popular";
    const popCount = state.apps.filter(a => roleOf(a) === "benchmark").length;
    const gapCount = state.apps.filter(a => roleOf(a) === "gap").length;
    const head = isPopular
      ? `<div class="popular-head"><h1 class="view-title">${esc(Tt.popular.title)}</h1><div class="view-sub">${esc(Tt.popular.sub.replace("{n}", fmt(popCount)))}</div></div>`
      : `<div class="gap-head"><h1 class="view-title">${esc(Tt.gap.title)}</h1><div class="view-sub">${esc(Tt.gap.sub.replace("{n}", fmt(gapCount)))}</div></div>`;
    main.innerHTML = `
      <div class="view view-explore${isPopular ? " view-popular" : " view-gap"}">
        ${head}
        <div class="explore-top">
          <div class="search-row">
            <label class="search">
              ${ICONS.search}
              <input id="f-q" type="search" placeholder="${esc(t("filters.search"))}" value="${esc(f.q)}" autocomplete="off" enterkeyhint="search" aria-label="${esc(t("filters.search"))}">
            </label>
            <button class="filter-btn" id="btnFilter" type="button" data-action="openSheet" aria-label="${esc(Tt.app.filter)}" aria-haspopup="dialog">${ICONS.filter}<span class="fb-count" id="fbCount" hidden></span></button>
          </div>
          <div class="quick-chips" id="quickChips"></div>
        </div>
        <div class="list-info"><span id="resCount"></span><button class="link-btn" type="button" id="clearAll" data-action="resetFilters" hidden>${esc(Tt.app.clear)}</button></div>
        <div class="rank-rule" id="rankRule"></div>
        <div id="appList" class="app-list"></div>
      </div>`;
    renderQuickChips();
    renderExplorerResults();
  }
  function renderQuickChips() {
    const Tt = T(); const el = $("#quickChips"); if (!el) return;
    const qs = quickState(); const q = Tt.quick;
    const chips = state.view === "popular"
      ? [["recommend", q.recommend], ["scoreDesc", q.scoreDesc], ["reviews", q.reviews], ["installs", q.installs]]
      : [["recommend", q.recommend], ["lowShare", q.lowShare], ["productPain", q.productPain], ["installs", q.installs]];
    el.innerHTML = chips.map(([k, label]) => `<button type="button" class="qchip ${qs === k ? "on" : ""}" data-action="quick" data-q="${k}">${esc(label)}</button>`).join("");
  }
  function quickClick(kind) {
    const qEl = $("#f-q"); if (qEl) qEl.value = "";
    if (state.view === "popular") {
      const sortMap = { recommend: "benchmark", scoreDesc: "scoreDesc", reviews: "reviews", installs: "installs" };
      state.filters = makeFilters({ role: "benchmark", sort: sortMap[kind] || "benchmark" });
    } else {
      const sortMap = { recommend: "opportunity", lowShare: "lowShare", productPain: "productPain", installs: "installs" };
      state.filters = makeFilters({ role: "gap", sort: sortMap[kind] || "opportunity" });
    }
    afterFilterChange();
  }
  function ruleText() {
    const f = state.filters; const R = T().rankRule || {};
    const v = state.view === "popular" ? "popular" : "gap";
    const map = { benchmark: "recommend", opportunity: "recommend", scoreDesc: "scoreDesc", reviews: "reviews", installs: "installs", strength: "strength", lowShare: "lowShare", productPain: "productPain", product: "product", scoreAsc: "scoreAsc", rank: "rank" };
    const k = f.onlyProduct ? "product" : (map[f.sort] || "default");
    const group = R[v] || {};
    return group[k] || group.default || "";
  }
  function renderExplorerResults() {
    const list = filteredApps(); const Tt = T();
    const res = $("#appList"); if (!res) return;
    const rc = $("#resCount"); if (rc) rc.textContent = Tt.app.count.replace("{n}", fmt(list.length));
    const ca = $("#clearAll"); if (ca) ca.hidden = !hasAnyActiveFilter();
    const rr = $("#rankRule"); if (rr) rr.textContent = ruleText();
    res.innerHTML = list.length ? list.map((a, i) => renderAppCard(a, i)).join("") : `<div class="empty-box"><div>${esc(Tt.app.noResults)}</div><button class="btn sm primary" type="button" data-action="resetFilters">${esc(Tt.app.quickReset)}</button></div>`;
    updateFilterBadge();
    const ap = $("#sheetApply"); if (ap) ap.textContent = Tt.app.nApps.replace("{n}", fmt(list.length));
  }
  function renderAppCard(a, idx) {
    const Tt = T();
    const isBench = roleOf(a) === "benchmark";
    const rank = (idx || 0) + 1;
    let tagHtml = "";
    if (isBench) {
      const st = a.strengthTop ? shortTagLabel(a.strengthTop) : "";
      tagHtml = `<span class="tag blue"><span>${esc(Tt.labels.benchmarkTop)}</span>${st ? `<span class="sep">·</span><span class="ttl">${esc(st)}</span>` : ""}<span class="pct">${pct(a.strengthTopShare)}</span></span>`;
    } else {
      let painId = a.topProductPain, painShare = a.topProductShare, mono = false;
      if (!painId || painId === "c_other" || (painShare || 0) < 0.08) {
        if (a.topAnyPain) { painId = a.topAnyPain; painShare = a.topAnyShare; mono = isMono(a.topAnyPain); }
      }
      if (painId) {
        const lab = painId === "c_other" ? t("tags.c_other.label") : shortTagLabel(painId);
        tagHtml = `<span class="tag ${mono ? "mono" : "pain"}"><span>${esc(Tt.labels.painTop)}</span><span class="sep">·</span><span class="ttl">${esc(lab)}</span>${painShare != null ? `<span class="pct">${pct(painShare)}</span>` : ""}</span>`;
      }
    }
    const lowHot = (a.lowShare || 0) >= 0.4;
    const secondary = isBench
      ? `<div class="app-low">4~5★ ${esc(fmtCompact(a.nHigh != null ? a.nHigh : ((a.n4 || 0) + (a.n5 || 0))))}</div>`
      : `<div class="app-low ${lowHot ? "hot" : ""}">1~2★ ${a.lowShare != null ? pct(a.lowShare) : "—"}</div>`;
    const ggShort = String(ggLabel(a.gg)).split("·")[0].trim() || ggLabel(a.gg);
    const meta = `${ggShort} · ${fmtInstalls(a.installs)} · ${Tt.labels.reviewShort} ${fmtCompact(a.ratings || a.reviews_count || 0)}`;
    return `<article class="app-row role-${isBench ? "benchmark" : "gap"}" role="button" tabindex="0" data-action="openApp" data-id="${esc(a.id)}" data-role="${isBench ? "benchmark" : "gap"}" aria-label="#${rank} ${esc(a.title)}">
      <div class="rank-col"><span class="rank-b ${rank <= 3 ? "top" : ""}">#${rank}</span></div>
      <div class="app-ico" style="background:${hashColor(a.id)}">${esc(initial(a.title))}</div>
      <div class="app-main">
        <div class="app-name-row"><h3 class="app-name">${esc(a.title)}</h3></div>
        <div class="app-meta">${esc(meta)}</div>
        <div class="app-pain">${tagHtml}</div>
      </div>
      <div class="app-right">
        <div class="app-rating ${ratingClass(a.score)}">${a.score != null ? a.score.toFixed(2) : "—"}<span class="st">★</span></div>
        ${secondary}
      </div>
    </article>`;
  }
  function afterFilterChange() {
    renderQuickChips();
    renderExplorerResults();
    updateSheetUI();
  }
  function resetFilters() {
    state.filters = defaultFiltersFor(state.view);
    const q = $("#f-q"); if (q) q.value = "";
    afterFilterChange();
  }
  function updateFilterBadge() {
    const btn = $("#btnFilter"); if (!btn) return;
    const n = sheetFilterCount();
    btn.classList.toggle("on", n > 0);
    const badge = $("#fbCount");
    if (badge) { badge.hidden = n === 0; badge.textContent = String(n); }
  }

  // ---------- Filter sheet ----------
  function openSheet() {
    state.sheetOpen = true;
    renderSheet();
    document.body.classList.add("sheet-open");
  }
  function closeSheet() {
    state.sheetOpen = false;
    const root = $("#sheetRoot"); if (root) root.innerHTML = "";
    document.body.classList.remove("sheet-open");
  }
  function sheetChipHtml(group, options, cur, multi) {
    if (multi) {
      const arr = Array.isArray(cur) ? cur : asArr(cur);
      const all = options[0]; const rest = options.slice(1);
      return `<button type="button" class="pick ${arr.length === 0 ? "on" : ""}" data-action="sheetChip" data-group="${group}" data-value="" data-multi="1">${esc(all.label)}</button>` +
        rest.map(o => `<button type="button" class="pick ${arr.includes(String(o.v)) ? "on" : ""}" data-action="sheetChip" data-group="${group}" data-value="${esc(o.v)}" data-multi="1" aria-pressed="${arr.includes(String(o.v)) ? "true" : "false"}">${esc(o.label)}</button>`).join("");
    }
    return options.map(o => `<button type="button" class="pick ${String(cur) === String(o.v) ? "on" : ""}" data-action="sheetChip" data-group="${group}" data-value="${esc(o.v)}">${esc(o.label)}</button>`).join("");
  }
  function multiGroupHtml(group, label, options) {
    const Tt = T(); const arr = state.filters[group] || [];
    const hint = arr.length ? Tt.sheet.selectedN.replace("{n}", arr.length) : Tt.sheet.multiHint;
    return `<div class="fgroup" data-multi-group="${group}"><div class="fgroup-label"><span>${esc(label)}</span><span class="fgroup-hint${arr.length ? " on" : ""}">${esc(hint)}</span></div><div class="chip-row">${sheetChipHtml(group, options, arr, true)}</div></div>`;
  }
  function renderSheet() {
    const root = $("#sheetRoot"); if (!root) return;
    const Tt = T(); const f = state.filters;
    const genres = [{ v: "", label: t("filters.allGenre") }].concat(GENRE_ORDER.filter(g => g !== "other" || (state.meta.totals.genres || {}).other).map(g => ({ v: g, label: ggLabel(g) })));
    const langs = [{ v: "", label: t("filters.allLang") }, { v: "ko", label: t("filters.ko") }, { v: "en", label: "English" }];
    const roles = [{ v: "", label: t("sheet.typeAll") }, { v: "gap", label: t("sheet.typeGap") }, { v: "benchmark", label: t("sheet.typeBenchmark") }];
    const installs = [{ v: 0, label: t("filters.any") }, { v: 100000, label: "100K+" }, { v: 1000000, label: "1M+" }, { v: 5000000, label: "5M+" }, { v: 10000000, label: "10M+" }, { v: 50000000, label: "50M+" }];
    const reviews = [{ v: 0, label: t("filters.any") }, { v: 10000, label: t("filters.rev1e4") }, { v: 50000, label: t("filters.rev5e4") }, { v: 100000, label: t("filters.rev1e5") }, { v: 500000, label: t("filters.rev5e5") }];
    const scores = [{ v: "", label: t("filters.anyRating") }, { v: "45plus", label: t("filters.r45plus") }, { v: "42to45", label: t("filters.r42to45") }, { v: "36to42", label: t("filters.r36to42") }, { v: "32to36", label: t("filters.r32to36") }, { v: "25to32", label: t("filters.r25to32") }];
    const prodPains = [{ v: "", label: t("filters.anyProduct") }].concat(PRODUCT_NEG_ALL.map(id => ({ v: id, label: tagLabel(id) })));
    const monoPains = [{ v: "", label: t("filters.anyMono") }].concat(MONO_NEG.map(id => ({ v: id, label: tagLabel(id) })));
    const sorts = [["rank", "filters.sortRank"], ["benchmark", "filters.sortBenchmark"], ["opportunity", "filters.sortOpportunity"], ["reviews", "filters.sortReviews"], ["installs", "filters.sortInstalls"], ["scoreDesc", "filters.sortScoreDesc"], ["scoreAsc", "filters.sortScoreAsc"], ["strength", "filters.sortStrength"]];
    const sortChips = sorts.map(([v, k]) => ({ v, label: t(k) }));
    root.innerHTML = `<div class="sheet-wrap">
      <div class="sheet-backdrop" data-action="closeSheet"></div>
      <div class="sheet" role="dialog" aria-modal="true" aria-label="${esc(Tt.sheet.title)}">
        <div class="sheet-grab"></div>
        <div class="sheet-head"><h2>${esc(Tt.sheet.title)}</h2><button class="icon-btn" type="button" data-action="closeSheet" aria-label="${esc(Tt.labels.close)}">${ICONS.close}</button></div>
        <div class="sheet-body">
          ${multiGroupHtml("role", Tt.sheet.appType, roles)}
          ${multiGroupHtml("score", Tt.sheet.rating, scores)}
          <div class="fgroup"><div class="fgroup-label"><span>${esc(Tt.sheet.minReviews)}</span></div><div class="chip-row">${sheetChipHtml("minReviews", reviews, f.minReviews)}</div></div>
          <div class="fgroup"><div class="fgroup-label"><span>${esc(Tt.sheet.installs)}</span></div><div class="chip-row">${sheetChipHtml("installs", installs, f.installs)}</div></div>
          <div class="fgroup"><div class="fgroup-label"><span>${esc(Tt.sheet.sort)}</span></div><div class="chip-row">${sheetChipHtml("sort", sortChips, f.sort)}</div></div>
          ${multiGroupHtml("genre", Tt.sheet.category, genres)}
          ${multiGroupHtml("lang", Tt.sheet.language, langs)}
          ${multiGroupHtml("productPain", Tt.sheet.productPain, prodPains)}
          ${multiGroupHtml("monoPain", Tt.sheet.monoPain, monoPains)}
          <div class="fgroup"><label class="switch-row" for="f-saved"><span>${esc(Tt.sheet.savedOnly)}</span><input type="checkbox" id="f-saved" ${f.savedOnly ? "checked" : ""}></label></div>
        </div>
        <div class="sheet-foot">
          <button class="btn ghost" type="button" data-action="resetFilters">${esc(Tt.sheet.reset)}</button>
          <button class="btn primary" type="button" id="sheetApply" data-action="closeSheet">${esc(Tt.app.nApps.replace("{n}", fmt(filteredApps().length)))}</button>
        </div>
      </div>
    </div>`;
    updateSheetUI();
  }
  function updateSheetUI() {
    if (!state.sheetOpen) return;
    const f = state.filters;
    $$("#sheetRoot .pick[data-group]").forEach(b => {
      const g = b.dataset.group; const v = b.dataset.value;
      if (b.dataset.multi) {
        const arr = Array.isArray(f[g]) ? f[g] : [];
        const on = v === "" ? arr.length === 0 : arr.includes(v);
        b.classList.toggle("on", on);
        if (b.hasAttribute("aria-pressed")) b.setAttribute("aria-pressed", on ? "true" : "false");
      } else {
        const cur = (g === "installs" || g === "minReviews") ? String(f[g] || 0) : String(f[g] == null ? "" : f[g]);
        b.classList.toggle("on", cur === v);
      }
    });
    $$("#sheetRoot .fgroup[data-multi-group]").forEach(el => {
      const g = el.dataset.multiGroup; const arr = Array.isArray(f[g]) ? f[g] : [];
      const hint = el.querySelector(".fgroup-hint");
      if (hint) { hint.textContent = arr.length ? T().sheet.selectedN.replace("{n}", arr.length) : T().sheet.multiHint; hint.classList.toggle("on", arr.length > 0); }
    });
    const sv = $("#f-saved"); if (sv) sv.checked = !!f.savedOnly;
    const ap = $("#sheetApply"); if (ap) ap.textContent = T().app.nApps.replace("{n}", fmt(filteredApps().length));
  }
  function sheetChip(group, value) {
    const f = state.filters;
    if (group === "installs" || group === "minReviews") { const v = Number(value) || 0; f[group] = f[group] === v ? 0 : v; }
    else if (group === "sort") { f.sort = value; f.sortDir = "desc"; }
    else if (MULTI_KEYS.includes(group)) {
      if (value === "") f[group] = [];
      else {
        const arr = Array.isArray(f[group]) ? f[group].slice() : [];
        const i = arr.indexOf(value);
        if (i >= 0) arr.splice(i, 1); else arr.push(value);
        f[group] = arr;
      }
      if (group === "role") {
        if (f.role.length === 1 && f.role[0] === "benchmark" && ["opportunity", "lowShare", "productPain"].includes(f.sort)) f.sort = "benchmark";
        if (f.role.length === 1 && f.role[0] === "gap" && f.sort === "benchmark") f.sort = "opportunity";
      }
    }
    else { f[group] = String(f[group] || "") === value ? "" : value; }
    afterFilterChange();
  }

  // ---------- Detail page ----------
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
  function benchPositioning(app) {
    const tt = T(); const st = app.strengthTop || app.topStrength;
    const n = app.nHigh != null ? app.nHigh : ((app.n4 || 0) + (app.n5 || 0));
    const sh = app.strengthTopShare != null ? app.strengthTopShare : (app.topStrengthShare || 0);
    if (!st) return sent(tt.positioning.noStrength);
    return `${tt.labels.benchmarkTop}: '${tagLabel(st)}' — ${t("insights.strengthSummary").replace("{n}", fmt(n)).replace("{tag}", tagLabel(st)).replace("{pct}", pct(sh))} ${sent(tagText(st))}`;
  }
  function feasibilityBlock(app) {
    const tt = T(); const lv = app.feas ? app.feas.level : "caution"; const note = app.feas && tt.feas[app.feas.key] ? tt.feas[app.feas.key] : tt.feas.generic;
    return `<div class="feas"><span class="badge ${esc(lv)}">${esc(tt.labels[lv] || lv)}</span><span>${esc(note)}</span></div>`;
  }

  function openApp(appId, tab) { openDetail(appId, { push: true, tab }); }
  function openDetail(appId, opts) {
    opts = opts || {};
    const app = appById(appId); if (!app) return;
    if (state.sheetOpen) closeSheet();
    state.detail = {
      appId, tab: opts.tab || "overview", star: "all", q: "", tag: "", sort: "helpful", limit: 40,
      data: reviewCache.get(appId) || null, loading: !reviewCache.get(appId)
    };
    if (opts.push) {
      history.pushState({ app: appId, from: state.view }, "", "#/app/" + encodeURIComponent(appId));
      state.lastRoute = location.hash;
    }
    document.body.classList.add("detail-open");
    renderDetail();
    if (!state.detail.data) {
      const url = CFG.DATA_BASE + "reviews/" + encodeURIComponent(appId) + ".json";
      fetch(url).then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
        .then(data => {
          reviewCache.set(appId, data);
          if (state.detail && state.detail.appId === appId) { state.detail.data = data; state.detail.loading = false; renderDetail({ keepScroll: true }); }
        })
        .catch(() => {
          if (state.detail && state.detail.appId === appId) { state.detail.loading = false; state.detail.data = { reviews: [] }; renderDetail({ keepScroll: true }); }
        });
    }
  }
  function closeDetailUI() {
    state.detail = null;
    document.body.classList.remove("detail-open");
    const dr = $("#detail"); if (dr) { dr.hidden = true; dr.innerHTML = ""; }
  }
  function closeDetail() {
    if (history.state && history.state.app) { history.back(); return; }
    closeDetailUI();
    const target = "#/" + state.view;
    history.replaceState({ view: state.view }, "", target);
    state.lastRoute = location.hash;
    renderChrome(); renderView(); window.scrollTo({ top: 0 });
  }
  function renderDetail(opts) {
    opts = opts || {};
    const dr = $("#detail"); const d = state.detail;
    if (!d) { if (dr) { dr.hidden = true; dr.innerHTML = ""; } return; }
    const app = appById(d.appId); if (!app) { closeDetailUI(); return; }
    const prevScroll = opts.keepScroll && $("#detailScroll") ? $("#detailScroll").scrollTop : 0;
    const Tt = T();
    const saved = !!state.bookmarks[app.id]; const inCmp = state.compare.includes(app.id);
    const rows = d.data ? parseRows(d.data) : [];
    const low = rows.filter(r => r.s <= 2), mid = rows.filter(r => r.s === 3), high = rows.filter(r => r.s >= 4);
    const tabs = [
      ["overview", Tt.labels.overview, ""],
      ["strengths", Tt.labels.strengths, high.length ? fmt(high.length) : ""],
      ["balanced", Tt.labels.balanced, mid.length ? fmt(mid.length) : ""],
      ["pain", Tt.labels.pain, low.length ? fmt(low.length) : ""],
      ["reviews", Tt.labels.reviews, rows.length ? fmt(rows.length) : ""]
    ];
    let body = "";
    if (d.loading) body = `<div class="empty">…</div>`;
    else if (d.tab === "overview") body = contentOverview(app, { low, mid, high, rows });
    else if (d.tab === "strengths") body = contentStrengths(app, { low, mid, high, rows });
    else if (d.tab === "balanced") body = contentBalanced(app, { low, mid, high, rows });
    else if (d.tab === "pain") body = contentPain(app, { low, mid, high, rows });
    else if (d.tab === "reviews") body = contentReviews(app, { low, mid, high, rows });
    dr.innerHTML = `
      <div class="detail-topbar">
        <button class="icon-btn" type="button" data-action="closeDetail" aria-label="${esc(t("detail.back"))}">${ICONS.back}</button>
        <div class="dt-label">${esc(app.title)}</div>
        <div class="dt-actions">
          <button class="icon-btn ${saved ? "on" : ""}" type="button" data-action="toggleBookmark" data-id="${esc(app.id)}" aria-label="${esc(saved ? Tt.labels.saved : Tt.labels.save)}" aria-pressed="${saved ? "true" : "false"}">${ICONS.bookmark(saved)}</button>
          <button class="icon-btn ${inCmp ? "on" : ""}" type="button" data-action="toggleCompare" data-id="${esc(app.id)}" aria-label="${esc(inCmp ? Tt.labels.compareIn : Tt.labels.compareAdd)}" aria-pressed="${inCmp ? "true" : "false"}">${ICONS.compare}</button>
        </div>
      </div>
      <div class="detail-scroll" id="detailScroll">
        <div class="detail-inner">
          <div class="d-hero">
            <div class="app-ico" style="background:${hashColor(app.id)}">${esc(initial(app.title))}</div>
            <div class="d-hero-main">
              <h1>${esc(app.title)}</h1>
              <div class="d-dev"><span class="role-pill ${roleOf(app)}">${esc(roleLabel(app))}</span><span>${esc(app.dev || "")}</span><span>·</span><span>${esc(ggLabel(app.gg))}</span><span>·</span><span>${esc(app.locale.toUpperCase())}</span></div>
            </div>
          </div>
          <div class="d-stats">
            <div class="d-stat"><div class="k">${esc(Tt.labels.rating)}</div><div class="v ${ratingClass(app.score) === "hi" ? "blue" : (ratingClass(app.score) === "lo" ? "coral" : "")}">${app.score != null ? app.score.toFixed(2) : "—"}</div></div>
            <div class="d-stat"><div class="k">${esc(Tt.labels.installs)}</div><div class="v">${esc(fmtInstalls(app.installs))}</div></div>
            <div class="d-stat"><div class="k">${roleOf(app) === "benchmark" ? esc(Tt.labels.reviewStat) : esc(Tt.labels.lowShare)}</div><div class="v ${(app.lowShare || 0) >= 0.4 && roleOf(app) !== "benchmark" ? "coral" : ""}">${roleOf(app) === "benchmark" ? esc(fmtCompact(app.ratings || 0)) : (app.lowShare != null ? pct(app.lowShare) : "—")}</div></div>
            ${roleOf(app) === "benchmark"
              ? `<div class="d-stat"><div class="k">${esc(Tt.labels.benchmarkScore)}</div><div class="v blue">${(app.benchmarkScore || 0).toFixed(1)}<span class="rank-n">#${app.benchmarkRank || "—"}</span></div></div>`
              : `<div class="d-stat"><div class="k">${esc(Tt.labels.productScore)}</div><div class="v blue">${(app.productScore || 0).toFixed(3)}<span class="rank-n">#${app.productRank || "—"}</span></div></div>`}
          </div>
          <div class="d-actions">
            <button class="btn sm ${saved ? "primary" : ""}" type="button" data-action="toggleBookmark" data-id="${esc(app.id)}">${ICONS.bookmark(saved)} ${esc(saved ? Tt.labels.saved : Tt.labels.save)}</button>
            <button class="btn sm ${inCmp ? "primary" : ""}" type="button" data-action="toggleCompare" data-id="${esc(app.id)}">${ICONS.compare} ${esc(inCmp ? Tt.labels.compareIn : Tt.labels.compareAdd)}</button>
            <button class="btn sm" type="button" data-action="openReport" data-kind="app" data-id="${esc(app.id)}">${ICONS.doc} ${esc(t("detail.exportApp"))}</button>
            <a class="btn sm" href="${esc(app.url)}" target="_blank" rel="noopener">${esc(Tt.labels.openPlay)}</a>
          </div>
          <div class="d-tabs" id="detailTabs" role="tablist">${tabs.map(([id, label, n]) => `<button class="dtab ${d.tab === id ? "active" : ""}" type="button" role="tab" aria-selected="${d.tab === id ? "true" : "false"}" data-action="detailTab" data-tab="${id}">${esc(label)}${n ? `<span class="n">${n}</span>` : ""}</button>`).join("")}</div>
          <div class="d-body" id="detailBody">${body}</div>
        </div>
      </div>`;
    dr.hidden = false;
    const sc = $("#detailScroll"); if (sc) sc.scrollTop = prevScroll;
    if (d.tab === "reviews") renderReviewList();
  }

  function histogramHtml(app) {
    const h = app.histogram || [0, 0, 0, 0, 0]; const total = h.reduce((s, x) => s + x, 0) || 1;
    const colors = { 5: "#1d4ed8", 4: "#60a5fa", 3: "#a1a1aa", 2: "#ff8a8c", 1: "#ff4d4f" };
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
    return `<div class="split-bar">${seg(pp, "#2563eb", Tt.drawer.splitProduct)}${seg(both, "#93c5fd", Tt.drawer.splitBoth)}${seg(pm, "#71717a", Tt.drawer.splitMono)}${seg(other, "#e5e7eb", Tt.drawer.splitOther)}</div>
      <div class="split-leg"><span><i class="dot" style="background:#2563eb"></i>${esc(Tt.drawer.splitProduct)} ${pct(pp)}</span><span><i class="dot" style="background:#93c5fd"></i>${esc(Tt.drawer.splitBoth)} ${pct(both)}</span><span><i class="dot" style="background:#71717a"></i>${esc(Tt.drawer.splitMono)} ${pct(pm)}</span><span><i class="dot" style="background:#e5e7eb"></i>${esc(Tt.drawer.splitOther)} ${pct(other)}</span></div>`;
  }
  function tagBarsHtml(items, colorClass, total) {
    if (!items.length) return `<div class="cell-empty">—</div>`;
    const max = items[0][1] || 1;
    return `<div class="tag-bars">${items.slice(0, 6).map(([id, n]) => `<div class="tag-bar"><div class="tb-top"><span class="nm">${esc(id === "c_other" ? t("tags.c_other.label") : tagLabel(id))}</span><span class="n">${fmt(n)} · ${pct(n / Math.max(1, total))}</span></div><div class="track ${colorClass}"><i style="width:${Math.max(4, (n / max) * 100)}%"></i></div></div>`).join("")}</div>`;
  }

  function contentOverview(app, { low, mid, high, rows }) {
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
    const chips = `<div class="d-chips">
      <span class="tag ${roleOf(app) === "benchmark" ? "blue" : "pain"}">${esc(roleLabel(app))}</span>
      ${roleOf(app) === "benchmark" ? `<span class="tag dark">#${app.benchmarkRank || "—"}</span>` : `<span class="tag dark">#${app.legacyRank || "—"}</span>`}
      ${app.top5 ? `<span class="tag dark">${esc(Tt.labels.top5)} ${app.top5}</span>` : ""}
      <span class="tag mono">${esc(Tt.labels.productCore)} ${pct(app.productShare)}</span>
      <span class="tag mono">${esc(Tt.labels.monoOps)} ${pct(app.monoShare)}</span>
      <span class="tag blue">${esc(Tt.labels.starBucketN)} ${fmt(rows.length)}</span>
      ${app.containsAds ? `<span class="tag ghost">Ads</span>` : ""}${app.offersIAP ? `<span class="tag ghost">IAP${app.iap ? " " + esc(app.iap) : ""}</span>` : ""}
      <span class="tag ghost">${esc(Tt.labels.updated)} ${esc(app.updated || "—")}</span>
    </div>`;
    return `${chips}
      <div class="grid-2">
        <div>
          <div class="panel mb">
            <div class="panel-h"><h3>${esc(Tt.drawer.scoreDist)}</h3></div>
            ${histogramHtml(app)}
          </div>
          <div class="panel mb">
            <div class="panel-h"><h3>${esc(Tt.drawer.complaintSplit)}</h3><span class="sub">${fmt(low.length)} ${esc(Tt.labels.lowStar)}</span></div>
            ${splitBarHtml(app)}
            <div class="muted" style="font-size:11px;margin-top:6px">${esc(t("insights.topMonoShare").replace("{pct}", pct(monoPct)))}</div>
          </div>
          <div class="panel">
            <div class="panel-h"><h3>${esc(Tt.drawer.overviewLeft)}</h3></div>
            <div class="sub-k blue">${esc(Tt.labels.productCore)}</div>
            ${tagBarsHtml((app.lowTags || []).filter(([id]) => PRODUCT_NEG_ALL.includes(id)), "bar-product", low.length || 1)}
            <div class="sub-k zinc" style="margin-top:10px">${esc(Tt.labels.monoOps)}</div>
            ${tagBarsHtml((app.lowTags || []).filter(([id]) => MONO_NEG.includes(id)), "bar-mono", low.length || 1)}
          </div>
        </div>
        <div>
          <div class="insight-box green"><div class="k">${esc(stripEmoji(Tt.drawer.benchmarkTitle))}</div><p>${esc(strSummary)}</p></div>
          <div class="insight-box purple"><div class="k">${esc(stripEmoji(Tt.drawer.balancedTitle))}</div><p>${esc(balSummary)}</p></div>
          <div class="insight-box amber"><div class="k">${esc(stripEmoji(Tt.labels.pain12))}</div><p>${esc(painSummary)}</p></div>
          <div class="pos-box"><div class="k">${esc(roleOf(app) === "benchmark" ? Tt.drawer.benchmarkPositioning : Tt.drawer.positioning)}</div><p>${esc(roleOf(app) === "benchmark" ? benchPositioning(app) : positioning(app))}</p></div>
          <div class="pos-box"><div class="k">${esc(Tt.drawer.demand)}</div>${sigs.length ? `<div class="tag-chips">${sigs.map(s => `<span class="chip plain">${esc(s)}</span>`).join("")}</div>` : `<div class="cell-empty">—</div>`}</div>
          <div class="pos-box"><div class="k">${esc(Tt.drawer.feasibility)}</div>${feasibilityBlock(app)}</div>
        </div>
      </div>`;
  }

  function contentStrengths(app, { high }) {
    const Tt = T(); const tt = Tt.drawer.strengths;
    if (!high.length) return `<div class="empty-box">${esc(tt.empty)}</div>`;
    const prod = bundlesFor(high, PRODUCT_POS, 3, "product");
    const mono = bundlesFor(high, MONO_POS, 2, "mono");
    const top = prod[0];
    const summary = top ? t("insights.strengthSummary").replace("{n}", fmt(high.length)).replace("{tag}", tagLabel(top.id)).replace("{pct}", pct(top.sh)) : "";
    return `<div class="insight-box green"><div class="k">${esc(stripEmoji(Tt.drawer.benchmarkTitle))}</div><p>${esc(tt.intro)}</p></div>
      ${summary ? `<div class="pos-box"><div class="k">${esc(tt.copy)}</div><p>${esc(summary)}</p></div>` : ""}
      ${prod.map(b => tagCardHtml(b, "pos", { totalLabel: high.length, maxQ: 3 })).join("")}
      ${mono.length ? `<div class="section-head" style="margin-top:14px"><h2 style="font-size:13px">${esc(tt.monoPraise)}</h2></div>` + mono.map(b => tagCardHtml(b, "mono", { totalLabel: high.length, maxQ: 2 })).join("") : ""}`;
  }
  function contentBalanced(app, { mid }) {
    const tt = T().drawer.balanced;
    if (!mid.length) return `<div class="empty-box">${esc(tt.empty)}</div>`;
    const pos = bundlesFor(mid, PRODUCT_POS.concat(MONO_POS), 1);
    const neg = bundlesFor(mid, PRODUCT_NEG_ALL.concat(MONO_NEG), 1);
    const topPos = pos[0], topNeg = neg[0];
    let summary;
    if (topPos && topNeg) summary = t("insights.balancedSummary").replace("{pos}", tagLabel(topPos.id)).replace("{neg}", tagLabel(topNeg.id));
    else if (topNeg) summary = t("insights.balancedSummaryNegOnly").replace("{neg}", tagLabel(topNeg.id));
    else if (topPos) summary = t("insights.balancedSummaryPosOnly").replace("{pos}", tagLabel(topPos.id));
    else summary = t("insights.midNoPos");
    const reps = mid.slice().sort((a, b) => (b.t - a.t) || String(b.d).localeCompare(String(a.d))).slice(0, 6);
    return `<div class="insight-box purple"><div class="k">${esc(stripEmoji(T().drawer.balancedTitle))}</div><p>${esc(tt.intro)}</p><p style="margin-top:4px"><b>${esc(summary)}</b></p></div>
      <div class="grid-2">
        <div><div class="section-head"><h2 style="font-size:13px">${esc(tt.posTitle)}</h2></div>
          ${pos.length ? pos.map(b => tagCardHtml(b, "pos", { totalLabel: mid.length, maxQ: 1, showPlay: false })).join("") : `<div class="cell-empty">—</div>`}</div>
        <div><div class="section-head"><h2 style="font-size:13px">${esc(tt.negTitle)}</h2></div>
          ${neg.length ? neg.map(b => tagCardHtml(b, isMono(b.id) ? "mono" : "midp", { totalLabel: mid.length, maxQ: 1 })).join("") : `<div class="cell-empty">—</div>`}</div>
      </div>
      <div class="section-head" style="margin-top:14px"><h2 style="font-size:13px">${esc(tt.quotesTitle)}</h2><span class="sub">${fmt(mid.length)}</span></div>
      <div class="quotes">${reps.map(quoteHtml).join("")}</div>`;
  }
  function contentPain(app, { low }) {
    const Tt = T(); const tt = Tt.drawer.pain;
    if (!low.length) return `<div class="empty-box">${esc(tt.empty)}</div>`;
    const prod = bundlesFor(low, PRODUCT_NEG, 3, "product");
    const other = low.filter(r => r.tags.length && r.tags.every(x => x === "c_other")).length;
    const mono = bundlesFor(low, MONO_NEG, 2, "mono");
    return `<div class="insight-box amber"><div class="k">${esc(stripEmoji(Tt.drawer.painTitle))}</div><p>${esc(tt.intro)}</p></div>
      <div class="section-head"><h2 style="font-size:13px">${esc(tt.productTitle)}</h2><span class="sub">${fmt(low.length)} ${esc(Tt.labels.lowStar)}</span></div>
      ${prod.length ? prod.map(b => tagCardHtml(b, "prod", { totalLabel: low.length, maxQ: 3 })).join("") : `<div class="cell-empty">—</div>`}
      ${other ? `<div class="muted" style="font-size:11px;margin:4px 0 8px">${esc(tt.otherNote)}: ${fmt(other)}</div>` : ""}
      <div class="section-head" style="margin-top:14px"><h2 style="font-size:13px">${esc(tt.monoTitle)}</h2></div>
      ${mono.length ? mono.map(b => tagCardHtml(b, "mono", { totalLabel: low.length, maxQ: 2 })).join("") : `<div class="cell-empty">—</div>`}`;
  }
  function contentReviews(app, { rows }) {
    const Tt = T(); const d = state.detail; const tr = Tt.drawer.reviews;
    const tagSet = countTags(rows, null);
    const tagOpts = `<option value="">${esc(tr.allTags)}</option>` + tagSet.map(([id, n]) => `<option value="${esc(id)}" ${d.tag === id ? "selected" : ""}>${esc(tagLabel(id))} (${n})</option>`).join("");
    return `<div class="review-tools">
        <div class="star-tabs" id="dr-stars">${[["all", tr.allStars], ["5", tr.s5], ["4", tr.s4], ["3", tr.s3], ["low", tr.low]].map(([v, l]) => `<button type="button" class="${d.star === v ? "on" : ""}" data-action="drawerStar" data-star="${v}">${esc(l)}</button>`).join("")}</div>
        <input class="inp" id="dr-q" type="search" placeholder="${esc(tr.search)}" value="${esc(d.q)}" style="flex:1 1 150px;min-width:130px" autocomplete="off">
        <select class="sel" id="dr-tag" aria-label="${esc(tr.tagFilter)}">${tagOpts}</select>
        <select class="sel" id="dr-sort" aria-label="sort"><option value="helpful" ${d.sort === "helpful" ? "selected" : ""}>${esc(tr.sortHelpful)}</option><option value="newest" ${d.sort === "newest" ? "selected" : ""}>${esc(tr.sortNewest)}</option><option value="oldest" ${d.sort === "oldest" ? "selected" : ""}>${esc(tr.sortOld)}</option></select>
      </div>
      <div id="dr-review-list"></div>`;
  }
  function currentDetailRows() {
    if (!state.detail || !state.detail.data) return [];
    const d = state.detail;
    let rows = parseRows(state.detail.data);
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
    const wrap = $("#dr-review-list"); if (!wrap || !state.detail) return;
    const Tt = T(); const d = state.detail; const tr = Tt.drawer.reviews;
    const all = currentDetailRows();
    const shown = all.slice(0, d.limit);
    if (!all.length) { wrap.innerHTML = `<div class="empty">${esc(tr.empty)}</div>`; return; }
    wrap.innerHTML = `<div class="muted" style="font-size:11.5px;margin-bottom:4px">${esc(tr.showing)} ${fmt(shown.length)} / ${fmt(all.length)}${esc(tr.of ? " " + tr.of : "")}</div>` +
      shown.map(r => `<div class="review-item"><div class="ri-top">${starBadge(r.s)}<span>${esc(r.d || "")}</span>${r.t ? `<span class="thumbs">${esc(tr.thumbs)} ${fmt(r.t)}</span>` : ""}${r.rep ? `<span class="reply">${esc(tr.reply)}</span>` : ""}</div><div class="ri-txt">${esc(r.c)}</div><div class="ri-tags">${r.tags.map(tg => `<button type="button" class="chip" data-action="drawerTag" data-tag="${esc(tg)}">${esc(tagLabel(tg))}</button>`).join("")}</div></div>`).join("") +
      (all.length > shown.length ? `<div style="text-align:center;padding:12px 0"><button class="btn sm" type="button" data-action="reviewMore">${esc(tr.loadMore)} (${fmt(all.length - shown.length)})</button></div>` : "");
  }
  function syncDetailReviewTools() {
    $$("#dr-stars button").forEach(b => b.classList.toggle("on", b.dataset.star === state.detail.star));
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
      const m = tagMeta(id);
      const color = m.pol === "pos" ? "var(--blue)" : (m.family === "m" ? "#71717a" : "var(--coral)");
      return `<tr><td><span class="chip ${m.pol === "pos" ? "c-pos" : (m.family === "m" ? "c-mono" : "c-product")}">${esc(tagLabel(id))}</span></td>
        <td class="mono" style="text-align:right">${v.high ? fmt(v.high) : "—"}</td><td class="mono" style="text-align:right">${v.mid ? fmt(v.mid) : "—"}</td><td class="mono" style="text-align:right">${v.low ? fmt(v.low) : "—"}</td>
        <td class="mono" style="text-align:right">${fmt(Math.max(v.appsLow, v.appsMid, v.appsHigh))}</td>
        <td style="width:160px"><div style="height:4px;border-radius:2px;background:var(--fill);overflow:hidden;min-width:96px"><i style="display:block;height:100%;width:${Math.max(3, Math.min(100, (Math.max(v.low, v.mid, v.high) / maxTag) * 100))}%;background:${color}"></i></div></td></tr>`;
    };
    const groupSection = (title, ids, color) => `<div class="section"><div class="section-head"><h2 style="font-size:14px;color:${color}">${esc(title)}</h2></div>
      <div class="table-wrap"><table class="grid"><thead><tr><th>${esc(tt.tagCol)}</th><th style="text-align:right">${esc(tt.highCol)}</th><th style="text-align:right">${esc(tt.midCol)}</th><th style="text-align:right">${esc(tt.lowCol)}</th><th style="text-align:right">${esc(tt.coverCol)}</th><th></th></tr></thead><tbody>${ids.map(tagRow).join("")}</tbody></table></div></div>`;

    const modes = [["product", "trends.heatModes.product", "low"], ["strength", "trends.heatModes.strength", "high"], ["mid", "trends.heatModes.mid", "midNeg"], ["mono", "trends.heatModes.mono", "low"]];
    const mode = state.trendMode;
    const modeDef = modes.find(m => m[0] === mode) || modes[0];
    let rowIds;
    if (mode === "product") rowIds = PRODUCT_NEG.filter(id => (tags[id] || {}).low > 0).sort((a, b) => tags[b].low - tags[a].low).slice(0, 10);
    else if (mode === "mono") rowIds = MONO_NEG.slice();
    else if (mode === "strength") rowIds = PRODUCT_POS.concat(MONO_POS).filter(id => (tags[id] || {}).high > 0).sort((a, b) => tags[b].high - tags[a].high).slice(0, 9);
    else rowIds = PRODUCT_NEG.filter(id => (tags[id] || {}).mid > 0).sort((a, b) => tags[b].mid - tags[a].mid).slice(0, 8);
    const ggs = GENRE_ORDER.filter(g => agg.heatmap[g]);
    const bucketKey = modeDef[2];
    const heatVal = (g, id) => {
      const h = agg.heatmap[g]; if (!h) return 0;
      const src = bucketKey === "low" ? h.low : bucketKey === "high" ? h.high : h.mid;
      return (src && src[id]) || 0;
    };
    const denomFor = g => bucketKey === "low" ? agg.heatmap[g].nLow : bucketKey === "high" ? agg.heatmap[g].nHigh : agg.heatmap[g].nMid;
    const maxPctCell = Math.max(0.001, ...rowIds.flatMap(id => ggs.map(g => heatVal(g, id) / Math.max(1, denomFor(g)))));
    const baseColor = mode === "mono" ? "113,113,122" : mode === "strength" ? "37,99,235" : mode === "mid" ? "82,82,91" : "255,77,79";
    const heatRows = rowIds.map(id => {
      const cells = ggs.map(g => {
        const n = heatVal(g, id); const p = n / Math.max(1, denomFor(g));
        const alpha = n ? 0.07 + 0.5 * (p / maxPctCell) : 0;
        const bg = n ? `rgba(${baseColor},${alpha.toFixed(2)})` : "transparent";
        const top = n ? topAppsForTag(id, bucketKey, 1, g)[0] : null;
        return `<td data-action="heatCell" data-gg="${g}" data-tag="${id}" data-mode="${mode}" title="${esc(tagLabel(id))} · ${esc(ggLabel(g))} · ${fmt(n)} (${pct(p, 1)})"><div class="heat-cell" style="background:${bg}">${n ? `<span class="hn">${fmt(n)}</span><span class="hp">${pct(p, 1)}</span>${top ? `<span class="ht">${esc(tt.topApp)} ${esc(shortTitle(top.a.title, 14))}</span>` : ""}` : `<span class="muted">·</span>`}</div></td>`;
      }).join("");
      return `<tr><th class="rowh">${esc(tagLabel(id))}</th>${cells}</tr>`;
    }).join("");
    const heatHead = `<tr><th class="rowh">${esc(tt.tagCol)}</th>${ggs.map(g => `<th>${esc(ggLabel(g))}<br><span class="muted" style="font-weight:500">${agg.heatmap[g].apps} ${esc(tt.cellApps)}</span></th>`).join("")}</tr>`;
    const heatTable = `<div class="heat-wrap"><table class="heat"><thead>${heatHead}</thead><tbody>${heatRows}</tbody></table></div>
      <div class="heat-legend" style="padding:0 12px 10px"><span>0%</span><i style="background:rgba(${baseColor},.07)"></i><i style="background:rgba(${baseColor},.2)"></i><i style="background:rgba(${baseColor},.4)"></i><i style="background:rgba(${baseColor},.57)"></i><span>${pct(maxPctCell, 1)}</span></div>`;

    const locs = agg.locales || {};
    const localeBlock = (code, title) => {
      const v = locs[code]; if (!v) return "";
      const n = v.nLow || 1;
      const prod = PRODUCT_NEG_ALL.map(id => [id, v.low[id] || 0]).filter(x => x[1] > 0).sort((a, b) => b[1] - a[1]).slice(0, 6);
      const mono = MONO_NEG.map(id => [id, v.low[id] || 0]).filter(x => x[1] > 0).sort((a, b) => b[1] - a[1]);
      const rowsHtml = arr => arr.map(([id, c]) => `<div class="stat-row"><span class="nm">${esc(id === "c_other" ? t("tags.c_other.label") : tagLabel(id))}</span><span class="tr"><i style="width:${Math.min(100, (c / n) * 100 * 2.5)}%;background:${isMono(id) ? "#71717a" : "var(--coral)"}"></i></span><span class="v">${pct(c / n, 1)} · ${fmt(c)}</span></div>`).join("");
      return `<div class="panel"><div class="panel-h"><h3>${esc(title)}</h3><span class="sub">${v.apps} apps · 1~2★ ${fmt(v.nLow)} · 4~5★ ${fmt(v.nHigh)}</span></div>
        <div class="sub-k zinc">${esc(tt.familyProduct)}</div>${rowsHtml(prod)}
        <div class="sub-k zinc" style="margin-top:8px">${esc(tt.familyMono)}</div>${rowsHtml(mono)}</div>`;
    };

    const topHighTags = PRODUCT_POS.concat(MONO_POS).filter(id => (tags[id] || {}).high > 0).sort((a, b) => tags[b].high - tags[a].high).slice(0, 5);
    const topMidNeg = PRODUCT_NEG.filter(id => (tags[id] || {}).mid > 0).sort((a, b) => tags[b].mid - tags[a].mid).slice(0, 5);
    const topLowProd = PRODUCT_NEG.filter(id => (tags[id] || {}).low > 0).sort((a, b) => tags[b].low - tags[a].low).slice(0, 5);
    const learnCard = (title, ids, bucket, action) => `<div class="panel"><div class="panel-h"><h3>${esc(title)}</h3></div>${ids.map(id => {
      const v = tags[id] || {}; const cnt = bucket === "high" ? v.high : bucket === "mid" ? v.mid : v.low;
      const apps = topAppsForTag(id, bucket, 3);
      return `<div class="learn-item" ${action ? `data-action="${action}" data-tag="${esc(id)}"` : `data-action="jumpGenreSort" data-sort="${bucket === "high" ? "strength" : "midNeg"}"`}><div class="wi-h"><span class="wi-t">${esc(tagLabel(id))}</span><span class="wi-m">${fmt(cnt)}</span></div><p>${esc(tagText(id))}</p><div class="tag-chips" style="margin-top:5px">${apps.map(x => `<button type="button" class="chip plain" data-action="openApp" data-id="${esc(x.a.id)}">${esc(shortTitle(x.a.title, 24))} · ${fmt(x.n)}</button>`).join("")}</div></div>`;
    }).join("")}</div>`;

    main.innerHTML = `
      <div class="view view-trends">
        <h1 class="view-title">${esc(tt.title)}</h1>
        <div class="view-sub">${esc(tt.sub.replace("{apps}", fmt(state.meta.totals.apps)).replace("{reviews}", fmt(state.meta.totals.reviews)))}</div>
        <div class="section-head" style="margin-top:4px"><h2>${esc(tt.heatTitle)}</h2><span class="sub">${esc(tt.heatSub)}</span></div>
        <div class="seg" id="heat-seg">${modes.map(([id, k]) => `<button type="button" class="${mode === id ? "on" : ""}" data-action="trendMode" data-mode="${id}">${esc(t(k))}</button>`).join("")}</div>
        <div class="card-box" style="padding:0;overflow:hidden;margin-top:10px">${heatTable}</div>
        <div class="section">
          <div class="section-head"><h2>${esc(tt.learnTitle)}</h2><span class="sub">${esc(tt.learnSub)}</span></div>
          <div class="learn-grid">
            ${learnCard(tt.posTags, topHighTags, "high", "")}
            ${learnCard(tt.midTags, topMidNeg, "mid", "")}
            ${learnCard(tt.negTags, topLowProd, "low", "jumpTag")}
          </div>
        </div>
        <div class="section">
          <div class="section-head"><h2>${esc(tt.tagTable)}</h2><span class="sub">${esc(tt.tagTableSub)}</span></div>
          ${groupSection(tt.familyPos, PRODUCT_POS.concat(MONO_POS).filter(id => tags[id] && (tags[id].high || tags[id].mid)).sort((a, b) => tags[b].high - tags[a].high), "var(--blue-ink)")}
          ${groupSection(tt.familyProduct, PRODUCT_NEG, "var(--ink)")}
          ${groupSection(tt.familyMono, MONO_NEG.concat(MONO_POS), "#71717a")}
        </div>
        <div class="section">
          <div class="section-head"><h2>${esc(tt.localeTitle)}</h2><span class="sub">${esc(tt.localeSub)}</span></div>
          <div class="bars-loc">${localeBlock("ko", T().filters.ko)}${localeBlock("en", "English")}</div>
        </div>
      </div>`;
  }

  // ---------- Saved ----------
  function renderSaved(main) {
    const Tt = T(); const s = Tt.saved;
    const bIds = Object.keys(state.bookmarks).filter(id => appById(id));
    const cIds = state.compare.filter(id => appById(id));
    let body = "";
    if (state.savedTab === "bookmarks") {
      body = bIds.length
        ? `<div class="saved-head"><span class="muted" style="font-size:12.5px;font-weight:600">${esc(Tt.app.count.replace("{n}", fmt(bIds.length)))}</span><button class="btn sm" type="button" data-action="exportBookmarks">${ICONS.download} ${esc(s.export)}</button></div>` +
          bIds.map(id => {
            const a = appById(id); const bm = state.bookmarks[id] || {};
            return `<div class="saved-card">
              <div class="saved-top" role="button" tabindex="0" data-action="openApp" data-id="${esc(id)}">
                <div class="app-ico" style="background:${hashColor(a.id)}">${esc(initial(a.title))}</div>
                <div class="app-main">
                  <div class="app-name-row"><h3 class="app-name">${esc(a.title)}</h3></div>
                  <div class="app-meta">${esc(ggLabel(a.gg))} · ${esc(fmtInstalls(a.installs))} · ${esc(a.score != null ? a.score.toFixed(2) : "—")}★</div>
                </div>
                <div class="app-right"><div class="app-low ${(a.lowShare || 0) >= 0.4 ? "hot" : ""}">1~2★ ${pct(a.lowShare)}</div></div>
              </div>
              <textarea class="saved-note" data-note-app="${esc(id)}" placeholder="${esc(s.notePlaceholder)}" aria-label="${esc(s.note)}">${esc(bm.note || "")}</textarea>
              <div class="saved-actions">
                <button class="btn sm" type="button" data-action="openApp" data-id="${esc(id)}">${esc(s.open)}</button>
                <button class="btn sm danger" type="button" data-action="toggleBookmark" data-id="${esc(id)}">${esc(s.remove)}</button>
              </div>
            </div>`;
          }).join("")
        : `<div class="empty-box"><div>${esc(s.bookmarksEmpty)}</div><button class="btn primary sm" type="button" data-action="go" data-view="explore">${esc(s.goExplore)}</button></div>`;
    } else {
      if (!cIds.length) {
        body = `<div class="empty-box"><div>${esc(s.compareEmpty)}</div><button class="btn primary sm" type="button" data-action="go" data-view="explore">${esc(s.goExplore)}</button></div>`;
      } else {
        const c = Tt.compare; const row = c.row;
        const appCol = a => `<a href="#/app/${encodeURIComponent(a.id)}" data-action="openApp" data-id="${esc(a.id)}" style="font-weight:700">${esc(a.title)}</a><div class="muted" style="font-size:10.5px">${esc(a.dev || "")} · ${esc(ggLabel(a.gg))}</div>`;
        body = `<div class="saved-head"><span class="muted" style="font-size:12.5px;font-weight:600">${cIds.length}/4</span></div>
          <div class="cmp-wrap"><table class="cmp-table"><thead><tr><th></th>${cIds.map(id => `<th>${appCol(appById(id))}<div style="margin-top:5px"><button class="btn sm danger" type="button" data-action="toggleCompare" data-id="${esc(id)}">${esc(c.remove)}</button></div></th>`).join("")}</tr></thead><tbody>
            <tr><th>${esc(row.score)}</th>${cIds.map(id => { const a = appById(id); return `<td class="mono">${a.score != null ? a.score.toFixed(2) : "—"} (${fmt(a.ratings)})</td>`; }).join("")}</tr>
            <tr><th>${esc(row.installs)}</th>${cIds.map(id => `<td class="mono">${esc(fmtInstalls(appById(id).installs))}</td>`).join("")}</tr>
            <tr><th>${esc(row.lowShare)}</th>${cIds.map(id => `<td class="mono">${pct(appById(id).lowShare)}</td>`).join("")}</tr>
            <tr><th>${esc(row.productScore)}</th>${cIds.map(id => { const a = appById(id); return `<td class="mono">${(a.productScore || 0).toFixed(3)} <span class="muted">#${a.productRank}</span></td>`; }).join("")}</tr>
            <tr><th>${esc(row.productPain)}</th>${cIds.map(id => { const a = appById(id); return `<td>${chipPain(a.topProductPain, a.topProductShare, "c")}</td>`; }).join("")}</tr>
            <tr><th>${esc(row.monoPain)}</th>${cIds.map(id => { const a = appById(id); return `<td>${chipPain(a.topMonoPain, a.topMonoShare, "m")}</td>`; }).join("")}</tr>
            <tr><th>${esc(row.strength)}</th>${cIds.map(id => { const a = appById(id); return `<td>${a.topStrength ? `<span class="chip c-pos">${esc(tagLabel(a.topStrength))} ${pct(a.topStrengthShare)}</span>` : "—"}</td>`; }).join("")}</tr>
            <tr><th>${esc(row.midSignal)}</th>${cIds.map(id => { const a = appById(id); const mt = (a.midNegTags || [])[0]; return `<td>${mt ? `<span class="chip c-mid">${esc(tagLabel(mt[0]))} ${pct(mt[1] / Math.max(1, a.n3))}</span>` : "—"}</td>`; }).join("")}</tr>
            <tr><th>${esc(row.positioning)}</th>${cIds.map(id => `<td style="font-size:11.5px">${esc(positioning(appById(id)))}</td>`).join("")}</tr>
            <tr><th>${esc(row.open)}</th>${cIds.map(id => `<td><a href="${esc(appById(id).url)}" target="_blank" rel="noopener">${esc(Tt.labels.openPlay)}</a></td>`).join("")}</tr>
          </tbody></table></div>`;
      }
    }
    main.innerHTML = `
      <div class="view view-saved">
        <h1 class="view-title">${esc(s.title)}</h1>
        <div class="view-sub">${esc(s.sub || "")}</div>
        <div class="seg wide saved-seg" role="tablist">
          <button type="button" role="tab" class="${state.savedTab === "bookmarks" ? "on" : ""}" data-action="savedTab" data-tab="bookmarks">${esc(s.tabBookmarks)} <span class="seg-n">${bIds.length}</span></button>
          <button type="button" role="tab" class="${state.savedTab === "compare" ? "on" : ""}" data-action="savedTab" data-tab="compare">${esc(s.tabCompare)} <span class="seg-n">${cIds.length}/4</span></button>
        </div>
        ${body}
      </div>`;
  }

  // ---------- Report (weekly summary + exports) ----------
  function isoWeek(d) {
    const date = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    const day = date.getUTCDay() || 7; date.setUTCDate(date.getUTCDate() + 4 - day);
    const y0 = new Date(Date.UTC(date.getUTCFullYear(), 0, 1));
    const w = Math.ceil((((date - y0) / 86400000) + 1) / 7);
    return { year: date.getUTCFullYear(), week: w };
  }
  function nextMondayKst() {
    const d = new Date(); const day = d.getUTCDay();
    const add = ((8 - day) % 7) || 7;
    const nd = new Date(d.getTime() + add * 86400000);
    const y = nd.getUTCFullYear(), m = String(nd.getUTCMonth() + 1).padStart(2, "0"), dd = String(nd.getUTCDate()).padStart(2, "0");
    return `${y}-${m}-${dd} 09:00 KST`;
  }
  function renderReport(main) {
    const Tt = T(); const tt = Tt.weekly; const m = state.meta;
    const gen = new Date((m.generatedDay || "2026-12-25") + "T00:00:00+09:00");
    const wk = isoWeek(gen);
    const issue = `${wk.year}-W${String(wk.week).padStart(2, "0")}`;
    const topProd = state.apps.filter(a => roleOf(a) === "gap").sort((a, b) => (b.productScore || 0) - (a.productScore || 0)).slice(0, 5);
    const topBench = state.apps.filter(a => roleOf(a) === "benchmark").sort((a, b) => (b.benchmarkScore || 0) - (a.benchmarkScore || 0)).slice(0, 5);
    const topHigh = PRODUCT_POS.filter(id => (m.aggregate.tags[id] || {}).high > 0).sort((a, b) => m.aggregate.tags[b].high - m.aggregate.tags[a].high).slice(0, 5);
    const topMid = PRODUCT_NEG.filter(id => (m.aggregate.tags[id] || {}).mid > 0).sort((a, b) => m.aggregate.tags[b].mid - m.aggregate.tags[a].mid).slice(0, 5);
    const monoWatch = state.apps.filter(a => roleOf(a) === "gap" && (a.nLow >= 30) && MONO_NEG.includes(a.topMonoPain) && (a.topMonoShare || 0) >= 0.35).sort((a, b) => b.topMonoShare - a.topMonoShare).slice(0, 5);
    const filtered = filteredApps();
    const exportSub = hasAnyActiveFilter() ? Tt.report.exportSub.replace("{n}", fmt(filtered.length)) : Tt.report.exportSubAll;
    const opportunityHtml = topProd.map((a, i) => `<div class="wk-item" data-action="openApp" data-id="${esc(a.id)}"><div class="wi-h"><span class="wi-r">#${i + 1}</span><span class="wi-t">${esc(a.title)}</span><span class="wi-m">${(a.productScore || 0).toFixed(3)}</span></div>
      <p>${esc(positioning(a))}</p><div class="tag-chips">${chipPain(a.topProductPain, a.topProductShare, "c")}<span class="chip c-pos">${esc(a.topStrength ? tagLabel(a.topStrength) : "—")} ${pct(a.topStrengthShare)}</span><span class="chip plain">${esc(fmtInstalls(a.installs))} · ${esc(Tt.labels.rating)} ${a.score != null ? a.score.toFixed(2) : "—"}</span></div></div>`).join("");
    const benchHtml = topBench.map((a, i) => `<div class="wk-item" data-action="openApp" data-id="${esc(a.id)}"><div class="wi-h"><span class="wi-r">#${i + 1}</span><span class="wi-t">${esc(a.title)}</span><span class="wi-m">${(a.benchmarkScore || 0).toFixed(1)}</span></div>
      <p>${esc(benchPositioning(a))}</p><div class="tag-chips"><span class="chip c-pos">${esc(a.strengthTop ? tagLabel(a.strengthTop) : "—")} ${pct(a.strengthTopShare)}</span><span class="chip plain">${esc(fmtInstalls(a.installs))} · ${esc(Tt.labels.rating)} ${a.score != null ? a.score.toFixed(2) : "—"} · ${esc(Tt.labels.reviewShort)} ${esc(fmtCompact(a.ratings || 0))}</span></div></div>`).join("");
    const copyHtml = topHigh.map(id => {
      const apps = topAppsForTag(id, "high", 2);
      return `<div class="wk-item" data-action="jumpViewSort" data-sort="strength"><div class="wi-h"><span class="wi-t">${esc(tagLabel(id))}</span><span class="wi-m">${fmt(m.aggregate.tags[id].high)}</span></div><p>${esc(tagText(id))}</p><div class="tag-chips">${apps.map(x => `<button type="button" class="chip plain" data-action="openApp" data-id="${esc(x.a.id)}">${esc(shortTitle(x.a.title, 22))}</button>`).join("")}</div></div>`;
    }).join("");
    const midHtml = topMid.map(id => `<div class="wk-item" data-action="jumpViewSort" data-sort="midNeg"><div class="wi-h"><span class="wi-t">${esc(tagLabel(id))}</span><span class="wi-m">${fmt(m.aggregate.tags[id].mid)}</span></div><p>${esc(tagText(id))}</p></div>`).join("");
    const monoHtml = monoWatch.map(a => `<div class="wk-item" data-action="openApp" data-id="${esc(a.id)}"><div class="wi-h"><span class="wi-t">${esc(a.title)}</span><span class="wi-m">${pct(a.topMonoShare)}</span></div><p>${esc(tagLabel(a.topMonoPain))} · ${esc(fmtInstalls(a.installs))}</p></div>`).join("");
    main.innerHTML = `
      <div class="view view-report">
        <h1 class="view-title">${esc(Tt.report.title)}</h1>
        <div class="view-sub">${esc(Tt.report.sub || "")}</div>
        <div class="card-box export-card" style="margin-top:6px">
          <div class="ec-h"><h3>${esc(Tt.report.exportTitle)}</h3><div class="sub">${esc(exportSub)}</div><div class="sub ec-note">${esc(Tt.rv.viewNote)}</div></div>
          <div class="export-btns">
            <button class="btn sm primary" type="button" data-action="openReport" data-kind="weekly">${ICONS.doc} ${esc(Tt.rv.viewReport)}</button>
            <button class="btn sm" type="button" data-action="exportMd">${esc(Tt.report.exportMd)}</button>
            <button class="btn sm" type="button" data-action="exportCsv">${esc(Tt.report.exportCsv)}</button>
            <button class="btn sm" type="button" data-action="exportJson">${esc(Tt.report.exportJson)}</button>
            <button class="btn sm" type="button" data-action="exportBookmarks">${esc(Tt.report.exportBookmarks)}</button>
          </div>
        </div>
        <div class="issue-hero">
          <div class="k">${esc(tt.title)} · ${esc(tt.issue)} ${esc(issue)} · ${esc(m.generatedDay)}</div>
          <h1>${esc(tt.heroTitle)}</h1>
          <div class="sub">${esc(tt.heroSub)}</div>
          <div class="ih-chips">
            <span class="ih-chip">${esc(Tt.kpi.apps)} ${fmt(m.totals.apps)}</span>
            <span class="ih-chip">${esc(Tt.kpi.gap)} ${fmt(m.totals.gapApps || 0)}</span>
            <span class="ih-chip">${esc(Tt.kpi.benchmark)} ${fmt(m.totals.benchmarkApps || 0)}</span>
            <span class="ih-chip">${esc(Tt.kpi.reviews)} ${fmt(m.totals.reviews)}</span>
            <span class="ih-chip">${esc(Tt.kpi.low)} ${fmt(m.totals.low)}</span>
            <span class="ih-chip">${esc(Tt.kpi.updated)} ${esc(m.generatedDay)}</span>
          </div>
        </div>
        <div class="report-cols">
          <div>
            <div class="section-head"><h2>${esc(tt.topOpportunities)}</h2><span class="sub">${esc(tt.topOpportunitiesSub)}</span></div>
            ${opportunityHtml}
            <div class="section-head" style="margin-top:14px"><h2>${esc(tt.benchmarkBlock)}</h2><span class="sub">${esc(tt.benchmarkBlockSub)}</span></div>
            ${benchHtml}
            <div class="section-head" style="margin-top:14px"><h2>${esc(tt.copyBlock)}</h2><span class="sub">${esc(tt.copyBlockSub)}</span></div>
            ${copyHtml}
            <div class="section-head" style="margin-top:14px"><h2>${esc(tt.midBlock)}</h2><span class="sub">${esc(tt.midBlockSub)}</span></div>
            ${midHtml}
          </div>
          <div>
            <div class="pro-card">
              <h3><span class="pro-pill">${esc(tt.pro)}</span> ${esc(tt.proTitle)}</h3>
              <p>${esc(tt.proDesc)}</p>
              <button class="btn sm primary" type="button" data-action="proCta">${esc(tt.proCta)}</button>
            </div>
            <div class="packloop-card">
              <h3>${esc(tt.packTitle)}</h3><p>${esc(tt.packDesc)}</p>
              <a class="btn sm blue" href="${esc(CFG.PACKLOOP_URL)}" target="_blank" rel="noopener">${esc(tt.packBtn)}</a>
            </div>
            <div class="pipeline-card">
              <h3>${esc(tt.monoBlock)}</h3>
              <p>${esc(tt.monoBlockSub)}</p>
              ${monoHtml || `<div class="cell-empty">—</div>`}
            </div>
            <div class="pipeline-card">
              <h3>${esc(tt.pipelineTitle)}</h3>
              <p>${esc(tt.pipelineDesc)}</p>
              <div style="font-size:11.5px;color:var(--ink-2)">${esc(tt.pipelineSchedule)} · ${esc(tt.pipelineNext)}: ${esc(nextMondayKst())}</div>
              <div class="code">${esc(tt.pipelineFiles)}\\nschedule: cron "0 0 * * 1"   # Mon 09:00 KST\\npython scripts/weekly-update.py --commit</div>
            </div>
          </div>
        </div>
      </div>`;
  }

  // ---------- actions ----------
  function toggleBookmark(id) {
    if (state.bookmarks[id]) { delete state.bookmarks[id]; toast(t("saved.bookmarksRemoved")); }
    else { state.bookmarks[id] = { note: "", at: new Date().toISOString() }; toast(t("saved.bookmarksSaved")); }
    saveBookmarks();
    renderNav();
    if (state.detail) renderDetail({ keepScroll: true });
    if (FILTER_VIEWS.includes(state.view) && !state.detail) renderExplorerResults();
    if (state.view === "saved" && !state.detail) renderView();
    if (FILTER_VIEWS.includes(state.view) && state.sheetOpen) updateSheetUI();
  }
  function toggleCompare(id) {
    const i = state.compare.indexOf(id);
    if (i >= 0) { state.compare.splice(i, 1); toast(t("saved.compareRemoved")); }
    else { if (state.compare.length >= 4) { toast(t("saved.compareFull")); return; } state.compare.push(id); toast(t("saved.compareAdded")); }
    saveCompare();
    if (state.detail) renderDetail({ keepScroll: true });
    if (state.view === "saved" && !state.detail) renderView();
  }
  function setLang(lang) {
    if (!LANGS.includes(lang)) return;
    state.lang = lang; saveLang(); renderChrome();
    if (state.detail) renderDetail({ keepScroll: true });
    else { renderFooter(); renderView(); }
    if (state.sheetOpen) { renderSheet(); }
  }
  function scrollToDetailTabs() {
    const sc = $("#detailScroll"); const tabs = $("#detailTabs"); if (!sc || !tabs) return;
    const delta = tabs.getBoundingClientRect().top - sc.getBoundingClientRect().top;
    sc.scrollTop = Math.max(0, sc.scrollTop + delta);
  }
  function jumpExplore(patch, toastKey) {
    closeDetailUI();
    state.filters = makeFilters(patch || {});
    state.view = "explore";
    filterStore.explore = state.filters;
    if ((location.hash || "") !== "#/gap") history.pushState({ view: "explore" }, "", "#/gap");
    state.lastRoute = location.hash;
    renderChrome(); renderView(); window.scrollTo({ top: 0 });
    if (toastKey) toast(t(toastKey));
  }
  function jumpSort(sort) { jumpExplore({ sort }); }
  function jumpFromHeat(gg, tag, mode) {
    const patch = { genre: gg };
    if (mode === "product") { patch.productPain = tag; patch.sort = "product"; }
    else if (mode === "mono") { patch.monoPain = tag; }
    else if (mode === "strength") { patch.sort = "strength"; }
    else if (mode === "mid") { patch.sort = "midNeg"; }
    jumpExplore(patch, "mics.filtering");
  }

  // ---------- exports ----------
  function download(filename, text, mime) {
    const blob = new Blob([text], { type: mime || "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob); const a = document.createElement("a");
    a.href = url; a.download = filename; document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 400);
  }
  function csvCell(v) { const s = String(v == null ? "" : v); return `"${s.replace(/"/g, '""')}"`; }
  function exportCsv(listArg) {
    const list = listArg || filteredApps(); const Tt = T(); const c = Tt.export.csvCols;
    const mk = (a) => {
      const mt = (a.midNegTags || [])[0];
      return [a.rank, roleLabel(a), a.id, a.title, a.dev, a.locale, ggLabel(a.gg), a.score, a.ratings, a.installs, a.lowShare,
        a.productScore, a.benchmarkScore || 0, a.topProductPain ? tagLabel(a.topProductPain) : "", a.topProductShare,
        a.topMonoPain ? tagLabel(a.topMonoPain) : "", a.topMonoShare,
        a.strengthTop ? tagLabel(a.strengthTop) : "", a.strengthTopShare,
        mt ? tagLabel(mt[0]) : "", a.nLow, a.n3, a.n4 + a.n5, positioning(a), a.url];
    };
    const header = [c.rank, c.role, c.appId, c.title, c.developer, c.locale, c.genre, c.score, c.ratings, c.installs, c.lowShare, c.productScore, c.benchmarkScore, c.productPain, c.productShare, c.monoPain, c.monoShare, c.strength, "strengthShare", c.midNeg, c.nLow, c.n3, c.n45, c.positioning, c.url];
    const rows = list.map(a => mk(a).map(csvCell).join(","));
    download(`appradar-${state.meta.generatedDay}.csv`, "\ufeff" + header.map(csvCell).join(",") + "\r\n" + rows.join("\r\n"), "text/csv;charset=utf-8");
    toast(t("export.csvDone"));
  }
  function exportJson(listArg) {
    const list = listArg || filteredApps();
    const payload = { generator: CFG.APP_NAME, generatedAt: state.meta.generatedAt, exportedAt: new Date().toISOString(), lang: state.lang, filters: state.filters, count: list.length, apps: list.map(a => ({ ...a, positioning: positioning(a) })) };
    download(`appradar-${state.meta.generatedDay}.json`, JSON.stringify(payload, null, 2), "application/json;charset=utf-8");
    toast(t("export.jsonDone"));
  }
  function markdownReport(listArg, opts) {
    const list = listArg || filteredApps(); const Tt = T(); const m = state.meta; const w = Tt.weekly;
    const lines = [];
    const gen = new Date((m.generatedDay || "2026-12-25") + "T00:00:00+09:00"); const wk = isoWeek(gen); const issue = `${wk.year}-W${String(wk.week).padStart(2, "0")}`;
    const wTitle = String(w.title || "").replace(new RegExp("^" + CFG.APP_NAME + "\\s*"), "");
    lines.push(`# ${CFG.APP_NAME} — ${wTitle} (${issue})`);
    lines.push("");
    lines.push(`- ${Tt.labels.updated}: ${m.generatedAt}`);
    lines.push(`- ${Tt.kpi.apps}: ${m.totals.apps} · ${Tt.kpi.reviews}: ${m.totals.reviews} (1~2★ ${m.totals.low} / 3★ ${m.totals.mid} / 4~5★ ${m.totals.high})`);
    lines.push(`- ${Tt.trends.learnSub}`);
    lines.push("");
    lines.push(`## ${w.topOpportunities}`);
    lines.push(`_${w.topOpportunitiesSub}_`);
    lines.push("");
    lines.push(`| # | ${Tt.table.app} | ${Tt.labels.rating} | ${Tt.labels.installs} | ${Tt.labels.lowShare} | ${Tt.labels.productScore} | ${Tt.labels.productPain} | ${Tt.labels.strength45} | ${Tt.labels.midSignal} |`);
    lines.push("|---|---|---:|---:|---:|---:|---|---|---|");
    const top = list.slice().sort((a, b) => (b.productScore || 0) - (a.productScore || 0)).slice(0, Math.min(list.length, (opts && opts.topN) || 15));
    top.forEach((a, i) => {
      const mt = (a.midNegTags || [])[0];
      lines.push(`| ${i + 1} | ${String(a.title).replace(/\|/g, "/")} | ${a.score != null ? a.score.toFixed(2) : "—"} | ${fmtInstalls(a.installs)} | ${pct(a.lowShare)} | ${(a.productScore || 0).toFixed(3)} | ${a.topProductPain ? tagLabel(a.topProductPain) + " " + pct(a.topProductShare) : "—"} | ${a.topStrength ? tagLabel(a.topStrength) + " " + pct(a.topStrengthShare) : "—"} | ${mt ? tagLabel(mt[0]) + " " + pct(mt[1] / Math.max(1, a.n3)) : "—"} |`);
    });
    lines.push("");
    lines.push(`## ${w.heroTitle}`);
    top.slice(0, 10).forEach((a, i) => {
      lines.push(`### ${i + 1}. ${a.title}`);
      lines.push(`- ${Tt.labels.rating} ${a.score != null ? a.score.toFixed(2) : "—"} · ${Tt.labels.installs} ${fmtInstalls(a.installs)} · ${Tt.labels.lowShare} ${pct(a.lowShare)} · ${Tt.labels.productScore} ${(a.productScore || 0).toFixed(3)} (#${a.productRank})`);
      lines.push(`- ${Tt.labels.productPain}: ${a.topProductPain ? tagLabel(a.topProductPain) + " " + pct(a.topProductShare) : "—"}`);
      lines.push(`- ${Tt.labels.monoPain}: ${a.topMonoPain ? tagLabel(a.topMonoPain) + " " + pct(a.topMonoShare) : "—"}`);
      lines.push(`- ${Tt.labels.strength45}: ${a.topStrength ? tagLabel(a.topStrength) + " " + pct(a.topStrengthShare) : "—"}`);
      const mn = (a.midNegTags || [])[0], mp = (a.midPosTags || [])[0];
      lines.push(`- ${Tt.labels.midSignal}: ${mn ? tagLabel(mn[0]) + " " + pct(mn[1] / Math.max(1, a.n3)) : "—"}${mp ? " / +" + tagLabel(mp[0]) : ""}`);
      lines.push(`- ${Tt.drawer.positioning}: ${positioning(a)}`);
      lines.push(`- ${Tt.drawer.demand}: ${(a.signals || []).join(", ") || "—"}`);
      lines.push(`- ${Tt.drawer.feasibility}: ${Tt.labels[a.feas.level]} — ${(Tt.feas[a.feas.key] || Tt.feas.generic)}`);
      lines.push(`- Play: ${a.url}`);
      lines.push("");
    });
    const benchTop = state.apps.filter(a => roleOf(a) === "benchmark").sort((a, b) => (b.benchmarkScore || 0) - (a.benchmarkScore || 0)).slice(0, 10);
    lines.push(`## ${w.benchmarkBlock}`);
    lines.push(`_${w.benchmarkBlockSub}_`);
    lines.push("");
    lines.push(`| # | ${Tt.table.app} | ${Tt.labels.rating} | ${Tt.labels.reviewShort} | ${Tt.labels.installs} | ${Tt.labels.benchmarkScore} | ${Tt.labels.benchmarkTop} |`);
    lines.push("|---|---|---:|---:|---:|---:|---|");
    benchTop.forEach((a, i) => lines.push(`| ${i + 1} | ${String(a.title).replace(/\|/g, "/")} | ${a.score != null ? a.score.toFixed(2) : "—"} | ${fmtCompact(a.ratings || 0)} | ${fmtInstalls(a.installs)} | ${(a.benchmarkScore || 0).toFixed(1)} | ${a.strengthTop ? tagLabel(a.strengthTop) + " " + pct(a.strengthTopShare) : "—"} |`));
    lines.push("");
    lines.push(`## ${w.copyBlock}`);
    PRODUCT_POS.concat(MONO_POS).filter(id => (m.aggregate.tags[id] || {}).high > 0).sort((a, b) => m.aggregate.tags[b].high - m.aggregate.tags[a].high).slice(0, 8).forEach(id => {
      lines.push(`- **${tagLabel(id)}** (${fmt(m.aggregate.tags[id].high)}): ${tagText(id)}`);
    });
    lines.push("");
    lines.push(`## ${w.midBlock}`);
    PRODUCT_NEG.filter(id => (m.aggregate.tags[id] || {}).mid > 0).sort((a, b) => m.aggregate.tags[b].mid - m.aggregate.tags[a].mid).slice(0, 8).forEach(id => {
      lines.push(`- **${tagLabel(id)}** (${fmt(m.aggregate.tags[id].mid)}): ${tagText(id)}`);
    });
    lines.push("");
    lines.push("---");
    lines.push(`${CFG.COMPANY} · ${CFG.EMAIL} · ${CFG.PACKLOOP_URL}`);
    return lines.join("\n");
  }
  function exportMd(listArg) {
    download(`appradar-weekly-${state.meta.generatedDay}.md`, markdownReport(listArg), "text/markdown;charset=utf-8");
    toast(t("export.mdDone"));
  }
  function appMarkdown(app) {
    const Tt = T(); const lines = [];
    const mt = (app.midNegTags || [])[0];
    lines.push(`# ${CFG.APP_NAME} — ${app.title}`);
    lines.push("");
    lines.push(`- ${Tt.labels.rating}: ${app.score != null ? app.score.toFixed(2) : "—"} (${fmt(app.ratings)} ${Tt.labels.reviewShort}) · ${roleLabel(app)}`);
    lines.push(`- ${Tt.labels.installs}: ${fmtInstalls(app.installs)}${roleOf(app) === "benchmark" ? ` · ${Tt.labels.benchmarkScore} ${(app.benchmarkScore || 0).toFixed(1)} (#${app.benchmarkRank})` : ""}`);
    lines.push(`- ${Tt.labels.lowShare}: ${pct(app.lowShare)}`);
    lines.push(`- ${Tt.labels.productScore}: ${(app.productScore || 0).toFixed(3)} (#${app.productRank}) · ${Tt.labels.opportunityScore}: #${app.legacyRank}`);
    lines.push(`- ${Tt.labels.productCore}: ${pct(app.productShare)} · ${Tt.labels.monoOps}: ${pct(app.monoShare)}`);
    lines.push(`- ${Tt.labels.productPain}: ${app.topProductPain ? tagLabel(app.topProductPain) + " " + pct(app.topProductShare) : "—"}`);
    lines.push(`- ${Tt.labels.monoPain}: ${app.topMonoPain ? tagLabel(app.topMonoPain) + " " + pct(app.topMonoShare) : "—"}`);
    lines.push(`- ${Tt.labels.strength45}: ${app.topStrength ? tagLabel(app.topStrength) + " " + pct(app.topStrengthShare) : "—"}`);
    lines.push(`- ${Tt.labels.midSignal}: ${mt ? tagLabel(mt[0]) + " " + pct(mt[1] / Math.max(1, app.n3)) : "—"}`);
    lines.push(`- ${Tt.drawer.positioning}: ${positioning(app)}`);
    lines.push(`- ${Tt.drawer.feasibility}: ${Tt.labels[app.feas.level]} — ${(Tt.feas[app.feas.key] || Tt.feas.generic)}`);
    lines.push(`- Play: ${app.url}`);
    lines.push("");
    lines.push(`## ${Tt.labels.pain12} · ${Tt.labels.productPain}`);
    (app.lowTags || []).filter(([id]) => PRODUCT_NEG_ALL.includes(id)).slice(0, 5).forEach(([id, n]) => lines.push(`- ${id === "c_other" ? t("tags.c_other.label") : tagLabel(id)}: ${fmt(n)} (${pct(n / Math.max(1, app.nLow))})`));
    lines.push("");
    lines.push(`## ${Tt.labels.strength45}`);
    (app.highPosTags || []).slice(0, 5).forEach(([id, n]) => lines.push(`- ${tagLabel(id)}: ${fmt(n)}`));
    lines.push("");
    lines.push("---");
    lines.push(`${CFG.COMPANY} · ${CFG.EMAIL} · https://appradar.seriescalc.com/`);
    return lines.join("\n");
  }
  function exportBookmarks() {
    const payload = Object.keys(state.bookmarks).map(id => { const a = appById(id); return a ? { ...a, positioning: positioning(a), bookmark: state.bookmarks[id] } : { id, bookmark: state.bookmarks[id] }; });
    download(`appradar-bookmarks-${state.meta.generatedDay}.json`, JSON.stringify({ exportedAt: new Date().toISOString(), bookmarks: payload }, null, 2), "application/json;charset=utf-8");
    toast(t("export.jsonDone"));
  }

  // ---------- report viewer: read the report on the phone, save as PDF ----------
  function mdInline(s) {
    let out = esc(s);
    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    out = out.replace(/(^|[\s(])_([^_]+)_/g, "$1<em>$2</em>");
    out = out.replace(/(https?:\/\/[^\s<)]+)/g, (u) => `<a href="${u}" target="_blank" rel="noopener">${u}</a>`);
    return out;
  }
  function mdToHtml(md) {
    const lines = String(md == null ? "" : md).split("\n");
    const out = [];
    let inList = false;
    const closeList = () => { if (inList) { out.push("</ul>"); inList = false; } };
    const cells = (l) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => c.trim());
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (/^\s*\|/.test(line) && i + 1 < lines.length && /^\s*\|[\s:|-]+\|?\s*$/.test(lines[i + 1])) {
        closeList();
        const head = cells(line); i += 2;
        const body = [];
        while (i < lines.length && /^\s*\|/.test(lines[i])) { body.push(cells(lines[i])); i++; }
        out.push('<div class="rv-tw"><table class="rv-table"><thead><tr>' + head.map(h => `<th>${mdInline(h)}</th>`).join("") + '</tr></thead><tbody>' + body.map(r => "<tr>" + r.map(c => `<td>${mdInline(c)}</td>`).join("") + "</tr>").join("") + "</tbody></table></div>");
        if (head.length > 4 && T().rv.swipe) out.push(`<div class="rv-swipe">${esc(T().rv.swipe)}</div>`);
        continue;
      }
      if (/^\s*$/.test(line)) { closeList(); i++; continue; }
      if (/^###\s+/.test(line)) { closeList(); out.push(`<h3>${mdInline(line.replace(/^###\s+/, ""))}</h3>`); i++; continue; }
      if (/^##\s+/.test(line)) { closeList(); out.push(`<h2>${mdInline(line.replace(/^##\s+/, ""))}</h2>`); i++; continue; }
      if (/^#\s+/.test(line)) { closeList(); out.push(`<h1>${mdInline(line.replace(/^#\s+/, ""))}</h1>`); i++; continue; }
      if (/^\s*---+\s*$/.test(line)) { closeList(); out.push("<hr>"); i++; continue; }
      if (/^\s*[-*]\s+/.test(line)) { if (!inList) { out.push("<ul>"); inList = true; } out.push(`<li>${mdInline(line.replace(/^\s*[-*]\s+/, ""))}</li>`); i++; continue; }
      closeList();
      out.push(`<p>${mdInline(line)}</p>`); i++;
    }
    closeList();
    return out.join("");
  }
  function openReport(kind, appId) {
    if (!state.meta) return;
    const R = T().rv;
    let md, title, filename;
    if (kind === "app") {
      const a = appById(appId); if (!a) return;
      md = appMarkdown(a);
      title = R.appTitle;
      filename = `appradar-${a.id}-${state.meta.generatedDay}.md`;
    } else {
      md = markdownReport();
      title = R.weeklyTitle;
      filename = `appradar-weekly-${state.meta.generatedDay}.md`;
    }
    state.report = { kind, appId: appId || null, md, title, filename };
    renderReportViewer();
    try { history.pushState({ report: true }, "", location.hash); state.lastRoute = location.hash; } catch (e) { /* ignore */ }
  }
  function renderReportViewer() {
    const root = $("#reportRoot"); const r = state.report; if (!root || !r) return;
    const R = T().rv;
    root.innerHTML = `
      <div class="rv" role="dialog" aria-modal="true" aria-label="${esc(r.title)}">
        <div class="rv-topbar">
          <button class="icon-btn" type="button" data-action="closeReport" aria-label="${esc(R.close)}">${ICONS.back}</button>
          <div class="dt-label">${esc(CFG.APP_NAME)} · ${esc(r.title)}</div>
          <button class="icon-btn" type="button" data-action="printReport" aria-label="${esc(R.pdf)}">${ICONS.print}</button>
        </div>
        <div class="rv-actions">
          <button class="btn sm primary" type="button" data-action="printReport">${ICONS.print} ${esc(R.pdf)}</button>
          <button class="btn sm" type="button" data-action="shareReport">${ICONS.share} ${esc(R.share)}</button>
          <button class="btn sm" type="button" data-action="copyReport">${ICONS.copy} ${esc(R.copy)}</button>
        </div>
        <div class="rv-hint">${esc(R.hint)}<button class="rv-mdlink" type="button" data-action="downloadReportMd">${esc(R.md)}</button></div>
        <div class="rv-scroll" id="rvScroll"><div class="rv-body">${mdToHtml(r.md)}</div></div>
      </div>`;
    document.body.classList.add("rv-open");
    const sc = $("#rvScroll"); if (sc) sc.scrollTop = 0;
  }
  function closeReport(fromRoute) {
    if (!state.report) return;
    state.report = null;
    document.body.classList.remove("rv-open");
    const root = $("#reportRoot"); if (root) root.innerHTML = "";
    if (!fromRoute && history.state && history.state.report) { try { history.back(); } catch (e) { /* ignore */ } }
  }
  function printReport() {
    const r = state.report; if (!r) return;
    const prev = document.title;
    document.title = `${CFG.APP_NAME} — ${r.title}`;
    let restored = false;
    const restore = () => { if (restored) return; restored = true; document.title = prev; window.removeEventListener("afterprint", restore); };
    window.addEventListener("afterprint", restore);
    try { window.print(); } catch (e) { restore(); toast(t("rv.printFail")); return; }
    setTimeout(restore, 60000);
  }
  function fallbackCopy(text, done) {
    const ta = document.createElement("textarea");
    ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.top = "-1000px"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    ta.remove();
    if (ok) done(); else toast(t("rv.copyFail"));
  }
  function copyReport() {
    const r = state.report; if (!r) return;
    const done = () => toast(t("rv.copied"));
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(r.md).then(done).catch(() => fallbackCopy(r.md, done));
    else fallbackCopy(r.md, done);
  }
  function shareReport() {
    const r = state.report; if (!r) return;
    if (navigator.share) navigator.share({ title: `${CFG.APP_NAME} — ${r.title}`, text: r.md }).catch(() => {});
    else copyReport();
  }
  function downloadReportMd() {
    const r = state.report; if (!r) return;
    download(r.filename, r.md, "text/markdown;charset=utf-8");
    toast(t("export.mdDone"));
  }

  // ---------- events ----------
  function onActionClick(e) {
    const el = e.target.closest("[data-action]"); if (!el) return;
    const act = el.dataset.action;
    switch (act) {
      case "go": changeView(el.dataset.view); break;
      case "lang": setLang(el.dataset.lang); break;
      case "quick": quickClick(el.dataset.q); break;
      case "openSheet": openSheet(); break;
      case "closeSheet": closeSheet(); break;
      case "sheetChip": sheetChip(el.dataset.group, el.dataset.value); break;
      case "resetFilters": resetFilters(); break;
      case "openApp": openApp(el.dataset.id); break;
      case "closeDetail": closeDetail(); break;
      case "detailTab":
        if (!state.detail) break;
        state.detail.tab = el.dataset.tab; state.detail.limit = 40;
        renderDetail();
        scrollToDetailTabs();
        break;
      case "drawerStar":
        if (!state.detail) break;
        state.detail.star = el.dataset.star; state.detail.limit = 40; syncDetailReviewTools(); renderReviewList();
        break;
      case "drawerTag":
        if (!state.detail) break;
        state.detail.tag = el.dataset.tag; state.detail.star = "all"; state.detail.limit = 40; renderDetail(); scrollToDetailTabs();
        break;
      case "reviewMore":
        if (!state.detail) break;
        state.detail.limit += 40; renderReviewList();
        break;
      case "toggleBookmark": toggleBookmark(el.dataset.id); break;
      case "toggleCompare": toggleCompare(el.dataset.id); break;
      case "savedTab": state.savedTab = el.dataset.tab; renderView(); window.scrollTo({ top: 0 }); break;
      case "exportBookmarks": exportBookmarks(); break;
      case "exportCsv": exportCsv(); break;
      case "exportJson": exportJson(); break;
      case "exportMd": exportMd(); break;
      case "openReport": openReport(el.dataset.kind || "weekly", el.dataset.id); break;
      case "closeReport": closeReport(); break;
      case "printReport": printReport(); break;
      case "shareReport": shareReport(); break;
      case "copyReport": copyReport(); break;
      case "downloadReportMd": downloadReportMd(); break;
      case "exportAppMd": {
        const a = appById(el.dataset.id);
        if (a) { download(`appradar-${a.id}-${state.meta.generatedDay}.md`, appMarkdown(a), "text/markdown;charset=utf-8"); toast(t("export.mdDone")); }
        break;
      }
      case "exportWeeklyMd": exportMd(state.apps.slice().sort((a, b) => (b.productScore || 0) - (a.productScore || 0))); break;
      case "trendMode": state.trendMode = el.dataset.mode; renderView(); break;
      case "heatCell": jumpFromHeat(el.dataset.gg, el.dataset.tag, el.dataset.mode); break;
      case "jumpTag": jumpExplore({ productPain: el.dataset.tag, sort: "product" }, "mics.filtering"); break;
      case "jumpGenreSort": jumpSort(el.dataset.sort); break;
      case "jumpViewSort": jumpSort(el.dataset.sort); break;
      case "proCta": toast(T().weekly.proCta); break;
      default: break;
    }
  }
  function bindEvents() {
    document.addEventListener("click", onActionClick);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { if (state.report) closeReport(); else if (state.sheetOpen) closeSheet(); else if (state.detail) closeDetail(); }
      if ((e.key === "Enter" || e.key === " ") && e.target && e.target.matches && e.target.matches(".app-row, .saved-top, .wk-item, .learn-item")) { e.preventDefault(); e.target.click(); }
    });
    window.addEventListener("popstate", applyRoute);
    window.addEventListener("hashchange", applyRoute);
    document.addEventListener("input", (e) => {
      const el = e.target; if (!el) return;
      if (el.id === "f-q") { state.filters.q = el.value; renderExplorerResults(); }
      else if (el.id === "dr-q") { if (state.detail) { state.detail.q = el.value; state.detail.limit = 40; renderReviewList(); } }
      else if (el.dataset && el.dataset.noteApp) { const id = el.dataset.noteApp; if (state.bookmarks[id]) { state.bookmarks[id].note = el.value; saveBookmarks(); } }
    });
    document.addEventListener("change", (e) => {
      const el = e.target; if (!el || !el.id) return;
      const f = state.filters;
      if (el.id === "f-saved") { f.savedOnly = el.checked; afterFilterChange(); }
      else if (el.id === "dr-tag") { if (state.detail) { state.detail.tag = el.value; state.detail.limit = 40; renderReviewList(); } }
      else if (el.id === "dr-sort") { if (state.detail) { state.detail.sort = el.value; state.detail.limit = 40; renderReviewList(); } }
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
        if (!state.meta.top5) state.meta.top5 = [];
        renderChrome();
        if (!location.hash) history.replaceState({ view: DEFAULT_VIEW }, "", location.pathname + location.search);
        state.lastRoute = location.hash;
        const r = parseRoute();
        if (r.type === "app" && appById(r.id)) { openDetail(r.id, { push: false }); }
        else {
          syncViewFilters((r.type === "view" && VIEWS.includes(r.view)) ? r.view : DEFAULT_VIEW);
          renderNav(); renderView();
        }
      })
      .catch(err => { state.loading = false; state.error = err; renderView(); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
