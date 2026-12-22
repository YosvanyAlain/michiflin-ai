"""Anti-loan guard on the real download route + signed book tokens.

No live network: Archive metadata is faked at book_library._json and every
download/probe is mocked. Covers the fase-4 design: (a) guard in
enqueue_download and in the queue whatever the URL source, redirects
included; (b) HMAC token issued at search, redeemed single-use with
title/format/URL from claims; legacy self-declared downloads only from
the registered previous build.
"""
from unittest import mock

import pytest

from michiflin import book_library as books
from michiflin import book_tokens, chat, files, miniapp, net, queue, web
from tests.test_filekit_delivery import LocalDeliveryTests

SCOPE = "a" * 64
OTHER_SCOPE = "b" * 64
LOAN_URL = "https://archive.org/download/loanbook/loanbook_djvu.txt"
PUBLIC_URL = "https://archive.org/download/freebook/freebook.pdf"
GUTENBERG_URL = "https://www.gutenberg.org/files/84/84-0.txt"


def fake_metadata(monkeypatch, restricted_ids=("loanbook",)):
    def _json(url, **_kwargs):
        identifier = url.rsplit("/", 1)[-1]
        if identifier in restricted_ids:
            return {"metadata": {"mediatype": "texts", "title": "Préstamo",
                                 "collection": "inlibrary", "lending_enabled": "true"},
                    "files": [{"name": f"{identifier}_djvu.txt", "size": "500"}]}
        return {"metadata": {"mediatype": "texts", "title": "Libre"},
                "files": [{"name": f"{identifier}.pdf", "size": "500"},
                          {"name": f"{identifier}.txt", "size": "400"}]}
    monkeypatch.setattr(books, "_json", _json)


# --- (a) the guard itself ---------------------------------------------------

def test_guard_blocks_loan_and_restricted_files(monkeypatch):
    fake_metadata(monkeypatch)
    with pytest.raises(books.BookError, match="source_restricted"):
        books.guard_download_url(LOAN_URL)
    with pytest.raises(books.BookError, match="source_restricted"):
        books.guard_download_url("https://ia800000.us.archive.org/1/items/loanbook/loanbook_djvu.txt")


def test_guard_allows_public_archive_and_public_domain(monkeypatch):
    fake_metadata(monkeypatch)
    assert books.guard_download_url(PUBLIC_URL) == PUBLIC_URL
    calls = []
    monkeypatch.setattr(books, "_json", lambda url, **k: calls.append(url))
    assert books.guard_download_url(GUTENBERG_URL) == GUTENBERG_URL
    assert books.guard_download_url("https://standardebooks.org/ebooks/x/downloads/x.epub").endswith(".epub")
    assert calls == []  # non-Archive hosts never consult Archive metadata


def test_guard_allows_generic_public_archive_files(monkeypatch):
    """Anti-loan only: public non-book files and large PDFs still download."""
    monkeypatch.setattr(books, "_json", lambda url, **k: {
        "metadata": {"mediatype": "movies", "title": "Película libre"},
        "files": [{"name": "film.mp4", "size": "900000000"},
                  {"name": "big.pdf", "size": "50000000"},
                  {"name": "hidden.epub", "private": "true"},
                  {"name": "locked.epub", "format": "Encrypted EPUB"}]})
    assert books.guard_download_url("https://archive.org/download/film/film.mp4").endswith("film.mp4")
    assert books.guard_download_url("https://archive.org/download/film/big.pdf").endswith("big.pdf")
    for name in ("hidden.epub", "locked.epub", "not-listed.txt"):
        with pytest.raises(books.BookError, match="source_restricted"):
            books.guard_download_url(f"https://archive.org/download/film/{name}")


def test_guard_blocks_reader_and_loan_surfaces(monkeypatch):
    fake_metadata(monkeypatch)
    for url in ("https://archive.org/stream/loanbook/page/n1/mode/2up",
                "https://archive.org/services/loans/loan/searchInside.php?identifier=loanbook",
                "https://archive.org/BookReader/BookReaderJSIA.php?id=loanbook",
                "https://archive.org/download/loanbook/page/n1.jpg"):
        with pytest.raises(books.BookError, match="source_restricted"):
            books.guard_download_url(url)


def test_guard_fails_closed_when_metadata_unavailable(monkeypatch):
    def boom(url, **_kwargs):
        raise ConnectionError("down")
    monkeypatch.setattr(books, "_json", boom)
    with pytest.raises(books.BookError):
        books.guard_download_url(PUBLIC_URL)


# --- (a) real route: enqueue_download ---------------------------------------

def _enqueue_setup(monkeypatch):
    messages = []
    monkeypatch.setattr(web.net, "validate_public_url", lambda u: u)
    monkeypatch.setattr(chat, "text", lambda chat_id, text, **k: messages.append(text))
    return messages


def test_enqueue_blocks_loan_before_probe(monkeypatch):
    fake_metadata(monkeypatch)
    messages = _enqueue_setup(monkeypatch)
    probe = mock.Mock(side_effect=AssertionError("probe must not run"))
    monkeypatch.setattr(files, "probe", probe)
    web.enqueue_download(7, LOAN_URL, "es")  # generic route, no book fields
    assert messages and "no es público" in messages[0]
    probe.assert_not_called()


