"""Fase 3c: filekit/documents hardening (synthetic, offline)."""
import zipfile
from types import SimpleNamespace

import pytest

from michiflin import documents, filekit, filekit_crypto, filekit_transfer


def test_non_ascii_key_id_is_clean_error():
    with pytest.raises(filekit.FileKitError):
        filekit_crypto.decrypt({"keyId": "áéí", "ephemeral": "!", "nonce": "!", "ciphertext": "!"},
                               purpose="archive-extract-password", context=["archive_extract"],
                               sender="a@example.org")


def test_mime_is_sanitized_and_capped():
    assert filekit_transfer._mime("text/plain; charset=utf-8") == "text/plain; charset=utf-8"
    assert filekit_transfer._mime("text/plain\r\nX-Evil: 1") == "application/octet-stream"
    assert filekit_transfer._mime("x" * 500) == "application/octet-stream"
    assert filekit_transfer._mime(None) == "application/octet-stream"


def test_pending_import_cap(monkeypatch):
    monkeypatch.setattr(filekit_transfer, "_pending", {
        str(i): {"address": "a@example.org", "expires": 9999999999, "busy": False}
        for i in range(filekit_transfer.MAX_PENDING_PER_SENDER)})
    monkeypatch.setattr(filekit, "Workspace", lambda address: SimpleNamespace(view=lambda: {"entries": []}))
    monkeypatch.setattr(filekit_transfer.state, "check_work_allowed", lambda: None)
    with pytest.raises(filekit.FileKitError):
        filekit_transfer.prepare_import("a@example.org", "", "x.txt", 1, "0" * 64)


def _docx(tmp_path, document_xml):
    path = tmp_path / "doc.docx"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", document_xml)
    return SimpleNamespace(file=str(path), file_name="doc.docx", file_mime="")


def test_docx_extracts(tmp_path):
    doc = documents.extract(_docx(tmp_path, "<w:document><w:p>Hola mundo</w:p></w:document>"))
    assert "Hola mundo" in doc.text


def test_xlsx_negative_shared_index_not_wrapped(tmp_path):
    path = tmp_path / "book.xlsx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/sharedStrings.xml", '<sst><si><t>secreto</t></si></sst>')
        z.writestr("xl/worksheets/sheet1.xml",
                   '<worksheet><sheetData><row><c t="s"><v>-1</v></c><c><v>ok</v></c></row></sheetData></worksheet>')
    doc = documents.extract(SimpleNamespace(file=str(path), file_name="book.xlsx", file_mime=""))
    assert "secreto" not in doc.text and "ok" in doc.text
