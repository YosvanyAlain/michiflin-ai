"""Public HTTP access with redirect validation, automatic cookies and consent defaults."""
from __future__ import annotations

import ipaddress
import re
import secrets
import socket
import threading
import weakref
from typing import Any
from urllib.parse import urljoin, urlparse

import requests

from . import config, egress
from .config import WEB_PROXY

BROWSER_UA = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Mobile Safari/537.36"
)
DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": BROWSER_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "es-ES,es;q=0.9,en-US;q=0.8,en;q=0.7",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}
# Pre-accepted consent cookies for common consent walls (Google/YouTube and generic CMPs).
CONSENT_COOKIES = [
    ("CONSENT", "YES+cb.20240101-00-p0.es+FX+000", ".google.com"),
    ("CONSENT", "YES+cb.20240101-00-p0.es+FX+000", ".youtube.com"),
    ("SOCS", "CAISNQgDEitib3FfaWRlbnRpdHlmcm9udGVuZHVpc2VydmVyXzIwMjQwMTAxLjA3X3AwGgJlcyACGgYIgLnQrgY", ".google.com"),
    ("SOCS", "CAISNQgDEitib3FfaWRlbnRpdHlmcm9udGVuZHVpc2VydmVyXzIwMjQwMTAxLjA3X3AwGgJlcyACGgYIgLnQrgY", ".youtube.com"),
]

_local = threading.local()
_jars: dict[str, requests.cookies.RequestsCookieJar] = {}
_jars_lock = threading.Lock()


class _PrivateCookieJar(requests.cookies.RequestsCookieJar):
    """Track mutations and replacement, including a change that is later undone."""

    def __init__(self) -> None:
        super().__init__()
        self._generation = secrets.token_bytes(16)
        self._revision = 0

    def set_cookie(self, cookie: Any, *args: Any, **kwargs: Any) -> None:
        with self._cookies_lock:
            super().set_cookie(cookie, *args, **kwargs)
            self._revision += 1

    def clear(self, domain: str | None = None, path: str | None = None, name: str | None = None) -> None:
        with self._cookies_lock:
            super().clear(domain, path, name)
            self._revision += 1


def _identity() -> str:
    # Import lazily to avoid making the network layer part of chat's import graph.
    try:
        from . import chat
        address = chat.sender().strip().lower()
    except Exception:
        address = ""
    if not address:
        return f"thread:{threading.get_ident()}"
    try:
        from . import access
        grant = access.session_stamp(address)
    except Exception:
        # Do not reuse any private jar when the current grant cannot be known.
        return f"untrusted:{address}:{threading.get_ident()}:{secrets.token_hex(16)}"
    # Revoking and regranting an address must not give the new verified grant
    # the old grant's website cookies. Owner and uncontrolled legacy sessions
    # have an empty stamp and retain their existing per-address behavior.
    return f"contact:{address}\0grant:{grant}"


def _jar(identity: str) -> requests.cookies.RequestsCookieJar:
    with _jars_lock:
        jar = _jars.get(identity)
        if jar is None:
            jar = _PrivateCookieJar()
            for name, value, domain in CONSENT_COOKIES:
                jar.set(name, value, domain=domain, path="/")
            _jars[identity] = jar
            # Avoid unbounded cookie retention if the bot is eventually shared widely.
            while len(_jars) > 256:
                _jars.pop(next(iter(_jars)))
        return jar


def session() -> requests.Session:
    """Thread-local HTTP session bound to the current contact's private cookie jar."""
    identity = _identity()
    jar = _jar(identity)
    current = getattr(_local, "session", None)
    # A bounded jar may have been evicted and recreated while this thread still
    # held a Session for the same identity. Never send that stale jar's cookies.
    if current is None or getattr(_local, "identity", None) != identity or current.cookies is not jar:
        current = requests.Session()
        # Never inherit ~/.netrc credentials or CA-bundle overrides from the
        # environment: the gateway is the only sanctioned egress path.
        current.trust_env = False
        current.headers.update(HEADERS)
        current.cookies = jar
        _local.session = current
        _local.identity = identity
    return current


def cookie_context() -> tuple[str, requests.cookies.RequestsCookieJar]:
    """Current contact and grant identity with its private in-memory cookie jar."""
    identity = _identity()
    return identity, _jar(identity)


def cookie_jar() -> requests.cookies.RequestsCookieJar:
    """Cookie jar for the current contact and access grant (used to seed a browser)."""
    return cookie_context()[1]


def _blocked(address: str) -> bool:
    """Treat only globally routable unicast addresses as public."""
    return not egress._public(address)


