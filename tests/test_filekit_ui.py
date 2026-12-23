"""Visual and integration tests of the kit using synthetic data, not a live bot."""
import io
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from michiflin import config, filekit, filekit_rar_native, filekit_transfer
from tests.test_webxdc_browser import browser_fixture, screenshot_if_requested, sync_playwright


def without_purpose_names(value):
    """Copy sent payloads with envelope purpose names removed.

    Purposes such as ``rar-list-password`` legitimately contain the word
    password; the leak check must still catch the password value itself
    anywhere else in the traffic.
    """
    if isinstance(value, dict):
        return {key: without_purpose_names(item) for key, item in value.items()
                if key != "purpose"}
    if isinstance(value, list):
        return [without_purpose_names(item) for item in value]
    return value


class PurposeScrubTests(unittest.TestCase):
    def test_purpose_names_do_not_mask_a_leaked_password(self):
        sent = [{"args": {"secret": {"purpose": "rar-list-password",
                                      "ciphertext": "abc"}}}]
        self.assertNotIn("password", str(without_purpose_names(sent)))
        leaked = [{"args": {"secret": {"purpose": "rar-list-password"},
                            "note": "password"}}]
        self.assertIn("password", str(without_purpose_names(leaked)))


def wait_for_sheet_focus(page):
    # openSheet schedules initial focus in requestAnimationFrame. WebKit can
    # otherwise move focus away in the middle of fill(), losing typed input.
    page.wait_for_function("document.querySelector('#sheet')?.classList.contains('open')")
    page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")


