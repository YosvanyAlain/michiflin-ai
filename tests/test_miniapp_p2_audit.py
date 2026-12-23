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
          store.BUDGET=store.usage(true)+10;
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
