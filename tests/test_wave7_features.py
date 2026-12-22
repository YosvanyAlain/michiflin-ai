"""Wave 7 (v6.0.0) verification: AI cleanup, legacy fencing, PDF-default Biblioteca,
in-app PDF/TXT offline reader, Android splash, first-run tour, version changelog, and Help."""
from __future__ import annotations

import io

from pypdf import PdfWriter

from michiflin import __version__, ai, book_library, config, miniapp
from tests.test_webxdc_browser import browser_fixture


def _minimal_pdf_bytes() -> bytes:
    """Create a valid 2-page PDF in memory for offline PDF.js verification."""
    writer = PdfWriter()
    writer.add_blank_page(width=400, height=560)
    writer.add_blank_page(width=400, height=560)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_version_bumped_to_6():
    assert __version__.startswith("6.")


def test_ghmodels_retired_and_nvidia_cohere_supported(monkeypatch):
    monkeypatch.setattr(config, "GITHUB_MODELS_TOKEN", "dummy-token")
    monkeypatch.setattr(config, "ENABLE_RETIRED_GHMODELS", False)
    monkeypatch.setattr(config, "NVIDIA_API_KEY", "nvapi-test")
    monkeypatch.setattr(config, "COHERE_API_KEY", "cohere-test")
    ai.build_registry()
    keys = set(ai._providers.keys())
    assert "ghmodels" not in keys
    assert "nvidia" in keys
    assert "cohere" in keys
    monkeypatch.setattr(config, "ENABLE_RETIRED_GHMODELS", True)
    ai.build_registry()
    assert "ghmodels" in ai._providers


def test_archive_download_prioritizes_pdf_and_preserves_epub_txt(monkeypatch):
    fake_meta = {
        "metadata": {"title": "Sample Book", "mediatype": "texts"},
        "files": [
            {"name": "sample.txt", "format": "Text", "size": "1234", "source": "original"},
            {"name": "sample_ocr.txt", "format": "Text", "size": "1234", "source": "derivative"},
            {"name": "sample.epub", "format": "EPUB", "size": "4567", "source": "original"},
            {"name": "sample.pdf", "format": "Text PDF", "size": "9999", "source": "original"},
            {"name": "sample_bw.pdf", "format": "Text PDF", "size": "8888", "source": "derivative"},
        ],
    }
    monkeypatch.setattr(book_library, "_json", lambda *a, **kw: fake_meta)
    monkeypatch.setattr(book_library, "_paused_reason", lambda *a, **kw: "")
    items = book_library.archive_download("sample_book_123")
    fmts = [x["format"] for x in items]
    assert fmts[0] == "pdf"
    assert {"pdf", "epub", "txt"}.issubset(set(fmts))


def test_legacy_miniapp_handle_hard_blocked(monkeypatch):
    monkeypatch.setattr(config, "MINIAPP_CURRENT_ONLY", True)
    monkeypatch.setattr(config, "REVOKE_LEGACY_MINIAPPS", True)
    replies = []
    monkeypatch.setattr(miniapp, "respond", lambda *a, **kw: replies.append((a, kw)))
    monkeypatch.setattr(miniapp, "_release_allows", lambda *a, **kw: True)
    monkeypatch.setattr(miniapp.access, "bound_allowed", lambda *a, **kw: True)
    monkeypatch.setattr(miniapp, "_verified_binding", lambda *a, **kw: True)
    monkeypatch.setattr(miniapp.admin, "is_allowed", lambda *a, **kw: True)
    monkeypatch.setattr(config, "service_access_allowed", lambda *a, **kw: True)
    monkeypatch.setattr(miniapp.state, "maintenance_active", lambda: False)
    stale_entry = {"chat": 12, "addr": "owner@example.org", "epoch": config.BOT_EPOCH, "build": "oldbuild00"}
    for op in ("hello", "health", "reinstall", "ask"):
        miniapp.handle(999, stale_entry, {"id": f"r-{op}", "op": op, "lang": "es", "args": {}})
    assert replies == []


