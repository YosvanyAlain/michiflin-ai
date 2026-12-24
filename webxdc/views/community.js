"use strict";
window.CommunityApp = (() => {
  let pollTimer = null,groupCleanup=null;
  function stopPolling() { if(pollTimer) clearInterval(pollTimer); pollTimer=null;if(groupCleanup){groupCleanup();groupCleanup=null;} }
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
    const shell=createHelpGroupLoading();
    const header=shell.querySelector(".hg-header");
    const tools=h("div",{class:"hg-tools",hidden:true});
    const pinned=h("div",{class:"hg-pinned",hidden:true});
    const offline=h("div",{class:"hg-offline-banner",hidden:true,role:"status"});
    const list=shell.querySelector(".hg-messages");list.setAttribute("aria-label",say("Mensajes","Messages"));
    const jumpLabel=h("span",{class:"hg-jump-label"},say("Ir al final","Jump to latest"));
    const jump=h("button",{type:"button",class:"hg-jump",hidden:true,onclick:()=>{
      list.scrollTo({top:list.scrollHeight,behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"});
      unseenCount=0;unseenFrom=0;newDivider.remove();updateJump();
    }},icon("down"),jumpLabel);
    const footer=shell.querySelector(".hg-footer");
    shell.replaceChildren(header,tools,pinned,offline,list,jump,footer);fill(main,shell);
    let snap,busy=false,sending=false,query="",reply=null,editing=null,modal=false,requestVersion=0,latestMessageSeq=0;
    let unseenCount=0,unseenFrom=0,searchToggle=null,searchInput=null,searchCount=null,contextSig=null,resizeInput=null;
    let filter="all",filterChips=null,headerSubtitle=null,headerStack=null,stackSig=null,typingEl=null,typingText=null;
    let autoJoinState="",welcomeKey="";
    let mentionBox=null,mentionCandidates=[],mentionIndex=0,mentionStart=-1,lastTypingSent=0;
    const selectedMentions=new Map();
    const FILTERS=[["all",say("Todo","All")],["mentions",say("Menciones","Mentions")],
      ["media",say("Multimedia","Media")],["polls",say("Encuestas","Polls")],["pinned",say("Fijados","Pinned")]];
    const caps=()=>snap?.capabilities||{};
    const memberByUid=uid=>(snap?.members||[]).find(p=>p.uid===uid)||null;
    const pinnedIds=()=>snap?.pinned_ids?.length?snap.pinned_ids:(snap?.pinned?[snap.pinned]:[]);
    const nowSeconds=()=>snap?.server_time||Math.floor(Date.now()/1000);
    const isOnline=p=>!!(p&&p.last_seen&&nowSeconds()-p.last_seen<=120);
    function presenceText(p){
      if(!p||!p.last_seen)return "";
      if(isOnline(p))return say("En línea","Online");
      const diff=Math.max(60,nowSeconds()-p.last_seen);
      if(diff<3600)return say(`Activo hace ${Math.round(diff/60)} min`,`Active ${Math.round(diff/60)} min ago`);
      if(diff<86400)return say(`Activo hace ${Math.round(diff/3600)} h`,`Active ${Math.round(diff/3600)} h ago`);
      if(diff<86400*7)return say(`Activo hace ${Math.round(diff/86400)} d`,`Active ${Math.round(diff/86400)} d ago`);
      return say("Activo hace más de una semana","Active over a week ago");
    }
    function typingNames(){
      return (snap?.typing||[]).map(uid=>memberByUid(uid)?.alias).filter(Boolean);
    }
    function updatePresenceUI(){
      if(!snap?.joined)return;
      const typing=typingNames(),online=(snap.members||[]).filter(isOnline);
      if(headerSubtitle){
        // The subtitle carries presence; the typing row above the
        // composer carries "typing…" where the reader's eyes already are.
        const label=online.length&&caps().presence?say(`${online.length} en línea · ${snap.members.length} miembros`,`${online.length} online · ${snap.members.length} members`)
          :`${snap.members.length} ${say("miembros","members")}`;
        if(headerSubtitle.textContent!==label)headerSubtitle.textContent=label;
        headerSubtitle.classList.toggle("is-typing",!!online.length);
      }
      if(headerStack){
        const sig=online.map(p=>p.uid).join(",");
        if(sig!==stackSig){stackSig=sig;fill(headerStack,...online.slice(0,4).map(p=>avatar(p)),
          online.length>4?h("span",{class:"hg-stack-more"},`+${online.length-4}`):null);
          headerStack.hidden=!online.length;
          headerStack.setAttribute("aria-label",say(`${online.length} en línea. Ver miembros`,`${online.length} online. View members`));}
      }
      if(typingEl&&typingEl.isConnected){
        typingEl.hidden=!typing.length;
        if(typing.length&&typingText){
          const label=typing.length===1?say(`${typing[0]} está escribiendo`,`${typing[0]} is typing`)
            :say(`${typing.slice(0,2).join(say(" y "," and "))} están escribiendo`,`${typing.slice(0,2).join(" and ")} are typing`);
          if(typingText.textContent!==label)typingText.textContent=label;
        }
      }
    }
    const newDivider=h("div",{class:"hg-new-divider",role:"separator","aria-label":say("Mensajes nuevos","New messages")},h("span",{},say("Mensajes nuevos","New messages")));
    function updateJump(){
      const distance=list.scrollHeight-list.scrollTop-list.clientHeight;
      if(!snap?.joined||query||filter!=="all"||(!unseenCount&&distance<700)){jump.hidden=true;return;}
      jumpLabel.textContent=unseenCount
        ?(unseenCount===1?say("1 mensaje nuevo","1 new message"):say(`${unseenCount} mensajes nuevos`,`${unseenCount} new messages`))
        :say("Ir al final","Jump to latest");
      jump.hidden=false;
    }
    function setOffline(on){
      offline.hidden=!on;
      if(on&&!offline.firstChild)fill(offline,icon("alert"),
        h("span",{},h("b",{},say("Sin conexión","Offline")),h("small",{},say("Mostrando la conversación guardada.","Showing the saved conversation."))),
        h("button",{type:"button",class:"hg-offline-retry",onclick:()=>sync()},icon("refresh"),say("Reintentar","Retry")));
    }
    const draftKey="help-group.draft", stored=store.get(draftKey,"");
    let draft=typeof stored==="string"?stored.slice(0,2000):"",nonce="",composer,input,send,context,counter,composeStatus,attachBtn;
    let draftRestored=!!draft;
    const btn=(label,glyph,fn,cls="hg-icon")=>h("button",{type:"button",class:cls,"aria-label":label,title:label,onclick:fn},glyph?icon(glyph):null,cls.includes("hg-text")?h("span",{},label):null);
    const profileColors={teal:'#17877f',blue:'#337bc4',violet:'#8c62c4',rose:'#c4527b',amber:'#a57918',emerald:'#26835b',indigo:'#6b6bc0',slate:'#6b7c87',cyan:'#087e92',sky:'#237bac',purple:'#8851ac',fuchsia:'#ad3696',pink:'#bb467e',red:'#bb444a',orange:'#b56824',lime:'#71852b',green:'#428344',copper:'#a56b4e',ocean:'#237e82',plum:'#8c527e',berry:'#a34869',olive:'#74763c',graphite:'#63717d',sand:'#9b7950'};
    const profileHex=value=>/^#[0-9a-f]{6}$/i.test(value||'')?value.toLowerCase():(profileColors[value]||profileColors.teal);
    const rgb=hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16));
    const luminance=values=>values.map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;}).reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);
    // Probing getComputedStyle per author line forced a style recalc
    // for every message on every paint; cache by colour + theme/style.
    const nameColorCache=new Map();
    function readableNameColor(value){
      const root=document.documentElement;
      const cacheKey=[value,root.dataset.theme,root.dataset.style,root.dataset.accent,
        matchMedia('(prefers-color-scheme:dark)').matches].join("\u0001");
      if(nameColorCache.has(cacheKey))return nameColorCache.get(cacheKey);
      const probe=h('span',{style:'position:absolute;visibility:hidden;background:var(--surface)'});shell.append(probe);
      const original=rgb(profileHex(value)),sample=getComputedStyle(probe).backgroundColor.match(/[\d.]+/g);probe.remove();
      const dark=document.documentElement.dataset.theme==='dark'||(document.documentElement.dataset.theme==='system'&&matchMedia('(prefers-color-scheme:dark)').matches);
      const background=sample&&sample.length>=3&&Number(sample[3]??1)>0?sample.slice(0,3).map(Number):(dark?[25,32,39]:[255,255,255]);
      const lum=luminance(background),contrast=values=>{const l=luminance(values);return (Math.max(l,lum)+.05)/(Math.min(l,lum)+.05);};
      let best=original;
      for(let n=0;n<=20;n++){
        const amount=n/20,target=lum>.18?0:255,candidate=original.map(v=>Math.round(v*(1-amount)+target*amount));
        best=candidate;if(contrast(candidate)>=5.2)break;
      }
      const result='#'+best.map(v=>v.toString(16).padStart(2,'0')).join('');
      if(nameColorCache.size>256)nameColorCache.clear();
      nameColorCache.set(cacheKey,result);return result;
    }
    const nameStyle=color=>'color:'+readableNameColor(color);
    // A profile without a usable colour still gets a stable identity:
    // the palette entry is derived from uid+alias, never random per paint.
    function effectiveColor(p){
      if(p&&(profileColors[p.color]||/^#[0-9a-f]{6}$/i.test(p.color||"")))return p.color;
      const keys=Object.keys(profileColors),seed=String(p?.uid||"")+"\u0001"+String(p?.alias||"");
      let hash=0;for(const ch of seed)hash=(hash*31+ch.codePointAt(0))>>>0;
      return keys[hash%keys.length];
    }
    function avatar(p,large=false){
      const seed=/^[0-9a-f]{24}$/.test(p.avatar||"")?p.avatar:"1234567890abcdef12345678";
      const palette={teal:["#e3efed","#28615b"],blue:["#e5edf6","#355b85"],violet:["#eee8f5","#6b5186"],rose:["#f4e6ec","#8b5268"],amber:["#f2edde","#7b693a"],emerald:["#e4eee6","#3e6c4b"],indigo:["#e8e9f5","#555e91"],slate:["#e7ebee","#536473"],cyan:["#e0f0f3","#1d6472"],purple:["#f0e7f4","#6d4385"],pink:["#f6e5ee","#8f3a63"],orange:["#f5ebdf","#8a5620"]};
      const color=effectiveColor(p),custom=profileHex(color),[bg,ink]=palette[color]||[custom+'22',readableNameColor(custom)];
      const words=String(p.alias||"").normalize('NFC').match(/[\p{L}\p{N}]+/gu)||[];
      const initials=(words.length>1?Array.from(words[0])[0]+Array.from(words.at(-1))[0]:Array.from(words[0]||'').slice(0,2).join('')).toLocaleUpperCase(es?'es':'en')||'·';
      const box=h("span",{class:"hg-avatar hg-avatar-monogram"+(large?" hg-avatar-lg":""),"data-color":color,"aria-hidden":"true"});
      const NS='http://www.w3.org/2000/svg',svg=document.createElementNS(NS,'svg');svg.setAttribute('viewBox','0 0 100 100');svg.setAttribute('width','100');svg.setAttribute('height','100');
      const rect=document.createElementNS(NS,'rect');for(const [k,v]of Object.entries({width:100,height:100,rx:28,fill:bg}))rect.setAttribute(k,v);
      // The subtle inset outline differentiates identities without decorative artwork.
      const ring=document.createElementNS(NS,'rect');for(const [k,v]of Object.entries({x:3,y:3,width:94,height:94,rx:25,fill:'none',stroke:ink,'stroke-opacity':.08+(parseInt(seed.slice(0,2),16)%10)/100,'stroke-width':1}))ring.setAttribute(k,v);
      const text=document.createElementNS(NS,'text');for(const [k,v]of Object.entries({x:50,y:52,'text-anchor':'middle','dominant-baseline':'middle',fill:ink,'font-size':initials.length>1?36:42,'font-weight':550,'font-family':'system-ui, -apple-system, sans-serif','letter-spacing':'-1.5'}))text.setAttribute(k,v);text.textContent=initials;
      svg.append(rect,ring,text);box.append(svg);return box;
    }
    function avatarWithPresence(p,large=false){
      return h("span",{class:"hg-avatar-wrap"},avatar(p,large),
        isOnline(p)?h("span",{class:"hg-presence-dot","aria-hidden":"true"}):null);
    }
    function roleBadge(p){
      if(!p||!['admin','moderator'].includes(p.role))return null;
      return h("span",{class:"hg-role hg-role-"+p.role},icon("shield"),p.role==="admin"?say("Administrador","Administrator"):say("Moderador","Moderator"));
    }
    function sheet(title,body){openSheet(title,body,()=>{modal=false;});modal=true;}
    async function act(args){
      const version=++requestVersion;
      try{const data=await bridge.call("community",args);if(!shell.isConnected)return false;setOffline(false);if(version===requestVersion){snap=data;paint(true,args.do==="send");}return true;}
      catch(e){toast(e.message||say("No se pudo guardar. Inténtalo de nuevo.","Could not save. Try again."),"bad");return false;}
    }
    let openingTimer=null;const attachmentCache=new Map();groupCleanup=()=>{clearTimeout(openingTimer);for(const item of attachmentCache.values())URL.revokeObjectURL(item.url);attachmentCache.clear();};let pendingAttachment=null,readBusy=false,lastRead=0;
    const randomSeed=()=>Array.from(crypto.getRandomValues(new Uint8Array(12)),n=>n.toString(16).padStart(2,'0')).join('');
    async function prepareAttachment(file){
      try{
        let data,mime=file.type||'application/octet-stream',name=file.name;
        if(mime.startsWith('image/')){
          const url=URL.createObjectURL(file),image=new Image();
          try{await new Promise((ok,no)=>{image.onload=ok;image.onerror=no;image.src=url;});
            const scale=Math.min(1,1280/image.naturalWidth,1280/image.naturalHeight),canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(image.naturalWidth*scale));canvas.height=Math.max(1,Math.round(image.naturalHeight*scale));canvas.getContext('2d').drawImage(image,0,0,canvas.width,canvas.height);
            for(const q of [.8,.6,.4]){data=canvas.toDataURL('image/jpeg',q).split(',')[1];if(data.length<340000)break;}
            mime='image/jpeg';name=name.replace(/\.[^.]*$/,'')+'.jpg';
          }finally{URL.revokeObjectURL(url);}
        }else{
          if(file.size>(snap.attachment_limit||262144))throw Error(say('El límite por adjunto es 256 KB.','The attachment limit is 256 KB.'));
          data=await new Promise((ok,no)=>{const reader=new FileReader();reader.onload=()=>ok(String(reader.result).split(',')[1]);reader.onerror=no;reader.readAsDataURL(file);});
        }
        if(!data||data.length>349528)throw Error(say('El adjunto supera 256 KB.','Attachment exceeds 256 KB.'));
        pendingAttachment={name,mime,data};nonce='';renderContext();
      }catch(e){toast(e.message||say('No se pudo preparar el adjunto.','Could not prepare attachment.'),'bad');}
    }
    function pickAttachment(){const picker=h('input',{type:'file',accept:'image/*,audio/*,.pdf,.txt,.zip'});picker.addEventListener('change',()=>{if(picker.files[0])prepareAttachment(picker.files[0]);});picker.click();}
    function pollEditor(){
      const pollNonce=randomSeed(),question=field({type:'text',maxlength:'180','aria-label':say('Pregunta','Question'),placeholder:say('¿Qué quieres preguntar?','What would you like to ask?')});
      const options=h('textarea',{rows:'5',maxlength:'650','aria-label':say('Opciones, una por línea','Options, one per line'),placeholder:say('Una opción por línea, de 2 a 6','One option per line, 2 to 6')});
      const sendPoll=btn(say('Crear encuesta','Create poll'),'check',async()=>{sendPoll.disabled=true;const ok=await act({do:'send',poll:{question:question.value,options:options.value.split('\n').map(v=>v.trim()).filter(Boolean)},nonce:pollNonce});sendPoll.disabled=false;if(ok){closeSheet();modal=false;}},'btn primary hg-text');
      sheet(say('Nueva encuesta','New poll'),h('div',{class:'hg-profile'},question,options,h('small',{class:'muted'},say('Los miembros pueden cambiar su voto hasta que cierres la encuesta.','Members can change their vote until you close the poll.')),sendPoll));
    }
    function attachmentMenu(){sheet(say('Compartir con el grupo','Share with the group'),h('div',{class:'hg-menu'},btn(say('Foto, audio o archivo','Photo, audio or file'),'folder',()=>{closeSheet();modal=false;pickAttachment();},'btn ghost hg-text'),btn(say('Encuesta','Poll'),'check',pollEditor,'btn ghost hg-text'),h('small',{class:'muted'},say('Adjuntos de hasta 256 KB. Las fotos se optimizan antes de enviar.','Attachments up to 256 KB. Photos are optimized before sending.'))));}
    async function fetchAttachment(meta){
      if(attachmentCache.has(meta.id))return attachmentCache.get(meta.id);
      const value=await bridge.call('community',{do:'get_media',id:meta.id},{quiet:true});
      const bytes=Uint8Array.from(atob(value.data),c=>c.charCodeAt(0));
      if(bytes.length!==meta.size)throw Error(say('Adjunto incompleto.','Incomplete attachment.'));
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
      if(digest!==meta.sha256)throw Error(say('El adjunto no pasó la verificación.','Attachment integrity check failed.'));
      const blob=new Blob([bytes],{type:meta.mime}),item={url:URL.createObjectURL(blob),blob};attachmentCache.set(meta.id,item);return item;
    }
    function attachmentNode(meta){
      const box=h('div',{class:'hg-attachment'});
      const kindLabel=meta.kind==='image'?say('Foto','Photo'):meta.kind==='audio'?say('Audio','Audio'):say('Archivo','File');
      const sizeLabel=`${Math.max(1,Math.ceil(meta.size/1024))} KB`;
      const load=h('button',{type:'button',class:'hg-attach-card',"aria-label":meta.name,title:meta.name,onclick:async()=>{
        load.disabled=true;
        try{const item=await fetchAttachment(meta);if(!box.isConnected)return;
          if(meta.kind==='image'){const open=()=>sheet(meta.name,h('div',{},h('img',{src:item.url,alt:meta.name,class:'hg-lightbox'}),btn(say('Guardar foto','Save photo'),'downloads',()=>saveFile(item.blob,meta.name),'btn ghost hg-text')));const image=h('button',{type:'button',class:'hg-image-open','aria-label':`${say('Ampliar foto','Enlarge photo')}: ${meta.name}`,onclick:open},h('img',{src:item.url,alt:'',loading:'lazy'}));fill(box,h('figure',{class:'hg-photo'},image,h('figcaption',{},meta.name+' · '+sizeLabel)));}
          else if(meta.kind==='audio')fill(box,h('div',{class:'hg-audio-card'},h('span',{class:'hg-attach-tile'},icon('audio')),h('div',{},h('b',{},meta.name),h('audio',{src:item.url,controls:true,preload:'metadata'}))));
          else{const save=btn(say('Guardar archivo','Save file'),'downloads',()=>saveFile(item.blob,meta.name),'btn ghost hg-text');fill(box,h('small',{},meta.name+' · '+sizeLabel),save);await saveFile(item.blob,meta.name);}
        }catch(e){toast(e.message||'Error','bad');load.disabled=false;}
      }},h('span',{class:'hg-attach-tile'},icon(meta.kind==='image'?'image':meta.kind==='audio'?'audio':'file')),
        h('span',{class:'hg-attach-body'},h('b',{},meta.name),
          h('small',{},meta.available===false?say('Adjunto no disponible','Attachment unavailable')
            :`${kindLabel} · ${sizeLabel} · ${meta.kind==='file'?say('Toca para descargar','Tap to download'):say('Toca para ver','Tap to view')}`)),
        h('span',{class:'hg-attach-chevron'},icon('next')));
      load.disabled=meta.available===false;add(box,load);
      if(meta.available!==false&&meta.kind!=='file'&&attachmentCache.has(meta.id))queueMicrotask(()=>{if(box.isConnected)load.click();});
      return box;
    }
    function pollNode(m){
      const p=m.poll,box=h('div',{class:'hg-poll'},h('b',{},p.question));
      p.options.forEach((o,i)=>{const percent=p.total?Math.round(o.count*100/p.total):0;add(box,h('button',{type:'button',class:'hg-poll-option'+(p.mine===i?' is-voted':''),disabled:p.closed,onclick:()=>act({do:'vote',id:m.id,option:i}),'aria-pressed':p.mine===i},h('span',{class:'hg-poll-fill',style:`width:${percent}%`}),h('span',{},p.mine===i?'✓ '+o.text:o.text),h('small',{},`${percent}% · ${o.count}`)));});
      add(box,h('small',{class:'muted'},`${p.total} ${say('votos','votes')} · ${p.closed?say('Cerrada','Closed'):say('Un voto por miembro','One vote per member')}`));return box;
    }
    function reactionsNode(m){
      const row=h('div',{class:'hg-reactions'});
      for(const r of m.reactions||[]){
        const by=(r.by||[]).filter(Boolean);
        const who=by.length?by.slice(0,3).join(', ')+(by.length>3?` +${by.length-3}`:''):'';
        add(row,h('button',{type:'button',class:'hg-reaction'+(r.mine?' is-mine':''),'aria-pressed':r.mine,
          'aria-label':`${r.emoji} · ${r.count}${who?' · '+who:''}`,title:who||undefined,
          onclick:()=>act({do:'react',id:m.id,emoji:r.emoji})},r.emoji,h('span',{},String(r.count))));
      }
      if((m.reactions||[]).length)add(row,h('button',{type:'button',class:'hg-reaction hg-reaction-add',
        'aria-label':say('Añadir reacción','Add reaction'),title:say('Añadir reacción','Add reaction'),
        onclick:()=>messageMenu(m)},icon('plus')));
      return row;
    }
    function memberActions(p){
      p=memberByUid(p.uid)||p;
      const own=p.uid===snap.me.uid;
      const mine=(snap.messages||[]).filter(m=>m.uid===p.uid);
      const reactionsReceived=mine.reduce((n,m)=>n+(m.reactions||[]).reduce((a,r)=>a+r.count,0),0);
      const answers=mine.filter(m=>m.reply_to).length;
      const joined=p.joined_at?new Date(p.joined_at*1000).toLocaleDateString(es?'es':'en',{month:'long',year:'numeric'}):'';
      const body=h('div',{class:'hg-menu hg-profile-card'},
        h('div',{class:'hg-profile-preview'},avatarWithPresence(p,true),
          h('div',{},h('b',{'data-color':effectiveColor(p),class:'hg-author',style:nameStyle(effectiveColor(p))},p.alias),roleBadge(p),
            p.status?h('p',{class:'hg-profile-status'},p.status):null,
            h('small',{class:'hg-presence-text'+(isOnline(p)?' is-online':'')},
              presenceText(p)||say('Miembro del grupo','Group member')))),
        h('div',{class:'hg-profile-stats'},
          h('span',{},h('b',{},String(mine.length)),h('small',{},say('Mensajes','Messages'))),
          h('span',{},h('b',{},String(reactionsReceived)),h('small',{},say('Reacciones','Reactions'))),
          h('span',{},h('b',{},String(answers)),h('small',{},say('Respuestas','Replies')))),
        joined?h('small',{class:'muted hg-profile-joined'},say(`Miembro desde ${joined} · actividad en la conversación reciente`,`Member since ${joined} · activity in the recent conversation`)):null);
      if(own)add(body,btn(say('Editar mi perfil','Edit my profile'),'user',()=>profileEditor(),'btn ghost hg-text'));
      else add(body,
        btn(say(`Mencionar a ${p.alias}`,`Mention ${p.alias}`),'chatDots',()=>{closeSheet();modal=false;insertMentionIntoComposer(p);},'btn ghost hg-text'),
        btn(say('Ver sus mensajes','View their messages'),'search',()=>{closeSheet();modal=false;openSearchWith(p.alias);},'btn ghost hg-text'));
      const moderate=(label,action)=>btn(label,'shield',async()=>{if(await confirmBox(label,p.alias,label)){await act({do:'moderate',uid:p.uid,action});closeSheet();modal=false;}},'btn ghost hg-text');
      if((snap.staff||snap.admin)&&!own&&p.role!=='admin'&&(snap.admin||p.role!=='moderator')){
        add(body,moderate(p.muted_until?say('Quitar silencio','Unmute'):say('Silenciar una hora','Mute for one hour'),p.muted_until?'unmute':'mute'),moderate(say('Expulsar del grupo','Remove from group'),'ban'));
        if(snap.admin)add(body,moderate(p.role==='moderator'?say('Quitar rol de moderador','Remove moderator role'):say('Nombrar moderador','Make moderator'),p.role==='moderator'?'demote':'promote'));
      }sheet(p.alias,body);
    }
    function moderationPanel(){
      const body=h('div',{class:'hg-menu'}),data=snap.moderation||{restricted:[],reports:[]};
      add(body,h('h3',{},say('Reportes','Reports')));
      if(!data.reports.length)add(body,h('p',{class:'muted small'},say('Sin reportes pendientes.','No pending reports.')));
      const byId=new Map((snap.messages||[]).map(v=>[v.id,v]));
      for(const r of data.reports){const m=byId.get(r.id);add(body,h('div',{class:'card'},h('p',{},m?.text||say('Mensaje eliminado','Deleted message')),h('small',{},r.reason),btn(say('Revisado','Reviewed'),'check',async()=>{await act({do:'dismiss_report',id:r.id});moderationPanel();},'btn ghost hg-text')));}
      add(body,h('h3',{},say('Miembros restringidos','Restricted members')));
      for(const p of data.restricted)add(body,h('div',{class:'hg-member'},avatarWithPresence(p),h('b',{'data-color':effectiveColor(p),class:'hg-author',style:nameStyle(effectiveColor(p))},p.alias),btn(p.banned?say('Permitir regresar','Allow rejoining'):say('Quitar silencio','Unmute'),'check',async()=>{await act({do:'moderate',uid:p.uid,action:p.banned?'unban':'unmute'});moderationPanel();},'btn ghost hg-text')));
      sheet(say('Moderación','Moderation'),body);
    }
    async function markRead(){
      if(readBusy||!snap?.joined||query||filter!=="all"||modal||document.visibilityState==='hidden'||!shell.isConnected||list.scrollHeight-list.scrollTop-list.clientHeight>70)return;
      let seq=0;for(const m of snap.messages)if(m.seq>seq)seq=m.seq;if(seq<=lastRead)return;
      readBusy=true;try{await bridge.call('community',{do:'read',seq},{quiet:true});lastRead=seq;}catch(_){}finally{readBusy=false;}
    }
    function profileEditor(){
      const me=snap.me||{};
      let chosen=effectiveColor(me);
      const curated=[["teal",say("Verde petróleo","Teal")],["blue",say("Azul","Blue")],
        ["violet",say("Violeta","Violet")],["rose",say("Rosa","Rose")],
        ["amber",say("Ámbar","Amber")],["emerald",say("Esmeralda","Emerald")],
        ["indigo",say("Índigo","Indigo")],["cyan",say("Cian","Cyan")],
        ["purple",say("Púrpura","Purple")],["pink",say("Rosa intenso","Pink")],
        ["orange",say("Naranja","Orange")],["slate",say("Gris azulado","Slate")]];
      if(!curated.some(([key])=>key===chosen))curated.unshift([chosen,say("Actual","Current")]);
      const name=field({type:"text",maxlength:"48",value:me.alias||snap.default_name||"",
        placeholder:say("Tu alias en el grupo","Your group alias"),"aria-label":say("Nombre","Name"),autocomplete:"off"});
      const statusField=(caps().status||'status'in me)?field({type:'text',maxlength:'60',value:me.status||'',
        placeholder:say('¿Qué estás haciendo? (opcional)','What are you up to? (optional)'),
        'aria-label':say('Estado','Status'),autocomplete:"off"}):null;
      const initial={alias:name.value,status:statusField?statusField.value:"",color:chosen};
      const previewAvatar=h('div',{class:'hg-avatar-preview'});
      const previewName=h('b',{class:'hg-author hg-preview-name'});
      const previewStatus=h('small',{class:'hg-preview-status'});
      const previewCard=h('div',{class:'hg-editor-preview',"aria-label":say("Vista previa de tu perfil","Profile preview")},
        h('div',{class:'hg-editor-preview-head'},previewAvatar,
          h('div',{class:'hg-editor-preview-id'},
            h('span',{class:'hg-member-line'},previewName,roleBadge(me)),
            previewStatus,
            h('small',{class:'hg-presence-text is-online'},say("En línea","Online")))),
        h('div',{class:'hg-editor-bubble'},
          h('p',{},say("Hola a todos 👋 Así me verán en el grupo.","Hi everyone 👋 This is how the group will see me.")),
          h('span',{class:'hg-editor-reaction',"aria-hidden":"true"},"❤️ 2")));
      const nameCount=h('small',{class:'hg-field-count'}),statusCount=h('small',{class:'hg-field-count'});
      const swatches=h('div',{class:'hg-color-swatches',role:'group','aria-label':say('Paleta de colores','Color palette')},
        ...curated.map(([key,label])=>h('button',{type:'button',class:'hg-color-swatch',
          style:'--swatch:'+profileHex(key),'data-value':key,
          'aria-label':say(`Color ${label}`,`${label} color`),title:label,
          'aria-pressed':String(key===chosen),onclick:()=>{chosen=key;draw();}},
          h('span',{class:'hg-swatch-dot'},icon('check')),h('small',{},label))));
      const cancel=btn(say("Cancelar","Cancel"),"close",()=>{modal=false;closeSheet();},"btn ghost hg-text hg-editor-cancel");
      const save=btn(say("Guardar cambios","Save changes"),"check",async()=>{
        if(!name.value.trim()){name.focus();return;}
        save.disabled=true;cancel.disabled=true;
        const ok=await act({do:'set_profile',alias:name.value.trim(),color:chosen,
          ...(statusField?{status:statusField.value.trim()}:{})});
        save.disabled=false;cancel.disabled=false;
        if(ok){modal=false;closeSheet();toast(say('Perfil guardado','Profile saved'),'ok');}
        else draw();
      },"btn primary hg-text hg-editor-save");
      function draw(){
        fill(previewAvatar,avatarWithPresence({...me,alias:name.value||me.alias,color:chosen},true));
        previewName.textContent=name.value.trim()||say('Tu nombre','Your name');
        previewName.style.color=readableNameColor(chosen);
        const status=statusField?statusField.value.trim():"";
        previewStatus.textContent=status||say("Sin estado","No status");
        previewStatus.classList.toggle("is-empty",!status);
        previewCard.style.setProperty('--hg-preview-color',profileHex(chosen));
        nameCount.textContent=`${name.value.length} / 48`;
        if(statusField)statusCount.textContent=`${statusField.value.length} / 60`;
        swatches.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.value===chosen)));
        const dirty=name.value!==initial.alias||chosen!==initial.color
          ||(statusField&&statusField.value!==initial.status);
        save.disabled=!dirty||!name.value.trim();
      }
      name.addEventListener('input',draw);
      if(statusField)statusField.addEventListener('input',draw);
      const body=h('div',{class:'hg-profile hg-editor'},previewCard,
        h('label',{class:'hg-field'},h('span',{class:'hg-field-head'},say('Alias','Alias'),nameCount),name,
          h('small',{class:'muted'},say('Al entrar tomamos tu nombre de Delta Chat; cámbialo cuando quieras.','We use your Delta Chat name when you join; change it any time.'))),
        statusField?h('label',{class:'hg-field'},h('span',{class:'hg-field-head'},say('Estado','Status'),statusCount),statusField):null,
        h('div',{class:'hg-field'},h('span',{class:'hg-field-head'},say('Color','Color')),swatches,
          h('small',{class:'muted'},say('Paleta cuidada para leerse bien en claro y en oscuro.','A curated palette that reads well in light and dark.'))),
        h('div',{class:'hg-editor-actions'},cancel,save));
      draw();
      sheet(say('Mi perfil','My profile'),body);
    }
    function members(){
      const body=h("div",{class:"hg-member-list"});
      const search=field({type:"search",placeholder:say("Buscar miembro","Find a member"),"aria-label":say("Buscar miembro","Find a member")});
      const rank=p=>p.role==='admin'?0:p.role==='moderator'?1:2;
      const rows=h("div",{});const draw=()=>{
        const needle=search.value.toLocaleLowerCase();
        const visible=[...snap.members]
          .filter(p=>`${p.alias} ${p.status||''}`.toLocaleLowerCase().includes(needle))
          .sort((a,b)=>(isOnline(b)-isOnline(a))||(rank(a)-rank(b))||a.alias.localeCompare(b.alias,es?'es':'en'));
        fill(rows,...visible.map(p=>h("button",{type:"button",class:"hg-member hg-member-row",
          "aria-label":say(`Ver perfil de ${p.alias}`,`View ${p.alias}'s profile`)+(presenceText(p)?' · '+presenceText(p):''),
          onclick:()=>memberActions(p)},
          avatarWithPresence(p),
          h("span",{class:"hg-member-body"},
            h("span",{class:"hg-member-line"},h("b",{"data-color":effectiveColor(p),class:"hg-author",style:nameStyle(effectiveColor(p))},p.alias),roleBadge(p),
              p.uid===snap.me.uid?h("span",{class:"hg-you"},say("Tú","You")):null),
            h("small",{class:"muted"},p.status||presenceText(p)||say("Miembro del grupo","Group member"))),
          h("span",{class:"hg-member-chevron"},icon("next")))));
        if(!visible.length)fill(rows,h("p",{class:"muted small hg-members-empty"},say("Ningún miembro coincide.","No members match.")));
      };
      search.addEventListener("input",draw);add(body,search,rows);draw();sheet(say("Miembros","Members")+` · ${snap.members.length}`,body);
    }
    function groupMenu(){
      const body=h("div",{class:"hg-menu"},btn(say("Mi perfil","My profile"),"user",()=>profileEditor(),"btn ghost hg-text"),btn(say("Actualizar conversación","Refresh conversation"),"refresh",()=>{closeSheet();modal=false;sync();},"btn ghost hg-text"),btn(say("Salir del grupo","Leave group"),"close",async()=>{
        closeSheet();modal=false;
        if(await confirmBox(say("Salir del grupo","Leave group"),say("Podrás volver a unirte cuando quieras.","You can join again whenever you want."),say("Salir","Leave")))await act({do:"leave"});
      },"btn ghost hg-text hg-danger"));if(snap.staff||snap.admin)add(body,btn(say("Moderación","Moderation"),"shield",moderationPanel,"btn ghost hg-text"));sheet(say("Opciones del grupo","Group options"),body);
    }
    function focusMessage(id){
      if(query)closeSearch(false);
      const target=nodeById.get(id)||Array.from(list.querySelectorAll('[data-id]')).find(el=>el.dataset.id===String(id));
      if(!target){toast(say('Ese mensaje ya no está disponible.','That message is no longer available.'));return;}
      // Scroll the conversation only: scrollIntoView also moves the entire miniapp on mobile.
      const a=target.getBoundingClientRect(),b=list.getBoundingClientRect();
      list.scrollTo({top:list.scrollTop+a.top-b.top-(list.clientHeight-a.height)/2,behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});
      target.classList.add('hg-highlight');setTimeout(()=>target.classList.remove('hg-highlight'),1800);
      target.setAttribute('tabindex','-1');target.focus({preventScroll:true});
    }
    function syncFilterChips(){
      if(filterChips)filterChips.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.filter===filter)));
    }
    function closeSearch(refocus=true){
      query="";filter="all";syncFilterChips();if(searchInput)searchInput.value="";tools.hidden=true;
      if(searchToggle)searchToggle.setAttribute("aria-expanded","false");
      paint(true);if(refocus&&searchToggle)searchToggle.focus();
    }
    function openSearchWith(text){
      tools.hidden=false;if(searchToggle)searchToggle.setAttribute("aria-expanded","true");
      query=text;filter="all";syncFilterChips();if(searchInput)searchInput.value=text;
      paint(true);if(searchInput)searchInput.focus();
    }
    function toggleSearch(){
      if(tools.hidden){tools.hidden=false;if(searchToggle)searchToggle.setAttribute("aria-expanded","true");if(searchInput)searchInput.focus();}
      else closeSearch();
    }
    function replyTo(m){if(!input||sending)return;reply=m;editing=null;renderContext();input.focus({preventScroll:true});}
    function bindReplySwipe(node,m){
      if(m.uid===snap.me.uid)return;
      let start=null,suppressUntil=0;
      const reset=()=>{node.style.removeProperty('--hg-swipe');node.classList.remove('is-swiping');start=null;};
      node.addEventListener('pointerdown',e=>{
        if(!e.isPrimary||!['touch','pen'].includes(e.pointerType)||e.target.closest('button,a,input,textarea,audio,video')||String(window.getSelection()||''))return;
        start={id:e.pointerId,x:e.clientX,y:e.clientY,dx:0,active:false};
      });
      node.addEventListener('pointermove',e=>{
        if(!start||e.pointerId!==start.id)return;
        const dx=e.clientX-start.x,dy=e.clientY-start.y;
        if(!start.active&&Math.abs(dy)>12&&Math.abs(dy)>=Math.abs(dx)){reset();return;}
        if(start.active||(dx>12&&dx>Math.abs(dy)*1.4)){
          start.active=true;start.dx=Math.max(0,Math.min(82,dx));node.classList.add('is-swiping');node.style.setProperty('--hg-swipe',start.dx+'px');
          if(!node.hasPointerCapture(e.pointerId))node.setPointerCapture(e.pointerId);
          if(e.cancelable)e.preventDefault();
        }
      },{passive:false});
      node.addEventListener('pointerup',e=>{if(!start||e.pointerId!==start.id)return;const ready=start.active&&start.dx>=56&&!String(window.getSelection()||'');reset();if(ready){suppressUntil=Date.now()+500;replyTo(m);}});
      node.addEventListener('pointercancel',reset);
      node.addEventListener('lostpointercapture',e=>{if(e.target===node)reset();});
      node.addEventListener('click',e=>{if(Date.now()<suppressUntil){e.preventDefault();e.stopPropagation();}},true);
    }
    function scanMentionUids(text){
      const lower=text.toLocaleLowerCase(),found=[];
      const candidates=(snap.members||[]).filter(p=>p.uid!==snap.me.uid)
        .sort((a,b)=>b.alias.length-a.alias.length);
      for(const p of candidates){
        const needle='@'+p.alias.toLocaleLowerCase();let index=lower.indexOf(needle);
        while(index>=0){
          const after=text[index+needle.length];
          if(!after||!/[\p{L}\p{N}]/u.test(after)){found.push(p.uid);break;}
          index=lower.indexOf(needle,index+1);
        }
      }
      return found;
    }
    function collectMentions(text){
      const uids=new Set(scanMentionUids(text));
      for(const [uid,alias] of selectedMentions)
        if(text.toLocaleLowerCase().includes('@'+alias.toLocaleLowerCase()))uids.add(uid);
      return [...uids].slice(0,10);
    }
    function insertMentionIntoComposer(p){
      if(!input||sending)return;
      selectedMentions.set(p.uid,p.alias);
      const caret=typeof input.selectionStart==='number'?input.selectionStart:input.value.length;
      const before=input.value.slice(0,caret),after=input.value.slice(caret);
      const glue=before&&!/\s$/.test(before)?' ':'';
      input.value=before+glue+'@'+p.alias+' '+after;
      if(!editing){draft=input.value;draftRestored=false;store.set(draftKey,draft);}
      nonce='';input.focus({preventScroll:true});
      const pos=(before+glue+'@'+p.alias+' ').length;
      if(input.setSelectionRange)input.setSelectionRange(pos,pos);
      if(resizeInput)resizeInput();renderContext();
    }
    function openPinnedSheet(pins){
      const body=h('div',{class:'hg-menu'});
      for(const pin of pins)add(body,h('button',{type:'button',class:'hg-pin-row',
        'aria-label':say('Ir al mensaje fijado de ','Go to pinned message from ')+pin.author.alias,
        onclick:()=>{closeSheet();modal=false;focusMessage(pin.id);}},
        avatarWithPresence(pin.author),
        h('span',{class:'hg-pin-row-body'},
          h('b',{'data-color':effectiveColor(pin.author),class:'hg-author',style:nameStyle(effectiveColor(pin.author))},pin.author.alias),
          h('span',{},pin.text||pin.poll?.question||pin.attachment?.name||''),
          h('small',{class:'muted'},fmtDate(pin.at))),
        h('span',{class:'hg-member-chevron'},icon('next'))));
      sheet(say(`${pins.length} mensajes fijados`,`${pins.length} pinned messages`),body);
    }
    function openReplies(m){
      const replies=(snap.messages||[]).filter(x=>x.reply_to===m.id);
      const body=h('div',{class:'hg-menu'});
      for(const r of replies)add(body,h('button',{type:'button',class:'hg-pin-row',
        'aria-label':say('Ir a la respuesta de ','Go to reply from ')+r.author.alias,
        onclick:()=>{closeSheet();modal=false;focusMessage(r.id);}},
        avatarWithPresence(r.author),
        h('span',{class:'hg-pin-row-body'},
          h('b',{'data-color':effectiveColor(r.author),class:'hg-author',style:nameStyle(effectiveColor(r.author))},r.author.alias),
          h('span',{},r.text||r.poll?.question||r.attachment?.name||''),
          h('small',{class:'muted'},fmtDate(r.at))),
        h('span',{class:'hg-member-chevron'},icon('next'))));
      sheet(say(replies.length===1?'1 respuesta':`${replies.length} respuestas`,
        replies.length===1?'1 reply':`${replies.length} replies`),body);
    }
    function messageMenu(m){
      const own=m.uid===snap.me.uid;
      const replyCount=(snap.messages||[]).filter(x=>x.reply_to===m.id).length;
      const metaBits=[fmtDate(m.at),
        m.edited_at?say("editado","edited"):"",
        pinnedIds().includes(m.id)?say("fijado","pinned"):"",
        replyCount?say(replyCount===1?"1 respuesta":`${replyCount} respuestas`,replyCount===1?"1 reply":`${replyCount} replies`):"",
        own&&m.read_by?.length?say(`leído por ${m.read_by.join(", ")}`,`read by ${m.read_by.join(", ")}`):""].filter(Boolean);
      const body=h("div",{class:"hg-menu"},h("p",{class:"hg-menu-preview"},(m.text||m.poll?.question||m.attachment?.name||"").slice(0,180)),
        h("small",{class:"muted hg-menu-meta"},metaBits.join(" · ")),
        btn(say("Responder","Reply"),"reply",()=>{closeSheet();modal=false;replyTo(m);},"btn ghost hg-text"),
        m.text?btn(say("Copiar texto","Copy text"),"copy",()=>{copyText(m.text);closeSheet();modal=false;},"btn ghost hg-text"):null,
        !own?btn(say(`Mencionar a ${m.author.alias}`,`Mention ${m.author.alias}`),"chatDots",()=>{closeSheet();modal=false;insertMentionIntoComposer(memberByUid(m.uid)||m.author);},"btn ghost hg-text"):null,
        replyCount?btn(say("Ver respuestas","View replies"),"reply",()=>openReplies(m),"btn ghost hg-text"):null);
      const reactionPicker=h('div',{class:'hg-reaction-picker'});
      for(const emoji of snap.reaction_options||['👍','❤️','😂','🎉','😮','🙏'])add(reactionPicker,h('button',{type:'button','aria-label':say('Reaccionar con ','React with ')+emoji,onclick:async()=>{if(await act({do:'react',id:m.id,emoji})){closeSheet();modal=false;}}},emoji));
      body.prepend(reactionPicker);
      if(m.poll&&!m.poll.closed&&(own||snap.staff||snap.admin))add(body,btn(say('Cerrar encuesta','Close poll'),'check',async()=>{if(await act({do:'close_poll',id:m.id})){closeSheet();modal=false;}},'btn ghost hg-text'));
      if(!own)add(body,btn(say('Reportar mensaje','Report message'),'alert',()=>{
        const reason=h('textarea',{maxlength:'240',rows:'3','aria-label':say('Motivo del reporte','Report reason')});
        sheet(say('Reportar a moderación','Report to moderation'),h('div',{class:'hg-profile'},reason,btn(say('Enviar reporte','Send report'),'shield',async()=>{if(await act({do:'report',id:m.id,reason:reason.value})){closeSheet();modal=false;toast(say('Reporte enviado al equipo.','Report sent to staff.'),'ok');}},'btn primary hg-text')));
      },'btn ghost hg-text'));
      if(own&&!m.poll&&(snap.server_time||Date.now()/1000)-m.at<=900){
        const left=Math.max(1,Math.ceil((900-((snap.server_time||Date.now()/1000)-m.at))/60));
        add(body,btn(say(`Editar mensaje · quedan ${left} min`,`Edit message · ${left} min left`),"edit",()=>{editing=m;reply=null;input.value=m.text;selectedMentions.clear();for(const x of m.mentions||[])selectedMentions.set(x.uid,x.alias);closeSheet();modal=false;renderContext();if(resizeInput)resizeInput();input.focus();},"btn ghost hg-text"));
      }
      if(snap.staff||snap.admin)add(body,btn(say(pinnedIds().includes(m.id)?"Desfijar mensaje":"Fijar mensaje",pinnedIds().includes(m.id)?"Unpin message":"Pin message"),"pin",async()=>{if(await act({do:"pin",id:m.id})){closeSheet();modal=false;}},"btn ghost hg-text"));
      if(own||snap.staff||snap.admin)add(body,btn(say("Borrar mensaje","Delete message"),"trash",async()=>{
        closeSheet();modal=false;
        if(await confirmBox(t("delete"),say("Se borrará para todos los miembros.","It will be removed for all members."),t("delete")))await act({do:"delete",id:m.id});
      },"btn ghost hg-text hg-danger"));sheet(m.author.alias,body);
    }
    function cancelContext(){
      hideMentionBox();
      if(editing){input.value=draft;selectedMentions.clear();}
      reply=null;editing=null;pendingAttachment=null;renderContext();
      if(resizeInput)resizeInput();if(input)input.focus({preventScroll:true});
    }
    function renderContext(){
      if(!context)return;
      // Rebuild the context strip only when its identity changes: polling
      // must not steal focus from its cancel button or restart animations.
      const sig=[reply?.id||"",editing?.id||"",pendingAttachment?.name||""].join("\u0001");
      if(sig!==contextSig){contextSig=sig;fill(context);
        if(reply||editing){const m=reply||editing;
          add(context,h("span",{class:"hg-context-icon"},icon(editing?"edit":"reply")),
            h("div",{},h("b",{},editing?say("Editando mensaje","Editing message"):say("Respuesta a ","Reply to ")+m.author.alias),
              h("small",{},(m.text||m.poll?.question||m.attachment?.name||"").slice(0,120))),
            btn(say("Cancelar","Cancel"),"close",cancelContext));}
        if(pendingAttachment)add(context,
          pendingAttachment.mime?.startsWith('image/')
            ?h("img",{class:"hg-attach-thumb",src:`data:${pendingAttachment.mime};base64,${pendingAttachment.data}`,alt:""})
            :h("span",{class:"hg-context-icon"},icon(pendingAttachment.mime?.startsWith('audio/')?"audio":"folder")),
          h("div",{},h("b",{},say("Adjunto listo","Attachment ready")),
            h("small",{},pendingAttachment.name+' · '+Math.max(1,Math.round(pendingAttachment.data.length*3/4096))+' KB')),
          btn(say("Quitar adjunto","Remove attachment"),"close",()=>{pendingAttachment=null;renderContext();input.focus({preventScroll:true});}));
      }
      context.hidden=!reply&&!editing&&!pendingAttachment;
      const length=input.value.length;
      counter.textContent=`${length} / 2000`;
      counter.classList.toggle("is-warn",length>=1800&&length<2000);
      counter.classList.toggle("is-full",length>=2000);
      const muted=!!(snap.me?.muted_until&&!snap.staff&&!snap.admin);
      const status=sending?say("Enviando…","Sending…")
        :muted?say("Estás en silencio temporalmente; tu borrador se guarda.","You are temporarily muted; your draft is saved.")
        :editing?say("Editando · Esc para cancelar","Editing · Esc to cancel")
        :draft?say(draftRestored?"Borrador restaurado":"Borrador guardado",draftRestored?"Draft restored":"Draft saved")
        :matchMedia("(pointer:fine)").matches?say("Ctrl + Enter para enviar","Ctrl + Enter to send"):"";
      if(composeStatus.textContent!==status)composeStatus.textContent=status;
      send.disabled=sending||muted||(!input.value.trim()&&(!pendingAttachment||!!editing));
      send.setAttribute("aria-label",sending?say("Enviando…","Sending…"):say("Enviar","Send"));
      send.classList.toggle("is-sending",sending);
      if(attachBtn)attachBtn.disabled=sending;
      if(composer)composer.setAttribute("aria-busy",String(sending));
    }
    function hideMentionBox(){mentionCandidates=[];mentionStart=-1;if(mentionBox)mentionBox.hidden=true;
      if(input)input.setAttribute("aria-expanded","false");}
    function chooseMention(p){
      const caret=typeof input.selectionStart==='number'?input.selectionStart:input.value.length;
      if(mentionStart<0)return;
      selectedMentions.set(p.uid,p.alias);
      input.value=input.value.slice(0,mentionStart)+'@'+p.alias+' '+input.value.slice(caret);
      const pos=mentionStart+p.alias.length+2;
      hideMentionBox();
      if(!editing){draft=input.value;draftRestored=false;store.set(draftKey,draft);}
      nonce='';input.focus({preventScroll:true});
      if(input.setSelectionRange)input.setSelectionRange(pos,pos);
      if(resizeInput)resizeInput();renderContext();
    }
    function updateMentionBox(){
      if(!mentionBox||!input||!snap?.joined)return;
      const caret=typeof input.selectionStart==='number'?input.selectionStart:input.value.length;
      const match=input.value.slice(0,caret).match(/(?:^|\s)@([\p{L}\p{N}_.-]*)$/u);
      if(!match){hideMentionBox();return;}
      const queryText=match[1].toLocaleLowerCase();
      mentionCandidates=(snap.members||[]).filter(p=>p.uid!==snap.me.uid&&p.alias.toLocaleLowerCase().includes(queryText))
        .sort((a,b)=>(isOnline(b)-isOnline(a))||a.alias.localeCompare(b.alias,es?'es':'en')).slice(0,6);
      if(!mentionCandidates.length){hideMentionBox();return;}
      mentionStart=caret-match[1].length-1;
      mentionIndex=Math.min(mentionIndex,mentionCandidates.length-1);
      fill(mentionBox,h('div',{class:'hg-mention-head'},say('Mencionar a…','Mention…')),
        ...mentionCandidates.map((p,i)=>h('button',{type:'button',class:'hg-mention-option',role:'option',
          'aria-selected':String(i===mentionIndex),'aria-label':p.alias+(presenceText(p)?' · '+presenceText(p):''),
          onmousedown:e=>e.preventDefault(),onclick:()=>chooseMention(p)},
          avatarWithPresence(p),
          h('span',{class:'hg-member-body'},h('b',{'data-color':effectiveColor(p),class:'hg-author',style:nameStyle(effectiveColor(p))},p.alias),
            h('small',{class:'muted'},p.status||presenceText(p)||(p.role==='admin'?say('Administrador','Administrator'):p.role==='moderator'?say('Moderador','Moderator'):say('Miembro del grupo','Group member')))))));
      mentionBox.hidden=false;input.setAttribute("aria-expanded","true");
    }
    function maybeTyping(){
      if(!caps().typing||!input.value.trim())return;
      const nowMs=Date.now();if(nowMs-lastTypingSent<4000)return;
      lastTypingSent=nowMs;
      bridge.call("community",{do:"typing"},{quiet:true})
        .then(data=>{if(snap&&Array.isArray(data?.typing)){snap.typing=data.typing;updatePresenceUI();}})
        .catch(()=>{});
    }
    function stopTyping(){
      if(!caps().typing||!lastTypingSent)return;
      lastTypingSent=0;
      bridge.call("community",{do:"typing",stop:true},{quiet:true}).catch(()=>{});
    }
    function makeComposer(){
      context=h("div",{class:"hg-compose-context",hidden:true});contextSig=null;
      mentionBox=h("div",{class:"hg-mention-box",hidden:true,role:"listbox","aria-label":say("Mencionar a un miembro","Mention a member")});
      typingText=h("span",{class:"hg-typing-text"});
      typingEl=h("div",{class:"hg-typing",hidden:true,role:"status","aria-live":"polite"},
        h("span",{class:"hg-typing-dots","aria-hidden":"true"},h("i",{}),h("i",{}),h("i",{})),typingText);
      counter=h("small",{class:"hg-counter","aria-label":say("Caracteres","Characters")});
      composeStatus=h("small",{class:"hg-compose-status",role:"status"});
      input=h("textarea",{maxlength:"2000",rows:"1",placeholder:(globalThis.innerWidth||1024)<=360?say("Tu mensaje…","Your message…"):say("Escribe un mensaje…","Write a message…"),"aria-label":say("Mensaje","Message")});input.value=draft;
      const resize=()=>{input.style.height="auto";input.style.height=Math.min(input.scrollHeight,140)+"px";};
      resizeInput=resize;
      input.setAttribute("aria-expanded","false");input.setAttribute("aria-haspopup","listbox");
      input.addEventListener("input",()=>{if(!editing){draft=input.value;draftRestored=false;store.set(draftKey,draft);}nonce="";resize();renderContext();updateMentionBox();
        if(input.value.trim())maybeTyping();else stopTyping();});
      input.addEventListener("keydown",e=>{
        if(mentionCandidates.length&&mentionBox&&!mentionBox.hidden){
          if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();
            mentionIndex=(mentionIndex+(e.key==="ArrowDown"?1:-1)+mentionCandidates.length)%mentionCandidates.length;
            mentionBox.querySelectorAll(".hg-mention-option").forEach((el,i)=>el.setAttribute("aria-selected",String(i===mentionIndex)));return;}
          if(e.key==="Enter"||e.key==="Tab"){e.preventDefault();chooseMention(mentionCandidates[mentionIndex]);return;}
          if(e.key==="Escape"){e.preventDefault();hideMentionBox();return;}
        }
        if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)){e.preventDefault();composer.requestSubmit();}
        else if(e.key==="Escape"&&(reply||editing||pendingAttachment)){e.preventDefault();cancelContext();}
      });
      send=btn(say("Enviar","Send"),"send",()=>{},"hg-send");send.type="submit";
      attachBtn=btn(say("Adjuntar","Attach"),"plus",attachmentMenu);
      composer=h("form",{class:"hg-compose",onsubmit:async e=>{
        e.preventDefault();if(sending||(!input.value.trim()&&(!pendingAttachment||!!editing)))return;
        sending=true;input.disabled=true;renderContext();
        nonce||=globalThis.crypto?.randomUUID?.()||`${Date.now()}-${Math.random()}`;
        stopTyping();hideMentionBox();
        const mentions=collectMentions(input.value);
        const args=editing?{do:"edit",id:editing.id,text:input.value,mentions}:{do:"send",text:input.value,nonce,reply_to:reply?.id||"",mentions,...(pendingAttachment?{attachment:pendingAttachment}:{})};
        const wasEditing=!!editing;
        try{const version=++requestVersion,data=await bridge.call("community",args);if(!shell.isConnected)return;
          setOffline(false);
          if(version===requestVersion)snap=data;
          if(!wasEditing){draft="";draftRestored=false;store.set(draftKey,"");}input.value=wasEditing?draft:"";reply=null;editing=null;selectedMentions.clear();if(!wasEditing)pendingAttachment=null;nonce="";paint(true,true);resize();
        }catch(err){toast(err.message||say("No enviado. Puedes reintentar.","Not sent. You can retry."),"bad");}
        finally{sending=false;input.disabled=false;renderContext();}
      }},attachBtn,input,send);
      fill(footer,mentionBox,typingEl,context,composer,h("div",{class:"hg-compose-meta"},composeStatus,counter));
      renderContext();resize();updatePresenceUI();
    }
    function appendHighlighted(parent,text,needle){
      if(!needle){parent.append(text);return;}
      const lower=text.toLocaleLowerCase();let cursor=0,index;
      while((index=lower.indexOf(needle,cursor))>=0){
        if(index>cursor)parent.append(text.slice(cursor,index));
        parent.append(h("mark",{class:"hg-mark"},text.slice(index,index+needle.length)));
        cursor=index+needle.length;
      }
      if(cursor<text.length)parent.append(text.slice(cursor));
    }
    function appendRich(parent,text,needle,mentions){
      const ranges=[];
      for(const mention of mentions||[]){
        const needleText='@'+mention.alias,lower=text.toLocaleLowerCase(),target=needleText.toLocaleLowerCase();
        let index=lower.indexOf(target);
        while(index>=0){
          const after=text[index+needleText.length];
          if(!after||!/[\p{L}\p{N}]/u.test(after))ranges.push({start:index,end:index+needleText.length,uid:mention.uid});
          index=lower.indexOf(target,index+1);
        }
      }
      ranges.sort((a,b)=>a.start-b.start||(b.end-b.start)-(a.end-a.start));
      let cursor=0;
      for(const range of ranges){
        if(range.start<cursor)continue;
        appendHighlighted(parent,text.slice(cursor,range.start),needle);
        const chip=h("span",{class:"hg-mention"+(range.uid===snap.me.uid?" is-me":"")});
        appendHighlighted(chip,text.slice(range.start,range.end),needle);
        parent.append(chip);cursor=range.end;
      }
      appendHighlighted(parent,text.slice(cursor),needle);
    }
    function firstLink(text){
      const match=/https?:\/\/[^\s<>]+/.exec(text||"");
      if(!match)return null;
      const url=match[0].replace(/[.,;!?)]+$/g,"");
      try{const parsed=new URL(url);if(parsed.username||parsed.password)return null;
        return {url:parsed.href,host:parsed.hostname.replace(/^www\./,""),
          path:(parsed.pathname!=="/"?parsed.pathname:"")+(parsed.search||"")};}
      catch(_){return null;}
    }
    function linkCard(link){
      // Local preview only: the client never fetches the URL (no tracking,
      // no SSRF surface); the card is built from the address itself.
      return h("a",{href:link.url,target:"_blank",rel:"noopener noreferrer",class:"hg-link-card",
        "aria-label":say(`Abrir enlace a ${link.host}`,`Open link to ${link.host}`)},
        h("span",{class:"hg-attach-tile"},icon("web")),
        h("span",{class:"hg-attach-body"},h("b",{},link.host),
          h("small",{},link.path||say("Enlace externo","External link"))),
        h("span",{class:"hg-attach-chevron"},icon("open")));
    }
    function messageText(text,needle="",mentions=[]){
      const p=h("p",{}),pattern=/https?:\/\/[^\s<>]+/g;
      let cursor=0;
      for(const match of text.matchAll(pattern)){
        appendRich(p,text.slice(cursor,match.index),needle,mentions);
        const raw=match[0],url=raw.replace(/[.,;!?)]+$/g,"");
        try{const parsed=new URL(url);if(parsed.username||parsed.password)throw Error();const link=h("a",{href:parsed.href,target:"_blank",rel:"noopener noreferrer",class:"hg-link"});appendHighlighted(link,url,needle);p.append(link,raw.slice(url.length));}
        catch(_){appendRich(p,raw,needle,mentions);}
        cursor=match.index+raw.length;
      }
      appendRich(p,text.slice(cursor),needle,mentions);return p;
    }
    function dateLabel(ts){const date=new Date(ts*1000),today=new Date();const day=d=>new Date(d.getFullYear(),d.getMonth(),d.getDate()).getTime();const delta=Math.round((day(today)-day(date))/86400000);return delta===0?say("Hoy","Today"):delta===1?say("Ayer","Yesterday"):date.toLocaleDateString(es?"es":"en",{day:"numeric",month:"long"});}
    // Incremental paint: polling every 10 s must not rebuild the whole
    // conversation. Message nodes are cached by id and reused while the
    // fields that shape them are unchanged (shallow compare, no total
    // snapshot stringify); quoted-message and swipe lookups go through
    // a Map instead of per-message scans. Reused nodes also keep loaded
    // attachments, text selection and focus intact across polls.
    const messageNodes=new Map(),dateNodes=new Map(),nodeById=new Map();
    let headerSig="",pinnedSig="",emptyNode=null,emptySig="",welcomeShown=false,paintedOnce=false,lastSeq=null,lastQuery=null,lastFilter="all";
    function messageShape(m,own,grouped,quoted,needle="",replyCount=0){
      return {own,grouped,uid:m.uid,at:m.at,text:m.text||"",edited:m.edited_at||0,
        hl:needle&&(m.text||"").toLocaleLowerCase().includes(needle)?needle:"",
        read:own?(m.read_count||0):0,readBy:own?(m.read_by||[]).join("\u0001"):"",replyTo:m.reply_to||"",
        quoteAlias:quoted?quoted.author.alias:"",quoteText:quoted?(quoted.text||quoted.poll?.question||quoted.attachment?.name||""):"",
        alias:m.author.alias,color:effectiveColor(m.author),role:m.author.role||"",avatar:m.author.avatar||"",
        mentions:m.mentions&&m.mentions.length?JSON.stringify(m.mentions):"",
        mentionedMe:!!(!own&&(m.mentions||[]).some(x=>x.uid===snap.me.uid)),
        pinned:pinnedIds().includes(m.id),replyCount,
        poll:m.poll?JSON.stringify(m.poll):"",reactions:m.reactions&&m.reactions.length?JSON.stringify(m.reactions):"",
        attachment:m.attachment?[m.attachment.id,m.attachment.name,m.attachment.kind,m.attachment.size,m.attachment.mime,m.attachment.sha256,m.attachment.available===false].join("\u0001"):""};
    }
    function sameShape(a,b){for(const key in a)if(a[key]!==b[key])return false;return true;}
    function buildMessage(m,own,grouped,quoted,needle="",replyCount=0){
      const mentionedMe=!own&&(m.mentions||[]).some(x=>x.uid===snap.me.uid);
      const pinned=pinnedIds().includes(m.id);
      const quote=m.reply_to?h("button",{class:"hg-quote",type:"button","aria-label":say("Ir al mensaje citado de ","Go to quoted message from ")+(quoted?.author.alias||say("mensaje eliminado","deleted message")),onclick:()=>focusMessage(m.reply_to)},h("b",quoted?{style:nameStyle(effectiveColor(quoted.author))}:{},quoted?.author.alias||say("Mensaje eliminado","Deleted message")),h("span",{},(quoted?.text||quoted?.poll?.question||quoted?.attachment?.name||"—").slice(0,140))):null;
      const actions=btn(say("Acciones del mensaje","Message actions"),"more",()=>messageMenu(node.__message),"hg-icon hg-msg-actions");
      const link=m.text?firstLink(m.text):null;
      const onlyLink=!!(link&&m.text.trim()===link.url);
      const avatarBtn=h("button",{type:"button",class:"hg-avatar-btn",
        "aria-label":say(`Ver perfil de ${m.author.alias}`,`View ${m.author.alias}'s profile`),
        onclick:()=>memberActions(memberByUid(m.uid)||m.author)},avatarWithPresence(m.author));
      const node=h("article",{class:"hg-message"+(own?" is-mine":"")+(grouped?" is-grouped":"")+(mentionedMe?" is-mentioned":""),"data-id":m.id},
        avatarBtn,
        h("div",{class:"hg-bubble"},
          !grouped?h("div",{class:"hg-author-line"},
            h("b",{class:"hg-author","data-color":effectiveColor(m.author),style:nameStyle(effectiveColor(m.author))},m.author.alias),
            roleBadge(m.author),
            pinned?h("span",{class:"hg-pin-chip"},icon("pin"),say("Fijado","Pinned")):null,
            mentionedMe?h("span",{class:"hg-mentioned-chip"},icon("bell"),say("Te mencionó","Mentioned you")):null):null,
          quote,
          m.text&&!onlyLink?messageText(m.text,needle&&(m.text||"").toLocaleLowerCase().includes(needle)?needle:"",m.mentions||[]):null,
          link?linkCard(link):null,
          m.poll?pollNode(m):null,
          m.attachment?attachmentNode(m.attachment):null,
          reactionsNode(m),
          replyCount?h("button",{type:"button",class:"hg-replies-chip",
            "aria-label":say(`Ver ${replyCount} respuestas`,`View ${replyCount} replies`),
            onclick:()=>openReplies(node.__message)},icon("reply"),
            say(replyCount===1?"1 respuesta":`${replyCount} respuestas`,replyCount===1?"1 reply":`${replyCount} replies`)):null,
          h("div",{class:"hg-message-meta"},
            grouped&&mentionedMe?h("span",{class:"hg-mentioned-chip"},icon("bell"),say("Te mencionó","Mentioned you")):null,
            grouped&&pinned?h("span",{class:"hg-pin-chip"},icon("pin"),say("Fijado","Pinned")):null,
            own&&m.read_count?h("small",{class:"hg-read",title:m.read_by?.length?say("Leído por ","Read by ")+m.read_by.join(", "):say("Leído por ","Read by ")+m.read_count},icon("checkAll"),String(m.read_count)):null,
            m.edited_at?h("small",{title:fmtDate(m.edited_at)},say("editado","edited")):null,
            h("time",{datetime:new Date(m.at*1000).toISOString(),title:fmtDate(m.at)},fmtTime(m.at)),actions)));
      node.__message=m;bindReplySwipe(node,m);return node;
    }
    function paint(force=false,scrollBottom=false){
      if(!shell.isConnected)return;
      shell.classList.remove("hg-opening");shell.setAttribute("aria-label",say("Grupo de Ayuda","Help Group"));shell.setAttribute("aria-busy","false");list.setAttribute("role","log");clearTimeout(openingTimer);
      store.set("help-group.joined",!!snap.joined);
      shell.classList.toggle("hg-joined",!!snap.joined);
      if(!snap.joined){
        // First entry never asks for an alias: the Delta Chat display
        // name (server default_name, else webxdc selfName) becomes the
        // alias automatically. Leaving and returning is one tap, with
        // the previous profile intact.
        const returning=!!snap.me;
        const key=returning?"back":autoJoinState||"joining";
        if(welcomeShown&&welcomeKey===key)return;
        welcomeShown=true;welcomeKey=key;paintedOnce=false;headerSig="";pinnedSig="";
        fill(header,h("span",{class:"hg-group-mark"},icon("chatDots")),h("div",{class:"hg-heading"},h("b",{},say("Grupo de Ayuda","Help Group")),h("small",{},say("La ayuda empieza con una conversación","Help starts with a conversation"))));
        tools.hidden=true;pinned.hidden=true;offline.hidden=true;jump.hidden=true;composer=null;
        headerSubtitle=null;headerStack=null;stackSig=null;
        const selfName=(()=>{const raw=String(globalThis.webxdc?.selfName||"").trim();
          return raw&&!raw.includes("@")&&!raw.includes("://")?raw.slice(0,48):"";})();
        const alias=snap.default_name||selfName;
        if(returning){
          fill(list,h("div",{class:"hg-welcome"},avatarWithPresence(snap.me,true),
            h("h2",{},say(`Hola de nuevo, ${snap.me.alias}`,`Welcome back, ${snap.me.alias}`)),
            h("p",{},say("Tu alias, estado y color se conservan tal como los dejaste.","Your alias, status and colour are just as you left them."))));
          fill(footer,h("div",{class:"hg-welcome-actions"},
            btn(say("Volver a unirme","Join again"),"users",async()=>{await act({do:"join"});},"btn primary hg-text")));
        }else{
          const failed=autoJoinState==="failed";
          fill(list,h("div",{class:"hg-welcome"},h("span",{class:"hg-welcome-icon"},icon("users")),
            h("h2",{},say("Un lugar para ayudarnos","A place to help each other")),
            h("p",{},say("Comparte tus dudas, encuentra respuestas y ayuda a otros miembros.","Ask questions, find answers and help other members.")),
            h("p",{class:"hg-welcome-alias",role:"status"},
              failed?say("No pudimos entrar todavía. Revisa tu conexión e inténtalo de nuevo.","We could not join yet. Check your connection and try again.")
              :alias?say(`Entrando como ${alias}, con tu nombre de Delta Chat…`,`Joining as ${alias}, with your Delta Chat name…`)
              :say("Entrando al grupo…","Joining the group…")),
            h("small",{class:"muted"},say("Podrás cambiar tu alias, estado y color cuando quieras desde Mi perfil.","You can change your alias, status and colour any time from My profile."))));
          fill(footer,failed
            ?h("div",{class:"hg-welcome-actions"},
              btn(say("Entrar al grupo","Join the group"),"users",()=>{autoJoinState="";welcomeShown=false;paint(true);},"btn primary hg-text"))
            :h("div",{class:"hg-welcome-actions",role:"status"},
              h("span",{class:"hg-opening-spinner","aria-hidden":"true"}),
              h("span",{},say("Un momento…","One moment…"))));
          if(!failed&&autoJoinState!=="joining"){
            autoJoinState="joining";
            const args={do:"join",...(!snap.default_name&&selfName?{alias:selfName}:{})};
            queueMicrotask(async()=>{
              const ok=await act(args);
              if(!ok&&shell.isConnected){autoJoinState="failed";welcomeShown=false;paint(true);}
              else autoJoinState="";
            });
          }
        }
        return;
      }
      welcomeShown=false;welcomeKey="";
      if(!composer||!footer.contains(composer))makeComposer();
      const nextHeaderSig=snap.members.length+"\u0001"+((globalThis.innerWidth||1024)<=360?"narrow":"wide");
      if(nextHeaderSig!==headerSig){headerSig=nextHeaderSig;stackSig=null;
        searchToggle=btn(say("Buscar mensajes","Search messages"),"search",toggleSearch);
        searchToggle.setAttribute("aria-expanded",String(!tools.hidden));
        headerSubtitle=h("small",{class:"hg-subtitle",role:"status"},`${snap.members.length} ${say("miembros","members")}`);
        headerStack=h("button",{type:"button",class:"hg-stack",hidden:true,onclick:()=>members()});
        fill(header,h("div",{class:"hg-heading"},h("b",{},(globalThis.innerWidth||1024)<=360?say("Ayuda","Help"):say("Grupo de Ayuda","Help Group")),headerSubtitle),
          headerStack,
          searchToggle,btn(say("Miembros","Members"),"users",members),btn(say("Mi perfil","My profile"),"user",()=>profileEditor()),btn(say("Opciones","Options"),"more",groupMenu));}
      updatePresenceUI();
      if(!searchInput){
        searchInput=field({type:"search",placeholder:say("Buscar en la conversación","Search conversation"),"aria-label":say("Buscar en la conversación","Search conversation"),autocomplete:"off"});
        searchInput.addEventListener("input",()=>{query=searchInput.value;paint(true);});
        searchInput.addEventListener("keydown",e=>{if(e.key==="Escape"){e.preventDefault();closeSearch();}});
        searchCount=h("span",{class:"hg-search-count",role:"status","aria-live":"polite",hidden:true});
        filterChips=h("div",{class:"hg-filter-chips",role:"group","aria-label":say("Filtrar mensajes","Filter messages")},
          ...FILTERS.map(([id,label])=>h("button",{type:"button",class:"hg-filter-chip","data-filter":id,
            "aria-pressed":String(filter===id),onclick:()=>{filter=id;syncFilterChips();paint(true);}},label)));
        add(tools,h("div",{class:"hg-search-row"},
            h("span",{class:"hg-search-field"},icon("search"),searchInput),searchCount,
            btn(say("Cerrar búsqueda","Close search"),"close",()=>closeSearch())),
          filterChips);
      }
      const byId=new Map();let nextMessageSeq=0;
      for(const m of snap.messages||[]){byId.set(m.id,m);if(m.seq>nextMessageSeq)nextMessageSeq=m.seq;}
      const pins=pinnedIds().map(id=>byId.get(id)).filter(Boolean);
      const pin=pins[pins.length-1]||null;pinned.hidden=!pin;
      const nextPinnedSig=pins.map(x=>[x.id,x.author.alias,x.text||x.poll?.question||x.attachment?.name||""].join("\u0001")).join("\u0002");
      if(nextPinnedSig!==pinnedSig){pinnedSig=nextPinnedSig;
        if(pin)fill(pinned,h('button',{type:'button',class:'hg-pin-target',
          onclick:()=>pins.length>1?openPinnedSheet(pins):focusMessage(pin.id),
          'aria-label':pins.length>1?say(`Ver ${pins.length} mensajes fijados`,`View ${pins.length} pinned messages`)
            :say('Ir al mensaje fijado de ','Go to pinned message from ')+pin.author.alias},
          h('span',{class:'hg-pin-icon'},icon('pin')),
          h('span',{class:'hg-pin-body'},
            h('b',{},pins.length>1?say(`${pins.length} mensajes fijados`,`${pins.length} pinned messages`)
              :say('Mensaje fijado','Pinned message')+' · '+pin.author.alias),
            h('span',{class:'hg-pin-preview'},(pins.length>1?pin.author.alias+': ':'')+(pin.text||pin.poll?.question||pin.attachment?.name||''))),
          h('span',{class:'hg-pin-chevron'},icon('next'))));}
      // Nothing the list shows can have changed: same server sequence,
      // same filter, same header/pinned signatures handled above.
      if(!force&&paintedOnce&&snap.seq===lastSeq&&query===lastQuery&&filter===lastFilter){renderContext();setTimeout(markRead,400);return;}
      const previousLatest=latestMessageSeq,hasNewMessages=nextMessageSeq>previousLatest;
      const initial=!paintedOnce,atBottom=list.scrollHeight-list.scrollTop-list.clientHeight<90,position=list.scrollTop;
      if(initial||scrollBottom||atBottom){unseenCount=0;unseenFrom=0;}
      else if(hasNewMessages&&!query&&filter==="all"){
        const fresh=(snap.messages||[]).filter(m=>m.seq>previousLatest&&m.uid!==snap.me.uid);
        if(fresh.length){unseenCount+=fresh.length;if(!unseenFrom)unseenFrom=fresh[0].seq;}
      }
      latestMessageSeq=nextMessageSeq;
      if(!initial&&hasNewMessages){
        const mentioned=(snap.messages||[]).filter(m=>m.seq>previousLatest&&m.uid!==snap.me.uid
          &&(m.mentions||[]).some(x=>x.uid===snap.me.uid));
        if(mentioned.length)toast(say(`${mentioned[mentioned.length-1].author.alias} te mencionó`,
          `${mentioned[mentioned.length-1].author.alias} mentioned you`));
      }
      paintedOnce=true;lastSeq=snap.seq;lastQuery=query;lastFilter=filter;
      const needle=query.trim().toLocaleLowerCase();
      const replyCounts=new Map();
      for(const m of snap.messages||[])if(m.reply_to)replyCounts.set(m.reply_to,(replyCounts.get(m.reply_to)||0)+1);
      const inFilter=m=>filter==="all"||(filter==="mentions"&&(m.mentions||[]).some(x=>x.uid===snap.me.uid))
        ||(filter==="media"&&(m.attachment||firstLink(m.text||"")))
        ||(filter==="polls"&&m.poll)||(filter==="pinned"&&pinnedIds().includes(m.id));
      const filtered=(snap.messages||[]).filter(m=>inFilter(m)&&(!needle
        ||`${m.author.alias} ${m.text} ${m.poll?.question||""} ${m.attachment?.name||""} ${(m.mentions||[]).map(x=>'@'+x.alias).join(" ")}`.toLocaleLowerCase().includes(needle)));
      if(searchCount){
        const active=needle||filter!=="all";
        const label=active?(filtered.length===1?say("1 resultado","1 result"):say(`${filtered.length} resultados`,`${filtered.length} results`)):"";
        if(searchCount.textContent!==label)searchCount.textContent=label;
        searchCount.hidden=!active;
      }
      const nodes=[];let previousDay="",previous=null,dividerPlaced=false;
      nodeById.clear();
      for(const m of filtered){const day=dateLabel(m.at),own=m.uid===snap.me.uid,grouped=!!(previous&&previous.uid===m.uid&&m.at-previous.at<300&&day===previousDay);
        if(day!==previousDay){let separator=dateNodes.get(day);if(!separator){separator=h("div",{class:"hg-date"},h("span",{},day));dateNodes.set(day,separator);}nodes.push(separator);}
        if(!needle&&filter==="all"&&unseenFrom&&!dividerPlaced&&m.seq>=unseenFrom){nodes.push(newDivider);dividerPlaced=true;}
        const quoted=m.reply_to?byId.get(m.reply_to):null;
        const replyCount=replyCounts.get(m.id)||0;
        const shape=messageShape(m,own,grouped,quoted,needle,replyCount);
        let entry=messageNodes.get(m.id);
        if(!entry||!sameShape(entry.shape,shape)){entry={node:buildMessage(m,own,grouped,quoted,needle,replyCount),shape};messageNodes.set(m.id,entry);}
        else entry.node.__message=m;
        nodeById.set(m.id,entry.node);nodes.push(entry.node);previous=m;previousDay=day;
      }
      // Drop cache entries for messages the snapshot no longer carries.
      for(const id of messageNodes.keys())if(!byId.has(id))messageNodes.delete(id);
      for(const [day,separator] of dateNodes)if(!nodes.includes(separator))dateNodes.delete(day);
      if(!nodes.length){const sig=query?"search\u0001"+query:"empty\u0001"+filter;
        if(sig!==emptySig){emptySig=sig;
          const filterEmpty={mentions:[say("Sin menciones todavía","No mentions yet"),say("Cuando alguien te mencione con @, aparecerá aquí.","When someone mentions you with @, it will show here.")],
            media:[say("Sin multimedia todavía","No media yet"),say("Las fotos, audios, archivos y enlaces aparecerán aquí.","Photos, audio, files and links will show here.")],
            polls:[say("Sin encuestas todavía","No polls yet"),say("Crea la primera desde el botón de adjuntar.","Create the first one from the attach button.")],
            pinned:[say("Sin mensajes fijados","No pinned messages"),say("El equipo puede fijar mensajes importantes.","Staff can pin important messages.")]}[filter];
          emptyNode=h("div",{class:"hg-empty"},icon(query?"search":filter==="mentions"?"bell":filter==="media"?"image":filter==="polls"?"check":filter==="pinned"?"pin":"chatDots"),
            h("b",{},query?say("Sin resultados","No results"):filterEmpty?filterEmpty[0]:say("Empieza la conversación","Start the conversation")),
            h("p",{},query?say(`Nada coincide con «${query.trim()}». Prueba otras palabras.`,`Nothing matches "${query.trim()}". Try other words.`):filterEmpty?filterEmpty[1]:say("Un saludo puede ser el comienzo de una buena ayuda.","A hello can be the start of something helpful.")));}
        nodes.push(emptyNode);}
      // Reconcile in place: an unchanged sequence touches no DOM at all.
      nodes.forEach((node,index)=>{if(list.childNodes[index]!==node)list.insertBefore(node,list.childNodes[index]||null);});
      while(list.childNodes.length>nodes.length)list.lastChild.remove();
      if(initial||scrollBottom||atBottom)list.scrollTop=list.scrollHeight;else list.scrollTop=position;
      updateJump();
      renderContext();setTimeout(markRead,400);
    }
    list.addEventListener("scroll",()=>{
      if(list.scrollHeight-list.scrollTop-list.clientHeight<90){unseenCount=0;unseenFrom=0;newDivider.remove();}
      updateJump();markRead();
    },{passive:true});
    async function sync(){
      if(busy||!shell.isConnected||document.visibilityState==="hidden"||sending||modal)return;
      busy=true;const version=requestVersion;
      if(!snap){
        const loading=createHelpGroupLoading();fill(header,...loading.querySelector('.hg-header').childNodes);fill(list,...loading.querySelector('.hg-messages').childNodes);fill(footer,...loading.querySelector('.hg-footer').childNodes);
        shell.classList.add('hg-opening');shell.setAttribute('aria-busy','true');clearTimeout(openingTimer);
        openingTimer=setTimeout(()=>{if(!snap&&shell.isConnected){const status=list.querySelector('.hg-opening-status');if(status)fill(status,h('span',{class:'hg-opening-spinner','aria-hidden':'true'}),h('b',{},say('La respuesta está tardando un poco…','The response is taking a little longer…')),h('p',{class:'muted'},say('Seguimos esperando los mensajes. No necesitas volver a abrir el grupo.','Still waiting for messages. You do not need to reopen the group.')));}},7000);
      }
      try{const data=await bridge.call("community",{do:"sync",...(snap?.joined?{since_seq:snap.seq}:{})},{quiet:true});if(version===requestVersion){if(data.unchanged){if(snap){snap.server_time=data.server_time;if(Array.isArray(data.typing))snap.typing=data.typing;for(const entry of data.presence||[]){const member=memberByUid(entry.uid);if(member)member.last_seen=entry.last_seen;if(snap.me&&snap.me.uid===entry.uid)snap.me.last_seen=entry.last_seen;}updatePresenceUI();}}else{snap=data;paint();}}shell.classList.remove("hg-offline");setOffline(false);}
      catch(e){shell.classList.add("hg-offline");if(snap?.joined)setOffline(true);if(!snap){clearTimeout(openingTimer);shell.classList.remove("hg-opening");shell.setAttribute("aria-busy","false");const subtitle=header.querySelector("small");if(subtitle)subtitle.textContent=say("No se pudo abrir la conversación","Could not open the conversation");fill(list,h("div",{class:"hg-empty"},h("p",{},e.message||say("No se pudo cargar el grupo.","Could not load the group.")),btn(say("Reintentar","Retry"),"refresh",sync,"btn ghost hg-text")));}}
      finally{busy=false;}
    }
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