_BARE_HOST_RE = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}(?::\d{1,5})?(?:[/?#].*)?$",
    re.I,
)


def normalize_url(raw: str) -> str:
    """Add https:// to bare domain inputs and unwrap safe search-redirect wrappers."""
    text = str(raw or "").strip()
    if not text or any(ch.isspace() for ch in text):
        return text
    if "://" not in text and ":" not in text.split("/", 1)[0]:
        if _BARE_HOST_RE.fullmatch(text):
            text = "https://" + text
    try:
        parsed = urlparse(text)
    except ValueError:
        return text
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()
    if parsed.scheme in {"http", "https"} and parsed.query:
        from urllib.parse import parse_qs
        qs = parse_qs(parsed.query)
        target = ""
        if (host == "bing.com" or host.endswith(".bing.com")) and path == "/news/apiclick.aspx":
            target = (qs.get("url") or [""])[0].strip()
        elif (host == "duckduckgo.com" or host.endswith(".duckduckgo.com")) and path in {"/l", "/l/"}:
            target = (qs.get("uddg") or [""])[0].strip()
        elif (host == "google.com" or host.endswith(".google.com")) and path == "/url":
            target = ((qs.get("url") or qs.get("q") or [""])[0]).strip()
        if target.startswith(("http://", "https://")) and len(target) <= 4096:
            return target
    return text


def validate_public_url(url: str) -> str:
    """Reject non-HTTP schemes and private-network destinations before any request."""
    try:
        normalized = url.strip()
        parsed = urlparse(normalized)
        port = parsed.port
    except (AttributeError, TypeError, ValueError):
        raise ValueError("bad_url") from None
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username is not None or parsed.password is not None
            or port is not None and not 1 <= port <= 65535):
        raise ValueError("bad_url")
    host = parsed.hostname.rstrip(".")
    lower = host.lower()
    if not host or lower in {"localhost", "localhost.localdomain"} or lower.endswith(".localhost"):
        raise ValueError("private_url")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if _blocked(host):
            raise ValueError("private_url")
    try:
        addresses = {entry[4][0] for entry in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)}
    except socket.gaierror:
        raise ValueError("dns") from None
    if not addresses or any(_blocked(address) for address in addresses):
        raise ValueError("private_url")
    # Same destination-port policy the gateway enforces, checked early so
    # the person gets a clear error instead of a failed connection. The
    # gateway remains the authority for redirects and browser subresources.
    effective_port = port if port is not None else (443 if parsed.scheme == "https" else 80)
    if config.EGRESS_ALLOWED_PORTS is not None and effective_port not in config.EGRESS_ALLOWED_PORTS:
        raise ValueError("port_not_allowed")
    return normalized


def _retain_gateway(response: requests.Response, gateway: egress.EgressProxy, stream: bool,
                    owned_session: requests.Session | None = None) -> requests.Response:
    def release() -> None:
        gateway.close()
        if owned_session is not None:
            owned_session.close()

    if not stream:
        release()
        return response
    close_method = weakref.WeakMethod(response.close)
    finalizer = weakref.finalize(response, release)

    def close() -> None:
        try:
            original = close_method()
            if original is not None:
                original()
        finally:
            finalizer()

    response.close = close  # type: ignore[method-assign]
    response._egress_proxy_finalizer = finalizer  # type: ignore[attr-defined]
    return response


def request(method: str, url: str, proxy: bool = False, *, follow_redirects: bool = True,
            anonymous: bool = False, url_guard: Any = None, **kwargs: Any) -> requests.Response:
    """Use a DNS-pinning gateway; optionally avoid all stored credentials/cookies.

    ``url_guard`` (download routes only) vets the initial URL and every
    redirect target before it is fetched and may return a canonical
    replacement; a guard rejection propagates and no bytes are requested
    from the rejected target.
    """
    current = validate_public_url(url)
    if url_guard is not None:
        current = validate_public_url(url_guard(current))
    kwargs["allow_redirects"] = False
    kwargs.setdefault("timeout", (15, 45))
    owned = requests.Session() if anonymous else None
    if owned is not None:
        # A public-book fetch must not inherit a person's browser cookies,
        # .netrc credentials, environment proxies or authorization headers.
        owned.trust_env = False
        owned.headers.update(HEADERS)
    http = owned if owned is not None else session()
    try:
        for _ in range(10):
            upstream = WEB_PROXY if proxy else ""
            from .media import download_maximum
            gateway_limit = max(1_000_000_000, download_maximum() * 3 + 100_000_000)
            gateway = egress.EgressProxy(upstream=upstream, max_bytes=gateway_limit, allow_http=True)
            try:
                request_kwargs = dict(kwargs)
                request_kwargs["proxies"] = {"http": gateway.url, "https": gateway.url}
                response = http.request(method, current, **request_kwargs)
            except BaseException:
                gateway.close()
                raise
            status = response.status_code
            target = response.headers.get("Location") if follow_redirects and status in {301, 302, 303, 307, 308} else None
            if not target:
                retained = _retain_gateway(response, gateway, bool(kwargs.get("stream", False)), owned)
                owned = None  # response.close/finalizer owns the anonymous session
                return retained
            response.close()
            gateway.close()
            current = validate_public_url(urljoin(current, target))
            if url_guard is not None:
                current = validate_public_url(url_guard(current))
            if status == 303:
                method = "GET"
        raise ValueError("redirects")
    finally:
        if owned is not None:
            owned.close()


def fetch(url: str, *, retry_blocked: bool = True, **kwargs: Any) -> requests.Response:
    """GET; callers can refuse proxy retries after a site blocks or limits access."""
    try:
        response = request("GET", url, **kwargs)
        if response.status_code in {403, 429, 451, 503} and WEB_PROXY and retry_blocked:
            response.close()
            return request("GET", url, proxy=True, **kwargs)
        return response
    except requests.RequestException:
        if not WEB_PROXY or not retry_blocked:
            raise
        return request("GET", url, proxy=True, **kwargs)


def read_limited(response: requests.Response, maximum: int) -> bytes:
    data = bytearray()
    for chunk in response.iter_content(chunk_size=64 * 1024):
        if chunk:
            data.extend(chunk)
            if len(data) > maximum:
                raise ValueError("too_large")
    return bytes(data)
