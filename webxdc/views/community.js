"use strict";

/* ==========================================================================
   Comunidad (alias-only ephemeral group chat) & Private Feedback tickets
   Lazy-loaded on first open — users who never open this view receive ZERO
   Delta Chat status updates and ZERO notifications.
   Wave 9: Mobile-first full-height layout, SVG-only UI icons, monogram avatars,
   true hard-delete sync, and category-grouped Admin Feedback inbox.
   ========================================================================== */
window.CommunityApp = (() => {
  const MAX_IMG_BYTES = 62000; // under server 65536 cap
  const BURN_CYCLE = ["", "15m", "1h", "24h"];
  const CATEGORIES = [
    { id: "idea", glyph: "bulb", key: "comm_cat_idea" },
    { id: "bug", glyph: "bug", key: "comm_cat_bug" },
    { id: "ai", glyph: "ai", key: "comm_cat_ai" },
    { id: "other", glyph: "chatDots", key: "comm_cat_other" },
  ];
  const mediaCache = new Map(); // id -> dataURL | "expired"
  let pollTimer = null;

  function stopPolling() {
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  }

  function roomGlyph(id) {
    if (id === "anuncios") return "megaphone";
    if (id === "ayuda") return "book";
    return "chatDots";
  }

  function initialsFor(alias) {
    const clean = String(alias || "?").replace(/^@+/, "").trim();
    if (!clean) return "?";
    const parts = clean.split(/[._\-\s]+/).filter(Boolean);
    if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
    return clean.slice(0, 2).toUpperCase();
  }

  function fmtTime(ts) {
    if (!ts) return "";
    try {
      return new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    } catch (_) { return ""; }
  }

  function fmtDate(ts) {
    if (!ts) return "";
    try {
      const d = new Date(ts * 1000);
      return d.toLocaleDateString([], { month: "short", day: "numeric" }) + " " + fmtTime(ts);
    } catch (_) { return ""; }
  }

  function getIgnored() {
    const raw = store.get("comm.ignored", []);
    return new Set(Array.isArray(raw) ? raw : []);
  }
  function saveIgnored(set) {
    store.set("comm.ignored", [...set].slice(0, 100));
  }

  function catMeta(id) {
    return CATEGORIES.find(c => c.id === id) || CATEGORIES[3];
  }

  // Client-side EXIF-stripping compressor: resizes to <= 720px and encodes WebP/JPEG <= 62 KB.
  async function compressImage(file) {
    const bitmap = await new Promise((resolve, reject) => {
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
      img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("img")); };
      img.src = url;
    });
    const maxDim = 720;
    let w = bitmap.naturalWidth || bitmap.width, hgt = bitmap.naturalHeight || bitmap.height;
    if (!w || !hgt) throw new Error("img");
    if (w > maxDim || hgt > maxDim) {
      const ratio = Math.min(maxDim / w, maxDim / hgt);
      w = Math.max(1, Math.round(w * ratio));
      hgt = Math.max(1, Math.round(hgt * ratio));
    }
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d");
    const mimes = ["image/webp", "image/jpeg"];
    for (let scale = 1; scale >= 0.45; scale -= 0.18) {
      canvas.width = Math.max(64, Math.round(w * scale));
      canvas.height = Math.max(64, Math.round(hgt * scale));
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      for (const mime of mimes) {
        for (const q of [0.72, 0.56, 0.42]) {
          const dataUrl = canvas.toDataURL(mime, q);
          if (!dataUrl.startsWith("data:" + mime)) continue;
          const b64 = dataUrl.split(",", 2)[1] || "";
          const approx = Math.floor(b64.length * 0.75);
          if (approx > 0 && approx <= MAX_IMG_BYTES) {
            return { dataUrl, b64, bytes: approx, mime };
          }
        }
      }
    }
    throw new Error("too_big");
  }

  function renderTextWithMentions(text) {
    const p = h("p", { class: "comm-text" });
    const re = /(@[A-Za-z0-9ÁÉÍÓÚáéíóúÑñÜü._-]{3,20})/g;
    let last = 0, m;
    while ((m = re.exec(text)) !== null) {
      if (m.index > last) p.append(text.slice(last, m.index));
      p.append(h("span", { class: "comm-mention" }, m[1]));
      last = m.index + m[1].length;
    }
    if (last < text.length) p.append(text.slice(last));
    return p;
  }

  function roleBadge(role) {
    if (role === "admin") {
      return h("span", { class: "comm-role is-admin" }, icon("shield"), "Admin");
    }
    if (role === "mod") {
      return h("span", { class: "comm-role is-mod" }, icon("star"), "Mod");
    }
    return null;
  }

  function mount(main, params = {}) {
    stopPolling();
    const es = lang() !== "en";
    const shell = h("div", { class: "comm-shell" });
    let activeTab = params.feedbackOnly ? "feedback" : "chat";
    let activeRoom = ["anuncios", "general"].includes(params.room) ? params.room : store.get("comm.room", "general");
    if (!["anuncios", "general"].includes(activeRoom)) activeRoom = "general";
    let stateSnap = null;
    let msgMap = new Map();
    let lastSeq = 0;
    let syncingNow = false;
    let replyTo = null;
    let editingMsg = null;
    let pendingImg = null;
    let pendingBurn = "";
    let filterText = "";
    let searchOpen = false;
    const ignored = getIgnored();

    const bodyBox = h("div", { class: "comm-body" });
    add(shell, bodyBox);
    fill(main, shell);

    // -----------------------------------------------------------------------
    // Profile editor sheet (alias + accent color, monogram avatar)
    // -----------------------------------------------------------------------
    function openProfileSheet(me, colors, required = false) {
      let chosenColor = (me && me.color) || "teal";
      const aliasInput = field({
        type: "text", maxlength: "20", value: (me && me.alias) || "",
        placeholder: es ? "Tu alias (ej. Luna_92)" : "Your alias (e.g. Luna_92)",
        "aria-label": "Alias",
      });
      const previewAv = h("span", { class: "comm-avatar", "data-color": chosenColor }, initialsFor((me && me.alias) || "?"));
      const previewName = h("b", {}, (me && me.alias) ? "@" + me.alias : (es ? "@alias" : "@alias"));
      const updatePreview = () => {
        const v = aliasInput.value.trim();
        previewAv.dataset.color = chosenColor;
        previewAv.textContent = initialsFor(v || "?");
        previewName.textContent = v ? "@" + v : "@alias";
      };
      aliasInput.addEventListener("input", updatePreview);
      const colorRow = h("div", { class: "comm-swatches" });
      const drawColors = () => fill(colorRow, ...(colors || ["teal", "blue", "violet", "rose", "amber", "emerald", "indigo", "slate"]).map(c =>
        h("button", {
          type: "button", class: "comm-swatch" + (c === chosenColor ? " active" : ""),
          "data-color": c, "aria-label": c,
          onclick: () => { chosenColor = c; drawColors(); updatePreview(); },
        })));
      drawColors();
      const saveBtn = h("button", {
        class: "btn primary wide", onclick: async () => {
          const val = aliasInput.value.trim();
          if (val.length < 3) return toast(es ? "Mínimo 3 caracteres." : "Minimum 3 characters.", "bad");
          saveBtn.disabled = true;
          try {
            const res = await bridge.call("community", { do: "set_profile", alias: val, color: chosenColor });
            if (stateSnap && res.profile) stateSnap.me = res.profile;
            toast(es ? "Alias guardado." : "Alias saved.", "ok");
            closeSheet();
            renderChatShell(true);
          } catch (err) {
            toast(err.message || (es ? "No se pudo guardar." : "Could not save."), "bad");
          } finally { saveBtn.disabled = false; }
        }
      }, es ? "Guardar alias" : "Save alias");
      const content = h("div", { class: "comm-onboard" },
        h("div", { class: "comm-avatar-preview" }, previewAv, h("div", {}, previewName,
          h("div", { class: "muted small" }, es ? "Solo se muestra este alias." : "Only this alias is shown."))),
        h("label", {}, h("small", { class: "muted" }, "Alias (3–20)"), aliasInput),
        h("div", {}, h("small", { class: "muted" }, "Color"), colorRow),
        saveBtn);
      openSheet(required ? (es ? "Elige tu alias" : "Pick your alias") : (es ? "Mi perfil" : "My profile"), content);
    }

    // -----------------------------------------------------------------------
    // Poll builder sheet
    // -----------------------------------------------------------------------
    function openPollSheet() {
      const qIn = field({ type: "text", maxlength: "160", placeholder: es ? "Pregunta…" : "Question…" });
      const opts = [0, 1, 2, 3].map(i => field({
        type: "text", maxlength: "60",
        placeholder: (es ? `Opción ${i + 1}` : `Option ${i + 1}`) + (i < 2 ? " *" : ""),
      }));
      const sendBtn = h("button", {
        class: "btn primary wide", onclick: async () => {
          const q = qIn.value.trim();
          const vals = opts.map(o => o.value.trim()).filter(Boolean);
          if (!q || vals.length < 2) return toast(es ? "Escribe la pregunta y al menos 2 opciones." : "Enter a question and at least 2 options.", "bad");
          sendBtn.disabled = true;
          try {
            await bridge.call("community", { do: "send", room: activeRoom, text: "", poll: { q, options: vals }, burn: pendingBurn });
            closeSheet();
            syncRoom(false);
          } catch (err) { toast(err.message || "Error", "bad"); }
          finally { sendBtn.disabled = false; }
        }
      }, es ? "Publicar encuesta" : "Publish poll");
      openSheet(es ? "Nueva encuesta" : "New poll", h("div", { class: "comm-onboard" }, qIn, ...opts, sendBtn));
    }

    // -----------------------------------------------------------------------
    // Admin / Mod panel sheet (SVG icons only)
    // -----------------------------------------------------------------------
    async function openModSheet(roomMeta) {
      const box = h("div", { class: "comm-onboard" }, h("p", { class: "muted small" }, t("loading")));
      openSheet(t("comm_mod_title"), box);
      const isAdmin = stateSnap && stateSnap.me && stateSnap.me.role === "admin";
      try {
        const q = await bridge.call("community", { do: "mod_queue" });
        const ttlSel = select(String(roomMeta.ttl_hours), [
          ["24", "24 h"], ["72", es ? "72 h (3 días)" : "72 h (3 days)"], ["168", es ? "7 días" : "7 days"],
        ], async v => {
          await bridge.call("community", { do: "room_config", room: activeRoom, ttl_hours: Number(v) });
          toast(t("done"), "ok"); syncRoom(true);
        });
        const slowSel = select(String(roomMeta.slow_mode), [
          ["0", es ? "Sin límite" : "Off"], ["10", "10 s"], ["30", "30 s"], ["60", "60 s"],
        ], async v => {
          await bridge.call("community", { do: "room_config", room: activeRoom, slow_mode: Number(v) });
          toast(t("done"), "ok"); syncRoom(true);
        });
        const lockBtn = h("button", { class: "btn ghost small comm-sheet-btn", onclick: async () => {
          await bridge.call("community", { do: "room_config", room: activeRoom, locked: !roomMeta.locked });
          toast(t("done"), "ok"); closeSheet(); syncRoom(true);
        } }, icon(roomMeta.locked ? "unlock" : "lock"),
          roomMeta.locked ? (es ? "Abrir sala" : "Unlock room") : t("comm_readonly"));
        const linkBtn = h("button", { class: "btn ghost small comm-sheet-btn", onclick: async () => {
          await bridge.call("community", { do: "room_config", room: activeRoom, block_links: !roomMeta.block_links });
          toast(t("done"), "ok"); closeSheet(); syncRoom(true);
        } }, icon(roomMeta.block_links ? "link" : "noLink"),
          roomMeta.block_links ? (es ? "Permitir enlaces" : "Allow links") : (es ? "Bloquear enlaces" : "Block links"));
        const clearBtn = isAdmin ? h("button", { class: "btn ghost small comm-sheet-btn comm-danger", onclick: async () => {
          if (await confirmBox(t("comm_clear_room"), t("comm_clear_room_q"), t("delete"))) {
            await bridge.call("community", { do: "clear_room", room: activeRoom });
            toast(t("done"), "ok"); closeSheet(); syncRoom(true);
          }
        } }, icon("trash"), t("comm_clear_room")) : null;

        const repNodes = (q.reports || []).length
          ? q.reports.map(r => h("div", { class: "card" },
            h("b", {}, `@${r.target_alias} · #${r.room}`),
            h("p", { class: "small" }, `"${r.snippet}"`),
            h("small", { class: "muted" }, `${es ? "Por" : "By"} @${r.by_alias}: ${r.reason}`),
            h("div", { class: "row wrap tight" },
              h("button", { class: "btn ghost small comm-sheet-btn", onclick: async () => {
                await bridge.call("community", { do: "delete", room: r.room, id: r.msg_id }).catch(() => {});
                await bridge.call("community", { do: "resolve_report", id: r.id });
                toast(t("done"), "ok"); openModSheet(roomMeta);
              } }, icon("trash"), es ? "Borrar" : "Delete"),
              h("button", { class: "btn ghost small comm-sheet-btn", onclick: async () => {
                await bridge.call("community", { do: "mute", uid: r.target_uid, duration: "24h" });
                await bridge.call("community", { do: "resolve_report", id: r.id });
                toast("Mute 24h", "ok"); openModSheet(roomMeta);
              } }, icon("clock"), "24h"),
              h("button", { class: "btn ghost small", onclick: async () => {
                await bridge.call("community", { do: "resolve_report", id: r.id });
                openModSheet(roomMeta);
              } }, es ? "Descartar" : "Dismiss"))))
          : [h("p", { class: "muted small" }, es ? "Sin reportes pendientes." : "No open reports.")];

        const banNodes = (q.bans || []).map(b => h("div", { class: "row" },
          h("span", { class: "grow small" }, `@${b.alias}`),
          h("button", { class: "btn ghost small", onclick: async () => {
            await bridge.call("community", { do: "unban", uid: b.uid });
            toast(t("done"), "ok"); openModSheet(roomMeta);
          } }, es ? "Desbanear" : "Unban")));

        const modNodes = isAdmin ? (q.mods || []).map(md => h("div", { class: "row" },
          h("span", { class: "grow small comm-sheet-btn" }, icon("star"), `@${md.alias}`),
          h("button", { class: "btn ghost small", onclick: async () => {
            await bridge.call("community", { do: "set_mod", uid: md.uid, enabled: false });
            toast(t("done"), "ok"); openModSheet(roomMeta);
          } }, es ? "Quitar mod" : "Remove mod"))) : [];

        const auditNodes = (q.audit || []).slice(0, 12).map(a =>
          h("div", { class: "small muted" }, `${fmtDate(a.at)} · @${a.by} · ${a.action}: ${a.detail}`));

        fill(box,
          h("div", { class: "card comm-onboard" },
            h("div", { class: "comm-sheet-btn" }, icon(roomGlyph(roomMeta.id)), h("b", {}, roomMeta.name)),
            h("div", { class: "setting" }, h("span", { class: "grow" }, t("comm_burn")), ttlSel),
            h("div", { class: "setting" }, h("span", { class: "grow" }, es ? "Modo lento" : "Slow mode"), slowSel),
            h("div", { class: "row wrap tight" }, lockBtn, linkBtn, clearBtn)),
          h("h4", {}, es ? `Reportes (${(q.reports || []).length})` : `Reports (${(q.reports || []).length})`),
          ...repNodes,
          banNodes.length ? h("h4", {}, es ? "Baneados" : "Banned") : null,
          ...banNodes,
          modNodes.length ? h("h4", {}, es ? "Moderadores" : "Moderators") : null,
          ...modNodes,
          auditNodes.length ? h("details", { class: "card" }, h("summary", {}, es ? "Auditoría" : "Audit log"), ...auditNodes) : null);
      } catch (err) {
        fill(box, h("p", { class: "note bad" }, err.message || "Error"));
      }
    }

    // -----------------------------------------------------------------------
    // Message context sheet (SVG icons only)
    // -----------------------------------------------------------------------
    function openMsgMenu(m) {
      const me = (stateSnap && stateSnap.me) || {};
      const staff = me.role === "admin" || me.role === "mod";
      const rxList = (stateSnap && stateSnap.reactions) || ["👍", "❤️", "😂", "🔥", "👀"];
      const items = [
        h("div", { class: "row wrap tight", style: "padding:6px 4px 10px" }, ...rxList.map(em => h("button", {
          class: "btn ghost small", onclick: async () => {
            closeSheet();
            try {
              const r = await bridge.call("community", { do: "react", room: activeRoom, id: m.id, emoji: em });
              if (r.message) { msgMap.set(m.id, r.message); paintFeed(); }
            } catch (e) { toast(e.message || "Error", "bad"); }
          }
        }, em))),
        h("button", { class: "list-row", onclick: () => {
          closeSheet();
          replyTo = { id: m.id, alias: m.alias, snippet: (m.text || (m.poll ? t("comm_poll") : t("comm_photo"))).slice(0, 70) };
          editingMsg = null;
          paintComposeBars();
          if (composerInput && !composerBox.hidden) composerInput.focus();
        } }, icon("reply"), h("span", { class: "grow" }, t("comm_reply"))),
      ];
      if (m.me && (Date.now() / 1000 - m.at) <= 295) {
        items.push(h("button", { class: "list-row", onclick: () => {
          closeSheet(); editingMsg = m; replyTo = null;
          if (composerInput) { composerInput.value = m.text || ""; autoGrow(); composerInput.focus(); }
          paintComposeBars();
        } }, icon("edit"), h("span", { class: "grow" }, t("comm_edit"))));
      }
      if (m.me || staff) {
        items.push(h("button", { class: "list-row comm-danger", onclick: async () => {
          closeSheet();
          if (await confirmBox(t("delete"), t("comm_delete_q"), t("delete"))) {
            try {
              await bridge.call("community", { do: "delete", room: activeRoom, id: m.id });
              msgMap.delete(m.id);
              paintFeed();
              syncRoom(false);
            } catch (e) { toast(e.message || "Error", "bad"); }
          }
        } }, icon("trash"), h("span", { class: "grow" }, t("comm_delete"))));
      }
      if (!m.me) {
        items.push(h("button", { class: "list-row", onclick: () => {
          closeSheet();
          if (ignored.has(m.uid)) ignored.delete(m.uid); else ignored.add(m.uid);
          saveIgnored(ignored); paintFeed();
          toast(ignored.has(m.uid)
            ? (es ? `@${m.alias} ignorado` : `Ignored @${m.alias}`)
            : (es ? `Ya ves a @${m.alias}` : `Unignored @${m.alias}`), "ok");
        } }, icon("eyeOff"), h("span", { class: "grow" }, ignored.has(m.uid)
          ? (es ? `Mostrar a @${m.alias}` : `Unignore @${m.alias}`)
          : (es ? `Ignorar a @${m.alias}` : `Ignore @${m.alias}`))));
        items.push(h("button", { class: "list-row", onclick: async () => {
          closeSheet();
          try {
            await bridge.call("community", { do: "report", room: activeRoom, id: m.id, reason: es ? "Reportado" : "Reported" });
            toast(es ? "Reporte enviado." : "Report sent.", "ok");
          } catch (e) { toast(e.message || "Error", "bad"); }
        } }, icon("alert"), h("span", { class: "grow" }, t("comm_report"))));
      }
      if (staff) {
        items.push(h("button", { class: "list-row", onclick: async () => {
          closeSheet();
          await bridge.call("community", { do: "pin", room: activeRoom, id: m.id });
          toast(es ? "Fijado." : "Pinned.", "ok"); syncRoom(true);
        } }, icon("pin"), h("span", { class: "grow" }, t("comm_pin"))));
        if (!m.me && m.role !== "admin") {
          items.push(h("button", { class: "list-row", onclick: async () => {
            closeSheet();
            await bridge.call("community", { do: "mute", uid: m.uid, duration: "1h" });
            toast(`@${m.alias} · 1h`, "ok");
          } }, icon("clock"), h("span", { class: "grow" }, es ? `Silenciar @${m.alias} (1 h)` : `Mute @${m.alias} (1h)`)));
          items.push(h("button", { class: "list-row", onclick: async () => {
            closeSheet();
            const r = await bridge.call("community", { do: "purge_user", room: activeRoom, uid: m.uid, count: 15 });
            (r.removed_ids || []).forEach(id => msgMap.delete(id));
            paintFeed();
            toast(es ? "Mensajes purgados." : "Messages purged.", "ok");
          } }, icon("trash"), h("span", { class: "grow" }, es ? `Purgar últimos 15 de @${m.alias}` : `Purge last 15 from @${m.alias}`)));
          items.push(h("button", { class: "list-row", onclick: async () => {
            closeSheet();
            await bridge.call("community", { do: "shadow_mute", uid: m.uid, enabled: true });
            toast(`Shadow-mute · @${m.alias}`, "ok");
          } }, icon("eyeOff"), h("span", { class: "grow" }, `Shadow-mute @${m.alias}`)));
          if (me.role === "admin") {
            const isMod = m.role === "mod";
            items.push(h("button", { class: "list-row", onclick: async () => {
              closeSheet();
              await bridge.call("community", { do: "set_mod", uid: m.uid, enabled: !isMod });
              toast(t("done"), "ok"); syncRoom(true);
            } }, icon("star"), h("span", { class: "grow" }, isMod
              ? (es ? "Quitar moderador" : "Remove moderator")
              : (es ? "Nombrar moderador" : "Promote to moderator"))));
          }
          items.push(h("button", { class: "list-row comm-danger", onclick: async () => {
            closeSheet();
            if (await confirmBox("Ban", es ? `¿Expulsar a @${m.alias}?` : `Ban @${m.alias}?`, "Ban")) {
              await bridge.call("community", { do: "ban", uid: m.uid, reason: "Moderación" });
              toast(`@${m.alias} baneado`, "ok"); syncRoom(true);
            }
          } }, icon("ban"), h("span", { class: "grow" }, es ? `Banear @${m.alias}` : `Ban @${m.alias}`)));
        }
      }
      openSheet(`@${m.alias}`, h("div", { class: "card list" }, ...items));
    }

    // -----------------------------------------------------------------------
    // Chat DOM refs & helpers
    // -----------------------------------------------------------------------
    let roomsBar, metaBar, searchWrap, searchInput, pinBar, feedEl, dockEl,
        replyBar, imgBar, composerBox, composerInput, burnBtn, sendBtn, statusLine;

    function autoGrow() {
      if (!composerInput) return;
      composerInput.style.height = "auto";
      composerInput.style.height = Math.min(96, Math.max(34, composerInput.scrollHeight)) + "px";
    }

    function paintBurnBtn() {
      if (!burnBtn) return;
      burnBtn.classList.toggle("active", !!pendingBurn);
      burnBtn.title = `${t("comm_burn")}: ${pendingBurn || t("comm_burn_room")}`;
      burnBtn.setAttribute("aria-label", burnBtn.title);
      fill(burnBtn, icon("clock"), pendingBurn ? h("span", { class: "comm-burn-pill" }, pendingBurn) : null);
    }

    function paintComposeBars() {
      if (!replyBar || !imgBar) return;
      if (editingMsg) {
        replyBar.hidden = false;
        fill(replyBar,
          h("span", {}, (es ? "Editando: " : "Editing: ") + (editingMsg.text || "").slice(0, 60)),
          h("button", { type: "button", class: "comm-more-btn", "aria-label": t("close"), onclick: () => {
            editingMsg = null; composerInput.value = ""; autoGrow(); paintComposeBars();
          } }, icon("close")));
      } else if (replyTo) {
        replyBar.hidden = false;
        fill(replyBar,
          h("span", {}, `@${replyTo.alias}: ${replyTo.snippet}`),
          h("button", { type: "button", class: "comm-more-btn", "aria-label": t("close"), onclick: () => {
            replyTo = null; paintComposeBars();
          } }, icon("close")));
      } else {
        replyBar.hidden = true; replyBar.replaceChildren();
      }
      if (pendingImg) {
        imgBar.hidden = false;
        fill(imgBar,
          h("img", { src: pendingImg.dataUrl, alt: "" }),
          h("span", {}, `${Math.max(1, Math.round(pendingImg.bytes / 1024))} KB · 4h`),
          h("button", { type: "button", class: "comm-more-btn", "aria-label": t("close"), onclick: () => {
            pendingImg = null; paintComposeBars();
          } }, icon("close")));
      } else {
        imgBar.hidden = true; imgBar.replaceChildren();
      }
    }

    async function loadMediaInto(box, media) {
      if (media.expired) {
        fill(box, h("span", { class: "comm-media-expired" }, icon("image"), es ? "Imagen expirada" : "Image expired"));
        return;
      }
      const cached = mediaCache.get(media.id);
      if (cached === "expired") {
        fill(box, h("span", { class: "comm-media-expired" }, icon("image"), es ? "Imagen expirada" : "Image expired"));
        return;
      }
      if (cached) {
        fill(box, h("img", { class: "comm-media-img", src: cached, alt: "", onclick: () =>
          openSheet(t("comm_photo"), h("img", { src: cached, style: "width:100%;border-radius:12px" })) }));
        return;
      }
      const btn = h("button", { class: "btn ghost small comm-sheet-btn", onclick: async () => {
        btn.disabled = true; btn.textContent = t("loading");
        try {
          const r = await bridge.call("community", { do: "get_media", id: media.id });
          if (r && !r.expired && r.data) {
            const url = `data:${r.mime || "image/webp"};base64,${r.data}`;
            mediaCache.set(media.id, url);
            loadMediaInto(box, media);
          } else {
            mediaCache.set(media.id, "expired");
            loadMediaInto(box, { ...media, expired: true });
          }
        } catch (_) {
          btn.disabled = false;
          fill(btn, icon("image"), es ? "Reintentar" : "Retry");
        }
      } }, icon("image"), `${es ? "Ver imagen" : "View image"} (${Math.max(1, Math.round(media.size / 1024))} KB)`);
      fill(box, btn);
    }

    function paintFeed(scrollBottom = false) {
      if (!feedEl) return;
      const list = [...msgMap.values()]
        .filter(m => !m.deleted)
        .filter(m => !ignored.has(m.uid))
        .filter(m => !filterText || (m.text + " " + m.alias).toLocaleLowerCase().includes(filterText))
        .sort((a, b) => a.at - b.at || a.seq - b.seq);
      if (!list.length) {
        fill(feedEl, h("div", { class: "comm-empty-state" },
          h("span", { class: "comm-empty-ic" }, icon(filterText ? "search" : roomGlyph(activeRoom))),
          h("span", {}, filterText ? t("comm_no_match") : t("comm_empty"))));
        return;
      }
      const nodes = list.map(m => {
        const cls = "comm-msg" + (m.me ? " is-me" : "");
        const header = h("div", { class: "comm-author" },
          h("div", { class: "comm-author-left" },
            h("span", { class: "comm-avatar", "data-color": m.color || "teal" }, initialsFor(m.alias)),
            h("b", {}, m.alias),
            roleBadge(m.role)),
          h("button", {
            type: "button", class: "comm-more-btn", "aria-label": t("comm_more"),
            onclick: () => openMsgMenu(m),
          }, icon("more")));
        const quote = m.reply
          ? h("div", { class: "comm-quote" }, icon("reply"), h("span", {}, `@${m.reply.alias}: ${m.reply.snippet}`))
          : null;
        const textNode = m.text ? renderTextWithMentions(m.text) : null;
        let mediaNode = null;
        if (m.media) {
          mediaNode = h("div", { class: "comm-media-box" });
          loadMediaInto(mediaNode, m.media);
        }
        let pollNode = null;
        if (m.poll) {
          const total = m.poll.total || 0;
          pollNode = h("div", { class: "comm-poll" },
            h("div", { class: "comm-poll-q" }, icon("chart"), h("span", {}, m.poll.q)),
            ...(m.poll.options || []).map(opt => {
              const pct = total ? Math.round(opt.n * 100 / total) : 0;
              return h("button", {
                class: "comm-poll-opt" + (opt.me ? " me" : ""),
                onclick: async () => {
                  try {
                    const r = await bridge.call("community", { do: "vote", room: activeRoom, id: m.id, option: opt.i });
                    if (r.message) { msgMap.set(m.id, r.message); paintFeed(); }
                  } catch (e) { toast(e.message || "Error", "bad"); }
                }
              }, h("span", { class: "comm-poll-bar", style: `width:${pct}%` }),
                h("span", {}, opt.label),
                h("span", { class: "muted small" }, `${pct}% (${opt.n})`));
            }),
            h("small", { class: "muted" }, `${total} ${es ? (total === 1 ? "voto" : "votos") : (total === 1 ? "vote" : "votes")}`));
        }
        const rxEntries = Object.entries(m.reactions || {});
        const rxRow = rxEntries.length ? h("div", { class: "comm-rx-row" }, ...rxEntries.map(([em, info]) =>
          h("button", {
            class: "comm-rx-btn" + (info.me ? " me" : ""),
            onclick: async () => {
              try {
                const r = await bridge.call("community", { do: "react", room: activeRoom, id: m.id, emoji: em });
                if (r.message) { msgMap.set(m.id, r.message); paintFeed(); }
              } catch (e) { toast(e.message || "Error", "bad"); }
            }
          }, em, String(info.n)))) : null;
        const foot = h("div", { class: "comm-foot" },
          m.burn ? h("span", { class: "comm-burn-tag" }, icon("clock"), m.burn) : null,
          m.edited ? h("span", {}, es ? "editado" : "edited") : null,
          h("span", {}, fmtTime(m.at)));
        return h("div", { class: cls, "data-msg-id": m.id },
          h("div", { class: "comm-bubble" }, header, quote, textNode, mediaNode, pollNode, rxRow, foot));
      });
      fill(feedEl, ...nodes);
      if (scrollBottom) feedEl.scrollTop = feedEl.scrollHeight;
    }

    async function syncRoom(full = false) {
      if (syncingNow || !bodyBox.isConnected || activeTab !== "chat") return;
      if (full) { lastSeq = 0; msgMap.clear(); }
      syncingNow = true;
      try {
        const res = await bridge.call("community", { do: "sync", room: activeRoom, since_seq: full ? 0 : lastSeq }, { quiet: !full });
        if (!bodyBox.isConnected || activeTab !== "chat") return;
        const wasAtBottom = !feedEl || (feedEl.scrollHeight - feedEl.clientHeight - feedEl.scrollTop < 60);
        stateSnap = res;
        lastSeq = Number(res.seq || lastSeq);
        if (res.me && res.me.alias) store.set("community.joined", true);
        // Only advance a room cursor when its chat is actually visible.
        if (document.visibilityState !== "hidden" && current.view === "community") {
          const cursors = store.get("community.summary", {});
          for (const room of res.rooms || []) if (cursors[room.id] === undefined) cursors[room.id] = lastSeq;
          cursors[activeRoom] = lastSeq;
          store.set("community.summary", cursors);
        }
        const removed = Array.isArray(res.removed_ids) ? res.removed_ids : [];
        removed.forEach(id => msgMap.delete(id));
        const incoming = Array.isArray(res.messages) ? res.messages : [];
        incoming.forEach(m => {
          if (m.deleted) msgMap.delete(m.id);
          else msgMap.set(m.id, m);
        });
        // Room pills (SVG icons + lock indicator on read-only rooms)
        const rooms = (res.rooms || []).filter(r => ["anuncios", "general"].includes(r.id));
        const currentMeta = rooms.find(r => r.id === activeRoom) || rooms[0];
        fill(roomsBar, ...rooms.map(r => {
          const isRo = r.admin_only || r.locked;
          return h("button", {
            type: "button", class: "comm-room-pill" + (r.id === activeRoom ? " active" : ""),
            onclick: () => {
              if (r.id === activeRoom) return;
              activeRoom = r.id; store.set("comm.room", activeRoom); current.params = { room: activeRoom };
              replyTo = null; editingMsg = null; paintComposeBars();
              syncRoom(true);
            }
          },
          icon(roomGlyph(r.id)),
          h("span", {}, r.name),
          isRo ? icon("lock", "comm-lock-ic") : null,
          r.count ? h("small", {}, String(r.count)) : null);
        }));

        // Compact 1-line meta/tools bar
        const me = res.me || {};
        const staff = me.role === "admin" || me.role === "mod";
        const stats = [
          h("span", { class: "comm-meta-stat", title: `${res.member_count || 0} ${t("comm_members")}` },
            icon("users"), String(res.member_count || 0)),
        ];
        if (currentMeta) {
          stats.push(h("span", { class: "comm-meta-stat", title: `${t("comm_burn")}: ${currentMeta.ttl_hours}h` },
            icon("clock"), `${currentMeta.ttl_hours}h`));
          if (currentMeta.slow_mode) {
            stats.push(h("span", { class: "comm-meta-stat" }, icon("timer"), `${currentMeta.slow_mode}s`));
          }
          if (currentMeta.locked || currentMeta.admin_only) {
            stats.push(h("span", { class: "comm-meta-stat", title: t("comm_readonly") }, icon("lock")));
          }
        }
        const searchToggle = h("button", {
          type: "button", class: "comm-icon-sm" + (searchOpen ? " active" : ""),
          "aria-label": t("comm_search_ph"),
          onclick: () => {
            searchOpen = !searchOpen;
            searchWrap.hidden = !searchOpen;
            searchToggle.classList.toggle("active", searchOpen);
            if (searchOpen) searchInput.focus();
            else if (filterText) { filterText = ""; searchInput.value = ""; paintFeed(); }
          },
        }, icon("search"));
        fill(metaBar,
          h("div", { class: "comm-meta-info" }, ...stats),
          h("div", { class: "comm-meta-actions" },
            searchToggle,
            staff && currentMeta ? h("button", {
              type: "button", class: "comm-chip-btn is-mod",
              onclick: () => openModSheet(currentMeta),
            }, icon("shield"), h("span", {}, t("comm_mod")),
              res.open_reports ? h("span", { class: "comm-badge-dot" }, String(res.open_reports)) : null) : null,
            h("button", {
              type: "button", class: "comm-chip-btn",
              onclick: () => openProfileSheet(me, res.colors, false),
            }, icon("user"), h("span", {}, me.alias ? `@${me.alias}` : "Alias")),
            h("button", {
              type: "button", class: "comm-icon-sm", "aria-label": t("refresh"),
              onclick: () => syncRoom(false),
            }, icon("refresh"))));

        // Pinned message bar
        const pins = res.pinned || [];
        if (pins.length) {
          pinBar.hidden = false;
          fill(pinBar, icon("pin"), h("span", {}, `@${pins[0].alias}: ${pins[0].snippet}`));
          pinBar.onclick = () => {
            const target = feedEl && feedEl.querySelector(`[data-msg-id="${pins[0].id}"]`);
            if (target) target.scrollIntoView({ behavior: "smooth", block: "center" });
          };
        } else {
          pinBar.hidden = true;
        }

        // Composer vs read-only / alias prompt (always pinned at bottom!)
        const readOnly = res.banned
          || (currentMeta && currentMeta.admin_only && me.role !== "admin")
          || (currentMeta && currentMeta.locked && !staff);
        if (res.banned) {
          composerBox.hidden = true;
          statusLine.hidden = false;
          fill(statusLine, h("div", { class: "comm-readonly-bar" }, icon("ban"),
            es ? "Acceso suspendido." : "Access suspended."));
        } else if (!me.alias) {
          composerBox.hidden = true;
          statusLine.hidden = false;
          fill(statusLine, h("button", {
            class: "btn primary wide comm-sheet-btn",
            style: "justify-content:center",
            onclick: () => openProfileSheet(me, res.colors, true),
          }, icon("user"), t("comm_pick_alias")));
        } else if (readOnly) {
          composerBox.hidden = true;
          statusLine.hidden = false;
          fill(statusLine, h("div", { class: "comm-readonly-bar" }, icon("lock"),
            currentMeta && currentMeta.admin_only ? t("comm_admin_only") : t("comm_readonly")));
        } else {
          composerBox.hidden = false;
          statusLine.hidden = true;
          statusLine.replaceChildren();
        }
        paintFeed(full || (wasAtBottom && incoming.length > 0));
      } catch (err) {
        if (full && statusLine) {
          statusLine.hidden = false;
          fill(statusLine, h("div", { class: "comm-readonly-bar" }, icon("alert"),
            err.message || (es ? "No se pudo sincronizar." : "Could not sync.")));
        }
      } finally { syncingNow = false; }
    }

    function renderChatShell(forceFull = true) {
      stopPolling();
      roomsBar = h("div", { class: "comm-rooms" });
      metaBar = h("div", { class: "comm-meta-bar" });
      searchInput = field({
        type: "search", placeholder: t("comm_search_ph"), "aria-label": t("comm_search_ph"),
        value: filterText,
      });
      searchInput.addEventListener("input", () => {
        filterText = searchInput.value.trim().toLocaleLowerCase();
        paintFeed();
      });
      searchWrap = h("div", { class: "comm-search-wrap", hidden: !searchOpen }, searchInput);
      pinBar = h("div", { class: "comm-pin-banner", hidden: true });
      feedEl = h("div", { class: "comm-feed" },
        h("div", { class: "comm-empty-state" }, h("span", {}, t("loading"))));

      statusLine = h("div", { role: "status", hidden: true });
      replyBar = h("div", { class: "comm-reply-bar", hidden: true });
      imgBar = h("div", { class: "comm-img-preview", hidden: true });
      composerInput = h("textarea", {
        maxlength: "800", rows: "1",
        placeholder: t("comm_write_ph"),
        "aria-label": t("comm_write_ph"),
      });
      composerInput.addEventListener("input", autoGrow);

      const imgFile = h("input", { type: "file", accept: "image/*", hidden: true });
      imgFile.addEventListener("change", async () => {
        const f = imgFile.files && imgFile.files[0]; imgFile.value = "";
        if (!f) return;
        try {
          pendingImg = await compressImage(f);
          paintComposeBars();
        } catch (_) {
          toast(es ? "Imagen mayor a 64 KB tras comprimir." : "Image still over 64 KB after compression.", "bad");
        }
      });

      burnBtn = h("button", {
        type: "button", class: "comm-tool-btn",
        onclick: () => {
          const idx = BURN_CYCLE.indexOf(pendingBurn);
          pendingBurn = BURN_CYCLE[(idx + 1) % BURN_CYCLE.length];
          paintBurnBtn();
          toast(`${t("comm_burn")}: ${pendingBurn || t("comm_burn_room")}`, "ok");
        },
      });
      paintBurnBtn();

      const doSend = async () => {
        const text = composerInput.value.trim();
        if (!text && !pendingImg) return;
        sendBtn.disabled = true;
        try {
          if (editingMsg) {
            const r = await bridge.call("community", { do: "edit", room: activeRoom, id: editingMsg.id, text });
            if (r.message) msgMap.set(r.message.id, r.message);
            editingMsg = null;
          } else {
            const payload = { do: "send", room: activeRoom, text, burn: pendingBurn };
            if (replyTo) payload.reply_to = replyTo.id;
            if (pendingImg) payload.image = pendingImg.b64;
            const r = await bridge.call("community", { ...payload });
            if (r.message) { msgMap.set(r.message.id, r.message); lastSeq = Math.max(lastSeq, r.seq || 0); }
            replyTo = null; pendingImg = null;
          }
          composerInput.value = "";
          autoGrow();
          paintComposeBars();
          paintFeed(true);
        } catch (err) {
          toast(err.message || "Error", "bad");
        } finally { sendBtn.disabled = false; }
      };
      composerInput.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); doSend(); }
      });
      sendBtn = h("button", {
        type: "button", class: "comm-send-btn", "aria-label": t("comm_send"), title: t("comm_send"),
        onclick: doSend,
      }, icon("send"));

      composerBox = h("div", { class: "comm-composer", hidden: true },
        replyBar, imgBar,
        h("div", { class: "comm-compose-row" },
          h("button", {
            type: "button", class: "comm-tool-btn", "aria-label": t("comm_photo"), title: t("comm_photo"),
            onclick: () => imgFile.click(),
          }, icon("image")),
          h("button", {
            type: "button", class: "comm-tool-btn", "aria-label": t("comm_poll"), title: t("comm_poll"),
            onclick: openPollSheet,
          }, icon("chart")),
          burnBtn,
          composerInput,
          sendBtn,
          imgFile));

      dockEl = h("div", { class: "comm-dock" }, statusLine, composerBox);
      fill(bodyBox,
        h("div", { class: "comm-top" }, roomsBar, metaBar, searchWrap, pinBar),
        feedEl,
        dockEl);
      syncRoom(forceFull);
      pollTimer = setInterval(() => {
        if (bodyBox.isConnected && activeTab === "chat" && document.visibilityState !== "hidden") syncRoom(false);
        else if (!bodyBox.isConnected) stopPolling();
      }, 12000);
    }

    // -----------------------------------------------------------------------
    // Private Feedback tab
    //   - Admin: clean category-grouped Inbox cards (NO self-submit form!)
    //   - Member: compact ticket submit card + own ticket list
    // -----------------------------------------------------------------------
    async function renderFeedbackTab() {
      const scroller = h("div", { class: "comm-fb-scroll" },
        h("div", { class: "comm-empty-state" }, h("span", {}, t("loading"))));
      fill(bodyBox, scroller);

      let adminCat = "all";
      let adminStatus = "open";
      let selectedCat = "idea";
      let cachedResp = null;

      function renderTicketCard(tk, isAdmin) {
        const cm = catMeta(tk.category);
        const replyInput = field({
          type: "text", maxlength: "1000",
          placeholder: t("comm_fb_reply_ph"),
          "aria-label": t("comm_fb_reply_ph"),
        });
        const replyBtn = h("button", {
          class: "btn ghost small comm-sheet-btn",
          onclick: async () => {
            const v = replyInput.value.trim();
            if (!v) return;
            replyBtn.disabled = true;
            try {
              await bridge.call("feedback", { do: "reply", id: tk.id, text: v });
              toast(es ? "Respuesta guardada" : "Reply saved", "ok");
              loadTickets();
            } catch (e) { toast(e.message || "Error", "bad"); }
            finally { replyBtn.disabled = false; }
          },
        }, icon("send"), t("comm_reply"));
        const statusBtn = (isAdmin || tk.mine) ? h("button", {
          class: "btn ghost small",
          onclick: async () => {
            await bridge.call("feedback", { do: tk.status === "open" ? "close" : "reopen", id: tk.id });
            loadTickets();
          },
        }, tk.status === "open" ? t("comm_fb_close") : t("comm_fb_reopen")) : null;
        const delBtn = isAdmin ? h("button", {
          type: "button", class: "comm-icon-sm comm-danger", "aria-label": t("delete"), title: t("delete"),
          onclick: async () => {
            if (await confirmBox(t("delete"), t("comm_fb_delete_q"), t("delete"))) {
              await bridge.call("feedback", { do: "delete", id: tk.id });
              toast(t("done"), "ok");
              loadTickets();
            }
          },
        }, icon("trash")) : null;

        const content = h("article", { class: "card fb-card", "data-cat": cm.id },
          h("div", { class: "fb-head" },
            h("span", { class: "chip subtle" }, tk.id),
            h("span", { class: "fb-cat-tag", "data-cat": cm.id }, icon(cm.glyph), t(cm.key)),
            h("span", { class: "muted" }, `@${tk.alias}`),
            tk.version ? h("small", { class: "muted" }, `v${tk.version}`) : null,
            h("span", { class: "chip" + (tk.status === "open" ? " ok" : " subtle") },
              tk.status === "open" ? t("comm_fb_status_open") : t("comm_fb_status_closed")),
            h("small", { class: "muted", style: "margin-left:auto" }, fmtDate(tk.at))),
          h("p", { class: "comm-text" }, tk.text),
          ...(tk.replies || []).map((rp, index) => h("div", { class: "fb-reply" + (rp.by === "admin" ? " is-admin" : "") },
            h("div", { class: "fb-reply-head" },
              rp.by === "admin" ? icon("shield") : icon("user"),
              h("b", {}, rp.by === "admin" ? "Admin" : `@${rp.alias}`),
              h("small", { class: "muted" }, "· " + fmtDate(rp.at)),
              ((rp.by === "admin") === isAdmin) ? h("small", { class: "muted" },
                Number(tk.recipient_read_revision || 0) >= Number(rp.revision || index + 2)
                  ? (es ? "Leído" : "Read") : (es ? "Guardado" : "Saved")) : null),
            h("p", { class: "comm-text" }, rp.text))),
          tk.can_reply
            ? h("div", { class: "fb-actions" },
                h("div", { class: "fb-reply-field" }, replyInput),
                replyBtn, statusBtn, delBtn)
            : (isAdmin ? h("div", { class: "fb-actions" }, statusBtn, delBtn) : null));
        const unread = h("span", { class: "chip info", hidden: !tk.unread }, es ? "Nuevo" : "New");
        const thread = h("details", { class: "fb-thread", "data-ticket-id": tk.id },
          h("summary", {}, h("b", {}, tk.id), h("span", { class: "grow fb-preview" }, tk.text), unread), content);
        let marking = false;
        const markRead = (tries = 0) => {
          const visible = () => thread.isConnected && thread.open && current.view === "feedback" &&
            resultsVisible() && viewReady() && elementInView(Array.from(content.querySelectorAll(".comm-text")).at(-1));
          if (!visible()) {
            if (thread.isConnected && thread.open && tries < 8) setTimeout(() => markRead(tries + 1), 150);
            return;
          }
          requestAnimationFrame(() => requestAnimationFrame(async () => {
            if (!visible() || marking) return;
            marking = true;
            try {
              const revision = Number(tk.revision || 0);
              if (!revision) return;
              const result = await bridge.call("feedback", { do: "read", id: tk.id, revision }, { quiet: true });
              if (result.ticket) { tk.unread = result.ticket.unread; unread.hidden = !tk.unread; }
              feedbackNoticeRead(tk.id, revision);
            } catch (_) { /* Never clear unread when acknowledgement fails. */ }
            finally { marking = false; }
          }));
        };
        thread.addEventListener("toggle", () => { if (thread.open) markRead(); });
        scroller.addEventListener("scroll", () => { if (thread.open && tk.unread) markRead(8); }, true);
        if (params.ticket === tk.id) requestAnimationFrame(() => { thread.open = true; });
        return thread;
      }

      function paintFeedback() {
        if (!cachedResp || !scroller.isConnected) return;
        const isAdmin = !!cachedResp.admin;
        const tickets = cachedResp.tickets || [];
        const counts = cachedResp.counts || {
          all: tickets.length,
          open: tickets.filter(x => x.status === "open").length,
          closed: tickets.filter(x => x.status !== "open").length,
          idea: tickets.filter(x => x.category === "idea").length,
          bug: tickets.filter(x => x.category === "bug").length,
          ai: tickets.filter(x => x.category === "ai").length,
          other: tickets.filter(x => x.category === "other").length,
        };

        if (isAdmin) {
          // ADMIN VIEW: Inbox grouped & filterable by category & status (zero submit form!)
          const statusSeg = segmented(adminStatus, [
            ["open", `${t("comm_fb_open")} (${counts.open || 0})`],
            ["closed", `${t("comm_fb_closed")} (${counts.closed || 0})`],
            ["all", `${t("comm_fb_all")} (${counts.all || 0})`],
          ], v => { adminStatus = v; paintFeedback(); });

          const catStrip = h("div", { class: "fb-cats" },
            h("button", {
              type: "button", class: "fb-cat-pill" + (adminCat === "all" ? " active" : ""),
              onclick: () => { adminCat = "all"; paintFeedback(); },
            }, h("span", {}, t("comm_fb_all")), h("small", {}, String(counts.all || 0))),
            ...CATEGORIES.map(c => h("button", {
              type: "button", class: "fb-cat-pill" + (adminCat === c.id ? " active" : ""),
              onclick: () => { adminCat = c.id; paintFeedback(); },
            }, icon(c.glyph), h("span", {}, t(c.key)), h("small", {}, String(counts[c.id] || 0)))));

          const filtered = tickets
            .filter(tk => adminStatus === "all" || tk.status === adminStatus)
            .filter(tk => adminCat === "all" || tk.category === adminCat);

          const headCard = h("div", { class: "card fb-inbox-head" },
            h("div", { class: "row" },
              h("span", { class: "space-icon home-comm-icon", "data-tone": "info" }, icon("shield")),
              h("div", {},
                h("b", {}, t("comm_fb_inbox")),
                h("small", { class: "muted" }, t("comm_fb_inbox_sub")))),
            h("button", {
              type: "button", class: "comm-icon-sm", "aria-label": t("refresh"),
              onclick: loadTickets,
            }, icon("refresh")));

          const cards = filtered.length
            ? filtered.map(tk => renderTicketCard(tk, true))
            : [h("div", { class: "comm-empty-state" },
                h("span", { class: "comm-empty-ic" }, icon("check")),
                h("span", {}, t("comm_fb_empty")))];

          fill(scroller, headCard, statusSeg, catStrip, ...cards);
          return;
        }

        // REGULAR MEMBER VIEW: Clean compact submit form + own tickets
        const catRow = h("div", { class: "fb-cats" });
        const drawCatRow = () => fill(catRow, ...CATEGORIES.map(c => h("button", {
          type: "button", class: "fb-cat-pill" + (selectedCat === c.id ? " active" : ""),
          onclick: () => { selectedCat = c.id; drawCatRow(); },
        }, icon(c.glyph), h("span", {}, t(c.key)))));
        drawCatRow();

        const txt = h("textarea", {
          rows: "3", maxlength: "1200",
          placeholder: t("comm_fb_ph"),
          "aria-label": t("comm_fb_ph"),
        });
        const submitBtn = h("button", {
          class: "btn primary comm-sheet-btn",
          style: "justify-content:center",
          onclick: async () => {
            const val = txt.value.trim();
            if (val.length < 5) return toast(es ? "Mínimo 5 caracteres." : "Minimum 5 characters.", "bad");
            submitBtn.disabled = true;
            try {
              await bridge.call("feedback", {
                do: "submit", category: selectedCat, text: val,
                version: (typeof APP_VERSION !== "undefined" ? APP_VERSION : ""),
              });
              txt.value = "";
              toast(es ? "Enviado al administrador." : "Sent to administrator.", "ok");
              loadTickets();
            } catch (e) { toast(e.message || "Error", "bad"); }
            finally { submitBtn.disabled = false; }
          },
        }, icon("send"), t("comm_send"));

        const form = h("div", { class: "card comm-onboard" },
          h("div", {},
            h("b", {}, t("comm_fb_new")),
            h("small", { class: "muted", style: "display:block;margin-top:2px" }, t("comm_fb_new_sub"))),
          catRow, txt, submitBtn);

        const cards = tickets.length
          ? tickets.map(tk => renderTicketCard(tk, false))
          : [h("div", { class: "comm-empty-state" },
              h("span", { class: "comm-empty-ic" }, icon("chatDots")),
              h("span", {}, t("comm_fb_empty")))];

        fill(scroller, form, ...cards);
      }

      async function loadTickets() {
        try {
          cachedResp = await bridge.call("feedback", { do: "list" });
          paintFeedback();
        } catch (e) {
          fill(scroller, h("p", { class: "note bad" }, e.message || "Error"));
        }
      }
      loadTickets();
    }

    if (activeTab === "feedback") renderFeedbackTab();
    else renderChatShell(true);
  }

  return { mount, stopPolling };
})();

VIEWS.community = {
  tab: "home",
  title: () => t("community_title"),
  render(main, params) { window.CommunityApp.mount(main, params || {}); },
};

VIEWS.feedback = {
  tab: "settings",
  title: () => t("feedback_title"),
  render(main, params = {}) { window.CommunityApp.mount(main, { ...params, feedbackOnly: true }); },
};
