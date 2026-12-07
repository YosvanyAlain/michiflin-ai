"use strict";
window.CommunityApp = (() => {
  let pollTimer = null;
  function stopPolling() { if(pollTimer) clearInterval(pollTimer); pollTimer=null; }
  const CATEGORIES = [
    { id: "idea", glyph: "bulb", key: "comm_cat_idea" },
    { id: "bug", glyph: "bug", key: "comm_cat_bug" },
    { id: "ai", glyph: "ai", key: "comm_cat_ai" },
    { id: "other", glyph: "chatDots", key: "comm_cat_other" },
  ];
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

  function catMeta(id) { return CATEGORIES.find(c=>c.id===id)||CATEGORIES[3]; }
  function mountGroup(main) {
    stopPolling();
    const es = lang() !== "en";
    const say = (a,b) => es ? a : b;
    const shell = h("section", {class:"help-group"});
    const header = h("header", {class:"hg-header"});
    const list = h("div", {class:"hg-messages", role:"log", "aria-label":say("Mensajes", "Messages")});
    const footer = h("div", {class:"hg-footer"});
    fill(main, shell); add(shell, header, list, footer);
    let snapshot, busy = false, draft = "", last = "", sending = false, pendingNonce = "";
    const avatar = p => {
      const n = BigInt("0x" + p.avatar);
      const box = h("span", {class:"hg-avatar", "data-color":p.color, "aria-hidden":"true"});
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("viewBox", "0 0 12 8");
      for (let i=0;i<96;i++) if ((n >> BigInt(i)) & 1n) {
        const cell = document.createElementNS(svg.namespaceURI, "rect");
        cell.setAttribute("x", i%12); cell.setAttribute("y", Math.floor(i/12));
        cell.setAttribute("width", ".85"); cell.setAttribute("height", ".85");
        svg.append(cell);
      }
      box.append(svg); return box;
    };
    const button = (text, fn, cls="btn ghost small") => h("button", {type:"button",class:cls,onclick:fn}, text);
    async function action(args) {
      try { snapshot = await bridge.call("community", args); paint(true); }
      catch(e) { toast(e.message || "Error", "bad"); }
    }
    function profileEditor(join = false) {
      const me = snapshot.me || {};
      const input = field({type:"text",maxlength:"48",value:me.alias || snapshot.default_name || "", "aria-label":say("Nombre", "Name")});
      const color = h("select", {"aria-label":say("Color", "Color")}, ...(snapshot.colors || []).map(c => h("option", {value:c, selected:c===(me.color || "teal")}, c)));
      const body = h("div", {class:"card hg-profile"}, h("h3", {}, say(join ? "Únete al Grupo de Ayuda" : "Tu perfil", join ? "Join Help Group" : "Your profile")), input, color);
      let regenerate = false;
      if (!join) add(body, button(say("Cambiar avatar geométrico", "Change geometric avatar"), e => { regenerate = true; e.currentTarget.disabled = true; }));
      add(body, button(say(join ? "Unirme" : "Guardar", join ? "Join" : "Save"), async () => {
        await action({do:join ? "join" : "set_profile",alias:input.value,color:color.value,new_avatar:regenerate});
      }, "btn primary"));
      if (!join) add(body, button(say("Cancelar", "Cancel"), () => paint(true)));
      fill(footer, body);
    }
    function paint(force=false) {
      if (!shell.isConnected) return;
      store.set("help-group.joined", !!snapshot.joined);
      if (!snapshot.joined) {
        fill(header, h("h2",{}, say("Grupo de Ayuda", "Help Group")));
        fill(list, h("p", {class:"note"}, say("Un solo grupo para conversar y ayudarnos.", "One group to talk and help each other.")));
        profileEditor(true); return;
      }
      fill(header, h("div",{}, h("b",{},say("Grupo de Ayuda", "Help Group")), h("small",{},`${snapshot.members.length} ${say("miembros", "members")}`)),
        button(say("Miembros", "Members"), () => {
          fill(list,...snapshot.members.map(p => h("div", {class:"hg-member"}, avatar(p), h("b",{},p.alias)))); last="members";
        }), button(say("Mi perfil", "My profile"), () => profileEditor()),
        button(say("Salir", "Leave"), async () => { if (await confirmBox(say("Salir del grupo", "Leave group"),say("Podrás volver a unirte.", "You can join again."),say("Salir", "Leave"))) action({do:"leave"}); }));
      const fingerprint = JSON.stringify([snapshot.seq,snapshot.members,snapshot.messages]);
      if (!force && fingerprint===last) return;
      const bottom = list.scrollHeight-list.scrollTop-list.clientHeight<70;
      const scroll = list.scrollTop; last=fingerprint;
      fill(list,...snapshot.messages.map(m => h("article", {class:"hg-message"+(m.uid===snapshot.me.uid ? " is-mine" : ""),"data-id":m.id},
        avatar(m.author), h("div", {class:"hg-bubble"}, h("b",{"data-color":m.author.color},m.author.alias),h("p",{},m.text),
          h("small",{},fmtDate(m.at)), (snapshot.admin || m.uid===snapshot.me.uid) ? button(say("Borrar", "Delete"),async()=>{if(await confirmBox(t("delete"),say("¿Borrar mensaje?", "Delete message?"),t("delete"))) action({do:"delete",id:m.id});}) : null))));
      if (!snapshot.messages.length) add(list,h("p",{class:"note"},say("Todavía no hay mensajes. Saluda al grupo.", "No messages yet. Say hello to the group.")));
      if (bottom || force) list.scrollTop=list.scrollHeight; else list.scrollTop=scroll;
      if (!footer.querySelector("form")) {
        const input = h("textarea", {maxlength:"2000",rows:"2",placeholder:say("Mensaje", "Message"),"aria-label":say("Mensaje", "Message")}); input.value=draft;
        input.addEventListener("input",()=>{draft=input.value;pendingNonce="";});
        const send = button(say("Enviar", "Send"),()=>{},"btn primary");send.type="submit";
        const form = h("form",{class:"hg-compose",onsubmit:async e=>{
          e.preventDefault();if(sending || !input.value.trim())return;
          sending=true;send.disabled=true;input.disabled=true;
          pendingNonce ||= (globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`);
          try {snapshot=await bridge.call("community",{do:"send",text:input.value,nonce:pendingNonce});draft="";input.value="";pendingNonce="";paint(true);}
          catch(err){toast(err.message||"Error","bad");}
          finally{sending=false;send.disabled=false;input.disabled=false;}
        }},input,send);fill(footer,form);
      }
    }
    async function sync() {
      if(busy || !shell.isConnected || document.visibilityState==="hidden" || sending)return;
      busy=true;try{snapshot=await bridge.call("community",{do:"sync"},{quiet:true});paint();}
      catch(e){if(!snapshot)fill(list,h("p",{class:"note bad"},e.message||"Error"),button(say("Reintentar", "Retry"),sync));}
      finally{busy=false;}
    }
    sync();pollTimer=setInterval(()=>{if(!shell.isConnected)stopPolling();else sync();},12000);
  }

  function mount(main, params={}) {
    if(!params.feedbackOnly) return mountGroup(main);
    stopPolling(); const es=lang()!=="en";
    const bodyBox=h("div",{class:"comm-body"});fill(main,h("div",{class:"comm-shell"},bodyBox));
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

    renderFeedbackTab();
  }
  return {mount,stopPolling};
})();
VIEWS.community={tab:"home",title:()=>t("community_title"),render(main,params){window.CommunityApp.mount(main,params||{});}};
VIEWS.feedback={tab:"settings",title:()=>t("feedback_title"),render(main,params={}){window.CommunityApp.mount(main,{...params,feedbackOnly:true});}};
