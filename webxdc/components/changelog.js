"use strict";

/* ==========================================================================
   Version changelog ("Novedades" / Bot + Miniapp history) — modular component
   ========================================================================== */
var APP_VERSION = "6.2.2";
var APP_MINIAPP_VERSION = "v18";
var APP_MINIAPP_RELEASE = "ui-premium-20261205-v18";

function shortMiniappVersion(release) {
  const raw = String(release || "").trim();
  const match = raw.match(/(?:^|-)v(\d+)$/i);
  return match ? `v${match[1]}` : (raw || APP_MINIAPP_VERSION);
}

var APP_CHANGELOG = [
  {
    scope: "bot",
    version: "6.2.2",
    miniapp: "v18",
    date: "2026-12-05",
    headline: {
      es: "Buscador Web independiente, lector Instant View y Vista real inline",
      en: "Independent Web search, Instant View reader & inline Visual view",
    },
    items: [
      { kind: "new", es: "Búsqueda Web normal desacoplada de You.com: ahora usa Exa MCP público y Bing RSS oficial sin cuota diaria ni bloqueos compartidos con la búsqueda Avanzada.", en: "Standard Web search decoupled from You.com: now powered by public Exa MCP and official Bing RSS with no shared quota or lockouts with Advanced search." },
      { kind: "new", es: "Vista real inline en el lector (op read_visual): renderiza la página en Chromium y la muestra en WebP ligero dentro de la miniapp (Móvil o PC).", en: "Inline Visual view in the reader (read_visual op): renders pages in Chromium as lightweight WebP inside the miniapp (Mobile or Desktop)." },
      { kind: "improved", es: "Noticias prioriza Bing News RSS con enlaces directos abribles (en lugar de redirecciones cifradas de Google News).", en: "News now prioritizes Bing News RSS with direct openable article URLs (instead of encrypted Google News redirects)." },
      { kind: "improved", es: "Imágenes del lector ahora en 3 niveles (No / Ligeras / Nítidas), activadas en Ligeras por defecto, con portada og:image y metadatos editoriales (sitio, autor, fecha y minutos de lectura).", en: "Reader images now support 3 levels (Off / Light / Sharp), defaulting to Light, with og:image cover and editorial metadata (site, author, date, reading time)." },
      { kind: "fixed", es: "Eliminados comentarios HTML que se filtraban como texto visible en el lector, limpiados bloques de búsqueda/menús CMS y separadas las portadas de noticias en tarjetas individuales.", en: "Stripped HTML comments that leaked as visible prose in the reader, cleaned CMS search/header chrome, and split portal homepages into individual cards." },
      { kind: "fixed", es: "Normalización automática de URLs sin https://, desenrollado de enlaces de redirección, prioridad IPv4 en egress y limpieza de avisos repetidos en los logs del servidor.", en: "Automatic https:// normalization for bare domains, redirect-wrapper unwrapping, IPv4 preference in egress, and cleaner server logs." },
    ],
  },
  {
    scope: "bot",
    version: "6.2.1",
    miniapp: "v16",
    date: "2026-12-05",
    headline: { es: "Descargas sin tope diario, protección del servidor y panel de uso 1d/7d/30d", en: "Unlimited daily downloads, host protection & 1d/7d/30d usage analytics" },
    items: [
      { kind: "improved", es: "Eliminado el límite diario de descargas por usuario (USER_DAILY_MB=0); se protegen disco y concurrencia global del servidor (máx. 1 GB/archivo, 4 GB cola compartida, 2 GB File Kit compartido, 2 GB disco libre mínimo).", en: "Removed per-user daily download cap (USER_DAILY_MB=0); reinforced shared host caps (1 GB/file, 4 GB shared queue, 2 GB shared File Kit, 2 GB minimum free disk)." },
      { kind: "improved", es: "Multimedia descargada garantizada como efímera por defecto (no persiste entre relevos ni reinicios, excluida de copias cifradas y purgada al iniciar).", en: "Downloaded media enforced as ephemeral by default (non-persistent across handovers/restarts, excluded from encrypted backups, swept on startup)." },
      { kind: "new", es: "Panel de administración con estadísticas mejoradas por usuario para Hoy, 7 días y 30 días (retención de 35 días), tarjetas KPI, gráfico SVG de tendencia, búsqueda/ordenación, comparativa entre períodos y barra de capacidad del servidor.", en: "Enhanced admin usage analytics for Today, 7 days and 30 days (35-day retention), KPI cards, SVG trend chart, search/sort, period comparison and live host capacity bars." },
      { kind: "fixed", es: "Higiene de logs y workflows: acciones actualizadas a Node 24, reintentos en backups cifrados y silencio de avisos benignos de red IPv6.", en: "Log & workflow hygiene: actions upgraded to Node 24, retries on encrypted backups and suppressed benign IPv6 warnings." },
    ],
  },
  {
    scope: "bot",
    version: "6.2.0",
    miniapp: "v15",
    date: "2026-12-04",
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
    scope: "bot",
    version: "6.1.0",
    miniapp: "v14",
    date: "2026-12-02",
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
    scope: "bot",
    version: "6.0.0",
    miniapp: "v13",
    date: "2026-12-01",
    headline: { es: "Lector integrado, Biblioteca PDF, Tour y Novedades", en: "Built-in reader, PDF Library, Tour & What's new" },
    items: [
      { kind: "new", es: "Lector offline de libros dentro de la miniapp para PDF, EPUB y TXT (zoom, tonos Claro/Sepia/Noche, búsqueda, marcadores, progreso guardado y lectura en voz alta local).", en: "Offline in-app book reader for PDF, EPUB and TXT (zoom, Light/Sepia/Night tones, in-book search, bookmarks, saved progress and local read-aloud)." },
      { kind: "new", es: "Tour guiado interactivo en el primer inicio (deslizable, solo aparece una vez y se puede repetir desde Ayuda o Ajustes).", en: "Interactive first-launch guided tour (swipeable, shown once automatically and replayable from Help or Settings)." },
      { kind: "new", es: "Sección de Novedades por versión en Configuración y aviso automático único al actualizar.", en: "Versioned What's new section in Settings plus a one-time notice after each upgrade." },
      { kind: "improved", es: "Biblioteca prioriza PDF por defecto con selector rápido para EPUB, TXT o Todos; eliminadas las etiquetas de temas regionales.", en: "Library prioritizes PDF by default with a quick picker for EPUB, TXT or All; removed country-specific topic chips." },
      { kind: "improved", es: "Centro de Ayuda rediseñado con buscador instantáneo, accesos directos y ejemplos prácticos.", en: "Redesigned Help center with instant search, quick shortcuts and practical examples." },
      { kind: "fixed", es: "Cierre estricto de miniapps antiguas: solo la versión actual puede comunicarse con el bot.", en: "Strict legacy miniapp fencing: only the current release can communicate with the bot." },
    ],
  },
  {
    scope: "bot",
    version: "5.5.0",
    miniapp: "v12",
    date: "2026-11",
    headline: { es: "8 catálogos de libros, 15 utilidades y Agente autónomo", en: "8 book catalogues, 15 utilities & Autonomous Agent" },
    items: [
      { kind: "new", es: "OpenAlex y arXiv añadidos a la Biblioteca (8 catálogos abiertos y descargables).", en: "Added OpenAlex and arXiv to Library (8 open downloadable catalogues)." },
      { kind: "new", es: "15 Utilidades integradas (12 herramientas 100% sin conexión y sin guardar historial de entradas).", en: "15 integrated Utilities (12 strictly offline, stateless tools)." },
      { kind: "improved", es: "Smart Agent multi-paso con clima, Wikipedia, tasas y cálculo en una sola consulta.", en: "Multi-step Smart Agent combining weather, Wikipedia, rates and calculations in a single query." },
    ],
  },
  {
    scope: "bot",
    version: "5.4.0",
    miniapp: "v11",
    date: "2026-11",
    headline: { es: "Rediseño visual, Web | Live y panorama de IA", en: "Visual redesign, Web | Live & AI overview" },
    items: [
      { kind: "new", es: "Interfaz renovada con estilos visuales, acentos de color y modo oscuro afinado.", en: "Refreshed interface with visual styles, accent colors and refined dark mode." },
      { kind: "improved", es: "Separación clara entre búsqueda Web y navegador interactivo Live.", en: "Clear separation between Web search and interactive Live browser." },
      { kind: "improved", es: "Panorama en vivo de cuotas y disponibilidad de modelos IA.", en: "Live AI quota and model availability overview." },
    ],
  },
];

