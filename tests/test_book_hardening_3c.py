"""Fase 3c: biblioteca hardening (synthetic, offline)."""
import pytest

from michiflin import book_library


@pytest.mark.parametrize("url", [
    "https://example.org:8443/book.epub",
    "https://example.org/book.epub?token=abc",
    "https://example.org/book.epub?signature=abc",
    "http://example.org/book.epub",
    "https://user@example.org/book.epub",
])
def test_public_url_rejects(url):
    with pytest.raises(book_library.BookError):
        book_library._public_url(url)


def test_public_url_accepts_plain_https():
    book_library._public_url("https://example.org/book.epub?download=1")


def test_archive_restricted_list_flag():
    data = {"metadata": {"mediatype": "texts", "access-restricted-item": ["true"]}}
    assert book_library._archive_restricted(data) is True
    assert book_library._archive_restricted({"metadata": {"access-restricted-item": True}}) is True
    assert book_library._archive_restricted({"metadata": {"access-restricted-item": "false"}}) is False


def test_retry_after_capped(monkeypatch):
    import time
    from types import SimpleNamespace
    book_library._source_pause.clear()
    exc = Exception()
    exc.response = SimpleNamespace(status_code=429, headers={"Retry-After": "999999999"})
    book_library._pause_after_http("gutenberg", exc)
    deadline = book_library._source_pause["gutenberg"]
    assert deadline != float("inf")
    assert deadline - time.monotonic() <= 7 * 86400 + 5
    book_library._source_pause.clear()
