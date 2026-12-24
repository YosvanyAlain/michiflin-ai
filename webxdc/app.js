"use strict";

const TABS = [
  { id: "home", icon: "home" },
  { id: "ai", icon: "ai" },
  { id: "web", icon: "web" },
  { id: "apps", icon: "apps" },
  { id: "downloads", icon: "downloads" },
  { id: "settings", icon: "settings" },
];
const ENGINES = ["web", "news", "wiki"];
const searchEngine = (value) => ENGINES.includes(value) ? value : "web";
const IOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
const TOUCH = matchMedia("(pointer: coarse)").matches;

const cache = Object.assign({ version: "", admin: false, models: null, health: null, settings: null, jobs: [], maintenance_notice: null, update_notice: null, lang: "", at: 0 }, store.get("cache", {}));
// Administration help arrives over the bridge (hello) for verified admins
// only; it is kept in memory, never persisted or shipped in the package.
let helpAdminCatalog = null, helpAdminRequested = false;
function ensureHelpAdmin() {
  if (!cache.admin || helpAdminCatalog || helpAdminRequested) return Promise.resolve();
  helpAdminRequested = true;
  // Only a failed hello re-arms the request: a successful one without an
  // admin catalog must not loop render -> ensure -> hello -> render.
  return hello(true, true).then(() => { if (current.view === "help") render(); })
    .catch(() => { helpAdminRequested = false; });
}
// Cached jobs are hints, not an authoritative queue; validate before chrome()
// uses them. Keep the original stored record until a real snapshot replaces it.
cache.jobs = Array.isArray(cache.jobs) ? cache.jobs.filter(job => job && typeof job === "object" && typeof job.status === "string") : [];
const memo = new Map();
const VIEWS = {};

// A stable opening state is shared by the lazy loader and the group itself.
function createHelpGroupLoading() {
  const es=lang()!=="en";
  return h("section",{class:"help-group hg-pro hg-opening","aria-busy":"true","aria-label":es?"Abriendo Grupo de Ayuda":"Opening Help Group"},
    h("header",{class:"hg-header"},h("span",{class:"hg-group-mark"},icon("chatDots")),h("div",{class:"hg-heading"},h("b",{},es?"Grupo de Ayuda":"Help Group"),h("small",{},es?"Abriendo conversación…":"Opening conversation…"))),
    h("div",{class:"hg-messages"},h("div",{class:"hg-opening-status",role:"status","aria-live":"polite"},h("span",{class:"hg-opening-spinner","aria-hidden":"true"}),h("b",{},es?"Cargando mensajes del grupo…":"Loading group messages…"),h("p",{class:"muted"},es?"La conversación aparecerá aquí en cuanto llegue la respuesta.":"The conversation will appear here when the response arrives.")),
      h("div",{class:"hg-skeleton","aria-hidden":"true"},...[0,1,2].map(i=>h("div",{class:"hg-skeleton-message"+(i===1?" is-mine":"")},h("span",{}),h("div",{},h("i",{}),h("i",{})))))),
    h("footer",{class:"hg-footer"},h("div",{class:"hg-opening-compose","aria-hidden":"true"},es?"Esperando la conversación…":"Waiting for the conversation…")));
}

// Heavy panels load their scripts on first open (smaller first paint in WebView).
function installLazyView(name, scripts, tab, titleKey, registrar = "", styles = []) {
  VIEWS[name] = {
    tab,
    title: () => t(titleKey),
    __lazyScripts: scripts,
    render(main, params) {
      // Start the stylesheet first so the skeleton paints styled.
      const loading = Promise.all([
        ...styles.map((href) => ensureStyle(href)),
        ...scripts.map((src) => ensureScript(src)),
      ]);
      if(name==="community")fill(main,createHelpGroupLoading());
      else fill(main, h("p", { class: "empty small" }, t("loading")));
      const view = name;
      loading.then(() => {
        if (current.view !== view) return;
        // books.js only exports BookShelf; wire the view here after load.
        if (name === "books" && window.BookShelf && VIEWS.books && VIEWS.books.__lazyScripts) {
          VIEWS.books = {
            tab: "apps",
            title: () => t("tile_books"),
            render(root, next) { window.BookShelf.mount(root, next || {}); },
          };
        }
        if (registrar && typeof window[registrar] === "function") window[registrar]();
        const real = VIEWS[view];
        if (!real || real.__lazyScripts) {
          fill(main, h("p", { class: "note bad" }, t("view_failed_body")));
          return;
        }
        main.replaceChildren();
        real.render(main, params);
        installPendingNoticeNavigation(main, real.tab || name);
      }).catch(() => {
        if (current.view === view) fill(main, h("p", { class: "note bad" }, t("view_failed_body")));
      });
    },
  };
}
installLazyView("coder", ["brands.js", "coder.js"], "ai", "coder");
installLazyView("live_web", ["live.js"], "web", "live_title");
installLazyView("books", ["books.js"], "apps", "tile_books");
installLazyView("community", ["views/community.js"], "home", "community_title", "", ["styles/community.css"]);
installLazyView("feedback", ["views/community.js"], "settings", "feedback_title", "", ["styles/community.css"]);
installLazyView("help", ["views/help-catalog.js", "views/help.js"], "home", "help_title", "registerHelpView");
installLazyView("changelog", ["components/changelog.js"], "home", "changelog_title", "registerChangelogView");

// Onboarding/changelog load on first use only. The startup check runs from
// core constants + stored marks, so a returning user parses neither file.
function openOnboarding(force = false) {
  if (typeof onboarding === "function") { onboarding(force); return; }
  ensureScript("components/onboarding.js")
    .then(() => onboarding(force))
    .catch(() => toast(t("view_failed_body"), "bad"));
}

function maybeShowFirstRun() {
  const sheet = document.getElementById("sheet");
  if ((sheet && !sheet.hidden) || !window.webxdc) return;
  const tourPending = !store.get("tour_done", false) && !store.get("tour_permanent", false);
  const seen = store.get("changelog.seen", "");
  const changelogPending = seen !== `${APP_VERSION}:${APP_MINIAPP_VERSION}` && seen !== APP_VERSION;
  if (!tourPending && !changelogPending) return;
  Promise.all([ensureScript("components/onboarding.js"), ensureScript("components/changelog.js")])
    .then(() => maybeShowFirstRunOrChangelog())
    .catch(() => {});
}

// Keep the latest request markers in memory as well: local storage may reject
// a marker after the bridge has already saved and sent the tracked request.
let latestTranslationId = store.get("tr.latest", "") || (store.get("tr.result", null) || {}).rid || "";
let latestWeatherId = store.get("weather.latest", "");
let current = { view: TABS.some((tab) => tab.id === store.get("tab")) ? store.get("tab") : "home", params: {} };
let trail = [];
// A notice must never turn a missing cached result into another request.
let openingNoticeKey = "";
// A single selected notice belongs to the rendered result. Keep it until
// navigation so a redraw cannot acknowledge other outcomes in the same view.
let activeNoticeId = "";
// A reply arriving in the current view while it is covered or fading may need
// its exact snapshot redrawn when the view becomes visible again.
let deferredNoticeId = "";
let renderRevision = 0;
let pendingNoticeFocus = null;
// Set only by explicit navigation (go/swap/back/tab): renderView then moves
// focus to the view title so screen readers announce the new view instead
// of dropping focus to <body> when the old view is replaced.
let pendingTitleFocus = false;
// Persist unread state immediately; defer its badge until a visible reply or
// Home row has survived an actual paint. Navigation exposes it immediately.
const pendingNoticePaint = new Set();
let visibleNoticeCheck = null;
let visibilityRevision = 0;
// Image notifications acknowledge delivery receipts, never stored photo blobs.
let imagesReadyToAcknowledge = false;

function saveCache() {
  // result_link is a bearer URL: keep it in memory only, never on disk.
  const jobs = (cache.jobs || []).map((job) => {
    if (!job || !job.result_link) return job;
    const copy = { ...job };
    delete copy.result_link;
    return copy;
  });
  store.set("cache", { ...cache, jobs });
}

// Daily AI allowance of people who are not administrators (null for administrators).
function onQuota(quota) {
  cache.quota = quota || null;
  saveCache();
  bus.emit("quota");
}

function quotaLeft(kind) {
  const item = cache.quota && cache.quota[kind];
  return item && item.limit ? Math.max(0, item.limit - item.used) : null;
}

function quotaChip(kind) {
  if (!cache.quota) return null;
  if (cache.quota.low && kind !== "image") return h("span", { class: "chip warn" }, icon("bolt"), t("quota_low_chip"));
  const left = quotaLeft(kind);
  if (left === null) return null;
  const item = cache.quota[kind];
  if (!left) return h("span", { class: "chip warn" }, icon("clock"), t("quota_none_" + kind, { time: fmtTime(cache.quota.reset) }));
  return h("span", { class: "chip" }, icon("user"), t("quota_left_" + kind, { n: left, m: item.limit }));
}

function quotaNote() {
  const box = h("div", {});
  const draw = () => {
    if (!cache.quota) return fill(box);
    const left = (kind) => { const value = quotaLeft(kind); return value === null ? "∞" : String(value); };
    const unlimited = ["ask", "image", "code"].every((kind) => quotaLeft(kind) === null);
    fill(box, h("p", { class: `note ${cache.quota.low ? "warn" : ""}` }, icon(cache.quota.low ? "bolt" : "user"), h("span", { class: "grow" },
      unlimited ? t("quota_capacity_note") : t("quota_note", { ask: left("ask"), image: left("image"), code: left("code"), time: fmtTime(cache.quota.reset) }),
      cache.quota.low ? " " + t("quota_low_note") : "")));
  };
  bus.on("quota", draw);
  draw();
  return box;
}

const bus = {
  local: [],
  global: [],
  on(kind, fn) {
    this.local.push([kind, fn]);
  },
  always(kind, fn) {
    this.global.push([kind, fn]);
  },
  emit(kind, data) {
    for (const [name, fn] of [...this.global, ...this.local]) if (name === kind) fn(data);
  },
};

// ---------------------------------------------------------------------------
// Shell and navigation.
// ---------------------------------------------------------------------------
function chrome() {
  const button = (tab) => h("button", { class: "tab", "data-tab": tab.id, onclick: () => goTab(tab.id) },
    h("span", { class: "tab-icon" }, icon(tab.icon), h("i", { class: "tab-badge", hidden: true })), h("span", {}, t("tab_" + tab.id)));
  fill($("#rail"), h("div", { class: "rail-brand" }, icon("apps"), h("span", {}, "Michiflin ", h("b", {}, "AI"))), ...TABS.map(button));
  fill($("#tabs"), ...TABS.filter((tab) => tab.id !== "settings").map(button));
  $("#rail").setAttribute("aria-label", t("nav_primary"));
  $("#tabs").setAttribute("aria-label", t("nav_primary"));
  fill($("#back"), icon("back"));
  $("#back").setAttribute("aria-label", t("back"));
  $("#back").onclick = back;
  fill($("#gear"), icon("settings"));
  $("#gear").setAttribute("aria-label", t("tab_settings"));
  $("#gear").onclick = () => goTab("settings");
  $("#activity").onclick = pendingSheet;
  // General notices and inline outcomes may be below the fold or in a closed
  // disclosure. Recheck what is actually visible after scroll, resize or toggle.
  let checkingNotices = false;
  const checkNotices = () => {
    if (checkingNotices) return;
    checkingNotices = true;
    requestAnimationFrame(() => {
      checkingNotices = false;
      if (current.view === "home") markVisibleNoticesRead();
      else markInlineVisibleNoticesRead();
    });
  };
  $("#view").addEventListener("scroll", checkNotices, { passive: true });
  $("#view").addEventListener("toggle", checkNotices, true);
  // Chat and result views redraw their nodes when replies, models or quotas
  // update. A redraw can replace the exact node a pending acknowledgement
  // was watching; re-evaluate what is visible after each redraw so a reply
  // already on screen does not keep its bell until the next scroll.
  new MutationObserver(checkNotices).observe($("#view"), { childList: true, subtree: true });
  // Dynamic viewport units can settle one frame after the resize event.
  window.addEventListener("resize", () => requestAnimationFrame(() => { checkNotices(); bus.emit("home-layout"); }));
  activity();
  jobBadge();
}

// Navigation badges report unread results only, never a request still running.
// The top-right bell summarizes unread notices; all visible unread dots are centralized there.
const badgeCounts = {};
function pendingTarget(meta, rid) {
  // Same-session routing uses the full in-memory context: the persisted
  // row is scrubbed (free-text params like a search query are dropped),
  // so a shortcut back to a pending YouTube search lost its query and
  // opened an empty page (CI 2026-12-23).
  const ctx = (rid && bridge.ctxs.get(rid)) || meta.ctx || {};
  if (meta.op === "ask" && ctx.space) return { category: "ai", view: "chat", target: { view: "chat", params: { space: ctx.space } } };
  if (meta.op === "image") return { category: "ai", view: ctx.chatImage ? "chat" : "images",
    target: ctx.chatImage ? { view: "chat", params: { space: ctx.space } } : { view: "images", params: {} } };
  if (meta.op === "code") return { category: "ai", view: "coder", target: { view: "coder", params: {} } };
  if (["view-result", "translate-result", "weather-result"].includes(ctx.kind) && ctx.target) return { category: ctx.category, view: ctx.target.view, target: ctx.target };
  return null; // health/automatic updates are not user-facing tasks
}
function notificationCounts() {
  const counts = Object.fromEntries([...TABS.map(({ id }) => id), "community", "feedback"].map(id => [id, { pending: 0, unread: 0 }]));
  for (const item of store.get("notices", [])) {
    if (item.unread && !item.hidden && !pendingNoticePaint.has(item.id) && counts[item.category || "home"]) counts[item.category || "home"].unread += 1;
  }
  for (const [rid, meta] of Object.entries(bridge.pending())) {
    const target = pendingTarget(meta, rid);
    if (target && counts[target.category]) counts[target.category].pending += 1;
  }
  counts.downloads.pending += cache.jobs.filter((job) => !["done", "failed", "cancelled"].includes(job.status)).length;
  for (const id of ["ai", "web", "apps", "downloads", "settings", "community", "feedback"]) {
    counts.home.pending += counts[id].pending;
    counts.home.unread += counts[id].unread;
  }
  return counts;
}
function countLabel(base, count) {
  return `${base} · ${t("notification_counts", { unread: count.unread })}`;
}
function jobBadge() {
  const counts = notificationCounts();
  // All unread dots live in the bell; keep category counts for navigation.
  document.querySelectorAll(".tab[data-tab]").forEach((tab) => {
    const id = tab.dataset.tab, count = counts[id] || { pending: 0, unread: 0 };
    const total = id === "home" ? 0 : count.unread, node = $(".tab-badge", tab);
    if (node) { node.hidden = true; node.textContent = ""; }
    // Preserve category information for screen readers without drawing a dot.
    tab.setAttribute("aria-label", total ? countLabel(t("tab_" + id), count) : t("tab_" + id));
  });
  Object.assign(badgeCounts, Object.fromEntries(Object.entries(counts).map(([id, value]) => [id, value.unread])));
  bus.emit("badges");
}

// A provisional badge can change without any notice data changing. Avoid
// rebuilding interactive result cards while someone is scrolling or tapping.
function refreshNoticePaint() {
  jobBadge();
  bus.emit("notice-paint");
}

function installPendingNoticeNavigation(main, tab) {
  if (main.querySelector(":scope > .pending-notices")) return;
  // The category badge can represent several different results. Offer an
  // explicit way to open the next one without clearing the others.
  if (tab !== "home") {
    const next = h("button", { class: "btn ghost small pending-notices", hidden: true, onclick: () => goTab(tab) });
    const drawNext = () => {
      const count = store.get("notices", []).filter((item) => item.unread && !item.hidden && !pendingNoticePaint.has(item.id) && (item.category || "home") === tab && item.target).length;
      next.hidden = count === 0;
      if (count) fill(next, icon("bell"), t("notification_next", { n: count }));
    };
    bus.on("badges", drawNext);
    drawNext();
    main.prepend(next);
  }
}

function goTab(tab) {
  pendingTitleFocus = true;
  trail = [];
  activeNoticeId = "";
  current = { view: tab, params: {} };
  store.set("tab", tab);
  // The bell is the overview of notices. In another section, open the
  // newest unread result in that section rather than stranding its badge on
  // the section's empty landing page. Other unread notices remain available.
  const item = tab === "home" ? null : store.get("notices", []).find((entry) =>
    entry.unread && !entry.hidden && (entry.category || "home") === tab && entry.target);
  if (item && openNotice(item, tab)) return;
  render();
}

function go(view, params = {}) {
  pendingTitleFocus = true;
  trail.push({ ...current, scroll: $("#view").scrollTop });
  activeNoticeId = "";
  current = { view, params };
  render();
}

function swap(view, params = {}) {
  pendingTitleFocus = true;
  activeNoticeId = "";
  current = { view, params };
  render();
}

function back() {
  pendingTitleFocus = true;
  const previous = trail.pop();
  activeNoticeId = "";
  current = previous || { view: VIEWS[current.view].tab || "home", params: {} };
  render(previous ? previous.scroll : 0);
}

function render(scroll = 0) {
  if (current.view !== "community" && window.CommunityApp) window.CommunityApp.stopPolling();
  try { renderView(scroll); }
  catch (_) {
    // Local UI recovery only: no paid request, retry, reset or data deletion.
    const main = $("#view");
    main.className = "view";
    fill(main, card(h("h2", { "data-ui-recovery": "view" }, t("view_failed_title")),
      h("p", { role: "alert" }, t("view_failed_body")),
      h("div", { class: "row wrap" },
        h("button", { class: "btn", onclick: () => goTab("home") }, t("tab_home")),
        h("button", { class: "btn", onclick: () => goTab("settings") }, t("tab_settings"))),
      h("p", { class: "muted small" }, t("view_failed_help"))));
    $("#title").textContent = t("view_failed_title");
    openingNoticeKey = "";
  }
}

function renderView(scroll = 0) {
  if (!cache.admin && current.view === "admin") current = { view: "settings", params: {} };
  if (!cache.admin && (current.view==='live_web' || (current.view==='web' && current.params?.section==='live'))) current={view:'web',params:{}};
  // Replacing the view before its pending first paint cannot count as seeing
  // the reply. Publish its durable badge even if the old rAF never resumes.
  const hadPendingPaint = pendingNoticePaint.size > 0;
  pendingNoticePaint.clear();
  visibleNoticeCheck = null;
  const revision = ++renderRevision;
  if (typeof FileKitUI !== "undefined") FileKitUI.stop();
  if (window.BookShelf) window.BookShelf.leave();
  if (window.liveWeb && current.view !== "live_web") window.liveWeb.stop();
  const definition = VIEWS[current.view];
  // Direct navigation can also open an unread result. Resolve just one; a
  // second notice for this same view may refer to a different message or job.
  if (!activeNoticeId && current.view !== "home") {
    const item = store.get("notices", []).find((entry) => entry.unread && entry.target && samePlace(entry.target));
    if (item) { activeNoticeId = item.id; openingNoticeKey = item.cacheKey || ""; }
  }
  bus.local = [];
  $("#title").classList.toggle("home-title", current.view === "home");
  fill($("#title"), definition.title(current.params));
  $("#back").hidden = trail.length === 0;
  const tab = definition.tab || current.view;
  document.querySelectorAll(".tab").forEach((node) => {
    const selected = node.dataset.tab === tab;
    node.classList.toggle("on", selected);
    if (selected) node.setAttribute("aria-current", "page");
    else node.removeAttribute("aria-current");
  });
  $("#gear").classList.toggle("on", tab === "settings");
  if (tab === "settings") $("#gear").setAttribute("aria-current", "page");
  else $("#gear").removeAttribute("aria-current");
  const main = $("#view");
  main.className = "view enter";
  main.dataset.view = current.view;
  main.replaceChildren();
  if (current.view === "images") imagesReadyToAcknowledge = false;
  const brandViews = new Set(["ai", "personal_ai", "images", "chat"]);
  const runRender = () => {
    try { definition.render(main, current.params); }
    finally { openingNoticeKey = ""; }
  };
  if (brandViews.has(current.view) && typeof brandMark !== "function") {
    fill(main, h("p", { class: "empty small" }, t("loading")));
    const view = current.view;
    ensureScript("brands.js").then(() => {
      if (current.view !== view) return;
      main.replaceChildren();
      runRender();
      installPendingNoticeNavigation(main, tab);
    }).catch(() => {
      if (current.view === view) fill(main, h("p", { class: "note bad" }, t("view_failed_body")));
    });
  } else {
    runRender();
  }
  installPendingNoticeNavigation(main, tab);
  if (pendingTitleFocus) {
    pendingTitleFocus = false;
    try { $("#title").focus({ preventScroll: true }); } catch (_) { $("#title").focus(); }
  }
  main.scrollTop = scroll;
  if (hadPendingPaint) refreshNoticePaint();
  requestAnimationFrame(() => requestAnimationFrame(() => {
    if (revision !== renderRevision) return;
    main.classList.remove("enter");
    // A busy renderer can begin its fade late. Recheck for a bounded period
    // rather than losing the only acknowledgement callback at 250 ms.
    const revealWhenReady = (tries = 30) => {
      if (revision !== renderRevision) return;
      if (viewReady()) revealVisibleNotices();
      else if (tries) setTimeout(() => revealWhenReady(tries - 1), 100);
    };
    setTimeout(revealWhenReady, 250);
  }));
}

function activity() {
  const pending = Object.values(bridge.pending()).filter(meta => !meta.quiet).length;
  const node = $("#activity");
  node.hidden = pending === 0;
  fill(node, h("i", { class: "spinner" }), h("span", {}, String(pending)));
  node.setAttribute("aria-label", t("pending_title"));
}

// Translated text with a live elapsed counter in place of {time}.
function pendingState(meta) {
  const [key, at, vars] = meta.ack ? ["pending_working", meta.ack, {}]
    : meta.tries ? ["pending_retried", meta.sent, { n: meta.tries }]
    : ["pending_sent", meta.ts, {}];
  const [before, after = ""] = t(key, { ...vars, time: "\u0001" }).split("\u0001");
  return [before, since(at / 1000), after];
}

function opLabel(op) {
  const key = "op_" + op;
  const text = t(key);
  return text === key ? t("op_action") : text;
}

function pendingSheet() {
  const entries = Object.entries(bridge.pending()).filter(([, meta]) => !meta.quiet).sort((a, b) => b[1].ts - a[1].ts);
  let limit = 6;
  const rows = h("div", { class: "pending-compact-list" });
  const more = h("button", { class: "btn ghost small wide", onclick: () => { limit += 6; draw(); } }, t("pending_more"));
  const draw = () => {
    fill(rows, ...entries.slice(0, limit).map(([id, meta]) => h("div", { class: "pending-compact-row" },
      h("i", { class: "spinner" }), h("div", { class: "grow" }, h("b", {}, opLabel(meta.op)),
        h("small", { class: "muted" }, ...pendingState(meta))),
      bridge.canResend(id, meta) ? iconButton("refresh", t("retry"), () => { if (bridge.resend(id)) toast(t("retry_sent"), "ok"); closeSheet(); }) : null,
      iconButton("close", t("cancel"), () => { bridge.forget(id); closeSheet(); }))));
    more.hidden = entries.length <= limit;
  };
  draw();
  openSheet(t("pending_title") + " · " + entries.length, [rows,
    entries.length ? more : h("p", { class: "empty" }, t("pending_none")),
    h("details", { class: "pending-diagnostics" }, h("summary", {}, t("pending_advanced"), icon("down", "caret")),
      h("p", { class: "muted small" }, t("pending_hint")), syncTools(closeSheet))]);
}

// Repair tools: shown in the pending sheet and in Settings, so a stuck sync never needs a deleted chat.
function syncTools(after = () => {}) {
  const timing = h("div", { class: "sync-timings", role: "status", "aria-live": "polite" });
  const drawTiming = () => {
    const format = (record) => (record.ms / 1000).toLocaleString(lang(), { minimumFractionDigits: 1, maximumFractionDigits: 1 });
    const syncTime = bridge.timings.sync, requestTime = bridge.timings.request;
    fill(timing, h("p", { class: "muted small" }, t("sync_timing_explain")),
      syncTime ? h("p", { class: "small" }, t(syncTime.ok ? "sync_timing_sync" : "sync_timing_sync_error", { time: format(syncTime) })) : null,
      requestTime ? h("p", { class: "small" }, t(requestTime.ok ? "sync_timing_request" : "sync_timing_request_error", { name: opLabel(requestTime.op), time: format(requestTime) })) : null,
      !syncTime && !requestTime ? h("p", { class: "muted small" }, t("sync_timing_empty")) : null);
  };
  bus.on("bridge", drawTiming);
  drawTiming();
  return h("div", { class: "sync-tools" },
    h("p", { class: "muted small" }, t("sync_hint")), timing,
    h("div", { class: "row wrap" },
      h("button", { class: "btn small", onclick: () => {
        bridge.repair();
        hello(true);
        toast(t("sync_repaired"), "ok");
        after();
      } }, icon("refresh"), " ", t("sync_repair")),
      h("button", { class: "btn ghost small", onclick: () => confirmBox(t("reinstall_title"), t("reinstall_body"), t("reinstall_go")).then((yes) => {
        if (!yes) return;
        bridge.call("reinstall").then(() => toast(t("reinstall_sent"), "ok")).catch((error) => toast(error.message, "bad"));
        after();
      }) }, icon("downloads"), " ", t("reinstall"))));
}

// ---------------------------------------------------------------------------
// Shared building blocks.
// ---------------------------------------------------------------------------
function section(title, ...children) {
  return h("section", { class: "section" }, title ? h("h3", { class: "section-title" }, title) : null, ...children);
}

// Settings is where people come looking for one specific switch, so the
// secondary groups start folded. Everything stays one tap away instead of
// three screenfuls down, and the choice is remembered per group.
let foldSerial = 0;
function foldSection(title, ...children) {
  const key = "fold." + title;
  const open = store.get(key, false);
  const bodyId = "fold-body-" + (++foldSerial);
  const body = h("div", { class: "fold-body", id: bodyId }, ...children.filter(Boolean));
  const head = h("button", { class: "fold-head", type: "button", "aria-expanded": String(open), "aria-controls": bodyId },
    h("span", { class: "section-title" }, title), icon("down", "caret"));
  const box = h("section", { class: open ? "section fold open" : "section fold" }, head, body);
  head.onclick = () => {
    const next = !box.classList.contains("open");
    box.classList.toggle("open", next);
    head.setAttribute("aria-expanded", String(next));
    store.set(key, next);
  };
  return box;
}

function card(...children) {
  return h("div", { class: "card" }, ...children);
}

function empty(text, name = "info") {
  return h("div", { class: "empty" }, icon(name, "big"), h("p", {}, text));
}

function loading(text) {
  return h("div", { class: "loading", role: "status", "aria-live": "polite" }, h("i", { class: "spinner" }), h("span", {}, text || t("waiting")), since(now()),
    h("small", { class: "muted" }, t("waiting_hint")));
}

function failure(message, retry) {
  return h("div", { class: "failure" }, icon("alert"), h("p", {}, message), retry ? h("button", { class: "btn small", onclick: retry }, icon("refresh"), t("retry")) : null);
}

function iconButton(name, label, onclick, extra = "") {
  return h("button", { class: `icon-btn ${extra}`, "aria-label": label, title: label, onclick }, icon(name));
}

function headRow(title, ...tools) {
  return h("div", { class: "head-row" }, h("h3", { class: "section-title" }, title), h("div", { class: "row" }, ...tools));
}

function bar(value, total, extra = "", label = "") {
  const ratio = total > 0 ? Math.min(1, Math.max(0, value / total)) : 0;
  const pct = Math.round(ratio * 100);
  return h("div", { class: `bar ${extra}`, role: "progressbar", "aria-valuemin": "0", "aria-valuemax": "100",
    "aria-valuenow": String(pct), "aria-valuetext": pct + "%", "aria-label": label || null },
    h("i", { style: `width:${(ratio * 100).toFixed(1)}%` }));
}

function field(props) {
  // A placeholder alone is not a reliable accessible name (it vanishes while
  // typing and some readers skip it): mirror it into aria-label unless the
  // caller supplied a better label.
  const labelled = props && props.placeholder && !props["aria-label"]
    ? { "aria-label": props.placeholder } : {};
  return h("input", Object.assign({ class: "input", autocomplete: "off", autocapitalize: "off", spellcheck: false }, labelled, props));
}

function select(value, options, onchange, label = "") {
  return h("select", { class: "input", "aria-label": label || null, onchange: (event) => onchange(event.target.value) },
    options.map(([key, label]) => h("option", { value: key, selected: key === value }, label)));
}

function segmented(value, options, onchange, label = "") {
  // These controls pick one value and switch content in place; they own no
  // tabpanel, so the honest pattern is radiogroup/radio, not tablist/tab
  // (audit P3-20). Roving tabindex + arrow/Home/End, automatic activation.
  const root = h("div", { class: "segmented", role: "radiogroup",
    "aria-label": label || null });
  options.forEach(([key, text, iconName]) => add(root, h("button", {
    type: "button",
    class: key === value ? "on" : "", role: "radio", "aria-checked": String(key === value),
    tabindex: key === value ? "0" : "-1",
    onclick: () => {
      root.querySelectorAll("button").forEach((node) => {
        const selected = node.dataset.key === key;
        node.classList.toggle("on", selected);
        node.setAttribute("aria-checked", String(selected));
        node.tabIndex = selected ? 0 : -1;
      });
      onchange(key);
    },
    "data-key": key,
  }, iconName ? icon(iconName) : null, text)));
  root.addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    const buttons = [...root.querySelectorAll("button")];
    const at = buttons.indexOf(document.activeElement);
    if (at < 0 || !buttons.length) return;
    event.preventDefault();
    const next = event.key === "Home" ? 0
      : event.key === "End" ? buttons.length - 1
      : (at + (event.key === "ArrowRight" ? 1 : -1) + buttons.length) % buttons.length;
    buttons[next].focus();
    buttons[next].click();
  });
  return root;
}

// Visual radio group for appearance choices: each option shows its colours
// instead of asking the reader to pick a name blind. Roving tabindex with
// arrow/Home/End keys, automatic activation like segmented().
function swatchGroup(value, options, onchange, label, groupClass) {
  const root = h("div", { class: groupClass, role: "radiogroup", "aria-label": label });
  const paint = (chosen) => root.querySelectorAll("button").forEach((node) => {
    const selected = node.dataset.key === chosen;
    node.classList.toggle("on", selected);
    node.setAttribute("aria-checked", String(selected));
    node.tabIndex = selected ? 0 : -1;
  });
  options.forEach(([key, name, preview]) => add(root, h("button", {
    type: "button", class: key === value ? "on" : "", role: "radio",
    "aria-checked": String(key === value), "aria-label": name,
    tabindex: key === value ? "0" : "-1", "data-key": key,
    onclick: () => { paint(key); onchange(key); },
  }, preview, h("span", { class: "look-name" }, name))));
  root.addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(event.key)) return;
    const buttons = [...root.querySelectorAll("button")];
    const at = buttons.indexOf(document.activeElement);
    if (at < 0 || !buttons.length) return;
    event.preventDefault();
    const step = ["ArrowRight", "ArrowDown"].includes(event.key) ? 1 : -1;
    const next = event.key === "Home" ? 0
      : event.key === "End" ? buttons.length - 1
      : (at + step + buttons.length) % buttons.length;
    buttons[next].focus();
    buttons[next].click();
  });
  return root;
}

function stylePreview(style) {
  const [bg, surface, accent, dark] = STYLE_SWATCHES[style];
  return h("span", { class: "look-preview", "aria-hidden": "true",
      style: `background:linear-gradient(120deg, ${bg} 58%, ${dark} 58%)` },
    h("span", { class: "look-preview-card", style: `background:${surface}` },
      h("i", { class: "look-preview-line" }),
      h("i", { class: "look-preview-line short" }),
      h("i", { class: "look-preview-pill", style: `background:${accent}` })));
}

function accentPreview(accent) {
  const colour = ACCENT_SWATCHES[accent];
  return h("span", { class: "accent-dot", "aria-hidden": "true",
    style: colour ? `background:${colour}` : "background:var(--accent)" });
}

function autosize(area) {
  const fit = () => {
    area.style.height = "auto";
    area.style.height = `${Math.min(area.scrollHeight, 180)}px`;
  };
  area.addEventListener("input", fit);
  requestAnimationFrame(fit);
  return area;
}

function isUrl(text) {
  return /^(https?:\/\/)?([\w-]+\.)+[a-z]{2,}(\/\S*)?$/i.test(text.trim()) && !/\s/.test(text.trim());
}

function normalUrl(text) {
  const value = text.trim();
  return /^https?:\/\//i.test(value) ? value : `https://${value}`;
}

function looksLikeWebAddress(text) {
  const value = text.trim();
  if (!value || /\s/.test(value)) return false;
  return /^[a-z][a-z0-9+.-]*:\/\//i.test(value)
    || /^(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#].*)?$/i.test(value);
}


// Shared with live.js: validate public HTTPS before opening the remote browser.
function liveSite(value) {
  let url;
  try { url = new URL(value); } catch (error) { throw new Error("bad_url"); }
  if (url.protocol !== "https:" || url.username || url.password || (url.port && url.port !== "443")) throw new Error("bad_url");
  const host = url.hostname.toLowerCase().replace(/\.$/, "");
  const matches = (domain) => host === domain || host.endsWith("." + domain);
  if (["youtube.com", "youtu.be", "youtube-nocookie.com"].some(matches)) return "youtube";
  return "host:" + host;
}

function openLiveAddress(value, move = go) {
  if (!cache.admin) {
    try { move('reader',{url:parseReadableAddress(value)}); return true; }
    catch (_) { return false; }
  }
  const raw = value.trim();
  const url = normalUrl(raw);
  try {
    if (url.length > 4096 || (/^[a-z][a-z0-9+.-]*:\/\//i.test(raw) && !/^https:\/\//i.test(raw))) throw new Error("bad_url");
    liveSite(url);
  } catch (error) {
    toast(t("live_bad_url"), "bad");
    return false;
  }
  move("live_web", { name: t("live_title"), url });
  return true;
}

function parseReadableAddress(value) {
  const raw = String(value || "").trim();
  if (!raw || (/^[a-z][a-z0-9+.-]*:/i.test(raw) && !/^https?:\/\//i.test(raw) && !/^(?:[a-z0-9-]+\.)+[a-z]{2,}:\d+(?:[/?#].*)?$/i.test(raw))) {
    throw new Error("bad_url");
  }
  const url = normalUrl(raw);
  if (!url || url.length > 4096) throw new Error("bad_url");
  const parsed = new URL(url);
  if ((parsed.protocol !== "http:" && parsed.protocol !== "https:") || parsed.username || parsed.password || !parsed.hostname) {
    throw new Error("bad_url");
  }
  return url;
}

function chooseWebAddressMode(value, move = go) {
  let url;
  try { url = parseReadableAddress(value); }
  catch (error) { toast(t("invalid_url"), "bad"); return false; }
  if (!cache.admin) { move('reader',{url}); return true; }
  const canLive = liveAddressAllowed(url);
  const compactUrl = url.length > 96 ? `${url.slice(0, 93)}...` : url;
  openSheet(t("web_open_title"), [
    h("p", { class: "muted small live-launch-url", title: url }, compactUrl),
    h("div", { class: "stack" },
      h("button", {
        class: "btn primary wide",
        onclick: () => { closeSheet(); move("reader", { url }); },
      }, icon("book"), t("web_open_reader")),
      h("small", { class: "muted" }, t("web_open_reader_hint")),
      canLive ? h("button", {
        class: "btn ghost wide",
        onclick: () => { closeSheet(); openLiveAddress(url, move); },
      }, icon("live"), t("live_result_open")) : null,
      h("small", { class: "muted" }, t(canLive ? "web_open_live_hint" : "web_open_live_https"))),
  ]);
  return true;
}

function liveAddressAllowed(value) {
  if (!cache.admin) return false;
  try { if (typeof value !== "string" || value.length > 4096) return false; liveSite(value); return true; }
  catch (error) { return false; }
}

function remember(key, value, limit = 8) {
  const list = store.get(key, []).filter((item) => JSON.stringify(item) !== JSON.stringify(value));
  list.unshift(value);
  store.set(key, list.slice(0, limit));
}

// Keep results for different views separate even when they happen to use the
// same provider query (for example YouTube and YouTube Music).
function resultKey(op, args, view = current.view) {
  const legacy = op + JSON.stringify(args);
  if (!["search", "youtube_search", "music_search"].includes(op)) return legacy;
  return JSON.stringify(["view-result-v2", view, op, args]);
}
function baseResultKey(key) {
  try {
    const value = JSON.parse(key);
    return Array.isArray(value) && value[0] === "notice-snapshot-v1" && typeof value[1] === "string" ? value[1] : key;
  } catch (error) { return key; }
}

// Associate the *rendered* outcome with its request, not its old loading row.
// A notice is acknowledged only after this node exists and is actually visible.
function renderedResult(node, rid = "", selectedId = "") {
  if (rid) node.dataset.resultId = String(rid); else delete node.dataset.resultId;
  if (selectedId) node.dataset.noticeId = String(selectedId); else delete node.dataset.noticeId;
  requestAnimationFrame(markInlineVisibleNoticesRead);
}

// Request with in-memory reuse, so going back does not cost another e-mail.
async function fetchView(target, op, args, draw, options = {}) {
  const reportable = ["search", "music_search", "tool", "read", "music_item"].includes(op) ||
    (op === "action" && args.kind === "transcript");
  const selectedId = reportable && openingNoticeKey ? activeNoticeId : "";
  const legacy = op + JSON.stringify(args), canonical = resultKey(op, args);
  if (reportable && openingNoticeKey && ![canonical, legacy].includes(baseResultKey(openingNoticeKey))
      && !savedResult(openingNoticeKey) && !resultMemoHas(openingNoticeKey)) {
    // No snapshot under the notice key and it is not this query's result:
    // expired. A rid-keyed snapshot (answer after a reopen, when the query
    // was never persisted) is shown below instead of failing.
    fill(target, failure(t("notification_expired"))); renderedResult(target, "", selectedId); return;
  }
  const key = reportable ? (openingNoticeKey || canonical) : legacy;
  const saved = reportable && savedResult(key);
  const inMemory = reportable ? resultMemoHas(key) : memo.has(key);
  // The latest in-memory response takes precedence if the device could not
  // update its older persisted copy. Errors get the same bounded fallback.
  const cachedError = inMemory ? resultMemoErrors.get(key) : saved && saved.error;
  const cachedNotice = reportable && store.get("notices", []).find(item => item.unread && item.cacheKey === key && samePlace(item.target));
  const retry = () => fetchView(target, op, args, draw, { ...options, fresh: true });
  const renderFailure = (message) => fill(target, failure(message, retry), ...(options.errorExtras ? options.errorExtras(message) : []));
  if (!options.fresh && cachedError) {
    renderFailure(cachedError);
    if (reportable) renderedResult(target, cachedNotice?.resultId || "", selectedId);
    return;
  }
  if (!options.fresh && (inMemory || saved)) {
    draw(inMemory ? memo.get(key) : saved.data);
    if (reportable) {
      target.prepend(h("p", { class: "note saved-result" }, icon("clock"), h("span", { class: "grow" }, t("result_cached")),
        h("button", { class: "btn ghost small", onclick: () => fetchView(target, op, args, draw, { ...options, fresh: true }) }, t("result_refresh"))));
      renderedResult(target, cachedNotice?.resultId || "", selectedId);
    }
    return;
  }
  // A newer request for the same query is not the missing older response.
  if (reportable && !options.fresh && openingNoticeKey === key) {
    fill(target, failure(t("notification_expired"))); renderedResult(target, "", selectedId); return;
  }
  delete target.dataset.resultId; delete target.dataset.noticeId;
  fill(target, loading(options.label));
  if (reportable && resultPending(key)) {
    bus.on("result:" + key, (result) => {
      if (!target.isConnected) return;
      if (result.error) fill(target, failure(result.error, retry)); else draw(result.data);
      renderedResult(target, result.rid);
    });
    return;
  }
  let rid = "";
  try {
    const label = op === "tool" ? (options.noticeLabel || "notification_tool") : op === "music_search" ? "notification_music" :
      ({ news: "notification_news", reader: "notification_reader", transcript: "notification_transcript",
        music_item: "notification_music_item" })[current.view] || "notification_search";
    let data;
    if (reportable) {
      const request = bridge.request(op, args, resultContext(key, label));
      rid = request.id;
      data = await request.promise;
    } else data = await bridge.call(op, args);
    if (!reportable) memo.set(key, data);
    if (target.isConnected) { draw(data); if (reportable) renderedResult(target, rid); }
  } catch (error) {
    if (target.isConnected && !error.cancelled) {
      renderFailure(error.message);
      if (reportable) renderedResult(target, rid);
    }
  }
}

function samePlace(target) {
  if (!target || target.view !== current.view) return false;
  // Downloads canonicalizes its default subsection after render. Treat that
  // as the same visible page, but not the separate kit or links subsections.
  if (target.view === "downloads")
    return ((target.params || {}).section || "downloads") === ((current.params || {}).section || "downloads");
  return JSON.stringify(target.params || {}) === JSON.stringify(current.params || {});
}
function resultsVisible() {
  // A visible WebView can still be covered by its splash, introduction, or a
  // sheet. Do not consume results behind any of them, even in the same view.
  const sheet = $("#sheet");
  return document.visibilityState !== "hidden" && !$("#boot-mark") && !$(".intro-overlay") && (!sheet || sheet.hidden);
}
function coveredOnlyByLeavingBoot() {
  // The boot mark fades out non-blocking for ~190 ms after the app unlocks
  // (is-leaving: opacity to 0, pointer-events none). A reply landing in that
  // window is already on screen, so it is provisional like a view fade: no
  // badge, but acknowledgement still waits until the mark is really gone.
  // A sheet, introduction or hidden document on top is a real cover instead.
  const boot = $("#boot-mark"), sheet = $("#sheet");
  return !!boot && boot.classList.contains("is-leaving") &&
    document.visibilityState !== "hidden" && !$(".intro-overlay") && (!sheet || sheet.hidden);
}
function viewReady() {
  const main = $("#view");
  return !!main && !main.classList.contains("enter") && Number(getComputedStyle(main).opacity) >= 0.5;
}
function visiblePlace(target) {
  return resultsVisible() && viewReady() && samePlace(target);
}
function noticeNode(item) {
  const main = $("#view");
  if (!main || !item) return null;
  const selectors = [["noticeId", item.id], ["messageId", item.messageId], ["imageId", item.imageId],
    ["jobId", item.job && item.job.id], ["resultId", item.resultId]];
  for (const [attribute, value] of selectors) {
    if (!value) continue;
    const key = attribute.replace(/[A-Z]/g, (letter) => "-" + letter.toLowerCase());
    const node = Array.from(main.querySelectorAll(`[data-${key}]`)).find((element) => element.dataset[attribute] === String(value));
    if (node) return node;
  }
  return null;
}
function visibleContentBounds(main) {
  const bounds = main.getBoundingClientRect();
  let top = Math.max(0, bounds.top), bottom = Math.min(window.innerHeight, bounds.bottom);
  const left = Math.max(0, bounds.left), right = Math.min(window.innerWidth, bounds.right);
  if (current.view === "chat") {
    // Sticky controls occupy part of the scroller; a bubble hidden behind
    // them is not actually visible even if its rectangle overlaps #view.
    for (const header of main.querySelectorAll(".agent-mode, .chat-meta")) {
      const rect = header.getBoundingClientRect(), position = getComputedStyle(header).position;
      if ((position === "sticky" || position === "fixed") && rect.top <= top + 1 && rect.bottom > top) top = rect.bottom;
    }
    const composer = main.querySelector(".composer-wrap");
    if (composer && getComputedStyle(composer).position === "sticky") {
      const rect = composer.getBoundingClientRect();
      if (rect.bottom >= bottom - 1 && rect.top < bottom) bottom = rect.top;
    }
  }
  return { top, bottom, left, right };
}
function elementInView(node) {
  const main = $("#view");
  if (!main || !node || !node.isConnected) return false;
  // Chromium can retain a nonzero layout rectangle for a closed <details>.
  // Its hidden body must not count until the person opens the disclosure.
  for (let parent = node.parentElement; parent && parent !== main; parent = parent.parentElement) {
    if (parent.tagName === "DETAILS" && !parent.open) {
      const summary = Array.from(parent.children).find((child) => child.tagName === "SUMMARY");
      if (!summary || !summary.contains(node)) return false;
    }
  }
  const rect = node.getBoundingClientRect(), { top, bottom, left, right } = visibleContentBounds(main);
  const height = Math.max(0, Math.min(bottom, rect.bottom) - Math.max(top, rect.top));
  return bottom > top && right > left && rect.height > 0 && rect.width > 0 && rect.right > left && rect.left < right &&
    height >= Math.min(rect.height, bottom - top) / 2 && getComputedStyle(node).visibility !== "hidden";
}
function focusNotice(item, attempts = 30) {
  if (!item || item.category === "feedback") return;
  const main = $("#view"), revision = renderRevision;
  if (pendingNoticeFocus && pendingNoticeFocus.id === item.id && pendingNoticeFocus.revision === revision) return;
  const ticket = { id: item.id, revision };
  pendingNoticeFocus = ticket;
  const requiresNode = !!(item.messageId || item.imageId || item.resultId || (item.job && item.job.id));
  const stillHere = () => pendingNoticeFocus === ticket && activeNoticeId === item.id && revision === renderRevision &&
    main.isConnected && resultsVisible() && viewReady() && samePlace(item.target);
  const retryFocus = () => {
    if (attempts <= 0) return;
    // Opening a notice from the bell first closes the sheet (220 ms) and the
    // destination view fades in; a couple of animation frames can expire
    // before either settles, stranding the badge on a reply the person is
    // already looking at. Retry on a timer while this same view and notice
    // remain selected; leaving the view stops the retries, and a sheet that
    // stays open longer re-triggers acknowledgement when it closes.
    setTimeout(() => {
      if (activeNoticeId === item.id && revision === renderRevision &&
          store.get("notices", []).some((entry) => entry.id === item.id && entry.unread)) focusNotice(item, attempts - 1);
    }, 100);
  };
  requestAnimationFrame(() => {
    if (!stillHere()) {
      if (pendingNoticeFocus === ticket) pendingNoticeFocus = null;
      retryFocus();
      return;
    }
    const node = noticeNode(item);
    if (requiresNode && !node) { pendingNoticeFocus = null; retryFocus(); return; }
    if (node) {
      node.scrollIntoView({ block: "start", inline: "nearest", behavior: "auto" });
      if (item.target.view === "chat") {
        const overlap = visibleContentBounds(main).top - node.getBoundingClientRect().top;
        if (overlap > 0) main.scrollTop -= overlap + 8;
      }
    }
    // The first frame positions the exact outcome; a later frame confirms it
    // is still on screen and uncovered before changing its unread state.
    const visibility = visibilityRevision, sheet = sheetRevision;
    requestAnimationFrame(() => {
      if (!stillHere() || visibility !== visibilityRevision || sheet !== sheetRevision) {
        const retry = stillHere();
        if (pendingNoticeFocus === ticket) pendingNoticeFocus = null;
        if (retry) retryFocus();
        return;
      }
      pendingNoticeFocus = null;
      // A redraw may have replaced the bubble with an identical one for the
      // same message; what matters is that this notice's node is visible
      // now, not that it is the same DOM instance as last frame.
      if (node && !elementInView(noticeNode(item))) { retryFocus(); return; }
      const list = store.get("notices", []), entry = list.find((value) => value.id === item.id && value.unread);
      if (entry && entry.target && samePlace(entry.target)) {
        entry.unread = false;
        if (store.set("notices", list)) bus.emit("notices");
      }
    });
  });
}

// A geometrically visible node is only a candidate: it must survive a paint
// and remain the same, uncovered node in the next frame before being read.
function inPlaceNoticeNode(item, allowPending = false) {
  if (!item || !item.unread || (!allowPending && pendingNoticePaint.has(item.id)) || !resultsVisible() || !viewReady()) return null;
  if (current.view === "home") {
    if (item.target) return null;
  } else if (!item.observeInPlace || !item.target || !samePlace(item.target)) return null;
  const node = noticeNode(item);
  return elementInView(node) ? node : null;
}

function scheduleInPlaceNoticeRead(retries = 2) {
  if (visibleNoticeCheck || !resultsVisible() || !viewReady()) return;
  const ticket = { revision: renderRevision };
  visibleNoticeCheck = ticket;
  requestAnimationFrame(() => {
    if (visibleNoticeCheck !== ticket) return;
    if (ticket.revision !== renderRevision || !resultsVisible() || !viewReady()) { visibleNoticeCheck = null; return; }
    const visibility = visibilityRevision, sheet = sheetRevision;
    const candidates = new Map();
    for (const item of store.get("notices", [])) {
      const node = inPlaceNoticeNode(item);
      if (node) candidates.set(item.id, node);
    }
    if (!candidates.size) { visibleNoticeCheck = null; return; }
    requestAnimationFrame(() => {
      if (visibleNoticeCheck !== ticket) return;
      visibleNoticeCheck = null;
      if (ticket.revision !== renderRevision || visibility !== visibilityRevision || sheet !== sheetRevision || !resultsVisible() || !viewReady()) return;
      const list = store.get("notices", []);
      let changed = false;
      for (const item of list) {
        if (!candidates.has(item.id)) continue;
        // The candidate was visible last frame; if this notice's node is
        // still visible now it has been seen, even if a redraw replaced
        // the DOM node in between (chat redraws on model/quota updates).
        if (inPlaceNoticeNode(item)) { item.unread = false; changed = true; }
      }
      if (changed && store.set("notices", list)) bus.emit("notices");
    });
  });
}

function markInlineVisibleNoticesRead() {
  if (current.view === "home" || !resultsVisible() || !viewReady()) return;
  // A reply may arrive during the view's fade. Once its exact request-bound
  // node is actually exposed, use the same two-frame check as an in-place
  // arrival instead of leaving a stale badge until a later navigation.
  const list = store.get("notices", []);
  let changed = false;
  for (const item of list) {
    if (!item.unread || item.observeInPlace || !samePlace(item.target)) continue;
    const node = noticeNode(item);
    if (node && (node.dataset.noticeId === String(item.id) || (item.resultId && node.dataset.resultId === String(item.resultId))) && elementInView(node)) {
      item.observeInPlace = true; changed = true;
      if (deferredNoticeId === item.id) deferredNoticeId = "";
    }
  }
  if (changed) store.set("notices", list);
  scheduleInPlaceNoticeRead();
}

function confirmPendingNoticePaint(id, retries = 30) {
  const revision = renderRevision;
  requestAnimationFrame(() => {
    if (!pendingNoticePaint.has(id)) return;
    const item = store.get("notices", []).find((entry) => entry.id === id);
    const node = inPlaceNoticeNode(item, true), visibility = visibilityRevision, sheet = sheetRevision;
    requestAnimationFrame(() => {
      if (!pendingNoticePaint.delete(id)) return;
      const list = store.get("notices", []), entry = list.find((value) => value.id === id);
      let read = false;
      if (node && revision === renderRevision && visibility === visibilityRevision && sheet === sheetRevision && inPlaceNoticeNode(entry, true)) {
        entry.unread = false;
        read = store.set("notices", list);
      }
      if (read) bus.emit("notices");
      else if (retries && entry && entry.unread && revision === renderRevision && samePlace(entry.target) && coveredOnlyByLeavingBoot()) {
        // Still under the fading boot mark: keep the badge suppressed and
        // recheck after it is removed, instead of publishing the badge for
        // a reply that is already on screen. Leaving or backgrounding
        // clears pendingNoticePaint, which publishes it unread as usual.
        pendingNoticePaint.add(id);
        confirmPendingNoticePaint(id, retries - 1);
      } else {
        // Covered after arrival (sheet opened during the fade): hand the
        // notice to the deferred reveal instead of losing it.
        if (entry && entry.unread && !resultsVisible() && samePlace(entry.target)) {
          entry.observeInPlace = false;
          if (store.set("notices", list)) { activeNoticeId = entry.id; deferredNoticeId = entry.id; }
        }
        refreshNoticePaint(); scheduleInPlaceNoticeRead();
      }
    });
  });
}

function markVisibleNoticesRead() {
  if (!resultsVisible() || !viewReady()) return;
  // Home general rows and in-place replies need one painted, uncovered frame.
  scheduleInPlaceNoticeRead();
  if (current.view !== "home") {
    const list = store.get("notices", []);
    const item = activeNoticeId ? list.find((entry) => entry.id === activeNoticeId) :
      list.find((entry) => entry.unread && !entry.observeInPlace && entry.target && samePlace(entry.target));
    const imageReady = item && (!(item.target && item.target.view === "images") || imagesReadyToAcknowledge);
    if (item && item.unread && imageReady && item.target && samePlace(item.target)) {
      activeNoticeId = item.id;
      focusNotice(item);
    }
  }
}

function revealVisibleNotices() {
  if (!resultsVisible() || !viewReady()) return;
  const id = deferredNoticeId;
  deferredNoticeId = "";
  const item = id && store.get("notices", []).find((entry) => entry.id === id && entry.unread);
  if (item && item.id === activeNoticeId && item.cacheKey && samePlace(item.target)) {
    // Multiple replies can share a destination. Redraw the selected snapshot
    // before acknowledging it, instead of clearing a reply not on screen.
    if (!resultMemoHas(item.cacheKey) && !savedResult(item.cacheKey)) { openNotice(item); return; }
    openingNoticeKey = item.cacheKey;
    render();
  } else markVisibleNoticesRead();
}

function notice(text, kind = "info", options = {}) {
  const code = /^(?:(?:collaboration|local-ai)-[0-9]+|job-[a-zA-Z0-9_.-]{1,200})$/.test(options.code || "") ? options.code : "";
  const seen = store.get("noticeCodes", []);
  if (code && seen.includes(code)) return;
  const list = store.get("notices", []);
  const target = options.target || null;
  const job = options.job ? { id: String(options.job.id), status: options.job.status,
    title: plain(options.job.title).slice(0, 500), error: plain(options.job.error).slice(0, 5000),
    warning: plain(options.job.warning).slice(0, 5000) } : null;
  const item = { id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, ts: now(), text: plain(text).slice(0, 5000), kind,
    category: options.category || "home", target, cacheKey: options.cacheKey || "", imageId: options.imageId || "",
    messageId: options.messageId || "", resultId: options.resultId || "", job };
  const viewVisible = !!target && visiblePlace(target) && options.category !== "feedback";
  // Even an inline node in the viewport may not have painted yet. Persist it
  // unread first and confirm after two frames; no badge is shown meanwhile.
  // Targetless Home notices also need their own visible row.
  const inline = !!(job || item.messageId || item.resultId || (target && target.view === "images" && item.imageId));
  const visible = viewVisible && !inline;
  item.unread = options.local !== true && !visible;
  // Same place, uncovered, but not yet paint-ready (view fade): the reply
  // is provisional. Suppress its badge until the two-frame paint check
  // runs or the person leaves, which publishes it unread. Covered by a
  // sheet/splash/hidden document it is NOT provisional: the badge counts
  // at once and the deferred reveal below owns acknowledgement. The boot
  // mark already fading out is the exception: the app is unlocked and the
  // reply is on screen, so it stays provisional until the mark is gone.
  item.observeInPlace = !!(item.unread && inline && samePlace(target) && (resultsVisible() || coveredOnlyByLeavingBoot()));
  const provisional = item.observeInPlace;
  if (provisional) pendingNoticePaint.add(item.id);
  list.unshift(item);
  // Select a reply that arrived in this view while it was covered; an inline
  // outcome below the fold instead waits until seen or deliberately opened.
  if (item.unread && !item.observeInPlace && target && !visible && samePlace(target)) {
    activeNoticeId = item.id;
    deferredNoticeId = item.id;
  }
  // Retain unread notices while storage permits; trim older read history
  // and cap the total (audit P2-12: unread was unbounded). Oldest
  // informational unread go first; result/message notices are kept longest.
  let readKept = 0;
  let keep = list.filter((entry) => entry.unread || readKept++ < 30);
  if (keep.length > 250) {
    const droppable = keep.filter((entry) => entry.id !== item.id && entry.unread &&
      !entry.resultId && !entry.messageId && !entry.job).reverse();
    const drop = new Set(droppable.slice(0, keep.length - 250).map((entry) => entry.id));
    keep = keep.filter((entry) => !drop.has(entry.id));
    if (keep.length > 250) keep = keep.slice(0, 250);
  }
  const stored = store.set("notices", keep);
  if (stored && code) store.set("noticeCodes", [...seen, code].slice(-256));
  bus.emit("notices");
  if (provisional && stored) confirmPendingNoticePaint(item.id);
  else pendingNoticePaint.delete(item.id);
  if (!target && options.local !== true && current.view === "home") markVisibleNoticesRead();
}

// A local timeout is useful history, but it is not a reply from the bot and
// must not create an unread-response badge. Its destination stays accessible.
function resultNotice(text, kind, options, received = true) {
  notice(received ? text : t("notification_local_wait_ended"), kind, { ...options, local: !received });
}

// Older notices did not store the YouTube page in their destination, but the
// exact page is recoverable from their saved cache key without a new request.
function normalizePagedNotice(item) {
  const target = item && item.target, params = target && target.params;
  const key = item && typeof item.cacheKey === "string" ? baseResultKey(item.cacheKey) : "";
  if (!target || !["youtube", "music"].includes(target.view) || (params && params.resultPage) || !key.startsWith("youtube_search{")) return item;
  try {
    const args = JSON.parse(key.slice("youtube_search".length));
    if (!Number.isSafeInteger(args.page) || args.page < 1) return item;
    const normalized = { ...item, target: { ...target, params: { ...(params || {}), resultPage: args.page } } };
    const list = store.get("notices", []), index = list.findIndex((entry) => entry.id === item.id);
    if (index >= 0) { list[index] = normalized; store.set("notices", list); }
    return normalized;
  } catch (error) { return item; }
}

// An accented shortcut opens its latest unread result (or its pending view)
// rather than an empty tool. An expired cache never triggers a repeat.
function openNotice(item, rootTab = "") {
  if (!item) return false;
  item = normalizePagedNotice(item);
  const target = item.target;
  const definition = target && Object.prototype.hasOwnProperty.call(VIEWS, target.view) ? VIEWS[target.view] : null;
  const valid = definition && typeof definition.render === "function" && (!rootTab || (definition.tab || target.view) === rootTab);
  if (!valid) {
    // A damaged or obsolete destination has no page to host its warning.
    // Do not clear it until the toast itself survives an uncovered paint.
    if (!resultsVisible()) return false;
    const warning = toast(t("notification_expired"), "bad"), visibility = visibilityRevision, sheet = sheetRevision;
    requestAnimationFrame(() => {
      if (!warning.isConnected || !resultsVisible()) return;
      requestAnimationFrame(() => {
        if (!warning.isConnected || visibility !== visibilityRevision || sheet !== sheetRevision || !resultsVisible()) return;
        const list = store.get("notices", []), found = list.find((entry) => entry.id === item.id && entry.unread);
        if (found) { found.unread = false; if (store.set("notices", list)) bus.emit("notices"); }
      });
    });
    return false;
  }
  // Open even when the snapshot expired: each destination displays its own
  // persistent warning without repeating the request, then acknowledges it.
  openingNoticeKey = item.cacheKey || "";
  activeNoticeId = item.id;
  if (rootTab) {
    const params = target.params || {};
    if (target.view !== rootTab || Object.keys(params).length) trail.push({ view: rootTab, params: {}, scroll: 0 });
    current = { view: target.view, params };
  } else {
    trail.push({ ...current, scroll: $("#view").scrollTop });
    current = { view: target.view, params: target.params || {} };
  }
  render();
  return true;
}
function shortcutMatch(view, fallback, target) {
  if (!target || target.view !== view) return false;
  if (view !== "chat") return true;
  const space = (target.params || {}).space, wanted = fallback.space;
  return ["agent", "smart_agent"].includes(wanted) ? ["agent", "smart_agent"].includes(space) : space === wanted;
}
function shortcutCount(view, fallback = {}) {
  const matches = (target) => shortcutMatch(view, fallback, target);
  return {
    unread: store.get("notices", []).filter((item) => item.unread && !item.hidden && !pendingNoticePaint.has(item.id) && matches(item.target)).length,
    pending: Object.entries(bridge.pending()).map(([rid, meta]) => pendingTarget(meta, rid)).filter((item) => item && matches(item.target)).length,
  };
}
function openNotifiedView(view, fallback = {}) {
  const matches = (target) => shortcutMatch(view, fallback, target);
  const item = store.get("notices", []).find((entry) => entry.unread && matches(entry.target));
  if (item) { openNotice(item); return; }
  const pending = Object.entries(bridge.pending()).map(([rid, meta]) => pendingTarget(meta, rid)).find((entry) => entry && matches(entry.target));
  if (pending) go(pending.target.view, pending.target.params || {});
  else go(view, fallback);
}

// A bounded, local-only result cache lets a deliberately requested web or
// YouTube search finish after navigation/reopen without silently repeating it.
const RESULT_CACHE_KEY = "resultCache";
const RESULT_CACHE_SECONDS = 12 * 3600;
const resultMemoTimes = new Map();
const resultMemoErrors = new Map();
function resultMemoHas(key) {
  const at = resultMemoTimes.get(key);
  if (at && now() - at >= RESULT_CACHE_SECONDS) {
    resultMemoTimes.delete(key); resultMemoErrors.delete(key); memo.delete(key); return false;
  }
  return memo.has(key);
}
function savedResults() {
  const value = store.get(RESULT_CACHE_KEY, {});
  if (!value || typeof value !== "object" || Array.isArray(value)) return {};
  const keep = Object.fromEntries(Object.entries(value).filter(([, entry]) => entry && now() - Number(entry.at || 0) < RESULT_CACHE_SECONDS));
  if (Object.keys(keep).length !== Object.keys(value).length) store.set(RESULT_CACHE_KEY, keep);
  return keep;
}
function pruneSavedResults() {
  const records = savedResults(), last = store.get("tool.last", null);
  if (last && last.key && !records[last.key] && !resultPending(last.key)) store.del("tool.last");
}
function savedResult(key) {
  const record = savedResults()[key];
  return record && now() - Number(record.at || 0) < RESULT_CACHE_SECONDS ? record : null;
}
function saveResult(key, data, error = "", at = now()) {
  try {
    const safeError = error ? plain(String(error)).slice(0, 5000) : "";
    const body = JSON.stringify(error ? safeError : data);
    if (!body || new Blob([body]).size > 180000) return false;
    const records = savedResults();
    // Put the new entry first so equal timestamps cannot evict the just-arrived result.
    const ordered = [[key, { at, data, error: safeError }], ...Object.entries(records).filter(([old]) => old !== key)];
    const keep = Object.fromEntries(ordered.filter(([, value]) => value && now() - Number(value.at || 0) < RESULT_CACHE_SECONDS)
      .sort((a, b) => Number(b[1].at) - Number(a[1].at)).slice(0, 6));
    return store.set(RESULT_CACHE_KEY, keep);
  } catch (error) { return false; }
}
function rememberResultInMemory(key, data, at = now(), error = "") {
  resultMemoTimes.delete(key); resultMemoErrors.delete(key);
  if (resultMemoTimes.size >= 6) {
    const oldest = resultMemoTimes.keys().next().value;
    resultMemoTimes.delete(oldest); resultMemoErrors.delete(oldest); memo.delete(oldest);
  }
  memo.set(key, data); resultMemoTimes.set(key, at);
  if (error) resultMemoErrors.set(key, plain(String(error)).slice(0, 5000));
}

// A later reply may use the same query key. Preserve the earlier unread
// snapshot under its own notice before updating the canonical result. If an
// older client left several ambiguous notices, only the newest can safely use
// the surviving snapshot; the others explicitly report that it has expired.
function preserveUnreadResult(key) {
  const list = store.get("notices", []);
  const matches = list.filter((item) => item.unread && item.cacheKey === key);
  if (!matches.length) return true;
  const saved = savedResult(key), memory = resultMemoHas(key);
  const data = memory ? memo.get(key) : saved && saved.data;
  const error = memory ? (resultMemoErrors.get(key) || "") : (saved && saved.error) || "";
  const at = (memory && resultMemoTimes.get(key)) || (saved && saved.at) || now();
  const snapshot = JSON.stringify(["notice-snapshot-v1", key, matches[0].id]);
  // If the only copy is on disk and copying it fails, leave the old notice's
  // key intact. The new reply will use a different key instead of overwriting it.
  const copied = (memory || saved) && saveResult(snapshot, data, error, at);
  if (!copied && saved && !memory) return false;
  for (const item of matches) item.cacheKey = JSON.stringify(["notice-snapshot-v1", key, item.id]);
  if (!store.set("notices", list)) return false;
  if (memory) rememberResultInMemory(snapshot, data, at, error);
  bus.emit("notices");
  return true;
}

function resultPending(key) {
  // The persisted pending row keeps only scrubCtx() (no key: it embeds the
  // query, audit P2-9); the full context lives in bridge.ctxs for this
  // opening. Checking storage alone never matched and returning to a
  // pending page sent the request twice.
  const matches = (ctx) => ctx && ctx.kind === "view-result" && ctx.key === key;
  return [...bridge.ctxs.values()].some(matches)
    || Object.values(bridge.pending()).some((meta) => matches(meta.ctx));
}
function resultContext(key, label) {
  const definition = VIEWS[current.view];
  return { kind: "view-result", key, target: { view: current.view, params: { ...current.params } },
    category: definition.tab || current.view, label };
}
function receiveViewResult(data, error, ctx, rid, received = true) {
  if (!ctx || ctx.kind !== "view-result" || !ctx.target) return;
  // After a reopen the persisted context has no result key (it embeds the
  // query, audit P2-9): key the snapshot by rid instead, like translate and
  // weather already do. fetchView shows it via the notice's opening key.
  const baseKey = ctx.key || JSON.stringify(["pending-result-v1", rid]);
  // If localStorage refused the notice update, never overwrite a result that
  // an old notice still points to. The failure is already shown by store.set.
  const key = preserveUnreadResult(baseKey) ? baseKey : JSON.stringify(["notice-snapshot-v1", baseKey, rid]);
  // Keep both successful replies and errors available while this app stays
  // open, even if persistent storage is full or the reply exceeds its limit.
  rememberResultInMemory(key, error ? null : data, now(), error);
  saveResult(key, error ? null : data, error);
  const options = { category: ctx.category, target: ctx.target, cacheKey: key, resultId: rid };
  if (error) {
    const view = ctx.target.view;
    const utility = view === "tools" && UTILITIES.find((item) => item[0] === ctx.target.params?.tool);
    const name = utility ? `${t("tile_tools")} · ${t(utility[2])}` :
      t(({ results: "tab_web", youtube: "tile_youtube", music: "tile_music", news: "tile_news", tools: "tile_tools",
        reader: "tab_web", transcript: "act_transcript", music_item: "music_files_title" })[view] || "tab_web");
    resultNotice(`${name} · ${t("notification_query_failed")}`, "bad", options, received);
  } else resultNotice(t(ctx.label), "ok", options, received);
  bus.emit("result:" + baseKey, { data, error, rid, key });
}
for (const op of ["search", "youtube_search", "music_search", "tool", "read", "music_item", "action"]) bridge.handlers[op] = receiveViewResult;
bridge.handlers.translate = (data, error, ctx, rid, received = true) => {
  if (!ctx || ctx.kind !== "translate-result") return;
  const latest = latestTranslationId === rid;
  const record = { data, error: error || "", at: now(), rid };
  const key = JSON.stringify(["translate-result-v1", rid]);
  // A later request must not hide an older reply; each gets its own snapshot.
  rememberResultInMemory(key, data, record.at, error);
  saveResult(key, data, error, record.at);
  if (latest) {
    store.del("tr.latest");
    store.set("tr.result", record);
    bus.emit("translate_result", record);
  }
  resultNotice(t("notification_translate"), error ? "bad" : "ok", { category: "apps", target: ctx.target, resultId: rid, cacheKey: key }, received);
};
bridge.handlers.weather = (data, error, ctx, rid, received = true) => {
  if (!ctx || ctx.kind !== "weather-result") return;
  const latest = latestWeatherId === rid;
  const key = JSON.stringify(["weather-result-v1", rid]);
  rememberResultInMemory(key, data, now(), error);
  saveResult(key, data, error);
  if (latest) {
    store.del("weather.latest");
    if (error) store.set("weather.error", error);
    else { store.del("weather.error"); saveManualWeather(data); }
    bus.emit("weather_result", { data, error, rid });
  }
  // An older concurrent city request must not replace the latest forecast,
  // but its reply is still reachable through its own saved notice.
  resultNotice(t("notification_weather"), error ? "bad" : "ok", { category: "apps", target: ctx.target, resultId: rid, cacheKey: key }, received);
};
bus.always("notices", jobBadge);
bridge.watchers.add(jobBadge);
function reflectAppVisibility() {
  visibilityRevision += 1;
  const hidden = document.visibilityState === "hidden";
  document.documentElement.classList.toggle("app-hidden", hidden);
  if (hidden) {
    visibleNoticeCheck = null;
    if (pendingNoticePaint.size) { pendingNoticePaint.clear(); refreshNoticePaint(); }
  }
  // Keep the displayed selection when backgrounded: clearing it would consume
  // another unread result with the same destination on resume. A new reply
  // received while hidden selects itself in notice() instead.
  if (!hidden) { revealVisibleNotices(); recoverJobSnapshot(); }
}
document.addEventListener("visibilitychange", reflectAppVisibility);
document.documentElement.classList.toggle("app-hidden", document.visibilityState === "hidden");

// ---------------------------------------------------------------------------
// Bot replies: tap commands become buttons, links open in the reader.
// ---------------------------------------------------------------------------
function contextHelp(text) {
  return h("details", { class: "context-help" },
    h("summary", {}, icon("info"), h("span", {}, t("context_help")), icon("down", "caret")),
    h("p", { class: "muted small" }, text));
}

function actionLabel(action) {
  const quality = action.a && action.a[1] && /^\d+$/.test(action.a[1]) ? action.a[1] : "";
  const unit = action.k === "video" ? "p" : action.k === "audio" ? " kbps" : "";
  const base = has("act_" + action.k) ? t("act_" + action.k) : action.t;
  if (action.k === "resend" && action.a && action.a[1]) return `${base} ${action.a[1]}`;
  if (action.k === "more" && action.a && action.a[1]) return t("act_page", { n: action.a[1] });
  return quality ? `${base} ${quality}${unit}` : base;
}

async function runCommand(text, button) {
  if (button) button.classList.add("busy");
  try {
    const reply = await bridge.call("command", { text });
    if (reply.jobs) setJobs(reply.jobs);
    if (reply.page) {
      memo.set("read" + JSON.stringify({ url: reply.page.url, page: reply.page.page }), reply.page);
      go("reader", { url: reply.page.url, page: reply.page.page });
    } else {
      replySheet(reply);
    }
  } catch (error) {
    if (!error.cancelled) toast(error.message, "bad");
  } finally {
    if (button) button.classList.remove("busy");
  }
}

function hooksFor(actions = []) {
  const known = new Map(actions.map((action) => [action.t, action]));
  return {
    link: (url) => go("reader", { url }),
    command: (token) => {
      const action = known.get(token);
      if (!action) return h("code", {}, token);
      const button = h("button", { class: "chip action", onclick: () => runCommand(token, button) }, actionLabel(action));
      return button;
    },
  };
}

function replyBody(reply) {
  const parts = [];
  if (reply.text) parts.push(rich(reply.text, hooksFor(reply.actions)));
  if (reply.files && reply.files.length) parts.push(h("p", { class: "note" }, icon("chat"), t("files_in_chat", { n: reply.files.length })));
  return parts;
}

function replySheet(reply) {
  openSheet(t("reply"), replyBody(reply).length ? replyBody(reply) : h("p", { class: "muted" }, t("done")));
}

// ---------------------------------------------------------------------------
// Data from the bot.
// ---------------------------------------------------------------------------
const JOB_OUTCOMES = Object.freeze({ ready: ["notice_ready", "ok"], done: ["notice_done", "ok"],
  failed: ["notice_failed", "bad"], cancelled: ["notice_cancelled", "info"] });

function setJobs(jobs, notifyUnknown = true) {
  if (!Array.isArray(jobs)) return;
  const previous = new Map(cache.jobs.map((job) => [String(job.id), job]));
  const changes = [];
  cache.jobs = jobs.filter((job) => job && job.id != null && typeof job.status === "string").map((job) => {
    const before = previous.get(String(job.id));
    // A late in-flight push/snapshot must not undo a newer result. Untimestamped
    // legacy records still work, but can never overwrite a timestamped record.
    if (before && Number(before.updated) > Number(job.updated || 0)) return before;
    if (JOB_OUTCOMES[job.status] && (!before || before.status !== job.status) && (before || notifyUnknown)) changes.push(job);
    return job;
  }).slice(-25);
  for (const job of changes) {
    const [label, kind] = JOB_OUTCOMES[job.status];
    const code = `job-${String(job.id).replace(/[^a-zA-Z0-9_.-]/g, "_")}-${job.status}-${Number(job.created) || 0}-${Number(job.updated) || 0}`;
    notice(t(label, { name: job.title }), kind, { code, category: "downloads", target: { view: "downloads", params: {} }, job });
  }
  // Persist the notice before the reconciled cache. A crash between writes can
  // replay the transition, but its durable event code prevents a second badge.
  saveCache();
  jobBadge();
  bus.emit("jobs");
}

function upsertJob(job) {
  if (!job || job.id == null || typeof job.status !== "string") return;
  const jobs = cache.jobs.filter((item) => String(item.id) !== String(job.id));
  jobs.push(job);
  jobs.sort((a, b) => Number(a.id) - Number(b.id));
  setJobs(jobs, true);
}

// Push is the fast path. A quiet, bounded snapshot recovers a lost push only
// while real work is pending; never poll finished jobs or repeat user actions.
function recoverJobSnapshot() {
  if (document.visibilityState === "hidden" || now() - Number(cache.at || 0) < 60 || quietRefreshBusy()) return;
  if (cache.jobs.some((job) => !["ready", "done", "failed", "cancelled"].includes(job.status))) hello(true, true);
}

let syncing = null;

function hello(force = false, quiet = false) {
  if (!force && cache.at && now() - cache.at < 900 && cache.lang === lang()) return Promise.resolve();
  syncing = syncing || sync(force, quiet).finally(() => { syncing = null; });
  return syncing;
}

async function sync(force, quiet = false) {
  try {
    const started = healthClock();
    const data = await bridge.call("hello", {}, { quiet });
    observeHealth(data.health, started);
    if (typeof data.session === "string" && data.session) store.set("botSession", data.session);
    helpAdminCatalog = data.admin && data.help_admin ? data.help_admin : null;
    if (!data.admin) helpAdminRequested = false;
    Object.assign(cache, { version: data.version, admin: data.admin,
      primary_owner: typeof data.primary_owner === "boolean" ? data.primary_owner : undefined,
      models: data.models, health: data.health, settings: data.settings, delivery: data.delivery || {},
      maintenance_notice: data.maintenance_notice || null, update_notice: data.update_notice || null, modes: data.modes || null, lang: lang(), at: now() });
    saveCache();
    rateDerivedApproved = data.rates_derived_allowed === true;
    if (data.rates_summary && data.rates_summary.rates) {
      store.set("rates", mergeRateEnvelope(store.get("rates", null), data.rates_summary));
      saveRateObservation(informalRates(store.get("rates", null)));
    }
    if (data.feedback_summary) absorbFeedbackSummary(data.feedback_summary);
    if (data.weather_home) saveWeatherHome(data.weather_home);
    setJobs(data.jobs, false);
    bus.emit("rates");
    jobBadge();
    ["models", "health", "settings", "jobs", "hello"].forEach((kind) => bus.emit(kind));
  } catch (error) {
    if (force && !quiet && !error.cancelled) toast(error.message, "bad");
  }
}

let catalogRefresh = null;
function _refreshCatalogQuiet() {
  store.set("models.stale", true);
  if (!catalogRefresh) catalogRefresh = bridge.call("models").then(models => {
    cache.models = models; saveCache(); store.del("models.stale"); bus.emit("models");
  }).catch(() => {}).finally(() => { catalogRefresh = null; });
}
function _isModelChurnNotice(data) {
  if (!data || !data.models_changed) return false;
  const txt = `${data.es || ""} ${data.en || ""}`.toLowerCase();
  if (txt.includes("clave api") || txt.includes("api key")) return false;
  return /modelos? (retirado|nuevo)|nuevos? modelos?|ya no es gratis|fue retirado|vuelve a funcionar|models? removed|new free models|no longer free|was retired|works again/.test(txt);
}
bridge.pushes.models_stale = () => _refreshCatalogQuiet();
bridge.pushes.notice = (data) => {
  if (!data) return;
  if (!_isModelChurnNotice(data)) {
    notice(lang() === "en" ? data.en : data.es, data.kind, { code: data.code, ...(data.models_changed ? { category: "ai", target: { view: "ai", params: {} } } : {}) });
  }
  if (data.models_changed) _refreshCatalogQuiet();
};
bridge.pushes.maintenance = (data) => {
  if (data && cache.maintenance_notice && Number(data.revision || 0) < Number(cache.maintenance_notice.revision || 0)) return;
  cache.maintenance_notice = data || null;
  saveCache();
  bus.emit("maintenance");
  if (data && data.active) notice(lang() === "en" ? data.en : data.es, "warn");
};

bridge.pushes.update_notice = (data) => { cache.update_notice = data || null; saveCache(); bus.emit("update_notice"); };

bridge.pushes.job = upsertJob;

bridge.watchers.add(activity);
bridge.watchers.add(() => bus.emit("bridge"));

// ---------------------------------------------------------------------------
// Home.
// ---------------------------------------------------------------------------
const TILES = [
  ["ai", "tile_agent", "chat", { space: "agent" }],
  ["image", "tile_images", "images"],
  ["youtube", "tile_youtube", "youtube"],
  ["audio", "tile_music", "music"],
  ["translate", "tile_translate", "translate"],
  ["rates", "tile_rates", "rates"],
    ["weather", "tile_weather", "weather"],
  ["news", "tile_news", "news"],
  ["tools", "tile_tools", "tools"],
  ["book", "tile_books", "books"],
  ["health", "tile_health", "health"],
  ["notes", "tile_notes", "notes"],
];

function tiles(extra = [], omit = []) {
  const list = [...TILES, ...extra].filter(([name]) => !omit.includes(name));
  const root = h("div", { class: "tiles", "data-count": String(list.length) });
  const buttons = list.map(([name, label, view, params]) => {
    const count = h("i", { class: "tile-badge", hidden: true });
    const button = h("button", { class: `tile tile-${name}`, onclick: () => openNotifiedView(view, params || {}) },
      h("span", { class: "tile-icon" }, icon(name)), h("span", { class: "tile-label" }, t(label)), count);
    return { button, count, view, label, params: params || {} };
  });
  add(root, buttons.map((entry) => entry.button));
  const draw = () => {
    for (const entry of buttons) {
      const count = shortcutCount(entry.view, entry.params);
      const total = count.unread;
      entry.count.hidden = true; entry.count.textContent = "";
      entry.button.setAttribute("aria-label", total ? countLabel(t(entry.label), count) : t(entry.label));
    }
  };
  bus.on("badges", draw); draw();
  return root;
}

function homeCountdownBanner() {
  const active = cache.jobs.filter(job => !["done", "failed", "cancelled"].includes(job.status)).length;
  const avatarWrap = h("span", { class: "home-avatar-wrap", "data-bot-status": "connecting" },
    h("img", { class: "home-avatar", src: "avatar.png", alt: "Michiflin AI", width: "48", height: "48", decoding: "async" }),
    h("i", { class: "home-avatar-dot", "aria-hidden": "true" }));
  const status = h("span", { class: "home-bot-status", "data-bot-status": "connecting", role: "status" }, icon("refresh"), h("span", {}, t("bot_status_connecting")));
  const root = h("div", { class: "hero home-hero activity-hero home-countdown", role: "group", "aria-label": t("home_banner_countdown") },
    h("div", { class: "home-countdown-head" },
      avatarWrap,
      h("div", { class: "home-countdown-identity" },
        h("strong", { class: "home-brand" }, "Michiflin AI"),
        status),
      cache.admin ? h("span", { class: "home-role-pill" }, icon("shield"), "Admin") : null),
    h("button", { class: "home-countdown-action", type: "button", title: t("countdown_refresh"), onclick: () => hello(true, true) },
      h("span", { class: "home-countdown-label" }, icon("clock"), t("restart_in")),
      h("strong", { class: "home-countdown-value" }, restartCountdown()),
      h("span", { class: "home-countdown-refresh", "data-countdown-freshness": "" }, t("countdown_refresh_short"))),
    h("div", { class: "home-countdown-meta" },
      h("button", { class: "home-countdown-queue", type: "button", onclick: () => goTab("downloads") },
        icon("downloads"), t("active_jobs", { n: active })),
      h("button", { class: "home-countdown-queue", type: "button", onclick: () => go("health") },
        icon("health"), t("tile_health")),
      h("span", { class: "home-countdown-updated" }, icon("refresh"), cache.at ? [t("updated"), " ", since(cache.at)] : t("countdown_no_update"))));
  const paintStatus = () => {
    if (!status.isConnected) return;
    const notice = cache.maintenance_notice;
    const maintenance = !!(notice && notice.active && (!Number(notice.expires) || Number(notice.expires) > now()));
    const state = bridge.linkState(maintenance);
    const code = ["online", "connecting", "offline", "maintenance"].includes(state.code) ? state.code : "connecting";
    // Offline carries the age of the last proof of life; the rest stay short.
    const label = t("bot_status_" + code) + (code === "offline" && state.age != null
      ? ` · ${t("bot_status_last_contact", { when: fmtDuration(state.age / 1000) })}` : "");
    if (status.dataset.botStatus === code && status.dataset.label === label) return;
    status.dataset.botStatus = code; status.dataset.label = label;
    avatarWrap.dataset.botStatus = code; root.dataset.botStatus = code;
    fill(status, icon({ online: "check", connecting: "refresh", offline: "noLink", maintenance: "settings" }[code]),
      h("span", {}, label));
  };
  root.paintStatus = paintStatus;
  paintStatus();
  paintCountdown(root);
  requestAnimationFrame(paintStatus);
  return root;
}

// The monotonic interval survives navigation within this opening, but is not
// persisted across openings: a cached snapshot cannot prove the bot is still
// in the same session. A stale estimate remains explicitly marked as such.
let healthObservation = null;
let lastHomeHealthRefresh = -Infinity;
function healthClock() { return { mono: performance.now(), wall: Date.now() }; }
function observeHealth(data, start) {
  const end = healthClock(), server = Number(data && data.now), restart = Number(data && data.restart);
  const observation = data && start && [start.mono, start.wall, end.mono, end.wall, server, restart].every(Number.isFinite) &&
    end.mono >= start.mono && server > 0 && restart > server && restart - server <= 172800 &&
    Math.abs((end.wall - start.wall) - (end.mono - start.mono)) < 2000 ?
    { server, restart, start, end } : null;
  // A missing/late sample is not evidence that a still-valid observed deadline changed.
  if (observation) healthObservation = observation;
}
function restartEstimate(expected = null) {
  const obs = healthObservation, clock = healthClock();
  if (!obs || clock.mono < obs.end.mono || clock.mono - obs.end.mono > 86400000 ||
      obs.end.mono - obs.start.mono > 120000 ||
      Math.abs((clock.wall - obs.end.wall) - (clock.mono - obs.end.mono)) > 2000 ||
      (expected !== null && (!Number.isFinite(expected) || Math.abs(expected - obs.restart) > 5))) return null;
  const min = obs.restart - obs.server - (clock.mono - obs.start.mono) / 1000;
  const max = obs.restart - obs.server - (clock.mono - obs.end.mono) / 1000;
  if (min <= 0) return null;
  return { seconds: Math.max(0, Math.floor((min + max) / 2)),
    stale: clock.mono - obs.end.mono > 120000, uncertain: max - min > 5 };
}
function restartLabel(expected = null) {
  const estimate = restartEstimate(expected);
  if (!estimate) return t("countdown_unknown");
  const value = estimate.seconds;
  const time = `${String(Math.floor(value / 3600)).padStart(2, "0")}:${String(Math.floor(value % 3600 / 60)).padStart(2, "0")}:${String(value % 60).padStart(2, "0")}`;
  return t("countdown_estimate", { value: time });
}
function restartCountdown(expected = null) {
  return h("span", { "data-restart-countdown": expected === null ? "health" : String(expected),
    title: t("countdown_hint") }, restartLabel(expected));
}
function paintCountdown(root) {
  if (root.paintStatus) root.paintStatus();
  const counter = root.querySelector("[data-restart-countdown]");
  const label = restartLabel();
  if (counter && counter.textContent !== label) counter.textContent = label;
  const estimate = restartEstimate();
  root.dataset.urgency = !estimate ? "unknown" : estimate.seconds <= 300 ? "critical" : estimate.seconds <= 900 ? "soon" : "normal";
  const valueNode = root.querySelector(".home-countdown-value");
  if (valueNode) {
    valueNode.classList.toggle("is-blink", !!estimate && estimate.seconds <= 900);
    valueNode.classList.toggle("is-critical", !!estimate && estimate.seconds <= 300);
  }
  const freshness = root.querySelector("[data-countdown-freshness]");
  if (freshness) freshness.textContent = !estimate ? t("countdown_refresh_short") :
    estimate.stale ? t("countdown_stale") : estimate.uncertain ? t("countdown_uncertain") : t("countdown_refresh_short");
  // Keep the two useful indicators current even while a control has focus and
  // the carousel deliberately avoids rebuilding the slide.
  const queue = root.querySelector(".home-countdown-queue"), updated = root.querySelector(".home-countdown-updated");
  const active = cache.jobs.filter(job => !["done", "failed", "cancelled"].includes(job.status)).length;
  if (queue && queue.dataset.active !== String(active)) {
    queue.dataset.active = String(active);
    fill(queue, icon("downloads"), t("active_jobs", { n: active }));
  }
  const at = String(cache.at || 0);
  if (updated && updated.dataset.observed !== at) {
    updated.dataset.observed = at;
    fill(updated, icon("refresh"), cache.at ? [t("updated"), " ", since(cache.at)] : t("countdown_no_update"));
  }
}
setInterval(() => {
  document.querySelectorAll("[data-restart-countdown]").forEach(node => {
    const value = node.dataset.restartCountdown;
    const label = restartLabel(value === "health" ? null : Number(value));
    if (node.textContent !== label) node.textContent = label;
  });
  document.querySelectorAll(".home-countdown").forEach(paintCountdown);
  if (document.querySelector(".home-countdown")) refreshStaleHealthOnHome();
}, 1000);

function refreshStaleHealthOnHome() {
  const clock = healthClock();
  // Re-probe before the online window lapses (4-min cap).
  const contactStale = typeof bridge !== "undefined" && bridge.lastRecvAt &&
    Date.now() - bridge.lastRecvAt > 240000;
  if (document.visibilityState !== "hidden" && !syncing &&
      clock.mono - lastHomeHealthRefresh > 240000 &&
      (contactStale || (healthObservation && clock.mono - healthObservation.end.mono > 120000))) {
    lastHomeHealthRefresh = clock.mono;
    hello(true, true);
  }
}

function searchBox(initial = {}, replace = false, compact = false) {
  let engine = searchEngine(initial.engine || prefs.engine);
  let mode = ["standard", "advanced"].includes(initial.mode || prefs.searchMode) ? (initial.mode || prefs.searchMode) : "standard";
  const input = field({ type: "search", placeholder: t("search_placeholder"), value: initial.q || "", enterkeyhint: "search" });
  const submit = () => {
    const q = input.value.trim();
    if (!q) return;
    const move = replace ? swap : go;
    if (looksLikeWebAddress(q)) { chooseWebAddressMode(q, move); return; }
    remember("recent", { q, engine, mode });
    const same = replace && initial.q === q && searchEngine(initial.engine) === engine && (initial.mode || "standard") === mode;
    move("results", same ? { q, engine, mode, fresh: true } : { q, engine, mode });
  };
  input.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); submit(); } });
  const searchModes = segmented(mode, [["standard", t("search_standard_short"), "search"],
    ["advanced", t("search_advanced_short"), "bolt"]], (value) => { mode = value; prefs.searchMode = value; savePrefs(); });
  searchModes.setAttribute("aria-label", t("search_choose_mode"));
  const sources = segmented(engine, [["web", t("engine_web"), "web"], ["news", t("engine_news"), "news"],
    ["wiki", t("engine_wiki"), "book"]], (value) => { engine = value; });
  sources.setAttribute("aria-label", t("search_engine"));
  const options = h("div", { class: "search-options" },
    h("div", { class: "search-selectors" },
      h("div", { class: "stack" }, h("small", { class: "muted" }, t("search_choose_mode")), searchModes),
      h("div", { class: "stack" }, h("small", { class: "muted" }, t("search_engine")), sources)));
  return h("div", { class: "searchbox" },
    h("div", { class: "search-field" }, icon("search"), input, h("button", { class: "btn primary small", onclick: submit }, t("go"))),
    (compact || !cache.admin) ? h("details", { class: "home-search-options" },
      h("summary", {}, icon("settings"), t("home_search_options"), icon("down", "caret")), options) : options);
}

function noticeList() {
  const box = h("div", { class: "card list" });
  const draw = () => {
    const list = store.get("notices", []);
    fill(box, ...(list.length ? list.map((item) => {
      const open = item.target && VIEWS[item.target.view] ? () => openNotice(item) : null;
      return h(open ? "button" : "div", { class: `list-row notice ${item.kind} ${item.unread && !item.hidden && !pendingNoticePaint.has(item.id) ? "unread" : ""}`,
        "data-notice-id": item.id, onclick: open, "aria-label": open ? `${item.text} · ${t("notification_open")}` : null },
        icon(item.kind === "ok" ? "check" : item.kind === "bad" ? "alert" : "bell"),
        h("span", { class: "grow" }, item.text), h("small", { class: "muted" }, fmtTime(item.ts)), open ? icon("next") : null);
    }) : [h("p", { class: "empty small" }, t("notices_none"))]));
  };
  bus.on("notices", draw);
  // Badge exposure does not change the row content; update its state in place
  // so another pending row does not disappear between two animation frames.
  bus.on("notice-paint", () => {
    const byId = new Map(store.get("notices", []).map((item) => [item.id, item]));
    for (const row of box.querySelectorAll(".notice[data-notice-id]")) {
      const item = byId.get(row.dataset.noticeId);
      if (item) row.classList.toggle("unread", !!item.unread && !item.hidden && !pendingNoticePaint.has(item.id));
    }
  });
  draw();
  return box;
}

// An old local cache cannot grant permission in a new miniapp session.
let rateDerivedApproved = false;
let sharedRateRefresh = null;
let sharedRateRequestId = null;

function rateDataStale(data) {
  const at = Number(data && data.at);
  const interval = Number(data && data.refresh_seconds);
  const refresh = Number.isFinite(interval) && interval > 0 ? interval : 300;
  return !data || !!data.stale || !Number.isFinite(at) || at <= 0 || at > now() + 300 ||
    now() - at > 2 * refresh;
}

function refreshSharedRates(quiet = true) {
  if (sharedRateRefresh) {
    // A manual refresh can adopt the in-flight automatic request without
    // issuing another network operation or hiding the user's explicit work.
    if (!quiet && sharedRateRequestId) {
      const pending = bridge.pending(), meta = pending[sharedRateRequestId];
      if (meta && meta.quiet) { meta.quiet = false; bridge.save(pending); bridge.changed(); }
    }
    return sharedRateRefresh;
  }
  const request = bridge.request("rates", {}, null, { quiet });
  sharedRateRequestId = request.id;
  sharedRateRefresh = request.promise.then((data) => {
    rateDerivedApproved = data.derived_allowed === true;
    store.set("rates", mergeRateEnvelope(store.get("rates", null), data));
    saveRateObservation(informalRates(store.get("rates", data)));
    bus.emit("rates");
    return store.get("rates", data);
  }).catch((error) => {
    const saved = store.get("rates", null);
    if (saved && saved.rates) {
      store.set("rates", { ...saved, stale: true,
        ...(saved.published_table ? {published_table:{...saved.published_table,stale:true}} : {}) });
      bus.emit("rates");
    }
    throw error;
  }).finally(() => { sharedRateRefresh = null; sharedRateRequestId = null; });
  return sharedRateRefresh;
}

function watchVisibleRates(element) {
  let nextAttempt = 0;
  const check = async () => {
    if (!element.isConnected) return;
    const saved = store.get("rates", null);
    const age = saved ? now() - Number(saved.at || 0) : Infinity;
    const interval = Math.max(120, Number((saved || {}).refresh_seconds || 300));
    if (document.visibilityState !== "hidden" && age >= interval && now() >= nextAttempt && !quietRefreshBusy()) {
      nextAttempt = now() + interval;  // back off even when the bridge or API fails
      try {
        const result = await refreshSharedRates();
        nextAttempt = now() + Math.max(interval, Number(result.retry_after || 0));
      } catch (_error) { /* last saved rate remains explicitly marked */ }
    }
    if (element.isConnected) setTimeout(check, 30000);
  };
  setTimeout(check, 8000);
}

function quietRefreshBusy() {
  // Quiet refreshes yield to user-visible work and to the messenger's
  // recommended interval. This does not delay or silently repeat user tasks.
  const advertised = window.webxdc && window.webxdc.sendUpdateInterval;
  const interval = typeof advertised === "number" && Number.isFinite(advertised) && advertised >= 0 ? advertised : 10000;
  const recent = bridge.lastSentAt > 0 && Date.now() - bridge.lastSentAt < interval;
  return recent || !!syncing || Object.values(bridge.pending()).some((meta) => !!pendingTarget(meta));
}

// Per-person bot snapshot plus an offline device copy.
function weatherHome() {
  const saved = store.get("weatherHome", null);
  const empty = { city: "", auto: false, last: null, next_at: 0, interval: 21600 };
  if (!saved || typeof saved !== "object") return empty;
  // Old builds assumed a regional city; only keep it if the user locked a place id.
  if (saved.city && !Number(saved.place_id)) {
    const cleaned = { ...saved, city: "", auto: false, next_at: 0 };
    try { store.set("weatherHome", cleaned); } catch (_error) { /* keep in-memory */ }
    return cleaned;
  }
  return saved;
}

function validWeatherLast(last) {
  const at = Number(last && last.at);
  return !!(last && last.data && last.data.place && last.data.current &&
    Number.isFinite(at) && at > 0 && at <= now() + 300);
}

function saveWeatherHome(data) {
  if (!data || typeof data !== "object" || typeof data.city !== "string") return;
  const old = weatherHome();
  if (validWeatherLast(old.last) &&
      (!validWeatherLast(data.last) ||
       (old.last.data.place.id === data.last.data.place.id && Number(old.last.at) > Number(data.last.at)))) data = { ...data, last: old.last };
  store.set("weatherHome", data);
  bus.emit("weather_home");
}

function saveManualWeather(data) {
  if (!data || !data.place || !data.current) return;
  const { saved_at, saved_on_bot, ...snapshot } = data;
  const home = weatherHome();
  home.last = { at: Number(saved_at) || now(), data: snapshot, local_only: saved_on_bot !== true };
  store.set("weatherHome", home);
  bus.emit("weather_home");
}

function watchHomeWeather(element) {
  const check = () => {
    if (!element.isConnected) return;
    const saved = weatherHome();
    const due = Number(saved.next_at) || 0;
    const lastAttempt = Number(store.get("weatherHomeSyncAt", 0)) || 0;
    // Only retrieve the saved snapshot; the bot does the bounded API refresh.
    if (saved.auto === true && document.visibilityState !== "hidden" && now() >= due + 90 && now() - lastAttempt >= 21600 && !quietRefreshBusy()) {
      store.set("weatherHomeSyncAt", now());
      hello(true, true);
    }
    if (element.isConnected) setTimeout(check, 60000);
  };
  setTimeout(check, 90000);
}

// WMO codes from the saved Open-Meteo snapshot only. Unknown or missing
// conditions are neutral: never invent sunshine, precipitation, or a day/night.
function weatherScene(current) {
  if (!current || !(typeof current.code === "number" ||
      (typeof current.code === "string" && /^\d{1,3}$/.test(current.code.trim())))) return "unknown";
  const code = Number(current.code);
  if (!Number.isInteger(code)) return "unknown";
  if (code === 0) return "clear";
  if (code === 1 || code === 2) return "partly";
  if (code === 3) return "cloudy";
  if (code === 45 || code === 48) return "fog";
  if ([51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82].includes(code)) return "rain";
  if ([71, 73, 75, 77, 85, 86].includes(code)) return "snow";
  if ([95, 96, 99].includes(code)) return "storm";
  return "unknown";
}

function weatherIntensity(current) {
  const code = Number(current && current.code);
  if (!Number.isInteger(code)) return "mid";
  if ([51, 56, 61, 66, 80, 71, 85].includes(code)) return "light";
  if ([55, 57, 65, 67, 82, 75, 86, 96, 99].includes(code)) return "heavy";
  if (code === 95) return "mid";
  return "mid";
}

function weatherBannerArt(current) {
  const scene = weatherScene(current);
  if (scene === "unknown") return null;
  const intensity = weatherIntensity(current);
  const known = current.is_day_known !== false;
  const day = known && (current.is_day === 1 || current.is_day === true);
  const night = known && (current.is_day === 0 || current.is_day === false);
  const orb = scene === "clear" || scene === "partly";
  const cloud = scene !== "clear";
  const windy = Number(current.wind_kmh || current.wind || 0) >= 35;
  return h("span", {
    class: `weather-scene scene-${scene} intensity-${intensity}${night ? " at-night" : ""}${day ? " at-day" : ""}${windy ? " is-windy" : ""}`,
    "aria-hidden": "true",
  },
    night ? h("i", { class: "scene-stars" }) : null,
    orb && (day || night) ? icon(night ? "moon" : "sun", "scene-orb") : null,
    cloud ? icon("weather", "scene-cloud") : null,
    scene === "cloudy" || scene === "storm" || scene === "rain" ? icon("weather", "scene-cloud-far") : null,
    scene === "fog" ? h("i", { class: "scene-fog-lines" }) : null,
    scene === "rain" || scene === "storm" ? h("i", { class: "scene-precip-rain" }) : null,
    scene === "rain" && intensity === "heavy" ? h("i", { class: "scene-precip-rain scene-precip-rain-b" }) : null,
    scene === "snow" ? h("i", { class: "scene-precip-snow" }) : null,
    scene === "snow" && intensity !== "light" ? h("i", { class: "scene-precip-snow scene-precip-snow-b" }) : null,
    scene === "storm" ? icon("bolt", "scene-bolt") : null,
    scene === "storm" && intensity === "heavy" ? icon("bolt", "scene-bolt scene-bolt-b") : null);
}

// Retain only real, bounded observations already received from the bot. A
// stale fallback or redraw cannot manufacture a new point or a fresh timestamp.
function saveRateObservation(data) {
  const at = Number(data && data.at), value = Number(data && data.rates && data.rates.USD);
  if (!Number.isFinite(at) || at <= 0 || at > now() + 300 || !Number.isFinite(value) || value <= 0 || data.stale) return;
  const saved = store.get("rates.observations", []);
  if (Array.isArray(saved) && saved.some((point) => point && point.at === at && point.value === value)) return;
  const points = (Array.isArray(saved) ? saved : []).filter((point) => point && Number.isFinite(point.at) &&
    Number.isFinite(point.value) && point.value > 0 && point.at >= now() - 7 * 86400 && point.at < at);
  if (Array.isArray(saved) && saved.some((point) => point && point.at > at)) return;
  points.push({ at, value });
  store.set("rates.observations", points.slice(-48), true);
}

function rateObservationChart(data) {
  saveRateObservation(data);
  const saved = store.get("rates.observations", []);
  const points = (Array.isArray(saved) ? saved : []).filter((point) => point && Number.isFinite(point.at) &&
    Number.isFinite(point.value) && point.value > 0 && point.at >= now() - 7 * 86400).slice(-48);
  const head = h("span", { class: "rate-obs-head" }, h("small", {}, t("home_rates_readings")));
  const box = h("span", { class: "rate-observations" }, head);
  if (points.length < 2) {
    add(box, h("span", { class: "rate-chart-empty" }, icon("rates"), t("home_rates_need_readings")));
    return box;
  }
  const first = points[0], last = points[points.length - 1];
  const delta = Math.round((last.value - first.value) * 10) / 10;
  const deltaCls = delta > 0.05 ? "up" : delta < -0.05 ? "down" : "flat";
  const deltaTxt = `${delta > 0.05 ? "+" : ""}${fmtRate(delta)} CUP`;
  add(head, h("small", { class: `rate-delta ${deltaCls}` }, deltaTxt));

  // Optional local USD short-term linear trend projection when >=3 readings span >=6h.
  const canProject = rateDerivedApproved && prefs.derived !== false && points.length >= 3 && (last.at - first.at) >= 6 * 3600;
  let projVal = null;
  if (canProject) {
    const recent = points.slice(-12);
    const t0 = recent[0].at, n = recent.length;
    const xs = recent.map((p) => (p.at - t0) / 86400);
    const ys = recent.map((p) => p.value);
    const mx = xs.reduce((a, b) => a + b, 0) / n, my = ys.reduce((a, b) => a + b, 0) / n;
    let num = 0, den = 0;
    for (let i = 0; i < n; i += 1) { num += (xs[i] - mx) * (ys[i] - my); den += (xs[i] - mx) ** 2; }
    if (den > 1e-4) {
      const slope = Math.max(-last.value * 0.03, Math.min(last.value * 0.03, num / den));
      projVal = Math.max(1, last.value + slope * 3);
    }
  }

  const allVals = projVal !== null ? [...points.map((p) => p.value), projVal] : points.map((p) => p.value);
  const min = Math.min(...allVals), max = Math.max(...allVals);
  const realMin = Math.min(...points.map((p) => p.value)), realMax = Math.max(...points.map((p) => p.value));
  const xStart = 6, xSpan = projVal !== null ? 214 : 268, yTop = 10, yBot = 58, ySpan = yBot - yTop;
  const mapY = (v) => (max === min ? (yTop + yBot) / 2 : yBot - ySpan * (v - min) / (max - min));
  const coords = points.map((p) => [xStart + xSpan * (p.at - first.at) / (last.at - first.at || 1), mapY(p.value)]);

  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
  const el = (tag, attrs) => { const node = document.createElementNS(ns, tag); for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v)); return node; };
  const gid = "rg-" + Math.random().toString(36).slice(2, 7);
  svg.setAttribute("viewBox", "0 0 280 68"); svg.setAttribute("class", "rate-sparkline");
  svg.setAttribute("role", "img"); svg.setAttribute("aria-label", `${t("home_rates_readings")}: ${fmtRate(first.value)} → ${fmtRate(last.value)} CUP`);

  const defs = el("defs", {});
  const grad = el("linearGradient", { id: gid, x1: "0", y1: "0", x2: "0", y2: "1" });
  grad.append(el("stop", { offset: "0%", "stop-color": "#6ee7b7", "stop-opacity": "0.42" }),
    el("stop", { offset: "100%", "stop-color": "#6ee7b7", "stop-opacity": "0.02" }));
  defs.append(grad);
  svg.append(defs);

  // Subtle horizontal reference lines
  svg.append(
    el("line", { x1: xStart, y1: yTop, x2: 274, y2: yTop, class: "rate-grid-line" }),
    el("line", { x1: xStart, y1: (yTop + yBot) / 2, x2: 274, y2: (yTop + yBot) / 2, class: "rate-grid-line" }),
    el("line", { x1: xStart, y1: yBot, x2: 274, y2: yBot, class: "rate-grid-line" })
  );

  // Smooth quadratic area fill
  let smooth = `M ${coords[0][0].toFixed(1)} ${coords[0][1].toFixed(1)}`;
  for (let i = 1; i < coords.length; i += 1) {
    const [x0, y0] = coords[i - 1], [x1, y1] = coords[i];
    const cx = ((x0 + x1) / 2).toFixed(1);
    smooth += ` C ${cx} ${y0.toFixed(1)}, ${cx} ${y1.toFixed(1)}, ${x1.toFixed(1)} ${y1.toFixed(1)}`;
  }
  const [lx, ly] = coords[coords.length - 1];
  const area = `${smooth} L ${lx.toFixed(1)} ${yBot} L ${coords[0][0].toFixed(1)} ${yBot} Z`;
  svg.append(el("path", { d: area, fill: `url(#${gid})`, class: "rate-area" }));

  // Preserve exact polyline points contract for real observations
  const polyline = el("polyline", { points: coords.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" "), class: "rate-polyline-raw" });
  svg.append(polyline);
  svg.append(el("path", { d: smooth, fill: "none", class: "rate-curve" }));

  if (projVal !== null) {
    const py = mapY(projVal), px = 270;
    svg.append(el("line", { x1: lx.toFixed(1), y1: ly.toFixed(1), x2: px, y2: py.toFixed(1), class: "rate-forecast-line" }));
    svg.append(el("circle", { cx: px, cy: py.toFixed(1), r: "2.8", class: "rate-forecast-dot" }));
  }

  svg.append(
    el("circle", { cx: lx.toFixed(1), cy: ly.toFixed(1), r: "5.5", class: "rate-dot-halo" }),
    el("circle", { cx: lx.toFixed(1), cy: ly.toFixed(1), r: "2.8", class: "rate-dot" })
  );

  add(box, svg, h("span", { class: "rate-chart-scale" },
    h("small", {}, `${fmtRate(realMin)}–${fmtRate(realMax)} CUP`),
    projVal !== null ? h("small", { class: "rate-forecast-tag" }, `${t("rates_trend_est")}: ~${fmtRate(Math.round(projVal))} CUP`) :
      h("small", {}, `${fmtTime(first.at)} → ${fmtTime(last.at)}`)));
  return box;
}

function homeForecast(data) {
  if (!data || !Array.isArray(data.days)) return null;
  let today;
  try {
    const parts = new Intl.DateTimeFormat("en", { timeZone: data.timezone || undefined, year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date());
    const part = (name) => parts.find((value) => value.type === name).value;
    today = `${part("year")}-${part("month")}-${part("day")}`;
  } catch (_error) { today = new Date().toISOString().slice(0, 10); }
  const seen = new Set();
  const days = data.days.filter((day) => {
    if (!day || !/^\d{4}-\d{2}-\d{2}$/.test(day.date || "") || day.date <= today || seen.has(day.date)) return false;
    const date = new Date(day.date + "T12:00:00Z");
    if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== day.date) return false;
    seen.add(day.date); return true;
  }).sort((a, b) => a.date.localeCompare(b.date)).slice(0, 4);
  return h("span", { class: "home-forecast" }, h("small", { class: "forecast-heading" }, t("home_weather_next")),
    days.length ? h("span", { class: "forecast-days" }, days.map((day) => h("span", { class: "forecast-day", title: `${day.date} · ${weatherDescription(day)}` },
      h("time", { datetime: day.date }, new Date(day.date + "T12:00:00Z").toLocaleDateString(lang(), { weekday: "short", timeZone: "UTC" })),
      icon(weatherIcon(day.code, true)), h("span", {}, h("b", {}, weatherValue(day.high, "°")), " / ", weatherValue(day.low, "°"))))) :
      h("small", { class: "forecast-empty" }, t("home_weather_no_future")));
}

function homeWeatherBanner() {
  const saved = weatherHome();
  const last = validWeatherLast(saved.last) ? saved.last : null;
  const data = last && last.data;
  const currentWeather = data && data.current;
  const old = last && now() - Number(last.at) > 1.2 * Math.max(21600, Number(saved.interval) || 0);
  return h("button", { class: "weather-banner", "data-weather-scene": weatherScene(currentWeather),
      "data-weather-intensity": currentWeather ? weatherIntensity(currentWeather) : "mid",
      "data-weather-day": currentWeather && currentWeather.is_day_known !== false ? (currentWeather.is_day ? "1" : "0") : "",
      onclick: () => go("weather") },
    weatherBannerArt(currentWeather),
    h("div", { class: "rate-banner-top" }, h("span", { class: "rate-kicker" }, icon("weather"), t("home_banner_weather")),
      h("span", { class: "rate-banner-brand" }, "Open-Meteo", icon("next"))),
    data ? h("div", { class: "weather-banner-body" }, icon(weatherIcon(currentWeather.code, currentWeather.is_day_known === false ? null : (currentWeather.is_day ?? null)), "weather-banner-icon"),
      h("div", { class: "weather-banner-copy" }, h("small", {}, data.place.label),
        h("div", {}, h("strong", {}, weatherValue(currentWeather.temp, "°C")), h("span", {}, weatherDescription(currentWeather))))) :
      h("div", { class: "weather-banner-copy weather-banner-placeholder" },
        icon("weather", "weather-banner-placeholder-icon"),
        h("div", {},
          saved.city ? h("b", {}, saved.city) : null,
          h("small", {}, t(saved.city ? "weather_banner_saved_empty" : "weather_banner_empty")))),
    homeForecast(data),
    h("span", { class: "rate-banner-foot" }, last ? [t(old ? "weather_banner_old" : "weather_banner_saved"), " · ", fmtTime(last.at)] : t("weather_source")));
}


const INFORMAL_CODES = ["USD", "EUR", "ECU", "CAD", "MXN", "ZELLE", "CLA"];
function publishedTable(data) {
  const table = data && data.published_table;
  return table && table.market === "informal" && table.rates &&
    ["USD","EUR","CAD","MXN","ZELLE","CLA"].every(code => Number.isFinite(Number(table.rates[code])) && Number(table.rates[code]) > 0) ? table : null;
}
function informalRates(data) {
  const table = publishedTable(data);
  if (table) return { ...table, refresh_seconds: data.refresh_seconds, derived_allowed: data.derived_allowed };
  return data ? { ...data, rates: Object.fromEntries(Object.entries(data.rates || {}).filter(([code]) => INFORMAL_CODES.includes(code))) } : null;
}
function visibleRateEntries(data) {
  const table = publishedTable(data);
  const api = Object.fromEntries(Object.entries(data.rates || {}).filter(([code]) => !table || !INFORMAL_CODES.includes(code)));
  return { ...api, ...(informalRates(data)?.rates || {}) };
}
function mergeRateEnvelope(previous, incoming) {
  const at = Number(previous && previous.at);
  const base = !previous || !Number.isFinite(at) || at <= 0 || at > now()+300 || Number(incoming.at)>=at ? incoming : previous;
  const oldTable = publishedTable(previous), newTable = publishedTable(incoming);
  const table = newTable && (!oldTable || Number(newTable.at)>=Number(oldTable.at)) ? newTable : oldTable;
  return table ? {...base,published_table:table} : base;
}
function rateQuote(data, code) {
  if (!data) return null;
  const table = publishedTable(data);
  return table && Object.hasOwn(table.rates, code) ? { ...table, derived_allowed: data.derived_allowed, refresh_seconds: data.refresh_seconds } : data;
}
function rateName(code) {
  return ({USD:t("rate_name_usd"),EUR:t("rate_name_eur"),ECU:t("rate_name_eur"),CAD:t("rate_name_cad"),MXN:t("rate_name_mxn"),ZELLE:t("rate_name_zelle"),CLA:t("rate_name_cla")})[code] || rateDisplayCode(code);
}

function homeRatesBanner() {
  const data = informalRates(store.get("rates", null));
  const valid = data && data.rates && typeof data.rates === "object";
  const stale = valid && rateDataStale(data);
  const picks = valid ? ["USD", Number(data.rates.EUR) > 0 ? "EUR" : "ECU", "CAD", "MXN", "ZELLE", "CLA"].filter((code) => Number.isFinite(Number(data.rates[code])) && Number(data.rates[code]) > 0) : [];
  return h("button", { class: `rate-banner${stale ? " is-stale" : ""}`, onclick: () => go("rates") },
    h("div", { class: "rate-banner-top" }, h("span", { class: "rate-kicker" }, icon("rates"), t("rates_banner_title")),
      h("span", { class: "rate-banner-brand" }, "elTOQUE · ", t("rates_open_tool"), icon("next"))),
    h("span", { class: "rate-banner-grid" },
      picks.length ? h("span", { class: "rate-banner-values", "data-count": String(picks.length) }, picks.map((code) =>
        h("span", { class: "rate-pill" }, h("small", { class: "rate-code", title: rateName(code) }, rateDisplayCode(code)), h("b", { class: "rate-num" }, fmtRate(data.rates[code])), h("small", { class: "rate-unit" }, "CUP")))) :
        h("span", { class: "rate-banner-empty" }, icon("rates", "rate-banner-empty-icon"), h("span", {}, t("rates_banner_empty"))),
      valid ? rateObservationChart(data) : null),
    h("span", { class: "rate-banner-foot" }, valid ? [t(stale ? "rates_saved_status" : "rates_live_status"), " · ", fmtTime(data.at), " · ", since(data.at)] : t("rates_banner_sub")));
}

function homeCarousel() {
  const slot = h("div", { class: "home-banner-slot", "aria-live": "off" });
  const labels = ["home_banner_countdown", "home_banner_rates", "home_banner_weather"];
  const slides = [
    homeCountdownBanner,
    homeRatesBanner,
    homeWeatherBanner,
  ];
  const cards = slides.map(slide => slide());
  const signatures = () => ["countdown", JSON.stringify([store.get("rates", null), store.get("rates.observations", null)]), JSON.stringify(weatherHome())];
  let observed = signatures();
  let reservedWidth = 0, reservedHeight = 0;
  let active = 0;
  let rotateTimer = 0;
  // WCAG 2.2.2: auto-rotating content needs a pause mechanism. The choice
  // persists, so pausing once is enough; hover/focus also hold the slide.
  let paused = store.get("home.carouselPaused", false) === true;
  let hovering = false;
  const scheduleRotate = () => {
    clearTimeout(rotateTimer);
    if (!root.isConnected) return;
    rotateTimer = setTimeout(() => {
      if (!root.isConnected) return;
      const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (!paused && !hovering && !reduced && document.visibilityState !== "hidden" && !root.contains(document.activeElement)) {
        active = (active + 1) % slides.length;
        draw(true);
      }
      scheduleRotate();
    }, 8500);
  };
  const selectSlide = (next) => {
    const idx = ((next % slides.length) + slides.length) % slides.length;
    if (idx === active) return;
    active = idx;
    draw(true);
    scheduleRotate();
  };
  const dots = labels.map((key, index) => h("button", { class: "home-banner-dot", type: "button", "aria-label": t(key),
    title: t(key), onclick: () => selectSlide(index) }));
  const pauseButton = h("button", { class: "home-banner-pause", type: "button" });
  const paintPause = () => {
    pauseButton.setAttribute("aria-pressed", String(paused));
    pauseButton.setAttribute("aria-label", t(paused ? "home_banner_resume" : "home_banner_pause"));
    pauseButton.title = t(paused ? "home_banner_resume" : "home_banner_pause");
    fill(pauseButton, icon(paused ? "play" : "pause"),
      h("span", {}, t(paused ? "home_banner_resume_short" : "home_banner_pause_short")));
  };
  pauseButton.addEventListener("click", () => {
    paused = !paused;
    store.set("home.carouselPaused", paused);
    paintPause();
    if (!paused) scheduleRotate();
  });
  paintPause();
  const root = h("section", { class: "home-carousel", "aria-label": t("home_banners") }, slot,
    h("div", { class: "home-carousel-bar" },
      h("div", { class: "home-banner-controls", role: "group", "aria-label": t("home_banners") }, dots, pauseButton)));
  root.addEventListener("mouseenter", () => { hovering = true; });
  root.addEventListener("mouseleave", () => { hovering = false; });
  // Smooth horizontal touch swipe between hero banners
  let touchStartX = 0, touchStartY = 0, swiping = false;
  slot.addEventListener("touchstart", (ev) => {
    if (ev.touches.length !== 1) return;
    touchStartX = ev.touches[0].clientX;
    touchStartY = ev.touches[0].clientY;
    swiping = true;
  }, { passive: true });
  slot.addEventListener("touchend", (ev) => {
    if (!swiping || !ev.changedTouches.length) return;
    swiping = false;
    const dx = ev.changedTouches[0].clientX - touchStartX;
    const dy = ev.changedTouches[0].clientY - touchStartY;
    if (Math.abs(dx) > 42 && Math.abs(dx) > Math.abs(dy) * 1.35) {
      selectSlide(dx < 0 ? active + 1 : active - 1);
    }
  }, { passive: true });
  const reserveSpace = () => {
    if (!slot.isConnected || !slot.clientWidth) return;
    // Measure all three real local-data layouts at this exact width, not just
    // the previously visible slide. Text zoom, six rates and a forecast must
    // not make controls jump when the person changes banners.
    const probe = h("div", { class: "home-banner-slot home-banner-measure", "aria-hidden": "true", inert: "" });
    probe.style.width = `${slot.clientWidth}px`;
    root.append(probe);
    try {
      let height = 0;
      for (const card of cards) {
        const node = card.cloneNode(true); probe.append(node);
        height = Math.max(height, node.offsetHeight);
        node.remove();
      }
      if (reservedWidth !== slot.clientWidth) { reservedWidth = slot.clientWidth; reservedHeight = 0; }
      reservedHeight = Math.max(reservedHeight, height);
      slot.style.minHeight = `${reservedHeight}px`;
    } finally { probe.remove(); }
  };
  const draw = (animate = false) => {
    reserveSpace();
    const card = cards[active];
    card.classList.remove("is-banner-enter");
    if (animate) card.classList.add("is-banner-enter");
    if (slot.firstElementChild !== card) fill(slot, card);
    if (active === 0) paintCountdown(card);
    dots.forEach((dot, index) => {
      dot.classList.toggle("on", index === active);
      if (index === active) dot.setAttribute("aria-current", "true");
      else dot.removeAttribute("aria-current");
    });
  };
  let refreshFrame = 0;
  const refresh = () => {
    if (!slot.isConnected || refreshFrame) return;
    refreshFrame = requestAnimationFrame(() => {
      refreshFrame = 0;
      if (!slot.isConnected) return;
      paintCountdown(cards[0]);
      const next = signatures();
      let changed = false;
      for (const index of [1, 2]) {
        if (next[index] === observed[index]) continue;
        if (cards[index].contains(document.activeElement)) continue;
        cards[index] = slides[index](); observed[index] = next[index]; changed = true;
      }
      if (changed) draw(false);
    });
  };
  ["hello", "rates", "weather_home", "jobs", "bridge"].forEach((kind) => bus.on(kind, refresh));
  bus.on("home-layout", reserveSpace);
  requestAnimationFrame(reserveSpace);
  draw(false);
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver((entries) => {
      if (!root.isConnected) { observer.disconnect(); clearTimeout(rotateTimer); return; }
      root.classList.toggle("motion-paused", !entries.some((entry) => entry.isIntersecting));
    });
    observer.observe(root);
  }
  requestAnimationFrame(scheduleRotate);
  watchVisibleRates(root);
  watchHomeWeather(root);
  return root;
}

// Pre-cutover warning; dismissal lasts until the cutoff.
function updateNoticeBanner() {
  const slot = h("div", { class: "update-notice-slot" });
  const draw = () => {
    const data = cache.update_notice, cutoff = Number(data && data.cutoff);
    if (!data || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/.test(data.id || "") || !(cutoff > 0)) { fill(slot); return; }
    const before = now() < cutoff, current = data.current_instance === true;
    const dismissed = store.get("updateNotice.dismissed", null);
    if (dismissed && dismissed.id === data.id && Number(dismissed.cutoff) === cutoff && (current || before)) { fill(slot); return; }
    const body = t(current ? (before ? "update_notice_current" : "update_notice_current_after")
      : !before ? "update_notice_old_after" : data.available ? "update_notice_old" : "update_notice_old_future",
      { when: fmtTime(cutoff) });
    // Compact single row. It never goes through notice()/the bell: the
    // bell stays for unread results, this banner only lives on home.
    fill(slot, h("section", { class: "card update-notice", role: "status", "aria-label": t("update_notice_title") },
      h("span", { class: "update-notice-icon" }, icon(current ? "check" : "refresh")),
      h("span", { class: "grow update-notice-text" }, body),
      !current && data.available ? h("button", { class: "btn primary small update-notice-action", type: "button",
          onclick: () => confirmBox(t("reinstall_title"), t("reinstall_body"), t("reinstall_go")).then(yes => {
            if (yes) bridge.call("reinstall").then(() => toast(t("reinstall_sent"), "ok")).catch(e => toast(e.message, "bad"));
          }) }, t("update_notice_action")) : null,
      current || before ? h("button", { class: "icon-btn update-notice-dismiss", type: "button",
        "aria-label": t("close"), title: t("close"),
        onclick: () => { store.set("updateNotice.dismissed", { id: data.id, cutoff }); fill(slot); } }, icon("close")) : null));
  };
  bus.on("hello", draw); bus.on("update_notice", draw); draw();
  return slot;
}

VIEWS.home = {
  title: () => "Michiflin AI",
  render(main) {
    add(main,
      updateNoticeBanner(),
      homeCarousel(),
      h("button", { class: "card link-card home-community-compact", onclick: () => go("community") },
        icon("chatDots"), h("b", { class: "grow" }, t("community_title")), icon("next")),
      section(t("shortcuts"), tiles([], ["health", "rates", "news"])));
    refreshStaleHealthOnHome();
  },
};

// Changelog & Help views are lazy (installLazyView above).

// ---------------------------------------------------------------------------
// AI.
// ---------------------------------------------------------------------------
function modelInfo(key) {
  for (const provider of (cache.models && cache.models.providers) || []) {
    const model = provider.models.find((item) => item.key === key);
    if (model) return { provider, model };
  }
  return null;
}

function spaceTitle(space) {
  if (space === "agent" || space === "smart_agent") return t("agent");
  if (space === "auto") return t("auto");
  const info = modelInfo(space);
  return info ? info.model.title : space.split(":").pop();
}

function spaceCard(name, title, hint, onclick) {
  return h("button", { class: "card space-card", onclick }, h("span", { class: "space-icon", "data-tone": name }, icon(name)),
    h("span", { class: "grow" }, h("b", {}, title), h("small", {}, hint)), icon("next"));
}
function notifiedSpaceCard(name, title, hint, view, params = {}) {
  const marker = h("span", { class: "space-badge", hidden: true });
  const button = h("button", { class: "card space-card", onclick: () => openNotifiedView(view, params) },
    h("span", { class: "space-icon", "data-tone": name }, icon(name)), h("span", { class: "grow" }, h("b", {}, title), h("small", {}, hint)), marker, icon("next"));
  const draw = () => {
    const count = shortcutCount(view, params), total = count.unread;
    marker.hidden = true; marker.textContent = "";
    button.setAttribute("aria-label", total ? countLabel(title, count) : title);
  };
  bus.on("badges", draw); draw();
  return button;
}

function role(name) {
  return has("role_" + name) ? t("role_" + name) : name;
}

const REASONS = { auth: "reason_auth", model: "reason_model", quota: "reason_quota", busy: "reason_busy", connection: "reason_connection", response: "reason_response" };

// Broken for the day: rejected key or a model no longer offered for free.
function modelBroken(model, provider) {
  return (provider && provider.cooldown > now() && provider.reason === "auth") || (model.cooldown > now() && model.reason === "model");
}

function modelState(model, provider) {
  if (provider && provider.cooldown > now() && provider.reason === "auth") return h("span", { class: "chip bad" }, icon("alert"), t("reason_auth"));
  if (model.cooldown > now() && model.reason === "model") return h("span", { class: "chip bad" }, icon("alert"), t("reason_model"));
  if (model.cooldown > now()) {
    return h("span", { class: "chip warn" }, icon("clock"), REASONS[model.reason] ? t(REASONS[model.reason]) + " · " : "", until(model.cooldown, t("available")));
  }
  if (provider && provider.cooldown > now()) return h("span", { class: "chip warn" }, icon("clock"),
    REASONS[provider.reason] ? t(REASONS[provider.reason]) + " · " : "", until(provider.cooldown, t("available")));
  if (model.local_available === false) return h("span", { class: "chip warn" }, t("model_locally_paused"));
  if (provider && provider.personal) return h("span", { class: "chip warn" }, t("personal_model_badge"));
  if (model.remaining) return h("span", { class: "chip" }, t("limit_left", { n: model.remaining[0], m: model.remaining[1] }));
  return model.daily > 0 ? h("span", { class: "chip" }, t("uses_left", { n: Math.max(0, model.daily - model.used) })) : h("span", { class: "chip ok" }, t("svc_ok"));
}

async function pinProvider(key) {
  try {
    cache.settings = await bridge.call("settings", { pin: key });
    cache.models.pin = key;
    saveCache();
    bus.emit("models");
    toast(key ? t("pinned") : t("unpinned"), "ok");
  } catch (error) {
    if (!error.cancelled) toast(error.message, "bad");
  }
}

function modelCount(count) {
  return t(count === 1 ? "model_count_one" : "model_count", { n: count });
}

function modelCategory(model) {
  const roles = model.roles || [];
  for (const key of ["vision", "code", "reason", "long", "fast", "chat"]) if (roles.includes(key)) return key;
  return "chat";
}

// Count registered provider routes, not independent models or vendor balances.
// A shared provider quota is counted once; image limits are listed separately.
function modelOverviewData(data) {
  const result = { used: 0, left: 0, known: 0, active: 0, paused: 0, providers: [] };
  for (const provider of data.providers || []) {
    const models = provider.models || [];
    const used = Math.max(0, Number(provider.used) || 0);
    const limit = Math.max(0, Number(provider.daily) || 0);
    let left = null;
    if (limit) {
      if (provider.shared_limit || provider.personal) left = Math.max(0, limit - used);
      else left = models.reduce((sum, model) => sum + Math.max(0, (Number(model.daily) || 0) - (Number(model.used) || 0)), 0);
      result.left += left; result.known += 1;
    }
    result.used += used;
    for (const model of models) {
      const locallyBlocked = model.local_available === false || provider.cooldown > now() || model.cooldown > now()
        || (model.local_available === undefined && ((model.daily > 0 && model.used >= model.daily)
            || (provider.shared_limit && provider.daily > 0 && provider.used >= provider.daily)));
      if (locallyBlocked) result.paused += 1; else result.active += 1;
    }
    result.providers.push({ name: provider.name, used, limit, left });
  }
  return result;
}

function modelOverview() {
  const box = h("div", { class: "model-overview" });
  const segColors = ["#5eead4", "#38bdf8", "#a78bfa", "#34d399", "#fbbf24", "#f472b6", "#60a5fa", "#fb923c", "#2dd4bf", "#c084fc", "#4ade80", "#f87171"];
  const draw = () => {
    const data = cache.models;
    if (!data) return fill(box, h("p", { class: "muted small" }, t("models_none")));
    const stats = modelOverviewData(data);
    const stat = (label, value, tone) => h("div", { class: `overview-stat ${tone}` },
      h("strong", {}, value === null ? "—" : fmtNumber(value)),
      h("span", {}, t(label)));
    const provs = (data.providers || []).map((p, i) => {
      const limit = Math.max(0, Number(p.daily) || 0);
      const used = Math.max(0, Number(p.used) || 0);
      const count = (p.models || []).length;
      const pct = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0;
      return { name: p.name.replace(/^Google\s+/i, "").replace(/^GitHub\s+/i, "GH "), used, limit, count, pct, color: segColors[i % segColors.length] };
    });
    const totalWeight = provs.reduce((s, p) => s + (p.limit || p.count * 50 || 1), 0) || 1;
    const chartBar = provs.length ? h("div", { class: "overview-chart", "aria-label": t("stats_chart_label") },
      h("div", { class: "overview-bar-track" }, ...provs.map((p) => {
        const w = Math.max(3, ((p.limit || p.count * 50 || 1) / totalWeight) * 100);
        const seg = h("span", { class: "overview-bar-seg", style: `flex:${w.toFixed(2)} 0 0;background:${p.color}`,
          title: p.limit ? `${p.name}: ${fmtNumber(p.used)}/${fmtNumber(p.limit)} (${p.count})` : `${p.name}: ${fmtNumber(p.used)} (${p.count})` });
        if (p.pct > 0) seg.append(h("i", { class: "overview-bar-used", style: `width:${p.pct}%` }));
        return seg;
      })),
      h("div", { class: "overview-legend" }, ...provs.slice(0, 8).map((p) =>
        h("span", { class: "overview-leg-item" },
          h("i", { style: `background:${p.color}` }),
          h("span", {}, p.name),
          h("b", {}, p.limit ? fmtNumber(Math.max(0, p.limit - p.used)) : String(p.count)))),
        provs.length > 8 ? h("span", { class: "overview-leg-item more" }, `+${provs.length - 8}`) : null)) : null;
    fill(box,
      h("div", { class: "overview-head" },
        h("span", { class: "overview-icon" }, icon("ai")),
        h("div", { class: "grow" }, h("b", {}, t("stats_title")), h("small", {}, t("stats_hint_short"))),
        data.now ? h("small", { class: "overview-time" }, fmtTime(Number(data.now) > 1e11 ? data.now / 1000 : data.now)) : null),
      h("div", { class: "overview-grid" },
        stat("stats_used", stats.used, "used"),
        stat("stats_left", stats.known ? stats.left : null, "left"),
        stat("stats_active", stats.active, "active"),
        stat("stats_paused", stats.paused, "paused")),
      chartBar);
  };
  bus.on("models", draw); bus.on("quota", draw); draw();
  return box;
}

function modelSections(filterText = "") {
  const data = cache.models;
  if (!data) return [empty(t("models_none"), "ai")];
  const q = filterText.trim().toLowerCase();
  const out = [h("p", { class: "muted small" }, icon("clock"), t("quota_reset"), " ", until(data.reset, t("now")))];
  const renderChoice = (model, provider, showProvider = false) =>
    h("button", { class: "model-choice" + (modelBroken(model, provider) || model.local_available === false || provider.cooldown > now() ? " off" : ""), onclick: () => go("chat", { space: model.key }) },
      brandMark(brandOf(model, provider)),
      h("span", { class: "grow model-choice-meta" },
        h("b", {}, model.title),
        showProvider ? h("small", { class: "muted" }, provider.name) : null,
        h("span", { class: "roles" }, (model.roles || []).map((item) => h("span", { class: "tag" }, role(item))), model.manual ? h("span", { class: "tag" }, t("model_manual")) : null),
        modelState(model, provider)),
      icon("next"));
  if (q) {
    const hits = [];
    for (const provider of data.providers || []) {
      for (const model of provider.models || []) {
        const hay = `${model.title || ""} ${model.id || ""} ${provider.name || ""} ${(model.roles || []).map(role).join(" ")}`.toLowerCase();
        if (hay.includes(q)) hits.push(renderChoice(model, provider, true));
      }
    }
    out.push(hits.length ? h("div", { class: "card stack model-flat-hits" }, ...hits) : h("p", { class: "empty small" }, t("model_filter_empty")));
    return out;
  }
  for (const provider of data.providers || []) {
    const pinned = data.pin === provider.key;
    const groups = new Map();
    for (const model of provider.models || []) {
      const key = modelCategory(model);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(model);
    }
    const categories = [...groups.entries()].map(([name, models]) => h("details", { class: "model-category" },
      h("summary", {}, h("b", {}, role(name)), h("small", { class: "muted" }, modelCount(models.length)), icon("down", "caret")),
      h("div", { class: "model-cards" }, models.map((model) => renderChoice(model, provider)))));
    const quotaTag = provider.daily ? `${fmtNumber(provider.used || 0)}/${fmtNumber(provider.daily)}` : (provider.used ? fmtNumber(provider.used) : "");
    out.push(h("details", { class: "card provider-card" },
      h("summary", { class: "provider-head" }, brandMark(brandOf(null, provider), "sm"),
        h("span", { class: "grow provider-head-copy" }, h("b", {}, provider.name), h("small", { class: "muted" }, modelCount((provider.models || []).length))),
        quotaTag ? h("span", { class: "provider-quota-pill" }, quotaTag) : null,
        pinned ? icon("pin", "provider-pin-ic") : null,
        icon("down", "caret")),
      h("div", { class: "provider-body stack" },
        h("div", { class: "row between wrap" }, h("small", { class: "muted" }, provider.personal ?
          (provider.daily ? t("personal_attempts_limit", { n: provider.used, m: provider.daily }) : t("personal_attempts", { n: provider.used })) :
          provider.daily ? t("local_used_of", { n: provider.used, m: provider.daily }) : t("svc_ok")),
          provider.personal ? null : iconButton("pin", pinned ? t("unpin") : t("pin"), () => pinProvider(pinned ? "" : provider.key), pinned ? "on" : "")),
        provider.daily ? bar(provider.used, provider.daily) : null, categories)));
  }
  return out;
}

async function refreshModels(button) {
  button.classList.add("busy");
  try {
    cache.models = await bridge.call("models");
    saveCache();
    bus.emit("models");
  } catch (error) {
    if (!error.cancelled) toast(error.message, "bad");
  } finally {
    button.classList.remove("busy");
  }
}

VIEWS.ai = {
  title: () => t("tab_ai"),
  render(main) {
    const list = h("div", { class: "stack" });
    let filterText = "";
    const filterInput = h("input", {
      type: "search", class: "model-filter-input", placeholder: t("model_filter_placeholder"),
      "aria-label": t("model_filter_placeholder"),
      oninput: (e) => { filterText = e.target.value; draw(); },
    });
    const filterBox = h("div", { class: "model-filter" }, icon("search"), filterInput);
    const draw = () => {
      const hasProviders = !!((cache.models && cache.models.providers) || []).length;
      filterBox.hidden = !hasProviders;
      fill(list, ...modelSections(filterText));
    };
    bus.on("models", draw);
    draw();
    const refresh = iconButton("refresh", t("refresh"), () => refreshModels(refresh));
    if (store.get("models.stale", false)) refreshModels(refresh);
    add(main,
      h("div", { class: "stack" },
        notifiedSpaceCard("bolt", t("agent"), t("agent_unified_hint"), "chat", {
          space: prefs.agentMode === "smart_agent" ? "smart_agent" : "agent"
        }),
        (store.get("chat.auto", []) || []).length ? notifiedSpaceCard("clock", t("agent_legacy"), t("agent_legacy_hint"), "chat", { space: "auto" }) : null,
        notifiedSpaceCard("code", t("coder"), t("coder_hint"), "coder"),
        notifiedSpaceCard("image", t("tile_images"), t("images_hint"), "images"),
        spaceCard("shield", t("personal_title"), t("personal_short"), () => go("personal_ai")),
        quotaNote()),
      section(null, headRow(t("models"), refresh), modelOverview(), filterBox, list));
  },
};

// Personal API keys are encrypted in the app before any durable WebXDC update.
// Only the sealed envelope is given to bridge.request and its pending store.
function bytes64(buffer) {
  let binary = "";
  for (const byte of new Uint8Array(buffer)) binary += String.fromCharCode(byte);
  return btoa(binary);
}
function unbytes64(value) {
  const binary = atob(value);
  return Uint8Array.from(binary, (ch) => ch.charCodeAt(0));
}
async function sealPersonal(values, handshake) {
  if (!window.isSecureContext || !window.crypto || !crypto.subtle) throw new Error(t("personal_crypto"));
  if (!handshake || handshake.algorithm !== "RSA-OAEP-256+A256GCM") throw new Error(t("personal_crypto"));
  const publicKey = await crypto.subtle.importKey("spki", unbytes64(handshake.public_key),
    { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
  const aes = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt"]);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const payload = new TextEncoder().encode(JSON.stringify({ ...values, challenge: handshake.challenge }));
  const encrypted = await crypto.subtle.encrypt({ name: "AES-GCM", iv,
    additionalData: new TextEncoder().encode("michiflin-personal-ai-v1") }, aes, payload);
  const raw = await crypto.subtle.exportKey("raw", aes);
  const wrapped = await crypto.subtle.encrypt({ name: "RSA-OAEP" }, publicKey, raw);
  return { key: bytes64(wrapped), iv: bytes64(iv), data: bytes64(encrypted) };
}

async function reloadPersonalModels() {
  cache.models = await bridge.call("models");
  saveCache(); bus.emit("models");
}

VIEWS.personal_ai = {
  tab: "ai",
  title: () => t("personal_title"),
  render(main) {
    const holder = h("div", { class: "stack personal-providers" }, loading());
    const form = h("div", { class: "card stack" });
    const name = field({ placeholder: t("personal_name"), "aria-label": t("personal_name"), maxlength: 48 });
    const base = field({ type: "url", placeholder: "https://api.example.com/v1", "aria-label": t("personal_url"), maxlength: 1000 });
    const key = field({ type: "password", placeholder: t("personal_key"), "aria-label": t("personal_key"), maxlength: 1024, autocomplete: "new-password" });
    const daily = field({ type: "number", min: 0, max: 100000, value: "0", "aria-label": t("personal_daily") });
    let protocol = "auto";
    const kind = select(protocol, [["auto", t("personal_auto")], ["openai", "OpenAI-compatible"],
      ["gemini", "Gemini"], ["anthropic", "Anthropic"]], (value) => { protocol = value; });
    const addButton = h("button", { class: "btn primary", onclick: async () => {
      if (!base.value.trim() || !key.value) return toast(t("personal_required"), "bad");
      if (!window.isSecureContext || !window.crypto || !crypto.subtle) return toast(t("personal_crypto"), "bad");
      const confirmed = await confirmBox(t("personal_confirm_title"), t("personal_confirm_body"), t("confirm"));
      if (!confirmed) return;
      addButton.disabled = true;
      try {
        const handshake = await bridge.call("personal_ai", { do: "handshake" });
        const sealed = await sealPersonal({ name: name.value.trim(), base: base.value.trim(), key: key.value,
          kind: protocol, daily: Number(daily.value || 0) }, handshake);
        key.value = "";
        const response = await bridge.call("personal_ai", { do: "add", sealed });
        name.value = ""; base.value = "";
        draw(response.providers || []);
        await reloadPersonalModels();
        toast(response.discovery === "unsupported" ? t("personal_manual_hint") : t("personal_discovered"), "ok");
      } catch (error) { key.value = ""; if (!error.cancelled) toast(error.message, "bad"); }
      finally { addButton.disabled = false; }
    } }, icon("plus"), t("personal_add"));
    const presets = [
      ["custom", "Otro / OpenAI-compatible", "", "auto"], ["openai", "OpenAI", "https://api.openai.com/v1", "openai"],
      ["gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta", "gemini"],
      ["anthropic", "Anthropic", "https://api.anthropic.com/v1", "anthropic"],
      ["openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "openai"],
      ["groq", "Groq", "https://api.groq.com/openai/v1", "openai"],
      ["mistral", "Mistral", "https://api.mistral.ai/v1", "openai"],
      ["deepseek", "DeepSeek", "https://api.deepseek.com/v1", "openai"],
      ["xai", "xAI", "https://api.x.ai/v1", "openai"],
      ["together", "Together AI", "https://api.together.xyz/v1", "openai"],
      ["fireworks", "Fireworks AI", "https://api.fireworks.ai/inference/v1", "openai"],
      ["cerebras", "Cerebras", "https://api.cerebras.ai/v1", "openai"],
      ["sambanova", "SambaNova", "https://api.sambanova.ai/v1", "openai"]
    ];
    const advanced = h("details", { class: "personal-advanced", open: true },
      h("summary", {}, lang() === "en" ? "Endpoint, protocol and local limit" : "Dirección, protocolo y límite local", icon("down", "caret")),
      h("div", { class: "stack" }, h("label", {}, t("personal_name"), name),
        h("label", {}, t("personal_url"), base), h("label", {}, t("personal_protocol"), kind),
        h("label", {}, t("personal_daily"), daily)));
    const preset = select("custom", presets.map(item => [item[0], item[1]]), value => {
      const choice = presets.find(item => item[0] === value);
      name.value = value === "custom" ? "" : choice[1]; base.value = choice[2]; protocol = choice[3]; kind.value = protocol;
      advanced.open = value === "custom";
    });
    add(form, h("label", { class: "stack small" }, lang() === "en" ? "1 · Choose your provider" : "1 · Elige tu proveedor", preset),
      h("label", { class: "stack small" }, lang() === "en" ? "2 · Paste your private API key" : "2 · Pega tu clave API privada", key),
      advanced, h("p", { class: "muted small" }, lang() === "en" ?
        "Model discovery reads metadata, not paid test generations. Capabilities may need manual configuration. Provider prices and limits still apply." :
        "El descubrimiento lee metadatos, no genera contenido de prueba con cobro. Algunas capacidades requieren configuración manual. Siguen aplicando los precios y límites del proveedor."), addButton);

    const perform = async (args, button) => {
      if (button) button.disabled = true;
      try {
        const data = await bridge.call("personal_ai", args);
        draw(data.providers || []);
        await reloadPersonalModels();
        toast(t("done"), "ok");
      } catch (error) { if (!error.cancelled) toast(error.message, "bad"); }
      finally { if (button) button.disabled = false; }
    };
    const providerCard = (provider) => {
      const label = field({ value: provider.name || "", maxlength: 48 });
      const limit = field({ type: "number", min: 0, max: 100000, value: String(provider.daily || 0) });
      const details = h("div", { class: "stack" });
      let chosen = provider.models && provider.models.length ? provider.models[0].id : "";
      const drawModel = () => {
        const selected = (provider.models || []).find((model) => model.id === chosen);
        const custom = field({ placeholder: t("personal_model_id"), maxlength: 120, value: selected ? selected.id : "" });
        const chatMode = h("input", { type: "checkbox", checked: selected ? !!selected.chat : true });
        const vision = h("input", { type: "checkbox", checked: selected ? !!selected.vision : false });
        const picture = h("input", { type: "checkbox", checked: selected ? !!selected.image : false,
          disabled: provider.kind === "anthropic" });
        const saveModel = h("button", { class: "btn ghost", onclick: () => perform({ do: "configure", provider: provider.id,
          model: custom.value.trim(), chat: chatMode.checked, vision: vision.checked, image: picture.checked }, saveModel) },
        icon("check"), t("personal_save_model"));
        const options = [["", t("personal_new_model")], ...(provider.models || []).map((m) => [m.id, m.title || m.id])];
        const picker = select(chosen, options, (value) => { chosen = value; drawModel(); });
        fill(details, h("p", { class: "muted small" }, t("personal_capability_hint")), picker,
          h("label", { class: "stack small" }, t("personal_model_id"), custom),
          h("label", { class: "row" }, chatMode, t("personal_chat")),
          h("label", { class: "row" }, vision, t("personal_vision")),
          h("label", { class: "row" }, picture, t("personal_image")),
          selected ? h("small", { class: "muted" }, selected.source === "manual" ? t("personal_source_manual") :
            selected.source === "metadata" ? t("personal_source_metadata") : t("personal_source_inferred")) : null,
          saveModel);
      };
      drawModel();
      const save = h("button", { class: "btn ghost", onclick: () => perform({ do: "edit", provider: provider.id,
        name: label.value.trim(), daily: Number(limit.value || 0) }, save) }, icon("check"), t("personal_save"));
      const refresh = h("button", { class: "btn ghost", onclick: () => perform({ do: "refresh", provider: provider.id }, refresh) },
        icon("refresh"), t("personal_refresh"));
      const contributed = ["pending_review", "uploading"].includes(provider.donation_state);
      const donate = h("button", { class: "btn ghost", onclick: () => {
        const es = lang() !== "en";
        if (contributed) return (async () => {
          if (await confirmBox(es ? "Retirar aportación" : "Withdraw donation", es ?
            "Se eliminará la copia cifrada del repositorio privado. Tu proveedor personal se conserva. Para invalidar copias ya vistas, revoca o rota la clave también en el proveedor." :
            "The encrypted private-repository copy will be deleted. Your personal provider remains. Revoke or rotate the key at the provider to invalidate any previously viewed copy.", t("confirm")))
            await perform({ do: "revoke_donation", provider: provider.id }, donate);
        })();
        const consent = h("input", { type: "checkbox" });
        const limit = field({ type: "number", min: 1, max: 1000, value: "20" });
        const submit = h("button", { class: "btn primary", disabled: true, onclick: async () => {
          if (!consent.checked) return;
          const dailyLimit = Number(limit.value);
          if (!Number.isInteger(dailyLimit) || dailyLimit < 1 || dailyLimit > 1000) return;
          if (!await confirmBox(es ? "Confirmar donación voluntaria" : "Confirm voluntary donation", es ?
            "Autorizas compartir esta clave con el dueño del bot para su revisión. No es necesario donar para usar tu API personal." :
            "You authorize sharing this key with the bot owner for review. Donation is not required to use your personal API.", t("confirm"))) return;
          closeSheet();
          await perform({ do: "donate", provider: provider.id, consent: true, consent_version: "api-donation-v1", daily: dailyLimit }, donate);
        } }, es ? "Donar voluntariamente" : "Donate voluntarily");
        consent.addEventListener("change", () => { submit.disabled = !consent.checked; });
        openSheet(es ? "Aportar API al bot · opcional" : "Contribute API to bot · optional", [
          h("p", {}, es ? "La clave que ya guardaste se copiará cifrada a un repositorio comprobado como privado. El dueño del bot puede descifrarla. Nunca se publicará en código, registros ni grupos." :
            "Your already-saved key will be copied, encrypted, to a repository verified private. The bot owner can decrypt it. It will never be published in code, logs or groups."),
          h("p", { class: "note warn" }, es ? "Quedará pendiente de revisión, no activa automáticamente. Su uso futuro podría gastar tu saldo. El límite solicitado al bot no sustituye el presupuesto del proveedor. Crea una clave separada con tope de gasto y sin permisos administrativos." :
            "It stays pending review, not automatically active. Future use could spend your balance. The requested bot limit does not replace the provider budget. Create a separate key with a spending cap and no administrative permissions."),
          h("label", { class: "stack small" }, es ? "Límite diario solicitado para revisión" : "Requested daily limit for review", limit),
          h("label", { class: "row" }, consent, es ? "Soy titular, sus términos permiten compartirla y consiento voluntariamente este uso. Puedo retirar el aporte y revocar la clave en el proveedor." :
            "I own this key, its terms permit sharing, and I voluntarily consent. I can withdraw the donation and revoke the key at the provider."), submit]);
      } }, lang() === "en" ? (contributed ? "Withdraw donation" : "Contribute API · optional") : (contributed ? "Retirar aporte" : "Aportar API · opcional"));
      const remove = h("button", { class: "btn ghost danger-text", onclick: async () => {
        if (await confirmBox(t("personal_remove"), t("personal_remove_body"), t("delete")))
          await perform({ do: "remove", provider: provider.id }, remove);
      } }, icon("trash"), t("personal_remove"));
      return h("div", { class: "card stack" }, h("b", {}, provider.name), h("small", { class: "muted" }, provider.base, " · ", provider.kind),
        h("small", { class: "muted" }, provider.daily ? t("personal_attempts_limit", { n: provider.attempts, m: provider.daily }) :
          t("personal_attempts", { n: provider.attempts })),
        h("label", { class: "stack small" }, t("personal_name"), label),
        h("label", { class: "stack small" }, t("personal_daily"), limit),
        h("div", { class: "row wrap" }, save, refresh, donate, remove),
        h("details", { class: "personal-models" }, h("summary", {}, t("personal_models", { n: (provider.models || []).length })), details));
    };
    function draw(providers) {
      if (!holder.isConnected) return;
      fill(holder, ...(providers.length ? providers.map(providerCard) : [empty(t("personal_none"), "shield")]));
    }
    add(main, h("p", { class: "note warn" }, icon("shield"), h("span", { class: "grow" }, t("personal_security"))),
      h("p", { class: "muted small" }, t("personal_limits")), section(t("personal_add"), form),
      section(t("personal_yours"), holder));
    bridge.call("personal_ai", { do: "status" }).then((data) => draw(data.providers || []))
      .catch((error) => { if (holder.isConnected && !error.cancelled) fill(holder, failure(error.message, () => go("personal_ai"))); });
  },
};

function messages(space, settled = true) {
  const list = store.get("chat." + space, []);
  const pending = bridge.pending();
  for (const item of list) {
    if (settled && item.pending && !pending[item.rid]) {
      item.pending = false;
      item.error = t("no_answer");
    }
  }
  return list;
}

function saveMessages(space, list) {
  // Critical caller: never lose the newest messages silently. Trim older
  // history progressively until the record fits the storage budget/quota;
  // store.set already toasts if even the smallest slice cannot be saved.
  let keep = list.slice(-80);
  while (keep.length > 5 && JSON.stringify(keep).length > 400000) keep = keep.slice(Math.ceil(keep.length / 2));
  let saved = store.set("chat." + space, keep, true);
  while (!saved && keep.length > 5) {
    keep = keep.slice(Math.ceil(keep.length / 2));
    saved = store.set("chat." + space, keep, true);
  }
  if (!saved) toast(t("storage_full"), "bad");
  bus.emit("chat:" + space);
  return saved;
}

const attachments = new Map(); // message time -> attachment, kept in memory for retries only

function ask(space, text, file = null, options = {}) {
  const list = messages(space);
  // Stay within the 128 KB WebXDC update limit, especially with a large attachment.
  const history = [];
  {
    const prior = list.filter((item) => !item.pending && !item.error && (item.text || item.file)).slice(-12);
    const overhead = new Blob([JSON.stringify({ space, text, file })]).size + 4000;
    let budget = Math.min(30000, Math.max(0, 124000 - overhead));
    for (const item of prior.reverse()) {
      const content = (item.file ? `${item.text}\n[${item.file.name}]`.trim() : item.text).slice(0, 6000);
      const turn = [item.role, content];
      const size = new Blob([JSON.stringify(turn)]).size;
      if (size > budget) break;
      history.unshift(turn);
      budget -= size;
    }
  }
  const args = { space, text, history };
  if (space === "smart_agent" && prefs.agentModel && !options.automaticModel) args.agent_model = prefs.agentModel;
  if (file) args.file = { name: file.name, mime: file.mime, b64: file.b64 };
  const { id } = bridge.request("ask", args, { space });
  if (!id) return false;
  const ts = now();
  if (file) attachments.set(ts, file);
  list.push({ role: "user", text, ts, file: file ? { name: file.name, size: file.size, kind: file.kind } : null },
    { role: "assistant", text: "", ts, rid: id, pending: true });
  saveMessages(space, list);
  return true;
}

const ATTACH_MAX = 88000; // base64 grows it to ~117 KB; one webxdc update holds 128 KB
const DOC_FILE = /\.(txt|md|rst|csv|tsv|json|xml|ya?ml|html?|log|srt|vtt|ini|toml|sql|sh|py|js|ts|css|c|cc|cpp|h|java|kt|go|rs|rb|php|docx|xlsx|pptx|odt|ods|odp|epub|rtf|pdf)$/i;
const AUDIO_TYPES = { mp3: "audio/mpeg", m4a: "audio/mp4", aac: "audio/aac", ogg: "audio/ogg", opus: "audio/ogg", wav: "audio/wav", flac: "audio/flac" };

function spaceAccepts(space) {
  if (space === "agent") return [];
  if (space === "auto" || space === "smart_agent") {
    const info = space === "smart_agent" && prefs.agentModel ? modelInfo(prefs.agentModel) : null;
    return info && info.model.accepts ? info.model.accepts : ["document", "image"];
  }
  const info = modelInfo(space);
  return info && info.model.accepts ? info.model.accepts : ["document", "image", "pdf", "audio"]; // unknown yet: the bot decides
}

async function shrinkImage(file, limit) {
  const url = URL.createObjectURL(file);
  try {
    const picture = await new Promise((resolve, reject) => {
      const element = new Image();
      element.onload = () => resolve(element);
      element.onerror = () => reject(new Error("image"));
      element.src = url;
    });
    let side = 1280;
    let quality = 0.82;
    for (let attempt = 0; attempt < 12; attempt += 1) {
      const scale = Math.min(1, side / Math.max(picture.naturalWidth, picture.naturalHeight));
      const canvas = h("canvas", { width: Math.max(1, Math.round(picture.naturalWidth * scale)), height: Math.max(1, Math.round(picture.naturalHeight * scale)) });
      canvas.getContext("2d").drawImage(picture, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
      if (blob && blob.size <= limit) return blob;
      if (quality > 0.5) quality -= 0.12;
      else side = Math.round(side * 0.75);
    }
    throw new Error("size");
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function prepareAttachment(file, accepts) {
  const extension = extOf(file.name);
  const type = file.type || AUDIO_TYPES[extension] || (extension === "pdf" ? "application/pdf" : "");
  if (type.startsWith("image/")) {
    if (!accepts.includes("image")) throw new Error(t("attach_no_image"));
    const blob = await shrinkImage(file, ATTACH_MAX - 2000);
    return { name: file.name.replace(/\.[^.]+$/, "") + ".jpg", mime: "image/jpeg", size: blob.size, kind: "image", b64: await blobToBase64(blob) };
  }
  const audio = type.startsWith("audio/");
  if (audio && !accepts.includes("audio")) throw new Error(t("attach_no_audio"));
  if (!audio && !DOC_FILE.test(file.name) && !type.startsWith("text/")) throw new Error(t("attach_type"));
  if (file.size > ATTACH_MAX) throw new Error(t("attach_big", { size: fmtSize(ATTACH_MAX) }));
  return { name: file.name, mime: type || "application/octet-stream", size: file.size, kind: audio ? "audio" : "document", b64: await blobToBase64(file) };
}

function attachmentLine(file) {
  return h("div", { class: "attach-line" }, icon(file.kind === "image" ? "image" : file.kind === "audio" ? "audio" : "file"),
    h("span", { class: "clamp1" }, file.name), h("small", { class: "muted" }, fmtSize(file.size)));
}

bridge.handlers.ask = (data, error, ctx, rid, received = true) => {
  const list = messages(ctx.space, false);
  const item = list.find((entry) => entry.rid === rid);
  if (!item) return;
  Object.assign(item, { pending: false, ts: now() });
  if (error) {
    item.error = error;
  } else {
    Object.assign(item, { text: data.text, actions: data.actions || [], sig: data.sig || "", files: (data.files || []).length });
    if (data.models) {
      cache.models = data.models;
      saveCache();
      bus.emit("models");
    }
    if (data.jobs) setJobs(data.jobs);
  }
  saveMessages(ctx.space, list);
  const target = { view: "chat", params: { space: ctx.space } };
  resultNotice(t("notice_answer", { name: spaceTitle(ctx.space) }), error ? "bad" : "ok", { category: "ai", target, messageId: rid }, received);
};

function spaceMeta(space) {
  if (space === "agent") return [h("span", { class: "chip ok" }, icon("bolt"), t("no_quota")), h("span", { class: "chip subtle" }, t("agent_meta"))];
  if (space === "smart_agent") return [h("span", { class: "chip" }, icon("ai"), t("smart_agent_meta")), quotaChip("ask")];
  if (space === "auto") return [h("span", { class: "chip" }, icon("ai"), t("auto_meta")), quotaChip("ask")];
  const info = modelInfo(space);
  if (!info) return [h("span", { class: "chip warn" }, t("model_unknown"))];
  const { model, provider } = info;
  const chips = [provider.personal || !model.daily ? null : h("span", { class: "chip" }, t("uses_left_of", { n: Math.max(0, model.daily - model.used), m: model.daily })), modelState(model, provider), quotaChip("ask")];
  if (provider.cooldown > now() && provider.reason !== "auth") {
    chips.push(h("span", { class: "chip warn" }, provider.name, " · ", REASONS[provider.reason] ? t(REASONS[provider.reason]) + " · " : "", until(provider.cooldown, t("available"))));
  }
  chips.push(h("span", { class: "chip subtle" }, icon("clock"), t("quota_reset"), " ", until(cache.models.reset, t("now"))));
  return chips;
}

function bubble(space, item, list) {
  if (item.role === "user") return h("div", { class: "bubble me" }, item.file ? attachmentLine(item.file) : null,
    item.text ? h("div", { class: "bubble-text" }, item.text) : null,
    item.text ? h("div", { class: "bubble-foot" }, iconButton("copy", t("copy"), () => copyText(item.text), "tiny")) : null);
  if (item.pending) {
    return h("div", { class: "bubble bot pending" }, h("span", { class: "dots" }, h("i"), h("i"), h("i")),
      h("small", { class: "muted" }, t("thinking"), " ", since(item.ts)),
      h("button", { class: "link small", onclick: () => { bridge.forget(item.rid); saveMessages(space, list.filter((entry) => entry !== item)); } }, t("cancel")));
  }
  if (item.error) {
    const index = list.indexOf(item);
    const question = list.slice(0, index).reverse().find((entry) => entry.role === "user");
    const retryFile = () => {
      const file = attachments.get(question.ts) || null;
      if (question.file && !file) { toast(t("retry_attachment_missing"), "bad"); return undefined; }
      return file;
    };
    const retry = () => {
      const file = retryFile();
      if (file === undefined) return;
      saveMessages(space, list.filter((entry) => entry !== item && entry !== question));
      if (item.imageRequest) createChatImage(space, question.text);
      else ask(space, question.text, file);
    };
    const automatic = () => {
      const file = retryFile();
      if (file === undefined) return;
      if (ask("smart_agent", question.text, file, { automaticModel: true })) go("chat", { space: "smart_agent" });
    };
    return h("div", { class: "bubble bot error" }, icon("alert"), h("span", { class: "grow" }, item.error),
      question ? h("div", { class: "error-actions" },
        h("button", { class: "btn small ghost", onclick: retry }, icon("refresh"), t("retry")),
        space !== "auto" && space !== "agent" ? h("button", { class: "btn small ghost", onclick: automatic }, icon("ai"), t("use_auto")) : null) : null);
  }
  const picture = item.imageId ? h("p", { class: "muted small" }, t("images_chat_only")) : null;
  return h("div", { class: "bubble bot" }, picture,
    replyBody({ text: item.text, actions: item.actions, files: item.files ? new Array(item.files) : [] }),
    h("div", { class: "bubble-foot" }, item.sig ? h("small", { class: "muted" }, item.sig) : h("small", { class: "muted" }, fmtTime(item.ts)),
      iconButton("copy", t("copy"), () => copyText(item.text), "tiny")));
}

function chatIntro(space, send) {
  const info = modelInfo(space);
  const brand = info ? brandOf(info.model, info.provider) : "";
  return h("div", { class: "intro" }, brand ? brandMark(brand, "big") : icon(space === "agent" ? "bolt" : "ai", "big"),
    h("p", {}, t(space === "agent" ? "intro_agent" : space === "smart_agent" ? "smart_agent_intro" : "intro_ai")));
}

VIEWS.chat = {
  tab: "ai",
  title: (params) => spaceTitle(params.space),
  render(main, { space }) {
    main.classList.add("chat-view");
    const meta = h("div", { class: "chips chat-meta" });
    const list = h("div", { class: "messages" });
    const area = autosize(h("textarea", { class: "input", rows: 1, maxlength: "6000", placeholder: t("ask_placeholder"), "aria-label": t("ask_placeholder"), enterkeyhint: "send" }));
    const tray = h("div", { class: "attach-tray" });
    let attached = null;
    const drawTray = () => fill(tray, attached ? h("div", { class: "attach-chip" }, attachmentLine(attached),
      iconButton("close", t("remove"), () => { attached = null; drawTray(); }, "tiny")) : null);
    const attach = async () => {
      const [file] = await pickFiles(false);
      if (!file) return;
      try {
        attached = await prepareAttachment(file, spaceAccepts(space));
        drawTray();
      } catch (error) {
        toast(error.message === "size" || error.message === "image" ? t("attach_image_fail") : error.message, "bad");
      }
    };
    const submit = (text) => {
      const value = (text || area.value).trim();
      if (!value && !attached) return;
      if (!ask(space, value, attached)) return;
      area.value = "";
      area.dispatchEvent(new Event("input"));
      attached = null;
      drawTray();
      // An explicit send follows the new message; incoming replies do not
      // pull someone away from older messages they are reading.
      requestAnimationFrame(() => { if (list.isConnected) main.scrollTop = main.scrollHeight; });
    };
    area.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !TOUCH) {
        event.preventDefault();
        submit();
      }
    });
    const drawMeta = () => fill(meta, ...spaceMeta(space), iconButton("trash", t("clear_chat"), async () => {
      if (await confirmBox(t("clear_chat"), t("clear_chat_q"), t("clear"))) saveMessages(space, []);
    }, "tiny"));
    let firstDraw = true;
    const drawList = () => {
      // Rebuilding the bubbles must not drop keyboard focus to <body>:
      // remember which focusable control of which message had it.
      const active = document.activeElement;
      const activeBubble = active && list.contains(active) ? active.closest("[data-message-id]") : null;
      const activeIndex = activeBubble
        ? [...activeBubble.querySelectorAll("button, a[href], input, textarea, select, [tabindex]")].indexOf(active) : -1;
      const follow = firstDraw || main.scrollHeight - main.scrollTop - main.clientHeight < 140;
      firstDraw = false;
      const items = messages(space);
      const ids = new Set(items.map((item) => item.rid));
      const missing = store.get("notices", []).filter((item) => item.unread && item.messageId && !ids.has(item.messageId) &&
        item.target && item.target.view === "chat" && (item.target.params || {}).space === space);
      fill(list, ...(items.length ? items.map((item) => {
        const node = bubble(space, item, items);
        if (item.rid) node.dataset.messageId = item.rid;
        return node;
      }) : [chatIntro(space, submit)]),
        ...missing.map((item) => h("p", { class: "note warn", role: "status", "data-notice-id": item.id }, item.text, " · ", t("notification_expired"))));
      if (activeBubble && activeIndex >= 0) {
        const restored = [...list.querySelectorAll("[data-message-id]")]
          .find((node) => node.dataset.messageId === activeBubble.dataset.messageId);
        const target = restored
          && [...restored.querySelectorAll("button, a[href], input, textarea, select, [tabindex]")][activeIndex];
        if (target) target.focus({ preventScroll: true });
      }
      // Follow new content only if already near the end, or on first opening.
      // The guard prevents a delayed frame from scrolling a different view.
      if (follow && (items.length || missing.length)) requestAnimationFrame(() => { if (list.isConnected) main.scrollTop = main.scrollHeight; });
    };
    bus.on("models", drawMeta);
    bus.on("quota", drawMeta);
    bus.on("chat:" + space, drawList);
    const agentPicker = h("div", { class: "stack" });
    let agentFilter = "";
    const drawAgentPicker = () => {
      if (space !== "smart_agent") return;
      const providerList = (cache.models && cache.models.providers) || [];
      const selected = modelInfo(prefs.agentModel || "");
      const selectedTitle = selected ? `${selected.model.title} · ${selected.provider.name}` : (prefs.agentModel ? t("coder_model_unavailable") : t("model_select_auto"));
      const pick = (value) => { prefs.agentModel = value; agentFilter = ""; savePrefs(); drawAgentPicker(); };
      const resultsBox = h("div", { class: "stack" });
      const drawResults = () => {
        const q = agentFilter.trim().toLowerCase();
        if (q) {
          const hits = [];
          for (const provider of providerList) {
            const options = (provider.models || []).filter((model) => (model.roles || []).includes("chat") && !modelBroken(model, provider));
            for (const model of options) {
              const hay = `${model.title || ""} ${model.id || ""} ${provider.name || ""} ${(model.roles || []).map(role).join(" ")}`.toLowerCase();
              if (hay.includes(q)) {
                hits.push(h("button", { class: "model-choice", "aria-pressed": String(prefs.agentModel === model.key), onclick: () => pick(model.key) },
                  brandMark(brandOf(model, provider)),
                  h("span", { class: "grow" }, h("b", {}, model.title), h("small", { class: "muted" }, provider.name)),
                  prefs.agentModel === model.key ? icon("check") : null));
              }
            }
          }
          fill(resultsBox, ...(hits.length ? hits : [h("p", { class: "empty small" }, t("model_filter_empty"))]));
          return;
        }
        const providers = providerList.map((provider) => {
          const options = (provider.models || []).filter((model) => (model.roles || []).includes("chat") && !modelBroken(model, provider));
          if (!options.length) return null;
          const groups = new Map();
          for (const model of options) {
            const category = modelCategory(model);
            if (!groups.has(category)) groups.set(category, []);
            groups.get(category).push(model);
          }
          return h("details", { class: "agent-provider" },
            h("summary", {}, brandMark(brandOf(null, provider)), h("b", { class: "grow" }, provider.name), h("small", { class: "muted" }, modelCount(options.length)), icon("down", "caret")),
            [...groups.entries()].map(([category, models]) => h("details", { class: "model-category" },
              h("summary", {}, h("span", { class: "grow" }, role(category)), h("small", { class: "muted" }, modelCount(models.length)), icon("down", "caret")),
              models.map((model) => h("button", { class: "model-choice", "aria-pressed": String(prefs.agentModel === model.key), onclick: () => pick(model.key) },
                brandMark(brandOf(model, provider)), h("span", { class: "grow" }, model.title), prefs.agentModel === model.key ? icon("check") : null)))));
        });
        fill(resultsBox, ...providers);
      };
      drawResults();
      const filterRow = providerList.length ? h("div", { class: "model-filter compact" }, icon("search"),
        h("input", { type: "search", class: "model-filter-input", value: agentFilter, placeholder: t("model_filter_placeholder"),
          "aria-label": t("model_filter_placeholder"), oninput: (e) => { agentFilter = e.target.value; drawResults(); } })) : null;
      fill(agentPicker, h("details", { class: "agent-picker" },
        h("summary", {}, icon("ai"), h("span", { class: "grow" }, h("b", {}, t("agent_model_select")), h("small", { class: "muted" }, selectedTitle)), icon("down", "caret")),
        h("div", { class: "picker-body stack" },
          filterRow,
          h("button", { class: "model-choice", "aria-pressed": String(!prefs.agentModel), onclick: () => pick("") },
            icon("swap"), h("span", { class: "grow" }, h("b", {}, t("model_select_auto")), h("small", { class: "muted" }, t("agent_model_auto_hint"))),
            !prefs.agentModel ? icon("check") : null), resultsBox)),
        prefs.agentModel && prefs.agentModel.startsWith("personal-") ? contextHelp(t("agent_personal_cost")) : null);
    };
    bus.on("models", drawAgentPicker); drawAgentPicker();
    const isAgent = space === "agent" || space === "smart_agent";
    const mode = isAgent ? h("div", { class: "stack agent-mode" },
      h("small", { class: "muted" }, t("agent_mode")),
      segmented(space, [["agent", t("agent_mode_free")], ["smart_agent", t("agent_mode_ai")]], (value) => {
        if (value === space) return;
        prefs.agentMode = value;
        savePrefs();
        swap("chat", { space: value });
      })) : null;
    // The compact mode bar remains visible while scrolling; the potentially
    // tall model selector and help scroll normally, so they cannot cover chat.
    const modeOptions = isAgent && space === "smart_agent" ? h("div", { class: "stack agent-options" }, agentPicker) : null;
    const imageAction = space !== "agent" ? h("button", {
      class: "chip action chat-image-action", title: t("chat_image_note"), onclick: () => {
        const prompt = area.value.trim();
        if (!prompt) { toast(t("chat_image_empty")); return; }
        if (attached) { toast(t("chat_image_no_attach"), "bad"); return; }
        if (createChatImage(space, prompt)) { area.value = ""; area.dispatchEvent(new Event("input")); }
      },
    }, icon("image"), t("chat_image_button")) : null;
    add(main, mode, modeOptions, meta, list, h("div", { class: "composer-wrap" }, tray, imageAction, h("div", { class: "composer" },
      space !== "agent" ? iconButton("clip", t("attach_hint"), attach, "attach-btn") : null,
      area, h("button", { class: "btn primary round", "aria-label": t("send"), onclick: () => submit() }, icon("send")))));
    drawMeta();
    drawList();
  },
};

// ---------------------------------------------------------------------------
// AI images: requests and delivery receipts only; generated files go to DeltaChat.
// ---------------------------------------------------------------------------
const imageFailureMemory = [];
function imageFailures() {
  const saved = store.get("img.errors", []);
  const combined = [...imageFailureMemory, ...(Array.isArray(saved) ? saved : [])];
  const seen = new Set();
  return combined.filter((item) => item && item.id && !seen.has(item.id) && seen.add(item.id)).slice(0, 30);
}
function rememberImageFailure(id, prompt, error) {
  imageFailureMemory.unshift({ id, prompt: plain(prompt || "").slice(0, 2000), error: plain(String(error)).slice(0, 5000), ts: now() });
  imageFailureMemory.splice(30);
  store.set("img.errors", imageFailures());
}
function forgetImageFailure(id) {
  const remaining = imageFailures().filter((item) => item.id !== id);
  imageFailureMemory.splice(0, imageFailureMemory.length, ...remaining);
  store.set("img.errors", remaining);
  bus.emit("images");
}

function imageSourceLabel(key) {
  const found = ((cache.models && cache.models.images) || []).find((source) => source.key === key);
  return found ? found.label : t("img_auto");
}

function imageModelMark(source) {
  const text = `${source.key || ""} ${source.label || ""}`.toLowerCase();
  const name = /flux/.test(text) ? "flux" : /z.?image/.test(text) ? "zimage" :
    /leonardo|lucid|phoenix/.test(text) ? "leonardo" : /sdxl|diffusion|dreamshaper|juggernaut|albedo/.test(text) ? "stability" : "";
  const family = imageFamily(source);
  if (!Object.prototype.hasOwnProperty.call(BRANDS, name))
    return h("span", { class: "brand brand-label", title: source.label || family }, family);
  const mark = brandMark(name);
  mark.title = family;
  return mark;
}

function imageFamily(source) {
  if (source.personal) return t("img_family_personal");
  const name = `${source.key || ""} ${source.label || ""}`.toLowerCase();
  if (/flux/.test(name)) return "FLUX";
  if (/sdxl|stable.diffusion|dreamshaper|juggernaut|albedo/.test(name)) return "Stable Diffusion";
  if (/z.?image/.test(name)) return "Z-Image";
  if (/leonardo|lucid|phoenix/.test(name)) return "Leonardo AI";
  return t("img_family_other");
}

function createImage(prompt, model = prefs.imageModel || "") {
  const { id } = bridge.request("image", { prompt, model }, { prompt });
  if (!id) return false;
  const list = store.get("img.pending", []);
  list.unshift({ rid: id, prompt, model, ts: now() });
  store.set("img.pending", list);
  bus.emit("images");
  return true;
}

function createChatImage(space, prompt) {
  const model = prefs.imageModel || "";
  const { id } = bridge.request("image", { prompt, model }, { prompt, space, chatImage: true });
  if (!id) return false;
  const ts = now();
  const list = messages(space);
  list.push({ role: "user", text: prompt, ts }, { role: "assistant", text: "", ts, rid: id, pending: true, imageRequest: true });
  saveMessages(space, list);
  const pending = store.get("img.pending", []);
  pending.unshift({ rid: id, prompt, model, ts });
  store.set("img.pending", pending);
  bus.emit("images");
  return true;
}

bridge.handlers.image = async (data, error, ctx, rid, received = true) => {
  const pending = store.get("img.pending", []);
  const request = pending.find((item) => item.rid === rid);
  store.set("img.pending", pending.filter((item) => item.rid !== rid));
  if (!error && data.sent !== true) error = t("image_delivery_unconfirmed");
  const chatImage = !!(ctx && ctx.chatImage && ctx.space);
  if (chatImage) {
    const list = messages(ctx.space, false);
    const item = list.find((entry) => entry.rid === rid);
    if (item) {
      item.pending = false;
      item.ts = now();
      if (error) item.error = error;
      else {
        delete item.imageId;
        Object.assign(item, { text: t("image_sent_chat"), sig: data.source });
      }
      saveMessages(ctx.space, list);
    }
  }
  if (chatImage) {
    const target = { view: "chat", params: { space: ctx.space } };
    resultNotice(t("notification_image_chat"), error ? "bad" : "ok", { category: "ai", target, messageId: rid }, received);
  }
  if (error) {
    if (!chatImage) {
      rememberImageFailure(rid, (ctx && ctx.prompt) || (request && request.prompt) || "", error);
      resultNotice(t("image_failed", { error }), "bad", { category: "ai", target: { view: "images", params: {} }, imageId: rid }, received);
    }
  } else {
    if (data.models) {
      cache.models = data.models;
      saveCache();
      bus.emit("models");
    }
    store.set("img.delivery", { id: rid, source: data.source || "", ts: now() });
    if (!chatImage) resultNotice(t("image_sent_chat"), "ok", { category: "ai", target: { view: "images", params: {} }, imageId: rid }, received);
  }
  bus.emit("images");
};

VIEWS.images = {
  tab: "ai",
  title: () => t("tile_images"),
  render(main) {
    const area = autosize(h("textarea", { class: "input", rows: 2, placeholder: t("images_placeholder"), "aria-label": t("images_placeholder") }));
    const quotas = h("div", { class: "chips" });
    const waiting = h("div", { class: "stack" });
    const failures = h("div", { class: "stack" });
    const delivered = h("div", { class: "stack" });
    let imgFilter = "";
    const drawQuotas = () => {
      const list = (cache.models && cache.models.images) || [];
      if (prefs.imageModel && !list.some((source) => source.key === prefs.imageModel)) prefs.imageModel = "";
      const selected = $("#image-model-selection"), identity = $("#image-model-identity");
      if (selected) selected.textContent = t("choose_image_model", { name: imageSourceLabel(prefs.imageModel || "") });
      if (identity) fill(identity, prefs.imageModel ? imageModelMark(list.find(source => source.key === prefs.imageModel) || {}) : icon("swap"));
      const pick = (key) => { prefs.imageModel = key; imgFilter = ""; savePrefs(); drawQuotas();
        const picker = $(".image-model-picker"); if (picker) picker.open = false;
        if (key.startsWith("horde:")) toast(t("img_horde_slow")); };
      const providerNames = { cf: "Cloudflare", hf: "Hugging Face", ovh: "OVHcloud", horde: "AI Horde", pollinations: "Pollinations" };
      const renderImageChoice = (source, providerLabel = "") => {
        const resting = source.cooldown > now();
        const sub = resting ? t("img_resting", { time: fmtTime(source.cooldown) }) :
          (source.personal ? t("personal_model_badge") : source.daily ? t("local_used_of", { n: source.used, m: source.daily }) : t("svc_ok"));
        return h("button", { class: "model-choice", "aria-pressed": String(prefs.imageModel === source.key),
          onclick: () => (resting ? toast(t("img_resting", { time: fmtTime(source.cooldown) }), "bad") : pick(source.key)) },
          imageModelMark(source), h("span", { class: "grow" }, h("b", {}, source.label),
            h("small", { class: "muted" }, providerLabel ? `${providerLabel} · ${sub}` : sub)),
          prefs.imageModel === source.key ? icon("check") : null);
      };
      const resultsBox = h("div", { class: "stack wide image-provider-list" });
      const drawResults = () => {
        const q = imgFilter.trim().toLowerCase();
        if (q) {
          const hits = list.filter((source) => {
            const prov = source.key.split(":")[0];
            const pname = providerNames[prov] || prov;
            return `${source.label || ""} ${pname} ${imageFamily(source)}`.toLowerCase().includes(q);
          }).map((source) => {
            const prov = source.key.split(":")[0];
            return renderImageChoice(source, providerNames[prov] || prov.toUpperCase());
          });
          fill(resultsBox, ...(hits.length ? hits : [h("p", { class: "empty small" }, t("model_filter_empty"))]));
          return;
        }
        const groups = new Map();
        for (const source of list) {
          const provider = source.key.split(":")[0];
          if (!groups.has(provider)) groups.set(provider, []);
          groups.get(provider).push(source);
        }
        fill(resultsBox, ...[...groups.entries()].map(([provider, sources]) => {
          const families = new Map();
          for (const source of sources) {
            const family = imageFamily(source);
            if (!families.has(family)) families.set(family, []);
            families.get(family).push(source);
          }
          const providerName = providerNames[provider] || (sources[0].personal ? String(sources[0].label || "").split(" · ")[0] : provider.toUpperCase());
          return h("details", { class: "image-provider wide" },
            h("summary", {}, brandMark(({ cf: "cloudflare", hf: "huggingface", ovh: "ovh", horde: "aihorde", pollinations: "pollinations" })[provider] || ""), h("b", { class: "grow" }, providerName), h("small", { class: "muted" }, modelCount(sources.length)), icon("down", "caret")),
            h("div", { class: "provider-body stack" }, [...families.entries()].map(([family, options]) =>
              h("details", { class: "image-family" },
                h("summary", {}, h("b", { class: "grow" }, family), h("small", { class: "muted" }, modelCount(options.length)), icon("down", "caret")),
                h("div", { class: "model-cards" }, options.map((source) => renderImageChoice(source)))))));
        }));
      };
      drawResults();
      const filterRow = list.length ? h("div", { class: "model-filter compact wide" }, icon("search"),
        h("input", { type: "search", class: "model-filter-input", value: imgFilter, placeholder: t("model_filter_placeholder"),
          "aria-label": t("model_filter_placeholder"), oninput: (e) => { imgFilter = e.target.value; drawResults(); } })) : null;
      fill(quotas, quotaChip("image"),
        filterRow,
        h("button", { class: "model-choice wide", "aria-pressed": String(!prefs.imageModel), onclick: () => pick("") }, icon("swap"),
          h("span", { class: "grow" }, t("img_auto")), !prefs.imageModel ? icon("check") : null),
        resultsBox,
        ...(() => { const spent = list.find((source) => source.key.startsWith("cf:") && source.reason === "quota" && source.cooldown > now());
          return spent ? [contextHelp(t("img_cf_spent", { time: fmtTime(spent.cooldown) }))] : []; })());
    };
    const draw = () => {
      imagesReadyToAcknowledge = false;
      const pending = bridge.pending();
      const list = store.get("img.pending", []).filter((item) => pending[item.rid]);
      store.set("img.pending", list);
      fill(waiting, ...list.map((item) => h("div", { class: "card row" }, h("i", { class: "spinner" }),
        h("span", { class: "grow" }, h("span", { class: "clamp" }, item.prompt), h("small", { class: "muted" }, imageSourceLabel(item.model || ""))), since(item.ts))));
      fill(failures, ...imageFailures().map((item) => h("article", { class: "card stack image-failure", role: "status", "data-image-id": item.id },
        h("div", { class: "row" }, icon("alert"), h("p", { class: "grow" }, t("image_failed", { error: item.error })),
          iconButton("close", t("close"), () => forgetImageFailure(item.id))),
        item.prompt ? h("small", { class: "muted" }, item.prompt) : null)));
      const receipt = store.get("img.delivery", null);
      fill(delivered, ...(receipt ? [h("p", { class: "note", role: "status", "data-image-id": receipt.id },
        icon("check"), t("image_sent_chat"))] : []));
      const available = new Set([...imageFailures().map(item => item.id), ...(receipt ? [receipt.id] : [])]);
      const missing = store.get("notices", []).filter((item) => item.unread && item.target && item.target.view === "images" && (item.imageId || item.resultId) && !available.has(item.imageId || item.resultId));
      for (const item of missing) add(failures, h("p", { class: "note", role: "status", "data-notice-id": item.id }, item.text, " · ", t("images_chat_only")));
      imagesReadyToAcknowledge = true;
      markVisibleNoticesRead();
    };
    bus.on("images", draw);
    bus.on("models", drawQuotas);
    bus.on("quota", drawQuotas);
    const picker = h("details", { class: "image-model-picker card" },
      h("summary", {}, h("span", { id: "image-model-identity" }, icon("swap")), h("b", { class: "grow", id: "image-model-selection" }, t("choose_image_model", { name: imageSourceLabel(prefs.imageModel || "") })), icon("down", "caret")), quotas);
    add(main,
      card(area, h("div", { class: "row end" }, h("button", { class: "btn primary", onclick: () => {
        const prompt = area.value.trim();
        if (prompt && createImage(prompt)) { area.value = ""; picker.open = false;
          requestAnimationFrame(() => waiting.scrollIntoView({ block: "nearest", behavior: "smooth" })); }
      } }, icon("image"), t("generate")))),
      h("p", { class: "muted small" }, t("images_chat_only")), waiting, failures, delivered, picker);
    drawQuotas();
    draw();
  },
};

// ---------------------------------------------------------------------------
// Web: search, reader and page actions.
// ---------------------------------------------------------------------------
function formatLabel(format) {
  if (format === "segments") return t("fmt_segments");
  return format && format !== "raw" ? format.toUpperCase() : "";
}

function hostOf(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch (error) {
    return url;
  }
}

const deliveryPending = new Set();
function linkDeliveryAvailable() { return cache.delivery?.link === true; }
function linkDeliveryButton(url, kind = "download", quality = 0, format = "") {
  return linkDeliveryAvailable() ? h("button", { class: "chip action delivery-link", onclick: () => runAction(kind, url, quality, format, "link") },
    icon("link"), lang() === "en" ? "Upload to s3" : "Subir a s3") : null;
}
async function runAction(kind, url, quality = 0, outputFormat = "", delivery = "chat", book = null) {
  const pendingKey = JSON.stringify([kind, url, quality, outputFormat, delivery, book]);
  if (deliveryPending.has(pendingKey)) return;
  deliveryPending.add(pendingKey);
  try {
    const before = new Set(cache.jobs.map((job) => job.id));
    const bookArgs = book ? { book_title: book.title, book_format: book.format, ...(book.token ? { book_token: book.token } : {}) } : {};
    const reply = await bridge.call("action", { ...bookArgs, kind, url, quality, delivery, audio_format: kind === "audio" ? outputFormat : "", video_format: kind === "video" ? outputFormat : "" });
    if (reply.jobs) setJobs(reply.jobs);
    const added = (reply.jobs || []).find((job) => !before.has(job.id));
    if (added) toast(t("queued_ok", { name: plain(added.title) }), "ok");
    else if (reply.files && reply.files.length) toast(t("check_chat"), "ok");
    else if (reply.text) replySheet(reply);
    else toast(t("done"), "ok");
  } catch (error) {
    if (!error.cancelled) toast(error.message, "bad");
  } finally { deliveryPending.delete(pendingKey); }
}

function qualitySheet(kind, url) {
  const options = kind === "video" ? [144, 240, 360, 480, 720, 1080, 1440, 2160] : [32, 48, 64, 96, 128, 160, 192, 224, 256, 320];
  const settingKey = kind === "video" ? "video_height" : "audio_kbps";
  const items = cache.settings ? cache.settings.flatMap((group) => group.items) : [];
  const row = items.find((item) => item.key === settingKey);
  let chosen = row ? Number(row.value) : (kind === "video" ? 360 : 96);
  if (!options.includes(chosen)) chosen = kind === "video" ? 360 : 96;
  const formatRow = items.find((item) => item.key === "audio_format");
  let format = kind === "video" ? "mp4" : (formatRow && ["mp3", "m4a", "opus"].includes(formatRow.value) ? formatRow.value : "mp3");
  const chips = h("div", { class: "chips" });
  const draw = () => fill(chips, ...options.map((value) => h("button", {
    class: `chip big ${value === chosen ? "on" : ""}`,
    "aria-pressed": String(value === chosen),
    onclick: () => { chosen = value; draw(); },
  }, `${value}${kind === "video" ? "p" : " kbps"}`)));
  draw();
  openSheet(t(kind === "video" ? "pick_video" : "pick_audio"), [
    h("p", { class: "muted small" }, t(kind === "video" ? "video_quality_note" : "audio_quality_note")),
    h("div", { class: "stack" }, h("b", {}, t("audio_format_label")),
      segmented(format, kind === "audio" ? [["mp3", "MP3"], ["m4a", "M4A"], ["opus", "OPUS"]] :
        [["mp4", "MP4"], ["mkv", "MKV"], ["webm", "WebM"]], (value) => { format = value; })),
    h("b", {}, t("quality_label")), chips,
    h("button", { class: "btn primary wide", onclick: () => { closeSheet(); runAction(kind, url, chosen, format); } },
      icon("downloads"), t("start_download")),
    linkDeliveryAvailable() ? h("button", { class: "btn small delivery-link", onclick: () => { closeSheet(); runAction(kind, url, chosen, format, "link"); } },
      icon("link"), lang() === "en" ? "Upload to s3" : "Subir a s3") : null,
  ]);
}

function pageActions(url, isMedia) {
  const chip = (name, label, onclick) => h("button", { class: "chip action", onclick }, icon(name), label);
  return h("div", { class: "chips actions-bar" },
    isMedia ? chip("video", t("act_video"), () => qualitySheet("video", url)) : null,
    isMedia ? chip("audio", t("act_audio"), () => qualitySheet("audio", url)) : null,
    isMedia ? chip("subtitles", t("act_transcript"), () => go("transcript", { url })) : null,
    liveAddressAllowed(url) ? chip("live", t("live_result_open"), () => openLiveAddress(url)) : null,
    chip("pdf", "PDF", () => runAction("pdf", url)),
    chip("camera", t("act_capture"), () => runAction("capture", url)),
    chip("downloads", t("act_download"), () => runAction("download", url)),
    chip("copy", t("copy_link"), () => copyText(url)));
}

function resultCard(item) {
  return h("article", { class: "card result" },
    h("button", { class: "result-main", onclick: () => go("reader", { url: item.url }) },
      h("small", { class: "muted" }, [hostOf(item.url), item.date].filter(Boolean).join(" · ")),
      h("b", {}, plain(item.title)),
      item.snippet ? h("p", { class: "clamp" }, plain(item.snippet)) : null),
    cache.admin && liveAddressAllowed(item.url) ? h("div", { class: "result-tools" },
      h("button", { class: "btn small ghost result-live", onclick: () => openLiveAddress(item.url) }, icon("web"), t("live_result_open"))) : null);

}

function resultList(data) {
  if (!data.results.length) return [empty(t("no_results"), "search")];
  return data.results.map(resultCard);
}

function liveAddressBox() {
  const input = field({ type: "url", inputmode: "url", maxlength: "4096", enterkeyhint: "go",
    placeholder: t("live_entry_placeholder"), "aria-label": t("live_entry_label") });
  const open = () => { if (input.value.trim()) openLiveAddress(input.value); };
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") { event.preventDefault(); open(); }
  });
  return h("div", { class: "live-entry" },
    h("p", { class: "muted small" }, t("live_entry_hint")),
    h("div", { class: "search-field live-entry-field" }, icon("link"), input,
      h("button", { class: "btn primary small", onclick: open }, t("live_open"))));
}

VIEWS.web = {
  title: (params = {}) => (cache.admin && params.section === "live" ? t("live_title") : t("tab_web")),
  render(main, params = {}) {
    const active = cache.admin && params.section === "live" ? "live" : "search";
    const switcher = segmented(active, [
      ["search", t("web_tab_search"), "search"],
      ["live", t("web_tab_live"), "live"],
    ], (value) => swap("web", value === "live" ? { section: "live" } : {}));
    switcher.classList.add("web-mode-switch");
    if (cache.admin) add(main, switcher);
    if (active === "live") {
      const visited = (store.get("visited", []) || []).filter((item) => item && item.url && liveAddressAllowed(item.url)).slice(0, 6);
      const recentLive = visited.length ? section(t("recent_pages"),
        h("div", { class: "card list" }, ...visited.map((item) =>
          h("button", { class: "list-row", onclick: () => openLiveAddress(item.url) },
            icon("live"), h("span", { class: "grow" }, h("b", {}, item.title || hostOf(item.url)),
              h("small", { class: "muted block" }, hostOf(item.url))), icon("next"))))) : null;
      add(main, section(t("live_entry_title"), liveAddressBox()), recentLive);
      return;
    }
    const recents = (store.get("recent", []) || []).slice(0, 8);
    const visited = (store.get("visited", []) || []).slice(0, 5);
    const recentBox = recents.length ? section(null,
      headRow(t("recent_searches"), h("button", { class: "btn ghost small", onclick: () => { store.set("recent", [], true); swap("web", {}); } }, t("clear_recent"))),
      h("div", { class: "chips recent-chips" }, ...recents.map((item) =>
        h("button", { class: "chip", onclick: () => go("results", { q: item.q, engine: searchEngine(item.engine), mode: item.mode || "standard" }) },
          icon("clock"), plain(item.q))))) : null;
    const visitedBox = visited.length ? section(t("recent_pages"),
      h("div", { class: "card list" }, ...visited.map((item) =>
        h("button", { class: "list-row", onclick: () => go("reader", { url: item.url }) },
          icon("web"), h("span", { class: "grow" }, h("b", {}, item.title || hostOf(item.url)),
            h("small", { class: "muted block" }, hostOf(item.url))), icon("next"))))) : null;
    add(main, section(t("web_search_title"), searchBox()),
      !cache.admin ? h('p',{class:'muted small'},t('web_hint')) : null, recentBox, visitedBox);
  },
};

VIEWS.results = {
  tab: "web",
  title: (params) => params.q,
  render(main, params) {
    const box = h("div", { class: "stack" });
    const engine = searchEngine(params.engine);
    const mode = params.mode === "advanced" ? "advanced" : "standard";
    const quickBar = h("div", { class: "chips results-switch" },
      ...[
        ["web", "standard", t("engine_web"), "web"],
        ["web", "advanced", t("search_advanced_short"), "bolt"],
        ["news", "standard", t("engine_news"), "news"],
        ["wiki", "standard", t("engine_wiki"), "book"],
      ].map(([e, m, label, ic]) => {
        const on = engine === e && (e !== "web" || mode === m);
        return h("button", {
          class: `chip${on ? " on" : ""}`,
          "aria-pressed": String(on),
          onclick: () => swap("results", { q: params.q, engine: e, mode: m, ...(on ? { fresh: true } : {}) }),
        }, icon(ic), label);
      }));
    add(main, searchBox({ ...params, engine, mode }, true, true), quickBar, box);
    const appendRecovery = () => {
      if (!box.isConnected || !box.querySelector(".failure, .error")) return;
      if (box.querySelector(".search-recovery")) return;
      const alts = [
        !(engine === "web" && mode === "advanced") ? ["web", "advanced", t("search_advanced_short"), "bolt"] : null,
        engine !== "news" ? ["news", "standard", t("engine_news"), "news"] : null,
        engine !== "wiki" ? ["wiki", "standard", t("engine_wiki"), "book"] : null,
      ].filter(Boolean);
      add(box, h("div", { class: "card search-recovery stack" },
        h("small", { class: "muted" }, t("search_try_alt")),
        h("div", { class: "chips" }, ...alts.map(([e, m, label, ic]) =>
          h("button", { class: "btn ghost small", onclick: () => swap("results", { q: params.q, engine: e, mode: m }) }, icon(ic), label)))));
    };
    fetchView(box, "search", { q: params.q, engine, mode }, (data) => fill(box,
      data.mode === "advanced" ? h("p", { class: "note compact-note" }, icon("bolt"), data.left ? t("mode_left", { n: data.left }) : t("mode_empty")) : null,
      ...resultList(data)), { label: t("searching"), fresh: !!params.fresh }).then(appendRecovery);
  },
};

function openHref(href) {
  if (!href || href.startsWith("#")) return;
  if (href.startsWith("mailto:")) {
    const body = mailBody(href).trim();
    // Reader HTML is untrusted: only the bot's own reader actions may run
    // from a mailto, never an arbitrary command (admin included). The
    // continuation command carries a link token (25 base36 chars, bound to
    // this user and the "more" action on the bot; legacy k<N> ids reach the
    // bot only to be told the link expired).
    if (/^\/(pdf|captura|screenshot|descargar|bajar|download)(\s+https?:\/\/\S+)?$/i.test(body)
        || /^\/(mas|more)_(?:[0-9a-z]{25}|k[0-9a-z]{1,12})(_\d+)?$/i.test(body)) runCommand(body);
    else if (body) go("reader", { url: normalUrl(body) });
    return;
  }
  if (/^https?:\/\//i.test(href)) go("reader", { url: href });
}

function readerFontSize() {
  const saved = Number(store.get("reader.fontSize", 16));
  return Number.isFinite(saved) ? Math.max(14, Math.min(22, Math.round(saved))) : 16;
}

function applyReaderFont(node, size) {
  if (node) node.style.setProperty("--reader-font", `${size}px`);
}

function styleStandaloneImageAlts(bodyNode) {
  if (!bodyNode) return;
  const walker = document.createTreeWalker(bodyNode, NodeFilter.SHOW_TEXT);
  const targets = [];
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const txt = (n.nodeValue || "").trim();
    if (txt.length >= 3 && txt.length <= 122 && txt.startsWith("[") && txt.endsWith("]")
        && n.parentElement && !["PRE", "CODE", "SUP", "SUB"].includes(n.parentElement.tagName)) {
      targets.push(n);
    }
  }
  for (const n of targets) {
    const label = n.nodeValue.trim().slice(1, -1).trim();
    if (!label) continue;
    const chip = h("span", { class: "reader-img-alt" }, icon("image"), label);
    n.parentNode.replaceChild(chip, n);
  }
}

function readerImageLabel(mode) {
  if (mode === "medium") return t("reader_img_medium");
  if (mode === "low") return t("reader_img_low");
  return t("reader_img_off");
}

function drawPage(box, data, params) {
  if (data.file) {
    fill(box, card(h("div", { class: "row" }, icon("file", "big"), h("b", {}, t("file_link"))), replyBody(data),
      h("button", { class: "btn primary", onclick: () => goTab("downloads") }, icon("downloads"), t("tab_downloads"))));
    return;
  }
  remember("visited", { url: data.url, title: plain(data.title) || hostOf(data.url), ts: now() }, 15);
  const page = data.page || 1;
  const siteLabel = plain(data.site || "") || hostOf(data.url);
  const metaParts = [];
  if (data.published) metaParts.push(data.published);
  if (data.read_minutes) metaParts.push(t("reader_min_read", { n: data.read_minutes }));
  if (data.author) metaParts.push(plain(data.author));
  if (data.pages > 1) metaParts.push(t("page_of", { n: page, m: data.pages }));
  const desc = plain(data.description || "").trim();
  const titleText = plain(data.title || "").trim();
  const showDeck = page === 1 && desc && desc.length >= 24 && !titleText.toLowerCase().includes(desc.toLowerCase().slice(0, 30));
  const hasHero = page === 1 && typeof data.hero === "string" && /^data:image\//.test(data.hero);

  let fontSize = readerFontSize();
  const currentImgMode = ["off", "low", "medium"].includes(data.images_mode) ? data.images_mode : "low";
  const nextImgMode = currentImgMode === "off" ? "low" : (currentImgMode === "low" ? "medium" : "off");
  const bodyEl = sanitize(data.html, { href: openHref });
  if (currentImgMode === "off") styleStandaloneImageAlts(bodyEl);
  applyReaderFont(bodyEl, fontSize);

  const fontLabel = h("span", { class: "reader-font-val" }, `${fontSize}px`);
  const setFont = (delta) => {
    fontSize = Math.max(14, Math.min(22, fontSize + delta));
    store.set("reader.fontSize", fontSize, true);
    fontLabel.textContent = `${fontSize}px`;
    applyReaderFont(bodyEl, fontSize);
  };
  const imgBtn = h("button", {
    class: `btn small ${currentImgMode === "off" ? "ghost" : "subtle"} reader-img-toggle`,
    onclick: async () => {
      imgBtn.disabled = true;
      try {
        const res = await bridge.call("settings", { set: { reader_images: nextImgMode } });
        if (res && res.settings) cache.settings = res.settings;
        toast(t("reader_img_switched", { mode: readerImageLabel(nextImgMode) }), "ok");
        swap("reader", { url: params.url, page: 1, fresh: true });
      } catch (err) {
        imgBtn.disabled = false;
        toast(err.message || t("notification_query_failed"), "bad");
      }
    },
  }, icon("image"), readerImageLabel(currentImgMode));

  const controls = h("div", { class: "reader-controls" },
    h("div", { class: "reader-font-group", role: "group", "aria-label": t("reader_text_size") },
      h("button", { class: "btn ghost small", onclick: () => setFont(-1), "aria-label": t("reader_text_smaller") }, "A-"),
      fontLabel,
      h("button", { class: "btn ghost small", onclick: () => setFont(1), "aria-label": t("reader_text_larger") }, "A+")),
    imgBtn);

  const pager = data.pages > 1 ? h("div", { class: "pager" },
    h("button", { class: "btn ghost", disabled: page <= 1, onclick: () => swap("reader", { url: params.url, page: page - 1 }) }, icon("back"), t("previous")),
    h("span", { class: "muted" }, t("page_of", { n: page, m: data.pages })),
    h("button", { class: "btn ghost", disabled: page >= data.pages, onclick: () => swap("reader", { url: params.url, page: page + 1 }) }, t("next"), icon("next"))) : null;

  fill(box,
    h("header", { class: "card page-head reader-head" },
      h("div", { class: "reader-meta" },
        h("span", { class: "reader-site-pill" }, icon("web"), siteLabel),
        metaParts.length ? h("small", { class: "muted" }, metaParts.join(" · ")) : null),
      h("h2", {}, titleText || hostOf(data.url)),
      showDeck ? h("p", { class: "reader-deck" }, desc) : null,
      hasHero ? h("img", { class: "reader-hero", src: data.hero, alt: "", loading: "lazy", decoding: "async" }) : null,
      ),
    h('details',{class:'card reader-options'},
      h('summary',{},icon('settings'),t('page_options'),icon('down','caret')),
      h('div',{class:'stack reader-options-body'},controls,pageActions(data.url,data.media))),
    data.nav && data.nav.length ? h("details", { class: "card nav reader-nav" },
      h("summary", {}, icon("apps"), t("sections"), h("span", { class: "chip subtle" }, String(data.nav.length)), icon("down", "caret")),
      h("div", { class: "chips" }, data.nav.map(([label, target]) => h("button", { class: "chip", onclick: () => go("reader", { url: target }) }, plain(label))))) : null,
    h("section", { class: "card reader-surface" }, bodyEl),
    pager);
}

VIEWS.reader = {
  tab: "web",
  title: (params) => hostOf(params.url),
  render(main, params) {
    const box = h("div", { class: "reader" });
    add(main, box);
    fetchView(box, "read", { url: params.url, page: params.page || 1 }, (data) => drawPage(box, data, params), {
      label: t("loading_page"), fresh: !!params.fresh,
      errorExtras: () => liveAddressAllowed(params.url) ? [
        h('button',{class:'btn ghost small',onclick:()=>openLiveAddress(params.url)},icon('live'),t('live_result_open'))
      ] : [],
    });
  },
};


VIEWS.transcript = {
  tab: "apps",
  title: () => t("act_transcript"),
  render(main, params) {
    const box = h("div", { class: "stack" });
    add(main, box);
    fetchView(box, "action", { kind: "transcript", url: params.url }, (data) => {
      const name = `${plain(data.title).replace(/[\\/:*?"<>|]+/g, "").slice(0, 60) || "transcript"}.txt`;
      fill(box,
        h("header", { class: "page-head" }, h("small", { class: "muted" }, hostOf(params.url)), h("h2", {}, plain(data.title))),
        h("div", { class: "row wrap" },
          h("button", { class: "btn ghost", onclick: () => copyText(data.text) }, icon("copy"), t("copy")),
          h("button", { class: "btn ghost", onclick: () => exportSheet(new Blob([data.text], { type: "text/plain" }), name) }, icon("share"), t("export"))),
        h("div", { class: "card prose" }, data.text.split(/\n{2,}/).map((block) => h("p", {}, block))));
    }, { label: t("loading_transcript") });
  },
};

// ---------------------------------------------------------------------------
// Mini apps.
// ---------------------------------------------------------------------------
// ---------------------------------------------------------------------------
// YouTube and music. Search results are not a guarantee that a download is allowed or accessible.
// ---------------------------------------------------------------------------
function youtubeUrl(value) {
  try {
    const host = new URL(value).hostname.toLowerCase();
    return ["http:", "https:"].includes(new URL(value).protocol) &&
      (host === "youtu.be" || host === "youtube.com" || host.endsWith(".youtube.com"));
  } catch (error) { return false; }
}

const youtubeThumbCache = new Map();
let youtubeThumbQueue = [], youtubeThumbTimer = 0;
function youtubeThumbnail(item) {
  const art = h("div", { class: "video-art video-preview" }, icon("youtube"));
  let identifier = "";
  try { const u = new URL(item.url); identifier = u.hostname === "youtu.be" ? u.pathname.slice(1).split("/")[0] : u.searchParams.get("v") || u.pathname.split("/").pop(); } catch (_) {}
  if (!/^[A-Za-z0-9_-]{11}$/.test(identifier)) return art;
  art.dataset.videoId = identifier; art.dataset.videoTitle = item.title || "YouTube";
  art.dataset.videoUrl = item.url;
  if (!store.get("youtube.showThumbnails", true)) { art.classList.add("preview-off"); return art; }
  const quality = "low", key = identifier + ":low";
  const apply = (data) => { if (data && art.isConnected && store.get("youtube.showThumbnails", true)) fill(art, h("img", { src: data, alt: item.title || "YouTube", loading: "lazy", decoding: "async" })); };
  const load = () => {
    if (!art.isConnected || !store.get("youtube.showThumbnails", true)) return;
    if (youtubeThumbCache.has(key)) return apply(youtubeThumbCache.get(key));
    youtubeThumbQueue.push({ identifier, quality, key, apply, active: () => art.isConnected });
    clearTimeout(youtubeThumbTimer);
    youtubeThumbTimer = setTimeout(flushYoutubeThumbnails, 100);
  };
  if (window.IntersectionObserver) {
    const observer = new IntersectionObserver(entries => { if (entries.some(e => e.isIntersecting)) { observer.disconnect(); load(); } }, { root: $("#view"), rootMargin: "80px" });
    observer.observe(art);
  } else setTimeout(load, 0);
  return art;
}
async function flushYoutubeThumbnails() {
  const queue = youtubeThumbQueue.splice(0).filter(item => item.active());
  if (!store.get("youtube.showThumbnails", true)) return;
  for (const quality of ["low"]) {
    const selected = queue.filter(item => item.quality === quality);
    const ids = [...new Set(selected.map(item => item.identifier))];
    for (let offset = 0; offset < ids.length; offset += 6) {
      if (!store.get("youtube.showThumbnails", true)) return;
      const batch = ids.slice(offset, offset + 6);
      try {
        const result = await bridge.call("youtube_thumbs", { ids: batch, quality });
        for (const image of result.images || []) {
          const key = image.id + ":" + quality;
          if (typeof image.data === "string" && image.data.startsWith("data:image/jpeg;base64,")) {
            youtubeThumbCache.set(key, image.data);
            while (youtubeThumbCache.size > 72) youtubeThumbCache.delete(youtubeThumbCache.keys().next().value);
            selected.filter(item => item.identifier === image.id).forEach(item => item.apply(image.data));
          }
        }
      } catch (_) { /* A missing thumbnail never hides the video or its actions. */ }
    }
  }
}

function youtubeCard(item, audioOnly = false) {
  const actions = [
    !audioOnly ? h("button", { class: "chip action", onclick: () => qualitySheet("video", item.url) }, icon("video"), t("act_video")) : null,
    h("button", { class: "chip action", onclick: () => qualitySheet("audio", item.url) }, icon("audio"), t("act_audio")),
    h("button", { class: "chip action", onclick: () => runAction("info", item.url) }, icon("info"), t("media_inspect")),
    !audioOnly ? h("button", { class: "chip action", onclick: () => go("transcript", { url: item.url }) }, icon("subtitles"), t("act_transcript")) : null,
    cache.admin ? h("button", { class: "chip action", onclick: () => openLiveAddress(item.url) }, icon("live"), t("live_result_open")) : null,
    h("button", { class: "chip action", onclick: () => copyText(item.url) }, icon("copy"), t("copy_link")),
  ].filter(Boolean);
  return h("article", { class: `card video${audioOnly ? " is-audio" : ""}` },
    h("div", { class: "video-top" },
      audioOnly ? h("div", { class: "video-art" }, icon("audio")) : youtubeThumbnail(item),
      h("div", { class: "video-body" },
        h("b", { class: "video-title" }, plain(item.title)),
        h("small", { class: "muted video-meta" }, [item.source || "YouTube", item.snippet, item.date].filter(Boolean).join(" · ")))),
    h("div", { class: `video-actions chips${audioOnly ? " cols-4" : " cols-3"}` }, ...actions));
}

function youtubePages(box, query, audioOnly = false, startPage = 1) {
  const results = h("div", { class: "stack" });
  const controls = h("div", { class: "stack" });
  const seen = new Set();
  let page = Number.isSafeInteger(Number(startPage)) && Number(startPage) > 0 ? Number(startPage) : 1;
  let busy = false, first = true, incoming = null;
  fill(box, results, controls);
  const load = async (fresh = false, restart = false) => {
    if (busy || !box.isConnected) return;
    if (fresh) { if (restart) page = 1; first = true; seen.clear(); fill(results); }
    // A notice for page N must reopen that actual page, not page 1.
    current.params = { ...current.params, resultPage: page };
    busy = true;
    const openedKey = openingNoticeKey, selectedId = openedKey ? activeNoticeId : "";
    let rid = incoming ? incoming.rid : "";
    const incomingKey = incoming ? incoming.key : "";
    incoming = null;
    delete controls.dataset.resultId; delete controls.dataset.noticeId;
    fill(controls, loading(t("searching")));
    try {
      const args = { q: query, page }, legacy = "youtube_search" + JSON.stringify(args), canonical = resultKey("youtube_search", args);
      if (openedKey && ![canonical, legacy].includes(baseResultKey(openedKey))) {
        fill(controls, failure(t("notification_expired"))); renderedResult(controls, "", selectedId); return;
      }
      const key = incomingKey || openedKey || canonical;
      const saved = savedResult(key), inMemory = resultMemoHas(key);
      const cachedError = inMemory ? resultMemoErrors.get(key) : saved && saved.error;
      if (!fresh && cachedError) {
        fill(controls, failure(cachedError, () => load(true)));
        renderedResult(controls, rid, selectedId);
        return;
      }
      const reused = !fresh && (inMemory || !!saved);
      // Do not mistake a newer pending page with the same key for this notice.
      if (!fresh && !reused && openedKey === key) {
        fill(controls, failure(t("notification_expired"))); renderedResult(controls, "", selectedId); return;
      }
      if (!reused && resultPending(key)) {
        bus.on("result:" + key, (result) => { if (box.isConnected) { incoming = result; busy = false; load(); } });
        return;
      }
      let data;
      if (reused) data = inMemory ? memo.get(key) : saved.data;
      else {
        const request = bridge.request("youtube_search", args, resultContext(key, audioOnly ? "notification_music" : "notification_youtube"));
        rid = request.id;
        data = await request.promise;
      }
      if (!box.isConnected) return;
      const pageOutput = h("div", { class: "stack" });
      if (reused && first) {
        if (page > 1) add(pageOutput, h("p", { class: "note" }, t("result_page_restored", { n: page })));
        add(pageOutput, h("p", { class: "note saved-result" }, icon("clock"), h("span", { class: "grow" }, t("result_cached")),
          h("button", { class: "btn ghost small", onclick: () => load(true, true) }, t("result_refresh"))));
      }
      first = false;
      const items = (data.results || []).filter((item) => youtubeUrl(item.url) && !seen.has(item.url));
      for (const item of items) { seen.add(item.url); add(pageOutput, youtubeCard(item, audioOnly)); }
      if (!items.length) add(pageOutput, !seen.size && !data.more ? empty(t("no_results"), "search") : h("p", { class: "muted small" }, t("youtube_no_new")));
      add(results, pageOutput);
      renderedResult(pageOutput, rid, selectedId);
      page += 1;
      fill(controls,
        data.more ? h("button", { class: "btn ghost wide", onclick: () => load() }, icon("down"), t("youtube_more")) : null,
        data.limited ? h("p", { class: "muted small" }, t("youtube_limit")) : null);
    } catch (error) {
      if (box.isConnected && !error.cancelled) {
        fill(controls, failure(error.message, () => load(true)));
        renderedResult(controls, rid, selectedId);
      }
    } finally { busy = false; }
  };
  load();
}

VIEWS.youtube = {
  tab: "apps", title: () => "YouTube",
  render(main, params) {
    const input = field({ type: "search", placeholder: t("youtube_placeholder"), value: params.q || "", enterkeyhint: "search" });
    const submit = () => {
      const q = input.value.trim();
      if (!q) return;
      if (looksLikeWebAddress(q)) {
        const url = normalUrl(q);
        if (!youtubeUrl(url)) { toast(t("youtube_only"), "bad"); return; }
        openSheet(t("video_link"), [h("p", { class: "muted small" }, t("media_rights_note")), youtubeCard({ title: q, url, source: "YouTube" })]);
      } else swap("youtube", { q });
    };
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); submit(); } });
    const box = h("div", { class: "stack" });
    const filter = iconButton("image", t("youtube_filter"), () => {
      const enabled = store.get("youtube.showThumbnails", true);
      const checkbox = h("input", { type: "checkbox", checked: enabled, onchange: event => {
        if (!store.set("youtube.showThumbnails", event.target.checked)) { event.target.checked = enabled; return; }
        for (const art of document.querySelectorAll(".video-preview[data-video-url]"))
          art.replaceWith(youtubeThumbnail({ url: art.dataset.videoUrl, title: art.dataset.videoTitle }));
        filter.setAttribute("aria-pressed", String(event.target.checked));
      } });
      openSheet(t("youtube_filter"), h("label", { class: "row" }, checkbox, t("youtube_show_thumbnails")));
    });
    filter.classList.add("youtube-filter"); filter.setAttribute("aria-pressed", String(store.get("youtube.showThumbnails", true)));
    add(main, h("div", { class: "search-field" }, icon("youtube"), input, filter,
      h("button", { class: "btn primary small", onclick: submit }, t("go"))),
      h("p", { class: "muted micro-note" }, icon("info"), " ", t("media_rights_note")), box);
    if (params.q) youtubePages(box, params.q, false, params.resultPage || 1);
    else add(box, empty(t("youtube_hint"), "youtube"));
  },
};

VIEWS.music = {
  tab: "apps", title: () => t("tile_music"),
  render(main, params) {
    const provider = params.provider === "archive" ? "archive" : "youtube";
    const input = field({ type: "search", placeholder: t("music_placeholder"), value: params.q || "", enterkeyhint: "search" });
    const submit = () => { const q = input.value.trim(); if (q) swap("music", { q, provider }); };
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); submit(); } });
    const box = h("div", { class: "stack" });
    add(main, segmented(provider, [["youtube", "YouTube"], ["archive", "Internet Archive"]], (value) => swap("music", { q: input.value.trim(), provider: value })),
      h("div", { class: "search-field" }, icon("audio"), input, h("button", { class: "btn primary small", onclick: submit }, t("go"))),
      h("p", { class: "muted micro-note" }, icon("info"), " ", t(provider === "youtube" ? "media_rights_note" : "music_archive_note")), box);
    if (!params.q) { add(box, empty(t("music_hint"), "audio")); return; }
    if (provider === "youtube") {
      youtubePages(box, params.q + " music", true, params.resultPage || 1);
    } else {
      fetchView(box, "music_search", { q: params.q }, (data) => fill(box, ...((data.results || []).length ? data.results.map((item) =>
        h("button", { class: "card space-card", onclick: () => go("music_item", { id: item.id }) }, icon("audio"),
          h("span", { class: "grow" }, h("b", {}, item.title), h("small", { class: "muted" }, [item.creator, "Internet Archive"].filter(Boolean).join(" · "))), icon("next")))
        : [empty(t("no_results"), "search")])), { label: t("searching") });
    }
  },
};

VIEWS.music_item = {
  tab: "apps", title: () => t("music_files_title"),
  render(main, params) {
    const box = h("div", { class: "stack" }); add(main, box);
    fetchView(box, "music_item", { id: params.id }, (data) => fill(box,
      h("h2", {}, data.title), h("p", { class: "muted small" }, data.creator || "Internet Archive"),
      h("p", { class: "note" }, icon("info"), t("music_license_note"), " ", data.license || data.rights || t("music_no_license")),
      h("p", { class: "muted small" }, t("music_files_hint")),
      ...(data.files.length ? data.files.map((file) => h("article", { class: "card row music-file" },
        h("div", { class: "grow" }, h("b", {}, file.title), h("small", { class: "muted" },
          [file.format, file.bitrate || "", file.size ? fmtSize(file.size) : ""].filter(Boolean).join(" · "))),
        h("div", { class: "chips" },
          h("button", { class: "btn primary small", onclick: () => runAction("download", file.url) }, icon("downloads"), t("download_original")),
          linkDeliveryButton(file.url),
          h("button", { class: "btn ghost small", onclick: () => copyText(file.url) }, icon("copy"), t("copy_link")))))
        : [empty(t("music_no_files"), "audio")]),
      data.more ? h("p", { class: "muted small" }, t("music_more_files")) : null,
      h("div", { class: "row wrap" },
        h("button", { class: "btn ghost", onclick: () => openLiveAddress(data.page) }, icon("web"), cache.admin ? t("music_open_source") : t("open_page")),
        data.page ? h("button", { class: "btn ghost", onclick: () => copyText(data.page) }, icon("copy"), t("copy_link")) : null)
    ), { label: t("loading_page") });
  },
};

VIEWS.apps = {
  title: () => t("tab_apps"),
  render(main) {
    const extra = cache.admin ? [["live", "tile_live", "web", { section: "live" }]] : [];
    if (cache.admin) extra.push(["shield", "tile_admin", "admin"]);
    add(main, tiles(extra));
  },
};

function toolResult(box, name, arg) {
  const args = { name, arg }, key = "tool" + JSON.stringify(args);
  // Track the specific tool request so multiple unread results open the right one.
  if (current.view === "tools") current.params = { tool: name, arg };
  store.set("tool.last", { name, args, key });
  const definition = UTILITIES.find((item) => item[0] === name);
  const noticeLabel = definition ? `${t("notification_tool")} · ${t(definition[2])}` : "notification_tool";
  fetchView(box, "tool", args, (data) => fill(box, card(rich(data.text, hooksFor()))), { fresh: true, noticeLabel });
}

function askBox({ placeholder, value = "", onsubmit, iconName = "search", label }) {
  const input = field({ type: "text", placeholder, value, enterkeyhint: "go" });
  const submit = () => input.value.trim() && onsubmit(input.value.trim());
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      submit();
    }
  });
  return h("div", { class: "search-field" }, icon(iconName), input, h("button", { class: "btn primary small", onclick: submit }, label || t("go")));
}

function rateUnit(_data, code) {
  if (code === "MLC") return "unknown"; // not reconciled with the published table
  if (["BTC", "USDT", "USDT_TRC20"].includes(code)) return "usd_crypto";
  if (["USD", "EUR", "ECU", "MLC", "TRX", "CAD", "MXN", "CUP"].includes(code)) return "unit";
  return "unknown"; // do not extrapolate to future, undocumented suffixes
}

function rateDisplayCode(code) {
  return ({ ECU: "EUR", USDT_TRC20: "USDT (TRC20)" })[code] || code;
}

function rateAmountLabel(data, code) {
  const shown = rateDisplayCode(code);
  return rateUnit(data, code) === "usd_crypto" ? t("rates_crypto_amount", { code: shown }) : shown;
}

function fmtRate(value) {
  return Number(value).toLocaleString(lang(), { maximumFractionDigits: 20 });
}

function rateLabel(data, code) {
  const kind = rateUnit(data, code), shown = rateDisplayCode(code);
  if (kind === "usd_crypto") return t("rates_crypto_unit", { code: shown });
  if (kind === "unknown") return t("rates_unknown_unit", { code: shown });
  return `1 ${shown}`;
}

function rateHistory() {
  const container = h("div", { class: "stack" });
  let history = store.get("rates.history", null);
  let code = "USD";
  let days = "7";
  const body = h("div", { class: "stack" });
  const draw = () => {
    if (!history || !Array.isArray(history.history) || !history.history.length) {
      fill(body, h("p", { class: "muted small" }, t("history_no_data"))); return;
    }
    const codes = [...new Set(history.history.flatMap((point) => Object.keys(point.rates || {})))].filter(code => code !== "MLC");
    if (!codes.includes(code)) code = codes[0] || "USD";
    const points = history.history.filter((point) => Number.isFinite(Number(point.rates && point.rates[code])) && Number(point.rates[code]) > 0)
      .map((point) => ({ date: point.date, value: Number(point.rates[code]), queried_at: point.queried_at }));
    if (!points.length) { fill(body, h("p", { class: "muted small" }, t("history_no_data"))); return; }
    const vals = points.map((point) => point.value);
    const min = Math.min(...vals), max = Math.max(...vals), span = max - min || 1;
    const chart = h("div", { class: "rate-chart" + (points.length <= 7 ? " chart-short" : ""), role: "img", "aria-label": t("history_chart", { code: rateDisplayCode(code) }) },
      points.map((point) => h("div", { class: "chart-day", title: `${point.date}: ${fmtRate(point.value)} CUP` },
        h("span", { class: "chart-value" }, fmtRate(point.value)),
        h("span", { class: "chart-bar", style: `height:${30 + 70 * (point.value - min) / span}%` }),
        h("small", {}, point.date.slice(5)))));
    let scenario = null;
    const consecutive = points.length >= 5 && points.every((point, index) => !index ||
      (Date.parse(point.date + "T00:00:00Z") - Date.parse(points[index - 1].date + "T00:00:00Z")) === 86400000);
    if (rateDerivedApproved && history.derived_allowed === true && consecutive && history.complete && !history.stale && rateUnit(history, code) !== "unknown") {
      const n = points.length, meanX = (n - 1) / 2, meanY = vals.reduce((a, b) => a + b, 0) / n;
      const numerator = vals.reduce((sum, value, i) => sum + (i - meanX) * (value - meanY), 0);
      const denominator = vals.reduce((sum, _value, i) => sum + (i - meanX) ** 2, 0);
      const estimated = vals[n - 1] + (numerator / denominator) * 3;
      if (Number.isFinite(estimated) && estimated > 0) scenario = estimated;
    }
    const details = h("details", { class: "rate-history-table" },
      h("summary", {}, t("history_table"), icon("down", "caret")),
      h("div", { class: "history-rows" },
        h("div", { class: "history-row heading" }, h("span", {}, t("history_date")), h("span", {}, t("history_value"))),
        points.map((point) => h("div", { class: "history-row" }, h("span", {}, point.date),
          h("b", {}, `${fmtRate(point.value)} CUP`)))));
    fill(body,
      h("div", { class: "row between wrap" }, h("b", {}, t("history_chart", { code: rateDisplayCode(code) })),
        select(code, codes.map((item) => [item, rateDisplayCode(item)]), (value) => { code = value; draw(); })),
      h("small", { class: "muted" }, rateLabel(history, code)),
      chart, h("small", { class: "muted" }, t("history_scale")),
      points.length > 7 ? h("small", { class: "muted" }, t("history_scroll")) : null,
      !history.complete ? h("p", { class: "note warn" }, icon("alert"), t("history_incomplete"),
        history.error === "rate_limit" ? " " + t("history_limited") : "") : null,
      history.stale ? h("p", { class: "note warn" }, icon("clock"), t("history_saved")) : null,
      details, h("small", { class: "muted" }, t("history_source")),
      rateDerivedApproved && history.derived_allowed === true ? h("div", { class: "scenario" }, h("b", {}, t("history_forecast")),
        scenario == null ? h("p", { class: "muted small" }, t(rateUnit(history, code) === "unknown" ? "history_unit_unknown" : "history_insufficient")) :
          h("p", {}, h("strong", {}, `≈ ${fmtNumber(scenario, 0)} CUP / ${rateLabel(history, code)}`)),
        h("small", { class: "muted" }, t("history_estimate"))) :
        h("p", { class: "note" }, icon("info"), t("rates_derived_disabled")));
  };
  const load = async () => {
    loadButton.disabled = true;
    fill(body, loading());
    try {
      history = await bridge.call("rates", { history: true, days: Number(days) });
      rateDerivedApproved = history.derived_allowed === true;
      store.set("rates.history", history);
      bus.emit("rates");
      if (body.isConnected) draw();
    } catch (error) {
      if (!error.cancelled && body.isConnected) {
        if (history && history.history && history.history.length) {
          history = { ...history, stale: true };
          store.set("rates.history", history);
          draw();
          toast(error.message, "bad");
        } else fill(body, failure(error.message));
      }
    } finally { loadButton.disabled = false; }
  };
  const loadButton = h("button", { class: "btn primary small", onclick: load }, icon("refresh"), t("history_load"));
  add(container,
    h("div", { class: "row wrap" }, select(days, [["7", t("history_7")], ["14", t("history_14")], ["30", t("history_30")]], (value) => { days = value; }), loadButton), body,
    h("div", { class: "row wrap" },
      h("button", { class: "btn ghost small", onclick: () => openLiveAddress("https://eltoque.com/tasas-de-cambio-cuba") }, icon("web"), t("history_official")),
      h("button", { class: "btn ghost small", onclick: () => copyText("https://eltoque.com/tasas-de-cambio-cuba") }, icon("copy"), t("rates_copy_source"))),
    h("small", { class: "rate-source-url" }, "https://eltoque.com/tasas-de-cambio-cuba"));
  bus.on("rates", () => { if (body.isConnected) draw(); });
  draw();
  return container;
}

VIEWS.rates = {
  tab: "apps",
  title: () => t("tile_rates"),
  render(main) {
    const saved = store.get("rates", null);
    const board = h("div", { class: "stack" });
    const result = h("div", { class: "convert-out" });
    const derivedNotice = h("p", { class: "note", hidden: true }, icon("info"), t("rates_derived_disabled"));
    let amount = store.get("rates.amount", "100");
    let code = store.get("rates.code", "USD");
    let toCup = store.get("rates.toCup", true);
    const convert = () => {
      const data = rateQuote(store.get("rates", null), code);
      if (!rateDerivedApproved || !data || data.derived_allowed !== true || rateDataStale(data)
          || !data.rates || rateUnit(data, code) === "unknown" || !(Number(data.rates[code]) > 0)) {
        result.textContent = ""; return;
      }
      const value = Number(String(amount).replace(",", "."));
      if (!Number.isFinite(value) || value < 0) { result.textContent = ""; return; }
      const out = toCup ? value * data.rates[code] : value / data.rates[code];
      if (!Number.isFinite(out)) { result.textContent = ""; return; }
      const denomination = rateAmountLabel(data, code);
      fill(result, h("b", {}, `${fmtNumber(value, 2)} ${toCup ? denomination : "CUP"}`), " ≈ ", h("b", { class: "accent" }, `${fmtNumber(out, 2)} ${toCup ? "CUP" : denomination}`));
      store.set("rates.amount", amount); store.set("rates.code", code); store.set("rates.toCup", toCup);
    };
    const codes = h("div", { class: "row" });
    const amountInput = field({ type: "number", "aria-label": t("rates_amount_label"), inputmode: "decimal", min: "0", value: amount, oninput: (event) => { amount = event.target.value; convert(); } });
    const swapButton = iconButton("swap", t("swap"), () => { toCup = !toCup; convert(); });
    const draw = (data) => {
      if (!data || !data.rates) return;
      const order = ["USD", "EUR", "ECU", "MLC", "CAD", "MXN", "ZELLE", "CLA", "BTC", "USDT_TRC20", "TRX"];
      const entries = Object.entries(visibleRateEntries(data)).filter(([name, value]) => name !== "MLC" && Number.isFinite(Number(value)) && Number(value) > 0)
        .sort(([a], [b]) => (order.indexOf(a) < 0 ? 999 : order.indexOf(a)) - (order.indexOf(b) < 0 ? 999 : order.indexOf(b)) || a.localeCompare(b));
      const convertible = entries.filter(([name]) => rateUnit(data, name) !== "unknown");
      const fiat = informalRates(data), table = publishedTable(data);
      if (!convertible.some(([name]) => name === code)) code = convertible.length ? convertible[0][0] : "";
      const selectedQuote = rateQuote(data, code);
      const stale = rateDataStale(selectedQuote);
      const fiatEntries = entries.filter(([name])=>INFORMAL_CODES.includes(name));
      const cryptoEntries = entries.filter(([name])=>!INFORMAL_CODES.includes(name));
      const group = (items, quote, title) => items.length ? h("section", {class:"stack rates-market", "data-market":title},
        h("h3",{},title), h("small",{class:"muted"},quote.source || "elTOQUE API", " · ", fmtTime(quote.at), " · ", t(rateDataStale(quote)?"rates_saved_status":"rates_live_status")),
        h("div", {class:"rate-grid"},items.map(([name,value])=>h("div",{class:"card rate"},
          h("small",{class:"muted"},rateLabel(quote,name)),
          INFORMAL_CODES.includes(name)?h("small",{class:"rate-full-name"},rateName(name)):null,
          h("b",{},fmtRate(value)), h("small",{class:"muted"},"CUP"))))) : null;
      fill(board,
        h("div", { class: "rates-summary" },
          h("div", { class: "row between wrap" }, h("span", { class: `rate-status ${stale ? "stale" : "fresh"}` }, h("i"), t(stale ? "rates_saved_status" : "rates_live_status")),
            h("small", {}, fmtTime(selectedQuote.at), " · ", since(selectedQuote.at))),
          h("strong", {}, "elTOQUE"),
          h("small", {}, selectedQuote.source || "elTOQUE", " · ", t("rates_reference_note"))),
        h("p", { class: "note compact-note", "data-mlc-unverified": "" }, icon("info"), t("rates_mlc_unverified")),
        stale ? h("p", { class: "note warn compact-note", role: "status" }, icon("alert"), t("rates_saved_status"), " · ", t("rates_consulted"), " ", fmtTime(selectedQuote.at)) : null,
        table ? null : h("p",{class:"note compact-note"},t("rates_table_unavailable")),
        group(fiatEntries,fiat,t("rates_informal_group")),
        group(cryptoEntries,data,t("rates_crypto_group")));
      if (!convertible.some(([name]) => name === code)) code = convertible.length ? convertible[0][0] : "";
      const canChoose = rateDerivedApproved && data.derived_allowed === true;
      const allowed = canChoose && selectedQuote.derived_allowed === true && !stale;
      amountInput.disabled = !allowed || !convertible.length;
      swapButton.disabled = !allowed || !convertible.length;
      derivedNotice.hidden = allowed;
      if (!allowed) fill(derivedNotice, icon("info"), t(data.derived_allowed === true && stale ? "rates_calc_stale" : "rates_derived_disabled"));
      fill(codes, canChoose && convertible.length ? select(code, convertible.map(([name]) => [name, rateAmountLabel(data, name)]), (value) => { code = value; draw(store.get("rates", data)); }) :
        allowed ? h("small", { class: "muted" }, t("rates_no_convertible")) : null);
      codes.querySelector("select")?.setAttribute("aria-label", t("rates_currency_label"));
      convert();
    };
    const refresh = async (button) => {
      if (button) button.classList.add("busy");
      if (!store.get("rates", null)) fill(board, loading());
      try {
        const data = await refreshSharedRates(!button);
        if (board.isConnected) draw(data);
      } catch (error) {
        if (!error.cancelled) {
          toast(error.message, "bad");
          if (board.isConnected && !store.get("rates", null)) fill(board, failure(error.message, () => refresh()));
        }
      } finally { if (button) button.classList.remove("busy"); }
    };
    const refreshButton = iconButton("refresh", t("refresh"), () => refresh(refreshButton));
    const methodology = "https://eltoque.com/metodologia-de-la-tasa-representativa-del-mercado-informal-de-eltoque";
    const about = h("details", { class: "card rate-about" },
      h("summary", {}, icon("info"), h("b", {}, t("rates_about_title")), icon("down", "caret")),
      h("div", { class: "stack" }, h("p", {}, t("rates_about_offers")), h("p", {}, t("rates_about_crypto")),
        h("p", {}, t("rates_about_api")), h("p", {}, t("rates_about_time")), h("b", {}, t("rates_about_sources")),
        h("div", { class: "row wrap" },
          h("button", { class: "btn ghost small", onclick: () => openLiveAddress(methodology) }, icon("web"), cache.admin ? t("rates_open_source") : t("open_page")),
          h("button", { class: "btn ghost small", onclick: () => copyText(methodology) }, icon("copy"), t("rates_copy_source"))),
        h("small", { class: "rate-source-url" }, methodology)));
    bus.on("rates", () => { const data = store.get("rates", null); if (board.isConnected && data) draw(data); });
    add(main, headRow(t("rates_title"), refreshButton), board,
      section(t("converter"), card(derivedNotice, h("div", { class: "row convert-row" }, amountInput, codes, swapButton), result,
        h("p", { class: "muted small" }, t("rates_calc_note")))),
      section(t("history_title"), card(rateHistory())), about);
    if (saved) draw(saved);
    if (!saved || rateDataStale(saved) || now() - Number(saved.at) > Number(saved.refresh_seconds || 300)) refresh();
    watchVisibleRates(board);
  },
};

function weatherIcon(code, isDay = 1) {
  code = Number(code);
  if (code === 0 || code === 1) {
    if (isDay === 1 || isDay === true) return "sun";
    if (isDay === 0 || isDay === false) return "moon";
    return "info"; // Forecast did not say whether it is day or night.
  }
  if (code === 45 || code === 48) return "cloudfog";
  if (code >= 95) return "cloudstorm";
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "cloudsnow";
  if ((code >= 51 && code <= 67) || (code >= 80 && code <= 82)) return "cloudrain";
  return "weather";
}

function weatherValue(value, suffix = "") {
  return value === null || value === undefined ? "—" : `${fmtNumber(value, 1)}${suffix}`;
}

// Saved forecasts remain readable in either language, even offline. Older
// snapshots may contain only one description and keep that as a safe fallback.
function weatherDescription(item) {
  const descriptions = item && item.descriptions;
  const translated = descriptions && descriptions[lang()];
  return typeof translated === "string" && translated ? translated : String((item && item.description) || "");
}

VIEWS.weather = {
  tab: "apps",
  title: () => t("tile_weather"),
  render(main) {
    const selected = openingNoticeKey && activeNoticeId ? store.get("notices", []).find((item) => item.id === activeNoticeId) : null;
    const selectedMemory = selected && resultMemoHas(openingNoticeKey);
    const selectedSaved = selected && !selectedMemory ? savedResult(openingNoticeKey) : null;
    const selectedRecord = selected && (selectedMemory || selectedSaved) ? {
      data: selectedMemory ? memo.get(openingNoticeKey) : selectedSaved.data,
      error: selectedMemory ? resultMemoErrors.get(openingNoticeKey) : selectedSaved.error,
    } : null;
    const box = h("div", { class: "stack weather-result" });
    const settings = h("div", { class: "card stack weather-settings" });
    const savedCities = store.get("cities", []);
    const cities = Array.isArray(savedCities)
      ? savedCities.filter((city) => typeof city === "string" && city.trim())
      : [];
    let sequence = 0;
    const drawSettings = () => {
      const home = weatherHome();
      const toggle = h("button", { class: "btn small", type: "button" }, t(home.auto ? "weather_auto_disable" : "weather_auto_enable"));
      toggle.disabled = !home.city;
      toggle.addEventListener("click", async () => {
        toggle.disabled = true;
        try {
          const result = await bridge.call("weather_settings", { do: "auto", on: !home.auto });
          saveWeatherHome(result);
          toast(t("weather_setting_saved"), "ok");
        } catch (error) { if (!error.cancelled) toast(error.message, "bad"); }
        finally { toggle.disabled = false; }
      });
      fill(settings, h("div", { class: "row between wrap" },
        h("div", { class: "stack grow" }, h("b", {}, home.city ? t("weather_default_city", { city: home.city }) : t("weather_choose_city_first")),
          h("small", { class: "muted" }, t(home.auto ? "weather_auto_on" : "weather_auto_off"))), toggle),
        h("small", { class: "muted" }, t("weather_auto_detail")));
    };
    const draw = (data) => {
      const current = data.current || {};
      const candidates = data.candidates || [];
      const home = weatherHome();
      const last = validWeatherLast(home.last) && home.last.data.query === data.query &&
        Number(home.last.data.place.id) === Number(data.place.id) ? home.last : null;
      const isDefault = home.city === data.query && Number(home.place_id) === Number(data.place.id);
      const chooseDefault = h("button", { class: "btn small", type: "button", disabled: isDefault || !!(last && last.local_only) },
        t(isDefault ? "weather_is_default" : "weather_use_default"));
      chooseDefault.addEventListener("click", async () => {
        chooseDefault.disabled = true;
        try {
          const result = await bridge.call("weather_settings", { do: "use_last", city: data.query, place_id: Number(data.place.id) });
          saveWeatherHome(result);
          if (box.isConnected) draw(data);
          toast(t("weather_default_saved"), "ok");
        } catch (error) { if (!error.cancelled) toast(error.message, "bad"); }
        finally { chooseDefault.disabled = false; }
      });
      const daily = (data.days || []).map((day) => {
        const date = new Date(day.date + "T12:00:00");
        return h("div", { class: "weather-day" },
          h("small", {}, Number.isNaN(date.getTime()) ? day.date : date.toLocaleDateString(lang(), { weekday: "short", day: "numeric" })),
          icon(weatherIcon(day.code)), h("small", { class: "weather-desc" }, weatherDescription(day)),
          h("b", {}, `${weatherValue(day.high, "°")} / ${weatherValue(day.low, "°")}`),
          h("small", {}, `${weatherValue(day.rain, "%")} ${t("weather_rain")}`));
      });
      fill(box,
        candidates.length > 1 ? h("label", { class: "stack small" }, t("weather_places"),
          select(String(data.place.id), candidates.map((item) => [String(item.id), item.label]), (value) => run(data.query, Number(value))),
          h("small", { class: "muted" }, t("weather_choose"))) : null,
        h("div", { class: "weather-hero" },
          h("div", { class: "weather-sky" }, icon(weatherIcon(current.code, current.is_day_known === false ? null : (current.is_day ?? null)), "weather-art")),
          h("div", { class: "weather-place" }, h("small", {}, data.place.label),
            h("div", { class: "weather-temp" }, weatherValue(current.temp, "°")),
            h("b", {}, weatherDescription(current)), h("small", {}, `${t("weather_feels")} ${weatherValue(current.feels, "°C")}`)),
          h("div", { class: "weather-stats" },
            h("span", {}, icon("drop"), h("small", {}, t("weather_humidity")), h("b", {}, weatherValue(current.humidity, "%"))),
            h("span", {}, icon("wind"), h("small", {}, t("weather_wind")), h("b", {}, weatherValue(current.wind, " km/h"))),
            h("span", {}, icon("cloudrain"), h("small", {}, t("weather_rain")), h("b", {}, weatherValue(current.precipitation, " mm"))))),
        h("small", { class: "muted" }, t("weather_observed", { time: `${data.as_of || "—"}${data.timezone ? " · " + data.timezone : ""}` })),
        last ? h("small", { class: "muted" }, t("weather_banner_saved"), " · ", fmtTime(last.at)) : null,
        last && last.local_only ? h("p", { class: "note warn", role: "status" }, t("weather_local_only")) : null,
        chooseDefault,
        daily.length ? section(t("weather_forecast"), h("div", { class: "weather-days" }, daily)) : null,
        h("small", { class: "muted" }, t("weather_source")));
    };
    const run = async (city, placeId = 0) => {
      const ticket = ++sequence;
      remember("cities", city, 6);
      delete box.dataset.resultId; delete box.dataset.noticeId;
      fill(box, loading());
      let rid = "";
      try {
        const request = bridge.request("weather", { city, place_id: placeId },
          { kind: "weather-result", category: "apps", target: { view: "weather", params: {} } });
        if (!request.id) throw new Error(request.error || t("request_big"));
        rid = request.id;
        latestWeatherId = request.id;
        store.set("weather.latest", request.id);
        const data = await request.promise;
        if (box.isConnected && ticket === sequence) { draw(data); renderedResult(box, rid); }
      } catch (error) {
        if (box.isConnected && ticket === sequence && !error.cancelled) {
          const last = weatherHome().last;
          if (validWeatherLast(last)) {
            draw(last.data);
            box.prepend(h("p", { class: "note warn", role: "status" }, error.message));
          } else fill(box, failure(error.message, () => run(city, placeId)));
          renderedResult(box, rid);
        }
      }
    };
    bus.on("weather_result", ({ data, error, rid }) => {
      if (!box.isConnected) return;
      if (error) {
        const last = weatherHome().last;
        if (validWeatherLast(last)) { draw(last.data); box.prepend(h("p", { class: "note warn", role: "status" }, error)); }
        else fill(box, failure(error));
      } else if (data) draw(data);
      renderedResult(box, rid);
    });
    bus.on("weather_home", () => {
      drawSettings();
      const last = weatherHome().last;
      if (!sequence && validWeatherLast(last)) draw(last.data);
    });
    drawSettings();
    add(main, askBox({ placeholder: t("weather_placeholder"), value: weatherHome().city || cities[0] || "", onsubmit: run, iconName: "weather", label: t("weather_find") }),
      h("div", { class: "chips" }, cities.map((city) => h("button", { class: "chip", onclick: () => run(city) }, city))), box, settings);
    const last = weatherHome().last;
    if (selectedRecord && !selectedRecord.error && selectedRecord.data) draw(selectedRecord.data);
    else if (validWeatherLast(last)) draw(last.data);
    else add(box, empty(t("weather_none"), "weather"));
    if (selected) {
      if (!selectedRecord) fill(box, failure(t("notification_expired")));
      else if (selectedRecord.error) box.prepend(h("p", { class: "note warn", role: "status" }, selectedRecord.error));
      renderedResult(box, selected.resultId, selected.id);
    } else {
      const previousError = store.get("weather.error", "");
      if (previousError) box.prepend(h("p", { class: "note warn", role: "status" }, previousError));
      const pendingWeather = latestWeatherId;
      if (pendingWeather && bridge.pending()[pendingWeather]) box.prepend(loading(t("searching")));
    }
  },
};

const TOPICS = [ "topic_world", "topic_tech", "topic_sports", "topic_economy", "topic_science"];

VIEWS.news = {
  tab: "apps",
  title: () => t("tile_news"),
  render(main, params) {
    const box = h("div", { class: "stack" });
    const run = (q) => swap("news", { q });
    add(main, askBox({ placeholder: t("news_placeholder"), value: params.q || "", onsubmit: run, iconName: "news" }),
      h("div", { class: "chips" }, TOPICS.map((key) => h("button", { class: `chip ${params.q === t(key) ? "on" : ""}`, onclick: () => run(t(key)) }, t(key)))), box);
    const q = params.q || t("topic_world");
    fetchView(box, "search", { q, engine: "news" }, (data) => fill(box, ...resultList(data)), { label: t("searching") });
  },
};

const LANGS = ["es", "en", "pt", "fr", "it", "de", "ru", "zh-CN", "ja", "ko", "ar", "hi", "tr", "nl", "pl", "uk", "sv", "el", "he", "ca", "ro", "vi", "id"];

function langName(code) {
  try {
    const names = new Intl.DisplayNames([lang()], { type: "language" });
    const name = names.of(code);
    return name.charAt(0).toLocaleUpperCase(lang()) + name.slice(1);
  } catch (error) {
    return code.toUpperCase();
  }
}

VIEWS.translate = {
  tab: "apps",
  title: () => t("tile_translate"),
  render(main) {
    let source = store.get("tr.source", "auto");
    let target = store.get("tr.target", lang() === "es" ? "en" : "es");
    const selected = openingNoticeKey && activeNoticeId ? store.get("notices", []).find((item) => item.id === activeNoticeId) : null;
    const selectedMemory = selected && resultMemoHas(openingNoticeKey);
    const selectedSaved = selected && !selectedMemory ? savedResult(openingNoticeKey) : null;
    const selectedRecord = selected && (selectedMemory || selectedSaved) ? {
      data: selectedMemory ? memo.get(openingNoticeKey) : selectedSaved.data,
      error: selectedMemory ? resultMemoErrors.get(openingNoticeKey) : selectedSaved.error,
      rid: selected.resultId, noticeId: selected.id,
    } : null;
    const area = autosize(h("textarea", { class: "input", rows: 4, placeholder: t("translate_placeholder"), "aria-label": t("translate_placeholder"), value: store.get("tr.text", "") }));
    const output = h("div", { class: "card translation" }, h("p", { class: "muted" }, t("translate_hint")));
    const pickers = h("div", { class: "row lang-row" });
    const drawPickers = () => fill(pickers,
      select(source, [["auto", t("detect")], ...LANGS.map((code) => [code, langName(code)])], (value) => { source = value; store.set("tr.source", value); }, t("translate_source")),
      iconButton("swap", t("swap"), () => {
        if (source === "auto") return;
        [source, target] = [target, source];
        store.set("tr.source", source);
        store.set("tr.target", target);
        drawPickers();
      }),
      select(target, LANGS.map((code) => [code, langName(code)]), (value) => { target = value; store.set("tr.target", value); }, t("translate_target")));
    const showTranslation = (record) => {
      if (!record) return;
      if (record.error) fill(output, failure(record.error));
      else {
        const data = record.data;
        if (!data) return;
        fill(output, h("p", { class: "translated" }, data.text),
          data.provider === "Apertium (beta)" ? h("p", { class: "muted small" }, t("translate_apertium_note")) : null,
          h("div", { class: "row between" }, h("small", { class: "muted" }, [data.detected && data.detected !== "auto" ? t("detected", { name: langName(data.detected) }) : "", data.provider ? t("translate_provider", { name: data.provider }) : ""].filter(Boolean).join(" · ")),
            iconButton("copy", t("copy"), () => copyText(data.text), "tiny")));
      }
      renderedResult(output, record.rid, record.noticeId);
    };
    const run = async (button) => {
      const text = area.value.trim();
      if (!text) return;
      if (text.length > 4500) { toast(t("translate_limit"), "bad"); return; }
      if (button.disabled) return;
      store.set("tr.text", text);
      button.disabled = true;
      button.classList.add("busy");
      delete output.dataset.resultId; delete output.dataset.noticeId;
      fill(output, loading(t("translating")));
      let rid = "";
      try {
        const request = bridge.request("translate", { text, source, target },
          { kind: "translate-result", category: "apps", target: { view: "translate", params: {} } });
        if (!request.id) throw new Error(request.error || t("request_big"));
        rid = request.id;
        latestTranslationId = rid;
        store.set("tr.latest", rid);
        const data = await request.promise;
        if (output.isConnected && latestTranslationId === rid) showTranslation({ data, rid });
      } catch (error) {
        if (output.isConnected && (!rid || latestTranslationId === rid) && !error.cancelled) fill(output, failure(error.message));
      } finally {
        if (!rid || latestTranslationId === rid) { button.disabled = false; button.classList.remove("busy"); }
      }
    };
    const button = h("button", { class: "btn primary", onclick: () => run(button) }, icon("translate"), t("translate"));
    bus.on("translate_result", (record) => {
      if (!output.isConnected) return;
      button.disabled = false; button.classList.remove("busy"); showTranslation(record);
    });
    drawPickers();
    const pendingTranslation = latestTranslationId;
    if (selectedRecord) showTranslation(selectedRecord);
    else if (selected) { fill(output, failure(t("notification_expired"))); renderedResult(output, "", selected.id); }
    else if (pendingTranslation && bridge.pending()[pendingTranslation]) {
      button.disabled = true; button.classList.add("busy"); fill(output, loading(t("translating")));
    } else showTranslation(store.get("tr.result", null));
    add(main, card(pickers, area, h("div", { class: "row between" }, h("small", { class: "muted" }, t("translate_note")), button)), contextHelp(t("translate_privacy") + " " + t("translate_limit")), output);
  },
};

const UTILITIES = [
  ["convert", "swap", "util_convert", "util_convert_hint", "emerald"],
  ["time", "clock", "util_time", "util_time_hint", "blue"],
  ["calc", "tools", "util_calc", "util_calc_hint", "amber"],
];

VIEWS.tools = {
  tab: "apps", title: () => t("tile_tools"),
  render(main, params) {
    const definition = UTILITIES.find(item => item[0] === params.tool);
    if (!definition && !window.LocalUtilities) {
      // Local utilities (and the QR encoder they use) parse on first open.
      add(main, h("p", { class: "empty small" }, t("loading")));
      Promise.all([ensureScript("utilities.js"), ensureScript("qr.js")]).then(() => {
        if (current.view !== "tools" || !main.isConnected) return;
        fill(main);
        VIEWS.tools.render(main, params);
      }).catch(() => {
        if (main.isConnected) fill(main, h("p", { class: "note bad" }, t("view_failed_body")));
      });
      return;
    }
    if (String(params.tool || "").startsWith("local:")) {
      add(main, window.LocalUtilities.mount(params.tool.slice(6))); return;
    }
    if (!definition) {
      add(main, window.LocalUtilities.mount(),
        section(lang() === "en" ? "Bot tools" : "Con el bot",
          h("div", { class: "utility-grid", "data-count": String(UTILITIES.length) }, UTILITIES.map(([name, glyph, title, hint, tone]) =>
            h("button", { class: "card utility-tile", "data-tone": tone, onclick: () => go("tools", { tool: name }) }, icon(glyph), h("b", {}, t(title)), h("small", { class: "muted" }, t(hint)))))));
      return;
    }
    const [name, glyph, title, hint] = definition, box = h("div", { class: "utility-output" });
    add(main, h("section", { class: "card utility-workspace" }, h("h2", {}, icon(glyph), t(title)), h("p", { class: "muted" }, t(hint)),
      askBox({ placeholder: t(hint), value: params.arg || "", onsubmit: value => toolResult(box, name, value), iconName: glyph }), box));
    const last = params.arg ? { args: { name, arg: params.arg } } : store.get("tool.last", null);
    if (last?.args?.name === name) {
      current.params = { tool: name, arg: last.args.arg };
      const key = "tool" + JSON.stringify(last.args);
      if (resultMemoHas(key) || savedResult(key) || resultPending(key)) fetchView(box, "tool", last.args, data => fill(box, card(rich(data.text, hooksFor()))));
    }
  },
};

async function resend(id, part) {
  try {
    const reply = await bridge.call("queue", { do: "resend", id, part });
    setJobs(reply.jobs);
    toast(reply.message || t("done"), "ok");
  } catch (error) {
    if (!error.cancelled) toast(error.message, "bad");
  }
}

// ---------------------------------------------------------------------------
// Downloads.
// ---------------------------------------------------------------------------
const FINAL = ["done", "failed", "cancelled"];

async function queueOp(action, id, button) {
  if (button) button.classList.add("busy");
  try {
    const reply = await bridge.call("queue", { do: action, id });
    setJobs(reply.jobs);
    if (reply.message) toast(reply.message, "ok");
  } catch (error) {
    if (!error.cancelled) toast(error.message, "bad");
  } finally {
    if (button) button.classList.remove("busy");
  }
}

function resendSheet(job) {
  openSheet(t("act_resend"), [h("p", { class: "muted small" }, t("resend_hint")),
    h("div", { class: "chips" }, Array.from({ length: job.parts }, (unused, index) =>
      h("button", { class: "chip big", onclick: () => { closeSheet(); resend(job.id, index + 1); } }, String(index + 1))))]);
}

function jobCard(job) {
  const maintenancePause = !!(cache.maintenance_notice && cache.maintenance_notice.active && !FINAL.includes(job.status));
  const tool = (name, label, action) => {
    const button = h("button", { class: "chip action", onclick: () => queueOp(action, job.id, button) }, icon(name), label);
    return button;
  };
  const hasBytes = ["queued", "downloading", "packing"].includes(job.status) && job.size && (job.done || job.status === "downloading");
  const progress = hasBytes ? [bar(job.done, job.size), h("small", { class: "muted" }, `${fmtSize(job.done)} / ${fmtSize(job.size)}`)]
    : job.status === "sending" && job.parts ? [bar(job.delivered, job.parts), h("small", { class: "muted" }, t("parts_sent", { n: job.delivered, m: job.parts }))]
      : job.status === "queued" || job.status === "packing" ? [bar(0, 0, "indeterminate")] : [];
  const when = fmtTime(job.created); const meta = [job.size ? fmtSize(job.size) : "", job.parts > 1 ? t("parts_n", { n: job.parts }) : "", job.parts > 1 ? formatLabel(job.format) : "", when !== "—" ? when : ""];
  return h("article", { class: `card job ${job.status}`, "data-job-id": String(job.id) },
    h("div", { class: "row" }, h("span", { class: "job-icon" }, icon(job.kind === "video" ? "video" : job.kind === "audio" ? "audio" : "file")),
      h("div", { class: "grow" }, h("b", { class: "clamp" }, plain(job.title)), h("small", { class: "muted" }, meta.filter(Boolean).join(" · "))),
      h("span", { class: `status s-${(maintenancePause || (job.hold && !FINAL.includes(job.status))) ? "paused" : job.status}` },
        maintenancePause ? t("status_maintenance") : job.hold && !FINAL.includes(job.status) ? t("status_paused") : job.delivery_method === "link" && job.status === "packing" ? (lang() === "en" ? "Transferring" : "Transfiriendo") : t("status_" + job.status))),
    ...progress,
    job.error ? h("p", { class: "note bad" }, icon("alert"), plain(job.error)) : null,
    job.warning ? h("p", { class: "note warn" }, icon("info"), plain(job.warning)) : null,
    h("div", { class: "chips" },
      !maintenancePause && !FINAL.includes(job.status) ? (job.hold ? (job.can_resume === false ? null : tool("play", t("resume"), "resume")) : tool("pause", t("pause"), "pause")) : null,
      !maintenancePause && !FINAL.includes(job.status) ? tool("close", t("cancel"), "cancel") : null,
      job.status === "failed" || job.status === "cancelled" ? tool("refresh", t("retry"), "retry") : null,
      job.result_link ? h("button", { class: "chip action", onclick: () => copyText(job.result_link) }, icon("copy"), lang() === "en" ? "Copy" : "Copiar") : null,
      /^https:\/\//i.test(job.result_link || "") ? h("a", { class: "chip action", href: job.result_link, target: "_blank", rel: "noopener noreferrer" }, icon("web"), lang() === "en" ? "Open" : "Abrir") : null,
      job.status === "done" && job.parts > 0 ? h("button", { class: "chip action", onclick: () => resendSheet(job) }, icon("send"), t("act_resend")) : null,
      ["ready", "done"].includes(job.status) && job.parts > 0 ? h("button", { class: "chip action", onclick: () => go("downloads", { section: "kit", jobId: String(job.id), jobName: niceName(job.title, `Descarga ${job.id}`) }) }, icon("folder"), t("kit_import_job")) : null));
}

function downloadPanel(main) {
    const input = field({ type: "url", placeholder: t("download_placeholder"), enterkeyhint: "go" });
    const list = h("div", { class: "stack" });
    const url = () => {
      const value = input.value.trim();
      if (!isUrl(value)) {
        toast(t("invalid_url"), "bad");
        return "";
      }
      return normalUrl(value);
    };
    const start = (kind) => () => {
      const target = url();
      if (!target) return;
      if (kind === "video" || kind === "audio") qualitySheet(kind, target);
      else runAction(kind, target);
    };
    // Keep a bounded status snapshot in each notice so an evicted job is not
    // silently acknowledged without showing its outcome or explaining its loss.
    const noticeSnapshots = new Map();
    const draw = () => {
      const jobs = cache.jobs.slice().reverse();
      for (const item of store.get("notices", [])) {
        if (!item.unread || !item.target || item.target.view !== "downloads" || ((item.target.params || {}).section || "downloads") !== "downloads") continue;
        const snapshot = item.job;
        const present = snapshot && jobs.some((job) => String(job.id) === snapshot.id && job.status === snapshot.status &&
          (!snapshot.error || plain(job.error).slice(0, 5000) === snapshot.error));
        if (!present) noticeSnapshots.set(item.id, item);
      }
      const archived = [...noticeSnapshots.values()].map((item) => h("article", { class: "card stack", role: "status", "data-notice-id": item.id },
        h("b", {}, item.text), item.job && item.job.error ? h("p", { class: "note bad" }, item.job.error) : null,
        item.job && item.job.warning ? h("p", { class: "note warn" }, item.job.warning) : null,
        h("small", { class: "muted" }, t("notification_job_missing"))));
      fill(list, ...archived, ...(jobs.length ? jobs.map(jobCard) : archived.length ? [] : [empty(t("jobs_none"), "downloads")]));
    };
    bus.on("notices", draw);
    const refresh = iconButton("refresh", t("refresh"), () => queueOp("", "", refresh));
    add(main,
      card(h("div", { class: "search-field" }, icon("link"), input),
        h("div", { class: "chips" },
          h("button", { class: "chip action", onclick: start("download") }, icon("file"), t("dl_file")),
          linkDeliveryAvailable() ? h("button", { class: "chip action delivery-link", onclick: () => { const value = url(); if (value) runAction("download", value, 0, "", "link"); } }, icon("link"), lang() === "en" ? "Upload to s3" : "Subir a s3") : null,
          h("button", { class: "chip action", onclick: start("video") }, icon("video"), t("act_video")),
          h("button", { class: "chip action", onclick: start("audio") }, icon("audio"), t("act_audio")),
          h("button", { class: "chip action", onclick: start("info") }, icon("info"), t("act_info")))),
      section(null, headRow(t("queue"), refresh, iconButton("trash", t("clear_done"), () => queueOp("clear", ""))), list),
      null);
    draw();
    return draw;
}

VIEWS.downloads = {
  title: () => t("tab_downloads"),
  render(main, params) {
    const body = h("div", { class: "stack" });
    const chosen = ["links", "kit"].includes(params.section) ? params.section : "downloads";
    let pendingJob = { ...(params.jobId ? { jobId: params.jobId, jobName: params.jobName } : {}), openJoin: !!params.openJoin };
    let drawJobs = null;
    ["jobs", "maintenance"].forEach((kind) => bus.on(kind, () => { if (drawJobs) drawJobs(); }));
    const draw = (which) => {
      if (typeof FileKitUI !== "undefined") FileKitUI.stop();
      const kitOptions = which === "kit" ? pendingJob : {};
      if (which === "kit") pendingJob = {};
      current.params = { section: which };
      drawJobs = null;
      fill(body);
      if (which === "links") VIEWS.links.render(body);
      else if (which === "kit" && typeof FileKitUI === "undefined") {
        // Filekit + its crypto (~170 KB) parse only when the tab first opens.
        fill(body, h("p", { class: "empty small" }, t("loading")));
        Promise.all(["filekit-path.js", "vendor/noble/filekit-crypto.js", "filekit.js"]
          .map((src) => ensureScript(src))).then(() => {
          if (!body.isConnected || current.view !== "downloads"
              || (current.params || {}).section !== "kit") return;
          fill(body);
          FileKitUI.render(body, kitOptions);
        }).catch(() => {
          if (body.isConnected) fill(body, h("p", { class: "note bad" }, t("view_failed_body")));
        });
      }
      else if (which === "kit") FileKitUI.render(body, kitOptions);
      else drawJobs = downloadPanel(body);
    };
    const tabs = segmented(chosen, [["downloads", t("downloads_section"), "downloads"], ["kit", t("kit_title"), "folder"], ["links", t("links_section"), "links"]], draw);
    tabs.classList.add("download-tabs");
    add(main, tabs, body);
    draw(chosen);
  },
};

// ---------------------------------------------------------------------------
// Settings, health and administration.
// ---------------------------------------------------------------------------
async function saveSetting(key, value, row) {
  row.classList.add("saving");
  try {
    cache.settings = await bridge.call("settings", { set: { [key]: value } });
    saveCache();
    toast(t("saved"), "ok");
  } catch (error) {
    if (!error.cancelled) toast(error.message, "bad");
    bus.emit("settings");
  } finally {
    row.classList.remove("saving");
  }
}

function settingRow(item) {
  const row = h("label", { class: "setting" }, h("span", { class: "grow" }, item.label));
  let control;
  if (item.kind === "choice") {
    control = select(item.value, item.choices.map((choice) => [choice.v, choice.l]), (value) => saveSetting(item.key, value, row));
  } else {
    control = field({ type: item.kind === "number" ? "number" : "text", value: item.value, min: item.min, max: item.max, inputmode: item.kind === "number" ? "numeric" : null,
      onchange: (event) => saveSetting(item.key, event.target.value.trim(), row) });
  }
  add(row, control, h("i", { class: "spinner" }));
  return row;
}

function botSettings(category = "bot") {
  const categoryFor = key => {
    if (["language"].includes(key)) return "appearance";
    if (["image_size", "ai_daily", "ai_attempt_daily", "image_daily", "code_daily", "ai_reserve"].includes(key)) return "ai";
    if (["reader_kb", "reader_images", "capture_device", "capture_quality"].includes(key)) return "navigation";
    return "bot";
  };
  const box = h("div", { class: "stack" });
  const draw = () => {
    if (!cache.settings || cache.lang !== lang()) {
      fill(box, loading());
      return;
    }
    const reset = async () => {
      if (!(await confirmBox(t("settings_reset"), t("settings_reset_q"), t("settings_reset_do")))) return;
      try {
        cache.settings = await bridge.call("settings", { reset: true });
        saveCache();
        toast(t("done"), "ok");
      } catch (error) {
        if (!error.cancelled) toast(error.message, "bad");
      }
      bus.emit("settings");
    };
    const filtered = cache.settings.map(group => ({ ...group, items: group.items.filter(item => categoryFor(item.key) === category) })).filter(group => group.items.length);
    fill(box,
      ...filtered.map((group) => h("section", { class: "card settings-group settings-group-flat" },
        h("div", { class: "settings-group-head" }, icon("settings"), h("b", { class: "grow" }, group.title)),
        h("div", { class: "settings" }, group.items.map(settingRow)))),
      cache.admin ? null : h("button", { class: "list-row", onclick: reset }, icon("refresh"), h("span", { class: "grow" }, t("settings_reset")), icon("next")));
  };
  bus.on("settings", draw);
  draw();
  if (cache.lang !== lang()) hello(true);
  return box;
}

function mountGroupSettings(main) {
  const es = lang() !== "en";
  add(main, card(
    h("div", { class: "row" },
      h("span", { class: "space-icon", "data-tone": "shield" }, icon("shield")),
      h("div", { class: "grow" },
        h("b", {}, es ? "Solo chats privados" : "Private chats only"),
        h("p", { class: "muted small" }, t("groups_private_only")))),
    h("p", { class: "small" }, es
      ? "Conversa y comparte ayuda con otros miembros en el Grupo de Ayuda."
      : "Talk and share help with other members in Help Group."),
    h("div", { class: "row wrap tight" },
      h("button", { class: "btn primary small", onclick: () => go("community") }, icon("chatDots"), " ", t("tile_community")),
      h("button", { class: "btn ghost small", onclick: () => go("feedback") }, icon("info"), " ", t("feedback_send")))));
}

function clearKeys(prefix) {
  Object.keys(localStorage).filter((key) => key.startsWith("mf." + prefix)).forEach((key) => localStorage.removeItem(key));
}

// The saved-books library lives in IndexedDB (books.js), outside mf.*:
// a "delete all local data" that skipped it left originals and extracted
// text behind. Keep this name in sync with DB_NAME in books.js.
const BOOK_LIBRARY_DBS = ["michiflin-reading-library-v1"];
function deleteBookLibrary() {
  // No IndexedDB at all means no library could ever have been stored.
  if (typeof indexedDB === "undefined") return Promise.resolve(true);
  if (!indexedDB.deleteDatabase) return Promise.resolve(false);
  return Promise.all(BOOK_LIBRARY_DBS.map((name) => new Promise((resolve) => {
    let settled = false;
    const done = (ok) => { if (!settled) { settled = true; resolve(ok); } };
    let request;
    try { request = indexedDB.deleteDatabase(name); }
    catch (_) { done(false); return; }
    request.onsuccess = () => done(true);
    request.onerror = () => done(false);
    // Blocked means another connection is still open; the deletion stays
    // queued in the browser and completes when it closes, but do not hang
    // the wipe (or claim success) waiting for it.
    request.onblocked = () => setTimeout(() => done(false), 4000);
  }))).then((results) => results.every(Boolean)).catch(() => false);
}

// Complete local wipe: every mf.* record (chats, history, notices, result
// cache, Coder project, community draft, saved queries, weather/rates,
// tour/changelog marks...) and the IndexedDB book library, except
// preferences and the bridge state that keeps in-flight requests resumable
// and deduplicated (pending, serial, botSession, intents, floors).
// Nothing is sent to or deleted on the bot. Returns false when the book
// library could not be deleted, so the caller does not toast success.
async function wipeAllLocal() {
  const keep = new Set(["mf.prefs", "mf.pending", "mf.serial", "mf.botSession", "mf.intents", "mf.floors"]);
  Object.keys(localStorage)
    .filter((key) => key.startsWith("mf.") && !keep.has(key))
    .forEach((key) => localStorage.removeItem(key));
  try { sessionStorage.clear(); } catch (_) {}
  memo.clear(); resultMemoTimes.clear(); resultMemoErrors.clear();
  imageFailureMemory.length = 0;
  latestTranslationId = ""; latestWeatherId = "";
  for (const key of Object.keys(cache)) delete cache[key];
  Object.assign(cache, { version: "", admin: false, models: null, health: null,
    settings: null, jobs: [], maintenance_notice: null, update_notice: null, lang: "", at: 0, quota: null });
  const booksDeleted = await deleteBookLibrary();
  bus.emit("notices");
  render();
  hello(true);
  if (!booksDeleted) toast(t("wipe_books_failed"), "bad");
  return booksDeleted;
}

VIEWS.settings = {
  title: () => t("tab_settings"),
  render(main, params = {}) {
    const appRow = (label, control) => {
      // The visible setting name also labels its select or tab group for VoiceOver.
      if (control) control.setAttribute("aria-label", label);
      return h("div", { class: "setting" }, h("span", { class: "grow" }, label), control);
    };
    const wipe = (title, work, question = "") => h("button", { class: "list-row", onclick: async () => {
      if (await confirmBox(title, question || t("wipe_q"), t("delete"))) {
        if (await work() !== false) toast(t("done"), "ok");
      }
    } }, icon("trash"), h("span", { class: "grow" }, title), icon("next"));
    const modes = h("div", { class: "mode-grid" });
    add(main,
      section(t("set_app"), h("div", { class: "card settings" },
        appRow(t("set_language"), select(prefs.lang, [["auto", t("lang_auto")], ["es", "Español"], ["en", "English"]], (value) => {
          prefs.lang = value;
          savePrefs();
          const apply = () => { applyLook(); chrome(); render(); };
          ensureLanguage(lang()).then(apply).catch(apply);
        })),
        appRow(t("set_theme"), segmented(prefs.theme, [["system", t("theme_system")], ["light", t("theme_light")], ["dark", t("theme_dark")]], (value) => {
          prefs.theme = value;
          savePrefs();
          applyLook();
        })),
        h("div", { class: "setting look-setting" }, h("span", { class: "grow" }, t("set_style")),
          swatchGroup(prefs.style, VISUAL_STYLES.map((style) =>
            [style, t("style_" + style), stylePreview(style)]), (value) => {
            prefs.style = value;
            savePrefs();
            applyLook();
          }, t("set_style"), "look-grid")),
        h("div", { class: "setting look-setting" }, h("span", { class: "grow" }, t("set_accent")),
          swatchGroup(prefs.accent, [["style", t("accent_style")], ["teal", t("accent_teal")],
            ["violet", t("accent_violet")], ["blue", t("accent_blue")], ["rose", t("accent_rose")]]
            .map(([key, name]) => [key, name, accentPreview(key)]), (value) => {
            prefs.accent = value;
            savePrefs();
            applyLook();
          }, t("set_accent"), "accent-row")),
        h("small", { class: "style-hint" }, t("style_hint")),
        appRow(t("set_engine"), select(searchEngine(prefs.engine), ENGINES.map((key) => [key, t("engine_" + key)]), (value) => {
          prefs.engine = value;
          savePrefs();
        })))),
      botSettings(),
      section(t("more"), h("div", { class: "card list" },
        cache.admin ? h("button", { class: "list-row", onclick: () => go("admin") }, icon("shield"), h("span", { class: "grow" }, t("tile_admin")), icon("next")) : null,
        h("button", { class: "list-row", onclick: () => go("changelog") }, icon("info"),
          h("span", { class: "grow" }, lang() === "en" ? "Version history" : "Historial de versiones"),
          h("span", { class: "chip subtle" }, `v${cache.version || APP_VERSION} · ${shortMiniappVersion(cache.release)}`), icon("next")),
        h("button", { class: "list-row", onclick: () => go("feedback") }, icon("chatDots"), h("span", { class: "grow" }, t("feedback_send")), icon("next")),
        h("button", { class: "list-row", onclick: () => openOnboarding(true) }, icon("apps"), h("span", { class: "grow" }, t("tour_again")), icon("next")),
        h("button", { class: "list-row", onclick: () => go("help") }, icon("help"), h("span", { class: "grow" }, t("help_title")), icon("next")),
        h("button", { class: "list-row", onclick: () => hello(true) }, icon("refresh"), h("span", { class: "grow" }, t("sync")), icon("next")))),
      foldSection(t("sync_title"), h("div", { class: "card" }, syncTools())),
      foldSection(t("set_data"), h("div", { class: "card list" },
        h("p", { class: "muted small" }, t("storage_usage", {
          used: fmtSize(store.usage(true) * 2), budget: fmtSize(store.BUDGET * 2) })),
        wipe(t("wipe_chats"), () => clearKeys("chat.")),
        wipe(t("wipe_images"), () => { imageFailureMemory.length = 0; store.del("img.errors"); store.del("img.delivery"); }),
        wipe(t("wipe_history"), () => { store.set("visited", []); store.set("recent", []); store.set("notices", []); store.del(RESULT_CACHE_KEY); store.del("tr.result"); store.del("tool.last"); store.del("img.errors"); imageFailureMemory.length = 0; memo.clear(); resultMemoTimes.clear(); resultMemoErrors.clear(); bus.emit("notices"); }),
        wipe(t("wipe_all"), () => wipeAllLocal(), t("wipe_all_q")))),
      foldSection(t("about_title"), card(
        h("div", { class: "row wrap" }, icon("apps"), h("b", {}, "Michiflin AI"),
          h("span", { class: "chip subtle" }, `Bot v${cache.version || APP_VERSION}`),
          h("span", { class: "chip subtle" }, `App ${shortMiniappVersion(cache.release)}`)),
        h("small", { class: "muted cl-tag" }, `${cache.release || APP_MINIAPP_RELEASE}${cache.build ? " · " + cache.build : ""}`),
        h("p", { class: "muted small" }, t("about_body")),
        h("button", { class: "btn ghost", onclick: () => go("changelog") }, icon("info"), lang() === "en" ? "View version history" : "Ver historial de versiones"),
        h("button", { class: "btn ghost", onclick: () => openLiveAddress("https://github.com/YosvanyAlain/michiflin-ai") }, icon("web"), t("about_repository")),
        h("details", { class: "context-help" }, h("summary", {}, icon("user"), h("span", {}, t("about_collaborate")), icon("down", "caret")),
          h("p", { class: "muted small" }, t("about_support"))))));
    const es = lang() !== "en", nodes = [...main.children];
    const link = (glyph, label, view, args = {}) => h("button", { class: "list-row", onclick: () => go(view, args) }, icon(glyph), h("span", { class: "grow" }, label), icon("next"));
    const engine = nodes[0].querySelectorAll(".setting")[4];
    const aiSettings = card(h("h3", {}, es ? "Preferencias de IA" : "AI preferences"),
      appRow(es ? "Modo del agente" : "Agent mode", select(prefs.agentMode || "agent", [["agent", t("agent")], ["smart_agent", "Michiflin Smart Agent"]], value => { prefs.agentMode = value; savePrefs(); })),
      appRow(es ? "Modelo de imagen preferido" : "Preferred image model", select(prefs.imageModel || "", [["", t("img_auto")], ...((cache.models?.images) || []).map(item => [item.key, item.label])], value => { prefs.imageModel = value; savePrefs(); })),
      link("shield", t("personal_title"), "personal_ai"), link("ai", t("models"), "ai"));
    const cacheSettings = card(h("p", { class: "muted small" }, es ? "La biblioteca busca archivos descargables en catálogos públicos." : "The library searches public catalogues for downloadable files."),
      h("button", { class: "btn ghost", onclick: async () => {
        if (await confirmBox(t("confirm"), es ? "¿Limpiar solo catálogo y portadas?" : "Clear only catalogue and cover cache?", t("confirm"))) {
          store.del("books.query"); toast(t("done"), "ok");
        }
      } }, icon("trash"), es ? "Limpiar caché de biblioteca" : "Clear library cache"), link("book", t("tile_books"), "books"));
    const categories = [
      ["appearance", "settings", es ? "Apariencia e idioma" : "Appearance and language", [nodes[0], botSettings("appearance")]],
      ["ai", "ai", es ? "IA, modelos y APIs" : "AI, models and APIs", [aiSettings, botSettings("ai")]],
      ["navigation", "web", es ? "Búsqueda y clima" : "Search and weather", [card(engine, link("weather", t("tile_weather"), "weather")), botSettings("navigation")]],
      ["bot", "tools", es ? "Bot y descargas" : "Bot and downloads", [nodes[1]]],
      ["privacy", "shield", es ? "Privacidad y controles" : "Privacy and controls", [nodes[4]]],
      ["library", "book", es ? "Biblioteca y caché" : "Library and cache", [cacheSettings]],
      ["groups", "users", es ? "Chats y Grupo de Ayuda" : "Chats and Help Group", []],
      ["connection", "refresh", es ? "Conexión y sincronización" : "Connection and sync", [nodes[3]]],
      ["support", "help", es ? "Ayuda y administración" : "Help and administration", [nodes[2], nodes[5]]],
    ];
    const selected = categories.find(item => item[0] === params.section);
    fill(main);
    // The headline lives in the lazy changelog component: fill it in when
    // that file arrives instead of parsing 30 KB to render Settings.
    const whatsNewHeadline = h("small", { class: "muted" },
      typeof APP_CHANGELOG !== "undefined" && APP_CHANGELOG[0]
        ? (es ? APP_CHANGELOG[0].headline.es : APP_CHANGELOG[0].headline.en)
        : (es ? "Novedades del bot y la miniapp" : "Bot and miniapp news"));
    if (typeof APP_CHANGELOG === "undefined") {
      ensureScript("components/changelog.js").then(() => {
        if (whatsNewHeadline.isConnected && APP_CHANGELOG[0]) {
          whatsNewHeadline.textContent = es ? APP_CHANGELOG[0].headline.es : APP_CHANGELOG[0].headline.en;
        }
      }).catch(() => {});
    }
    if (!selected) add(main,
      h("button", { class: "card settings-whatsnew", onclick: () => go("changelog") },
        h("span", { class: "space-icon", "data-tone": "info" }, icon("info")),
        h("span", { class: "grow" },
          h("b", {}, es ? "Historial de versiones" : "Version history"),
          whatsNewHeadline),
        h("span", { class: "stack cl-badge-col" },
          h("span", { class: "chip ok" }, `Bot v${cache.version || APP_VERSION}`),
          h("span", { class: "chip subtle" }, `App ${shortMiniappVersion(cache.release)}`)),
        icon("next")),
      h("div", { class: "settings-grid" }, categories.map(([id, glyph, label]) =>
        h("button", { class: "card settings-tile", "data-setting-section": id, onclick: () => go("settings", { section: id }) }, icon(glyph), h("b", {}, label), icon("next")))));
    else {
      add(main, h("h2", {}, selected[2]), ...selected[3]);
      main.querySelectorAll("details.settings-group").forEach(node => { node.open = true; });
      main.querySelectorAll(".fold").forEach(node => { node.classList.add("open"); const head = node.querySelector(".fold-head"); if (head) head.replaceWith(h("h3", {}, head.textContent)); });
      if (selected[0] === "groups") mountGroupSettings(main);
    }
  },
};

function healthCards(data) {
  const tile = (name, label, value, extra = "") => h("div", { class: `card stat ${extra}` }, icon(name), h("small", { class: "muted" }, label), h("b", {}, value));
  const capped = data.cap_mb > 0;
  return [
    h("div", { class: "rate-grid" },
      data.restart != null ? tile("clock", t("restart_in"), restartCountdown(Number(data.restart))) : null,
      data.uptime != null ? tile("health", t("uptime"), fmtDuration(data.uptime)) : null,
      tile("downloads", t("active"), String(data.active)),
      data.queue_bytes != null ? tile("file", t("queue_size"), fmtSize(data.queue_bytes)) : null,
      data.disk_free != null ? tile("downloads", t("disk_free"), fmtSize(data.disk_free), data.disk_free < 2 * 1024 ** 3 ? "warn" : "") : null,
      tile("send", t("sent_you"), capped ? `${fmtSize(data.sent)} / ${data.cap_mb} MB` : fmtSize(data.sent))),
    capped ? bar(data.sent, data.cap_mb * 1024 * 1024) : null,
    data.tools && Object.keys(data.tools).length ? section(t("services"), h("div", { class: "card list" },
      ...[["ffmpeg", "ffmpeg"], ["7z", "7-Zip"], ["browser", t("svc_browser")], ["media", t("svc_media")]].map(([key, label]) =>
        h("div", { class: "list-row" }, icon(data.tools[key] ? "check" : "alert", data.tools[key] ? "ok" : "bad"), h("span", { class: "grow" }, label),
          h("small", { class: "muted" }, data.tools[key] ? t("svc_ok") : t("svc_missing")))),
      h("div", { class: "list-row" }, icon("search"), h("span", { class: "grow" }, t("svc_search")),
        h("small", { class: "muted" }, data.search.you ? t("used_of", { n: data.search.used, m: data.search.daily }) : t("svc_free"))))) : null,
    h("p", { class: "muted small" }, t("health_note")),
  ];
}

VIEWS.health = {
  tab: "apps",
  title: () => t("tile_health"),
  render(main) {
    const box = h("div", { class: "stack" });
    const summary = h("div", { class: "status-summary" });
    const draw = () => fill(box, ...(cache.health ? healthCards(cache.health) : [loading()]));
    const drawSummary = () => fetchView(summary, "estado", {}, (data) => {
      const liveText = (data && (data[lang()] || data.es || data.en)) || "";
      // No live estado text: fall back to the same evidence-based state as
      // the home banner, never to a cached "up to date".
      const notice = cache.maintenance_notice;
      const maintenance = !!(notice && notice.active && (!Number(notice.expires) || Number(notice.expires) > now()));
      const fallback = t("bot_status_" + bridge.linkState(maintenance).code);
      fill(summary,
        h("div", { class: "card status-brief" }, h("span", { class: "mode-icon status-color" }, icon("status")),
          h("div", { class: "grow" }, h("b", {}, t("estado_title")), h("p", { role: "status" }, liveText || fallback))));
    }, { fresh: true });
    const refresh = iconButton("refresh", t("refresh"), async () => {
      refresh.classList.add("busy");
      drawSummary();
      try {
        const started = healthClock();
        cache.health = await bridge.call("health");
        observeHealth(cache.health, started);
        saveCache();
        draw();
      } catch (error) {
        if (!error.cancelled) toast(error.message, "bad");
      } finally {
        refresh.classList.remove("busy");
      }
    });
    bus.on("health", draw);
    add(main, headRow(cache.version ? `Michiflin AI ${cache.version}` : "Michiflin AI", refresh), summary, box);
    drawSummary();
    draw();
  },
};

async function adminOp(box, args, confirmText) {
  if (confirmText && !(await confirmBox(t("tile_admin"), confirmText, t("confirm")))) return;
  try {
    const data = await bridge.call("admin", args);
    memo.set("admin{}", data);
    if (box.isConnected) {
      const scroll=document.getElementById('view'), top=scroll ? scroll.scrollTop : 0;
      const expanded=new Map([...box.querySelectorAll('details')].map(el=>[el.querySelector('summary')?.textContent,el.open]));
      drawAdmin(box, data);
      for(const el of box.querySelectorAll('details')) if(expanded.has(el.querySelector('summary')?.textContent)) el.open=expanded.get(el.querySelector('summary')?.textContent);
      if(scroll) scroll.scrollTop=top;
    }
    if (data.message) toast(data.message, "ok");
  } catch (error) {
    // Administration actions can have taken effect even if the reply was lost.
    if (box.isConnected && !error.cancelled) fill(box, failure(error.message, () => adminOp(box, {})));
  }
}

const rate = (bytes) => `${fmtSize(bytes || 0)}/s`;
const mbit = (bytes) => `${Math.round(((bytes || 0) * 8) / 1e6)} Mbit/s`;

function statTile(name, label, value, sub = "", level = "") {
  return h("div", { class: `card stat ${level}` }, icon(name), h("small", { class: "muted" }, label), h("b", {}, value), sub ? h("small", { class: "muted sub" }, sub) : null);
}

function perfSection(perf) {
  const memoryUsed = perf.memory.total - perf.memory.available;
  const diskUsedShare = perf.disk.total ? perf.disk.used / perf.disk.total : 0;
  const cores = perf.cpu.cores || 1;
  return section(t("perf_title"),
    h("div", { class: "rate-grid admin-stat-grid" },
      statTile("bolt", t("perf_cpu"), `${perf.cpu.percent}%`, t("perf_load", { a: perf.cpu.load[0], b: perf.cpu.load[1], n: cores }),
        perf.cpu.percent > 85 ? "bad" : perf.cpu.percent > 60 ? "warn" : ""),
      statTile("health", t("perf_ram"), `${fmtSize(memoryUsed)} / ${fmtSize(perf.memory.total)}`, t("perf_bot_ram", { size: fmtSize(perf.memory.bot) }),
        perf.memory.available < perf.memory.total * 0.1 ? "bad" : perf.memory.available < perf.memory.total * 0.25 ? "warn" : ""),
      statTile("downloads", t("perf_disk"), t("perf_free", { size: fmtSize(perf.disk.free) }), t("perf_jobs_disk", { size: fmtSize(perf.disk.jobs), total: fmtSize(perf.disk.total) }),
        perf.disk.free < 2 * 1024 ** 3 ? "bad" : diskUsedShare > 0.8 ? "warn" : ""),
      statTile("web", t("perf_net"), `↓ ${rate(perf.network.rx_rate)}`, `↑ ${rate(perf.network.tx_rate)}`),
      statTile("clock", t("perf_latency"), perf.latency.quick.n ? `${perf.latency.quick.median} s` : "—",
        perf.latency.work.n ? t("perf_work", { m: perf.latency.work.median, p: perf.latency.work.p90 }) : t("perf_no_work"),
        perf.latency.quick.median > 20 ? "warn" : ""),
      statTile("rates", t("perf_queue"), t("perf_queue_v", { q: perf.queue.queued, d: perf.queue.downloading, s: perf.queue.sending }),
        perf.queue.paused ? t("perf_paused") : t("perf_workers", { n: perf.queue.workers }), perf.queue.paused ? "warn" : "")),
    h("details", { class: "card admin-subfold" },
      h("summary", {}, icon("health"), h("b", { class: "grow" }, t("admin_process_details")),
        h("small", { class: "muted" }, fmtDuration(perf.process.uptime)), icon("down", "caret")),
      h("div", { class: "kv" },
        h("span", {}, t("perf_threads")), h("span", {}, String(perf.process.threads)),
        h("span", {}, t("uptime")), h("span", {}, fmtDuration(perf.process.uptime)),
        h("span", {}, t("perf_requests")), h("span", {}, t("perf_requests_v", { n: perf.latency.total, e: perf.latency.errors })),
        h("span", {}, t("sent_day")), h("span", {}, fmtSize(perf.queue.sent)),
        h("span", {}, t("queue_size")), h("span", {}, fmtSize(perf.queue.bytes)),
        h("span", {}, t("perf_traffic")), h("span", {}, `↓ ${fmtSize(perf.network.rx)} · ↑ ${fmtSize(perf.network.tx)}`))));
}

function hostSection(perf) {
  const host = perf.host;
  const rows = [
    [t("host_provider"), host.provider], [t("host_system"), host.os], [t("host_cpu"), `${perf.cpu.model} · ${perf.cpu.cores} ${t("host_cores")}`],
    [t("host_kernel"), `${host.kernel} · ${host.arch} · Python ${host.python}`], [t("host_runner"), host.runner],
    [t("host_run"), host.run ? `#${host.number || "?"} · ${host.run}${host.attempt && host.attempt !== "1" ? ` · ${t("host_attempt", { n: host.attempt })}` : ""}` : ""],
    [t("host_started"), fmtTime(host.started)], [t("restart_in"), restartCountdown(Number(host.ends))],
    [t("host_version"), host.sha ? (host.outdated ? t("host_outdated", { sha: host.sha, latest: host.latest }) : t("host_current", { sha: host.sha })) : ""],
  ].filter(([, value]) => value);
  return section(t("host_title"), h("div", { class: "card kv" }, ...rows.flatMap(([label, value]) => [h("span", {}, label), h("span", {}, value)])),
    host.outdated ? h("p", { class: "note warn" }, icon("refresh"), t("host_update_note")) : null);
}

function benchSection(box, perf) {
  const result = perf.bench || {};
  const button = h("button", { class: "btn primary wide", onclick: () => {
    button.classList.add("busy");
    button.disabled = true;
    adminOp(box, { do: "bench" });
  } }, icon("bolt"), " ", t("bench_run"));
  const rows = result.at ? [
    [t("bench_cpu1"), rate(result.cpu.single)], [t("bench_cpun", { n: result.cpu.cores }), `${rate(result.cpu.multi)} · ×${result.cpu.scale}`],
    [t("bench_memory"), rate(result.memory)],
    [t("bench_disk"), result.disk.skipped ? t("bench_skipped") : `${t("bench_write")} ${rate(result.disk.write)} · ${t("bench_read")} ${rate(result.disk.read)}`],
    [t("bench_net"), result.network.down ? `${mbit(result.network.down)} · ${result.network.latency} ms` : t("bench_failed")],
    [t("bench_core"), result.core.rpc ? `${result.core.rpc} ms · ${t("bench_save", { ms: result.core.save })}` : "—"],
    [t("bench_when"), `${fmtTime(result.at)} · ${result.seconds} s`],
  ] : [];
  return section(t("bench_title"), h("p", { class: "muted small" }, t("bench_hint")), button,
    rows.length ? h("div", { class: "card kv" }, ...rows.flatMap(([label, value]) => [h("span", {}, label), h("span", {}, value)])) : null);
}

let _usagePeriod = "week";
let _usageMetric = "bytes";
let _usageSort = "bytes";

function _uFmtMetric(metric, value) {
  const n = Number(value) || 0;
  return metric === "bytes" ? fmtSize(n) : String(Math.round(n));
}

function _uPersonWindow(person, period) {
  if (person.windows && person.windows[period]) return person.windows[period];
  if (period === "day") {
    return {
      bytes: Number(person.today ?? person.bytes ?? 0),
      jobs: Number(person.jobs || 0),
      requests: Number(person.requests || 0),
      ai: Number(person.ai || 0),
      images: Number(person.images || 0),
      code: Number(person.code || 0),
      share: Number(person.share || 0),
      share_requests: Number(person.share_requests || 0),
      heavy: Boolean(person.heavy),
    };
  }
  if (period === "month") {
    return {
      bytes: Number(person.month_bytes ?? person.period_bytes ?? person.bytes ?? 0),
      jobs: Number(person.month_jobs ?? person.period_jobs ?? person.jobs ?? 0),
      requests: Number(person.month_requests ?? person.period_requests ?? person.requests ?? 0),
      ai: Number(person.month_ai ?? person.period_ai ?? person.ai ?? 0),
      images: Number(person.images || 0),
      code: Number(person.code || 0),
      share: Number(person.share || 0),
      share_requests: Number(person.share_requests || 0),
      heavy: Boolean(person.heavy),
    };
  }
  return {
    bytes: Number(person.period_bytes ?? person.bytes ?? 0),
    jobs: Number(person.period_jobs ?? person.jobs ?? 0),
    requests: Number(person.period_requests ?? person.requests ?? 0),
    ai: Number(person.period_ai ?? person.ai ?? 0),
    images: Number(person.images || 0),
    code: Number(person.code || 0),
    share: Number(person.share || 0),
    share_requests: Number(person.share_requests || 0),
    heavy: Boolean(person.heavy),
  };
}

function _uSummary(usage, period) {
  if (usage.windows && usage.windows[period]) return usage.windows[period];
  const people = Array.isArray(usage.people) ? usage.people : [];
  const days = period === "day" ? 1 : (period === "month" ? 30 : Number(usage.days || 7));
  let bytes = 0, jobs = 0, requests = 0, ai = 0, images = 0, code = 0, active = 0;
  for (const p of people) {
    const w = _uPersonWindow(p, period);
    bytes += w.bytes; jobs += w.jobs; requests += w.requests;
    ai += w.ai; images += w.images; code += w.code;
    if (w.bytes || w.jobs || w.requests || w.ai || w.images || w.code) active += 1;
  }
  return {
    days, bytes, jobs, requests, ai, images, code, active,
    avg_bytes_day: Math.floor(bytes / Math.max(1, days)),
    avg_bytes_user: active ? Math.floor(bytes / active) : 0,
    avg_requests_day: Math.round((requests / Math.max(1, days)) * 10) / 10,
    heavy_count: people.filter((p) => _uPersonWindow(p, period).heavy).length,
  };
}

function _uShortDay(iso) {
  if (!iso || iso.length < 10) return iso || "";
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
}

function _uTrendSvg(points, metric) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "u-chart-svg");
  const W = 320, H = 96, padT = 8, padB = 4, innerH = H - padT - padB;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("role", "img");

  const vals = points.map((pt) => Number(pt[metric] || 0));
  const maxV = Math.max(1, ...vals);
  for (const frac of [0.25, 0.5, 0.75, 1]) {
    const ln = document.createElementNS(ns, "line");
    const y = (padT + innerH * (1 - frac)).toFixed(1);
    ln.setAttribute("x1", "0"); ln.setAttribute("x2", String(W));
    ln.setAttribute("y1", y); ln.setAttribute("y2", y);
    ln.setAttribute("stroke", "currentColor");
    ln.setAttribute("stroke-opacity", frac === 1 ? "0.10" : "0.06");
    ln.setAttribute("stroke-width", "1");
    svg.appendChild(ln);
  }
  const n = Math.max(1, points.length);
  const slot = W / n;
  const gap = n > 14 ? Math.max(1.5, slot * 0.22) : Math.max(4, slot * 0.28);
  const bw = Math.max(2, slot - gap);
  const rx = n > 14 ? 1.5 : 3;

  points.forEach((pt, idx) => {
    const v = vals[idx];
    const barH = v > 0 ? Math.max(3, (v / maxV) * innerH) : 1.5;
    const x = idx * slot + gap / 2;
    const y = padT + innerH - barH;
    const isLast = idx === n - 1;
    const rect = document.createElementNS(ns, "rect");
    rect.setAttribute("x", x.toFixed(1));
    rect.setAttribute("y", y.toFixed(1));
    rect.setAttribute("width", bw.toFixed(1));
    rect.setAttribute("height", barH.toFixed(1));
    rect.setAttribute("rx", String(rx));
    rect.setAttribute("fill", v > 0 ? (isLast ? "var(--accent, #0e8577)" : "var(--accent, #0e8577)") : "currentColor");
    rect.setAttribute("fill-opacity", v > 0 ? (isLast ? "0.98" : "0.48") : "0.12");
    const title = document.createElementNS(ns, "title");
    title.textContent = `${_uShortDay(pt.day)}: ${_uFmtMetric(metric, v)}`;
    rect.appendChild(title);
    svg.appendChild(rect);
  });
  return svg;
}

function _uHostCard(hl) {
  if (!hl) return null;
  const mib = 1024 * 1024;
  const qMax = Math.max(1, Number(hl.max_queue_mb || 0) * mib);
  const qUsed = Number(hl.queue_used_bytes || 0);
  const fkMax = Math.max(1, Number(hl.max_filekit_mb || 0) * mib);
  const fkUsed = Number(hl.filekit_used_bytes || 0);
  const dFree = Number(hl.disk_free_bytes || 0);
  const dTotal = Number(hl.disk_total_bytes || 0);
  const dUsed = dTotal > dFree ? dTotal - dFree : 0;
  return h("div", { class: "card u-host-card" },
    h("div", { class: "u-chart-head" },
      h("span", { class: "row tight" }, icon("shield"), h("b", {}, t("usage_host_title"))),
      h("small", { class: "muted" }, t("usage_host_file_cap", { mb: hl.max_file_mb || 0, n: hl.preparers || 2 }))),
    h("div", { class: "u-host-row" },
      h("div", { class: "u-host-meta" }, h("span", {}, t("usage_host_queue")), h("span", { class: "muted" }, `${fmtSize(qUsed)} / ${hl.max_queue_mb} MB`)),
      bar(qUsed, qMax)),
    hl.max_filekit_mb ? h("div", { class: "u-host-row" },
      h("div", { class: "u-host-meta" }, h("span", {}, t("usage_host_filekit")), h("span", { class: "muted" }, `${fmtSize(fkUsed)} / ${hl.max_filekit_mb} MB`)),
      bar(fkUsed, fkMax)) : null,
    dTotal ? h("div", { class: "u-host-row" },
      h("div", { class: "u-host-meta" }, h("span", {}, t("usage_host_disk", { min: hl.min_free_disk_mb || 0 })), h("span", { class: "muted" }, fmtSize(dFree))),
      bar(dUsed, dTotal)) : null,
    h("div", { class: "u-host-tags" },
      !hl.user_daily_mb ? h("span", { class: "u-htag" }, t("usage_host_unlimited")) : null,
      h("span", { class: `u-htag ${hl.retain_media ? "muted-tag" : ""}` }, t(hl.retain_media ? "usage_host_retained" : "usage_host_ephemeral"))));
}

function usageSection(box, usage, privateMode = false, preserveHistory = false) {
  const people = Array.isArray(usage.people) ? usage.people : [];
  const limitedList = Array.isArray(usage.limited) ? usage.limited : [];
  const hasRichData = Boolean(usage.windows || (Array.isArray(usage.series) && usage.series.length) || usage.host_limits);
  let period = hasRichData ? _usagePeriod : "week";
  let metric = _usageMetric;
  let sortBy = _usageSort;
  let query = "";

  const kpiWrap = h("div", { class: "u-kpis" });
  const chartWrap = h("div", {});
  const listWrap = h("div", {});

  const renderBody = () => {
    const sum = _uSummary(usage, period);
    const totalPeople = Number(usage.total_people || people.length);

    if (hasRichData) {
      let bytesSub = period === "day" ? "" : t("usage_kpi_avg", { v: fmtSize(sum.avg_bytes_day || 0) });
      if (period === "day" && usage.windows && usage.windows.week) {
        const wAvg = Number(usage.windows.week.avg_bytes_day || 0);
        if (wAvg > 0) {
          const pct = Math.round(((sum.bytes - wAvg) / wAvg) * 100);
          bytesSub = t("usage_kpi_vs7", { delta: `${pct >= 0 ? "+" : ""}${pct}%` });
        }
      }
      fill(kpiWrap,
        h("div", { class: "u-kpi" },
          h("span", { class: "u-kpi-label" }, icon("chart"), t("usage_kpi_bytes")),
          h("span", { class: "u-kpi-val" }, fmtSize(sum.bytes)),
          bytesSub ? h("span", { class: "u-kpi-sub" }, bytesSub) : null),
        h("div", { class: "u-kpi" },
          h("span", { class: "u-kpi-label" }, icon("downloads"), t("usage_kpi_jobs")),
          h("span", { class: "u-kpi-val" }, String(sum.jobs)),
          h("span", { class: "u-kpi-sub" }, t("usage_kpi_reqs", { n: sum.requests }))),
        h("div", { class: "u-kpi" },
          h("span", { class: "u-kpi-label" }, icon("ai"), t("usage_kpi_ai")),
          h("span", { class: "u-kpi-val" }, String(sum.ai)),
          h("span", { class: "u-kpi-sub" }, t("usage_kpi_extra", { img: sum.images, code: sum.code }))),
        h("div", { class: "u-kpi" },
          h("span", { class: "u-kpi-label" }, icon("users"), t("usage_kpi_active")),
          h("span", { class: "u-kpi-val" }, String(sum.active)),
          h("span", { class: "u-kpi-sub" }, t("usage_kpi_of", { total: totalPeople }))));

      const seriesAll = Array.isArray(usage.series) ? usage.series : [];
      if (period === "day") {
        const parts = [
          { label: t("usage_m_jobs"), val: sum.jobs, color: "var(--accent, #0e8577)" },
          { label: t("usage_m_ai"), val: sum.ai, color: "#3b82f6" },
          { label: t("usage_m_images"), val: sum.images, color: "#f59e0b" },
          { label: t("usage_m_code"), val: sum.code, color: "#8b5cf6" },
        ];
        const mixTot = parts.reduce((a, b) => a + b.val, 0);
        fill(chartWrap, h("div", { class: "card u-chart-card" },
          h("div", { class: "u-chart-head" },
            h("b", {}, t("usage_chart_today")),
            h("small", { class: "muted" }, t("usage_kpi_reqs", { n: sum.requests }))),
          mixTot > 0
            ? h("div", { class: "u-mix-bar" }, ...parts.filter((p) => p.val > 0).map((p) =>
                h("span", { class: "u-mix-seg", style: `width:${Math.max(3, (p.val / mixTot) * 100).toFixed(1)}%;background:${p.color}` })))
            : h("small", { class: "muted" }, t("usage_chart_empty")),
          h("div", { class: "u-mix-legend" }, ...parts.map((p) =>
            h("span", {}, h("span", { class: "u-dot", style: `background:${p.color}` }), `${p.label}: ${p.val}`)))));
      } else if (seriesAll.length) {
        const winN = period === "month" ? seriesAll.length : Math.min(7, seriesAll.length);
        const slice = seriesAll.slice(-winN);
        const vals = slice.map((pt) => Number(pt[metric] || 0));
        const peak = Math.max(0, ...vals);
        const metrics = [
          ["bytes", t("usage_m_bytes")],
          ["jobs", t("usage_m_jobs")],
          ["ai", t("usage_m_ai")],
          ["requests", t("usage_m_requests")],
        ];
        fill(chartWrap, h("div", { class: "card u-chart-card" },
          h("div", { class: "u-chart-head" },
            h("b", {}, t("usage_chart_title", { n: winN })),
            h("small", { class: "muted" }, t("usage_chart_peak", { v: _uFmtMetric(metric, peak) }))),
          h("div", { class: "u-chart-pills" }, ...metrics.map(([key, lbl]) =>
            h("button", {
              type: "button",
              class: `u-mpill${metric === key ? " active" : ""}`,
              onclick: () => { metric = _usageMetric = key; renderBody(); },
            }, lbl))),
          peak > 0 ? _uTrendSvg(slice, metric) : h("small", { class: "muted" }, t("usage_chart_empty")),
          h("div", { class: "u-chart-axis" },
            h("span", {}, _uShortDay(slice[0].day)),
            winN >= 14 ? h("span", {}, _uShortDay(slice[Math.floor(winN / 2)].day)) : null,
            h("span", {}, _uShortDay(slice[slice.length - 1].day)))));
      } else {
        fill(chartWrap);
      }
    }

    const q = query.trim().toLowerCase();
    const filtered = people.filter((p) => !q || String(p.address || "").toLowerCase().includes(q));
    filtered.sort((a, b) => {
      if (sortBy === "name") return String(a.address).localeCompare(String(b.address));
      const wa = _uPersonWindow(a, period), wb = _uPersonWindow(b, period);
      const diff = Number(wb[sortBy] || 0) - Number(wa[sortBy] || 0);
      if (diff !== 0) return diff;
      const bdiff = Number(wb.bytes || 0) - Number(wa.bytes || 0);
      return bdiff !== 0 ? bdiff : String(a.address).localeCompare(String(b.address));
    });

    const rows = filtered.map((person) => {
      const limited = limitedList.includes(person.address);
      const pw = _uPersonWindow(person, period);
      const wDay = _uPersonWindow(person, "day");
      const wWeek = _uPersonWindow(person, "week");
      const wMonth = _uPersonWindow(person, "month");
      const pct = Math.round((pw.share || 0) * 100);
      const barVal = (pw.share || 0) > 0 ? pw.share * 1000 : ((pw.share_requests || 0) * 1000);
      const showRich = hasRichData && person.windows;
      const activeMax = period === "month" ? 30 : 7;
      const activeCnt = period === "month" ? Number(person.active_days_30 || 0) : Number(person.active_days_7 || 0);

      return h("div", { class: "share" },
        h("div", { class: "row" },
          icon("user"),
          h("b", { class: "grow clamp1" }, person.address),
          person.admin ? h("span", { class: "u-role" }, t("usage_admin_tag")) : null,
          pw.heavy ? h("span", { class: "badge bad" }, t("usage_heavy")) : null,
          person.over ? h("span", { class: "badge" }, t("usage_over")) : null,
          limited ? h("span", { class: "badge" }, t("usage_limited")) : null,
          showRich && pct > 0 ? h("span", { class: "u-share-pct" }, `${pct}%`) : null),
        bar(barVal, 1000),
        showRich
          ? h("div", { class: "u-pills" },
              h("span", { class: "u-pill" }, h("strong", {}, fmtSize(pw.bytes)), " ", t("usage_m_bytes").toLowerCase()),
              h("span", { class: "u-pill" }, h("strong", {}, String(pw.jobs)), " ", t("usage_m_jobs").toLowerCase()),
              h("span", { class: "u-pill" }, h("strong", {}, String(pw.ai)), " ", t("usage_m_ai")),
              (pw.images || pw.code) ? h("span", { class: "u-pill" }, t("usage_kpi_extra", { img: pw.images, code: pw.code })) : null,
              h("span", { class: "u-pill" }, t("usage_kpi_reqs", { n: pw.requests })))
          : h("small", { class: "muted" }, t("usage_line", {
              share: pct, size: fmtSize(person.bytes), bytes: fmtSize(person.today || person.bytes),
              n: person.requests, ai: person.ai, img: person.images || 0, code: person.code || 0,
              jobs: person.jobs, today: fmtSize(person.today || person.bytes || 0),
            })),
        showRich ? h("div", { class: "u-meta-line" },
          h("span", {}, person.last_active ? t("usage_last_active", { d: _uShortDay(person.last_active) }) : t("usage_never_active")),
          period !== "day" ? h("span", {}, t("usage_days_active", { n: activeCnt, max: activeMax })) : null) : null,
        showRich ? h("details", { class: "u-cmp" },
          h("summary", {}, icon("down", "caret"), t("usage_cmp_btn")),
          h("div", { class: "u-cmp-grid" },
            h("span", { class: "u-cmp-head" }, t("usage_cmp_hdr")),
            h("span", { class: "u-cmp-head" }, t("usage_m_bytes")),
            h("span", { class: "u-cmp-head" }, t("usage_m_jobs")),
            h("span", { class: "u-cmp-head" }, t("usage_m_ai")),
            h("span", {}, t("usage_win_day")), h("span", {}, fmtSize(wDay.bytes)), h("span", {}, String(wDay.jobs)), h("span", {}, String(wDay.ai)),
            h("span", {}, t("usage_win_week")), h("span", {}, fmtSize(wWeek.bytes)), h("span", {}, String(wWeek.jobs)), h("span", {}, String(wWeek.ai)),
            h("span", {}, t("usage_win_month")), h("span", {}, fmtSize(wMonth.bytes)), h("span", {}, String(wMonth.jobs)), h("span", {}, String(wMonth.ai)))) : null,
        person.admin || privateMode ? null : h("div", { class: "chips" },
          h("button", { class: "chip action", onclick: () => adminOp(box, { do: limited ? "unlimit" : "limit", address: person.address }, limited ? "" : t("usage_limit_q", { address: person.address })) },
            icon(limited ? "play" : "pause"), limited ? t("usage_unlimit") : t("usage_limit"))));
    });

    fill(listWrap, rows.length ? adminDirectory(rows, node => node, node => node.textContent) : h("p", { class: "empty small" }, t(q ? "usage_none_filter" : "usage_none")));
  };

  let toolbar = null;
  if (hasRichData && people.length >= 2) {
    const sortOpts = [
      ["bytes", t("usage_m_bytes")],
      ["jobs", t("usage_m_jobs")],
      ["ai", t("usage_m_ai")],
      ["requests", t("usage_m_requests")],
      ["name", t("usage_sort_name")],
    ];
    const sortRow = h("div", { class: "u-chart-pills" });
    const drawSorts = () => fill(sortRow, ...sortOpts.map(([k, lbl]) =>
      h("button", {
        type: "button",
        class: `u-mpill${sortBy === k ? " active" : ""}`,
        onclick: () => { sortBy = _usageSort = k; drawSorts(); renderBody(); },
      }, lbl)));
    drawSorts();
    toolbar = h("div", { class: "u-toolbar" },
      people.length >= 3 ? h("input", {
        type: "search", class: "input u-search", placeholder: t("usage_filter_ph"), "aria-label": t("usage_filter_ph"),
        oninput: (ev) => { query = ev.target.value || ""; renderBody(); },
      }) : null,
      sortRow);
  }

  const periodControl = hasRichData
    ? h("div", { class: "u-period-bar" },
        segmented(period, [
          ["day", t("usage_win_day")],
          ["week", t("usage_win_week")],
          ["month", t("usage_win_month")],
        ], (val) => { period = _usagePeriod = val; renderBody(); }))
    : null;

  renderBody();

  const heading = privateMode
    ? t("usage_private_title", { n: usage.days })
    : (hasRichData ? t("usage_dash_title") : t("usage_title", { n: usage.days }));

  return section(heading,
    h("p", { class: "muted small" }, t(privateMode ? "usage_private_hint" : "usage_hint")),
    h("div", { class: "u-dash" },
      periodControl,
      hasRichData ? kpiWrap : null,
      hasRichData ? chartWrap : null,
      hasRichData ? _uHostCard(usage.host_limits) : null,
      h("div", { class: "card" }, toolbar, listWrap),
      h("div", { class: "card list" },
        privateMode ? null : h("div", { class: "list-row" }, icon("downloads"), h("span", { class: "grow" }, t("usage_rules", { n: usage.max_jobs, mb: usage.budget_mb ? `${usage.budget_mb} MB` : t("usage_no_quota") })),
          h("button", { class: "btn small ghost", onclick: () => goTab("settings") }, t("usage_change"))),
        usage.ai && !privateMode ? h("div", { class: "list-row" }, icon("ai"), h("span", { class: "grow" }, t("usage_ai_rules", {
          ask: usage.ai.ask || "∞", image: usage.ai.image || "∞", code: usage.ai.code || "∞", reserve: usage.ai.reserve, left: usage.ai.left }))) : null,
        h("label", { class: "setting" }, h("span", { class: "grow" }, t("usage_pause_all")),
          h("input", { type: "checkbox", class: "switch", checked: usage.paused, onchange: (event) => adminOp(box, { do: "pause_queue", value: event.target.checked }) })),
        h("button", { class: "list-row", onclick: () => adminOp(box, { do: "reset_usage" }, t(privateMode || preserveHistory ? "usage_private_reset_q" : "usage_reset_q")) }, icon("trash"), h("span", { class: "grow" }, t(privateMode || preserveHistory ? "usage_private_reset" : "usage_reset"))))));
}

function logSection(box, data) {
  const entries = Array.isArray(data.log_entries) ? data.log_entries : (data.logs || []).map((message) => ({
    message, level: "WARNING", last: 0, count: 1, detail: ""
  })).reverse();
  const rows = h("div", { class: "log-list" });
  const draw = (filter) => {
    const shown = entries.filter((entry) => filter === "all" || (filter === "errors" ? entry.level === "ERROR" || entry.level === "CRITICAL" : entry.level === "WARNING"));
    fill(rows, ...(shown.length ? shown.map((entry) => h("details", { class: "log-entry" },
      h("summary", {}, h("span", { class: `log-level ${entry.level === "WARNING" ? "warn" : "bad"}` }, entry.level),
        h("span", { class: "grow clamp1" }, entry.message),
        entry.count > 1 ? h("span", { class: "log-count" }, `×${entry.count}`) : null,
        icon("down", "caret")),
      h("small", { class: "muted" }, [entry.last ? fmtTime(entry.last) : "", entry.logger || ""].filter(Boolean).join(" · ")),
      h("pre", { class: "logs" }, [entry.message, entry.detail].filter(Boolean).join("\n\n")))) : [h("p", { class: "empty small" }, t("admin_no_logs"))]));
  };
  draw("all");
  return section(t("admin_logs"), h("p", { class: "muted small" }, t("admin_logs_hint")),
    h("div", { class: "row wrap log-tools" },
      segmented("all", [["all", t("admin_logs_all")], ["errors", t("admin_logs_errors")], ["warnings", t("admin_logs_warnings")]], draw),
      h("button", { class: "btn small ghost", onclick: () => adminOp(box, { do: "clear_logs" }, t("admin_logs_clear_q")) }, icon("trash"), t("admin_logs_clear"))),
    rows);
}

function ownerAccessSection(box, data) {
  if (typeof data.owner_only !== "boolean") return null;  // compatible with an older backend
  let minutes = data.invite_auto_access ? "-1" : "60";
  const options = [["15", t("owner_15m")], ["60", t("owner_1h")], ["240", t("owner_4h")],
    ["1440", t("owner_24h")], ["0", t("owner_manual")]];
  if (data.invite_auto_access) options.push(["-1", t("owner_invite_manual")]);
  const durations = select(minutes, options, (value) => { minutes = value; });
  const change = async (enabled) => {
    const question = enabled ? "owner_close_q" : data.invite_auto_access ? "owner_invite_open_q" : "owner_open_q";
    if (!(await confirmBox(t("owner_control"), t(question), t("confirm")))) return;
    button.disabled = true;
    try {
      const updated = await bridge.call("owner_only", { enabled, minutes: Number(minutes), nonce: data.control_nonce || "" });
      memo.set("admin{}", updated);
      if (box.isConnected) drawAdmin(box, updated);
      toast(t(enabled ? "owner_on" : data.invite_auto_access ? "owner_invite_off" : "owner_off"), "ok");
    } catch (error) {
      // A lost reply may still mean the mode changed: hide stale controls until refreshed.
      if (box.isConnected && !error.cancelled) fill(box, failure(error.message, () => adminOp(box, {})));
    }
  };
  const button = h("button", { class: `btn ${data.owner_only ? "primary" : "ghost"} wide`, disabled: data.maintenance && data.owner_only,
    onclick: () => change(!data.owner_only) }, icon(data.owner_only ? "user" : "shield"), t(data.owner_only ? "owner_open" : "owner_close"));
  const card = h("div", { class: `card stack owner-access${data.maintenance ? " is-maintenance" : ""}` },
    h("b", {}, t(data.maintenance ? "owner_maintenance_title" : (data.owner_only ? "owner_on" : data.invite_auto_access ? "owner_invite_off" : "owner_off"))),
    h("p", { class: "muted small" }, t(data.maintenance ? "owner_maintenance" : data.invite_auto_access ? "owner_invite_hint" : "owner_hint")),
    data.maintenance
      ? h("p", { class: "note owner-maintenance-note" }, icon("shield"), t("owner_maintenance_note"))
      : (!data.owner_only ? h("p", { class: "note" }, icon("clock"), data.owner_only_expires
        ? t("owner_until", { when: new Date(data.owner_only_expires * 1000).toLocaleString() }) : t(data.invite_persistent_open ? "owner_invite_until_closed" : "owner_until_restart")) : null),
    data.owner_only && !data.maintenance ? h("label", { class: "stack small" }, t("owner_duration"), durations) : null,
    button);
  clearTimeout(box._ownerAccessTimer);
  if (!data.owner_only && data.owner_only_expires) {
    // Use the server's remaining interval, not an assumed-synchronized device clock.
    if (!data._accessReceivedAt) data._accessReceivedAt = Date.now();
    const remaining = data.server_now
      ? (data.owner_only_expires - data.server_now) * 1000 - (Date.now() - data._accessReceivedAt)
      : data.owner_only_expires * 1000 - Date.now();
    const delay = Math.max(1000, Math.min(2147483647, remaining + 100));
    box._ownerAccessTimer = setTimeout(async () => {
      if (!box.isConnected) return;
      fill(box, h("p", { class: "muted" }, t("owner_checking")));
      try {
        const updated = await bridge.call("owner_only", {});
        memo.set("admin{}", updated);
        if (box.isConnected) drawAdmin(box, updated);
      } catch (error) {
        if (box.isConnected) fill(box, failure(error.message, () => adminOp(box, {})));
      }
    }, delay);
  }
  return section(t("owner_control"), card);
}

function singleGuestSection(box, data) {
  if (data.invite_auto_access || data.owner_only !== true || data.maintenance || !data.control_nonce) return null;
  const address = field({ type: "email", placeholder: t("admin_address"), "aria-label": t("admin_address") });
  let minutes = "60";
  const duration = select(minutes, [["15", t("owner_15m")], ["60", t("owner_1h")], ["240", t("owner_4h")],
    ["1440", t("owner_24h")], ["0", t("owner_manual")]], (value) => { minutes = value; });
  const approve = () => {
    const value = address.value.trim();
    if (!value) return;
    adminOp(box, { do: "allow_one", address: value, minutes: Number(minutes), nonce: data.control_nonce },
      t("admin_quick_guest_q", { address: value, duration: duration.selectedOptions[0].textContent }));
  };
  return section(t("admin_quick_guest_title"), h("div", { class: "card stack single-guest" },
    h("p", { class: "muted small" }, t("admin_quick_guest_hint")), address,
    h("label", { class: "stack small" }, t("owner_duration"), duration),
    h("button", { class: "btn primary", onclick: approve }, icon("plus"), t("admin_quick_guest_button"))));
}

function maintenanceSection(snapshot) {
  const holder = h("div", { class: "card stack maintenance-settings" });
  const draw = (data) => {
    const es = field({ type: "text", maxlength: 280, value: data.es || "", "aria-label": t("maintenance_es") });
    const en = field({ type: "text", maxlength: 280, value: data.en || "", "aria-label": t("maintenance_en") });
    const active = h("input", { type: "checkbox", class: "switch", checked: !!data.active });
    let durationChanged = false;
    const minutes = field({ type: "number", inputmode: "numeric", min: "0", max: "525600", step: "1", value: data.expires ? String(Math.max(1, Math.ceil((data.expires - now()) / 60))) : "0",
      "aria-label": t("maintenance_duration"), oninput: () => { durationChanged = true; } });
    const save = h("button", { class: "btn primary", onclick: async () => {
      save.disabled = true;
      try {
        const duration = Number(minutes.value);
        if (!Number.isInteger(duration) || duration < 0 || duration > 525600 || minutes.value.trim() === "") { toast(t("maintenance_invalid_duration"), "bad"); return; }
        const change = { active: active.checked, es: es.value.trim(), en: en.value.trim() };
        if (durationChanged || !data.active || !active.checked) change.minutes = duration;
        const result = await bridge.call("maintenance_notice", change);
        cache.maintenance_notice = result.notice; saveCache(); bus.emit("maintenance");
        toast(result.profile_updated ? t("done") : t("maintenance_profile_error"), result.profile_updated ? "ok" : "bad");
      } catch (error) { if (!error.cancelled) toast(error.message, "bad"); }
      finally { save.disabled = false; }
    } }, icon("check"), t("maintenance_save"));
    fill(holder, h("small", { class: "muted" }, t("maintenance_hint")),
      h("label", { class: "setting" }, h("span", { class: "grow" }, t("maintenance_active")), active),
      data.active && data.expires ? h("small", { class: "muted" }, t("maintenance_until", { when: new Date(data.expires * 1000).toLocaleString() })) : null,
      h("label", { class: "stack small" }, t("maintenance_duration"), minutes),
      h("small", { class: "muted" }, t("maintenance_duration_hint")),
      h("label", { class: "stack small" }, t("maintenance_es"), es),
      h("label", { class: "stack small" }, t("maintenance_en"), en), save);
  };
  if (snapshot && typeof snapshot.active === "boolean") draw(snapshot);
  else fill(holder, h("p", { class: "muted small" }, t("maintenance_no_snapshot")),
    h("button", { class: "btn ghost", onclick: async () => {
      try { const data = await bridge.call("maintenance_notice"); if (holder.isConnected) draw(data.notice); }
      catch (error) { if (!error.cancelled) toast(error.message, "bad"); }
    } }, icon("refresh"), t("mode_refresh")));
  return section(t("maintenance_title"), holder);
}

function inviteLinkSection(box) {
  // The link is fetched on demand, never with the panel: it should not sit on
  // screen, in a screenshot or in the memo cache unless the owner asks for it.
  const slot = h("div", { class: "stack" });
  const reveal = async (refresh) => {
    fill(slot, h("p", { class: "muted small" }, t("invite_link_loading")));
    try {
      const data = await bridge.call("invitacion", refresh ? { refresh: true } : {});
      if (!box.isConnected) return;
      // A QR is the same secret in a form a camera across the room can read,
      // so it obeys the rule the text link already follows: off until asked
      // for, and gone the moment the link is hidden.
      const code = h("div", { class: "stack" });
      const toggle = h("button", { class: "btn ghost" }, icon("qr"), t("invite_qr_show"));
      let showing = false;
      toggle.onclick = async () => {
        showing = !showing;
        fill(toggle, icon("qr"), t(showing ? "invite_qr_hide" : "invite_qr_show"));
        if (!showing) { fill(code); return; }
        if (typeof qrSvg !== "function") {
          try { await ensureScript("qr.js"); } catch (_) { toast(t("view_failed_body"), "bad"); return; }
          if (!showing || !code.isConnected) return;
        }
        const art = h("div", { class: "qr-art" });
        const palette = getComputedStyle(document.documentElement);
        const tone = (name, fallback) => palette.getPropertyValue(name).trim() || fallback;
        art.innerHTML = qrSvg(data.link, {
          from: tone("--qr-ink-from", "#0e8577"),
          to: tone("--qr-ink-to", "#075f56"),
          bg: tone("--qr-paper", "#ffffff"),
        });
        fill(code, art,
          h("p", { class: "muted small qr-caption" }, t("invite_qr_caption")),
          h("p", { class: "note warn", role: "status" }, icon("alert"), t("invite_qr_warning")));
      };
      fill(slot,
        h("p", { class: "code wrap", role: "status" }, data.link),
        h("div", { class: "row wrap" },
          h("button", { class: "btn primary", onclick: () => copyText(data.link) }, icon("copy"), t("copy_link")),
          toggle,
          h("button", { class: "btn ghost", onclick: () => reveal(true) }, icon("refresh"), t("refresh")),
          h("button", { class: "btn ghost", onclick: () => fill(slot, start) }, icon("close"), t("invite_link_hide"))),
        code);
    } catch (error) {
      if (box.isConnected && !error.cancelled) fill(slot, failure(error.message, () => reveal(refresh)));
    }
  };
  const start = h("button", { class: "btn ghost wide", onclick: () => reveal(false) },
    icon("link"), t("invite_link_show"));
  fill(slot, start);
  return section(t("invite_link"),
    h("div", { class: "card stack" }, h("p", { class: "muted small" }, t("invite_link_hint")), slot));
}

function transferLimitsSection(box, data) {
  const es=lang()!=="en", say=(a,b)=>es?a:b;
  const rules=[['user_download_mb','Descarga usuarios (MiB, 0 = automático)','User download (MiB, 0 = automatic)'],['user_upload_mb','Subida usuarios (MiB, 0 = automático)','User upload (MiB, 0 = automatic)'],['admin_download_mb','Descarga administradores (MiB, 0 = sin tope fijo)','Admin download (MiB, 0 = no fixed cap)'],['admin_upload_mb','Subida administradores (MiB, 0 = sin tope fijo)','Admin upload (MiB, 0 = no fixed cap)'],['transfer_disk_percent','Disco disponible utilizable (%)','Usable free disk (%)']];
  const inputs={}, values=data.transfer_limits.settings;
  const rows=rules.map(([key,a,b])=>{const input=field({type:'number',min:key==='transfer_disk_percent'?10:0,max:key==='transfer_disk_percent'?75:1000000,value:String(values[key])});inputs[key]=input;return h('label',{class:'stack'},say(a,b),input);});
  const net=data.network_status||{};
  return h('section',{class:'card stack','data-testid':'transfer-limits'},h('h2',{},say('Límites de transferencias','Transfer limits')),
    h('p',{class:'muted small'},say('Sin tope fijo no elimina las restricciones del proveedor ni la reserva de espacio.','No fixed cap does not remove provider restrictions or disk reserves.')),
    ...rows,h('button',{class:'btn primary',onclick:()=>adminOp(box,{do:'transfer_limits',values:Object.fromEntries(Object.entries(inputs).map(([k,v])=>[k,Number(v.value)]))})},say('Guardar límites','Save limits')),
    h('p',{role:'status'},'WARP: '+(net.warp_verified?say('verificado','verified'):say('sin verificar','not verified'))),
    h('button',{class:'btn',onclick:()=>adminOp(box,{do:'network_check'})},say('Comprobar WARP','Check WARP')));
}

// Bounded directories avoid nested scrolling and keep controls reachable.
function adminDirectory(items, render, key = item => String(item.address || item)) {
  let page = 0, query = '';
  const size = 6, list = h('div', {class:'admin-person-grid'}), tools = h('div', {class:'admin-page-tools'});
  const search = field({type:'search', placeholder:lang()==='en'?'Find a person':'Buscar persona', 'aria-label':lang()==='en'?'Find a person':'Buscar persona'});
  const paint = () => {
    const filtered = items.filter(item => key(item).toLocaleLowerCase().includes(query));
    const pages = Math.max(1,Math.ceil(filtered.length/size)); page=Math.min(page,pages-1);
    fill(list,...filtered.slice(page*size,(page+1)*size).map(render));
    const prev=h('button',{type:'button',class:'btn small ghost',disabled:!page,onclick:()=>{page--;paint();}},lang()==='en'?'Previous':'Anterior');
    const next=h('button',{type:'button',class:'btn small ghost',disabled:page>=pages-1,onclick:()=>{page++;paint();}},lang()==='en'?'Next':'Siguiente');
    fill(tools,prev,h('small',{'aria-live':'polite'},`${page+1} / ${pages} · ${filtered.length}`),next);
  };
  search.addEventListener('input',()=>{query=search.value.trim().toLocaleLowerCase();page=0;paint();});
  paint();return h('div',{class:'admin-directory'},items.length>size?search:null,list,tools);
}

function drawAdmin(box, data) {
  box.classList.add('admin-dashboard');
  const address = field({ type: "email", placeholder: t("admin_address") });
  const person = (entry, ...tools) => h("div", { class: "list-row" }, icon("user"),
    h("span", { class: "grow" }, h("b", { class: "clamp1" }, entry.address), entry.sub ? h("small", { class: "muted" }, entry.sub) : null), ...tools);
  const foldCard = (iconName, title, meta, body) =>
    h("details", { class: "card admin-fold", open: title===t('admin_nav_access') || title===t('admin_nav_notice') },
      h("summary", {}, icon(iconName), h("b", { class: "grow" }, title),
        meta ? h("small", { class: "muted admin-fold-meta" }, meta) : null, icon("down", "caret")),
      h("div", { class: "admin-fold-body stack" }, body));
  const jump = (targetId, label) => h("button", { type: "button", class: "chip action admin-jump",
    onclick: () => { const el = box.querySelector(`#${targetId}`); if (el) { for(let parent=el.parentElement;parent;parent=parent.parentElement) if(parent.tagName==='DETAILS') parent.open=true; el.scrollIntoView({ behavior: "smooth", block: "start", inline:'nearest' }); } } }, label);
  const accessWrap = h("div", { id: "admin-sec-access", class: "stack" },
    ownerAccessSection(box, data),
    data.owner_admin ? inviteLinkSection(box) : null,
    singleGuestSection(box, data));
  const noticeWrap = h("div", { id: "admin-sec-notice", class: "stack" },
    maintenanceSection(data.maintenance_notice || cache.maintenance_notice));
  const perfMeta = data.perf && data.perf.host ? [data.perf.host.provider, data.perf.host.number ? `#${data.perf.host.number}` : ""].filter(Boolean).join(" · ") : "";
  const usageMeta = data.usage ? `${(data.usage.people || []).length}` : "";
  const sysWrap = (data.perf || data.usage) ? h("div", { id: "admin-sec-system", class: "stack" },
    data.transfer_limits ? transferLimitsSection(box, data) : null,
    data.perf ? perfSection(data.perf) : null,
    data.usage ? foldCard("rates", data.private_mode ? t("usage_private_title", { n: data.usage.days }) : t("usage_title", { n: data.usage.days }), usageMeta,
      usageSection(box, data.usage, data.private_mode, data.preserve_history)) : null,
    data.perf ? foldCard("web", t("host_title"), perfMeta, hostSection(data.perf)) : null,
    data.perf ? foldCard("bolt", t("bench_title"), data.perf.bench && data.perf.bench.at ? `${data.perf.bench.seconds} s` : "", benchSection(box, data.perf)) : null) : null;
  const logsWrap = h("div", { id: "admin-sec-logs", class: "stack" }, logSection(box, data));
  const statusKey = data.maintenance ? "admin_status_maint" : (data.private_mode ? "admin_status_private" : "admin_status_open");
  const statusTone = data.maintenance ? "warn" : (data.private_mode ? "" : "ok");
  const navBar = h("div", { class: "admin-jump-bar" },
    jump("admin-sec-access", t("admin_nav_access")),
    jump("admin-sec-notice", t("admin_nav_notice")),
    sysWrap ? jump("admin-sec-system", t("admin_nav_system")) : null,
    jump("admin-sec-logs", `${t("admin_nav_logs")}${Array.isArray(data.log_entries) && data.log_entries.length ? ` (${data.log_entries.length})` : ""}`));
  fill(box,
    h("div", { class: "row between admin-top-row" },
      h("div", { class: "row" }, h("span", { class: "kicker" }, t("admin_live")),
        h("span", { class: `badge admin-state-pill ${statusTone}` }, t(statusKey))),
      iconButton("refresh", t("refresh"), () => adminOp(box, {}))),
    navBar,
    h('div',{class:'admin-overview'},
      statTile('users', t('admin_users'), String((data.users||[]).length)),
      statTile('shield', t('admin_attempts'), String((data.attempts||[]).length))),
    foldCard('shield',t('admin_nav_access'),'',accessWrap),
    foldCard('bell',t('admin_nav_notice'),'',noticeWrap),
    sysWrap ? foldCard('rates',t('admin_nav_system'),'',sysWrap) : null,
    section(t(data.private_mode ? "admin_owner" : "admin_users"),
      data.private_mode ? h("p", { class: "note" }, icon("shield"), t(data.invite_auto_access ? "admin_invite_private_note" : "admin_private_note")) : null,
      data.email_key_recovery ? h("p", { class: "note warn", role: "status" }, icon("alert"), t(data.invite_auto_access ? "admin_invite_recovery_warning" : "admin_email_recovery_warning")) : null,
      h("div", { class: "card list" },
        adminDirectory(data.users.filter((user) => !data.private_mode || user.active), (user) => person({ address: user.address, sub: user.admin ? "" : user.last ? t("admin_last", { when: fmtTime(user.last) }) : "" },
          data.private_mode && !user.active ? h("span", { class: "badge" }, t("admin_inactive"))
            : user.admin ? h("span", { class: "badge" }, t("admin_role"))
              : data.private_mode ? null : iconButton("close", t("admin_remove"), () => adminOp(box, { do: "remove", address: user.address }, t("admin_remove_q", { address: user.address })), "tiny"))),
        data.private_mode || data.invite_auto_access ? null : h("div", { class: "row add-row" }, address, h("button", { class: "btn primary small", onclick: () => address.value.trim() && adminOp(box, { do: "allow", address: address.value.trim() }, t("admin_grant_q", { address: address.value.trim() })) }, icon("plus"), t("admin_allow"))))),
    section(t("admin_attempts"), data.attempts.length ? h("div", { class: "card list" }, adminDirectory(data.attempts, (item) =>
      person({ address: item.address, sub: `${t("admin_tries", { n: item.count })} · ${fmtTime(item.last)}` },
        data.invite_auto_access ? null : data.private_mode ? (data.owner_only && !data.maintenance && data.control_nonce
          ? iconButton("check", t("admin_quick_guest_button"), () => adminOp(box,
            { do: "allow_one", address: item.address, minutes: 60, nonce: data.control_nonce }, t("admin_quick_guest_q", { address: item.address, duration: t("owner_1h") })), "tiny")
          : h("button", { class: "btn small ghost", disabled: true, title: t("admin_private_no_grant"), "aria-label": t("admin_private_no_grant") }, icon("shield"), t("admin_allow")))
          : iconButton("check", t("admin_allow"), () => adminOp(box, { do: "allow", address: item.address }, t("admin_grant_q", { address: item.address })), "tiny"),
        iconButton("ban", t("admin_block"), () => adminOp(box, { do: "block", address: item.address }), "tiny")))) : h("p", { class: "empty small" }, t("admin_no_attempts"))),
    !data.private_mode && data.blocked.length ? section(t("admin_blocked"), h("div", { class: "card list" }, adminDirectory(data.blocked, (item) =>
      person({ address: item }, data.private_mode ? null : h("button", { class: "btn small ghost", onclick: () => adminOp(box, { do: "allow", address: item }, t(data.invite_auto_access ? "admin_invite_unblock_q" : "admin_grant_q", { address: item })) }, t("admin_unblock")))))) : null,
    section(t("admin_controls"), h("div", { class: "card list" },
      h("label", { class: "setting" }, h("span", { class: "grow" }, t("admin_alerts")),
        h("input", { type: "checkbox", class: "switch", checked: data.alerts, onchange: (event) => adminOp(box, { do: "alerts", value: event.target.checked }) })),
      h("button", { class: "list-row", onclick: () => adminOp(box, { do: "purge" }, t(data.private_mode || data.preserve_history ? "admin_purge_private_q" : "admin_purge_q")) }, icon("trash"), h("span", { class: "grow" }, t("admin_purge"))),
      h("button", { class: "list-row danger-text", onclick: () => adminOp(box, { do: "restart" }, t("admin_restart_q")) }, icon("refresh"), h("span", { class: "grow" }, t("admin_restart"))))),
    logsWrap);
}

VIEWS.admin = {
  tab: "apps",
  title: () => t("tile_admin"),
  render(main) {
    const box = h("div", { class: "stack" });
    add(main, box);
    fetchView(box, "admin", {}, (data) => drawAdmin(box, data), { fresh: true });
  },
};

// ---------------------------------------------------------------------------
// B1: Notes / recuérdamelo
// ---------------------------------------------------------------------------
VIEWS.notes = {
  tab: "apps",
  title: () => t("tile_notes"),
  render(main) {
    const input = field({ type: "text", placeholder: t("nota_placeholder"), "aria-label": t("nota_placeholder"), enterkeyhint: "go" });
    const list = h("div", { class: "stack" });
    const onAdd = async () => {
      if (addButton.disabled) return;
      const draft = input.value, text = draft.trim();
      if (!text) return;
      addButton.disabled = true;
      addButton.classList.add("busy");
      try {
        await bridge.call("notas", { do: "add", text });
        // Mail can take minutes: never erase text entered after this request.
        if (input.value === draft) input.value = "";
        load();
      } catch (error) {
        if (!error.cancelled) toast(error.message, "bad");
      } finally {
        addButton.disabled = false;
        addButton.classList.remove("busy");
      }
    };
    const addButton = h("button", { class: "btn primary small", onclick: onAdd }, icon("plus"), t("nota_save"));
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); onAdd(); } });
    const load = async () => {
      try {
        const data = await bridge.call("notas", { do: "list" });
        fill(list, ...(data.notes && data.notes.length ? data.notes.map((n) =>
          h("div", { class: "list-row note-row" }, h("span", { class: "grow note-text" }, n.text),
            h("small", { class: "muted" }, fmtTime(n.ts)),
            iconButton("close", t("delete"), () => {
              bridge.call("notas", { do: "delete", id: n.id }).then(() => { toast(t("nota_deleted"), "ok"); load(); }).catch((e) => { if (!e.cancelled) toast(e.message, "bad"); });
            }, "tiny"))) : [empty(t("nota_empty"), "notes")]));
      } catch (error) {
        if (!error.cancelled) toast(error.message, "bad");
      }
    };
    const cardEl = card(h("div", { class: "search-field" }, icon("notes"), input, addButton));
    add(main, cardEl, section(null, list));
    load();
  },
};

// ---------------------------------------------------------------------------
// B2: Cola de enlaces "más tarde"
// ---------------------------------------------------------------------------
VIEWS.links = {
  tab: "downloads",
  title: () => t("tile_links"),
  render(main) {
    const input = field({ type: "url", placeholder: t("download_placeholder"), enterkeyhint: "go" });
    const list = h("div", { class: "stack" });
    const onAdd = async () => {
      if (addButton.disabled) return;
      const draft = input.value, url = normalUrl(draft.trim());
      if (!isUrl(url)) { toast(t("invalid_url"), "bad"); return; }
      addButton.disabled = true;
      addButton.classList.add("busy");
      try {
        await bridge.call("enlaces", { do: "add", url });
        if (input.value === draft) input.value = "";
        load();
      } catch (error) {
        if (!error.cancelled) toast(error.message, "bad");
      } finally {
        addButton.disabled = false;
        addButton.classList.remove("busy");
      }
    };
    const addButton = h("button", { class: "btn primary small", onclick: onAdd }, icon("plus"), t("nota_save"));
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); onAdd(); } });
    const load = async () => {
      try {
        const data = await bridge.call("enlaces", { do: "list" });
        fill(list, ...(data.links && data.links.length ? data.links.map((l) =>
          h("div", { class: "card saved-link" },
            h("div", { class: "row" }, icon("link"), h("span", { class: "grow" },
              h("b", { class: "clamp1" }, l.title && l.title !== l.url ? l.title : hostOf(l.url)),
              h("small", { class: "muted" }, `${hostOf(l.url)} · ${fmtTime(l.ts)}`)),
            iconButton("close", t("delete"), () => {
              bridge.call("enlaces", { do: "delete", id: l.id }).then(() => load()).catch((e) => { if (!e.cancelled) toast(e.message, "bad"); });
            }, "tiny")),
            h("small", { class: "muted saved-url" }, l.url),
            h("div", { class: "chips actions-bar" },
              h("button", { class: "chip action", onclick: () => go("reader", { url: l.url }) }, icon("web"), t("saved_open")),
              h("button", { class: "chip action", onclick: () => runAction("capture", l.url) }, icon("camera"), t("act_capture")),
              h("button", { class: "chip action", onclick: () => runAction("download", l.url) }, icon("downloads"), t("act_download")),
              h("button", { class: "chip action", onclick: () => copyText(l.url) }, icon("copy"), t("copy_link"))))) : [empty(t("link_empty"), "link")]));
      } catch (error) {
        if (!error.cancelled) toast(error.message, "bad");
      }
    };
    const processNext = async () => {
      try {
        const data = await bridge.call("enlaces", { do: "next" });
        if (data.empty) { toast(t("link_no_pending"), "bad"); return; }
        go("reader", { url: data.link.url });
      } catch (error) {
        if (!error.cancelled) toast(error.message, "bad");
      }
    };
    const cardEl = card(h("div", { class: "search-field" }, icon("link"), input, addButton));
    add(main, cardEl,
      h("button", { class: "btn primary wide", onclick: processNext }, icon("play"), t("link_open_next")),
      h("p", { class: "note" }, icon("info"), t("saved_public_hint")), section(null, list));
    load();
  },
};

// ---------------------------------------------------------------------------
// ---------------------------------------------------------------------------
VIEWS.estado = {
  tab: "apps",
  title: () => t("estado_title"),
  render(main) {
    const box = h("div", { class: "stack" });
    add(main, box);
    fetchView(box, "estado", {}, (data) => fill(box, card(h("h2", {}, t("estado_title")),
      h("p", { role: "status" }, data[lang()] || data.es || "—"))), { fresh: true });
  },
};

// First-launch guided tour lives in webxdc/components/onboarding.js.

// ---------------------------------------------------------------------------
// Start.
// ---------------------------------------------------------------------------
// Paint the shell promptly; keep the immediate HTML mark only until the
// first frame, then keep a brief readable local animation, never await mail.
function finishStartup() {
  // Unlock at the first painted frame: no forced splash wait. The mark
  // fades out non-blocking (pointer-events: none while leaving).
  requestAnimationFrame(() => requestAnimationFrame(() => {
    const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const boot = document.getElementById("boot-mark");
    if (boot && !reduced) {
      boot.classList.add("is-leaving");
      setTimeout(() => boot.remove(), 190);
    } else if (boot) {
      boot.remove();
    }
    const unlock = () => {
      const sheet = document.getElementById("sheet");
      if (sheet && !sheet.hidden) {
        // A sheet opened during startup must keep the background inert until
        // it closes; its saved pre-sheet state was the temporary boot lock.
        sheetBackgroundInert = false;
      } else {
        document.getElementById("app").inert = false;
      }
      window.__michiflinStartupDone = true;
      requestAnimationFrame(() => {
        if (current.view === "home") markVisibleNoticesRead();
        else markInlineVisibleNoticesRead();
      });
      setTimeout(maybeShowFirstRun, reduced ? 0 : 120);
    };
    unlock();
  }));
}
function boot() {
  // Only one dictionary is loaded at startup; never render raw keys if its
  // file is still in flight. A failed load still starts (recovery copy and
  // keys beat a dead splash).
  ensureLanguage(lang()).then(startBoot).catch(startBoot);
}

function startBoot() {
  // If a delayed host script eventually recovers, remove the watchdog message.
  document.getElementById("startup-recovery").hidden = true;
  applyLook(); chrome(); pruneSavedResults();
  setInterval(pruneSavedResults, 3600000);
  setInterval(recoverJobSnapshot, 60000);
  if (!window.webxdc) { $("#view").className = "view"; fill($("#view"), failure(t("no_webxdc"))); window.__michiflinBootReady = true; finishStartup(); return; }
  goTab(current.view);
  window.__michiflinBootReady = true;
  finishStartup();
  // Hosts may throw synchronously, reject, or be offline; none should erase UI.
  Promise.resolve().then(() => window.webxdc.setUpdateListener(update => bridge.receive(update), bridge.startSerial())).then(() => {
    bus.emit("images"); hello(true, true); bridge.watchExpiry();
  }).catch(() => toast(t("sync"), "bad"));
}

boot();


(function installScrollDiscovery() {
  const view = $("#view");
  const cue = h("button", { id: "scroll-discovery", class: "scroll-discovery", hidden: true,
    type: "button", "aria-label": t("more_below"), title: t("more_below"), onclick: () => view.scrollBy({ top: Math.max(160, view.clientHeight * .72),
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }) }, icon("down"), h("span", {}, t("more_below")));
  document.body.append(cue);
  let frame = 0;
  const update = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(() => {
    cue.hidden = current.view === "live_web" || current.view === "community" || view.scrollHeight - view.clientHeight - view.scrollTop < 36;
    cue.querySelector("span").textContent = t("more_below"); cue.setAttribute("aria-label", t("more_below")); cue.title = t("more_below");
  }); };
  view.addEventListener("scroll", update, { passive: true });
  view.addEventListener("toggle", update, true);
  window.addEventListener("resize", update);
  new MutationObserver(update).observe(view, { childList: true, subtree: true });
  if (window.ResizeObserver) new ResizeObserver(update).observe(view);
  update();
})();

/* VIEWS.books provided by installLazyView; books.js replaces it on demand */


let communitySummaryBusy = false;
async function checkCommunitySummary() {
  if (!store.get("help-group.joined", false) || document.visibilityState === "hidden" || communitySummaryBusy || current.view === "community") return;
  communitySummaryBusy = true;
  try {
    const data = await bridge.call("community", { do: "summary" }, { quiet: true });
    if (!data.subscribed) return;
    const old=store.get("help-group.summary", null), seq=Number(data.seq||0);
    if(old!==null && seq>Number(old) && !store.get("notices",[]).some(n=>n.unread&&n.category==="community"))
      notice(lang()==="en"?"New messages in Help Group":"Nuevos mensajes en Grupo de Ayuda","info",{category:"community",target:{view:"community"}});
    store.set("help-group.summary",seq);
  } catch (_) { /* A failed summary does not discard unread state. */ }
  finally { communitySummaryBusy = false; }
}
setInterval(checkCommunitySummary, 90000);
document.addEventListener("visibilitychange", () => { if (document.visibilityState !== "hidden") checkCommunitySummary(); });
bus.on("hello", checkCommunitySummary);

function feedbackNoticeRead(id, revision) {
  const records = store.get("notices", []); let changed = false;
  for (const record of records) {
    if (record.category === "feedback" && record.target?.params?.ticket === id &&
        Number(record.feedbackRevision || 0) <= revision && record.unread) {
      record.unread = false; changed = true;
    }
  }
  if (changed && store.set("notices", records)) { bus.emit("notices"); jobBadge(); }
}
function absorbFeedbackSummary(data) {
  if (!data || !Array.isArray(data.tickets)) return;
  store.set("feedback.active", !!data.active);
  const ids = new Set(data.tickets.map(t => t.id));
  const existing = store.get("notices", []);
  let changed = false;
  for (const n of existing) if (n.category === "feedback" && n.unread && !ids.has(n.target?.params?.ticket)) { n.unread = false; changed = true; }
  if (changed) { store.set("notices", existing); bus.emit("notices"); }
  for (const ticket of data.tickets) recordFeedbackNotice(ticket);
}
function recordFeedbackNotice(ticket) {
  if (!ticket || !/^FB-[0-9]{3,12}$/.test(ticket.id || "") || !Number.isInteger(ticket.revision)) return;
  const records = store.get("notices", []);
  const found = records.find(n => n.category === "feedback" && n.target?.params?.ticket === ticket.id && !n.hidden);
  if (found && Number(found.feedbackRevision || 0) >= ticket.revision) return;
  // Keep one notification per conversation, even when several replies arrive.
  if (found) {
    found.feedbackRevision = ticket.revision; found.unread = true;
    store.set("notices", records); bus.emit("notices"); jobBadge(); return;
  }
  notice((lang() === "en" ? "Updates in Feedback · " : "Novedades en Feedback · ") + ticket.id, "info",
    { category: "feedback", target: { view: "feedback", params: { ticket: ticket.id } } });
  const list = store.get("notices", []);
  const fresh = list.find(n => n.category === "feedback" && n.target?.params?.ticket === ticket.id && !n.hidden);
  if (fresh) { fresh.feedbackRevision = ticket.revision; fresh.unread = true; store.set("notices", list); bus.emit("notices"); jobBadge(); }
}
let feedbackSummaryBusy = false;
async function checkFeedbackSummary() {
  if ((!cache.admin && !store.get("feedback.active", false)) || document.visibilityState === "hidden" || feedbackSummaryBusy) return;
  feedbackSummaryBusy = true;
  try { absorbFeedbackSummary(await bridge.call("feedback", { do: "summary" }, { quiet: true })); }
  catch (_) { /* Metadata is retried, never a user's mutation. */ }
  finally { feedbackSummaryBusy = false; }
}
bridge.pushes.feedback = data => { store.set("feedback.active", true); recordFeedbackNotice(data); };
setInterval(checkFeedbackSummary, 90000);
document.addEventListener("visibilitychange", () => { if (document.visibilityState !== "hidden") checkFeedbackSummary(); });
