"""Signed, single-use download tokens for catalogue books.

Search results carry one token per downloadable file. The token is
``v1.<claims>.<signature>`` where claims are base64url JSON
``{scope, url, fmt, title, exp, jti}`` and the signature is HMAC-SHA256
under a per-process key. Redeeming revalidates everything server-side:
the URL, title and format used for the download come from the claims,
never from client-declared fields, and each ``jti`` can be redeemed
exactly once. ``scope`` is the server-computed instance/sender binding
(the same hash that scopes book pagination), so a token issued to one
mini-app instance cannot be spent by another person, instance or build.

The key lives only in RAM: a bot restart invalidates outstanding tokens
(they live at most ``TTL_SECONDS`` anyway) and the user simply searches
again. This module never decides whether a book may be downloaded; the
archive loan guard in :mod:`michiflin.book_library` still runs on the
redeemed URL at enqueue time and again in the queue.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from urllib.parse import urlsplit, urlunsplit

TTL_SECONDS = 900  # 15 minutes: enough to pick a format, not to hoard links
FORMATS = frozenset({"pdf", "epub", "txt"})
_MAX_REDEEMED = 10_000
_KEY = secrets.token_bytes(32)
_lock = threading.Lock()
_redeemed: dict[str, float] = {}  # jti -> exp, pruned once expired


class BookTokenError(ValueError):
    """Stable reason codes: invalid, expired, reused, scope."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64(value: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise BookTokenError("invalid")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def canonical_url(url: str) -> str:
    """The exact URL a token binds to, or raise BookTokenError."""
    if not isinstance(url, str) or not url or len(url) > 2048:
        raise BookTokenError("invalid")
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        raise BookTokenError("invalid") from None
    host = (parsed.hostname or "").lower().rstrip(".")
    if (parsed.scheme != "https" or not host or parsed.username is not None
            or parsed.password is not None or port not in (None, 443)):
        raise BookTokenError("invalid")
    netloc = f"[{host}]" if ":" in host else host
    return urlunsplit(("https", netloc, parsed.path or "/", parsed.query, ""))


def issue(scope: str, url: str, format: str, title: str, *, now: float | None = None) -> str:
    """Mint a token for one catalogue file; raises BookTokenError if unusable."""
    if not isinstance(scope, str) or not re.fullmatch(r"[0-9a-f]{64}", scope):
        raise BookTokenError("scope")
    if format not in FORMATS:
        raise BookTokenError("invalid")
    claims = {
        "scope": scope,
        "url": canonical_url(url),
        "fmt": format,
        "title": (str(title or "").strip() or "Libro")[:500],
        "exp": int((time.time() if now is None else now) + TTL_SECONDS),
        "jti": secrets.token_urlsafe(16),
    }
    body = _b64(json.dumps(claims, ensure_ascii=False, separators=(",", ":"),
                           sort_keys=True).encode("utf-8"))
    signature = _b64(hmac.new(_KEY, f"v1.{body}".encode("ascii"), hashlib.sha256).digest())
    return f"v1.{body}.{signature}"


def redeem(token: str, scope: str, *, now: float | None = None) -> dict:
    """Verify and spend a token; return its claims or raise BookTokenError.

    The jti is consumed atomically here, before any download work, so a
    replayed token fails even if the first attempt later errors (the user
    searches again for a fresh one). Bridge retries reuse the request id
    and are deduplicated before this point, so they never double-spend.
    """
    if not isinstance(token, str) or len(token) > 4096:
        raise BookTokenError("invalid")
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "v1":
        raise BookTokenError("invalid")
    expected = _b64(hmac.new(_KEY, f"v1.{parts[1]}".encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(expected, parts[2]):
        raise BookTokenError("invalid")
    try:
        claims = json.loads(_unb64(parts[1]))
    except (BookTokenError, ValueError, UnicodeDecodeError):
        raise BookTokenError("invalid") from None
    if not isinstance(claims, dict) or set(claims) != {"scope", "url", "fmt", "title", "exp", "jti"}:
        raise BookTokenError("invalid")
    if claims["fmt"] not in FORMATS or not isinstance(claims["title"], str) \
            or not claims["title"].strip() or len(claims["title"]) > 500 \
            or not isinstance(claims["jti"], str) or not 8 <= len(claims["jti"]) <= 64 \
            or not isinstance(claims["exp"], int) or isinstance(claims["exp"], bool):
        raise BookTokenError("invalid")
    # Re-canonicalize: a signed claim is trusted, but never let a future
    # issuer bug smuggle a non-https or credentialed URL past redemption.
    if canonical_url(claims["url"]) != claims["url"]:
        raise BookTokenError("invalid")
    moment = time.time() if now is None else now
    if claims["exp"] <= moment:
        raise BookTokenError("expired")
    if not isinstance(scope, str) or not hmac.compare_digest(str(claims["scope"]), scope):
        raise BookTokenError("scope")
    with _lock:
        for jti, exp in list(_redeemed.items()):
            if exp <= moment:
                del _redeemed[jti]
        if claims["jti"] in _redeemed or len(_redeemed) >= _MAX_REDEEMED:
            raise BookTokenError("reused")
        _redeemed[claims["jti"]] = float(claims["exp"])
    return claims