def test_enqueue_blocks_loan_declared_as_book(monkeypatch):
    fake_metadata(monkeypatch)
    messages = _enqueue_setup(monkeypatch)
    monkeypatch.setattr(files, "probe", mock.Mock(side_effect=AssertionError))
    web.enqueue_download(7, LOAN_URL, "es", book_title="Préstamo", book_format="txt")
    assert messages and "no es público" in messages[0]


def test_enqueue_public_domain_book_still_works(monkeypatch):
    messages = _enqueue_setup(monkeypatch)
    info = files.FileInfo(GUTENBERG_URL, GUTENBERG_URL, "84-0.txt", "txt",
                          "text/plain", "txt", 123, False)
    monkeypatch.setattr(files, "probe", lambda u, **k: info)
    enqueue = mock.Mock(return_value=({"id": "9"}, ""))
    monkeypatch.setattr(queue, "enqueue_file", enqueue)
    monkeypatch.setattr(web, "_ack", mock.Mock())
    web.enqueue_download(7, GUTENBERG_URL, "es", book_title="Frankenstein", book_format="txt")
    enqueue.assert_called_once_with(7, info, "es", book_title="Frankenstein", book_format="txt")
    assert messages == []


def test_enqueue_rejects_format_mismatch(monkeypatch):
    messages = _enqueue_setup(monkeypatch)
    info = files.FileInfo(GUTENBERG_URL, GUTENBERG_URL, "84-0.txt", "txt",
                          "text/plain", "txt", 123, False)
    monkeypatch.setattr(files, "probe", lambda u, **k: info)
    enqueue = mock.Mock()
    monkeypatch.setattr(queue, "enqueue_file", enqueue)
    web.enqueue_download(7, GUTENBERG_URL, "es", book_title="X", book_format="pdf")
    enqueue.assert_not_called()
    assert messages and "no coincide" in messages[0]


def test_redirect_to_loan_is_guarded_before_fetch(monkeypatch):
    """net.request vets every redirect target with url_guard."""
    fake_metadata(monkeypatch)
    seen = []

    class Response:
        def __init__(self, status, location=""):
            self.status_code = status
            self.headers = {"Location": location} if location else {}
        def close(self):
            pass

    class Session:
        def request(self, method, url, **kwargs):
            seen.append(url)
            if "example.org" in url:
                return Response(302, LOAN_URL)
            return Response(200)

    class Gateway:
        url = "http://127.0.0.1:9"
        def close(self):
            pass

    monkeypatch.setattr(net, "validate_public_url", lambda u: u)
    monkeypatch.setattr(net, "session", lambda: Session())
    monkeypatch.setattr(net.egress, "EgressProxy", lambda **k: Gateway())
    with pytest.raises(books.BookError, match="source_restricted"):
        net.request("GET", "https://example.org/redirige.pdf",
                    url_guard=lambda u: books.guard_download_url(u, {}))
    assert seen == ["https://example.org/redirige.pdf"]  # loan URL never fetched


# --- (a) queue revalidation ---------------------------------------------------

class QueueGuardTests(LocalDeliveryTests):
    def _job(self, url, name="libro.txt", ext="txt"):
        info = files.FileInfo(url, url, name, ext, files.KINDS[ext][0], ext, 10, False)
        job, error = queue.enqueue_file(11, info, "es", book_title="Libro", book_format=ext)
        assert not error
        return job

    def test_queue_blocks_persisted_loan_job_before_download(self):
        job = self._job(LOAN_URL)
        with mock.patch.object(books, "_json", return_value={
                "metadata": {"mediatype": "texts", "collection": "inlibrary"},
                "files": [{"name": "loanbook_djvu.txt"}]}), \
             mock.patch.object(files, "download") as download:
            with pytest.raises(books.BookError, match="source_restricted"):
                queue._prepare(job)
            download.assert_not_called()

    def test_queue_public_domain_downloads_with_guard(self):
        job = self._job(GUTENBERG_URL)
        def download(url, target, *args, **kwargs):
            assert callable(kwargs.get("url_guard"))
            target.write_bytes(b"texto libre")
        with mock.patch.object(files, "download", side_effect=download):
            queue._prepare(job)
        assert job["status"] in {"ready", "sending"}


# --- (b) signed tokens --------------------------------------------------------

def test_token_roundtrip_claims():
    token = book_tokens.issue(SCOPE, GUTENBERG_URL, "txt", "Frankenstein")
    claims = book_tokens.redeem(token, SCOPE)
    assert claims["url"] == GUTENBERG_URL
    assert claims["fmt"] == "txt" and claims["title"] == "Frankenstein"


