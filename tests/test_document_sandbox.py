"""Document parser isolation: subprocess, limits, safe degradation.

Synthetic documents only; no network, no real attachments.
"""
from __future__ import annotations

import io
import sys
import zipfile
from types import SimpleNamespace

import pytest

from michiflin import config, documents


def message(path, name):
    return SimpleNamespace(file=str(path), file_name=name, file_mime="")


def docx(tmp_path, text="Hola mundo aislado"):
    path = tmp_path / "doc.docx"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml",
                         f"<w:document><w:p>{text}</w:p></w:document>")
    return message(path, "doc.docx")


def epub(tmp_path):
    path = tmp_path / "libro.epub"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("OEBPS/cap1.xhtml", "<html><body><p>Capítulo uno</p></body></html>")
    return message(path, "libro.epub")


def pdf(tmp_path):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 100 Td (Hola PDF) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    font = DictionaryObject()
    font.update({NameObject("/Type"): NameObject("/Font"),
                 NameObject("/Subtype"): NameObject("/Type1"),
                 NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
    path = tmp_path / "doc.pdf"
    with path.open("wb") as handle:
        writer.write(handle)
    return message(path, "doc.pdf")


@pytest.mark.parametrize("mode", ["auto", "require", "off"])
def test_office_epub_pdf_and_text_extract_in_every_mode(tmp_path, monkeypatch, mode):
    monkeypatch.setattr(config, "DOCUMENT_SANDBOX", mode)
    assert "Hola mundo aislado" in documents.extract(docx(tmp_path)).text
    assert "Capítulo uno" in documents.extract(epub(tmp_path)).text
    assert "Hola PDF" in documents.extract(pdf(tmp_path)).text
    path = tmp_path / "nota.txt"
    path.write_text("texto plano\nsegunda línea", encoding="utf-8")
    doc = documents.extract(message(path, "nota.txt"))
    assert doc.text == "texto plano\nsegunda línea" and not doc.truncated


def test_error_codes_survive_the_worker(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DOCUMENT_SANDBOX", "require")
    broken = tmp_path / "roto.docx"
    broken.write_bytes(b"esto no es un zip")
    with pytest.raises(documents.DocumentError, match="structure"):
        documents.extract(message(broken, "roto.docx"))
    legacy = tmp_path / "viejo.doc"
    legacy.write_bytes(b"\xd0\xcf\x11\xe0")
    with pytest.raises(documents.DocumentError, match="legacy"):
        documents.extract(message(legacy, "viejo.doc"))
    with pytest.raises(documents.DocumentError, match="missing"):
        documents.extract(message(tmp_path / "no-existe.txt", "no-existe.txt"))


def test_expanded_zip_bomb_is_refused_in_worker(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DOCUMENT_SANDBOX", "require")
    path = tmp_path / "bomba.docx"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", "<w:document>" + "A" * (121 * 1024 * 1024))
    with pytest.raises(documents.DocumentError, match="expanded"):
        documents.extract(message(path, "bomba.docx"))


def test_oversized_input_is_capped_before_parsing(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MAX_DOCUMENT_BYTES", 10)
    path = tmp_path / "grande.txt"
    path.write_bytes(b"x" * 11)
    with pytest.raises(documents.DocumentError, match="size"):
        documents.extract(message(path, "grande.txt"))


def test_worker_timeout_is_not_retried_in_process(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DOCUMENT_SANDBOX", "auto")
    monkeypatch.setattr(config, "DOCUMENT_TIMEOUT_SECONDS", 1)
    monkeypatch.setattr(documents, "_worker_argv",
                        lambda: [sys.executable, "-c", "import time; time.sleep(30)"])
    called = []
    monkeypatch.setattr(documents, "_parse_bytes",
                        lambda *a: called.append(a) or ("x", 1, False))
    with pytest.raises(documents.DocumentError, match="timeout"):
        documents.extract(docx(tmp_path))
    assert called == []  # a hostile/slow document never gets an in-process retry


def test_worker_crash_and_garbage_are_not_retried_in_process(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DOCUMENT_SANDBOX", "auto")
    called = []
    monkeypatch.setattr(documents, "_parse_bytes",
                        lambda *a: called.append(a) or ("x", 1, False))
    for argv in ([sys.executable, "-c", "raise SystemExit(3)"],
                 [sys.executable, "-c", "print('no-json')"],
                 [sys.executable, "-c", "print('{\"ok\": true, \"text\": 5}')"]):
        monkeypatch.setattr(documents, "_worker_argv", lambda argv=argv: argv)
        with pytest.raises(documents.DocumentError, match="read"):
            documents.extract(docx(tmp_path))
    assert called == []


def test_spawn_failure_degrades_only_in_auto(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "_worker_argv",
                        lambda: ["/no/existe/este/interprete", "--worker"])
    monkeypatch.setattr(config, "DOCUMENT_SANDBOX", "auto")
    assert "Hola mundo aislado" in documents.extract(docx(tmp_path)).text
    monkeypatch.setattr(config, "DOCUMENT_SANDBOX", "require")
    with pytest.raises(documents.DocumentError, match="sandbox"):
        documents.extract(docx(tmp_path))


def test_worker_environment_carries_no_secrets(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secreto-sintetico")
    monkeypatch.setenv("WEB_SESSION_KEY", "secreto-sintetico")
    env = documents._worker_env()
    assert "secreto-sintetico" not in env.values()
    assert not any("KEY" in key or "TOKEN" in key for key in env)


def test_worker_limits_block_network_and_cap_memory():
    # The worker self-applies limits before parsing; verify the mechanism
    # directly in a child so this test process is not limited itself.
    import subprocess

    code = (
        "from michiflin import documents\n"
        "documents._apply_worker_limits(5, 512)\n"
        "import resource, socket\n"
        "print(resource.getrlimit(resource.RLIMIT_CPU)[0])\n"
        "print(resource.getrlimit(resource.RLIMIT_AS)[0])\n"
        "try:\n"
        "    socket.socket()\n"
        "    print('network-open')\n"
        "except OSError:\n"
        "    print('network-blocked')\n"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True,
                            text=True, timeout=30, env=documents._worker_env())
    assert result.returncode == 0, result.stderr
    cpu, memory, network = result.stdout.splitlines()
    assert int(cpu) == 5
    assert int(memory) == 512 * 1024 * 1024
    assert network == "network-blocked"


def test_truncation_semantics_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DOCUMENT_SANDBOX", "require")
    monkeypatch.setattr(config, "MAX_DOCUMENT_CHARS", 10)
    path = tmp_path / "largo.txt"
    path.write_text("uno dos tres\ncuatro cinco seis", encoding="utf-8")
    doc = documents.extract(message(path, "largo.txt"))
    assert doc.truncated and doc.chars > 10 and len(doc.text) <= 10
