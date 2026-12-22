"""Shared helpers for browser test harnesses.

WebKit ignores Playwright's bypass_csp, so the production document CSP
(no unsafe-eval) blocks the harness's evaluate/wait_for_function there.
The harness therefore serves its own copy of index.html with the CSP
meta removed; the production document stays strict. Never use this on
the packaged app itself.
"""
import re
from pathlib import Path

_CSP_META = re.compile(
    r'<meta\s+http-equiv="Content-Security-Policy"[^>]*>\s*', re.IGNORECASE)


def strip_document_csp(html: str) -> str:
    """Return the harness copy of the document without its CSP meta."""
    return _CSP_META.sub("", html, count=1)


def relax_served_copy(root: Path) -> None:
    """Strip the CSP meta from the harness copy of index.html under root."""
    index = Path(root) / "index.html"
    if index.is_file():
        index.write_text(strip_document_csp(index.read_text(encoding="utf-8")),
                         encoding="utf-8")
