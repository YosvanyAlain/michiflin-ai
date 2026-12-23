"""Fase B (P2) de la auditoría de la miniapp 2026-12-23: regresiones.

Static checks run anywhere; browser checks use the shared Playwright
fixture and skip where no browser is installed (this VM).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "webxdc"


def read(rel):
    return (APP / rel).read_text()


CORE = read("core.js")


# --- P2-9: persisted resend copy is an allowlist ---------------------------

def test_resend_persist_allowlist_excludes_free_text_ops():
    block = re.search(r"const RESEND_PERSIST = \{(.*?)\n\};", CORE, re.S).group(1)
    ops = set(re.findall(r"(?:^|[\s{,])(\w+):", block))
    for sensitive in ("ask", "code", "command", "search", "youtube_search",
                      "music_search", "read", "translate", "image", "action",
                      "tool", "filekit", "admin", "community", "owner_only",
                      "invitacion", "maintenance_notice"):
        assert sensitive not in ops, sensitive
    # No allowlisted argument may carry free text / URLs / secrets.
    for arg in ("text", "q", "url", "prompt", "pin", "sealed",
                "book_token", "city", "files", "arg"):
        assert f'"{arg}"' not in block, arg
    assert "persistableRequest(op, args)" in CORE
    assert "p: persistable ? payload : null" in CORE
    # Same-session retries keep working from the in-memory copy.
    assert "this.copies.set(id, payload)" in CORE
    assert "meta.p || this.copies.get(id)" in CORE


def test_pending_ctx_is_scrubbed_and_legacy_copies_purged():
    assert "ctx: scrubCtx(ctx)" in CORE
    assert "validPersistedPayload(meta)" in CORE
    # Legacy intent hashes (no op marker) are purged, not kept checkable.
    assert "RESEND_PERSIST, meta.op" in CORE
    scrub = re.search(r"function scrubCtx\(ctx\) \{(.*?)\n\}", CORE, re.S).group(1)
    for field in ("prompt", "key"):
        assert f'"{field}"' not in scrub


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_free_text_payload_never_persisted_but_resends_in_session(engine):
    from tests.test_webxdc_browser import browser_fixture
    with browser_fixture("es", {"width": 390, "height": 844}, engine=engine, touch=True) as (page, errors):
        page.wait_for_function("cache.at>0&&!syncing&&Object.keys(bridge.pending()).length===0")
        page.locator("#splash").wait_for(state="detached", timeout=8000)
        result = page.evaluate("""()=>{window.__delay=60000;
          const askId=bridge.request('ask',{text:'secreto sintético',history:[['user','antes']]},{space:'agent',prompt:'secreto sintético'}).id;
          const ratesId=bridge.request('rates',{}).id;
          const queueId=bridge.request('queue',{do:'resend',id:'job-1'}).id;
          const urlQueueId=bridge.request('queue',{do:'add',url:'https://example.com/secreto'}).id;
          const stored=localStorage.getItem('mf.pending')||'';
          const intents=localStorage.getItem('mf.intents')||'';
          return {askId,ratesId,queueId,urlQueueId,stored,intents,
            askCopy:!!bridge.pending()[askId]?.p, ratesCopy:!!bridge.pending()[ratesId]?.p,
            queueCopy:!!bridge.pending()[queueId]?.p, urlQueueCopy:!!bridge.pending()[urlQueueId]?.p,
            resent:bridge.resend(askId)};}""")
        assert not result["askCopy"] and result["ratesCopy"]
        assert result["queueCopy"] and not result["urlQueueCopy"]
        assert "secreto" not in result["stored"]
        assert "secreto" not in result["intents"]
        assert result["resent"]
        sends = page.evaluate("window.__sentUpdates.filter(x=>x.payload?.op==='ask').map(x=>x.payload)")
        assert len(sends) == 2 and sends[0]["id"] == sends[1]["id"] == result["askId"]
        assert sends[0]["nonce"] == sends[1]["nonce"]
        assert errors == []


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_legacy_pending_copy_and_intent_hash_purged_on_read(engine):
    from tests.test_webxdc_browser import browser_fixture
    with browser_fixture("es", {"width": 390, "height": 844}, engine=engine, touch=True) as (page, errors):
        page.wait_for_function("cache.at>0&&!syncing&&Object.keys(bridge.pending()).length===0")
        page.locator("#splash").wait_for(state="detached", timeout=8000)
        page.evaluate("""()=>{const now=Date.now();
          store.set('pending',{legacy1:{op:'ask',ctx:{space:'agent',prompt:'viejo secreto',key:'ask{"text":"viejo"}'},
            ts:now,sent:now,tries:0,ack:0,intent:'abc123',
            p:{t:'req',id:'legacy1',op:'ask',args:{text:'viejo secreto'}}}});
          store.set('intents',{abc123:{nonce:'n'.repeat(32),ts:now}});
          bridge._intentsScrubbed=false;}""")
        page.evaluate("bridge.pending()")
        stored = page.evaluate("localStorage.getItem('mf.pending')||''")
        intents = page.evaluate("localStorage.getItem('mf.intents')||''")
        assert "viejo" not in stored and "abc123" not in stored
        assert "abc123" not in intents
        assert errors == []


# --- P2-12: global storage budget ------------------------------------------

def test_storage_budget_prunes_disposable_and_protects_critical():
    assert "BUDGET: 4500000" in CORE
    assert "_pruneDisposable" in CORE and '"resultCache"' in CORE
    assert "_critical(key)" in CORE
    for key in ("pending", "notices", "coder", "img.pending"):
        assert f'"{key}"' in CORE
    assert 'key.startsWith("chat.")' in CORE
    # Failure toasts are throttled so drafts cannot spam on every keystroke.
    assert "_toastAt" in CORE
    app = read("app.js")
    assert "keep.length > 250" in app  # unread notices capped
    assert "storage_usage" in app
    for lang in ("es", "en"):
        table = read(f"i18n/{lang}.js")
        for key in ("storage_budget", "storage_near_full", "storage_usage"):
            assert re.search(rf"^\s+{key}:", table, re.M), (lang, key)


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_storage_budget_refuses_noncritical_and_prunes_cache(engine):
    from tests.test_webxdc_browser import browser_fixture
    with browser_fixture("es", {"width": 390, "height": 844}, engine=engine, touch=True) as (page, errors):
        page.wait_for_function("cache.at>0&&!syncing&&Object.keys(bridge.pending()).length===0")
        page.locator("#splash").wait_for(state="detached", timeout=8000)
        result = page.evaluate("""()=>{store.set('resultCache',{blob:'x'.repeat(200000)});
          store.BUDGET=store.usage(true)+1000;
          const savedAfterPrune=store.set('recent',[{q:'y'.repeat(5000)}]);
          const pruned=localStorage.getItem('mf.resultCache')===null;
          store.BUDGET=store.usage(true)-20000;
          const refused=store.set('visited',[{url:'z'.repeat(5000)}]);
          const critical=store.set('notices',store.get('notices',[]));
          return {savedAfterPrune,pruned,refused,critical};}""")
        assert result["savedAfterPrune"] and result["pruned"]
        assert result["refused"] is False and result["critical"]
        assert page.get_by_text("Almacenamiento local casi lleno", exact=False).count() >= 1
        assert errors == []


# --- P2-10: CSP without unsafe-inline for scripts --------------------------

def test_csp_scripts_self_only_and_boot_external():
    html = read("index.html")
    meta = re.search(r'http-equiv="Content-Security-Policy" content="([^"]+)"', html).group(1)
    directives = {part.split()[0]: part.split()[1:] for part in meta.split(";") if part.split()}
    assert directives["script-src"] == ["'self'"]
    assert "<script>" not in html  # no inline script blocks at all
    assert not re.search(r"\son\w+=", html)  # no inline event handlers
    for name in ("boot-theme.js", "boot-recovery.js", "boot-paint.js", "boot-lang.js"):
        assert f'<script src="{name}"></script>' in html
        assert (APP / name).exists()
    miniapp = (ROOT / "michiflin" / "miniapp.py").read_text()
    for name in ("boot-theme.js", "boot-recovery.js", "boot-paint.js", "boot-lang.js"):
        assert f'"{name}"' in miniapp  # shipped in the package


def test_boot_with_production_csp_and_inline_injection_blocked():
    """Serve the real document (CSP intact) with an external webxdc stub."""
    import functools
    import http.server
    import shutil
    import tempfile
    import threading

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        pytest.skip("playwright is not installed")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(APP, root, dirs_exist_ok=True)
        (root / "webxdc.js").write_text(
            "window.webxdc={selfAddr:'a@example.org',selfName:'A',"
            "sendUpdateInterval:1000,sendUpdateMaxSize:128000,"
            "setUpdateListener(){},sendUpdate(){}};")
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        errors = []
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(args=["--no-sandbox"])
                page = browser.new_page()
                page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
                page.goto(f"http://127.0.0.1:{server.server_address[1]}/index.html")
                page.wait_for_function("window.__michiflinBootReady===true", timeout=10000)
                page.evaluate("""()=>{const s=document.createElement('script');
                  s.textContent='window.__inlineRan=true';document.head.appendChild(s);
                  const d=document.createElement('div');
                  d.setAttribute('onclick','window.__inlineRan=true');d.click();}""")
                page.wait_for_timeout(300)
                assert page.evaluate("window.__inlineRan") is None
                browser.close()
        finally:
            server.shutdown()
        assert not [e for e in errors if "Content Security Policy" in e and "boot" in e], errors


# --- P2-11: reader sanitizer allowlist + adversarial fuzzing ---------------

def test_sanitizer_is_allowlist_by_construction():
    assert "SANITIZE_TAGS" in CORE and "SANITIZE_DROP" in CORE
    body = re.search(r"function sanitize\(html, hooks\) \{(.*?)\n\}\n", CORE, re.S).group(1)
    assert "importNode" not in body  # parsed tree is never adopted wholesale
    assert "innerHTML" not in body
    assert "sanitizeUrl" in body
    # data-card survives only as the exact card marker the CSS uses.
    assert 'getAttribute("data-card") === "1"' in body


SANITIZER_VECTORS = [
    "<script>window.__xss=1</script><p>ok</p>",
    "<img src=x onerror=window.__xss=1>",
    "<svg><animate onbegin=window.__xss=1></animate></svg><p>ok</p>",
    "<math><mtext><script>window.__xss=1</script></mtext></math>",
    "<a href='javascript:window.__xss=1'>x</a>",
    "<a href='java\tscript:window.__xss=1'>x</a>",
    "<a href=' &#14; javascript:window.__xss=1'>x</a>",
    "<a href='data:text/html,<script>window.__xss=1</script>'>x</a>",
    "<a href='vbscript:msgbox'>x</a>",
    "<iframe srcdoc='<script>parent.__xss=1</script>'></iframe>",
    "<form><button formaction='javascript:window.__xss=1'>x</button></form>",
    "<details open ontoggle=window.__xss=1><summary>x</summary>y</details>",
    "<body background='javascript:window.__xss=1'><p>ok</p>",
    "<table background='x'><tr><td style='xss:expression(window.__xss=1)'>c</td></tr></table>",
    "<img src='data:image/svg+xml,<svg onload=window.__xss=1></svg>'>",
    "<img src='https://tracker.example/pixel.gif'>",
    "<a href='https://example.com' onclick='window.__xss=1' ping='https://tracker.example'>ok</a>",
    "<noscript><p title='</noscript><img src=x onerror=window.__xss=1>'>",
    "<template><img src=x onerror=window.__xss=1></template><p>ok</p>",
    "<math><annotation-xml encoding='text/html'><script>window.__xss=1</script></annotation-xml></math>",
    "<svg><a xlink:href='javascript:window.__xss=1'><text>x</text></a></svg>",
    "<div id='x' name='y' class='z' style='color:red' is='x-evil'><p>ok</p></div>",
    "<object data='data:text/html,<script>window.__xss=1</script>'></object>",
    "<embed src='data:text/html,<script>window.__xss=1</script>'>",
    "<video><source onerror=window.__xss=1></video>",
    "<audio src=x onerror=window.__xss=1></audio>",
    "<input autofocus onfocus=window.__xss=1>",
    "<select><style><img src=x onerror=window.__xss=1></style></select>",
    "<a href='mailto:?body=/admin secreto'>x</a>",
    "<article data-card='1' onclick='window.__xss=1'><a href='https://example.com'><h3>T</h3></a></article>",
    "<p title='x' data-card='1'>ok</p>",
    "<unknown-tag onclick='window.__xss=1'><p>kept</p></unknown-tag>",
    "<!-- comment --><p>ok</p><?php window.__xss=1 ?>",
    "<a href='HTTPS://EXAMPLE.COM/path'>ok</a>",
    "<img src='data:image/png;base64,iVBORw0KGgo=' alt='dot'>",
]


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_sanitizer_adversarial_corpus(engine):
    from tests.test_webxdc_browser import browser_fixture
    with browser_fixture("es", {"width": 390, "height": 844}, engine=engine, touch=True) as (page, errors):
        page.wait_for_function("cache.at>0&&!syncing")
        page.locator("#splash").wait_for(state="detached", timeout=8000)
        result = page.evaluate("""vectors=>{
          const allowed=new Set(('p br hr h1 h2 h3 h4 h5 h6 ul ol li dl dt dd table thead tbody tfoot tr td th caption colgroup col blockquote pre code em strong b i u s small sub sup mark abbr cite q span div section article header footer main figure figcaption img a time address details summary').split(' '));
          const allowedAttrs=new Set(['class','role','tabindex','title','alt','src','width','height','colspan','rowspan','span','start','value','datetime','data-card']);
          const problems=[]; const hrefs=[];
          for (const vector of vectors) {
            const node=sanitize(vector,{href:(href)=>hrefs.push(href)});
            document.body.append(node);
            node.querySelectorAll('a').forEach(a=>a.click());
            for (const el of node.querySelectorAll('*')) {
              if (!allowed.has(el.tagName.toLowerCase())) problems.push('tag:'+el.tagName+':'+vector);
              for (const attr of el.attributes) {
                if (!allowedAttrs.has(attr.name)) problems.push('attr:'+attr.name+':'+vector);
                if (/^on/i.test(attr.name)) problems.push('handler:'+attr.name);
              }
              if (el.tagName==='IMG' && !/^data:image\\/(png|jpe?g|gif|webp|avif|bmp)[;,]/i.test(el.getAttribute('src')||''))
                problems.push('img-src:'+el.getAttribute('src'));
              if (el.hasAttribute('href')) problems.push('href-kept:'+vector);
            }
            node.remove();
          }
          return {problems,hrefs,xss:window.__xss||null};
        }""", SANITIZER_VECTORS)
        assert result["problems"] == []
        assert result["xss"] is None
        for href in result["hrefs"]:
            assert re.match(r"(https?://|mailto:|#)", href, re.I), href
        # Benign structure survives.
        kept = page.evaluate("""()=>{const n=sanitize(
          '<article data-card="1"><a href="https://example.com"><h3>Título</h3></a></article>'+
          '<table><tr><td colspan="2">celda</td></tr></table>'+
          '<img src="data:image/png;base64,iVBORw0KGgo=" alt="punto">',{href(){}});
          return {card:!!n.querySelector('article[data-card="1"]'),title:n.querySelector('h3')?.textContent,
            cell:n.querySelector('td')?.getAttribute('colspan'),img:!!n.querySelector('img')};}""")
        assert kept == {"card": True, "title": "Título", "cell": "2", "img": True}
        assert errors == []


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_sanitizer_mutation_fuzz(engine):
    """Deterministic mutations of tag/attr/scheme fragments; invariants hold."""
    from tests.test_webxdc_browser import browser_fixture
    with browser_fixture("es", {"width": 390, "height": 844}, engine=engine, touch=True) as (page, errors):
        page.wait_for_function("cache.at>0&&!syncing")
        page.locator("#splash").wait_for(state="detached", timeout=8000)
        result = page.evaluate("""()=>{
          let seed=123456789;
          const rnd=()=>{seed=(seed*1103515245+12345)%2147483648;return seed/2147483648;};
          const pick=(list)=>list[Math.floor(rnd()*list.length)];
          const tags=['script','svg','math','img','a','p','div','iframe','form','details','template','noscript','unknown','table','video','object','button','input'];
          const attrs=['onerror=window.__xss=1','onclick=window.__xss=1','href="javascript:window.__xss=1"',
            'href="https://example.com"','src=x','src="data:image/svg+xml,<svg onload=1>"','style="color:red"',
            'id=x','title="t"','data-card="1"','formaction="javascript:1"','xlink:href="javascript:1"'];
          const problems=[];
          for (let i=0;i<600;i++) {
            let html='';
            for (let j=0;j<4;j++) {
              const tag=pick(tags);
              html+='<'+tag+' '+pick(attrs)+' '+pick(attrs)+'>texto</'+tag+'>';
            }
            const node=sanitize(html,{href(){}});
            document.body.append(node);
            for (const el of node.querySelectorAll('*')) {
              for (const attr of el.attributes)
                if (/^on/i.test(attr.name)||attr.name==='href'||attr.name==='style'||attr.name==='id')
                  problems.push(attr.name+':'+html);
              if (['SCRIPT','IFRAME','FORM','OBJECT','VIDEO','BUTTON','INPUT','SVG','MATH','TEMPLATE'].includes(el.tagName))
                problems.push('tag:'+el.tagName+':'+html);
            }
            node.remove();
            if (window.__xss) { problems.push('xss:'+html); break; }
          }
          return {problems:problems.slice(0,5),xss:window.__xss||null};
        }""")
        assert result == {"problems": [], "xss": None}
        assert errors == []


# --- P2-17: response schemas, sendUpdate failures, global recovery ---------

def test_response_schemas_and_uniform_send_failure():
    assert "RESPONSE_FIELDS" in CORE and "validAnswer" in CORE
    assert 'answer = { re: answer.re, ok: false, error: t("bad_answer") }' in CORE
    assert "send(payload)" in CORE
    # No direct sendUpdate call sites outside the uniform helper.
    assert CORE.count("window.webxdc.sendUpdate(") == 1
    assert 'addEventListener("error"' in CORE
    assert 'addEventListener("unhandledrejection"' in CORE
    for lang in ("es", "en"):
        table = read(f"i18n/{lang}.js")
        for key in ("send_failed", "app_error_recovered"):
            assert re.search(rf"^\s+{key}:", table, re.M), (lang, key)


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_malformed_answers_fail_as_bad_answer(engine):
    from tests.test_webxdc_browser import browser_fixture
    from tests.test_notice_viewport import deliver
    with browser_fixture("es", {"width": 390, "height": 844}, engine=engine, touch=True) as (page, errors):
        page.wait_for_function("cache.at>0&&!syncing&&Object.keys(bridge.pending()).length===0")
        page.locator("#splash").wait_for(state="detached", timeout=8000)
        page.evaluate("window.__delay=60000")
        # ask answer without text, search answer with wrong results type,
        # and a truthy-but-not-boolean ok must all settle as errors.
        ids = page.evaluate("""()=>{window.__outcomes=[];
          const track=r=>{r.promise.then(()=>window.__outcomes.push('ok'),
            e=>window.__outcomes.push(e.message));return r.id;};
          return [track(bridge.request('ask',{text:'x'},{space:'agent'})),
            track(bridge.request('search',{q:'x'})), track(bridge.request('rates',{}))];}""")
        deliver(page, ids[0], {"actions": []})
        deliver(page, ids[1], {"results": "nope"})
        page.evaluate("""id=>bridge.receive({serial:++window.__serial,
          payload:{t:'res',re:id,ok:'yes',data:{rates:{USD:1}}}})""", ids[2])
        page.wait_for_function("Object.keys(bridge.pending()).length===0 && window.__outcomes.length===3")
        outcomes = page.evaluate("window.__outcomes")
        assert all("incompleta" in text for text in outcomes), outcomes
        assert errors == []


@pytest.mark.parametrize("engine", ["chromium", "webkit"])
def test_sync_sendupdate_failure_settles_and_keeps_nonce(engine):
    from tests.test_webxdc_browser import browser_fixture
    with browser_fixture("es", {"width": 390, "height": 844}, engine=engine, touch=True) as (page, errors):
        page.wait_for_function("cache.at>0&&!syncing&&Object.keys(bridge.pending()).length===0")
        page.locator("#splash").wait_for(state="detached", timeout=8000)
        result = page.evaluate("""async()=>{window.__delay=60000;
          const original=window.webxdc.sendUpdate;
          let attempts=0; const attempted=[];
          window.webxdc.sendUpdate=(update)=>{attempts++; attempted.push(update.payload);
            if(attempts===1) throw new Error('host gone');
            return original(update);};
          const first=bridge.request('queue',{do:'cancel',id:'job-9'});
          const firstError=await first.promise.then(()=>'ok',e=>e.message);
          const pendingAfter=Object.keys(bridge.pending()).length;
          const second=bridge.request('queue',{do:'cancel',id:'job-9'});
          const sends=window.__sentUpdates.filter(x=>x.payload?.op==='queue').map(x=>x.payload);
          window.webxdc.sendUpdate=original;
          return {firstError,pendingAfter,secondId:second.id,
            nonceKept:attempted.length===2&&attempted[0].nonce===attempted[1].nonce};
        }""")
        assert "No se pudo enviar" in result["firstError"]
        assert result["pendingAfter"] == 0 and result["secondId"]
        assert result["nonceKept"]
        assert page.get_by_text("No se pudo enviar la solicitud", exact=False).count() >= 1
        assert errors == []


def test_result_pending_checks_memory_context_not_only_storage():
    """scrubCtx() drops ctx.key from the persisted pending row (P2-9), so
    resultPending must consult bridge.ctxs; storage alone never matched
    and returning to a pending page repeated the request (CI 2026-12-23)."""
    app = read("app.js")
    block = re.search(r"function resultPending\(key\) \{(.*?)\n\}", app, re.S).group(1)
    assert "bridge.ctxs.values()" in block
    assert "bridge.pending()" in block


def test_pending_target_uses_memory_context_for_free_text_params():
    """scrubCtx() drops free-text target params (a YouTube query) from the
    persisted row; shortcut routing must use bridge.ctxs in-session or it
    reopens an empty page (CI 2026-12-23, badged youtube shortcut)."""
    app = read("app.js")
    block = re.search(r"function pendingTarget\(meta, rid\) \{(.*?)\n\}", app, re.S).group(1)
    assert "bridge.ctxs.get(rid)" in block
    assert "pendingTarget(meta, rid)" in app
