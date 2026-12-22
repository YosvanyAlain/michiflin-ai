"""Cross-language encrypted password envelope, including no WebCrypto subtle."""
import base64
import os
import hashlib
import unittest

from michiflin import filekit, filekit_crypto
from tests.test_filekit_store import ROOT, page_fixture, sync_playwright


@unittest.skipUnless(sync_playwright, "playwright is not installed")
class PasswordEnvelopeTests(unittest.TestCase):
    def test_browser_to_python_with_tamper_and_restart_guards(self):
        engines = ["chromium"] + (["webkit"] if os.environ.get("MICHIFLIN_WEBKIT_TESTS") == "1" else [])
        for engine in engines:
            with self.subTest(engine=engine), page_fixture(engine) as page:
                page.add_script_tag(path=str(ROOT / "vendor/noble/filekit-crypto.js"))
                info = filekit_crypto.public_key("owner@example.invalid")
                context = ["archive_extract", "", "salida", "/a.rar", "1", "/a.rar"]
                envelope = page.evaluate("""([info,text,context])=>{
                  // Some custom WebView schemes lack subtle even when getRandomValues exists.
                  try { Object.defineProperty(crypto,'subtle',{value:undefined,configurable:true}); } catch (_) {}
                  return FileKitCrypto.seal(info,text,'archive-extract-password',context);
                }""", [info, "clave sintética á😀", context])
                self.assertEqual(envelope["v"], 2)
                self.assertEqual(filekit_crypto.decrypt(
                    envelope, purpose="archive-extract-password", context=context,
                    sender="owner@example.invalid"), "clave sintética á😀")
                self.assertNotIn("clave", str(envelope))
                changed = dict(envelope)
                body = bytearray(base64.b64decode(changed["ciphertext"]))
                body[0] ^= 1
                changed["ciphertext"] = base64.b64encode(body).decode()
                with self.assertRaisesRegex(filekit.FileKitError, "secret_invalid"):
                    filekit_crypto.decrypt(changed, purpose="archive-extract-password",
                                           context=context, sender="owner@example.invalid")
                changed = dict(envelope, keyId="expirada")
                with self.assertRaisesRegex(filekit.FileKitError, "secret_expired"):
                    filekit_crypto.decrypt(changed, purpose="archive-extract-password",
                                           context=context, sender="owner@example.invalid")

    def test_text_and_reply_are_encrypted_in_both_directions(self):
        engines = ["chromium"] + (["webkit"] if os.environ.get("MICHIFLIN_WEBKIT_TESTS") == "1" else [])
        for engine in engines:
            with self.subTest(engine=engine), page_fixture(engine) as page:
                page.add_script_tag(path=str(ROOT / "vendor/noble/filekit-crypto.js"))
                info = filekit_crypto.public_key("owner@example.invalid")
                text = "Línea uno\nLínea dos á\t😀"
                context = ["write", "/doc.txt", "version-sintetica"]
                envelope = page.evaluate(
                    "([info,text,context])=>FileKitCrypto.sealText(info,text,'write-text',context)",
                    [info, text, context])
                self.assertEqual(filekit_crypto.decrypt_text(
                    envelope, purpose="write-text", context=context,
                    sender="owner@example.invalid"), text)
                self.assertNotIn("Línea", str(envelope))
                public = page.evaluate("() => { window.reply=FileKitCrypto.replyKey(); return window.reply.publicKey; }")
                encrypted = filekit_crypto.encrypt_reply(
                    public, text.encode(), purpose="read-reply",
                    context=["read", "/doc.txt"], sender="owner@example.invalid")
                self.assertNotIn("Línea", str(encrypted))
                result = page.evaluate(
                    "([enc,sender])=>({text:new TextDecoder().decode("
                    "FileKitCrypto.openReply(window.reply,enc,'read-reply',['read','/doc.txt'],sender)), "
                    "zeroed:window.reply.secretKey.every(x=>x===0)})",
                    [encrypted, info["sender"]])
                self.assertEqual(result, {"text": text, "zeroed": True})
                digest = page.evaluate("() => FileKitCrypto.hashBlob(new Blob(['contenido sintético á']))")
                self.assertEqual(digest, hashlib.sha256('contenido sintético á'.encode()).hexdigest())
                self.assertEqual(page.evaluate("() => FileKitCrypto.hashBlob(new Blob([]))"), hashlib.sha256(b'').hexdigest())

    def test_malformed_envelope_never_leaks_details(self):
        info = filekit_crypto.public_key("owner@example.invalid")
        for value in (None, {}, {"keyId": info["keyId"]}, {"keyId": info["keyId"], "ephemeral": "!", "nonce": "!", "ciphertext": "!"}):
            with self.subTest(value=value), self.assertRaises(filekit.FileKitError):
                filekit_crypto.decrypt(value, purpose="archive-extract-password",
                                       context=["archive_extract"], sender="owner@example.invalid")


if __name__ == "__main__":
    unittest.main()
