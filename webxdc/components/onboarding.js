"use strict";

/* ==========================================================================
   First-launch interactive guided tour — modular component (Wave 8)
   Runs automatically once per installation; replayable from Help or Settings.
   ========================================================================== */
var TOUR_STEPS = [
  {
    icon: "apps",
    tone: "info",
    es: ["Bienvenido a Michiflin AI", "Tu asistente privado en Delta Chat; consultas al bot y a los servicios elegidos. La campana muestra avisos sin leer."],
    en: ["Welcome to Michiflin AI", "Your private assistant in Delta Chat; requests go to the bot and selected services. The bell marks unread notices."],
  },
  {
    icon: "ai",
    tone: "ai",
    es: ["IA y Agente autónomo", "Modelos gratuitos, cuotas en vivo y un Agente que combina búsqueda, clima de tu ciudad y tasas."],
    en: ["AI & Autonomous Agent", "Free models, live quotas and an Agent that combines search, your city weather and rates."],
  },
  {
    icon: "web",
    tone: "web",
    es: ["Web y Descargas", "Busca o pega un enlace; gestiona archivos en Descargas."],
    en: ["Web & Downloads", "Search or paste a link; manage files in Downloads."],
  },
  {
    icon: "book",
    tone: "book",
    es: ["Biblioteca, Grupo de Ayuda y Utilidades", "Libros libres para abrir con otra aplicación, utilidades sin conexión y el Grupo de Ayuda."],
    en: ["Library, Help Group & Utilities", "Open books for an external reader, offline utilities and the Help Group."],
  },
  {
    icon: "settings",
    tone: "shield",
    es: ["Ajustes, Novedades y Feedback", "Tema, idioma, novedades y feedback. Pide la miniapp nueva con /app: cada copia guarda sus datos."],
    en: ["Settings, What's new & Feedback", "Theme, language, news and feedback. New miniapp with /app: each copy keeps its own data."],
  },
];

function onboarding(force = false) {
  if (!force && (store.get("tour_done", false) || store.get("tour_permanent", false))) return;
  const es = lang() !== "en";
  let step = 0, touchX = null;
  const body = h("div", { class: "quick-tour" });
  const markDone = () => {
    store.set("tour_done", true);
    store.set("changelog.seen", `${APP_VERSION}:${typeof APP_MINIAPP_VERSION !== "undefined" ? APP_MINIAPP_VERSION : ""}`);
  };
  const finish = () => { markDone(); closeSheet(); };
  const goStep = next => {
    const clamped = Math.max(0, Math.min(TOUR_STEPS.length - 1, next));
    if (clamped !== step) { step = clamped; draw(); }
  };
  body.addEventListener("touchstart", e => {
    if (e.touches && e.touches.length === 1) touchX = e.touches[0].clientX;
  }, { passive: true });
  body.addEventListener("touchend", e => {
    if (touchX === null || !e.changedTouches || !e.changedTouches.length) return;
    const dx = e.changedTouches[0].clientX - touchX;
    touchX = null;
    if (dx < -42 && step < TOUR_STEPS.length - 1) goStep(step + 1);
    else if (dx > 42 && step > 0) goStep(step - 1);
  }, { passive: true });
  const draw = () => {
    const item = TOUR_STEPS[step], last = step === TOUR_STEPS.length - 1;
    const [heading, copy] = es ? item.es : item.en;
    const dots = h("div", { class: "tour-dots", role: "group", "aria-label": es ? "Pasos del tour" : "Tour steps" },
      TOUR_STEPS.map((_, idx) => h("button", {
        type: "button",
        class: "tour-dot" + (idx === step ? " active" : ""),
        "aria-label": `${idx + 1} / ${TOUR_STEPS.length}`,
        "aria-current": idx === step ? "step" : null,
        onclick: () => goStep(idx),
      })));
    const panel = h("div", { class: "tour-stage" },
      h("div", { class: "tour-hero" },
        h("span", { class: "space-icon tour-icon", "data-tone": item.tone }, icon(item.icon)),
        h("span", { class: "chip subtle" }, `${step + 1} / ${TOUR_STEPS.length}`)),
      h("h3", {}, heading),
      h("p", { class: "tour-copy" }, copy));
    fill(body,
      panel,
      dots,
      h("div", { class: "tour-actions" },
        h("button", { class: "btn ghost", onclick: finish }, t("tour_skip")),
        h("div", { class: "row tight" },
          step > 0 ? h("button", { class: "btn ghost small", onclick: () => goStep(step - 1) }, icon("back"), es ? "Atrás" : "Back") : null,
          h("button", { class: "btn primary", onclick: () => { if (last) finish(); else goStep(step + 1); } },
            last ? t("tour_start") : t("tour_next")))));
  };
  draw();
  openSheet(`${t("quick_tour_title")} · v${APP_VERSION}`, body, markDone);
}

function maybeShowFirstRunOrChangelog() {
  const sheet = document.getElementById("sheet");
  if ((sheet && !sheet.hidden) || !window.webxdc) return;
  if (!store.get("tour_done", false) && !store.get("tour_permanent", false)) {
    onboarding(false);
    return;
  }
  const seen = store.get("changelog.seen", "");
  const currentKey = `${APP_VERSION}:${typeof APP_MINIAPP_VERSION !== "undefined" ? APP_MINIAPP_VERSION : ""}`;
  if (seen !== currentKey && seen !== APP_VERSION) {
    openWhatsNewSheet(true);
  }
}
