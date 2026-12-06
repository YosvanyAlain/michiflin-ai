"""Wave 7 (v6.0.0) verification: AI cleanup, legacy fencing, PDF-default Biblioteca,
in-app PDF/TXT offline reader, Android splash, first-run tour, version changelog, and Help."""
from __future__ import annotations

import base64
import hashlib
import io
from unittest import mock

import pytest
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


def test_books_pdf_default_no_regional_chips_and_inapp_pdf_txt_reader():
    pdf_bytes = _minimal_pdf_bytes()
    pdf_meta = {
        "b64": base64.b64encode(pdf_bytes).decode("ascii"),
        "size": len(pdf_bytes),
        "sha": hashlib.sha256(pdf_bytes).hexdigest(),
    }
    txt_bytes = "Capítulo 1\n\nÉrase una vez un lector sin conexión en Michiflin AI.".encode("utf-8")
    txt_meta = {
        "b64": base64.b64encode(txt_bytes).decode("ascii"),
        "size": len(txt_bytes),
        "sha": hashlib.sha256(txt_bytes).hexdigest(),
    }
    with browser_fixture("es", {"width": 390, "height": 844}) as (page, errors):
        page.evaluate("go('books')")
        page.locator(".book-search-panel").wait_for(state="visible")
        # No regional/default topic chips at all
        assert page.locator(".book-topics").count() == 0
        panel_text = page.locator(".book-search-panel").inner_text()
        for banned in ("Historia de Cuba", "José Martí", "Don Quijote"):
            assert banned not in panel_text
        # Format picker defaults to PDF
        fmt_val = page.locator("select[aria-label='Formato preferido']").input_value()
        assert fmt_val == "pdf"
        # Mock mixed catalogue search (PDF + EPUB + TXT)
        page.evaluate("""({pdfMeta, txtMeta}) => {
          const origCall = bridge.call.bind(bridge);
          bridge.call = async (op, args) => {
            if (op === 'books' && args.do === 'search') {
              return {
                books: [
                  { id: 'b-epub', title: 'Novela Solo EPUB', authors: ['Autor E'], source: 'gutenberg', year: 1920,
                    downloads: [{ format: 'epub', url: 'https://example.org/e.epub' }] },
                  { id: 'b-pdf', title: 'Manual Abierto PDF', authors: ['Autor P'], source: 'openalex', year: 2025,
                    downloads: [
                      { format: 'txt', url: 'https://example.org/p.txt' },
                      { format: 'pdf', url: 'https://example.org/p.pdf' },
                    ] },
                  { id: 'b-txt', title: 'Cuento Solo TXT', authors: ['Autor T'], source: 'gutenberg', year: 1910,
                    downloads: [{ format: 'txt', url: 'https://example.org/t.txt' }] },
                ],
                more: false, unavailable: []
              };
            }
            if (op === 'books' && args.do === 'original_start') {
              const m = args.format === 'pdf' ? pdfMeta : txtMeta;
              return { transfer: 'tx-' + args.format, format: args.format, size: m.size, sha256: m.sha, count: 1, index: 0, data: m.b64 };
            }
            if (op === 'books' && args.do === 'original_close') return { ok: true };
            return origCall(op, args);
          };
        }""", {"pdfMeta": pdf_meta, "txtMeta": txt_meta})
        page.locator(".book-search-row input[type='search']").fill("test")
        page.locator(".book-search-row .btn.primary").click()
        # Only PDF shown by default + 1-tap toggle for the 2 EPUB/TXT books
        page.get_by_text("Manual Abierto PDF", exact=True).wait_for()
        assert page.get_by_text("Novela Solo EPUB", exact=True).count() == 0
        assert page.locator(".book-alt-fmt-btn").is_visible()
        # Download PDF book (PDF is preselected in picker!)
        page.locator(".book-card .book-actions .btn.primary").first.click()
        page.get_by_role("button", name="Guardado", exact=True).wait_for(timeout=10000)
        # Switch filter to TXT -> shows TXT book, download it too
        page.locator("select[aria-label='Formato preferido']").select_option("txt")
        page.get_by_text("Cuento Solo TXT", exact=True).wait_for()
        page.locator(".book-card").filter(has_text="Cuento Solo TXT").locator(".book-actions .btn.primary").click()
        page.locator(".book-card").filter(has_text="Cuento Solo TXT").get_by_role("button", name="Guardado", exact=True).wait_for(timeout=10000)
        # Open Mi biblioteca -> tap Leer on PDF -> renders PDF.js canvas + supports tones
        page.locator('[data-key="saved"]').click()
        page.locator(".book-card").filter(has_text="Manual Abierto PDF").get_by_role("button", name="Leer", exact=True).click()
        page.locator(".book-pdf-canvas").wait_for(state="visible", timeout=15000)
        page.wait_for_function("() => { const c = document.querySelector('.book-pdf-canvas'); return c && c.width > 50 && c.height > 50; }", timeout=15000)
        assert "Página 1 / 2" in page.locator(".book-file-page").inner_text()
        # Return to library & open TXT in built-in reader
        page.get_by_role("button", name="Mi biblioteca").click()
        page.locator(".book-card").filter(has_text="Cuento Solo TXT").get_by_role("button", name="Leer", exact=True).click()
        page.locator(".book-reading").wait_for(state="visible", timeout=5000)
        assert "lector sin conexión" in page.locator(".book-reading").inner_text()
        assert errors == []