var MINIAPP_CHANGELOG = [
  {
    scope: "miniapp",
    version: "v18",
    tag: "ui-premium-20261205-v18",
    bot: "6.2.2",
    date: "2026-12-05",
    headline: {
      es: "Lector Instant View editorial, pestaña Vista real inline e historial Bot + App",
      en: "Editorial Instant View reader, inline Visual view tab & Bot + App history",
    },
    items: [
      { kind: "new", es: "Selector superior en el lector: Lectura (Instant View) · Vista real (captura Chromium WebP dentro de la app con Móvil/PC) · Live.", en: "Top reader switcher: Read (Instant View) · Visual view (in-app Chromium WebP capture with Mobile/Desktop) · Live." },
      { kind: "new", es: "Controles rápidos en el lector: tamaño de texto A− / A+ guardado localmente y selector directo de fotos (No / Ligeras / Nítidas) sincronizado con Ajustes.", en: "Quick reader controls: persisted A− / A+ font sizing and 1-tap image toggle (Off / Light / Sharp) synced with Settings." },
      { kind: "improved", es: "Diseño editorial tipo revista: cabecera con sitio, fecha, autor, tiempo de lectura, portada redondeada, tarjetas táctiles para portadas de noticias, citas, código y tablas estilizadas.", en: "Magazine-grade editorial styling: site pill, date, author, reading time, rounded hero cover, tactile news cards, quotes, code blocks and styled tables." },
      { kind: "new", es: "Historial de versiones separado para el Bot y para la Miniapp (.xdc) visible en Configuración y Acerca de.", en: "Dedicated version history for both Bot and Miniapp (.xdc) in Settings and About." },
    ],
  },
  {
    scope: "miniapp",
    version: "v17",
    tag: "ui-premium-20261205-v17",
    bot: "6.2.1",
    date: "2026-12-05",
    headline: {
      es: "Selector «Leer página / Abrir en Live» al pegar enlaces",
      en: "«Read page / Open in Live» picker when pasting URLs",
    },
    items: [
      { kind: "new", es: "Al pegar una URL en Web o Inicio se abre una hoja para elegir entre Leer página (rápido, admite http:// y https://) o Abrir en Live (navegador interactivo HTTPS).", en: "Pasting a URL in Web or Home now opens a sheet to pick Read page (fast, supports http:// and https://) or Open in Live (HTTPS interactive browser)." },
      { kind: "improved", es: "Botón «Abrir en Live» añadido en la barra del lector y en la pantalla de error de lectura.", en: "Added «Open in Live» shortcut in the reader toolbar and error card." },
      { kind: "fixed", es: "Validación segura de esquemas en la barra de búsqueda (rechaza ftp://, javascript:, data:, file:// y credenciales en URL).", en: "Hardened URL scheme checks in search bar (rejects ftp://, javascript:, data:, file:// and embedded credentials)." },
    ],
  },
  {
    scope: "miniapp",
    version: "v16",
    tag: "ui-premium-20261205-v16",
    bot: "6.2.1",
    date: "2026-12-05",
    headline: {
      es: "Panel de analíticas 1d/7d/30d y barra de capacidad",
      en: "1d/7d/30d analytics dashboard & capacity bars",
    },
    items: [
      { kind: "new", es: "Gráficos SVG de tendencia, tarjetas KPI, buscador de usuarios y barras de disco/cola en Administración.", en: "SVG trend charts, KPI cards, user search/sort and disk/queue bars in Admin." },
      { kind: "improved", es: "Ajustes responsivos móviles desde 280 px de ancho.", en: "Responsive mobile layout verified down to 280 px width." },
    ],
  },
  {
    scope: "miniapp",
    version: "v15",
    tag: "ui-premium-20261204-v15",
    bot: "6.2.0",
    date: "2026-12-04",
    headline: {
      es: "Comunidad móvil a pantalla completa e iconos SVG",
      en: "Full-screen mobile Community & SVG icons",
    },
    items: [
      { kind: "improved", es: "Composer fijo inferior en Comunidad, avatares de iniciales e iconos SVG monocromos.", en: "Sticky bottom composer in Community, monogram avatars and monochrome SVG icons." },
      { kind: "improved", es: "Bandeja de tickets de Feedback filtrable para administradores.", en: "Filterable Feedback ticket inbox for administrators." },
    ],
  },
  {
    scope: "miniapp",
    version: "v14",
    tag: "ui-premium-20261202-v14",
    bot: "6.1.0",
    date: "2026-12-02",
    headline: {
      es: "Módulos WebXDC, Comunidad privada y tickets Feedback",
      en: "Modular WebXDC, private Community & Feedback tickets",
    },
    items: [
      { kind: "new", es: "Vistas iniciales de Comunidad (#anuncios, #general, #ayuda) y Feedback.", en: "Initial Community (#announcements, #general, #help) and Feedback views." },
      { kind: "improved", es: "Código separado en i18n/, components/, views/ y styles/.", en: "Modularized into i18n/, components/, views/ and styles/." },
    ],
  },
  {
    scope: "miniapp",
    version: "v13",
    tag: "ui-premium-20261201-v13",
    bot: "6.0.0",
    date: "2026-12-01",
    headline: {
      es: "Lector offline PDF/EPUB/TXT, Tour guiado y Novedades",
      en: "Offline PDF/EPUB/TXT reader, guided Tour & What's new",
    },
    items: [
      { kind: "new", es: "Lector de libros con temas Claro/Sepia/Noche, búsqueda y marcadores.", en: "Book reader with Light/Sepia/Night themes, search and bookmarks." },
      { kind: "new", es: "Splash optimizado para Android WebView y centro de Ayuda renovado.", en: "Optimized splash for Android WebView and refreshed Help center." },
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
  return releases.map((rel, idx) => {
    const isMiniapp = rel.scope === "miniapp";
    const mainChip = isMiniapp ? `App ${rel.version}` : `Bot v${rel.version}`;
    const companionChip = isMiniapp
      ? (rel.bot ? `Bot v${rel.bot}` : "")
      : (rel.miniapp ? `App ${rel.miniapp}` : "");
    const isCurrent = isMiniapp ? rel.version === APP_MINIAPP_VERSION : rel.version === APP_VERSION;
    return h("article", { class: "card cl-release" + (isCurrent ? " is-latest" : "") },
      h("div", { class: "cl-head" },
        h("span", { class: "chip" + (isCurrent ? " ok" : " subtle") }, mainChip),
        companionChip ? h("span", { class: "chip subtle" }, companionChip) : null,
        isCurrent && idx === 0 ? h("span", { class: "cl-current" }, es ? "Actual" : "Current") : null,
        h("small", { class: "muted" }, rel.date)),
      rel.tag ? h("small", { class: "muted cl-tag" }, rel.tag) : null,
      h("h3", { class: "cl-title" }, es ? rel.headline.es : rel.headline.en),
      h("ul", { class: "cl-list" }, rel.items.map(item => h("li", {},
        h("span", { class: "cl-badge", "data-kind": item.kind }, badgeText[item.kind] || item.kind),
        h("span", {}, es ? item.es : item.en)))));
  });
}

function openWhatsNewSheet(markSeen = true) {
  const es = lang() !== "en";
  const latest = APP_CHANGELOG[0];
  const latestApp = MINIAPP_CHANGELOG[0];
  const dismiss = () => { if (markSeen) store.set("changelog.seen", `${APP_VERSION}:${APP_MINIAPP_VERSION}`); closeSheet(); };
  const body = h("div", { class: "whatsnew-sheet" },
    ...renderChangelogNodes([latest, latestApp]),
    h("div", { class: "row end wrap" },
      h("button", { class: "btn ghost", onclick: () => { dismiss(); go("changelog"); } }, es ? "Ver historial completo" : "Full history"),
      h("button", { class: "btn primary", onclick: dismiss }, es ? "Entendido" : "Got it")));
  openSheet(es ? `Novedades · v${latest.version} (${APP_MINIAPP_VERSION})` : `What's new · v${latest.version} (${APP_MINIAPP_VERSION})`, body,
    () => { if (markSeen) store.set("changelog.seen", `${APP_VERSION}:${APP_MINIAPP_VERSION}`); });
}

function registerChangelogView() {
  if (typeof VIEWS === "undefined") return;
  VIEWS.changelog = {
    tab: "home",
    title: () => lang() === "en" ? "Version history" : "Historial de versiones",
    render(main, params = {}) {
      const es = lang() !== "en";
      const activeVer = (typeof cache !== "undefined" && cache.version) || APP_VERSION;
      const activeRelease = (typeof cache !== "undefined" && cache.release) || APP_MINIAPP_RELEASE;
      const activeAppShort = shortMiniappVersion(activeRelease);
      const activeBuild = (typeof cache !== "undefined" && cache.build) || "";
      store.set("changelog.seen", `${APP_VERSION}:${APP_MINIAPP_VERSION}`);

      let filter = ["all", "bot", "miniapp"].includes(params.tab) ? params.tab : "all";
      const listBox = h("div", { class: "stack" });
      const drawList = () => {
        if (filter === "bot") {
          fill(listBox, ...renderChangelogNodes(APP_CHANGELOG));
        } else if (filter === "miniapp") {
          fill(listBox, ...renderChangelogNodes(MINIAPP_CHANGELOG));
        } else {
          fill(listBox,
            h("h3", { class: "cl-section-label" }, es ? "Miniapp (.xdc)" : "Miniapp (.xdc)"),
            ...renderChangelogNodes(MINIAPP_CHANGELOG),
            h("h3", { class: "cl-section-label" }, es ? "Bot (servidor)" : "Bot (server)"),
            ...renderChangelogNodes(APP_CHANGELOG));
        }
      };
      const switcher = segmented(filter, [
        ["all", es ? "Todo" : "All", "apps"],
        ["miniapp", es ? `Miniapp (${activeAppShort})` : `Miniapp (${activeAppShort})`, "web"],
        ["bot", `Bot (v${activeVer})`, "tools"],
      ], (val) => { filter = val; drawList(); });

      add(main,
        h("div", { class: "card cl-hero" },
          h("div", { class: "row" },
            h("span", { class: "space-icon", "data-tone": "info" }, icon("info")),
            h("div", { class: "grow" },
              h("b", {}, "Michiflin AI"),
              h("p", { class: "muted small" }, es
                ? "Historial de versiones del bot (servidor) y de la miniapp (.xdc)."
                : "Version history for both the bot (server) and the miniapp (.xdc)."))),
          h("div", { class: "cl-versions-strip" },
            h("div", { class: "cl-ver-pill" },
              h("small", { class: "muted" }, es ? "Bot" : "Bot"),
              h("b", {}, `v${activeVer}`)),
            h("div", { class: "cl-ver-pill" },
              h("small", { class: "muted" }, "Miniapp"),
              h("b", {}, activeAppShort)),
            activeBuild ? h("div", { class: "cl-ver-pill" },
              h("small", { class: "muted" }, "Build"),
              h("b", {}, activeBuild)) : null),
          h("div", { class: "row wrap" },
            h("small", { class: "muted grow cl-tag" }, activeRelease),
            h("button", { class: "btn ghost small", onclick: () => onboarding(true) }, icon("apps"), " ", es ? "Repetir tour" : "Replay tour"))),
        switcher,
        listBox);
      drawList();
    },
  };
}