def test_token_tampered_expired_reused_and_foreign_rejected():
    token = book_tokens.issue(SCOPE, GUTENBERG_URL, "txt", "Frankenstein")
    body, _, signature = token[3:].partition(".")
    tampered = "v1." + ("A" if body[0] != "A" else "B") + body[1:] + "." + signature
    with pytest.raises(book_tokens.BookTokenError):
        book_tokens.redeem(tampered, SCOPE)
    with pytest.raises(book_tokens.BookTokenError) as foreign:
        book_tokens.redeem(token, OTHER_SCOPE)
    assert foreign.value.code == "scope"
    # Foreign attempt must not burn the token for its owner.
    book_tokens.redeem(token, SCOPE)
    with pytest.raises(book_tokens.BookTokenError) as reused:
        book_tokens.redeem(token, SCOPE)
    assert reused.value.code == "reused"
    old = book_tokens.issue(SCOPE, GUTENBERG_URL, "txt", "X", now=1_000_000)
    with pytest.raises(book_tokens.BookTokenError) as expired:
        book_tokens.redeem(old, SCOPE, now=1_000_000 + book_tokens.TTL_SECONDS + 1)
    assert expired.value.code == "expired"
    for junk in ("", "v1.x", "v2.a.b", "k12", None, 42):
        with pytest.raises(book_tokens.BookTokenError):
            book_tokens.redeem(junk, SCOPE)


def test_token_rejects_non_https_or_credentialed_urls():
    for url in ("http://www.gutenberg.org/files/84/84-0.txt",
                "https://user:pass@example.org/x.pdf",
                "https://example.org:8443/x.pdf"):
        with pytest.raises(book_tokens.BookTokenError):
            book_tokens.issue(SCOPE, url, "pdf", "X")


# --- (b) mini-app coordination ------------------------------------------------

def _action_setup(monkeypatch):
    receive = mock.Mock(return_value=None)
    monkeypatch.setattr(web, "enqueue_download", receive)
    monkeypatch.setattr(miniapp, "run_captured", lambda fn, locale: (fn() or {}))
    monkeypatch.setattr(miniapp, "jobs_view", lambda *a: [])
    return receive


def test_search_issues_tokens_without_mutating_cache(monkeypatch):
    cached = {"books": [{"id": "gutenberg:84", "title": "Frankenstein",
                         "downloads": [{"format": "txt", "url": GUTENBERG_URL},
                                       {"format": "pdf", "url": "http://inseguro.example/x.pdf"}]}],
              "more": False}
    monkeypatch.setattr(miniapp.book_tokens, "issue", book_tokens.issue)
    result = miniapp._issue_book_tokens(cached, SCOPE)
    downloads = result["books"][0]["downloads"]
    assert len(downloads) == 1 and downloads[0]["token"].startswith("v1.")
    assert "token" not in cached["books"][0]["downloads"][0]  # shared cache untouched
    assert book_tokens.redeem(downloads[0]["token"], SCOPE)["title"] == "Frankenstein"


def test_action_redeems_token_and_ignores_declared_fields(monkeypatch):
    receive = _action_setup(monkeypatch)
    token = book_tokens.issue(SCOPE, GUTENBERG_URL, "txt", "Frankenstein")
    miniapp.op_action(7, {"kind": "download", "url": LOAN_URL, "delivery": "chat",
                          "book_title": "Título falso", "book_format": "pdf",
                          "book_token": token, "_book_scope": SCOPE,
                          "_book_build": "current"}, "es")
    receive.assert_called_once_with(7, GUTENBERG_URL, "es",
                                    book_title="Frankenstein", book_format="txt")
    # Single use through the real op as well.
    with pytest.raises(miniapp.AppError):
        miniapp.op_action(7, {"kind": "download", "url": GUTENBERG_URL,
                              "book_token": token, "_book_scope": SCOPE,
                              "_book_build": "current"}, "es")


def test_action_token_foreign_scope_rejected(monkeypatch):
    receive = _action_setup(monkeypatch)
    token = book_tokens.issue(SCOPE, GUTENBERG_URL, "txt", "Frankenstein")
    with pytest.raises(miniapp.AppError):
        miniapp.op_action(7, {"kind": "download", "url": GUTENBERG_URL,
                              "book_token": token, "_book_scope": OTHER_SCOPE,
                              "_book_build": "current"}, "es")
    receive.assert_not_called()


def test_legacy_only_from_previous_build(monkeypatch):
    receive = _action_setup(monkeypatch)
    args = {"kind": "download", "url": GUTENBERG_URL, "delivery": "chat",
            "book_title": "Frankenstein", "book_format": "txt", "_book_scope": SCOPE}
    for build in ("current", "", None):
        with pytest.raises(miniapp.AppError):
            miniapp.op_action(7, {**args, "_book_build": build}, "es")
    receive.assert_not_called()
    miniapp.op_action(7, {**args, "_book_build": "previous"}, "es")
    receive.assert_called_once_with(7, GUTENBERG_URL, "es",
                                    book_title="Frankenstein", book_format="txt")


def test_generic_download_without_book_fields_unchanged(monkeypatch):
    receive = _action_setup(monkeypatch)
    miniapp.op_action(7, {"kind": "download", "url": "https://example.org/x.zip",
                          "_book_scope": SCOPE, "_book_build": "current"}, "es")
    receive.assert_called_once_with(7, "https://example.org/x.zip", "es")