def test_first_run_tour_appears_once_and_upgrade_changelog_once():
    with browser_fixture("es", {"width": 390, "height": 844}, show_tour=True) as (page, errors):
        # First launch shows interactive tour automatically
        page.locator(".quick-tour").wait_for(state="visible", timeout=5000)
        assert page.locator(".tour-dot").count() == 5
        page.locator(".quick-tour .btn.primary").click()
        assert "2 / 5" in page.locator(".quick-tour").inner_text()
        page.locator(".quick-tour .btn.ghost").first.click()
        page.locator(".quick-tour").wait_for(state="detached", timeout=4000)
        assert page.evaluate("localStorage.getItem('mf.tour_done')") == "true"
        assert page.evaluate("localStorage.getItem('mf.changelog.seen')") == f'"{__version__}:v19"'
        # Reload must NOT show tour or changelog again
        page.reload(wait_until="domcontentloaded")
        page.wait_for_function("window.__michiflinStartupDone === true", timeout=10000)
        page.wait_for_timeout(350)
        assert page.locator(".quick-tour").count() == 0
        assert page.locator(".whatsnew-sheet").count() == 0
        # Simulate returning user upgrading from 5.5.0 -> shows What's new sheet once
        page.evaluate("localStorage.setItem('mf.changelog.seen', JSON.stringify('5.5.0'))")
        page.reload(wait_until="domcontentloaded")
        page.wait_for_function("window.__michiflinStartupDone === true", timeout=10000)
        page.locator(".whatsnew-sheet").wait_for(state="visible", timeout=5000)
        assert __version__ in page.locator(".whatsnew-sheet").inner_text()
        page.locator(".whatsnew-sheet .btn.primary").click()
        page.locator(".whatsnew-sheet").wait_for(state="detached", timeout=4000)
        # Reload again -> silent
        page.reload(wait_until="domcontentloaded")
        page.wait_for_function("window.__michiflinStartupDone === true", timeout=10000)
        page.wait_for_timeout(350)
        assert page.locator(".whatsnew-sheet").count() == 0
        assert errors == []


def test_settings_changelog_and_upgraded_help_search():
    with browser_fixture("es", {"width": 390, "height": 844}) as (page, errors):
        page.evaluate("go('settings')")
        assert page.locator(".settings-tile").count() == 9
        page.locator(".settings-whatsnew").wait_for(state="visible")
        page.locator(".settings-whatsnew").click()
        assert page.locator(".cl-release").count() >= 3
        # The combined history deliberately lists the miniapp before the bot.
        # Check the latest bot in its own filter rather than changing that design.
        assert page.locator(".cl-section-label").count() == 2
        page.evaluate("go('changelog', {tab:'bot'})")
        assert __version__ in page.locator(".cl-release").first.inner_text()
        # Help center with live search
        page.evaluate("go('help')")
        page.locator(".help-search").fill("PDF")
        visible_cards = page.locator("details.help:not([hidden])").count()
        assert 1 <= visible_cards < 8
        assert "Biblioteca" in page.locator("details.help:not([hidden])").first.inner_text()
        page.locator(".help-search").fill("zzzz_no_match_999")
        assert page.locator("details.help:not([hidden])").count() == 0
        assert errors == []


def test_books_catalogue_preserves_all_formats_and_delivers_to_chat_without_reader():
    with browser_fixture("es", {"width": 390, "height": 844}) as (page, errors):
        page.evaluate("""()=>{
          const original=bridge.call.bind(bridge);window.bookActions=[];
          bridge.call=async(op,args,opts)=>{
            if(op==='books')return {books:[{id:'mixed',title:'Manual abierto',authors:['Autor'],downloads:[
              {format:'pdf',url:'https://example.org/book.pdf',token:'v1.fixture.pdf'},{format:'epub',url:'https://example.org/book.epub',token:'v1.fixture.epub'},{format:'txt',url:'https://example.org/book.txt',token:'v1.fixture.txt'}]}],more:false};
            if(op==='action'){bookActions.push(args);return {jobs:[],message:'Queued'};}
            return original(op,args,opts);
          };go('books');
        }""")
        page.get_by_role('searchbox').fill('Manual')
        page.locator('form button[type=submit]').click()
        page.get_by_role('heading',name='Manual abierto',exact=True).wait_for()
        assert page.locator('.book-topics,.book-reader,.book-pdf-canvas,.book-reading').count()==0
        formats=page.get_by_role('combobox',name='Formato de descarga')
        assert formats.locator('option').all_text_contents()==['PDF','EPUB','TXT']
        page.get_by_role('button',name='Recibir archivo',exact=True).click()
        page.wait_for_function('bookActions.length===1')
        assert page.evaluate("bookActions[0].delivery==='chat' && bookActions[0].book_format==='pdf' && bookActions[0].book_token==='v1.fixture.pdf'")
        assert page.evaluate('(async()=> (await BookShelf.all()).length)()')==0
        assert errors==[]
