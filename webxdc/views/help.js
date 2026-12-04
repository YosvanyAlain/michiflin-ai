"use strict";

/* ==========================================================================
   Help center view ("Ayuda") — modular view (Wave 8)
   ========================================================================== */
var HELP_TOPICS = [["how", "info"], ["ai", "ai"], ["web", "web"], ["rates", "rates"], ["coder", "code"], ["downloads", "downloads"], ["join", "join"], ["save", "bolt"], ["privacy", "shield"]];

function registerHelpView() {
  if (typeof VIEWS === "undefined") return;
  VIEWS.help = {
    tab: "home",
    title: () => t("help_title"),
    render(main) {
      const es = lang() !== "en";
      const activeVer = (typeof cache !== "undefined" && cache.version) || APP_VERSION;
      const extraTopics = [
        {
          id: "community",
          glyph: "chatDots",
          title: es ? "Comunidad privada y Feedback" : "Private Community & Feedback",
          body: es
            ? "Desde la pantalla de **Inicio → Comunidad** accedes a las salas (`#Anuncios` y `#Guías y notas` en solo lectura, más `#General` para conversar) usando **solo tu alias** — nunca se muestran correos ni claves. Si no entras, **no recibes ninguna notificación**.\n\nLos mensajes caducan automáticamente (y puedes elegir temporizador por mensaje: 15 min, 1 h o 24 h). Las imágenes son temporales (máx. 64 KB, borradas en 4 h y excluidas de copias de seguridad). También puedes enviar **Feedback privado por ticket** directo al administrador."
            : "Open **Home → Community** to enter the rooms (`#Announcements` and `#Guides & notes` read-only, plus `#General` for open chat) using **only your alias** — emails and keys are never shown. If you don't open it, **you receive zero notifications**.\n\nMessages auto-expire (plus per-message burn timers: 15m, 1h or 24h). Images are temporary (max 64 KB, purged in 4h and excluded from backups). You can also send **private ticket Feedback** straight to the administrator.",
          action: [es ? "Abrir Comunidad" : "Open Community", () => go("community")],
        },
        {
          id: "books",
          glyph: "book",
          title: es ? "Biblioteca y lector integrado" : "Library & built-in reader",
          body: es
            ? "Busca libros y artículos libres en **8 catálogos** (Open Library, Internet Archive, Project Gutenberg, OpenAlex, arXiv, Standard Ebooks, Google Books y Wikisource). Prioriza **PDF por defecto**, y puedes cambiar a **EPUB**, **TXT** o **Todos**.\n\nAl guardar un libro en **Mi biblioteca**, toca **Leer** para abrirlo sin conexión dentro de la miniapp: PDF con zoom, tonos Claro/Sepia/Noche y búsqueda; EPUB paginado y seguro; TXT con tipografía, tamaño, marcadores y lectura en voz alta local."
            : "Search free books and papers across **8 catalogues** (Open Library, Internet Archive, Project Gutenberg, OpenAlex, arXiv, Standard Ebooks, Google Books and Wikisource). **PDF is default**, and you can switch to **EPUB**, **TXT** or **All**.\n\nAfter saving a book to **My library**, tap **Read** to open it offline inside the miniapp: PDF with zoom, Light/Sepia/Night tones and search; safe paginated EPUB; TXT with font, size, bookmarks and local read-aloud.",
          action: [es ? "Abrir Biblioteca" : "Open Library", () => go("books")],
        },
        {
          id: "utilities",
          glyph: "tools",
          title: es ? "Utilidades sin conexión" : "Offline utilities",
          body: es
            ? "Desde **Apps → Utilidades** accedes a **15 herramientas** (12 funcionan 100% sin conexión y sin guardar historial): calculadora, conversor de unidades, divisor de cuentas, generador de códigos QR, notas rápidas, cronómetro, contraseñas, contador de texto y más."
            : "Open **Apps → Utilities** for **15 tools** (12 work 100% offline with zero saved input history): calculator, unit converter, bill splitter, QR code generator, quick notes, timer, passwords, text counter and more.",
          action: [es ? "Abrir Utilidades" : "Open Utilities", () => go("utilities")],
        },
        {
          id: "live",
          glyph: "web",
          title: es ? "Web vs. Navegador Live" : "Web vs. Live browser",
          body: es
            ? "**Web** sirve para búsquedas rápidas, Wikipedia, noticias y leer páginas en modo ligero. **Live** abre un navegador interactivo con capturas y toques reales cuando una página requiere botones o navegación compleja."
            : "**Web** gives fast search, Wikipedia, news and lightweight article reading. **Live** opens an interactive screenshot-based browser when a site requires buttons or richer navigation.",
          action: [es ? "Abrir Web" : "Open Web", () => go("web")],
        },
        {
          id: "relays",
          glyph: "shield",
          title: es ? "Múltiples relays y grupos" : "Multiple relays & groups",
          body: es
            ? "Delta Chat moderno asigna 3 o 4 relays automáticos a cada perfil. Michiflin AI valida tu **clave OpenPGP verificada**, así que si tu app cambia de relay sigues teniendo acceso sin perder tu miniapp.\n\nEl bot funciona **exclusivamente en chat privado 1:1** y miniapp: si alguien lo añade a un grupo público, no responde y sale automáticamente."
            : "Modern Delta Chat assigns 3–4 automatic relays per profile. Michiflin AI validates your **verified OpenPGP key**, so relay rotation never locks you out of your miniapp.\n\nThe bot runs **strictly in private 1:1 chats** and the miniapp: if added to a public group, it stays silent and leaves automatically.",
        },
        {
          id: "commands",
          glyph: "info",
          title: es ? "Comandos rápidos en el chat" : "Quick chat commands",
          body: es
            ? "También puedes escribir directo en tu chat privado con el bot:\n- **/app** — recibir o actualizar a la miniapp más reciente\n- **/ai** texto — preguntar directo a la IA\n- **/model** — ver modelos y cuotas activas\n- **/image** texto — generar imagen\n- **/weather** ciudad · **/rate** — clima y tasas de referencia\n- **/help** — ayuda paginada en texto"
            : "You can also type directly in your private chat with the bot:\n- **/app** — get or upgrade to the latest miniapp\n- **/ai** text — ask AI directly\n- **/model** — view active models and quotas\n- **/image** text — generate an image\n- **/weather** city · **/rate** — weather and reference rates\n- **/help** — paginated text help",
        },
      ];
      const searchBox = field({
        type: "search",
        class: "help-search",
        "aria-label": es ? "Buscar en la ayuda" : "Search help",
        placeholder: es ? "Buscar tema, ej. PDF, comunidad, cuotas, relay, /app…" : "Search topic, e.g. PDF, community, quotas, relay, /app…",
      });
      const list = h("div", { class: "help-list" });
      const emptyMsg = h("p", { class: "muted small", hidden: true },
        es ? "No hay secciones que coincidan con tu búsqueda." : "No help sections match your query.");
      const entries = [
        ...HELP_TOPICS.slice(0, 1).map(([key, glyph]) => ({ key, glyph, title: t(`help_${key}_t`), body: t(`help_${key}_b`), open: true })),
        ...extraTopics.slice(0, 4),
        ...HELP_TOPICS.slice(1).map(([key, glyph]) => ({
          key, glyph, title: t(`help_${key}_t`), body: t(`help_${key}_b`),
          action: key === "ai" ? [es ? "Abrir IA" : "Open AI", () => go("ai")]
            : key === "rates" ? [es ? "Ver tasas" : "View rates", () => go("rates")]
            : key === "coder" ? [es ? "Abrir Programador" : "Open Coder", () => go("coder")]
            : key === "downloads" ? [es ? "Ver Descargas" : "View Downloads", () => go("downloads")] : null,
        })),
        ...extraTopics.slice(4),
      ];
      const cards = entries.map(item => {
        const node = h("details", { class: "card help", open: !!item.open },
          h("summary", {}, icon(item.glyph), h("b", {}, item.title), icon("down", "caret")),
          rich(item.body, hooksFor()),
          item.action ? h("div", { class: "help-card-action" },
            h("button", { class: "btn ghost small", onclick: item.action[1] }, item.action[0], " ", icon("next"))) : null);
        node.dataset.search = (item.title + " " + item.body).toLocaleLowerCase();
        return node;
      });
      add(list, ...cards);
      const applyFilter = () => {
        const q = searchBox.value.trim().toLocaleLowerCase();
        let visible = 0;
        cards.forEach((node, idx) => {
          const hit = !q || node.dataset.search.includes(q);
          node.hidden = !hit;
          if (hit) {
            visible++;
            node.open = q ? true : idx === 0;
          }
        });
        emptyMsg.hidden = visible > 0;
      };
      searchBox.addEventListener("input", applyFilter);
      add(main,
        h("section", { class: "card help-hero" },
          h("div", { class: "row" },
            h("span", { class: "space-icon", "data-tone": "info" }, icon("help")),
            h("div", { class: "grow" },
              h("div", { class: "row tight" },
                h("b", {}, es ? "Centro de ayuda" : "Help center"),
                h("span", { class: "chip subtle" }, "v" + activeVer)),
              h("small", { class: "muted" }, es
                ? "Guía rápida, atajos y respuestas para aprovechar Michiflin AI."
                : "Quick guide, shortcuts and answers to get the most out of Michiflin AI."))),
          h("div", { class: "help-quick-row" },
            h("button", { class: "btn primary small", onclick: () => onboarding(true) }, icon("apps"), " ", t("tour_again")),
            h("button", { class: "btn ghost small", onclick: () => go("community", { tab: "feedback" }) }, icon("info"), " ", t("feedback_send")),
            h("button", { class: "btn ghost small", onclick: () => go("changelog") }, icon("bolt"), " ", es ? "Novedades" : "What's new")),
          searchBox),
        emptyMsg,
        list);
    },
  };
}
