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
    const es=lang()!=="en", say=(a,b)=>es?a:b;
    const shell=h("section",{class:"help-group hg-pro"});
    const header=h("header",{class:"hg-header"});
    const tools=h("div",{class:"hg-tools",hidden:true});
    const pinned=h("div",{class:"hg-pinned",hidden:true});
    const list=h("div",{class:"hg-messages",role:"log","aria-label":say("Mensajes","Messages")});
    const jump=h("button",{class:"hg-jump",hidden:true,onclick:()=>{list.scrollTo({top:list.scrollHeight,behavior:"smooth"});jump.hidden=true;}},icon("down"),say("Mensajes nuevos","New messages"));
    const footer=h("footer",{class:"hg-footer"});
    fill(main,shell);add(shell,header,tools,pinned,list,jump,footer);
    let snap,busy=false,sending=false,last="",query="",reply=null,editing=null,modal=false,requestVersion=0;
    const draftKey="help-group.draft", stored=store.get(draftKey,"");
    let draft=typeof stored==="string"?stored.slice(0,2000):"",nonce="",composer,input,send,context,counter;
    const btn=(label,glyph,fn,cls="hg-icon")=>h("button",{type:"button",class:cls,"aria-label":label,title:label,onclick:fn},glyph?icon(glyph):null,cls.includes("hg-text")?h("span",{},label):null);
    function avatar(p,large=false){
      const value=/^[0-9a-f]{24}$/.test(p.avatar||"")?p.avatar:"1234567890abcdef12345678";
      const n=BigInt("0x"+value), box=h("span",{class:"hg-avatar"+(large?" hg-avatar-lg":""),"data-color":p.color||"teal","aria-hidden":"true"});
      const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");svg.setAttribute("viewBox","0 0 12 8");
      for(let i=0;i<96;i++)if((n>>BigInt(i))&1n){const r=document.createElementNS(svg.namespaceURI,"rect");r.setAttribute("x",i%12);r.setAttribute("y",Math.floor(i/12));r.setAttribute("width",".85");r.setAttribute("height",".85");r.setAttribute("rx",".18");svg.append(r);}
      box.append(svg);return box;
    }
    function sheet(title,body){openSheet(title,body,()=>{modal=false;});modal=true;}
    async function act(args){
      const version=++requestVersion;
      try{const data=await bridge.call("community",args);if(!shell.isConnected)return false;if(version===requestVersion){snap=data;paint(true);}return true;}
      catch(e){toast(e.message||say("No se pudo guardar. Inténtalo de nuevo.","Could not save. Try again."),"bad");return false;}
    }
    function profileEditor(join=false){
      const me=snap.me||{},name=field({type:"text",maxlength:"48",value:me.alias||snap.default_name||"","aria-label":say("Nombre","Name")});
      const color=h("select",{"aria-label":say("Color","Color")},...(snap.colors||[]).map(c=>h("option",{value:c,selected:c===(me.color||"teal")},c)));
      let regenerate=false;
      const preview=avatar({...me,color:color.value},true);
      color.addEventListener("change",()=>preview.dataset.color=color.value);
      const body=h("div",{class:"hg-profile"},h("div",{class:"hg-profile-preview"},preview,h("div",{},h("b",{},say("Tu identidad en el grupo","Your group identity")),h("p",{class:"muted small"},say("Un nombre cercano y un avatar solo tuyo.","A familiar name and an avatar of your own.")))),h("label",{},say("Nombre","Name"),name),h("label",{},say("Color de perfil","Profile color"),color));
      if(!join)add(body,btn(say("Cambiar avatar geométrico","Change geometric avatar"),"refresh",e=>{regenerate=true;e.currentTarget.disabled=true;e.currentTarget.classList.add("selected");},"btn ghost hg-text"));
      const save=btn(say(join?"Unirme":"Guardar",join?"Join":"Save"),"check",async()=>{
        if(!name.value.trim()){name.focus();return;}
        save.disabled=true;
        const ok=await act({do:join?"join":"set_profile",alias:name.value,color:color.value,new_avatar:regenerate});
        save.disabled=false;if(ok){if(!join){modal=false;closeSheet();}toast(say("Perfil guardado","Profile saved"),"ok");}
      },"btn primary hg-text");add(body,save);
      if(join)fill(footer,body);else sheet(say("Mi perfil","My profile"),body);
    }
    function members(){
      const body=h("div",{class:"hg-member-list"});
      const search=field({type:"search",placeholder:say("Buscar miembro","Find a member"),"aria-label":say("Buscar miembro","Find a member")});
      const rows=h("div",{});const draw=()=>fill(rows,...snap.members.filter(p=>p.alias.toLocaleLowerCase().includes(search.value.toLocaleLowerCase())).map(p=>h("div",{class:"hg-member"},avatar(p),h("div",{},h("b",{},p.alias),h("small",{class:"muted"},p.uid===snap.me.uid?say("Tú","You"):say("Miembro del grupo","Group member"))))));
      search.addEventListener("input",draw);add(body,search,rows);draw();sheet(say("Miembros","Members")+` · ${snap.members.length}`,body);
    }
    function groupMenu(){
      const body=h("div",{class:"hg-menu"},btn(say("Mi perfil","My profile"),"user",()=>profileEditor(),"btn ghost hg-text"),btn(say("Actualizar conversación","Refresh conversation"),"refresh",()=>{closeSheet();modal=false;sync();},"btn ghost hg-text"),btn(say("Salir del grupo","Leave group"),"close",async()=>{
        closeSheet();modal=false;
        if(await confirmBox(say("Salir del grupo","Leave group"),say("Podrás volver a unirte cuando quieras.","You can join again whenever you want."),say("Salir","Leave")))await act({do:"leave"});
      },"btn ghost hg-text hg-danger"));sheet(say("Opciones del grupo","Group options"),body);
    }
    function focusMessage(id){
      const target=Array.from(list.querySelectorAll("[data-id]")).find(el=>el.dataset.id===id);
      if(target){target.scrollIntoView({block:"center",behavior:"smooth"});target.classList.add("hg-highlight");setTimeout(()=>target.classList.remove("hg-highlight"),1800);}
    }
    function messageMenu(m){
      const own=m.uid===snap.me.uid;
      const body=h("div",{class:"hg-menu"},h("p",{class:"hg-menu-preview"},m.text.slice(0,180)),btn(say("Responder","Reply"),"reply",()=>{reply=m;editing=null;closeSheet();modal=false;renderContext();input.focus();},"btn ghost hg-text"),btn(say("Copiar texto","Copy text"),"copy",()=>{copyText(m.text);closeSheet();modal=false;},"btn ghost hg-text"));
      if(own&&(snap.server_time||Date.now()/1000)-m.at<=900)add(body,btn(say("Editar mensaje","Edit message"),"edit",()=>{editing=m;reply=null;input.value=m.text;closeSheet();modal=false;renderContext();input.focus();},"btn ghost hg-text"));
      if(snap.admin)add(body,btn(say(snap.pinned===m.id?"Desfijar mensaje":"Fijar mensaje",snap.pinned===m.id?"Unpin message":"Pin message"),"pin",async()=>{if(await act({do:"pin",id:m.id})){closeSheet();modal=false;}},"btn ghost hg-text"));
      if(own||snap.admin)add(body,btn(say("Borrar mensaje","Delete message"),"trash",async()=>{
        closeSheet();modal=false;
        if(await confirmBox(t("delete"),say("Se borrará para todos los miembros.","It will be removed for all members."),t("delete")))await act({do:"delete",id:m.id});
      },"btn ghost hg-text hg-danger"));sheet(m.author.alias,body);
    }
    function renderContext(){
      if(!context)return;
      context.hidden=!reply&&!editing;
      fill(context);
      if(reply||editing){const m=reply||editing;add(context,h("div",{},h("b",{},editing?say("Editando mensaje","Editing message"):say("Respuesta a ","Reply to ")+m.author.alias),h("small",{},m.text.slice(0,120))),btn(say("Cancelar","Cancel"),"close",()=>{if(editing)input.value=draft;reply=null;editing=null;renderContext();}));}
      counter.textContent=`${input.value.length} / 2000`;counter.hidden=input.value.length<1600;
      send.disabled=sending||!input.value.trim();
    }
    function makeComposer(){
      context=h("div",{class:"hg-compose-context",hidden:true});counter=h("small",{class:"hg-counter",hidden:true});
      input=h("textarea",{maxlength:"2000",rows:"1",placeholder:say("Escribe un mensaje…","Write a message…"),"aria-label":say("Mensaje","Message")});input.value=draft;
      const resize=()=>{input.style.height="auto";input.style.height=Math.min(input.scrollHeight,140)+"px";};
      input.addEventListener("input",()=>{if(!editing){draft=input.value;store.set(draftKey,draft);}nonce="";resize();renderContext();});
      input.addEventListener("keydown",e=>{if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)){e.preventDefault();composer.requestSubmit();}});
      send=btn(say("Enviar","Send"),"send",()=>{},"hg-send");send.type="submit";
      composer=h("form",{class:"hg-compose",onsubmit:async e=>{
        e.preventDefault();if(sending||!input.value.trim())return;
        sending=true;input.disabled=true;renderContext();
        nonce||=globalThis.crypto?.randomUUID?.()||`${Date.now()}-${Math.random()}`;
        const args=editing?{do:"edit",id:editing.id,text:input.value}:{do:"send",text:input.value,nonce,reply_to:reply?.id||""};
        const wasEditing=!!editing;
        try{const version=++requestVersion,data=await bridge.call("community",args);if(!shell.isConnected)return;
          if(version===requestVersion)snap=data;
          if(!wasEditing){draft="";store.set(draftKey,"");}input.value=wasEditing?draft:"";reply=null;editing=null;nonce="";paint(true,true);resize();
        }catch(err){toast(err.message||say("No enviado. Puedes reintentar.","Not sent. You can retry."),"bad");}
        finally{sending=false;input.disabled=false;renderContext();}
      }},input,send);
      fill(footer,context,composer,counter);renderContext();
    }
    function messageText(text){
      const p=h("p",{}),pattern=/https?:\/\/[^\s<>]+/g;
      let cursor=0;
      for(const match of text.matchAll(pattern)){
        p.append(text.slice(cursor,match.index));
        const raw=match[0],url=raw.replace(/[.,;!?)]+$/g,"");
        try{const parsed=new URL(url);if(parsed.username||parsed.password)throw Error();p.append(h("a",{href:parsed.href,target:"_blank",rel:"noopener noreferrer",class:"hg-link"},url),raw.slice(url.length));}
        catch(_){p.append(raw);}
        cursor=match.index+raw.length;
      }
      p.append(text.slice(cursor));return p;
    }
    function dateLabel(ts){const date=new Date(ts*1000),today=new Date();const day=d=>new Date(d.getFullYear(),d.getMonth(),d.getDate()).getTime();const delta=Math.round((day(today)-day(date))/86400000);return delta===0?say("Hoy","Today"):delta===1?say("Ayer","Yesterday"):date.toLocaleDateString(es?"es":"en",{day:"numeric",month:"long"});}
    function paint(force=false,scrollBottom=false){
      if(!shell.isConnected)return;
      store.set("help-group.joined",!!snap.joined);
      shell.classList.toggle("hg-joined",!!snap.joined);
      if(!snap.joined){
        fill(header,h("span",{class:"hg-group-mark"},icon("chatDots")),h("div",{class:"hg-heading"},h("b",{},say("Grupo de Ayuda","Help Group")),h("small",{},say("La ayuda empieza con una conversación","Help starts with a conversation"))));
        fill(list,h("div",{class:"hg-welcome"},h("span",{class:"hg-welcome-icon"},icon("users")),h("h2",{},say("Un lugar para ayudarnos","A place to help each other")),h("p",{},say("Comparte tus dudas, encuentra respuestas y ayuda a otros miembros.","Ask questions, find answers and help other members."))));
        tools.hidden=true;pinned.hidden=true;composer=null;profileEditor(true);return;
      }
      if(!composer||!footer.contains(composer))makeComposer();
      fill(header,h("span",{class:"hg-group-mark"},icon("chatDots")),h("div",{class:"hg-heading"},h("b",{},say("Grupo de Ayuda","Help Group")),h("small",{},`${snap.members.length} ${say("miembros","members")}`)),
        btn(say("Buscar mensajes","Search messages"),"search",()=>{tools.hidden=!tools.hidden;if(!tools.hidden)tools.querySelector("input").focus();}),btn(say("Miembros","Members"),"users",members),btn(say("Mi perfil","My profile"),"user",()=>profileEditor()),btn(say("Opciones","Options"),"more",groupMenu));
      if(!tools.firstChild){const search=field({type:"search",placeholder:say("Buscar en la conversación","Search conversation"),"aria-label":say("Buscar en la conversación","Search conversation")});search.addEventListener("input",()=>{query=search.value;paint(true);});add(tools,search,btn(say("Cerrar búsqueda","Close search"),"close",()=>{search.value="";query="";tools.hidden=true;paint(true);}));}
      const pin=(snap.messages||[]).find(m=>m.id===snap.pinned);pinned.hidden=!pin;
      if(pin)fill(pinned,btn(say("Mensaje fijado","Pinned message"),"pin",()=>focusMessage(pin.id),"hg-pin-target hg-text"),h("span",{},pin.text.slice(0,120)));
      const fingerprint=JSON.stringify([snap.seq,snap.members,snap.messages,query]);if(!force&&fingerprint===last)return;
      const initial=!last,atBottom=list.scrollHeight-list.scrollTop-list.clientHeight<90,position=list.scrollTop;last=fingerprint;
      const filtered=(snap.messages||[]).filter(m=>`${m.author.alias} ${m.text}`.toLocaleLowerCase().includes(query.toLocaleLowerCase()));
      const nodes=[];let previousDay="",previous=null;
      for(const m of filtered){const day=dateLabel(m.at),own=m.uid===snap.me.uid,grouped=previous&&previous.uid===m.uid&&m.at-previous.at<300&&day===previousDay;
        if(day!==previousDay)nodes.push(h("div",{class:"hg-date"},h("span",{},day)));
        const quoted=(snap.messages||[]).find(v=>v.id===m.reply_to);
        const quote=m.reply_to?h("button",{class:"hg-quote",type:"button",onclick:()=>focusMessage(m.reply_to)},h("b",{},quoted?.author.alias||say("Mensaje eliminado","Deleted message")),h("span",{},quoted?.text.slice(0,140)||"—")):null;
        nodes.push(h("article",{class:"hg-message"+(own?" is-mine":"")+(grouped?" is-grouped":""),"data-id":m.id},avatar(m.author),h("div",{class:"hg-bubble"},!grouped?h("b",{class:"hg-author","data-color":m.author.color},own?say("Tú","You"):m.author.alias):null,quote,messageText(m.text),h("div",{class:"hg-message-meta"},m.edited_at?h("small",{},say("editado","edited")):null,h("time",{datetime:new Date(m.at*1000).toISOString()},fmtTime(m.at)),btn(say("Acciones del mensaje","Message actions"),"more",()=>messageMenu(m))))));previous=m;previousDay=day;
      }
      if(!nodes.length)nodes.push(h("div",{class:"hg-empty"},icon(query?"search":"chatDots"),h("b",{},query?say("Sin resultados","No results"):say("Empieza la conversación","Start the conversation")),h("p",{},query?say("Prueba otras palabras.","Try other words."):say("Un saludo puede ser el comienzo de una buena ayuda.","A hello can be the start of something helpful."))));
      fill(list,...nodes);
      if(initial||scrollBottom||atBottom)list.scrollTop=list.scrollHeight;else{list.scrollTop=position;if(!query)jump.hidden=false;}
      renderContext();
    }
    list.addEventListener("scroll",()=>{if(list.scrollHeight-list.scrollTop-list.clientHeight<90)jump.hidden=true;},{passive:true});
    async function sync(){
      if(busy||!shell.isConnected||document.visibilityState==="hidden"||sending||modal)return;
      busy=true;const version=requestVersion;
      try{const data=await bridge.call("community",{do:"sync",...(snap?.joined?{since_seq:snap.seq}:{})},{quiet:true});if(version===requestVersion){if(data.unchanged){if(snap)snap.server_time=data.server_time;}else{snap=data;paint();}}shell.classList.remove("hg-offline");}
      catch(e){shell.classList.add("hg-offline");if(!snap)fill(list,h("div",{class:"hg-empty"},h("p",{},e.message||say("No se pudo cargar el grupo.","Could not load the group.")),btn(say("Reintentar","Retry"),"refresh",sync,"btn ghost hg-text")));}
      finally{busy=false;}
    }
    fill(header,h("b",{},say("Grupo de Ayuda","Help Group")));fill(list,h("p",{class:"hg-loading"},say("Cargando conversación…","Loading conversation…")));
    sync();pollTimer=setInterval(()=>{if(!shell.isConnected)stopPolling();else sync();},10000);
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