@unittest.skipUnless(sync_playwright, "playwright is not installed")
class FileKitUiTests(unittest.TestCase):



    def test_remote_numbered_parts_join_stream_and_hash_are_private(self):
        engines = ["chromium"] + (["webkit"] if os.environ.get("MICHIFLIN_WEBKIT_TESTS") == "1" else [])
        for engine in engines:
            with self.subTest(engine=engine), tempfile.TemporaryDirectory(prefix="filekit-ui-join-") as temporary, \
                 mock.patch.object(config, "JOB_ROOT", Path(temporary) / "jobs"), mock.patch.object(config, "MIN_FREE_DISK_BYTES", 0):
                space = filekit.Workspace("owner@example.org")
                space.put("", [{"path": "copia.rar.001", "source": io.BytesIO(b"uno")},
                               {"path": "copia.rar.002", "source": io.BytesIO(b"dos")},
                               {"path": "copia.rar.003", "source": io.BytesIO(b"tres")}])
                digest = hashlib.sha256(b"unodostres").hexdigest()
                with browser_fixture("es", {"width": 390, "height": 844}, real_filekit=True, engine=engine) as (page, errors):
                    page.locator('.tab[data-tab="downloads"]:visible').click()
                    page.locator('[role=radio][data-key=kit]').click()
                    page.wait_for_selector('[data-kit-path="/copia.rar.001"]')
                    page.locator('[data-kit-action=select-folder]').check()
                    page.locator('[data-kit-action=join-selected]').click()
                    page.locator('#sheet input[placeholder*="SHA-256"]').fill(digest)
                    page.locator('[data-kit-action=run-remote-join]').click()
                    page.wait_for_selector('[data-kit-path="/copia.rar"]', timeout=30000)
                    self.assertEqual(space.content('/copia.rar')[1].read_bytes(), b'unodostres')
                    self.assertEqual(space.content('/copia.rar.001')[1].read_bytes(), b'uno')
                    sent = str(page.evaluate("window.__sentUpdates.map(x=>x.payload).filter(p=>p?.op==='filekit')"))
                    self.assertNotIn(digest, sent)
                    self.assertEqual(errors, [])

    def test_fast_rar_reply_keeps_selector_open_on_existing_app(self):
        # A very fast backend used to open the new selector before the old
        # sheet's 220 ms close timer, which then erased the new sheet.
        listing = {"version": "synthetic", "entries": [{"type": "file", "path": "b.txt", "size": 1}], "solid": False}
        with tempfile.TemporaryDirectory(prefix="filekit-ui-rar-fast-") as temporary, \
             mock.patch.object(config, "JOB_ROOT", Path(temporary) / "jobs"), \
             mock.patch.object(config, "MIN_FREE_DISK_BYTES", 0), \
             mock.patch.object(filekit_rar_native, "available", return_value=True), \
             mock.patch.object(filekit_rar_native, "inspect", return_value=listing):
            space = filekit.Workspace("owner@example.org")
            space.put("", [{"path": "rapido.rar", "source": io.BytesIO(b"synthetic")}])
            with browser_fixture("es", {"width": 390, "height": 844}, real_filekit=True) as (page, errors):
                page.locator('.tab[data-tab="downloads"]:visible').click()
                page.locator('[role=radio][data-key=kit]').click()
                page.wait_for_selector('[data-kit-path="/rapido.rar"]')
                page.locator('[data-kit-path="/rapido.rar"] input').check()
                page.locator('[data-kit-action=archive-extract]').click()
                page.locator('[data-kit-action=run-archive]').click()
                page.wait_for_selector('[data-rar-member="b.txt"]', timeout=30000)
                page.wait_for_timeout(300)  # prove the preceding close timer did not remove it
                page.locator('[data-rar-member="b.txt"]').check()
                self.assertFalse(page.locator('[data-kit-action=rar-extract-selected]').is_disabled())
                self.assertEqual(errors, [])

    @unittest.skipUnless(os.environ.get("MICHIFLIN_SANDBOX_TESTS") == "1" and filekit_rar_native.available(), "native RAR sandbox required")
    def test_remote_rar_selection_and_encrypted_bridge(self):
        engines = ["chromium"] + (["webkit"] if os.environ.get("MICHIFLIN_WEBKIT_TESTS") == "1" else [])
        for language, engine in ((language, engine) for language in ("es", "en") for engine in engines):
            with self.subTest(language=language, engine=engine), tempfile.TemporaryDirectory(prefix="filekit-ui-rar-") as temporary, \
                 mock.patch.object(config, "JOB_ROOT", Path(temporary) / "jobs"), mock.patch.object(config, "MIN_FREE_DISK_BYTES", 0):
                space = filekit.Workspace("owner@example.org")
                fixture = Path(__file__).parent / "fixtures/filekit/test_read_format_rar5_encrypted_filenames.rar"
                with fixture.open("rb") as source:
                    space.put("", [{"path": "seguro.rar", "source": source}])
                with browser_fixture(language, {"width": 390, "height": 844}, real_filekit=True, engine=engine) as (page, errors):
                    page.locator('.tab[data-tab="downloads"]:visible').click()
                    page.locator('[role=radio][data-key=kit]').click()
                    page.wait_for_selector('[data-kit-path="/seguro.rar"]')
                    page.locator('[data-kit-path="/seguro.rar"] input').check()
                    page.locator('[data-kit-action=archive-extract]').click()
                    page.locator('#sheet input[type=password]').fill('password')
                    page.locator('[data-kit-action=run-archive]').click()
                    page.wait_for_selector('[data-rar-member="b.txt"]', timeout=30000)
                    self.assertEqual(page.locator('.kit-rar-row').count(), 4)
                    self.assertTrue(page.locator('[data-kit-action=rar-extract-selected]').is_disabled())
                    page.locator('[data-rar-member="b.txt"]').check()
                    screenshot_if_requested(page, f"kit-rar-select-{engine}-{language}")
                    page.locator('[data-kit-action=rar-extract-selected]').click()
                    page.wait_for_selector('[data-kit-path="/seguro - archivos"]', timeout=30000)
                    self.assertEqual(space.content('/seguro - archivos/b.txt')[1].read_bytes(), b'This is from b.txt')
                    self.assertNotIn('/seguro - archivos/a.txt', [item['path'] for item in space.view()['entries']])
                    sent = str(without_purpose_names(
                        page.evaluate("window.__sentUpdates.map(x=>x.payload).filter(p=>p?.op==='filekit')")))
                    self.assertNotIn('password', sent)
                    self.assertNotIn('b.txt', sent)
                    self.assertIn('ciphertext', sent)
                    self.assertEqual(errors, [])

    def test_remote_read_write_and_password_are_sealed_in_transit(self):
        engines = ["chromium"] + (["webkit"] if os.environ.get("MICHIFLIN_WEBKIT_TESTS") == "1" else [])
        for engine in engines:
            # The synthetic owner is not OWNER_ADDRESS and OWNER_ONLY closes
            # the gate by default; the harness bypasses miniapp.handle(), so
            # declare the gate open or receive() can never redeem the token.
            with self.subTest(engine=engine), tempfile.TemporaryDirectory(prefix="filekit-ui-remote-") as temporary, \
                 mock.patch.object(config, "JOB_ROOT", Path(temporary) / "jobs"), mock.patch.object(config, "MIN_FREE_DISK_BYTES", 0), \
                 mock.patch.object(config, "service_access_allowed", return_value=True):
                space = filekit.Workspace("owner@example.org")
                space.put("", [{"path": "remoto.txt", "source": io.BytesIO(b"private original"), "mime": "text/plain"}])
                with browser_fixture("es", {"width": 390, "height": 844}, real_filekit=True, engine=engine) as (page, errors):
                    page.locator('.tab[data-tab="downloads"]:visible').click()
                    page.locator('[role=radio][data-key=kit]').click()
                    page.wait_for_selector('[data-kit-path="/remoto.txt"]')
                    page.locator('[data-kit-open="/remoto.txt"]').click()
                    page.wait_for_selector('.kit-editor')
                    self.assertEqual(page.locator('.kit-editor').input_value(), 'private original')
                    page.locator('.kit-editor').fill('private replacement á')
                    page.locator('[data-kit-action=save-text]').click()
                    page.wait_for_function("document.querySelector('.kit-editor')?.value==='private replacement á'")
                    page.wait_for_timeout(250)
                    self.assertEqual(space.content('/remoto.txt')[1].read_bytes(), 'private replacement á'.encode())
                    page.evaluate("""()=>{
                      window.syntheticMobile=new File(['from phone'], 'telefono.txt',{type:'text/plain'});
                      window.webxdc.importFiles=async()=>[window.syntheticMobile];
                      window.webxdc.sendToChat=async draft=>{window.syntheticDraft=draft};
                    }""")
                    page.locator('[data-kit-action=import]').click()
                    page.wait_for_function("!!window.syntheticDraft")
                    caption = page.evaluate("window.syntheticDraft.text")
                    self.assertTrue(filekit_transfer.is_import_caption(caption))
                    attachment = Path(temporary) / "synthetic-attachment.txt"
                    attachment.write_bytes(b"from phone")
                    filekit_transfer.receive("owner@example.org", SimpleNamespace(file=str(attachment), file_mime="text/plain"), caption)
                    self.assertEqual(space.content('/telefono.txt')[1].read_bytes(), b"from phone")
                    self.assertEqual(attachment.read_bytes(), b"from phone")
                    self.assertEqual(page.evaluate("async()=>await window.syntheticMobile.text()"), "from phone")
                    page.locator('[data-kit-action=refresh]').click()
                    page.wait_for_selector('[data-kit-path="/telefono.txt"]')
                    if os.environ.get("MICHIFLIN_SANDBOX_TESTS") == "1":
                        page.locator('[data-kit-path="/remoto.txt"] input').check()
                        page.locator('[data-kit-action=archive-create]').click()
                        page.locator('#sheet input[type=password]').fill('clave-sintetica-supersecreta')
                        page.locator('[data-kit-action=run-archive]').click()
                        page.wait_for_selector('[data-kit-path="/Paquete.zip"]', timeout=30000)
                        self.assertTrue(space.content('/Paquete.zip')[1].is_file())
                    payloads = str(page.evaluate("window.__sentUpdates.map(x=>x.payload).filter(p=>p?.op==='filekit')"))
                    self.assertNotIn('private replacement', payloads)
                    self.assertNotIn(hashlib.sha256(b'from phone').hexdigest(), payloads)
                    self.assertNotIn('clave-sintetica-supersecreta', payloads)
                    self.assertIn('ciphertext', payloads)
                    screenshot_if_requested(page, f"kit-remoto-{engine}-es")
                    self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
