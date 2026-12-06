"use strict";
// Local books are private to this WebXDC message. Nothing here migrates other
// instances or sends a backup unless the person explicitly exports it.
window.BookShelf = (() => {
  const DB_NAME = "michiflin-reading-library-v1", MAX_BOOKS = 40, MAX_TEXT_BYTES = 3000000;
  const MAX_IMPORT_BYTES = 40 * 1024 * 1024, MAX_PRESENTATION = 5000;
  const coverPending = new Map(), coverQueue = [];
  let coverBusy = 0, speechRevision = 0, readerCleanup = null;
  // Identifiers only, scoped to this WebXDC instance. A successful new insert
  // increments the badge; opening My library acknowledges it without touching
  // any book, original bytes, progress or another miniapp's storage.
  let newBookIds = [...new Set(store.get("books.newIds", []).filter(id => typeof id === "string" && id.length <= 220))].slice(0, MAX_BOOKS);
  function markNewBook(id) {
    if (!newBookIds.includes(id)) newBookIds.push(id);
    newBookIds = newBookIds.slice(-MAX_BOOKS);
    store.set("books.newIds", newBookIds, true);
  }
  function acknowledgeNewBooks() {
    newBookIds = [];
    store.set("books.newIds", newBookIds, true);
  }
  const cached = store.get("books.coverCache", []);
  const recentCovers = new Map(cached.filter(entry => Array.isArray(entry) && entry.length === 2 &&
    entry[1] && typeof entry[1].at === "number" && Date.now() - entry[1].at < 86400000));

  function pumpCovers() {
    while (coverBusy < 2 && coverQueue.length) {
      const task = coverQueue.shift(); coverBusy++;
      bridge.call("books", { do: "cover", url: task.url }).then(response => {
        if (typeof response.data !== "string" || !/^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(response.data) || response.data.length > 200000) throw new Error("cover");
        recentCovers.set(task.url, { data: response.data, at: Date.now() });
        while (recentCovers.size > 24) recentCovers.delete(recentCovers.keys().next().value);
        store.set("books.coverCache", [...recentCovers], true); task.resolve(response.data);
      }).catch(task.reject).finally(() => { coverBusy--; coverPending.delete(task.url); pumpCovers(); });
    }
  }
  function coverData(url) {
    const hit = recentCovers.get(url);
    if (hit && typeof hit.data === "string" && /^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(hit.data)) return Promise.resolve(hit.data);
    if (!coverPending.has(url)) {
      const promise = new Promise((resolve, reject) => coverQueue.push({ url, resolve, reject }));
      coverPending.set(url, promise); pumpCovers();
    }
    return coverPending.get(url);
  }
  function stopSpeech() {
    speechRevision++;
    try { const voice = window.speechSynthesis; if (voice && typeof voice.cancel === "function") voice.cancel(); }
    catch (_) { /* An unavailable voice must not prevent reading. */ }
  }
  function leave() {
    stopSpeech();
    if (readerCleanup) { const cleanup = readerCleanup; readerCleanup = null; cleanup(); }
  }
  const database = () => new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 2);
    let abandoned = false;
    request.onupgradeneeded = event => {
      const db = request.result, tx = request.transaction;
      if (!db.objectStoreNames.contains("books")) db.createObjectStore("books", { keyPath: "id" });
      const hadOriginals = db.objectStoreNames.contains("originals");
      if (!hadOriginals) db.createObjectStore("originals");
      if (event.oldVersion === 1 && !hadOriginals) {
        // Atomically move old inline buffers into the new store. Keep any old
        // decoded text as well; a failed upgrade rolls back both stores.
        const cursor = tx.objectStore("books").openCursor(), originals = tx.objectStore("originals");
        cursor.onsuccess = () => {
          try {
            const row = cursor.result;
            if (!row) return;
            const book = row.value, data = book && book.original_bytes;
            if (book && typeof book.id === "string" && (data instanceof ArrayBuffer || ArrayBuffer.isView(data))) {
              const meta = { ...book, original_available: true };
              delete meta.original_bytes;
              if (book.original_format === "txt" && typeof book.text === "string") meta.original_text_length = book.text.length;
              originals.put(data, book.id); row.update(meta);
            }
            row.continue();
          } catch (_) { try { tx.abort(); } catch (_) {} }
        };
      }
    };
    request.onsuccess = () => {
      const db = request.result;
      if (abandoned) { db.close(); return; }
      db.onversionchange = () => db.close();
      resolve(db);
    };
    request.onerror = () => reject(new Error("storage"));
    request.onblocked = () => { abandoned = true; reject(new Error("storage")); };
  });
  async function operation(mode, action) {
    const db = await database();
    try { return await new Promise((resolve, reject) => {
      const tx = db.transaction("books", mode), request = action(tx.objectStore("books"));
      tx.oncomplete = () => resolve(request.result);
      tx.onerror = tx.onabort = () => reject(new Error("storage"));
    }); } finally { db.close(); }
  }
  // WebKit hosts may reject Blob/File values in IndexedDB. Store ArrayBuffers
  // in a separate object store and load only the book being opened/exported;
  // browsing the shelf must not materialize hundreds of megabytes of books.
  const allMeta = () => operation("readonly", objectStore => objectStore.getAll());
  const hasOriginal = book => !!(book && book.original_format &&
    (book.original_available || book.original_bytes || book.original instanceof Blob));
  async function loadBook(book) {
    if (!book || !book.original_format) return book;
    if (!BookOriginal.mime[book.original_format]) throw new Error("storage");
    let blob = book.original instanceof Blob ? book.original : null;
    if (!blob) {
      let data = book.original_bytes;
      if (!data && book.original_available) {
        const db = await database();
        try { data = await new Promise((resolve, reject) => {
          const tx = db.transaction("originals", "readonly"), request = tx.objectStore("originals").get(book.id);
          tx.oncomplete = () => resolve(request.result); tx.onerror = tx.onabort = () => reject(new Error("storage"));
        }); } finally { db.close(); }
      }
      if (!(data instanceof ArrayBuffer) && !ArrayBuffer.isView(data)) throw new Error("storage");
      blob = new Blob([data], { type: BookOriginal.mime[book.original_format] });
    }
    // Verify Blobs from storage; local data is not a trusted source.
    const checked = await BookOriginal.inspect(blob, book.original_format, false);
    if (checked.sha256 !== book.original_sha256) throw new Error("hash");
    const { original_bytes: _bytes, ...rest } = book;
    return { ...rest, original: blob, text: book.original_format === "txt" ? checked.text : book.text };
  }
  async function storageBook(book) {
    if (!(book.original instanceof Blob)) return { meta: book, bytes: null };
    const { original, ...rest } = book;
    return { meta: { ...rest, text: book.original_format === "txt" ? "" : book.text,
      original_available: true, original_text_length: book.original_format === "txt" ? book.text.length : 0 },
      bytes: await BookOriginal.bytes(original) };
  }
  const all = async () => { const out = []; for (const book of await allMeta()) out.push(await loadBook(book)); return out; };
  async function remove(id) {
    const db = await database();
    try { return await new Promise((resolve, reject) => {
      const tx = db.transaction(["books", "originals"], "readwrite");
      tx.oncomplete = resolve; tx.onerror = tx.onabort = () => reject(new Error("storage"));
      // A synchronous failure on the second delete must not commit the first.
      try { tx.objectStore("books").delete(id); tx.objectStore("originals").delete(id); }
      catch (_) { try { tx.abort(); } catch (_) {} reject(new Error("storage")); }
    }); } finally { db.close(); }
  }
  const byteLength = value => new TextEncoder().encode(value).length;
  const clamp = (number, min, max) => Math.max(min, Math.min(max, number));
  // Only display the bot's bounded, explicitly localized library messages;
  // arbitrary exceptions may contain technical details or private URLs.
  const libraryError = error => {
    const message = error && typeof error.message === "string" ? error.message : "";
    return /^(La fuente |La conexión |La transferencia |El archivo |El PDF |El EPUB |La ficha |No se pudo consultar la fuente |No se pudo leer el PDF |The source |The connection |The transfer |The file |The PDF |The EPUB |The record |Could not query the source |Could not read the PDF )/.test(message) ? message.slice(0, 250) : "";
  };
  const safeNumber = (value, fallback = 0) => Number.isFinite(Number(value)) ? Number(value) : fallback;
  const safeURL = value => {
    try { const url = new URL(String(value || "")); return url.protocol === "https:" && !url.username && !url.password ? url.href : ""; }
    catch (_) { return ""; }
  };
  const missingOriginal = () => toast(t("book_the_local_original_file_is_unavailable_or_failed"), "bad");
  async function exportText(book) {
    const marker = $("#view").firstElementChild;
    try { book = await loadBook(book); } catch (_) { return missingOriginal(); }
    if (marker && !marker.isConnected) return;
    if (book.original instanceof Blob) return BookOriginal.exportOriginal(book);
    if (book.original_format) return missingOriginal();
    // Older instances saved only extracted text: never label this reconstruction
    // as the EPUB/PDF (or the exact original TXT) which is no longer available.
    exportSheet(new Blob([book.title + "\n" + (book.authors || []).join(", ") + "\n\n" + book.text],
      { type: "text/plain;charset=utf-8" }), niceName(book.title, "libro") + "-copia.txt");
  }
  function cover(book, localOnly = false) {
    const box = h("div", { class: "book-cover", "aria-label": book.title }, icon("book"));
    if (!safeURL(book.cover_url) || (localOnly && !recentCovers.has(book.cover_url))) return box;
    const load = async () => {
      try {
        if (!box.isConnected) return;
        const data = await coverData(book.cover_url);
        if (box.isConnected) fill(box, h("img", { src: data, alt: "", loading: "lazy", decoding: "async" }));
      } catch (_) { /* A book remains usable without its cover. */ }
    };
    if (window.IntersectionObserver) {
      const observer = new IntersectionObserver(entries => { if (entries.some(e => e.isIntersecting)) { observer.disconnect(); load(); } },
        { root: $("#view"), rootMargin: "40px" });
      observer.observe(box);
    } else setTimeout(load, 0);
    return box;
  }

  // Validate offsets and coverage before rendering imported/server data. Never
  // put a book's markup into innerHTML or load external images in the reader.
  function presentationFor(book) {
    const input = book.presentation, value = book.text;
    if (!Array.isArray(input) || input.length > MAX_PRESENTATION || typeof value !== "string") return null;
    const allowed = new Set(["p", "blockquote", "li", "pre", "h1", "h2", "h3", "h4", "h5", "h6"]);
    let end = 0, images = 0, imageBytes = 0, runCount = 0;
    const result = [];
    for (const row of input) {
      if (!row || typeof row !== "object") return null;
      if (row.kind === "image") {
        if (!Number.isInteger(row.at) || row.at < end || row.at > value.length || typeof row.data !== "string" ||
            row.data.length > 150000 || !/^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(row.data)) return null;
        images++; imageBytes += row.data.length;
        if (images > 12 || imageBytes > 510000) return null;
        result.push({ kind: "image", at: row.at, data: row.data, alt: typeof row.alt === "string" ? row.alt.slice(0, 240) : "" });
        continue;
      }
      if (!allowed.has(row.kind) || !Number.isInteger(row.start) || !Number.isInteger(row.end) ||
          row.start < end || row.end <= row.start || row.end > value.length || /\S/.test(value.slice(end, row.start))) return null;
      const runs = [];
      if (row.runs !== undefined) {
        if (!Array.isArray(row.runs)) return null;
        let runEnd = row.start;
        for (const run of row.runs) {
          if (!Array.isArray(run) || run.length !== 3 || !Number.isInteger(run[0]) || !Number.isInteger(run[1]) ||
              run[0] < runEnd || run[1] <= run[0] || run[1] > row.end || !["b", "i", "bi"].includes(run[2])) return null;
          runEnd = run[1]; runs.push(run); runCount++;
          if (runCount > 20000) return null;
        }
      }
      result.push({ kind: row.kind, start: row.start, end: row.end, runs }); end = row.end;
    }
    return /\S/.test(value.slice(end)) || !result.some(row => row.kind !== "image") ? null : result;
  }
  function normalBook(input) {
    const original = input && input.original instanceof Blob && ["txt", "epub", "pdf"].includes(input.original_format) &&
      input.original.size > 0 && input.original.size <= BookOriginal.MAX_FILE && /^[a-f0-9]{64}$/.test(input.original_sha256 || "");
    const validText = input && typeof input.text === "string" && byteLength(input.text) <= (original ? 3 * BookOriginal.MAX_FILE : MAX_TEXT_BYTES);
    if (!input || typeof input !== "object" || typeof input.id !== "string" || !input.id || input.id.length > 220 ||
        /[\u0000-\u001f]/.test(input.id) || typeof input.title !== "string" || !input.title.trim() || input.title.length > 500 ||
        (Object.prototype.hasOwnProperty.call(input, "original") && !original) || (!original && (input.original_format || input.original_sha256)) ||
        !validText || (!original && !input.text.trim()) || (original && input.original_format === "txt" && !input.text.trim())) throw new Error("invalid_book");
    const book = { id: input.id, title: input.title, text: input.text,
      authors: Array.isArray(input.authors) ? input.authors.filter(a => typeof a === "string").slice(0, 20).map(a => a.slice(0, 200)) : [],
      languages: Array.isArray(input.languages) ? input.languages.filter(a => typeof a === "string").slice(0, 8).map(a => a.slice(0, 20)) : [],
      source: typeof input.source === "string" ? input.source.slice(0, 100) : "",
      source_format: typeof input.source_format === "string" ? input.source_format.slice(0, 20) : "txt",
      description: typeof input.description === "string" ? input.description.slice(0, 5000) : "",
      access: typeof input.access === "string" ? input.access.slice(0, 100) : "",
      downloaded: safeNumber(input.downloaded, Date.now()), url: safeURL(input.url), cover_url: safeURL(input.cover_url),
      sha256: typeof input.sha256 === "string" ? input.sha256.slice(0, 100) : "",
      presentation_warning: ["layout_unavailable", "some_images_omitted"].includes(input.presentation_warning) ? input.presentation_warning : "" };
    if (original) {
      book.original = input.original; book.original_format = input.original_format;
      book.original_sha256 = input.original_sha256;
      book.original_name = typeof input.original_name === "string" ? input.original_name.slice(0, 300) : "";
      book.text_encoding = typeof input.text_encoding === "string" ? input.text_encoding.slice(0, 30) : "";
    }
    const visual = presentationFor({ text: book.text, presentation: input.presentation });
    if (visual) book.presentation = visual;
    return book;
  }
  function makePages(value) {
    const pages = [];
    let start = 0;
    while (start < value.length) {
      let cut = Math.min(start + 9000, value.length);
      if (cut < value.length) {
        const boundary = value.lastIndexOf("\n", cut);
        if (boundary > start + 4000) cut = boundary;
        // Do not split a surrogate pair across page boundaries.
        if (cut > start && /[\uD800-\uDBFF]/.test(value[cut - 1]) && /[\uDC00-\uDFFF]/.test(value[cut])) cut--;
      }
      pages.push({ start, end: cut }); start = cut;
    }
    return pages.length ? pages : [{ start: 0, end: 0 }];
  }
  function positionFor(book, pages) {
    const saved = store.get("book.offset." + book.id, null);
    if (typeof saved === "number" && Number.isFinite(saved)) return clamp(Math.floor(saved), 0, Math.max(0, book.text.length - 1));
    // One-shot migration from the old page-index reader; then drop that key.
    const legacy = store.get("book.page." + book.id, null);
    if (legacy !== null && legacy !== undefined) {
      const oldPage = clamp(Math.floor(safeNumber(legacy)), 0, pages.length - 1);
      const offset = pages[oldPage].start;
      try { store.set("book.offset." + book.id, offset, true); store.del("book.page." + book.id); } catch (_e) {}
      return offset;
    }
    return 0;
  }
  function localMarks(book) {
    const marks = store.get("book.marks." + book.id, []);
    return marks.filter(item => item && Number.isInteger(item.offset) && item.offset >= 0 && item.offset < book.text.length &&
      typeof item.label === "string").slice(0, 30).map(item => ({ offset: item.offset, label: item.label.slice(0, 100) }));
  }
  function progressOf(book) {
    if (book.original instanceof Blob && ["epub", "pdf"].includes(book.original_format)) return BookOriginal.fileState(book);
    const pages = makePages(book.text);
    return { offset: positionFor(book, pages), marks: localMarks(book) };
  }
  function renderRuns(node, book, row, start, end) {
    let at = start;
    for (const run of row.runs || []) {
      const from = Math.max(start, run[0]), to = Math.min(end, run[1]);
      if (from >= to) continue;
      if (from > at) node.append(document.createTextNode(book.text.slice(at, from)));
      let span = document.createTextNode(book.text.slice(from, to));
      if (run[2].includes("i")) span = h("em", {}, span);
      if (run[2].includes("b")) span = h("strong", {}, span);
      node.append(span); at = to;
    }
    if (at < end) node.append(document.createTextNode(book.text.slice(at, end)));
  }
  function renderPage(book, pages, index, content, visual) {
    const { start, end } = pages[index];
    content.replaceChildren();
    if (visual) {
      for (const row of visual) {
        if (row.kind === "image") {
          if (row.at >= start && (row.at < end || (index === pages.length - 1 && row.at === end))) {
            add(content, h("figure", { class: "book-figure" }, h("img", { src: row.data, alt: row.alt, loading: "lazy" })));
          }
          continue;
        }
        const from = Math.max(start, row.start), to = Math.min(end, row.end);
        if (from >= to) continue;
        const tag = row.kind === "li" ? "p" : row.kind;
        const node = h(tag, { "data-book-start": from, "data-book-end": to, class: row.kind === "li" ? "book-list-item" : "" });
        renderRuns(node, book, row, from, to); add(content, node);
      }
    } else {
      const slice = book.text.slice(start, end), regexp = /[^\n]+(?:\n(?!\n)[^\n]+)*/g;
      let match;
      while ((match = regexp.exec(slice))) {
        add(content, h("p", { "data-book-start": start + match.index, "data-book-end": start + match.index + match[0].length }, match[0]));
      }
    }
  }
  function reader(book) {
    leave();
    const main = $("#view"), pages = makePages(book.text), visual = presentationFor(book);
    let offset = positionFor(book, pages), page = 0, scrollTimer = null, releaseTimer = null, drawRevision = 0, suppressScroll = false;
    const pendingTurns = [];
    const initial = store.get("book.readerPrefs", {});
    const settings = { theme: ["paper", "sepia", "night"].includes(initial.theme) ? initial.theme : "paper",
      font: ["serif", "sans"].includes(initial.font) ? initial.font : "serif",
      size: clamp(safeNumber(initial.size, 19), 16, 28), line: clamp(safeNumber(initial.line, 1.7), 1.4, 2.2),
      width: ["narrow", "normal", "wide"].includes(initial.width) ? initial.width : "normal" };
    const root = h("div", { class: "book-reader", "data-theme": settings.theme, "data-font": settings.font, "data-width": settings.width, "aria-busy": "true" });
    const content = h("article", { class: "book-reading", tabindex: "0", "aria-label": book.title });
    const labels = [h("span", { class: "book-page-label", "aria-live": "polite" })];
    const progressWarning = h("p", { class: "book-progress-warning", hidden: true, role: "status" },
      t("book_reading_progress_could_not_be_saved_locally_chec"));
    const ranges = [];
    const prevs = [], nexts = [];
    const pageFor = value => {
      let lo = 0, hi = pages.length - 1;
      while (lo < hi) { const middle = Math.floor((lo + hi + 1) / 2); if (pages[middle].start <= value) lo = middle; else hi = middle - 1; }
      return lo;
    };
    const saveProgress = value => {
      offset = clamp(Math.floor(value), 0, Math.max(0, book.text.length - 1));
      const offsetSaved = store.set("book.offset." + book.id, offset, true);
      const pageSaved = store.set("book.page." + book.id, page, true);
      progressWarning.hidden = offsetSaved && pageSaved;
      const percent = book.text.length ? Math.round(offset * 100 / book.text.length) : 0;
      labels.forEach(label => { label.textContent = `${t("book_part")} ${page + 1} / ${pages.length} · ${percent}%`; });
      ranges.forEach(range => { range.value = String(percent); range.setAttribute("aria-valuetext", `${percent}%`); });
    };
    const actualOffset = () => {
      const top = main.getBoundingClientRect().top + 12;
      const nodes = [...content.querySelectorAll("[data-book-start]")];
      if (!nodes.length) return pages[page].start;
      // Scrolling back to the toolbar must not move a bookmark or voice
      // position to the start of the part; keep the last visible text offset.
      if (nodes[0].getBoundingClientRect().top > top) return clamp(offset, pages[page].start, Math.max(pages[page].start, pages[page].end - 1));
      const node = nodes.find(item => item.getBoundingClientRect().bottom > top) || nodes[nodes.length - 1];
      const rect = node.getBoundingClientRect();
      const portion = clamp((top - rect.top) / Math.max(1, rect.height), 0, 1);
      return safeNumber(node.dataset.bookStart) + Math.round(portion * (safeNumber(node.dataset.bookEnd) - safeNumber(node.dataset.bookStart)));
    };
    const restore = (value, placement = "position") => {
      if (placement === "reading-end") {
        main.scrollTop += content.getBoundingClientRect().bottom - main.getBoundingClientRect().bottom + 8;
        return;
      }
      if (value <= pages[page].start) {
        if (placement === "reading-start") main.scrollTop += content.getBoundingClientRect().top - main.getBoundingClientRect().top - 12;
        else main.scrollTop = 0;
        return;
      }
      const nodes = [...content.querySelectorAll("[data-book-start]")];
      const node = nodes.find(item => safeNumber(item.dataset.bookEnd) > value) || nodes[nodes.length - 1];
      if (!node) return;
      const rect = node.getBoundingClientRect(), viewRect = main.getBoundingClientRect();
      const from = safeNumber(node.dataset.bookStart), to = safeNumber(node.dataset.bookEnd);
      const fraction = clamp((value - from) / Math.max(1, to - from), 0, 1);
      main.scrollTop += rect.top - viewRect.top + fraction * rect.height - 12;
    };
    const draw = (value, placement = "position", preservePending = false) => {
      if (!preservePending) pendingTurns.length = 0;
      root.setAttribute("aria-busy", "true");
      stopSpeech(); clearTimeout(scrollTimer); clearTimeout(releaseTimer); suppressScroll = true;
      const revision = ++drawRevision;
      const target = clamp(Math.floor(value), 0, Math.max(0, book.text.length - 1));
      page = pageFor(target); renderPage(book, pages, page, content, visual);
      prevs.forEach(button => { button.disabled = page === 0; });
      nexts.forEach(button => { button.disabled = page === pages.length - 1; });
      saveProgress(target);
      main.scrollTop = 0;
      requestAnimationFrame(() => {
        if (!root.isConnected || revision !== drawRevision) return;
        restore(target, placement);
        releaseTimer = setTimeout(() => {
          if (revision === drawRevision) {
            suppressScroll = false;
            if (root.isConnected) {
              saveProgress(actualOffset()); root.setAttribute("aria-busy", "false");
              // Apply real taps made while the saved position was restoring,
              // rather than silently losing them or undoing the restored place.
              while (!suppressScroll && pendingTurns.length && root.isConnected) turnScreen(pendingTurns.shift());
            }
          }
        }, 120);
      });
    };
    const turnPart = direction => {
      const next = clamp(page + direction, 0, pages.length - 1);
      if (next !== page) draw(pages[next].start, "reading-start");
    };
    // Text parts can be thousands of characters long. A screen-edge tap moves
    // one viewport with overlap before advancing to the next part, so it does
    // not skip all the unread text between the top and bottom of a part.
    const turnScreen = direction => {
      if (!root.isConnected) return;
      if (suppressScroll) {
        if (pendingTurns.length < 8) pendingTurns.push(direction);
        return;
      }
      const view = main.getBoundingClientRect(), reading = content.getBoundingClientRect();
      const step = Math.max(80, main.clientHeight * .8);
      if (direction > 0) {
        const toStart = reading.top - view.top - 12;
        if (toStart > 1) main.scrollTop += toStart;
        else {
          const remaining = reading.bottom - view.bottom + 8;
          if (remaining > 1) main.scrollTop += Math.min(step, remaining);
          else if (page < pages.length - 1) { draw(pages[page + 1].start, "reading-start", true); return; }
          else return;
        }
      } else {
        const above = view.top + 12 - reading.top;
        if (above > 1) main.scrollTop -= Math.min(step, above);
        else if (page > 0) { draw(Math.max(pages[page - 1].start, pages[page - 1].end - 1), "reading-end", true); return; }
        else return;
      }
      // Do not wait for a scroll event when the person closes the reader
      // immediately after a tap; retain the visible position locally.
      clearTimeout(scrollTimer); saveProgress(actualOffset());
    };
    const nav = index => {
      const previous = h("button", { class: "btn ghost", onclick: () => turnPart(-1) }, icon("back"), t("book_previous"));
      const next = h("button", { class: "btn ghost", onclick: () => turnPart(1) }, t("book_next"), icon("next"));
      prevs.push(previous); nexts.push(next);
      const range = h("input", { type: "range", min: "0", max: "100", step: "1", value: "0", "aria-label": t("book_go_to_book_percentage"),
        onchange: event => draw(Math.floor(safeNumber(event.target.value) * Math.max(0, book.text.length - 1) / 100)) });
      ranges.push(range);
      return h("nav", { class: "book-nav", "aria-label": t("book_reading_navigation") },
        h("div", { class: "book-nav-buttons" }, previous, labels[index], next), range);
    };
    const applySettings = () => {
      root.dataset.theme = settings.theme; root.dataset.font = settings.font; root.dataset.width = settings.width;
      root.style.setProperty("--book-font-size", settings.size + "px"); root.style.setProperty("--book-line-height", settings.line);
      store.set("book.readerPrefs", settings, true);
    };
    function choice(label, current, choices, callback) {
      const control = select(current, choices, value => { callback(value); applySettings(); });
      return h("label", { class: "book-setting" }, h("span", {}, label), control);
    }
    const sizePicker = h("input", { type: "range", min: "16", max: "28", step: "1", value: String(settings.size),
      "aria-label": t("book_font_size"), oninput: event => { settings.size = safeNumber(event.target.value, 19); applySettings(); } });
    const linePicker = h("input", { type: "range", min: "1.4", max: "2.2", step: ".1", value: String(settings.line),
      "aria-label": t("book_line_spacing"), oninput: event => { settings.line = safeNumber(event.target.value, 1.7); applySettings(); } });
    const appearance = h("details", { class: "book-disclosure" }, h("summary", {}, t("book_reading_settings")),
      h("div", { class: "book-settings-grid" },
        h("label", { class: "book-setting" }, h("span", {}, t("book_font_size")), sizePicker),
        h("label", { class: "book-setting" }, h("span", {}, t("book_line_spacing")), linePicker),
        choice(t("book_background"), settings.theme, [["paper", t("book_light")], ["sepia", "Sepia"], ["night", t("book_night")]], value => { settings.theme = value; }),
        choice(t("book_typeface"), settings.font, [["serif", "Serif"], ["sans", "Sans"]], value => { settings.font = value; }),
        choice(t("book_text_width"), settings.width, [["narrow", t("book_narrow")], ["normal", "Normal"], ["wide", t("book_wide")]], value => { settings.width = value; })));
    const searchInput = field({ type: "search", maxlength: "200", "aria-label": t("book_find_in_book"), placeholder: t("book_find_in_this_book") });
    const find = () => {
      const query = searchInput.value.trim();
      if (!query) return;
      // Escaped literal matching keeps offsets in the original UTF-16 text;
      // locale lowercasing can expand characters and move the found position.
      const pattern = new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "iu");
      const from = Math.min(book.text.length, actualOffset() + 1);
      const relative = book.text.slice(from).search(pattern);
      let found = relative < 0 ? -1 : from + relative;
      if (found < 0) found = book.text.search(pattern);
      if (found < 0) toast(t("book_text_not_found"), "bad");
      else draw(found);
    };
    searchInput.addEventListener("keydown", event => { if (event.key === "Enter") { event.preventDefault(); find(); } });
    const headings = (visual || []).filter(row => /^h[1-6]$/.test(row.kind)).slice(0, 100);
    const contents = h("details", { class: "book-disclosure" }, h("summary", {}, t("book_contents")),
      headings.length ? h("div", { class: "book-contents" }, headings.map(row => h("button", { class: "btn ghost small", onclick: () => draw(row.start) }, book.text.slice(row.start, row.end).slice(0, 140)))) :
        h("p", { class: "muted small" }, t("book_this_reading_copy_has_no_detectable_contents")));
    const markList = h("div", { class: "book-contents" });
    const markDisclosure = h("details", { class: "book-disclosure" }, h("summary", {}, t("book_bookmarks")), markList);
    const drawMarks = () => {
      const marks = localMarks(book); markList.replaceChildren();
      if (!marks.length) add(markList, h("p", { class: "muted small" }, t("book_no_bookmarks_yet")));
      marks.forEach(item => add(markList, h("div", { class: "book-mark" },
        h("button", { class: "btn ghost small", onclick: () => draw(item.offset) }, item.label),
        h("button", { class: "icon-btn", "aria-label": t("book_delete_bookmark"), onclick: () => {
          store.set("book.marks." + book.id, localMarks(book).filter(mark => mark.offset !== item.offset)); drawMarks();
        } }, icon("trash")))));
    };
    const mark = h("button", { class: "btn ghost small", onclick: () => {
      const at = clamp(actualOffset(), 0, Math.max(0, book.text.length - 1)), marks = localMarks(book);
      if (marks.length >= 30) return toast(t("book_limit_of_30_bookmarks"), "bad");
      if (!marks.some(item => Math.abs(item.offset - at) < 10)) marks.push({ offset: at, label: book.text.slice(at, at + 70).replace(/\s+/g, " ").trim() || `${Math.round(at * 100 / book.text.length)}%` });
      store.set("book.marks." + book.id, marks); drawMarks(); markDisclosure.open = true;
    } }, t("book_bookmark_place"));
    let canSpeak = false;
    try { canSpeak = !!(window.speechSynthesis && window.SpeechSynthesisUtterance && typeof window.speechSynthesis.speak === "function" && typeof window.speechSynthesis.getVoices === "function"); } catch (_) {}
    const read = h("button", { class: "btn ghost small", disabled: !canSpeak, onclick: () => {
      const start = actualOffset(); stopSpeech(); const revision = speechRevision;
      const parts = book.text.slice(start).match(/[\s\S]{1,1400}/g) || [];
      const rawLanguage = String((book.languages || [lang()])[0] || lang()).toLowerCase().split("-")[0];
      const voiceLanguage = ({ spa: "es", eng: "en", fra: "fr", fre: "fr", por: "pt" })[rawLanguage] || rawLanguage;
      try {
        // Avoid silently routing private book text to a cloud voice. Some
        // clients report no local voices; then export remains available.
        const voice = speechSynthesis.getVoices().find(item => item.localService === true &&
          String(item.lang || "").toLowerCase().split("-")[0] === voiceLanguage);
        if (!voice) return toast(t("book_no_local_voice_is_available_for_this_language_yo"), "bad");
        const speak = index => {
          if (revision !== speechRevision || !root.isConnected || index >= parts.length) return;
          const utterance = new SpeechSynthesisUtterance(parts[index]);
          utterance.lang = voice.lang; utterance.voice = voice;
          utterance.onend = () => speak(index + 1);
          utterance.onerror = event => { if (revision === speechRevision && !["canceled", "interrupted"].includes(event.error)) toast(t("book_system_speech_is_unavailable"), "bad"); };
          speechSynthesis.speak(utterance);
        };
        speak(0);
      } catch (_) { toast(t("book_system_speech_is_unavailable"), "bad"); }
    } }, icon("audio"), t("book_read_aloud"));
    const warning = book.original instanceof Blob && book.original_format === "txt" ?
      t("book_txt_view", { encoding: book.text_encoding || "UTF-8" }) :
      visual ? (book.presentation_warning === "some_images_omitted" ? t("book_adapted_epub_copy_some_images_could_not_be_inclu") : t("book_adapted_epub_copy_the_original_file_is_unavailab")) :
        t("book_text_copy_the_original_file_layout_and_illustrat");
    fill(root, h("header", { class: "book-reader-head" },
      h("button", { class: "btn ghost small", onclick: () => { leave(); go("books", { tab: "saved" }); } }, icon("back"), t("book_my_library")),
      h("h2", {}, book.title), h("p", { class: "book-byline" }, (book.authors || []).join(", ")),
      h("p", { class: "book-format-note" }, warning)),
      progressWarning,
      h("details", { class: "book-toolbox" }, h("summary", {}, t("book_reading_tools"),
        h("small", {}, t("book_settings_find_bookmarks"))),
        appearance,
        h("details", { class: "book-disclosure" }, h("summary", {}, t("book_find_in_book_6f18ce")),
          h("div", { class: "book-find" }, searchInput, h("button", { class: "btn ghost", onclick: find }, t("book_find_next")))),
        contents, markDisclosure,
        h("div", { class: "book-reader-actions" }, mark, read,
          h("button", { class: "btn ghost small", onclick: stopSpeech }, icon("pause"), t("book_stop_speech")),
          h("button", { class: "btn ghost small", onclick: () => exportText(book) }, icon("share"), book.original instanceof Blob ?
            t("book_export_original_file") : t("book_export_text_copy_not_original")))),
      h("p", { class: "book-edge-hint" }, t("book_tap_the_edges_to_move_forward_or_back_with_a_key")),
      content, nav(0));
    fill(main, root); drawMarks(); applySettings();
    // The reading area's vertical bounds exclude headers and controls, but
    // its horizontal bounds include the side margins of the whole view.
    const unbindPages = BookPageGestures.bind(main, () => {
      const view = main.getBoundingClientRect(), reading = content.getBoundingClientRect();
      return { left: view.left, right: view.right, top: Math.max(view.top, reading.top), bottom: Math.min(view.bottom, reading.bottom) };
    }, turnScreen);
    const onScroll = () => {
      if (suppressScroll || !root.isConnected) return;
      offset = actualOffset();
      clearTimeout(scrollTimer); scrollTimer = setTimeout(() => saveProgress(offset), 250);
    };
    main.addEventListener("scroll", onScroll, { passive: true });
    readerCleanup = () => { drawRevision++; clearTimeout(scrollTimer); clearTimeout(releaseTimer); if (root.isConnected && !suppressScroll) saveProgress(actualOffset()); main.removeEventListener("scroll", onScroll); unbindPages(); };
    draw(offset);
  }

  // Enforce the 40-book limit inside the same write transaction as the insert.
  // This remains correct if two downloads or an import finish concurrently.
  async function saveNew(book) {
    const stored = await storageBook(book);
    const db = await database(); let saved = null, added = false, reason = "storage";
    try { return await new Promise((resolve, reject) => {
      const tx = db.transaction(["books", "originals"], "readwrite"), objectStore = tx.objectStore("books"), request = objectStore.getAll();
      request.onsuccess = () => {
        try {
          const existing = request.result.find(item => item.id === book.id);
          if (existing) { saved = existing; return; }
          if (request.result.length >= MAX_BOOKS) { reason = "capacity"; tx.abort(); return; }
          saved = stored.meta; added = true; objectStore.put(stored.meta);
          if (stored.bytes) tx.objectStore("originals").put(stored.bytes, book.id);
        } catch (_) { try { tx.abort(); } catch (_) {} }
      };
      tx.oncomplete = () => resolve({ book: saved, added });
      tx.onerror = tx.onabort = () => reject(new Error(reason));
    }); } finally { db.close(); }
  }
  // Merge, never overwrite a book with the same id, and commit all new books
  // in a single IndexedDB transaction. Progress is restored only afterwards.
  async function importBatch(records) {
    const prepared = [];
    for (const record of records) prepared.push({ ...record, stored: await storageBook(record.book) });
    const db = await database(); let result = null, reason = "storage";
    try { return await new Promise((resolve, reject) => {
      const tx = db.transaction(["books", "originals"], "readwrite"), objectStore = tx.objectStore("books"), request = objectStore.getAll();
      request.onsuccess = () => {
        try {
          const seen = new Set(request.result.map(item => item.id)), added = [], skipped = [];
          for (const record of prepared) {
            // Preserve two files with identical decoded text but different bytes.
            // Exact SHA-256 duplicates and text-only copies without original are skipped.
            const existing = [...request.result, ...added.map(item => item.book)];
            const sameOriginal = record.book.original_sha256 && existing.some(item => item.original_sha256 === record.book.original_sha256);
            const sameText = record.isTxt && !(record.book.original instanceof Blob) && existing.some(item => item.text === record.book.text);
            if (seen.has(record.book.id) || sameOriginal || sameText) skipped.push(record.book.id);
            else { seen.add(record.book.id); added.push(record); }
          }
          if (seen.size > MAX_BOOKS) { reason = "capacity"; tx.abort(); return; }
          added.forEach(record => {
            objectStore.put(record.stored.meta);
            if (record.stored.bytes) tx.objectStore("originals").put(record.stored.bytes, record.book.id);
          });
          result = { added, skipped };
        } catch (_) { try { tx.abort(); } catch (_) {} }
      };
      tx.oncomplete = () => resolve(result);
      tx.onerror = tx.onabort = () => reject(new Error(reason));
    }); } finally { db.close(); }
  }
  function fileText(file) {
    if (file.text) return file.text();
    return new Promise((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result)); reader.onerror = () => reject(new Error("read")); reader.readAsText(file, "utf-8"); });
  }
  async function parseFiles(files) {
    if (!files.length || files.length > MAX_BOOKS || files.reduce((sum, file) => sum + file.size, 0) > MAX_IMPORT_BYTES) throw new Error("size");
    const records = [];
    for (const file of files) {
      if (file.size > MAX_IMPORT_BYTES) throw new Error("size");
      if (/\.json$/i.test(file.name)) {
        const payload = JSON.parse(await fileText(file));
        if (!payload || payload.type !== "michiflin-library" || ![1, 2].includes(payload.version) || !Array.isArray(payload.books) || payload.books.length > MAX_BOOKS) throw new Error("format");
        for (const item of payload.books) {
          if (!item || !item.book || typeof item.book !== "object") throw new Error("format");
          const values = { ...item.book }; let limited = false;
          if (item.original_base64 !== undefined) {
            const data = item.original_base64, format = values.original_format;
            if (payload.version !== 2 || !BookOriginal.mime[format] || typeof data !== "string" ||
                data.length > 4 * Math.ceil(BookOriginal.MAX_FILE / 3) || data.length % 4 || !/^[A-Za-z0-9+/]*={0,2}$/.test(data)) throw new Error("format");
            const blob = base64ToBlob(data, BookOriginal.mime[format]);
            const checked = await BookOriginal.inspect(blob, format);
            if (checked.sha256 !== values.original_sha256 || (format === "txt" && checked.text !== values.text)) throw new Error("hash");
            values.original = blob; limited = checked.limited;
          } else if (values.original_format || values.original_sha256) throw new Error("format");
          const book = normalBook(values), p = item.progress && typeof item.progress === "object" ? item.progress : {};
          const offset = Number.isInteger(p.offset) ? clamp(p.offset, 0, Math.max(0, book.text.length - 1)) : 0;
          const marks = Array.isArray(p.marks) ? p.marks.filter(m => m && Number.isInteger(m.offset) && m.offset >= 0 && m.offset < book.text.length && typeof m.label === "string").slice(0, 30).map(m => ({ offset: m.offset, label: m.label.slice(0, 100) })) : [];
          const filePosition = book.original_format === "pdf" && Number.isInteger(p.filePosition) && p.filePosition > 0 && p.filePosition <= 600 ? p.filePosition :
            book.original_format === "epub" && typeof p.filePosition === "string" && p.filePosition.length <= 1000 ? p.filePosition : null;
          const fileMarks = Array.isArray(p.fileMarks) ? p.fileMarks.filter(m => m && typeof m.label === "string" &&
            (book.original_format === "pdf" ? Number.isInteger(m.page) && m.page > 0 && m.page <= 600 :
              book.original_format === "epub" && typeof m.cfi === "string" && m.cfi.length <= 1000)).slice(0, 30).map(m =>
                book.original_format === "pdf" ? { page: m.page, label: m.label.slice(0, 100) } : { cfi: m.cfi, label: m.label.slice(0, 100) }) : [];
          records.push({ book, offset, marks, filePosition, fileMarks, limited });
        }
      } else {
        const found = /\.(txt|epub|pdf)$/i.exec(file.name);
        if (!found || file.size > BookOriginal.MAX_FILE) throw new Error("format");
        const format = found[1].toLowerCase(), checked = await BookOriginal.inspect(file, format);
        const name = file.name.replace(/\.(txt|epub|pdf)$/i, "").slice(0, 500) || t("book_imported_book");
        const book = normalBook({ id: "import:" + checked.sha256, title: name, text: checked.text, authors: [],
          source: t("book_imported"), source_format: format, original_format: format, original: file,
          original_name: file.name, original_sha256: checked.sha256, text_encoding: checked.encoding });
        records.push({ book, offset: 0, marks: [], filePosition: null, fileMarks: [], limited: checked.limited, isTxt: format === "txt" });
      }
      if (records.length > MAX_BOOKS) throw new Error("size");
    }
    return records;
  }
  async function exportBackup(books) {
    const payload = { type: "michiflin-library", version: 2, exported: new Date().toISOString(), books: [] };
    let expected = 0;
    for (const raw of books) {
      const book = normalBook(await loadBook(raw)), { original, ...metadata } = book;
      const item = { book: metadata, progress: progressOf(book) };
      if (original instanceof Blob) {
        expected += 4 * Math.ceil(original.size / 3);
        if (expected > MAX_IMPORT_BYTES || await FileKitCrypto.hashBlob(original) !== book.original_sha256) throw new Error("size_or_hash");
        item.original_base64 = await blobToBase64(original);
      }
      payload.books.push(item);
    }
    const blob = new Blob([JSON.stringify(payload)], { type: "application/json;charset=utf-8" });
    if (blob.size > MAX_IMPORT_BYTES) {
      toast(t("book_the_backup_exceeds_40_mib_export_original_files_"), "bad"); return;
    }
    exportSheet(blob, "michiflin-biblioteca.json");
  }
  async function getOriginal(chosen, onProgress) {
    const first = await bridge.call("books", { do: "original_start", url: chosen.url, format: chosen.format });
    try {
      if (!first || typeof first.transfer !== "string" || first.transfer.length > 100 || first.format !== chosen.format || !Number.isInteger(first.size) ||
          first.size < 1 || first.size > BookOriginal.MAX_FILE || !/^[a-f0-9]{64}$/.test(first.sha256 || "") ||
          !Number.isInteger(first.count) || first.count !== Math.ceil(first.size / 900000) || first.count > 9) throw new Error("incomplete");
      const parts = [];
      for (let index = 0; index < first.count; index++) {
        onProgress(index, first.count);
        const part = index === 0 ? first : await bridge.call("books", { do: "original_part", transfer: first.transfer, index });
        if (!part || part.index !== index || part.count !== first.count || typeof part.data !== "string" ||
            part.data.length > 1200000 || part.data.length % 4 || !/^[A-Za-z0-9+/]*={0,2}$/.test(part.data)) throw new Error("incomplete");
        const blob = base64ToBlob(part.data, BookOriginal.mime[first.format]);
        if (blob.size !== Math.min(900000, first.size - index * 900000)) throw new Error("incomplete");
        parts.push(blob);
      }
      const blob = new Blob(parts, { type: BookOriginal.mime[first.format] });
      const checked = await BookOriginal.inspect(blob, first.format);
      if (blob.size !== first.size || checked.sha256 !== first.sha256) throw new Error("hash");
      return { blob, checked, format: first.format };
    } finally {
      if (first && typeof first.transfer === "string" && first.transfer.length <= 100)
        bridge.call("books", { do: "original_close", transfer: first.transfer }, { quiet: true }).catch(() => {});
    }
  }

  async function openBook(saved) {
    leave();
    const en = typeof lang === "function" && lang() === "en";
    try {
      const full = await loadBook(saved);
      if (!full) { toast(en ? "Could not open this book." : "No se pudo abrir este libro.", "bad"); return; }
      if (full.original instanceof Blob && (full.original_format === "pdf" || full.original_format === "epub")
          && window.BookOriginal && typeof window.BookOriginal.open === "function") {
        readerCleanup = window.BookOriginal.open(full);
        return;
      }
      if (typeof full.text === "string" && full.text.length > 0) {
        reader(full);
        return;
      }
      if (full.original instanceof Blob && full.original_format === "txt") {
        full.text = await full.original.text();
        if (full.text.length > 0) { reader(full); return; }
      }
      toast(en ? "Could not open inside the miniapp; you can export the original file."
        : "No se pudo abrir dentro de la miniapp; puedes exportar el archivo original.", "bad");
    } catch (error) {
      toast(libraryError(error) || (en ? "Could not open this book." : "No se pudo abrir este libro."), "bad");
    }
  }

  async function mount(main, params = {}) {
    leave();
    const en = typeof lang === "function" && lang() === "en";
    let local = new Map(), revision = 0, active = params.tab === "saved" ? "saved" : "catalogue", page = 0, pending = false, shelfLoaded = false, initialShelf = null;
    let source = store.get("books.source", "all"), language = store.get("books.language", ""), shown = new Set(), slowTimer = null;
    const savedFmt = store.get("books.format", "pdf");
    let preferredFormat = ["pdf", "epub", "txt", "all"].includes(savedFmt) ? savedFmt : "pdf";
    let lastBooks = [], lastNotices = [], showOtherFormats = false;
    const SOURCE_NAMES = {
      gutenberg: "Project Gutenberg",
      openlibrary: "Open Library",
      archive: "Internet Archive",
      openalex: "OpenAlex",
      arxiv: "arXiv",
      standard: "Standard Ebooks",
      google: "Google Books",
      wikisource: "Wikisource",
      web: "Web",
    };
    const sourceLabel = id => SOURCE_NAMES[id] || id || t("book_catalogue");
    const shelf = h("div", { class: "book-shelf" });
    const status = h("p", { class: "book-status muted small", role: "status", "aria-live": "polite" });
    const altFmtBtn = h("button", { class: "chip book-alt-fmt-btn", type: "button", hidden: true, onclick: () => {
      showOtherFormats = !showOtherFormats;
      paintCatalogue();
    } });
    const noticeBox = h("details", { class: "book-notices-pill", hidden: true });
    const query = field({ type: "search", maxlength: "200", "aria-label": t("book_title_author_or_topic"),
      placeholder: t("book_title_author_or_topic"), value: params.q || store.get("books.query", "") });
    const savedFilter = field({ type: "search", "aria-label": t("book_filter_my_books"), placeholder: t("book_filter_my_books") });
    const sourcePicker = select(source, [
      ["all", t("book_all_catalogues")],
      ["gutenberg", "Project Gutenberg"],
      ["openlibrary", "Open Library"],
      ["archive", "Internet Archive"],
      ["openalex", "OpenAlex · PDF libre"],
      ["arxiv", "arXiv · ciencia PDF"],
      ["standard", "Standard Ebooks"],
      ["google", "Google Books · gratuitos"],
      ["wikisource", "Wikisource"],
      ["web", t("book_search_the_web")],
    ], value => { source = value; store.set("books.source", value); search(false); });
    sourcePicker.setAttribute("aria-label", t("book_catalogue"));
    const languagePicker = select(language, [["", t("book_all_languages")], ["es", t("book_spanish")], ["en", t("book_english")], ["fr", t("book_french")], ["pt", t("book_portuguese")]], value => { language = value; store.set("books.language", value); search(false); });
    languagePicker.setAttribute("aria-label", t("book_book_language"));
    const formatPicker = select(preferredFormat, [
      ["pdf", en ? "PDF (default)" : "PDF (predet.)"],
      ["epub", "EPUB"],
      ["txt", "TXT"],
      ["all", en ? "All formats" : "Todos los formatos"],
    ], value => {
      preferredFormat = value;
      showOtherFormats = false;
      store.set("books.format", value);
      if (lastBooks.length && active === "catalogue") paintCatalogue();
    });
    formatPicker.setAttribute("aria-label", en ? "Preferred format" : "Formato preferido");
    const more = h("button", { class: "btn ghost wide", hidden: true, onclick: () => search(true) }, t("book_more_books"));
    const searchButton = h("button", { class: "btn primary", onclick: () => search(false) }, icon("search"), t("act_search"));
    const refresh = h("button", { class: "icon-btn", "aria-label": t("refresh"), title: t("refresh"), onclick: () => search(false) }, icon("refresh"));
    const details = book => {
      const url = safeURL(book.url);
      openSheet(book.title, [h("p", {}, (book.authors || []).join(", ")),
        h("p", { class: "muted small" }, sourceLabel(book.source) + (book.year ? " · " + book.year : "") + (book.access ? " · " + book.access : "")),
        h("p", {}, book.description || t("book_see_the_provider_record_for_the_description_and_")),
        h("p", { class: "note" }, t("book_choose_epub_pdf_or_txt_when_offered_by_the_sourc")),
        url ? h("a", { class: "btn ghost", href: url, target: "_blank", rel: "noopener noreferrer" }, t("book_record_and_original_formats")) : null]);
    };
    const fmtOrder = { pdf: 0, epub: 1, txt: 2 };
    const cleanDownloads = book => {
      const raw = Array.isArray(book.downloads) ? book.downloads.filter(item => item && ["txt", "epub", "pdf"].includes(item.format) && safeURL(item.url)).slice(0, 12) : [];
      return [...raw].sort((a, b) => (fmtOrder[a.format] ?? 9) - (fmtOrder[b.format] ?? 9));
    };
    const savedProgressLabel = saved => {
      if (!saved) return "";
      if (saved.original_format === "pdf") {
        const p = Number(store.get("book.filePosition." + saved.id, 0));
        return p > 1 ? (en ? `Page ${p}` : `Pág. ${p}`) : "";
      }
      if (saved.original_format === "epub") {
        return store.get("book.filePosition." + saved.id, "") ? (en ? "In progress" : "En lectura") : "";
      }
      const len = safeNumber(saved.original_text_length || (saved.text && saved.text.length), 0);
      const off = safeNumber(store.get("book.offset." + saved.id, 0), 0);
      if (len > 0 && off > 0) {
        const pct = Math.min(100, Math.max(1, Math.round(off * 100 / len)));
        return `${pct}%`;
      }
      return "";
    };
    const addBook = book => {
      if (!book || typeof book.id !== "string" || typeof book.title !== "string" || shown.has(book.id)) return;
      const saved = local.get(book.id);
      const downloads = cleanDownloads(book);
      if (!saved && !downloads.length) return;
      shown.add(book.id);
      const targetFmt = preferredFormat === "all" ? "pdf" : preferredFormat;
      let preferred = downloads.findIndex(item => item.format === targetFmt);
      if (preferred < 0) preferred = downloads.findIndex(item => item.format === "pdf");
      if (preferred < 0) preferred = 0;
      const picker = !saved && downloads.length > 1 ? h("select", { class: "book-format-picker", "aria-label": t("book_original_format") },
        downloads.map((item, index) => h("option", { value: String(index), selected: index === preferred }, item.format.toUpperCase() + (downloads.filter(other => other.format === item.format).length > 1 ? ` ${index + 1}` : "")))) : null;
      const button = h("button", { class: "btn primary small", disabled: !!saved, onclick: async () => {
        if (local.has(book.id)) return;
        button.disabled = true; if (picker) picker.disabled = true;
        try {
          const chosen = downloads[picker ? Number(picker.value) : 0];
          if (!chosen) { details(book); return; }
          status.textContent = t("book_downloading_the_original_file_keep_the_miniapp_o");
          const result = await getOriginal(chosen, (index, count) => {
            status.textContent = t("book_receiving_part", { format: chosen.format.toUpperCase(), index: index + 1, count });
          });
          const stored = normalBook({ ...book, text: result.checked.text, downloaded: Date.now(), source_format: result.format,
            original: result.blob, original_format: result.format, original_sha256: result.checked.sha256,
            original_name: niceName(book.title, "libro") + "." + result.format, text_encoding: result.checked.encoding });
          const outcome = await saveNew(stored), savedCopy = outcome.book; local.set(book.id, savedCopy);
          if (outcome.added && !(active === "saved" && shelf.isConnected)) markNewBook(book.id);
          paintSavedTab();
          // A download may finish after the person has navigated to a new
          // library view. Notify that view without repeating the download.
          if (outcome.added) bus.emit("books-saved");
          button.textContent = t("book_saved"); if (picker) picker.hidden = true;
          status.textContent = hasOriginal(savedCopy) ?
            t("book_original_verified_and_saved_in_my_library_export") :
            t("book_a_text_copy_already_existed_it_was_not_replaced_");
          if (active === "saved" && shelf.isConnected) drawSaved();
        } catch (error) {
          status.textContent = error.message === "capacity" ? t("book_this_instance_is_limited_to_40_books_export_or_r") :
            (libraryError(error) ? t("book_could_not_save") + libraryError(error) :
              error.message === "size" ? t("book_the_file_or_its_contents_exceed_the_safe_limit_n") :
                t("book_could_not_download_or_verify_the_original_nothin"));
        } finally { button.disabled = local.has(book.id); if (picker && !picker.hidden) picker.disabled = false; }
      } }, saved ? t("book_saved") : t("book_download"));
      const original = hasOriginal(saved);
      const tag = saved
        ? (original ? saved.original_format.toUpperCase() + t("book_original") : saved.original_format ? t("book_original_unavailable") : t("book_text_copy"))
        : sourceLabel(book.source) + (book.year ? " · " + book.year : "");
      const fmtList = !saved ? [...new Set(downloads.map(d => d.format.toUpperCase()))] : [];
      const prog = active === "saved" ? savedProgressLabel(saved) : "";
      const metaRow = h("div", { class: "book-meta-row" },
        h("span", { class: "tag" }, tag),
        prog ? h("span", { class: "tag book-progress-pill" }, prog) : null,
        ...fmtList.map(fmt => h("span", { class: "tag book-fmt-tag" + (fmt === "PDF" ? " is-pdf" : "") }, fmt)));
      const card = h("article", { class: "card book-card" }, cover(book, !!saved),
        h("div", { class: "book-card-info" }, h("h3", { class: "book-title" }, book.title),
          h("p", { class: "book-author muted small" }, (book.authors || []).join(", ") || t("book_author_not_listed")),
          metaRow, picker,
          h("div", { class: "book-actions" }, active === "saved" ? null : button,
            h("button", { class: "btn ghost small", onclick: () => details(book) }, t("book_details")),
            !saved && downloads.length && linkDeliveryAvailable() ? h("button", { class: "chip action delivery-link", onclick: () => {
              const chosen = downloads[picker ? Number(picker.value) : preferred];
              if (chosen) runAction("download", chosen.url, 0, "", "link");
            } }, icon("link"), en ? "Link" : "Enlace") : null)));
      if (active === "saved") {
        const actions = card.querySelector(".book-actions");
        const canRead = !!(original || (saved && typeof saved.text === "string" && saved.text.length > 0));
        if (canRead) {
          const readBtn = h("button", { class: "btn primary small", onclick: () => openBook(saved) }, icon("book"), en ? "Read" : "Leer");
          actions.insertBefore(readBtn, actions.firstChild);
        }
        add(actions, h("button", { class: "btn ghost small", onclick: () => exportText(saved) }, icon("share"),
          original ? t("book_export_original") : t("book_export_text")));
        add(actions, h("button", { class: "btn ghost small", onclick: async () => {
          if (await confirmBox(t("delete"), t("book_delete_only_this_miniapp_copy_exported_files_are"), t("delete"))) {
            try { await remove(book.id); local.delete(book.id); shown.delete(book.id); card.remove();
              store.del("book.offset." + book.id); store.del("book.page." + book.id); store.del("book.marks." + book.id);
              store.del("book.filePosition." + book.id); store.del("book.fileMarks." + book.id);
              status.textContent = local.size ? t("book_copy_removed_from_this_miniapp") : t("book_no_books_saved_yet_search_or_import_epub_pdf_or_");
            } catch (_) { status.textContent = t("book_could_not_remove_the_copy"); }
          }
        } }, icon("trash"), t("delete")));
        const extraButtons = [...actions.querySelectorAll("button")].filter(button => !button.classList.contains("primary"));
        add(actions, h("details", { class: "book-options" },
          h("summary", { "aria-label": t("book_details"), title: t("book_details") }, icon("more")),
          h("div", { class: "book-options-menu" }, extraButtons)));
      }
      add(shelf, card);
    };
    const paintCatalogue = () => {
      shown = new Set(); shelf.replaceChildren(); altFmtBtn.hidden = true;
      const valid = lastBooks.filter(b => b && (local.has(b.id) || cleanDownloads(b).length));
      const hasFmt = (b, fmt) => cleanDownloads(b).some(d => d.format === fmt);
      const pdfSorted = [...valid].sort((a, b) => (hasFmt(b, "pdf") ? 1 : 0) - (hasFmt(a, "pdf") ? 1 : 0));
      let display = pdfSorted, fallbackNote = "";
      if (preferredFormat === "pdf") {
        const onlyPdf = pdfSorted.filter(b => hasFmt(b, "pdf"));
        const othersCount = pdfSorted.length - onlyPdf.length;
        if (onlyPdf.length > 0) {
          display = showOtherFormats ? pdfSorted : onlyPdf;
          if (othersCount > 0) {
            altFmtBtn.hidden = false;
            altFmtBtn.textContent = showOtherFormats
              ? (en ? `PDF only (${onlyPdf.length})` : `Solo PDF (${onlyPdf.length})`)
              : (en ? `+${othersCount} EPUB/TXT` : `Ver +${othersCount} EPUB/TXT`);
          }
        } else if (pdfSorted.length > 0) {
          fallbackNote = en ? " · no PDF in this search (showing EPUB/TXT)" : " · sin PDF en esta búsqueda (mostrando EPUB/TXT)";
        }
      } else if (preferredFormat === "epub" || preferredFormat === "txt") {
        const matching = valid.filter(b => hasFmt(b, preferredFormat));
        if (matching.length > 0) {
          display = matching;
        } else if (valid.length > 0) {
          display = [];
          fallbackNote = en ? `No ${preferredFormat.toUpperCase()} books here (${valid.length} available in other formats).`
            : `No hay resultados en ${preferredFormat.toUpperCase()} (${valid.length} disponibles en otros formatos).`;
        }
      }
      display.forEach(addBook);
      const count = shown.size;
      more.textContent = !valid.length && lastNotices.length ? t("book_retry_sources") : t("book_more_books");
      if (count) {
        const fmtTag = (preferredFormat !== "all" && !showOtherFormats && !fallbackNote) ? ` · ${preferredFormat.toUpperCase()}` : "";
        status.textContent = t("book_results_n", { n: count }) + fmtTag + fallbackNote;
      } else {
        status.textContent = fallbackNote || t("book_no_downloadable_results_in_this_response");
      }
      paintNotices(lastNotices);
    };
    function busy(value) {
      pending = value; searchButton.disabled = value; refresh.disabled = value; more.disabled = value;
      status.classList.toggle("book-sync", value);
      if (value) status.setAttribute("aria-busy", "true"); else status.removeAttribute("aria-busy");
      clearTimeout(slowTimer);
      if (value) slowTimer = setTimeout(() => { if (pending && active === "catalogue") status.textContent = t("book_still_waiting_for_the_bot_connection_or_catalogu"); }, 20000);
    }
    const paintNotices = notices => {
      if (!notices || !notices.length) { noticeBox.hidden = true; noticeBox.replaceChildren(); return; }
      const label = en
        ? `${notices.length} ${notices.length === 1 ? "source busy" : "sources busy"}`
        : `${notices.length} ${notices.length === 1 ? "fuente ocupada" : "fuentes ocupadas"}`;
      noticeBox.open = false;
      noticeBox.replaceChildren(
        h("summary", {}, label),
        h("p", { class: "muted small" }, notices.join(" · ")));
      noticeBox.hidden = false;
    };
    async function search(append = false) {
      const q = query.value.trim();
      if (!q) {
        revision++; busy(false); page = 0; lastBooks = []; lastNotices = []; showOtherFormats = false;
        shown = new Set(); shelf.replaceChildren(); more.hidden = true; altFmtBtn.hidden = true; paintNotices([]);
        status.textContent = t("book_enter_a_title_author_or_topic_to_search"); return;
      }
      const version = ++revision, requestedPage = append ? page + 1 : 1;
      if (!append) { page = 0; lastBooks = []; lastNotices = []; showOtherFormats = false; shown = new Set(); shelf.replaceChildren(); altFmtBtn.hidden = true; paintNotices([]); }
      more.hidden = true; busy(true);
      status.textContent = t("book_querying_catalogues_through_the_bot");
      const args = { do: "search", source, q, page: requestedPage, language };
      store.set("books.query", q, true);
      try {
        const response = await bridge.call("books", args);
        if (!shelf.isConnected || version !== revision || active !== "catalogue") return;
        if (!response || !Array.isArray(response.books)) throw new Error("invalid_response");
        page = requestedPage;
        const incoming = response.books;
        if (append) {
          const seenIds = new Set(lastBooks.map(b => b && b.id));
          incoming.forEach(b => { if (b && !seenIds.has(b.id)) { seenIds.add(b.id); lastBooks.push(b); } });
        } else {
          lastBooks = incoming;
        }
        lastNotices = Array.isArray(response.unavailable) ? response.unavailable.filter(item => typeof item === "string").slice(0, 12) : [];
        more.hidden = !response.more;
        paintCatalogue();
      } catch (error) {
        if (!shelf.isConnected || version !== revision || active !== "catalogue") return;
        more.hidden = !append;
        status.textContent = libraryError(error) || t("book_the_bot_response_was_not_received_or_could_not_b");
      } finally { if (version === revision) busy(false); }
    }
    query.addEventListener("input", () => {
      // A late reply for the previous words must not appear under new words.
      revision++; busy(false); page = 0; lastBooks = []; lastNotices = []; showOtherFormats = false;
      shown = new Set(); shelf.replaceChildren(); more.hidden = true; altFmtBtn.hidden = true; paintNotices([]);
      status.textContent = query.value.trim() ? t("book_query_changed_press_search_to_request_the_new_wo") : t("book_search_by_title_author_or_topic_the_response_arr");
    });
    query.addEventListener("keydown", event => { if (event.key === "Enter") { event.preventDefault(); if (!pending) search(false); } });
    const controls = h("div", { class: "book-search-panel" },
      h("div", { class: "book-search-row" }, query, searchButton, refresh),
      h("div", { class: "book-filters" }, formatPicker, sourcePicker, languagePicker));
    const importInput = h("input", { type: "file", accept: ".txt,.epub,.pdf,.json,text/plain,application/epub+zip,application/pdf,application/json", multiple: true, class: "book-file-input", "aria-label": t("book_choose_files_to_import") });
    const importButton = h("button", { class: "btn ghost small", onclick: () => importInput.click() }, t("book_import_books_or_backup"));
    const backupButton = h("button", { class: "btn ghost small", onclick: async () => {
      if (!local.size) return toast(t("book_there_are_no_books_to_export"), "bad");
      try { await exportBackup([...local.values()]); } catch (_) { toast(t("book_could_not_prepare_the_backup"), "bad"); }
    } }, t("book_library_backup"));
    const savedControls = h("div", { class: "book-saved-controls", hidden: true }, savedFilter,
      h("div", { class: "book-saved-actions" }, importButton, backupButton, importInput),
      h("small", { class: "muted" }, t("book_the_backup_includes_available_original_files_boo")));
    const drawSaved = () => {
      shelf.classList.add("bookcase");
      shown = new Set(); shelf.replaceChildren();
      const filter = savedFilter.value.trim().toLocaleLowerCase();
      [...local.values()].sort((a, b) => safeNumber(b.downloaded) - safeNumber(a.downloaded)).filter(book =>
        (book.title + " " + (book.authors || []).join(" ")).toLocaleLowerCase().includes(filter)).forEach(addBook);
      status.textContent = local.size ? t("book_saved_progress", { shown: shown.size, total: local.size }) :
        t("book_no_books_saved_yet_search_or_import_epub_pdf_or_");
    };
    savedFilter.addEventListener("input", drawSaved);
    importInput.addEventListener("change", async () => {
      const files = [...(importInput.files || [])]; importInput.value = "";
      if (!files.length) return;
      importButton.disabled = true;
      try {
        // The shelf can still be loading when a fast client selects a file.
        // Finish that initial read first, so its draw cannot overwrite the
        // import result or replace newly imported metadata with an older view.
        if (!shelfLoaded && initialShelf) await initialShelf;
        if (!shelfLoaded) throw new Error("storage");
        status.textContent = t("book_checking_files");
        const records = await parseFiles(files), result = await importBatch(records);
        let progressSaved = true;
        for (const item of result.added) {
          local.set(item.book.id, item.stored.meta);
          progressSaved = store.set("book.offset." + item.book.id, item.offset, true) && progressSaved;
          progressSaved = store.set("book.marks." + item.book.id, item.marks, true) && progressSaved;
          if (["epub", "pdf"].includes(item.book.original_format)) {
            progressSaved = store.set("book.filePosition." + item.book.id, item.filePosition, true) && progressSaved;
            progressSaved = store.set("book.fileMarks." + item.book.id, item.fileMarks, true) && progressSaved;
          }
        }
        if (active === "saved" && shelf.isConnected) drawSaved();
        status.textContent = t("book_import_summary", { added: result.added.length, skipped: result.skipped.length }) +
          (result.added.some(item => item.limited) ? t("book_some_epubs_contain_encryption_or_obfuscated_font") : "") +
          (progressSaved ? "" : t("book_books_were_saved_but_not_all_progress_could_be_r"));
      } catch (error) {
        status.textContent = error.message === "capacity" ? t("book_nothing_was_imported_the_40_book_limit_would_be_") :
          error.message === "protected" ? t("book_nothing_was_imported_the_epub_contains_protectio") :
            t("book_nothing_was_imported_use_valid_epub_pdf_or_txt_f");
      } finally { importButton.disabled = false; }
    });
    const drawTab = value => {
      stopSpeech(); active = value; revision++; busy(false); shelf.replaceChildren(); shown = new Set(); more.hidden = true; altFmtBtn.hidden = true; paintNotices([]);
      shelf.classList.toggle("bookcase", value === "saved");
      controls.hidden = value !== "catalogue"; savedControls.hidden = value !== "saved";
      if (value === "saved") {
        if (shelfLoaded) { acknowledgeNewBooks(); paintSavedTab(); drawSaved(); }
        else status.textContent = t("book_loading_library");
      } else if (lastBooks.length) { paintCatalogue(); }
      else { page = 0; status.textContent = t("book_search_by_title_author_or_topic_the_response_arr"); }
    };
    const libraryTabs = segmented(active, [["catalogue", t("book_explore")], ["saved", t("book_my_library")]], drawTab);
    function paintSavedTab() {
      const tab = libraryTabs.querySelector('[data-key="saved"]');
      if (!tab) return;
      const count = newBookIds.length;
      fill(tab, t("book_my_library"), count ? h("span", { class: "book-new-count", "aria-hidden": "true" }, String(count)) : null);
      tab.setAttribute("aria-label", count ? t("book_library_new", { n: count }) : t("book_my_library"));
    }
    paintSavedTab();
    bus.on("books-saved", async () => {
      if (!shelf.isConnected) return;
      try {
        // Let an older initial snapshot finish before reading the download;
        // otherwise its later redraw can hide a newly saved book.
        if (!shelfLoaded && initialShelf) await initialShelf;
        if (!shelfLoaded || !shelf.isConnected) return;
        local = new Map((await allMeta()).filter(book => book && typeof book.id === "string" && typeof book.text === "string").map(book => [book.id, book]));
        if (!shelf.isConnected) return;
        shelfLoaded = true;
        if (active === "saved") { acknowledgeNewBooks(); drawSaved(); }
        paintSavedTab();
      } catch (_) { /* Keep the last known shelf; never claim an unverified write. */ }
    });
    add(main, libraryTabs, controls, savedControls, h("div", { class: "book-status-row" }, status, altFmtBtn, noticeBox), shelf, more);
    controls.hidden = active !== "catalogue"; savedControls.hidden = active !== "saved";
    initialShelf = allMeta();
    try { local = new Map((await initialShelf).filter(book => book && typeof book.id === "string" && typeof book.text === "string").map(book => [book.id, book])); shelfLoaded = true; }
    catch (_) { status.textContent = t("book_local_storage_is_unavailable_books_cannot_be_con"); return; }
    if (!shelf.isConnected) return;
    if (active === "saved") { acknowledgeNewBooks(); paintSavedTab(); drawSaved(); }
    else if (params.q && params.q.trim()) search();
    else status.textContent = t("book_search_by_title_author_or_topic_the_response_arr");
  }
  return { mount, leave, stopSpeech, all, clearCache() { recentCovers.clear(); store.del("books.coverCache"); store.del("books.catalogueCache"); } };
})();

VIEWS.books = {
  tab: "apps",
  title: () => t("tile_books"),
  render(main, params) { window.BookShelf.mount(main, params || {}); },
};
