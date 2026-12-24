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
    const newDivider=h("div",{class:"hg-new-divider",role:"separator","aria-label":say("Mensajes nuevos","New messages")},h("span",{},say("Mensajes nuevos","New messages")));
    function updateJump(){
      const distance=list.scrollHeight-list.scrollTop-list.clientHeight;
      if(!snap?.joined||query||(!unseenCount&&distance<700)){jump.hidden=true;return;}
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
    function avatar(p,large=false){
      const seed=/^[0-9a-f]{24}$/.test(p.avatar||"")?p.avatar:"1234567890abcdef12345678";
      const palette={teal:["#e3efed","#28615b"],blue:["#e5edf6","#355b85"],violet:["#eee8f5","#6b5186"],rose:["#f4e6ec","#8b5268"],amber:["#f2edde","#7b693a"],emerald:["#e4eee6","#3e6c4b"],indigo:["#e8e9f5","#555e91"],slate:["#e7ebee","#536473"]};
      const custom=profileHex(p.color),[bg,ink]=palette[p.color]||[custom+'22',readableNameColor(custom)];
      const words=String(p.alias||"").normalize('NFC').match(/[\p{L}\p{N}]+/gu)||[];
      const initials=(words.length>1?Array.from(words[0])[0]+Array.from(words.at(-1))[0]:Array.from(words[0]||'').slice(0,2).join('')).toLocaleUpperCase(es?'es':'en')||'·';
      const box=h("span",{class:"hg-avatar hg-avatar-monogram"+(large?" hg-avatar-lg":""),"data-color":p.color||"teal","aria-hidden":"true"});
      const NS='http://www.w3.org/2000/svg',svg=document.createElementNS(NS,'svg');svg.setAttribute('viewBox','0 0 100 100');svg.setAttribute('width','100');svg.setAttribute('height','100');
      const rect=document.createElementNS(NS,'rect');for(const [k,v]of Object.entries({width:100,height:100,rx:28,fill:bg}))rect.setAttribute(k,v);
      // The subtle inset outline differentiates identities without decorative artwork.
      const ring=document.createElementNS(NS,'rect');for(const [k,v]of Object.entries({x:3,y:3,width:94,height:94,rx:25,fill:'none',stroke:ink,'stroke-opacity':.08+(parseInt(seed.slice(0,2),16)%10)/100,'stroke-width':1}))ring.setAttribute(k,v);
      const text=document.createElementNS(NS,'text');for(const [k,v]of Object.entries({x:50,y:52,'text-anchor':'middle','dominant-baseline':'middle',fill:ink,'font-size':initials.length>1?36:42,'font-weight':550,'font-family':'system-ui, -apple-system, sans-serif','letter-spacing':'-1.5'}))text.setAttribute(k,v);text.textContent=initials;
      svg.append(rect,ring,text);box.append(svg);return box;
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
      const load=btn(meta.available===false?say('Adjunto no disponible','Attachment unavailable'):meta.name,meta.kind==='image'?'image':meta.kind==='audio'?'audio':'file',async()=>{
        load.disabled=true;
        try{const item=await fetchAttachment(meta);if(!box.isConnected)return;
          if(meta.kind==='image'){const open=()=>sheet(meta.name,h('div',{},h('img',{src:item.url,alt:meta.name,class:'hg-lightbox'}),btn(say('Guardar foto','Save photo'),'downloads',()=>saveFile(item.blob,meta.name),'btn ghost hg-text')));const image=h('button',{type:'button',class:'hg-image-open','aria-label':`${say('Ampliar foto','Enlarge photo')}: ${meta.name}`,onclick:open},h('img',{src:item.url,alt:'',loading:'lazy'}));fill(box,image);}
          else if(meta.kind==='audio')fill(box,h('audio',{src:item.url,controls:true,preload:'metadata'}),h('small',{class:'muted'},meta.name));
          else{const save=btn(say('Guardar archivo','Save file'),'downloads',()=>saveFile(item.blob,meta.name),'btn ghost hg-text');fill(box,h('small',{},meta.name),save);await saveFile(item.blob,meta.name);}
        }catch(e){toast(e.message||'Error','bad');load.disabled=false;}
      },'btn ghost hg-text');load.disabled=meta.available===false;add(box,load,h('small',{class:'muted'},`${Math.ceil(meta.size/1024)} KB`));if(meta.available!==false&&meta.kind!=='file'&&attachmentCache.has(meta.id))queueMicrotask(()=>{if(box.isConnected)load.click();});return box;
    }
    function pollNode(m){
      const p=m.poll,box=h('div',{class:'hg-poll'},h('b',{},p.question));
      p.options.forEach((o,i)=>{const percent=p.total?Math.round(o.count*100/p.total):0;add(box,h('button',{type:'button',class:'hg-poll-option'+(p.mine===i?' is-voted':''),disabled:p.closed,onclick:()=>act({do:'vote',id:m.id,option:i}),'aria-pressed':p.mine===i},h('span',{class:'hg-poll-fill',style:`width:${percent}%`}),h('span',{},p.mine===i?'✓ '+o.text:o.text),h('small',{},`${percent}% · ${o.count}`)));});
      add(box,h('small',{class:'muted'},`${p.total} ${say('votos','votes')} · ${p.closed?say('Cerrada','Closed'):say('Un voto por miembro','One vote per member')}`));return box;
    }
    function reactionsNode(m){const row=h('div',{class:'hg-reactions'});for(const r of m.reactions||[])add(row,h('button',{type:'button',class:'hg-reaction'+(r.mine?' is-mine':''),'aria-pressed':r.mine,'aria-label':`${r.emoji} · ${r.count}`,onclick:()=>act({do:'react',id:m.id,emoji:r.emoji})},r.emoji,h('span',{},String(r.count))));return row;}
    function memberActions(p){
      const body=h('div',{class:'hg-menu'},h('div',{class:'hg-profile-preview'},avatar(p,true),h('div',{},h('b',{'data-color':p.color,class:'hg-author',style:nameStyle(p.color)},p.alias),roleBadge(p))));
      const moderate=(label,action)=>btn(label,'shield',async()=>{if(await confirmBox(label,p.alias,label)){await act({do:'moderate',uid:p.uid,action});closeSheet();modal=false;}},'btn ghost hg-text');
      if((snap.staff||snap.admin)&&p.uid!==snap.me.uid&&p.role!=='admin'&&(snap.admin||p.role!=='moderator')){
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
      for(const p of data.restricted)add(body,h('div',{class:'hg-member'},avatar(p),h('b',{'data-color':p.color,class:'hg-author',style:nameStyle(p.color)},p.alias),btn(p.banned?say('Permitir regresar','Allow rejoining'):say('Quitar silencio','Unmute'),'check',async()=>{await act({do:'moderate',uid:p.uid,action:p.banned?'unban':'unmute'});moderationPanel();},'btn ghost hg-text')));
      sheet(say('Moderación','Moderation'),body);
    }
    async function markRead(){
      if(readBusy||!snap?.joined||query||modal||document.visibilityState==='hidden'||!shell.isConnected||list.scrollHeight-list.scrollTop-list.clientHeight>70)return;
      let seq=0;for(const m of snap.messages)if(m.seq>seq)seq=m.seq;if(seq<=lastRead)return;
      readBusy=true;try{await bridge.call('community',{do:'read',seq},{quiet:true});lastRead=seq;}catch(_){}finally{readBusy=false;}
    }
    function profileEditor(join=false){
      const me=snap.me||{},name=field({type:"text",maxlength:"48",value:me.alias||snap.default_name||"","aria-label":say("Nombre","Name")});
      const colorNames={teal:say('Verde petróleo','Teal'),blue:say('Azul','Blue'),violet:say('Violeta','Violet'),rose:say('Rosa','Rose'),amber:say('Ámbar','Amber'),emerald:say('Esmeralda','Emerald'),indigo:say('Índigo','Indigo'),slate:say('Gris azulado','Slate'),cyan:say('Cian','Cyan'),sky:say('Azul cielo','Sky'),purple:say('Púrpura','Purple'),fuchsia:say('Fucsia','Fuchsia'),pink:say('Rosa intenso','Pink'),red:say('Rojo','Red'),orange:say('Naranja','Orange'),lime:say('Lima','Lime'),green:say('Verde','Green'),copper:say('Cobre','Copper'),ocean:say('Océano','Ocean'),plum:say('Ciruela','Plum'),berry:say('Frambuesa','Berry'),olive:say('Oliva','Olive'),graphite:say('Grafito','Graphite'),sand:say('Arena','Sand')};
      const color=h("select",{"aria-label":say("Color","Color")},...(snap.colors||[]).map(c=>h("option",{value:c,selected:c===(me.color||"teal")},colorNames[c]||c)));
      for(const key of Object.keys(profileColors))if(!Array.from(color.options).some(o=>o.value===key))color.append(h('option',{value:key},colorNames[key]||key));
      if(!Array.from(color.options).some(o=>o.value===me.color)&&/^#[0-9a-f]{6}$/i.test(me.color||''))color.append(h('option',{value:me.color,selected:true},me.color));
      color.classList.add('input','hg-color-select');
      const preview=h('div',{class:'hg-avatar-preview'}),previewName=h('b',{class:'hg-author hg-preview-name'});
      const swatches=h('div',{class:'hg-color-swatches',role:'group','aria-label':say('Paleta de colores','Color palette')});
      const native=h('input',{type:'color',value:profileHex(color.value),'aria-label':say('Color personalizado','Custom color')});
      const hex=field({type:'text',value:profileHex(color.value),maxlength:'7',spellcheck:false,'aria-label':say('Código hexadecimal','Hex color'),pattern:'#[0-9a-fA-F]{6}'});
      const draw=()=>{
        fill(preview,avatar({...me,alias:name.value,color:color.value},true));previewName.textContent=name.value||say('Tu nombre','Your name');previewName.style.color=readableNameColor(color.value);
        native.value=profileHex(color.value);if(document.activeElement!==hex)hex.value=native.value;
        swatches.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.value===color.value)));
      };
      const pick=value=>{if(!Array.from(color.options).some(o=>o.value===value))color.append(h('option',{value},value));color.value=value;hex.value=profileHex(value);hex.setCustomValidity('');draw();};
      for(const [key,value]of Object.entries(profileColors))add(swatches,h('button',{type:'button',class:'hg-color-swatch',style:'--swatch:'+value,'data-value':key,'aria-label':(colorNames[key]||key)+' '+value,title:(colorNames[key]||key)+' '+value,'aria-pressed':String(key===color.value),onclick:()=>pick(key)},icon('check')));
      native.addEventListener('input',()=>pick(native.value));hex.addEventListener('input',()=>{const valid=/^#[0-9a-f]{6}$/i.test(hex.value);hex.setCustomValidity(valid?'':say('Usa # y seis dígitos hexadecimales.','Use # and six hexadecimal digits.'));if(valid)pick(hex.value.toLowerCase());});
      name.addEventListener('input',draw);color.addEventListener('change',draw);draw();
      const body=h('div',{class:'hg-profile'},h('div',{class:'hg-profile-preview'},preview,h('div',{},previewName,h('p',{class:'muted small'},say('Vista previa del nombre y las iniciales. El contraste se ajusta para facilitar la lectura.','Preview your name and initials. Contrast is adjusted for readability.')))),h('label',{},say('Nombre','Name'),name),h('label',{},say('Color del perfil','Profile color'),color),swatches,h('div',{class:'hg-color-custom'},h('label',{},say('Personalizado','Custom'),native),h('label',{},'HEX',hex)));
      const save=btn(say(join?'Unirme':'Guardar',join?'Join':'Save'),'check',async()=>{
        if(!name.value.trim()){name.focus();return;}if(!hex.checkValidity()){hex.reportValidity();return;}save.disabled=true;
        const ok=await act({do:join?'join':'set_profile',alias:name.value,color:color.value});save.disabled=false;
        if(ok){if(!join){modal=false;closeSheet();}toast(say('Perfil guardado','Profile saved'),'ok');}
      },'btn primary hg-text');add(body,save);
      if(join)fill(footer,body);else sheet(say('Mi perfil','My profile'),body);
    }
    function members(){
      const body=h("div",{class:"hg-member-list"});
      const search=field({type:"search",placeholder:say("Buscar miembro","Find a member"),"aria-label":say("Buscar miembro","Find a member")});
      const rows=h("div",{});const draw=()=>fill(rows,...snap.members.filter(p=>p.alias.toLocaleLowerCase().includes(search.value.toLocaleLowerCase())).map(p=>h("div",{class:"hg-member"},avatar(p),h("div",{},h("b",{"data-color":p.color,class:"hg-author",style:nameStyle(p.color)},p.alias),roleBadge(p),h("small",{class:"muted"},p.uid===snap.me.uid?say("Tú","You"):say("Miembro del grupo","Group member")),btn(say('Ver perfil','View profile'),'more',()=>memberActions(p))))));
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
    function closeSearch(refocus=true){
      query="";if(searchInput)searchInput.value="";tools.hidden=true;
      if(searchToggle)searchToggle.setAttribute("aria-expanded","false");
      paint(true);if(refocus&&searchToggle)searchToggle.focus();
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
    function messageMenu(m){
      const own=m.uid===snap.me.uid;
      const body=h("div",{class:"hg-menu"},h("p",{class:"hg-menu-preview"},(m.text||m.poll?.question||m.attachment?.name||"").slice(0,180)),btn(say("Responder","Reply"),"reply",()=>{closeSheet();modal=false;replyTo(m);},"btn ghost hg-text"),btn(say("Copiar texto","Copy text"),"copy",()=>{copyText(m.text);closeSheet();modal=false;},"btn ghost hg-text"));
      const reactionPicker=h('div',{class:'hg-reaction-picker'});
      for(const emoji of snap.reaction_options||['👍','❤️','😂','🎉','😮','🙏'])add(reactionPicker,h('button',{type:'button','aria-label':say('Reaccionar con ','React with ')+emoji,onclick:async()=>{if(await act({do:'react',id:m.id,emoji})){closeSheet();modal=false;}}},emoji));
      body.prepend(reactionPicker);
      if(m.poll&&!m.poll.closed&&(own||snap.staff||snap.admin))add(body,btn(say('Cerrar encuesta','Close poll'),'check',async()=>{if(await act({do:'close_poll',id:m.id})){closeSheet();modal=false;}},'btn ghost hg-text'));
      if(!own)add(body,btn(say('Reportar mensaje','Report message'),'alert',()=>{
        const reason=h('textarea',{maxlength:'240',rows:'3','aria-label':say('Motivo del reporte','Report reason')});
        sheet(say('Reportar a moderación','Report to moderation'),h('div',{class:'hg-profile'},reason,btn(say('Enviar reporte','Send report'),'shield',async()=>{if(await act({do:'report',id:m.id,reason:reason.value})){closeSheet();modal=false;toast(say('Reporte enviado al equipo.','Report sent to staff.'),'ok');}},'btn primary hg-text')));
      },'btn ghost hg-text'));
      if(own&&!m.poll&&(snap.server_time||Date.now()/1000)-m.at<=900)add(body,btn(say("Editar mensaje","Edit message"),"edit",()=>{editing=m;reply=null;input.value=m.text;closeSheet();modal=false;renderContext();if(resizeInput)resizeInput();input.focus();},"btn ghost hg-text"));
      if(snap.staff||snap.admin)add(body,btn(say(snap.pinned===m.id?"Desfijar mensaje":"Fijar mensaje",snap.pinned===m.id?"Unpin message":"Pin message"),"pin",async()=>{if(await act({do:"pin",id:m.id})){closeSheet();modal=false;}},"btn ghost hg-text"));
      if(own||snap.staff||snap.admin)add(body,btn(say("Borrar mensaje","Delete message"),"trash",async()=>{
        closeSheet();modal=false;
        if(await confirmBox(t("delete"),say("Se borrará para todos los miembros.","It will be removed for all members."),t("delete")))await act({do:"delete",id:m.id});
      },"btn ghost hg-text hg-danger"));sheet(m.author.alias,body);
    }
    function cancelContext(){
      if(editing)input.value=draft;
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
        if(pendingAttachment)add(context,h("span",{class:"hg-context-icon"},icon("folder")),
          h("div",{},h("b",{},say("Adjunto listo","Attachment ready")),h("small",{},pendingAttachment.name)),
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
    function makeComposer(){
      context=h("div",{class:"hg-compose-context",hidden:true});contextSig=null;
      counter=h("small",{class:"hg-counter","aria-label":say("Caracteres","Characters")});
      composeStatus=h("small",{class:"hg-compose-status",role:"status"});
      input=h("textarea",{maxlength:"2000",rows:"1",placeholder:(globalThis.innerWidth||1024)<=360?say("Tu mensaje…","Your message…"):say("Escribe un mensaje…","Write a message…"),"aria-label":say("Mensaje","Message")});input.value=draft;
      const resize=()=>{input.style.height="auto";input.style.height=Math.min(input.scrollHeight,140)+"px";};
      resizeInput=resize;
      input.addEventListener("input",()=>{if(!editing){draft=input.value;draftRestored=false;store.set(draftKey,draft);}nonce="";resize();renderContext();});
      input.addEventListener("keydown",e=>{
        if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)){e.preventDefault();composer.requestSubmit();}
        else if(e.key==="Escape"&&(reply||editing||pendingAttachment)){e.preventDefault();cancelContext();}
      });
      send=btn(say("Enviar","Send"),"send",()=>{},"hg-send");send.type="submit";
      attachBtn=btn(say("Adjuntar","Attach"),"plus",attachmentMenu);
      composer=h("form",{class:"hg-compose",onsubmit:async e=>{
        e.preventDefault();if(sending||(!input.value.trim()&&(!pendingAttachment||!!editing)))return;
        sending=true;input.disabled=true;renderContext();
        nonce||=globalThis.crypto?.randomUUID?.()||`${Date.now()}-${Math.random()}`;
        const args=editing?{do:"edit",id:editing.id,text:input.value}:{do:"send",text:input.value,nonce,reply_to:reply?.id||"",...(pendingAttachment?{attachment:pendingAttachment}:{})};
        const wasEditing=!!editing;
        try{const version=++requestVersion,data=await bridge.call("community",args);if(!shell.isConnected)return;
          setOffline(false);
          if(version===requestVersion)snap=data;
          if(!wasEditing){draft="";draftRestored=false;store.set(draftKey,"");}input.value=wasEditing?draft:"";reply=null;editing=null;if(!wasEditing)pendingAttachment=null;nonce="";paint(true,true);resize();
        }catch(err){toast(err.message||say("No enviado. Puedes reintentar.","Not sent. You can retry."),"bad");}
        finally{sending=false;input.disabled=false;renderContext();}
      }},attachBtn,input,send);
      fill(footer,context,composer,h("div",{class:"hg-compose-meta"},composeStatus,counter));
      renderContext();resize();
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
    function messageText(text,needle=""){
      const p=h("p",{}),pattern=/https?:\/\/[^\s<>]+/g;
      let cursor=0;
      for(const match of text.matchAll(pattern)){
        appendHighlighted(p,text.slice(cursor,match.index),needle);
        const raw=match[0],url=raw.replace(/[.,;!?)]+$/g,"");
        try{const parsed=new URL(url);if(parsed.username||parsed.password)throw Error();const link=h("a",{href:parsed.href,target:"_blank",rel:"noopener noreferrer",class:"hg-link"});appendHighlighted(link,url,needle);p.append(link,raw.slice(url.length));}
        catch(_){appendHighlighted(p,raw,needle);}
        cursor=match.index+raw.length;
      }
      appendHighlighted(p,text.slice(cursor),needle);return p;
    }
    function dateLabel(ts){const date=new Date(ts*1000),today=new Date();const day=d=>new Date(d.getFullYear(),d.getMonth(),d.getDate()).getTime();const delta=Math.round((day(today)-day(date))/86400000);return delta===0?say("Hoy","Today"):delta===1?say("Ayer","Yesterday"):date.toLocaleDateString(es?"es":"en",{day:"numeric",month:"long"});}
    // Incremental paint: polling every 10 s must not rebuild the whole
    // conversation. Message nodes are cached by id and reused while the
    // fields that shape them are unchanged (shallow compare, no total
    // snapshot stringify); quoted-message and swipe lookups go through
    // a Map instead of per-message scans. Reused nodes also keep loaded
    // attachments, text selection and focus intact across polls.
    const messageNodes=new Map(),dateNodes=new Map(),nodeById=new Map();
    let headerSig="",pinnedSig="",emptyNode=null,emptySig="",welcomeShown=false,paintedOnce=false,lastSeq=null,lastQuery=null;
    function messageShape(m,own,grouped,quoted,needle=""){
      return {own,grouped,uid:m.uid,at:m.at,text:m.text||"",edited:m.edited_at||0,
        hl:needle&&(m.text||"").toLocaleLowerCase().includes(needle)?needle:"",
        read:own?(m.read_count||0):0,replyTo:m.reply_to||"",
        quoteAlias:quoted?quoted.author.alias:"",quoteText:quoted?(quoted.text||quoted.poll?.question||quoted.attachment?.name||""):"",
        alias:m.author.alias,color:m.author.color||"",role:m.author.role||"",avatar:m.author.avatar||"",
        poll:m.poll?JSON.stringify(m.poll):"",reactions:m.reactions&&m.reactions.length?JSON.stringify(m.reactions):"",
        attachment:m.attachment?[m.attachment.id,m.attachment.name,m.attachment.kind,m.attachment.size,m.attachment.mime,m.attachment.sha256,m.attachment.available===false].join("\u0001"):""};
    }
    function sameShape(a,b){for(const key in a)if(a[key]!==b[key])return false;return true;}
    function buildMessage(m,own,grouped,quoted,needle=""){
      const quote=m.reply_to?h("button",{class:"hg-quote",type:"button","aria-label":say("Ir al mensaje citado de ","Go to quoted message from ")+(quoted?.author.alias||say("mensaje eliminado","deleted message")),onclick:()=>focusMessage(m.reply_to)},h("b",quoted?{style:nameStyle(quoted.author.color)}:{},quoted?.author.alias||say("Mensaje eliminado","Deleted message")),h("span",{},(quoted?.text||quoted?.poll?.question||quoted?.attachment?.name||"—").slice(0,140))):null;
      const actions=btn(say("Acciones del mensaje","Message actions"),"more",()=>messageMenu(node.__message),"hg-icon hg-msg-actions");
      const node=h("article",{class:"hg-message"+(own?" is-mine":"")+(grouped?" is-grouped":""),"data-id":m.id},avatar(m.author),h("div",{class:"hg-bubble"},!grouped?h("div",{class:"hg-author-line"},h("b",{class:"hg-author","data-color":m.author.color,style:nameStyle(m.author.color)},m.author.alias),roleBadge(m.author)):null,quote,m.text?messageText(m.text,needle&&(m.text||"").toLocaleLowerCase().includes(needle)?needle:""):null,m.poll?pollNode(m):null,m.attachment?attachmentNode(m.attachment):null,reactionsNode(m),h("div",{class:"hg-message-meta"},own&&m.read_count?h("small",{class:"hg-read",title:say("Leído por ","Read by ")+m.read_count},icon("check"),String(m.read_count)):null,m.edited_at?h("small",{},say("editado","edited")):null,h("time",{datetime:new Date(m.at*1000).toISOString()},fmtTime(m.at)),actions)));
      node.__message=m;bindReplySwipe(node,m);return node;
    }
    function paint(force=false,scrollBottom=false){
      if(!shell.isConnected)return;
      shell.classList.remove("hg-opening");shell.setAttribute("aria-label",say("Grupo de Ayuda","Help Group"));shell.setAttribute("aria-busy","false");list.setAttribute("role","log");clearTimeout(openingTimer);
      store.set("help-group.joined",!!snap.joined);
      shell.classList.toggle("hg-joined",!!snap.joined);
      if(!snap.joined){
        if(welcomeShown)return;welcomeShown=true;paintedOnce=false;headerSig="";pinnedSig="";
        fill(header,h("span",{class:"hg-group-mark"},icon("chatDots")),h("div",{class:"hg-heading"},h("b",{},say("Grupo de Ayuda","Help Group")),h("small",{},say("La ayuda empieza con una conversación","Help starts with a conversation"))));
        fill(list,h("div",{class:"hg-welcome"},h("span",{class:"hg-welcome-icon"},icon("users")),h("h2",{},say("Un lugar para ayudarnos","A place to help each other")),h("p",{},say("Comparte tus dudas, encuentra respuestas y ayuda a otros miembros.","Ask questions, find answers and help other members."))));
        tools.hidden=true;pinned.hidden=true;offline.hidden=true;jump.hidden=true;composer=null;profileEditor(true);return;
      }
      welcomeShown=false;
      if(!composer||!footer.contains(composer))makeComposer();
      const nextHeaderSig=snap.members.length+"\u0001"+((globalThis.innerWidth||1024)<=360?"narrow":"wide");
      if(nextHeaderSig!==headerSig){headerSig=nextHeaderSig;
        searchToggle=btn(say("Buscar mensajes","Search messages"),"search",toggleSearch);
        searchToggle.setAttribute("aria-expanded",String(!tools.hidden));
        fill(header,h("div",{class:"hg-heading"},h("b",{},(globalThis.innerWidth||1024)<=360?say("Ayuda","Help"):say("Grupo de Ayuda","Help Group")),h("small",{},`${snap.members.length} ${say("miembros","members")}`)),
          searchToggle,btn(say("Miembros","Members"),"users",members),btn(say("Mi perfil","My profile"),"user",()=>profileEditor()),btn(say("Opciones","Options"),"more",groupMenu));}
      if(!searchInput){
        searchInput=field({type:"search",placeholder:say("Buscar en la conversación","Search conversation"),"aria-label":say("Buscar en la conversación","Search conversation"),autocomplete:"off"});
        searchInput.addEventListener("input",()=>{query=searchInput.value;paint(true);});
        searchInput.addEventListener("keydown",e=>{if(e.key==="Escape"){e.preventDefault();closeSearch();}});
        searchCount=h("span",{class:"hg-search-count",role:"status","aria-live":"polite",hidden:true});
        add(tools,h("span",{class:"hg-search-field"},icon("search"),searchInput),searchCount,
          btn(say("Cerrar búsqueda","Close search"),"close",()=>closeSearch()));
      }
      const byId=new Map();let nextMessageSeq=0;
      for(const m of snap.messages||[]){byId.set(m.id,m);if(m.seq>nextMessageSeq)nextMessageSeq=m.seq;}
      const pin=snap.pinned?byId.get(snap.pinned):null;pinned.hidden=!pin;
      const nextPinnedSig=pin?[pin.id,pin.author.alias,pin.text||pin.poll?.question||pin.attachment?.name||""].join("\u0001"):"";
      if(nextPinnedSig!==pinnedSig){pinnedSig=nextPinnedSig;
        if(pin)fill(pinned,h('button',{type:'button',class:'hg-pin-target',onclick:()=>focusMessage(pin.id),'aria-label':say('Ir al mensaje fijado de ','Go to pinned message from ')+pin.author.alias},
          h('span',{class:'hg-pin-icon'},icon('pin')),
          h('span',{class:'hg-pin-body'},h('b',{},say('Mensaje fijado','Pinned message')+' · '+pin.author.alias),
            h('span',{class:'hg-pin-preview'},pin.text||pin.poll?.question||pin.attachment?.name||'')),
          h('span',{class:'hg-pin-chevron'},icon('next'))));}
      // Nothing the list shows can have changed: same server sequence,
      // same filter, same header/pinned signatures handled above.
      if(!force&&paintedOnce&&snap.seq===lastSeq&&query===lastQuery){renderContext();setTimeout(markRead,400);return;}
      const previousLatest=latestMessageSeq,hasNewMessages=nextMessageSeq>previousLatest;
      const initial=!paintedOnce,atBottom=list.scrollHeight-list.scrollTop-list.clientHeight<90,position=list.scrollTop;
      if(initial||scrollBottom||atBottom){unseenCount=0;unseenFrom=0;}
      else if(hasNewMessages&&!query){
        const fresh=(snap.messages||[]).filter(m=>m.seq>previousLatest&&m.uid!==snap.me.uid);
        if(fresh.length){unseenCount+=fresh.length;if(!unseenFrom)unseenFrom=fresh[0].seq;}
      }
      latestMessageSeq=nextMessageSeq;
      paintedOnce=true;lastSeq=snap.seq;lastQuery=query;
      const needle=query.trim().toLocaleLowerCase();
      const filtered=(snap.messages||[]).filter(m=>!needle||`${m.author.alias} ${m.text} ${m.poll?.question||""} ${m.attachment?.name||""}`.toLocaleLowerCase().includes(needle));
      if(searchCount){
        const label=needle?(filtered.length===1?say("1 resultado","1 result"):say(`${filtered.length} resultados`,`${filtered.length} results`)):"";
        if(searchCount.textContent!==label)searchCount.textContent=label;
        searchCount.hidden=!needle;
      }
      const nodes=[];let previousDay="",previous=null,dividerPlaced=false;
      nodeById.clear();
      for(const m of filtered){const day=dateLabel(m.at),own=m.uid===snap.me.uid,grouped=!!(previous&&previous.uid===m.uid&&m.at-previous.at<300&&day===previousDay);
        if(day!==previousDay){let separator=dateNodes.get(day);if(!separator){separator=h("div",{class:"hg-date"},h("span",{},day));dateNodes.set(day,separator);}nodes.push(separator);}
        if(!needle&&unseenFrom&&!dividerPlaced&&m.seq>=unseenFrom){nodes.push(newDivider);dividerPlaced=true;}
        const quoted=m.reply_to?byId.get(m.reply_to):null;
        const shape=messageShape(m,own,grouped,quoted,needle);
        let entry=messageNodes.get(m.id);
        if(!entry||!sameShape(entry.shape,shape)){entry={node:buildMessage(m,own,grouped,quoted,needle),shape};messageNodes.set(m.id,entry);}
        else entry.node.__message=m;
        nodeById.set(m.id,entry.node);nodes.push(entry.node);previous=m;previousDay=day;
      }
      // Drop cache entries for messages the snapshot no longer carries.
      for(const id of messageNodes.keys())if(!byId.has(id))messageNodes.delete(id);
      for(const [day,separator] of dateNodes)if(!nodes.includes(separator))dateNodes.delete(day);
      if(!nodes.length){const sig=query?"search\u0001"+query:"empty";
        if(sig!==emptySig){emptySig=sig;emptyNode=h("div",{class:"hg-empty"},icon(query?"search":"chatDots"),h("b",{},query?say("Sin resultados","No results"):say("Empieza la conversación","Start the conversation")),h("p",{},query?say(`Nada coincide con «${query.trim()}». Prueba otras palabras.`,`Nothing matches "${query.trim()}". Try other words.`):say("Un saludo puede ser el comienzo de una buena ayuda.","A hello can be the start of something helpful.")));}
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
      try{const data=await bridge.call("community",{do:"sync",...(snap?.joined?{since_seq:snap.seq}:{})},{quiet:true});if(version===requestVersion){if(data.unchanged){if(snap)snap.server_time=data.server_time;}else{snap=data;paint();}}shell.classList.remove("hg-offline");setOffline(false);}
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
