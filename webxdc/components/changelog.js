"use strict";

/* ==========================================================================
   Version changelog ("Novedades") — modular component (Wave 8)
   ========================================================================== */
var APP_VERSION = "6.2.1";
var APP_CHANGELOG = [
  {
    version: "6.2.1",
    date: "2026-12",
    headline: { es: "Descargas sin tope diario, protección del servidor y panel de uso 1d/7d/30d", en: "Unlimited daily downloads, host protection & 1d/7d/30d usage analytics" },
    items: [
      { kind: "improved", es: "Eliminado el límite diario de descargas por usuario (USER_DAILY_MB=0); se protegen disco y concurrencia global del servidor (máx. 1 GB/archivo, 4 GB cola compartida, 2 GB File Kit compartido, 2 GB disco libre mínimo).", en: "Removed per-user daily download cap (USER_DAILY_MB=0); reinforced shared host caps (1 GB/file, 4 GB shared queue, 2 GB shared File Kit, 2 GB minimum free disk)." },
      { kind: "improved", es: "Multimedia descargada garantizada como efímera por defecto (no persiste entre relevos ni reinicios, excluida de copias cifradas y purgada al iniciar).", en: "Downloaded media enforced as ephemeral by default (non-persistent across handovers/restarts, excluded from encrypted backups, swept on startup)." },
      { kind: "new", es: "Panel de administración con estadísticas mejoradas por usuario para Hoy, 7 días y 30 días (retención de 35 días), tarjetas KPI, gráfico SVG de tendencia, búsqueda/ordenación, comparativa entre períodos y barra de capacidad del servidor.", en: "Enhanced admin usage analytics for Today, 7 days and 30 days (35-day retention), KPI cards, SVG trend chart, search/sort, period comparison and live host capacity bars." },
    ],
  },
  {
    version: "6.2.0",
    date: "2026-12",
    headline: { es: "Comunidad rediseñada para móvil, iconos SVG y BlockRun gratuito", en: "Mobile-first Community redesign, SVG icons & free BlockRun AI" },
    items: [
      { kind: "improved", es: "Comunidad movida a su propia tarjeta destacada en la pantalla principal con icono de chat SVG (sin emojis).", en: "Community moved to its own dedicated card on the Home screen with a crisp SVG chat icon (no emojis)." },
      { kind: "improved", es: "Diseño móvil a pantalla completa: barra de escritura fija siempre visible sin hacer scroll, buscador plegable e interfaz limpia sin textos innecesarios.", en: "Full-height mobile chat layout: sticky composer always visible without scrolling, collapsible search bar and clutter-free interface." },
      { kind: "improved", es: "Todos los iconos de Comunidad y Feedback reemplazados por iconos vectoriales SVG coherentes en claro y oscuro, con avatares de iniciales.", en: "All Community and Feedback UI icons replaced with crisp monochrome SVG vectors matching light and dark themes, with monogram avatars." },
      { kind: "improved", es: "Feedback para administrador convertido en bandeja de tarjetas filtrable por categoría y estado (sin formulario confuso de auto-envío).", en: "Admin Feedback redesigned as a clean card inbox filterable by category and status (no confusing self-submit form)." },
      { kind: "improved", es: "Salas Anuncios y Guías en modo solo lectura por defecto; solo General queda abierta para conversar.", en: "Notices and Guides rooms set to read-only by default; General stays open for chatting." },
      { kind: "fixed", es: "Eliminación real de mensajes: al borrar un mensaje desaparece por completo sin dejar marcas de 'Mensaje eliminado' para otros usuarios.", en: "True hard-delete for messages: deleted messages vanish completely without leaving 'Message deleted' stubs for others." },
      { kind: "new", es: "Proveedor gratuito sin clave BlockRun (Nemotron 3.5 Bolt/Lightning, Step 5 Preview, Inkling 2) integrado automáticamente.", en: "Keyless free AI gateway BlockRun (Nemotron 3.5 Bolt/Lightning, Step 5 Preview, Inkling 2) added automatically." },
    ],
  },
  {
    version: "6.1.0",
    date: "2026-12",
    headline: { es: "Comunidad privada, Feedback, multi-relay y arquitectura modular", en: "Private Community, Feedback, multi-relay & modular architecture" },
    items: [
      { kind: "new", es: "App Comunidad dentro de la miniapp: salas #anuncios, #general y #ayuda con alias privado (cero correos visibles), pull-only sin notificaciones si no entras, auto-eliminación de mensajes, encuestas, reacciones, respuestas, imágenes temporales ≤ 64 KB fuera del backup y moderación avanzada (Admin / Mod).", en: "In-miniapp Community app: #announcements, #general and #help rooms with private aliases (zero emails visible), pull-only with no notifications unless you join, disappearing messages, polls, reactions, replies, temporary ≤ 64 KB images excluded from backups, and advanced moderation (Admin / Mod)." },
      { kind: "new", es: "Sistema privado de Feedback por tickets (#FB-NNN) accesible desde Ayuda, Ajustes y Comunidad — responde el admin sin exponer correos.", en: "Private ticket-based Feedback (#FB-NNN) accessible from Help, Settings and Community — admin replies without exposing emails." },
      { kind: "fixed", es: "Soporte completo multi-relay de Delta Chat 2.62+: usuarios con 3–4 relays que rotan dirección mantienen acceso y miniapp intactos mediante su huella OpenPGP verificada.", en: "Full Delta Chat 2.62+ multi-relay support: users with 3–4 relays rotating addresses keep access and miniapp bound via verified OpenPGP fingerprint." },
      { kind: "improved", es: "Bot enfocado 100% en chat privado y miniapp: deja de interactuar en grupos públicos y sale automáticamente en silencio si alguien lo agrega.", en: "Bot focused 100% on direct chats and miniapp: stops replying in public groups and silently leaves automatically if added." },
      { kind: "improved", es: "Miniapp desglosada en módulos mantenibles: i18n/es.js + en.js, components/, views/ y styles/.", en: "Miniapp refactored into maintainable modules: i18n/es.js + en.js, components/, views/ and styles/." },
    ],
  },
  {
    version: "6.0.0",
    date: "2026-12",
    headline: { es: "Lector integrado, Biblioteca PDF, Tour y Novedades", en: "Built-in reader, PDF Library, Tour & What's new" },
    items: [
      { kind: "new", es: "Lector offline de libros dentro de la miniapp para PDF, EPUB y TXT (zoom, tonos Claro/Sepia/Noche, búsqueda, marcadores, progreso guardado y lectura en voz alta local).", en: "Offline in-app book reader for PDF, EPUB and TXT (zoom, Light/Sepia/Night tones, in-book search, bookmarks, saved progress and local read-aloud)." },
      { kind: "new", es: "Tour guiado interactivo en el primer inicio (deslizable, solo aparece una vez y se puede repetir desde Ayuda o Ajustes).", en: "Interactive first-launch guided tour (swipeable, shown once automatically and replayable from Help or Settings)." },
      { kind: "new", es: "Sección de Novedades por versión en Configuración y aviso automático único al actualizar.", en: "Versioned What's new section in Settings plus a one-time notice after each upgrade." },
      { kind: "improved", es: "Biblioteca prioriza PDF por defecto con selector rápido para EPUB, TXT o Todos; eliminadas las etiquetas de temas regionales.", en: "Library prioritizes PDF by default with a quick picker for EPUB, TXT or All; removed country-specific topic chips." },
      { kind: "improved", es: "Centro de Ayuda rediseñado con buscador instantáneo, accesos directos y ejemplos prácticos.", en: "Redesigned Help center with instant search, quick shortcuts and practical examples." },
      { kind: "improved", es: "Animación de inicio optimizada para Android WebView (tamaños consistentes, carga síncrona del icono y composición GPU).", en: "Startup splash animation optimized for Android WebView (stable sizing, synchronous icon paint and GPU compositing)." },
      { kind: "improved", es: "Soporte opcional listo para proveedores gratuitos NVIDIA NIM y Cohere; retirado limpiamente GitHub Models (cerrado el 30/07/2026).", en: "Optional support ready for NVIDIA NIM and Cohere free tiers; cleanly retired GitHub Models (shut down 2026-07-30)." },
      { kind: "fixed", es: "Cierre estricto de miniapps antiguas: solo la versión actual puede comunicarse con el bot.", en: "Strict legacy miniapp fencing: only the current release can communicate with the bot." },
    ],
  },
  {
    version: "5.5.0",
    date: "2026-12",
    headline: { es: "8 catálogos de libros, 15 utilidades y Agente autónomo", en: "8 book catalogues, 15 utilities & Autonomous Agent" },
    items: [
      { kind: "new", es: "OpenAlex y arXiv añadidos a la Biblioteca (8 catálogos abiertos y descargables).", en: "Added OpenAlex and arXiv to Library (8 open downloadable catalogues)." },
      { kind: "new", es: "15 Utilidades integradas (12 herramientas 100% sin conexión y sin guardar historial de entradas).", en: "15 integrated Utilities (12 strictly offline, stateless tools)." },
      { kind: "improved", es: "Smart Agent multi-paso con clima, Wikipedia, tasas y cálculo en una sola consulta.", en: "Multi-step Smart Agent combining weather, Wikipedia, rates and calculations in a single query." },
    ],
  },
  {
    version: "5.4.0",
    date: "2026-11",
    headline: { es: "Rediseño visual, Web | Live y panorama de IA", en: "Visual redesign, Web | Live & AI overview" },
    items: [
      { kind: "new", es: "Interfaz renovada con estilos visuales, acentos de color y modo oscuro afinado.", en: "Refreshed interface with visual styles, accent colors and refined dark mode." },
      { kind: "improved", es: "Separación clara entre búsqueda Web y navegador interactivo Live.", en: "Clear separation between Web search and interactive Live browser." },
      { kind: "improved", es: "Panorama en vivo de cuotas y disponibilidad de modelos IA.", en: "Live AI quota and model availability overview." },
    ],
  },
];

