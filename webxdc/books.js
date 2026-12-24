"use strict";
// Search, file delivery and the private saved-file library. No ebook parsing or reader.
window.BookShelf = (() => {
  const DB_NAME = "michiflin-reading-library-v1";
  const database = () =>
    new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, 2);
      let abandoned = false;
      request.onupgradeneeded = (event) => {
        const db = request.result,
          tx = request.transaction;
        if (!db.objectStoreNames.contains("books"))
          db.createObjectStore("books", { keyPath: "id" });
        const hadOriginals = db.objectStoreNames.contains("originals");
        if (!hadOriginals) db.createObjectStore("originals");
        if (event.oldVersion === 1 && !hadOriginals) {
          // Atomically move old inline buffers into the new store. Keep any old
          // decoded text as well; a failed upgrade rolls back both stores.
          const cursor = tx.objectStore("books").openCursor(),
            originals = tx.objectStore("originals");
          cursor.onsuccess = () => {
            try {
              const row = cursor.result;
              if (!row) return;
              const book = row.value,
                data = book && book.original_bytes;
              if (
                book &&
                typeof book.id === "string" &&
                (data instanceof ArrayBuffer || ArrayBuffer.isView(data))
              ) {
                const meta = { ...book, original_available: true };
                delete meta.original_bytes;
                if (
                  book.original_format === "txt" &&
                  typeof book.text === "string"
                )
                  meta.original_text_length = book.text.length;
                originals.put(data, book.id);
                row.update(meta);
              }
              row.continue();
            } catch (_) {
              try {
                tx.abort();
              } catch (_) {}
            }
          };
        }
      };
      request.onsuccess = () => {
        const db = request.result;
        if (abandoned) {
          db.close();
          return;
        }
        db.onversionchange = () => db.close();
        resolve(db);
      };
      request.onerror = () => reject(new Error("storage"));
      request.onblocked = () => {
        abandoned = true;
        reject(new Error("storage"));
      };
    });
  async function operation(mode, action) {
    const db = await database();
    try {
      return await new Promise((resolve, reject) => {
        const tx = db.transaction("books", mode),
          request = action(tx.objectStore("books"));
        tx.oncomplete = () => resolve(request.result);
        tx.onerror = tx.onabort = () => reject(new Error("storage"));
      });
    } finally {
      db.close();
    }
  }
  // WebKit hosts may reject Blob/File values in IndexedDB. Store ArrayBuffers
  // in a separate object store and load only the book being opened/exported;
  // browsing the shelf must not materialize hundreds of megabytes of books.
  const allMeta = () =>
    operation("readonly", (objectStore) => objectStore.getAll());

  const mime = {
    pdf: "application/pdf",
    epub: "application/epub+zip",
    txt: "text/plain",
  };
  async function digest(bytes) {
    if (!crypto.subtle) throw Error("SHA-256 unavailable");
    return [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))]
      .map((x) => x.toString(16).padStart(2, "0"))
      .join("");
  }
  async function originalBytes(book) {
    if (book.original_bytes) return book.original_bytes;
    const db = await database();
    try {
      return await new Promise((resolve, reject) => {
        const tx = db.transaction("originals", "readonly"),
          r = tx.objectStore("originals").get(book.id);
        tx.oncomplete = () => resolve(r.result);
        tx.onerror = tx.onabort = () => reject(Error("storage"));
      });
    } finally {
      db.close();
    }
  }
  async function exportBook(book) {
    if (book.original_format) {
      const bytes = await originalBytes(book);
      if (!bytes || !mime[book.original_format])
        throw Error("Original unavailable");
      if (
        book.original_sha256 &&
        (await digest(bytes)) !== book.original_sha256
      )
        throw Error("SHA-256 mismatch");
      exportSheet(
        new Blob([bytes], { type: mime[book.original_format] }),
        book.original_name || book.title + "." + book.original_format,
      );
    } else if (typeof book.text === "string" && book.text.trim()) {
      exportSheet(
        new Blob([book.text], { type: mime.txt }),
        book.title + ".txt",
      );
    } else throw Error("Original unavailable");
  }
  async function removeBook(id) {
    const db = await database();
    try {
      await new Promise((resolve, reject) => {
        const tx = db.transaction(["books", "originals"], "readwrite");
        tx.objectStore("books").delete(id);
        tx.objectStore("originals").delete(id);
        tx.oncomplete = resolve;
        tx.onerror = tx.onabort = () => reject(Error("storage"));
      });
    } finally {
      db.close();
    }
  }

  let revision = 0;
  const safeURL = (value) => {
    try {
      const u = new URL(value);
      return u.protocol === "https:" && !u.username && !u.password
        ? u.href
        : "";
    } catch (_) {
      return "";
    }
  };
  const leave = () => {
    revision++;
  };

  // Generated covers: catalogue results carry no artwork, and fetching
  // cover images would break the offline/no-network rule. A deterministic
  // hash of title+authors picks a cloth palette and pattern, so the same
  // book wears the same cover in results and in "My library".
  const COVER_CLOTHS = [
    ["#123c33", "#1d5c4d", "#e9f5ee"], ["#3b2340", "#5b3560", "#f3e8f7"],
    ["#5c2e1e", "#8a4a2b", "#fbeee2"], ["#1d3557", "#2e5987", "#e8f1fb"],
    ["#5f1f2e", "#8c2f45", "#fbe9ee"], ["#274156", "#3d6a8a", "#e6f2f8"],
    ["#4a3a14", "#77601f", "#f7efda"], ["#173f35", "#146356", "#e2f4ef"],
    ["#33272e", "#57414e", "#f4e9ef"], ["#243b2a", "#3d6146", "#eaf4ec"],
  ];
  function coverArt(book, meta) {
    const authors = Array.isArray(book.authors) ? book.authors : [];
    const seed = `${book.title || ""}|${authors.join(",")}`.toLowerCase();
    let hash = 0x811c9dc5;
    for (let i = 0; i < seed.length; i++) {
      hash ^= seed.charCodeAt(i);
      hash = Math.imul(hash, 0x01000193) >>> 0;
    }
    const [deep, light, ink] = COVER_CLOTHS[hash % COVER_CLOTHS.length];
    const initial = (String(book.title || "").match(/[\p{L}\p{N}]/u) || ["§"])[0]
      .toLocaleUpperCase();
    const surname = authors.length
      ? String(authors[0]).trim().split(/\s+/).pop().toLocaleUpperCase() : "";
    return h("span", {
        class: "book-cover book-cover-art", "aria-hidden": "true",
        "data-pattern": String((hash >> 4) % 4),
        style: `background:linear-gradient(150deg, ${light}, ${deep} 78%);color:${ink}`,
      },
      surname ? h("span", { class: "book-cover-author" }, surname) : null,
      h("span", { class: "book-cover-initial" }, initial),
      h("span", { class: "book-cover-rule" }),
      meta ? h("span", { class: "book-cover-meta" }, meta) : null);
  }
  const SOURCE_LABELS = {
    gutenberg: "Gutenberg", openlibrary: "Open Library", archive: "Archive",
    doab: "DOAB", semanticscholar: "Semantic Scholar", google: "Google Books",
    standard: "Standard Ebooks", wikisource: "Wikisource",
    openalex: "OpenAlex", arxiv: "arXiv", web: "Web",
  };
  const sourceLabel = (source) => SOURCE_LABELS[source] || source || "";
  function mount(main) {
    const es = lang() !== "en",
      say = (a, b) => (es ? a : b);
    let source = store.get("books.source", "all"),
      language = store.get("books.language", ""),
      page = 0,
      busy = false;
    const seen = new Set();
    const query = field({
      type: "search",
      value: store.get("books.query", ""),
      placeholder: say("Título, autor o tema", "Title, author or topic"),
      "aria-label": say("Buscar libros", "Search books"),
    });
    const shelf = h("div", { class: "book-shelf" }),
      status = h("p", { class: "muted small", role: "status" });
    const catalogue = select(
      source,
      [
        ["all", say("Todos los catálogos", "All catalogues")],
        ["gutenberg", "Project Gutenberg"],
        ["openlibrary", "Open Library"],
        ["archive", "Internet Archive"],
        ["doab", "DOAB"],
        ["semanticscholar", "Semantic Scholar"],
        ["openalex", "OpenAlex"],
        ["arxiv", "arXiv"],
        ["standard", "Standard Ebooks"],
        ["google", "Google Books"],
        ["wikisource", "Wikisource"],
      ],
      (value) => {
        source = value;
        store.set("books.source", value);
        invalidate();
      },
    );
    catalogue.setAttribute("aria-label", say("Catálogo", "Catalogue"));
    const languages = select(
      language,
      [
        ["", say("Todos los idiomas", "All languages")],
        ["es", "Español"],
        ["en", "English"],
        ["fr", "Français"],
        ["pt", "Português"],
      ],
      (value) => {
        language = value;
        store.set("books.language", value);
        invalidate();
      },
    );
    languages.setAttribute(
      "aria-label",
      say("Idioma del libro", "Book language"),
    );
    const search = h(
      "button",
      { type: "submit", class: "btn primary" },
      icon("search"),
      t("act_search"),
    );
    const more = h(
      "button",
      { class: "btn ghost wide", hidden: true, onclick: () => find(true) },
      t("book_more_books"),
    );
    function invalidate() {
      revision++;
      busy = false;
      page = 0;
      seen.clear();
      fill(shelf);
      more.hidden = true;
      search.disabled = false;
      status.textContent = say(
        "Escribe una búsqueda para consultar el catálogo.",
        "Enter a search to query the catalogue.",
      );
    }
    query.addEventListener("input", invalidate);
    function show(book) {
      if (
        !book ||
        typeof book.id !== "string" ||
        typeof book.title !== "string" ||
        seen.has(book.id)
      )
        return;
      const downloads = (
        Array.isArray(book.downloads) ? book.downloads : []
      ).filter(
        (x) =>
          x &&
          ["pdf", "epub", "txt"].includes(x.format) &&
          safeURL(x.url) &&
          typeof x.token === "string" &&
          /^v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(x.token),
      );
      if (!downloads.length) return;
      seen.add(book.id);
      const formats = h(
        "select",
        { class: "input book-format", "aria-label": say("Formato de descarga", "Download format") },
        ...downloads.map((x, i) =>
          h("option", { value: String(i) }, x.format.toUpperCase()),
        ),
      );
      const selected = () => downloads[Number(formats.value) || 0];
      const actions = h(
        "div",
        { class: "book-actions" },
        h(
          "button",
          {
            class: "btn primary small",
            onclick: () => {
              const file = selected();
              if (file)
                runAction("download", file.url, 0, "", "chat", {
                  title: book.title,
                  format: file.format,
                  token: file.token,
                });
            },
          },
          icon("downloads"),
          say("Recibir archivo", "Receive file"),
        ),
      );
      if (linkDeliveryAvailable())
        add(
          actions,
          h(
            "button",
            {
              class: "chip action delivery-link",
              onclick: () => {
                const file = selected();
                if (file)
                  runAction("download", file.url, 0, "", "link", {
                    title: book.title,
                    format: file.format,
                    token: file.token,
                  });
              },
            },
            icon("link"),
            say("Subir a s3", "Upload to s3"),
          ),
        );
      const details = h(
        "button",
        {
          class: "btn ghost small",
          onclick: () =>
            openSheet(book.title, [
              h(
                "p",
                {},
                book.description ||
                  say(
                    "Sin descripción disponible.",
                    "No description available.",
                  ),
              ),
              h(
                "p",
                { class: "muted small" },
                [sourceLabel(book.source), book.year].filter(Boolean).join(" · "),
              ),
            ]),
        },
        icon("info"),
        say("Detalles", "Details"),
      );
      add(
        shelf,
        h(
          "article",
          { class: "card book-card" },
          coverArt(book, [sourceLabel(book.source), book.year].filter(Boolean).join(" · ")),
          h(
            "div",
            { class: "book-card-info" },
            h("h3", { class: "book-title" }, book.title),
            h(
              "p",
              { class: "muted small" },
              (Array.isArray(book.authors) ? book.authors : []).join(", "),
            ),
            formats,
            actions,
            details,
          ),
        ),
      );
    }
    async function find(append = false) {
      const q = query.value.trim();
      if (!q || busy) return;
      const ticket = ++revision,
        requested = append ? page + 1 : 1;
      if (!append) {
        seen.clear();
        fill(shelf);
        page = 0;
      }
      busy = true;
      search.disabled = true;
      more.hidden = true;
      status.textContent = say(
        "Consultando catálogos…",
        "Searching catalogues…",
      );
      store.set("books.query", q);
      try {
        const data = await bridge.call("books", {
          do: "search",
          source,
          q,
          page: requested,
          language,
        });
        if (!shelf.isConnected || ticket !== revision) return;
        if (!Array.isArray(data.books))
          throw Error(
            say(
              "Respuesta de catálogo no válida.",
              "Invalid catalogue response.",
            ),
          );
        page = requested;
        data.books.forEach(show);
        more.hidden = !data.more;
        status.textContent = seen.size
          ? say(
              `${seen.size} resultados. Elige un formato para recibir el archivo.`,
              `${seen.size} results. Choose a format to receive the file.`,
            )
          : say(
              "No se encontraron archivos descargables. Prueba otro catálogo.",
              "No downloadable files found. Try another catalogue.",
            );
        if (Array.isArray(data.unavailable) && data.unavailable.length)
          status.textContent +=
            " " +
            data.unavailable.join(" · ");
      } catch (error) {
        if (shelf.isConnected && ticket === revision) {
          status.textContent =
            error.message ||
            say(
              "No se pudo consultar el catálogo.",
              "Could not query the catalogue.",
            );
          more.hidden = !append;
        }
      } finally {
        if (ticket === revision) {
          busy = false;
          search.disabled = false;
        }
      }
    }
    const savedShelf = h("div", { class: "book-shelf" }),
      savedStatus = h("p", { role: "status", class: "muted small" });
    const report = (error) => {
      savedStatus.textContent = error.message || String(error);
    };
    async function refreshSaved() {
      try {
        const books = await allMeta();
        fill(savedShelf);
        saved.hidden = books.length === 0;
        savedStatus.textContent = say(
          `${books.length} archivos guardados.`,
          `${books.length} saved files.`,
        );
        for (const book of books)
          add(
            savedShelf,
            h(
              "article",
              { class: "card book-card" },
              coverArt(book, (book.original_format || "").toUpperCase()),
              h(
                "div",
                { class: "book-card-info" },
                h("h3", { class: "book-title" }, book.title),
                h(
                  "p",
                  { class: "muted small" },
                  (Array.isArray(book.authors) ? book.authors : [book.authors].filter(Boolean)).join(", "),
                ),
                h(
                  "div",
                  { class: "book-actions" },
                  h(
                    "button",
                    {
                      class: "btn primary small",
                      onclick: () => exportBook(book).catch(report),
                    },
                    icon("downloads"),
                    say("Exportar archivo", "Export file"),
                  ),
                  h(
                    "button",
                    {
                      class: "btn ghost small",
                      onclick: () => {
                        if (
                          confirm(
                            say(
                              "¿Eliminar este archivo de la biblioteca?",
                              "Remove this file from your library?",
                            ),
                          )
                        )
                          removeBook(book.id).then(refreshSaved).catch(report);
                      },
                    },
                    icon("trash"),
                    say("Eliminar", "Remove"),
                  ),
                ),
              ),
            ),
          );
      } catch (error) {
        report(error);
      }
    }
    const saved = card(
      h("h2", {}, say("Mi biblioteca", "My library")),
      savedStatus,
      savedShelf,
    );
    refreshSaved();
    const form = h(
      "form",
      {
        class: "stack",
        onsubmit: (e) => {
          e.preventDefault();
          find();
        },
      },
      query,
      h("div", { class: "book-filters" }, catalogue, languages),
      search,
    );
    fill(
      main,
      card(
        h("h2", {}, t("tile_books")),
        h(
          "p",
          { class: "muted small" },
          say(
            "Busca libros y descárgalos como archivos PDF, EPUB o TXT.",
            "Find books and download them as PDF, EPUB or TXT files.",
          ),
        ),
        form,
      ),
      status,
      shelf,
      more,
      saved,
    );
    invalidate();
  }
  return { mount, leave, all: allMeta, exportBook, removeBook };
})();
