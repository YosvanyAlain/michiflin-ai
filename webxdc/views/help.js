"use strict";

/* ==========================================================================
   Help center view ("Ayuda") — renders the single help catalog generated
   from michiflin/help_catalog.py (views/help-catalog.js), the same source
   as the chat help pages and the local model's Michiflin knowledge.
   The shipped catalog contains member entries only. Administration and
   owner topics (including the Live browser) are not in the package at
   all: they arrive over the bridge for verified admins (helpAdminCatalog)
   and are merged here only for them.
   ========================================================================== */

function registerHelpView() {
  if (typeof VIEWS === "undefined") return;
  VIEWS.help = {
    tab: "home",
    title: () => t("help_title"),
    render(main) {
      const es = lang() !== "en";
      const locale = es ? "es" : "en";
      const base = typeof MICHIFLIN_HELP !== "undefined" ? MICHIFLIN_HELP : null;
      const activeVer = (typeof cache !== "undefined" && cache.version) || APP_VERSION;
      const isAdmin = typeof cache !== "undefined" && !!cache.admin;
      if (isAdmin && typeof ensureHelpAdmin === "function") ensureHelpAdmin();
      const extra = isAdmin && typeof helpAdminCatalog !== "undefined" ? helpAdminCatalog : null;
      const catalog = base ? {
        version: base.version, catalog: base.catalog,
        sections: [...base.sections,
          ...((extra && extra.sections) || []).filter(
            (sec) => !base.sections.some((known) => known.id === sec.id))],
        entries: [...base.entries, ...((extra && extra.entries) || [])],
      } : null;
      const searchBox = field({
        type: "search",
        class: "help-search",
        "aria-label": es ? "Buscar en la ayuda" : "Search help",
        placeholder: es ? "Buscar tema, ej. PDF, comunidad, cuotas, relay, /app…" : "Search topic, e.g. PDF, community, quotas, relay, /app…",
      });
      const list = h("div", { class: "help-list" });
      const emptyMsg = h("p", { class: "muted small", hidden: true },
        es ? "No hay secciones que coincidan con tu búsqueda." : "No help sections match your query.");
      const cards = [];
      if (!catalog) {
        add(list, h("p", { class: "note bad" },
          es ? "La ayuda no se pudo cargar; escribe /ayuda en el chat." : "Help could not load; type /help in chat."));
      } else {
        let first = true;
        for (const section of catalog.sections) {
          if (section.role !== "user" && !isAdmin) continue;
          const entries = catalog.entries.filter(
            (entry) => entry.section === section.id && (entry.role === "user" || isAdmin));
          if (!entries.length) continue;
          const heading = h("h3", { class: "help-section" }, icon(section.icon), " ", section[locale]);
          heading.dataset.section = section.id;
          add(list, heading);
          cards.push({ node: heading, section: section.id, heading: true });
          for (const entry of entries) {
            const text = entry[locale];
            const extras = [];
            if (text.commands) {
              extras.push(h("p", { class: "help-commands" }, h("code", {}, text.commands)));
            }
            // "Abrir" sits right under the title (not buried after the
            // body) and never toggles the card instead of navigating.
            const action = entry.route ? h("div", { class: "help-card-action" },
              h("button", { class: "btn primary small",
                  "aria-label": (es ? "Abrir: " : "Open: ") + text.title,
                  onclick: (event) => {
                    event.preventDefault(); event.stopPropagation(); go(entry.route);
                  } },
                icon("next"), " ", es ? "Abrir" : "Open")) : null;
            const node = h("details", { class: "card help", open: first },
              h("summary", {}, icon(section.icon), h("b", {}, text.title), icon("down", "caret")),
              action,
              rich(text.body, hooksFor()),
              ...extras);
            first = false;
            node.dataset.search = [
              entry.es.title, entry.es.body, entry.es.commands,
              entry.en.title, entry.en.body, entry.en.commands,
              entry.keywords || "",
            ].join(" ").toLocaleLowerCase();
            add(list, node);
            cards.push({ node, section: section.id, heading: false,
              title: (entry.es.title + " " + entry.en.title).toLocaleLowerCase(),
              keywords: (entry.keywords || "").toLocaleLowerCase() });
          }
        }
      }
      const applyFilter = () => {
        const q = searchBox.value.trim().toLocaleLowerCase();
        let visible = 0;
        const sectionVisible = {};
        for (const card of cards) {
          if (card.heading) continue;
          const hit = !q || card.node.dataset.search.includes(q);
          card.node.hidden = !hit;
          if (hit) {
            visible++;
            sectionVisible[card.section] = true;
            card.node.open = !!q;
          }
        }
        for (const card of cards) {
          if (card.heading) card.node.hidden = !!q || !sectionVisible[card.section];
        }
        // Rank search hits: title first, then keywords, then body mentions;
        // clearing the query restores the catalog order with its headings.
        const score = (card) => !q || card.heading ? 0
          : card.title.includes(q) ? 3 : card.keywords.includes(q) ? 2 : 1;
        const ordered = cards.map((card, index) => [card, index])
          .sort((a, b) => score(b[0]) - score(a[0]) || a[1] - b[1]);
        for (const [card] of ordered) list.append(card.node);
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
                ? "Guía completa del bot y la miniapp, sincronizada con la ayuda del chat."
                : "Complete bot and miniapp guide, in sync with the chat help."),
              catalog ? h("small", { class: "muted help-catalog-version" },
                (es ? "Catálogo " : "Catalog ") + catalog.catalog) : null)),
          h("div", { class: "help-quick-row" },
            h("button", { class: "btn primary small", onclick: () => openOnboarding(true) }, icon("apps"), " ", t("tour_again")),
            h("button", { class: "btn ghost small", onclick: () => go("changelog") }, icon("bolt"), " ", es ? "Novedades" : "What's new")),
          searchBox),
        emptyMsg,
        list);
    },
  };
}