function renderChangelogNodes(releases) {
  const es = lang() !== "en";
  const badgeText = {
    new: es ? "Nuevo" : "New",
    improved: es ? "Mejorado" : "Improved",
    fixed: es ? "Corregido" : "Fixed",
  };
  return releases.map((rel, idx) => h("article", { class: "card cl-release" + (idx === 0 ? " is-latest" : "") },
    h("div", { class: "cl-head" },
      h("span", { class: "chip" + (idx === 0 ? " ok" : " subtle") }, "v" + rel.version),
      idx === 0 ? h("span", { class: "cl-current" }, es ? "Versión actual" : "Current") : null,
      h("small", { class: "muted" }, rel.date)),
    h("h3", { class: "cl-title" }, es ? rel.headline.es : rel.headline.en),
    h("ul", { class: "cl-list" }, rel.items.map(item => h("li", {},
      h("span", { class: "cl-badge", "data-kind": item.kind }, badgeText[item.kind] || item.kind),
      h("span", {}, es ? item.es : item.en))))));
}

function openWhatsNewSheet(markSeen = true) {
  const es = lang() !== "en";
  const latest = APP_CHANGELOG[0];
  const dismiss = () => { if (markSeen) store.set("changelog.seen", APP_VERSION); closeSheet(); };
  const body = h("div", { class: "whatsnew-sheet" },
    ...renderChangelogNodes([latest]),
    h("div", { class: "row end wrap" },
      h("button", { class: "btn ghost", onclick: () => { dismiss(); go("changelog"); } }, es ? "Ver historial" : "Full history"),
      h("button", { class: "btn primary", onclick: dismiss }, es ? "Entendido" : "Got it")));
  openSheet(es ? `Novedades · v${latest.version}` : `What's new · v${latest.version}`, body,
    () => { if (markSeen) store.set("changelog.seen", APP_VERSION); });
}

function registerChangelogView() {
  if (typeof VIEWS === "undefined") return;
  VIEWS.changelog = {
    tab: "home",
    title: () => lang() === "en" ? "What's new" : "Novedades",
    render(main) {
      const es = lang() !== "en";
      const activeVer = (typeof cache !== "undefined" && cache.version) || APP_VERSION;
      store.set("changelog.seen", APP_VERSION);
      add(main,
        h("div", { class: "card cl-hero" },
          h("div", { class: "row" },
            h("span", { class: "space-icon", "data-tone": "info" }, icon("info")),
            h("div", { class: "grow" },
              h("b", {}, `Michiflin AI v${activeVer}`),
              h("p", { class: "muted small" }, es
                ? "Historial de mejoras, funciones nuevas y correcciones de cada versión."
                : "History of improvements, new features and fixes for each release."))),
          h("button", { class: "btn ghost small", onclick: () => onboarding(true) }, icon("apps"), " ", es ? "Repetir tour" : "Replay tour")),
        ...renderChangelogNodes(APP_CHANGELOG));
    },
  };
}
