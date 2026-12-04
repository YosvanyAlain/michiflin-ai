"use strict";

/* ==========================================================================
   Comunidad (alias-only ephemeral group chat) & Private Feedback tickets
   Lazy-loaded on first open — users who never open this view receive ZERO
   Delta Chat status updates and ZERO notifications.
   ========================================================================== */
window.CommunityApp = (() => {
  const MAX_IMG_BYTES = 62000; // slightly under server 65536 cap
  const mediaCache = new Map(); // id -> dataURL | "expired"
  let pollTimer = null;

  function stopPolling() {
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
  }

  function fmtTime(ts) {
    if (!ts) return "";
    try {
      const d = new Date(ts * 1000);
      return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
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

  function mount(main, params = {}) {
    stopPolling();
    const es = lang() !== "en";
    const shell = h("div", { class: "comm-shell" });
    let activeTab = params.tab === "feedback" ? "feedback" : "chat";
    let activeRoom = store.get("comm.room", "general");
    let stateSnap = null;
    let msgMap = new Map();
    let lastSeq = 0;
    let syncingNow = false;
    let replyTo = null;
    let editingMsg = null;
    let pendingImg = null;
    let pendingBurn = "";
    let filterText = "";
    const ignored = getIgnored();

    const bodyBox = h("div", { class: "comm-shell" });
    const topTabs = segmented(activeTab, [
      ["chat", es ? "Salas" : "Rooms"],
      ["feedback", "Feedback"],
    ], val => {
      activeTab = val;
      if (val === "chat") renderChatShell();
      else { stopPolling(); renderFeedbackTab(); }
    });
    add(shell, topTabs, bodyBox);
    fill(main, shell);

    // -----------------------------------------------------------------------
    // Profile editor sheet (first-join opt-in or rename/avatar)
    // -----------------------------------------------------------------------
    function openProfileSheet(me, colors, emojis, required = false) {
      let chosenColor = (me && me.color) || "teal";
      let chosenEmoji = (me && me.emoji) || (me && me.role === "admin" ? "🛡️" : "😺");
      const aliasInput = field({
        type: "text", maxlength: "20", value: (me && me.alias) || "",
        placeholder: es ? "Tu alias (ej. Luna_92)" : "Your alias (e.g. Luna_92)",
        "aria-label": "Alias",
      });
      const colorRow = h("div", { class: "comm-swatches" });
      const drawColors = () => fill(colorRow, ...(colors || ["teal", "blue", "violet", "rose", "amber"]).map(c =>
        h("button", {
          type: "button", class: "comm-swatch" + (c === chosenColor ? " active" : ""),
          "data-color": c, "aria-label": c,
          onclick: () => { chosenColor = c; drawColors(); },
        })));
      const emojiRow = h("div", { class: "comm-emoji-grid" });
      const drawEmojis = () => fill(emojiRow, ...(emojis || ["😺", "🦊", "🦉", "🌟", "🚀", "💬"]).map(em =>
        h("button", {
          type: "button", class: "comm-emoji-pick" + (em === chosenEmoji ? " active" : ""),
          onclick: () => { chosenEmoji = em; drawEmojis(); },
        }, em)));
      drawColors(); drawEmojis();
      const saveBtn = h("button", {
        class: "btn primary wide", onclick: async () => {
          const val = aliasInput.value.trim();
          if (val.length < 3) return toast(es ? "Mínimo 3 caracteres." : "Minimum 3 characters.", "bad");
          saveBtn.disabled = true;
          try {
            const res = await bridge.call("community", { do: "set_profile", alias: val, color: chosenColor, emoji: chosenEmoji });
            if (stateSnap && res.profile) stateSnap.me = res.profile;
            toast(es ? "Perfil privado guardado." : "Private profile saved.", "ok");
            closeSheet();
            renderChatShell(true);
          } catch (err) {
            toast(err.message || (es ? "No se pudo guardar." : "Could not save."), "bad");
          } finally { saveBtn.disabled = false; }
        }
      }, es ? "Guardar alias privado" : "Save private alias");
      const content = h("div", { class: "comm-onboard" },
        h("p", { class: "muted small" }, es
          ? "Tu correo electrónico y clave nunca son visibles. Los demás solo verán este alias."
          : "Your email address and key are never visible. Others will only see this alias."),
        h("label", {}, h("small", { class: "muted" }, "Alias (3–20)"), aliasInput),
        h("div", {}, h("small", { class: "muted" }, es ? "Color" : "Color"), colorRow),
        h("div", {}, h("small", { class: "muted" }, "Avatar"), emojiRow),
        saveBtn);
      openSheet(required ? (es ? "Elige tu alias" : "Pick your alias") : (es ? "Mi perfil en Comunidad" : "My Community profile"), content);
    }

    // -----------------------------------------------------------------------
    // Poll builder sheet
    // -----------------------------------------------------------------------
    function openPollSheet() {
      const qIn = field({ type: "text", maxlength: "160", placeholder: es ? "Pregunta de la encuesta…" : "Poll question…" });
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
      openSheet(es ? "Nueva encuesta rápida" : "New quick poll", h("div", { class: "comm-onboard" }, qIn, ...opts, sendBtn));
    }

    // -----------------------------------------------------------------------
    // Admin / Mod panel sheet
    // -----------------------------------------------------------------------
    async function openModSheet(roomMeta) {
      const box = h("div", { class: "comm-onboard" }, h("p", { class: "muted small" }, t("loading")));
      openSheet(es ? "🛡️ Moderación de sala" : "🛡️ Room moderation", box);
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
        const lockBtn = h("button", { class: "btn ghost small", onclick: async () => {
          await bridge.call("community", { do: "room_config", room: activeRoom, locked: !roomMeta.locked });
          toast(t("done"), "ok"); closeSheet(); syncRoom(true);
        } }, roomMeta.locked ? (es ? "🔓 Desbloquear sala" : "🔓 Unlock room") : (es ? "🔒 Solo lectura" : "🔒 Lock room"));
        const linkBtn = h("button", { class: "btn ghost small", onclick: async () => {
          await bridge.call("community", { do: "room_config", room: activeRoom, block_links: !roomMeta.block_links });
          toast(t("done"), "ok"); closeSheet(); syncRoom(true);
        } }, roomMeta.block_links ? (es ? "🔗 Permitir enlaces" : "🔗 Allow links") : (es ? "🚫 Bloquear enlaces" : "🚫 Block links"));

        const repNodes = (q.reports || []).length
          ? q.reports.map(r => h("div", { class: "card" },
            h("b", {}, `@${r.target_alias} · #${r.room}`),
            h("p", { class: "small" }, `"${r.snippet}"`),
            h("small", { class: "muted" }, `${es ? "Por" : "By"} @${r.by_alias}: ${r.reason}`),
            h("div", { class: "row wrap tight" },
              h("button", { class: "btn ghost small", onclick: async () => {
                await bridge.call("community", { do: "delete", room: r.room, id: r.msg_id }).catch(() => {});
                await bridge.call("community", { do: "resolve_report", id: r.id });
                toast(t("done"), "ok"); openModSheet(roomMeta);
              } }, es ? "Borrar msg" : "Delete msg"),
              h("button", { class: "btn ghost small", onclick: async () => {
                await bridge.call("community", { do: "mute", uid: r.target_uid, duration: "24h" });
                await bridge.call("community", { do: "resolve_report", id: r.id });
                toast("Mute 24h", "ok"); openModSheet(roomMeta);
              } }, "Mute 24h"),
              h("button", { class: "btn ghost small", onclick: async () => {
                await bridge.call("community", { do: "resolve_report", id: r.id });
                openModSheet(roomMeta);
              } }, es ? "Descartar" : "Dismiss"))))
          : [h("p", { class: "muted small" }, es ? "Sin reportes pendientes." : "No open reports.")];

        const banNodes = (q.bans || []).map(b => h("div", { class: "row" },
          h("span", { class: "grow small" }, `@${b.alias} (${b.uid})`),
          h("button", { class: "btn ghost small", onclick: async () => {
            await bridge.call("community", { do: "unban", uid: b.uid });
            toast(t("done"), "ok"); openModSheet(roomMeta);
          } }, es ? "Desbanear" : "Unban")));

        const modNodes = isAdmin ? (q.mods || []).map(md => h("div", { class: "row" },
          h("span", { class: "grow small" }, `⭐ @${md.alias}`),
          h("button", { class: "btn ghost small", onclick: async () => {
            await bridge.call("community", { do: "set_mod", uid: md.uid, enabled: false });
            toast(t("done"), "ok"); openModSheet(roomMeta);
          } }, es ? "Quitar mod" : "Remove mod"))) : [];

        const auditNodes = (q.audit || []).slice(0, 12).map(a =>
          h("div", { class: "small muted" }, `${fmtDate(a.at)} · @${a.by} · ${a.action}: ${a.detail}`));

        fill(box,
          h("div", { class: "card" },
            h("b", {}, `#${roomMeta.name}`),
            h("div", { class: "setting" }, h("span", { class: "grow" }, es ? "Auto-eliminación sala" : "Room retention"), ttlSel),
            h("div", { class: "setting" }, h("span", { class: "grow" }, es ? "Modo lento" : "Slow mode"), slowSel),
            h("div", { class: "row wrap tight" }, lockBtn, linkBtn)),
          h("h4", {}, es ? `Reportes abiertos (${(q.reports || []).length})` : `Open reports (${(q.reports || []).length})`),
          ...repNodes,
          banNodes.length ? h("h4", {}, es ? "Usuarios baneados" : "Banned users") : null,
          ...banNodes,
          modNodes.length ? h("h4", {}, es ? "Moderadores" : "Moderators") : null,
          ...modNodes,
          auditNodes.length ? h("details", { class: "card" }, h("summary", {}, es ? "Registro de auditoría" : "Audit log"), ...auditNodes) : null);
      } catch (err) {
        fill(box, h("p", { class: "note bad" }, err.message || "Error"));
      }
    }

    // -----------------------------------------------------------------------
    // User/message context sheet (reactions, reply, edit, delete, report, mod)
    // -----------------------------------------------------------------------
    function openMsgMenu(m) {
      const me = (stateSnap && stateSnap.me) || {};
      const staff = me.role === "admin" || me.role === "mod";
      const rxList = (stateSnap && stateSnap.reactions) || ["👍", "❤️", "😂", "🔥", "👀"];
      const items = [
        h("div", { class: "row wrap tight" }, ...rxList.map(em => h("button", {
          class: "btn ghost small", onclick: async () => {
            closeSheet();
            try {
              const r = await bridge.call("community", { do: "react", room: activeRoom, id: m.id, emoji: em });
              if (r.message) { msgMap.set(m.id, r.message); paintFeed(); }
            } catch (e) { toast(e.message || "Error", "bad"); }
          }
        }, em))),
        h("button", { class: "list-row", onclick: () => {
          closeSheet(); replyTo = { id: m.id, alias: m.alias, snippet: (m.text || "🖼️/📊").slice(0, 70) }; editingMsg = null; paintComposeBars();
        } }, icon("next"), h("span", { class: "grow" }, es ? "Responder" : "Reply")),
      ];
      if (m.me && (Date.now() / 1000 - m.at) <= 295) {
        items.push(h("button", { class: "list-row", onclick: () => {
          closeSheet(); editingMsg = m; replyTo = null; composerInput.value = m.text || ""; composerInput.focus(); paintComposeBars();
        } }, icon("code"), h("span", { class: "grow" }, es ? "Editar (≤ 5 min)" : "Edit (≤ 5 min)")));
      }
      if (m.me || staff) {
        items.push(h("button", { class: "list-row", onclick: async () => {
          closeSheet();
          if (await confirmBox(t("delete"), es ? "¿Eliminar este mensaje para todos?" : "Delete this message for everyone?", t("delete"))) {
            try { await bridge.call("community", { do: "delete", room: activeRoom, id: m.id }); syncRoom(false); }
            catch (e) { toast(e.message || "Error", "bad"); }
          }
        } }, icon("trash"), h("span", { class: "grow" }, es ? "Eliminar para todos" : "Delete for everyone")));
      }
      if (!m.me) {
        items.push(h("button", { class: "list-row", onclick: () => {
          closeSheet();
          if (ignored.has(m.uid)) ignored.delete(m.uid); else ignored.add(m.uid);
          saveIgnored(ignored); paintFeed();
          toast(ignored.has(m.uid) ? (es ? `@${m.alias} ignorado localmente` : `Ignored @${m.alias} locally`) : (es ? `Ya ves a @${m.alias}` : `Unignored @${m.alias}`), "ok");
        } }, icon("shield"), h("span", { class: "grow" }, ignored.has(m.uid) ? (es ? `Dejar de ignorar @${m.alias}` : `Unignore @${m.alias}`) : (es ? `Ignorar a @${m.alias}` : `Ignore @${m.alias}`))));
        items.push(h("button", { class: "list-row", onclick: async () => {
          closeSheet();
          try { await bridge.call("community", { do: "report", room: activeRoom, id: m.id, reason: es ? "Reportado por usuario" : "Reported by user" }); toast(es ? "Reporte enviado a moderación." : "Report sent to moderation.", "ok"); }
          catch (e) { toast(e.message || "Error", "bad"); }
        } }, icon("alert"), h("span", { class: "grow" }, es ? "Reportar mensaje" : "Report message")));
      }
      if (staff) {
        items.push(h("button", { class: "list-row", onclick: async () => {
          closeSheet();
          await bridge.call("community", { do: "pin", room: activeRoom, id: m.id });
          toast(es ? "Mensaje fijado." : "Pinned.", "ok"); syncRoom(true);
        } }, icon("bolt"), h("span", { class: "grow" }, es ? "📌 Fijar en la sala" : "📌 Pin in room")));
        if (!m.me && m.role !== "admin") {
          items.push(h("button", { class: "list-row", onclick: async () => {
            closeSheet();
            await bridge.call("community", { do: "mute", uid: m.uid, duration: "1h" });
            toast(`@${m.alias} silenciado 1 h`, "ok");
          } }, icon("clock"), h("span", { class: "grow" }, es ? `Silenciar @${m.alias} (1 h)` : `Mute @${m.alias} (1h)`)));
          items.push(h("button", { class: "list-row", onclick: async () => {
            closeSheet();
            await bridge.call("community", { do: "purge_user", room: activeRoom, uid: m.uid, count: 15 });
            toast(es ? "Mensajes purgados." : "Messages purged.", "ok"); syncRoom(false);
          } }, icon("trash"), h("span", { class: "grow" }, es ? `Purgar últimos 15 de @${m.alias}` : `Purge last 15 from @${m.alias}`)));
          items.push(h("button", { class: "list-row", onclick: async () => {
            closeSheet();
            await bridge.call("community", { do: "shadow_mute", uid: m.uid, enabled: true });
            toast(`Shadow-mute -> @${m.alias}`, "ok");
          } }, icon("shield"), h("span", { class: "grow" }, `Shadow-mute @${m.alias}`)));
          if (me.role === "admin") {
            const isMod = m.role === "mod";
            items.push(h("button", { class: "list-row", onclick: async () => {
              closeSheet();
              await bridge.call("community", { do: "set_mod", uid: m.uid, enabled: !isMod });
              toast(t("done"), "ok"); syncRoom(true);
            } }, icon("users"), h("span", { class: "grow" }, isMod ? (es ? `Quitar ⭐ Mod` : `Remove ⭐ Mod`) : (es ? `Nombrar ⭐ Mod` : `Promote to ⭐ Mod`))));
          }
          items.push(h("button", { class: "list-row", onclick: async () => {
            closeSheet();
            if (await confirmBox("Ban", es ? `¿Expulsar a @${m.alias} de la comunidad?` : `Ban @${m.alias} from community?`, "Ban")) {
              await bridge.call("community", { do: "ban", uid: m.uid, reason: "Moderación" });
              toast(`@${m.alias} baneado`, "ok"); syncRoom(true);
            }
          } }, icon("alert"), h("span", { class: "grow" }, es ? `🚫 Banear @${m.alias}` : `🚫 Ban @${m.alias}`)));
        }
      }
      openSheet(`@${m.alias}`, h("div", { class: "card list" }, ...items));
    }

    // -----------------------------------------------------------------------
    // Chat DOM refs & renderers
    // -----------------------------------------------------------------------
    let roomsBar, metaBar, pinBar, feedEl, replyBar, imgBar, composerBox, composerInput, sendBtn, statusLine, searchInput;

    function paintComposeBars() {
      if (!replyBar || !imgBar) return;
      if (editingMsg) {
        replyBar.hidden = false;
        fill(replyBar, h("span", {}, (es ? "Editando: " : "Editing: ") + (editingMsg.text || "").slice(0, 60)),
          h("button", { type: "button", class: "comm-msg-act", onclick: () => { editingMsg = null; composerInput.value = ""; paintComposeBars(); } }, "✕"));
      } else if (replyTo) {
        replyBar.hidden = false;
        fill(replyBar, h("span", {}, `↩ @${replyTo.alias}: ${replyTo.snippet}`),
          h("button", { type: "button", class: "comm-msg-act", onclick: () => { replyTo = null; paintComposeBars(); } }, "✕"));
      } else {
        replyBar.hidden = true; replyBar.replaceChildren();
      }
      if (pendingImg) {
        imgBar.hidden = false;
        fill(imgBar, h("img", { src: pendingImg.dataUrl, alt: "" }),
          h("span", {}, `${Math.round(pendingImg.bytes / 1024)} KB · ${es ? "temporal 4 h" : "temp 4h"}`),
          h("button", { type: "button", class: "comm-msg-act", onclick: () => { pendingImg = null; paintComposeBars(); } }, "✕"));
      } else {
        imgBar.hidden = true; imgBar.replaceChildren();
      }
    }

    async function loadMediaInto(box, media) {
      if (media.expired) {
        fill(box, h("span", { class: "comm-media-expired" }, es ? "🖼️ Imagen temporal expirada" : "🖼️ Temporary image expired"));
        return;
      }
      const cached = mediaCache.get(media.id);
      if (cached === "expired") {
        fill(box, h("span", { class: "comm-media-expired" }, es ? "🖼️ Imagen temporal expirada" : "🖼️ Temporary image expired"));
        return;
      }
      if (cached) {
        fill(box, h("img", { class: "comm-media-img", src: cached, alt: "", onclick: () =>
          openSheet(es ? "Imagen temporal (4 h)" : "Temporary image (4h)", h("img", { src: cached, style: "width:100%;border-radius:12px" })) }));
        return;
      }
      const btn = h("button", { class: "btn ghost small", onclick: async () => {
        btn.disabled = true; btn.textContent = es ? "Cargando…" : "Loading…";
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
        } catch (_) { btn.disabled = false; btn.textContent = es ? "Reintentar imagen" : "Retry image"; }
      } }, `🖼️ ${es ? "Ver imagen" : "View image"} (${Math.max(1, Math.round(media.size / 1024))} KB)`);
      fill(box, btn);
    }

    function paintFeed(scrollBottom = false) {
      if (!feedEl) return;
      const list = [...msgMap.values()]
        .filter(m => !ignored.has(m.uid))
        .filter(m => !filterText || (m.text + " " + m.alias).toLocaleLowerCase().includes(filterText))
        .sort((a, b) => a.at - b.at || a.seq - b.seq);
      if (!list.length) {
        fill(feedEl, h("p", { class: "empty small" }, filterText
          ? (es ? "Sin mensajes que coincidan." : "No matching messages.")
          : (es ? "Aún no hay mensajes en esta sala. ¡Rompe el hielo!" : "No messages here yet. Start the conversation!")));
        return;
      }
      const nodes = list.map(m => {
        const cls = "comm-msg" + (m.me ? " is-me" : "") + (m.deleted ? " is-deleted" : "");
        if (m.deleted) {
          return h("div", { class: cls }, h("div", { class: "comm-bubble" }, es ? "🗑️ Mensaje eliminado" : "🗑️ Message deleted"));
        }
        const badge = m.role === "admin" ? h("span", { class: "comm-role is-admin" }, "🛡️ Admin")
          : m.role === "mod" ? h("span", { class: "comm-role is-mod" }, "⭐ Mod") : null;
        const header = h("div", { class: "comm-author" },
          h("span", { class: "comm-avatar", "data-color": m.color || "teal" }, m.emoji || "💬"),
          h("b", {}, m.alias), badge);
        const quote = m.reply ? h("div", { class: "comm-quote" }, `↩ @${m.reply.alias}: ${m.reply.snippet}`) : null;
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
            h("div", { class: "comm-poll-q" }, `📊 ${m.poll.q}`),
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
                h("span", {}, opt.label), h("span", { class: "muted small" }, `${pct}% (${opt.n})`));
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
          m.burn ? h("span", { class: "comm-burn-tag" }, `⏱ ${m.burn}`) : null,
          m.edited ? h("span", {}, es ? "editado" : "edited") : null,
          h("span", {}, fmtTime(m.at)));
        const actions = h("div", { class: "comm-msg-actions" },
          h("button", { class: "comm-msg-act", onclick: () => openMsgMenu(m) }, "⋯ " + (es ? "Opciones" : "More")));
        return h("div", { class: cls, "data-msg-id": m.id },
          h("div", { class: "comm-bubble" }, header, quote, textNode, mediaNode, pollNode, rxRow, foot),
          actions);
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
        const incoming = Array.isArray(res.messages) ? res.messages : [];
        incoming.forEach(m => msgMap.set(m.id, m));
        // Paint room pills
        const rooms = res.rooms || [];
        const currentMeta = rooms.find(r => r.id === activeRoom) || rooms[0];
        fill(roomsBar, ...rooms.map(r => h("button", {
          type: "button", class: "comm-room-pill" + (r.id === activeRoom ? " active" : ""),
          onclick: () => {
            if (r.id === activeRoom) return;
            activeRoom = r.id; store.set("comm.room", activeRoom);
            replyTo = null; editingMsg = null; paintComposeBars();
            syncRoom(true);
          }
        }, (r.admin_only ? "📢 " : "# ") + r.name, h("small", {}, String(r.count || 0)))));
        // Meta bar
        const me = res.me || {};
        const staff = me.role === "admin" || me.role === "mod";
        const flags = [];
        if (currentMeta) {
          flags.push(`⏳ ${currentMeta.ttl_hours}h`);
          if (currentMeta.slow_mode) flags.push(`🐢 ${currentMeta.slow_mode}s`);
          if (currentMeta.locked) flags.push("🔒");
          if (currentMeta.block_links) flags.push(es ? "sin enlaces" : "no links");
        }
        fill(metaBar,
          h("span", {}, `${res.member_count || 0} ${es ? "miembros" : "members"} · ${flags.join(" · ")}`),
          h("div", { class: "row tight" },
            staff && currentMeta ? h("button", { class: "btn ghost small", onclick: () => openModSheet(currentMeta) },
              `🛡️ ${es ? "Mod" : "Mod"}` + (res.open_reports ? ` (${res.open_reports})` : "")) : null,
            h("button", { class: "btn ghost small", onclick: () => openProfileSheet(me, res.colors, res.emojis, false) },
              me.alias ? `${me.emoji || "💬"} @${me.alias}` : (es ? "Elegir alias" : "Pick alias")),
            h("button", { class: "icon-btn", "aria-label": t("refresh"), onclick: () => syncRoom(false) }, icon("refresh"))));
        // Pinned message
        const pins = res.pinned || [];
        if (pins.length) {
          pinBar.hidden = false;
          fill(pinBar, h("b", {}, "📌"), h("span", {}, `@${pins[0].alias}: ${pins[0].snippet}`));
        } else { pinBar.hidden = true; }
        // Status & composer gating
        const readOnly = res.banned || (currentMeta && currentMeta.admin_only && me.role !== "admin")
          || (currentMeta && currentMeta.locked && !staff);
        if (res.banned) {
          composerBox.hidden = true;
          statusLine.textContent = es ? "Tu acceso a la comunidad está suspendido." : "Your community access is suspended.";
        } else if (!me.alias) {
          composerBox.hidden = true;
          fill(statusLine, h("button", { class: "btn primary wide", onclick: () => openProfileSheet(me, res.colors, res.emojis, true) },
            icon("users"), " ", es ? "Elegir alias privado para escribir" : "Pick a private alias to chat"));
        } else if (readOnly) {
          composerBox.hidden = true;
          statusLine.textContent = currentMeta && currentMeta.admin_only
            ? (es ? "📢 Solo el administrador publica en Anuncios." : "📢 Only the admin can post in Announcements.")
            : (es ? "🔒 Sala en modo solo lectura." : "🔒 Room is in read-only mode.");
        } else {
          composerBox.hidden = false;
          statusLine.textContent = "";
        }
        paintFeed(full || (wasAtBottom && incoming.length > 0));
      } catch (err) {
        if (full && statusLine) statusLine.textContent = err.message || (es ? "No se pudo sincronizar." : "Could not sync.");
      } finally { syncingNow = false; }
    }

    function renderChatShell(forceFull = true) {
      stopPolling();
      roomsBar = h("div", { class: "comm-rooms" });
      metaBar = h("div", { class: "comm-meta-bar" });
      pinBar = h("div", { class: "comm-pin-banner", hidden: true });
      searchInput = field({ type: "search", placeholder: es ? "Filtrar mensajes cargados…" : "Filter loaded messages…", "aria-label": es ? "Filtrar" : "Filter" });
      searchInput.addEventListener("input", () => { filterText = searchInput.value.trim().toLocaleLowerCase(); paintFeed(); });
      feedEl = h("div", { class: "comm-feed" }, h("p", { class: "empty small" }, t("loading")));
      statusLine = h("div", { class: "muted small", role: "status" });
      replyBar = h("div", { class: "comm-reply-bar", hidden: true });
      imgBar = h("div", { class: "comm-img-preview", hidden: true });
      composerInput = h("textarea", {
        maxlength: "800", rows: "1",
        placeholder: es ? "Escribe un mensaje… (@alias para mencionar)" : "Write a message… (@alias to mention)",
        "aria-label": es ? "Mensaje" : "Message",
      });
      const imgFile = h("input", { type: "file", accept: "image/*", hidden: true });
      imgFile.addEventListener("change", async () => {
        const f = imgFile.files && imgFile.files[0]; imgFile.value = "";
        if (!f) return;
        try {
          pendingImg = await compressImage(f);
          paintComposeBars();
        } catch (_) {
          toast(es ? "No se pudo comprimir la imagen por debajo de 64 KB." : "Could not compress image under 64 KB.", "bad");
        }
      });
      const burnSel = select(pendingBurn, [
        ["", es ? "⏱ Auto: sala" : "⏱ Auto: room"],
        ["15m", "⏱ 15 min"],
        ["1h", "⏱ 1 h"],
        ["24h", "⏱ 24 h"],
      ], v => { pendingBurn = v; });
      burnSel.setAttribute("aria-label", es ? "Auto-eliminación" : "Auto-delete");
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
            const r = await bridge.call("community", payload);
            if (r.message) { msgMap.set(r.message.id, r.message); lastSeq = Math.max(lastSeq, r.seq || 0); }
            replyTo = null; pendingImg = null;
          }
          composerInput.value = "";
          paintComposeBars();
          paintFeed(true);
        } catch (err) {
          toast(err.message || "Error", "bad");
        } finally { sendBtn.disabled = false; }
      };
      composerInput.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); doSend(); }
      });
      sendBtn = h("button", { class: "btn primary small", onclick: doSend }, es ? "Enviar" : "Send");
      composerBox = h("div", { class: "card comm-composer", hidden: true },
        replyBar, imgBar,
        h("div", { class: "comm-compose-row" }, composerInput, sendBtn),
        h("div", { class: "comm-compose-tools" },
          h("button", { type: "button", class: "btn ghost small", onclick: () => imgFile.click() }, "🖼️ " + (es ? "Foto (4h)" : "Photo (4h)")),
          h("button", { type: "button", class: "btn ghost small", onclick: openPollSheet }, "📊 " + (es ? "Encuesta" : "Poll")),
          burnSel, imgFile));
      const privacyNote = h("p", { class: "muted small" }, es
        ? "🔒 Cero correos visibles · Pull-only: sin notificaciones si no entras · Fotos temporales fuera del backup."
        : "🔒 Zero emails visible · Pull-only: no notifications unless opened · Temp photos excluded from backups.");
      fill(bodyBox, roomsBar, metaBar, pinBar, searchInput, feedEl, statusLine, composerBox, privacyNote);
      syncRoom(forceFull);
      pollTimer = setInterval(() => {
        if (bodyBox.isConnected && activeTab === "chat" && document.visibilityState !== "hidden") syncRoom(false);
        else if (!bodyBox.isConnected) stopPolling();
      }, 12000);
    }

    // -----------------------------------------------------------------------
    // Private Feedback ticket tab
    // -----------------------------------------------------------------------
    async function renderFeedbackTab() {
      const catSel = select("idea", [
        ["idea", es ? "💡 Sugerencia" : "💡 Suggestion"],
        ["bug", es ? "🐞 Error / fallo" : "🐞 Bug report"],
        ["ai", es ? "🤖 Problema con IA" : "🤖 AI issue"],
        ["other", es ? "💬 Otro" : "💬 Other"],
      ], () => {});
      const txt = h("textarea", {
        rows: "3", maxlength: "1200",
        placeholder: es ? "Cuéntanos tu idea, fallo o comentario. Tu correo nunca se expone." : "Share your idea, bug or note. Your email is never exposed.",
      });
      const listBox = h("div", { class: "comm-shell" }, h("p", { class: "muted small" }, t("loading")));
      const submitBtn = h("button", {
        class: "btn primary", onclick: async () => {
          const val = txt.value.trim();
          if (val.length < 5) return toast(es ? "Escribe al menos 5 caracteres." : "Write at least 5 characters.", "bad");
          submitBtn.disabled = true;
          try {
            await bridge.call("feedback", { do: "submit", category: catSel.value, text: val, version: (typeof APP_VERSION !== "undefined" ? APP_VERSION : "") });
            txt.value = "";
            toast(es ? "Feedback enviado al administrador." : "Feedback sent to administrator.", "ok");
            loadTickets();
          } catch (e) { toast(e.message || "Error", "bad"); }
          finally { submitBtn.disabled = false; }
        }
      }, es ? "Enviar ticket privado" : "Send private ticket");
      const form = h("div", { class: "card comm-onboard" },
        h("b", {}, es ? "Feedback directo al administrador" : "Direct feedback to administrator"),
        h("p", { class: "muted small" }, es
          ? "Comunicación privada por número de ticket (#FB-NNN) y alias. Recibirás aquí las respuestas."
          : "Private ticket channel (#FB-NNN) using aliases only. Replies appear right here."),
        catSel, txt, submitBtn);
      fill(bodyBox, form, listBox);

      async function loadTickets() {
        try {
          const r = await bridge.call("feedback", { do: "list" });
          const tickets = r.tickets || [];
          if (!tickets.length) {
            fill(listBox, h("p", { class: "empty small" }, es ? "Aún no hay tickets." : "No tickets yet."));
            return;
          }
          const catIcon = { bug: "🐞", idea: "💡", ai: "🤖", other: "💬" };
          fill(listBox, ...tickets.map(tk => {
            const replyInput = field({ type: "text", maxlength: "1000", placeholder: es ? "Responder ticket…" : "Reply to ticket…" });
            const replyBtn = h("button", { class: "btn ghost small", onclick: async () => {
              const v = replyInput.value.trim();
              if (!v) return;
              replyBtn.disabled = true;
              try {
                await bridge.call("feedback", { do: "reply", id: tk.id, text: v });
                loadTickets();
              } catch (e) { toast(e.message || "Error", "bad"); }
              finally { replyBtn.disabled = false; }
            } }, es ? "Responder" : "Reply");
            const statusBtn = (r.admin || tk.mine) ? h("button", { class: "btn ghost small", onclick: async () => {
              await bridge.call("feedback", { do: tk.status === "open" ? "close" : "reopen", id: tk.id });
              loadTickets();
            } }, tk.status === "open" ? (es ? "Cerrar" : "Close") : (es ? "Reabrir" : "Reopen")) : null;
            return h("article", { class: "card fb-card" },
              h("div", { class: "fb-head" },
                h("span", { class: "chip subtle" }, tk.id),
                h("span", {}, `${catIcon[tk.category] || "💬"} @${tk.alias}`),
                tk.version ? h("small", { class: "muted" }, `v${tk.version}`) : null,
                h("span", { class: "chip" + (tk.status === "open" ? " ok" : " subtle") },
                  tk.status === "open" ? (es ? "Abierto" : "Open") : (es ? "Cerrado" : "Closed")),
                h("small", { class: "muted" }, fmtDate(tk.at))),
              h("p", { class: "comm-text" }, tk.text),
              ...(tk.replies || []).map(rp => h("div", { class: "fb-reply" + (rp.by === "admin" ? " is-admin" : "") },
                h("b", {}, rp.by === "admin" ? "🛡️ Admin" : `@${rp.alias}`), " · ",
                h("small", { class: "muted" }, fmtDate(rp.at)),
                h("p", { class: "comm-text" }, rp.text))),
              tk.can_reply ? h("div", { class: "row wrap tight" }, h("div", { style: "flex:1 1 180px;min-width:0" }, replyInput), replyBtn, statusBtn) : (r.admin ? statusBtn : null));
          }));
        } catch (e) {
          fill(listBox, h("p", { class: "note bad" }, e.message || "Error"));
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
  tab: "apps",
  title: () => t("community_title"),
  render(main, params) { window.CommunityApp.mount(main, params || {}); },
};
