"use strict";

/* ==========================================================================
   Help center view ("Ayuda") — modular view (Wave 8)
   ========================================================================== */
var HELP_TOPICS = [["how", "info"], ["ai", "ai"], ["web", "web"], ["coder", "code"], ["downloads", "downloads"], ["join", "join"], ["rates", "rates"], ["save", "bolt"], ["privacy", "shield"]];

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
          title: es ? "Grupo de Ayuda y Feedback" : "Help Group & Feedback",
          body: es
            ? "Desde **Inicio → Grupo de Ayuda** puedes unirte con un nombre y personalizar tu avatar y color. Es una sola conversación compartida con otros miembros; tus mensajes y adjuntos son visibles para quienes participan. Los adjuntos admiten hasta **256 KB**.\n\nPuedes responder, reaccionar y buscar mensajes. Para una consulta al administrador que no quieras publicar en el grupo, usa **Feedback**."
            : "Open **Home → Help Group** to join with a name and customize your avatar and color. This is one conversation shared with other members; participants can see your messages and attachments. Attachments support up to **256 KB**.\n\nYou can reply, react and search messages. Use **Feedback** for a message to the administrator that you do not want to post in the group.",
          action: [es ? "Abrir Grupo de Ayuda" : "Open Help Group", () => go("community")],
        },
        {
          id: "books",
          glyph: "book",
          title: es ? "Biblioteca de archivos" : "Book file library",
          body: es
            ? "Busca libros y artículos libres en **8 catálogos** (Open Library, Internet Archive, Project Gutenberg, OpenAlex, arXiv, Standard Ebooks, Google Books y Wikisource). Elige entre los formatos disponibles: **PDF**, **EPUB** o **TXT**.\n\nElige el formato disponible para recibir el archivo. Ábrelo después con una aplicación compatible en tu dispositivo."
            : "Search free books and papers across **8 catalogues** (Open Library, Internet Archive, Project Gutenberg, OpenAlex, arXiv, Standard Ebooks, Google Books and Wikisource). Choose an available **PDF**, **EPUB** or **TXT** file.\n\nChoose an available format to receive the file. Then open it in a compatible application on your device.",
          action: [es ? "Abrir Biblioteca" : "Open Library", () => go("books")],
        },
        {
          id: "utilities",
          glyph: "tools",
          title: es ? "Utilidades sin conexión" : "Offline utilities",
          body: es
            ? "En **Apps → Utilidades** hay **12 herramientas locales**: QR, consumo de datos, división de cuentas, texto, porcentajes, contraseñas, URL, fechas, JSON, Base64, hash y color. Funcionan sin consultar al bot. Los campos de contraseñas y texto se procesan en la miniapp.\n\nEl conversor de unidades, la hora y la calculadora consultan al bot y necesitan conexión."
            : "**Apps → Utilities** includes **12 local tools**: QR, data usage, bill splitting, text, percentages, passwords, URL, dates, JSON, Base64, hash and color. They work without contacting the bot. Password and text fields are processed in the miniapp.\n\nThe unit converter, time and calculator contact the bot and need a connection.",
          action: [es ? "Abrir Utilidades" : "Open Utilities", () => go("tools")],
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
          title: es ? "Identidad y chats privados" : "Identity and private chats",
          body: es
            ? "Michiflin AI comprueba la identidad verificada de tu chat. Un cambio de dirección con la misma identidad verificada puede conservar el acceso; una identidad nueva debe completar la admisión.\n\nEl bot funciona **exclusivamente en chat privado 1:1** y miniapp: si alguien lo añade a un grupo público, no responde y sale automáticamente."
            : "Michiflin AI checks your chat’s verified identity. An address change using the same verified identity can retain access; a new identity must complete admission.\n\nThe bot runs **strictly in private 1:1 chats** and the miniapp: if added to a public group, it stays silent and leaves automatically.",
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
      extraTopics.push(
        ...[
          ["feedback", "info", es ? "Feedback privado" : "Private Feedback", es ? "Envía una consulta o sugerencia al administrador sin publicarla en el Grupo de Ayuda. Los administradores disponen de una bandeja para revisar y responder los tickets." : "Send a question or suggestion to the administrator without posting it in Help Group. Administrators have an inbox to review and reply to tickets.", "feedback"],
          ["media", "audio", es ? "YouTube y Música" : "YouTube and Music", es ? "Desde Apps puedes buscar vídeos o música. Buscar no garantiza que la descarga esté disponible: el servicio puede pedir verificación o rechazar un archivo. Los archivos solicitados llegan al chat; revisa su estado en Descargas." : "Search videos or music from Apps. Search results do not guarantee download availability: a service may require verification or reject a file. Requested files arrive in the chat; check progress in Downloads.", "youtube"],
          ["translate", "translate", t("tile_translate"), es ? "Escribe el texto y elige los idiomas antes de traducir. Esta herramienta envía el texto al bot y necesita conexión." : "Enter text and select languages before translating. This tool sends the text to the bot and needs a connection.", "translate"],
          ["weather", "weather", t("tile_weather"), es ? "Consulta una ciudad y comprueba la ubicación, la hora y el estado de los datos. Una respuesta guardada puede mostrarse sin conexión; obtener una nueva necesita al bot." : "Look up a city and check its location, time and data status. A cached response may be shown offline; a new request needs the bot.", "weather"],
          ["news", "news", t("tile_news"), es ? "Consulta noticias y abre una fuente para leerla. Los resultados y la lectura dependen de la conexión y de la disponibilidad del sitio." : "Browse news and open a source to read it. Results and reading depend on connectivity and site availability.", "news"],
          ["notes", "notes", t("tile_notes"), es ? "Guarda notas en esta instalación de la miniapp. Conserva una copia de lo importante antes de borrar sus datos o cambiar de instalación." : "Save notes in this miniapp installation. Keep a copy of important information before clearing its data or changing installations.", "notes"],
          ["health", "health", t("tile_health"), es ? "Revisa el estado comunicado por el bot y la fecha de la respuesta. Una pantalla guardada no confirma por sí sola que el servicio esté conectado ahora." : "Review the status reported by the bot and the response date. A cached screen alone does not confirm the service is currently connected.", "health"],
          ["settings", "settings", t("tab_settings"), es ? "Personaliza idioma y apariencia; revisa conexión, caché y controles de privacidad. Usa Ayuda para repetir el recorrido o consultar novedades. Administración solo aparece para administradores." : "Customize language and appearance; review connection, cache and privacy controls. Use Help to replay the tour or view release notes. Administration appears only for administrators.", "settings"],
        ].map(([id, glyph, title, body, route]) => ({id, glyph, title, body, action: [es ? "Abrir" : "Open", () => go(route)]}))
      );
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
            : key === "web" ? [es ? "Abrir Web" : "Open Web", () => go("web")]
            : key === "rates" ? [es ? "Ver tasas" : "View rates", () => go("rates")]
            : key === "coder" ? [es ? "Abrir Programador" : "Open Coder", () => go("coder")]
            : key === "downloads" ? [es ? "Ver Descargas" : "View Downloads", () => go("downloads")] : null,
        })),
        ...extraTopics.slice(4),
      ];
      // Follow the main navigation, then finish with settings and reference topics.
      const order = ["how", "community", "feedback", "ai", "coder", "web", "live", "media", "translate", "rates", "weather", "news", "utilities", "books", "health", "notes", "downloads", "join", "settings", "save", "privacy", "relays", "commands"];
      entries.sort((a, b) => order.indexOf(a.key || a.id) - order.indexOf(b.key || b.id));
      const cards = entries.filter(item => cache.admin || item.id!=='live').map(item => {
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
            h("button", { class: "btn primary small", onclick: () => openOnboarding(true) }, icon("apps"), " ", t("tour_again")),
            h("button", { class: "btn ghost small", onclick: () => go("changelog") }, icon("bolt"), " ", es ? "Novedades" : "What's new")),
          searchBox),
        emptyMsg,
        list);
    },
  };
}
