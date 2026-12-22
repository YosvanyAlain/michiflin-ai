"""Encrypted browser storage states, independently keyed per user and site.

A storage state contains bearer-equivalent cookies. Never log it or return it in
WebXDC status updates. It is only passed to a private browser over local pipes.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import config, social_vault

MAX_STATE_BYTES = 2_000_000
MAX_SITES = 16


class VaultError(Exception):
    """A short, non-sensitive failure code."""


def site_of(url: str) -> str:
    """Find the isolation key without accepting credentials or non-HTTPS URLs."""
    try:
        parsed = urlsplit(str(url).strip())
        host = (parsed.hostname or "").rstrip(".").lower().encode("idna").decode("ascii")
        port = parsed.port
    except (ValueError, UnicodeError):
        raise VaultError("bad_url") from None
    if parsed.scheme.lower() != "https" or not host or parsed.username is not None or parsed.password is not None:
        raise VaultError("bad_url")
    if port not in (None, 443) or len(host) > 253 or not re.fullmatch(r"[a-z0-9.-]+", host):
        raise VaultError("bad_url")
    if not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in host.split(".")):
        raise VaultError("bad_url")
    # The same service may use its canonical, mobile or short video hostname.
    if any(host == domain or host.endswith("." + domain) for domain in ("youtube.com", "youtu.be", "youtube-nocookie.com")):
        return "youtube"
    # Generic websites are separated by exact hostname. Two unrelated hosts
    # must not be grouped by an improvised public-suffix calculation.
    return "host:" + host


# Domains a named site's session may legitimately hold cookies for. A
# storage state captured while browsing can also contain third-party and
# identity-provider cookies; those must not be stored under, or delivered
# to, another site. The only IdP exception is explicit and exact-host:
# YouTube sign-in sets cookies on accounts.google.com, but a .google.com
# domain cookie would also be sent to unrelated Google services, so it is
# dropped like any other foreign cookie.
SITE_DOMAINS: dict[str, tuple[str, ...]] = {
    "youtube": ("youtube.com", "youtu.be", "youtube-nocookie.com"),
    "facebook": ("facebook.com", "fb.watch"),
    "tiktok": ("tiktok.com",),
    "instagram": ("instagram.com",),
    "deepseek": ("deepseek.com",),
    "arena": ("arena.ai",),
    "zai": ("z.ai",),
}
IDP_HOSTS: dict[str, tuple[str, ...]] = {
    "youtube": ("accounts.google.com",),
}
# Multi-label public suffixes a domain cookie must never be scoped to:
# .co.uk would be sent to every site under it. Without a full public
# suffix list this is a conservative denylist for the common cases, on top
# of the structural rules in _cookie_belongs.
_PUBLIC_SUFFIXES = frozenset({
    "co.uk", "org.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au",
    "co.nz", "com.br", "com.mx", "com.ar", "com.co", "com.pe", "com.ve",
    "co.jp", "co.kr", "co.in", "com.cn", "com.tw", "com.hk", "com.sg",
    "co.za", "com.tr", "com.pl", "com.ru", "com.ua", "github.io",
    "appspot.com", "herokuapp.com", "netlify.app", "vercel.app",
})


def _normalise_domain(value: Any) -> tuple[str, bool]:
    """(domain, had_leading_dot); domain is "" when malformed."""
    raw = str(value or "").strip().lower()
    leading_dot = raw.startswith(".")
    if raw.startswith(".."):
        return "", leading_dot
    domain = raw[1:] if leading_dot else raw
    domain = domain.rstrip(".")
    try:
        domain = domain.encode("idna").decode("ascii")
    except UnicodeError:
        return "", leading_dot
    if len(domain) > 253 or not re.fullmatch(r"[a-z0-9.-]+", domain) or ".." in domain:
        return "", leading_dot
    if not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
               for label in domain.split(".")):
        return "", leading_dot
    return domain, leading_dot


def _cookie_belongs(domain: str, leading_dot: bool, site: str) -> bool:
    """True when a cookie scoped to ``domain`` belongs to ``site``'s session.

    For an exact-host site only cookies that would actually be sent to
    that host are kept: host-only cookies for the host itself, and domain
    cookies (leading dot) scoped to a parent domain that is not a public
    suffix. A cookie scoped to a subdomain is dropped: it is never sent
    to the site host, and keeping it would leak it to that subdomain.
    For a named site, cookies scoped to the service's own domains or
    their subdomains are kept, plus the explicit exact-host IdP list.
    """
    if not domain or domain in _PUBLIC_SUFFIXES or "." not in domain:
        return False
    if site.startswith("host:"):
        host = site[5:]
        if domain == host:
            return True
        return leading_dot and host.endswith("." + domain)
    if domain in IDP_HOSTS.get(site, ()):
        return True
    return any(domain == base or domain.endswith("." + base)
               for base in SITE_DOMAINS.get(site, ()))


def _origin_belongs(origin: Any, site: str) -> bool:
    try:
        parsed = urlsplit(str(origin or ""))
        host = (parsed.hostname or "").rstrip(".").lower().encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        return False
    if parsed.scheme.lower() != "https" or not host:
        return False
    if site.startswith("host:"):
        return host == site[5:]
    if host in IDP_HOSTS.get(site, ()):
        return True
    return any(host == base or host.endswith("." + base)
               for base in SITE_DOMAINS.get(site, ()))


def filter_storage(storage: dict[str, Any], site: str) -> dict[str, Any]:
    """Copy of a storage state holding only ``site``'s cookies and origins.

    Applied when saving and when loading, so a state stored before this
    filtering existed is cleaned on its way out as well. Unknown extra
    fields are dropped rather than carried along.
    """
    cookies = []
    for cookie in storage.get("cookies") or []:
        if not isinstance(cookie, dict):
            continue
        domain, leading_dot = _normalise_domain(cookie.get("domain"))
        if _cookie_belongs(domain, leading_dot, site):
            cookies.append(cookie)
    origins = [origin for origin in storage.get("origins") or []
               if isinstance(origin, dict) and _origin_belongs(origin.get("origin"), site)]
    return {"cookies": cookies, "origins": origins}


def valid_site(site: str) -> bool:
    if site in {"youtube", "facebook", "tiktok", "instagram", "deepseek", "arena", "zai"}:
        return True
    if not isinstance(site, str) or not site.startswith("host:"):
        return False
    try:
        return site_of("https://" + site[5:]) == site
    except VaultError:
        return False


def _secret() -> bytes:
    value = os.getenv("WEB_SESSION_KEY", "").strip()
    if len(value) < 32:
        raise VaultError("not_configured")
    return value.encode("utf-8")


def _identity(owner: str) -> str:
    try:
        return social_vault.address(owner)
    except social_vault.AccountError:
        raise VaultError("identity") from None


def _key(owner: str, site: str) -> bytes:
    if not isinstance(site, str) or not site or len(site) > 270:
        raise VaultError("site")
    info = b"michiflin-browser-v1\0" + _identity(owner).encode() + b"\0" + site.encode()
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"michiflin-browser-v1", info=info).derive(_secret())


def _path(owner: str, site: str) -> Path:
    # HMAC obscures account addresses and service names in backup filenames.
    secret = _secret()
    account = hmac.new(secret, b"user\0" + _identity(owner).encode(), hashlib.sha256).hexdigest()
    website = hmac.new(secret, b"site\0" + site.encode(), hashlib.sha256).hexdigest()
    return config.CONFIG_DIR / "browser-sessions-v1" / account / (website + ".enc")


def _cipher(owner: str, site: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(_key(owner, site)))


def load(owner: str, site: str) -> dict[str, Any] | None:
    target = _path(owner, site)
    try:
        if not target.is_file():
            # One-time migration only: the new UI has no promoted site aliases.
            legacy_domains = {"facebook.com": "facebook", "fb.watch": "facebook", "tiktok.com": "tiktok",
                              "instagram.com": "instagram", "deepseek.com": "deepseek", "arena.ai": "arena", "z.ai": "zai"}
            host = site[5:] if site.startswith("host:") else ""
            legacy = next((name for domain, name in legacy_domains.items() if host == domain or host.endswith("." + domain)), "")
            if legacy:
                previous = load(owner, legacy)
                if previous is not None:
                    save(owner, site, previous)
                    expected = filter_storage(previous, site)
                    if load(owner, site) != expected:
                        raise VaultError("vault")
                    _path(owner, legacy).unlink(missing_ok=True)
                    return expected
            return None
        if target.stat().st_size > MAX_STATE_BYTES * 2:
            raise ValueError("oversized")
        raw = target.read_bytes()
        value = json.loads(_cipher(owner, site).decrypt(raw))
        if not isinstance(value, dict) or value.get("owner") != _identity(owner) or value.get("site") != site:
            raise ValueError("binding")
        state = value.get("storage")
        if not isinstance(state, dict) or not isinstance(state.get("cookies"), list) or not isinstance(state.get("origins"), list):
            raise ValueError("format")
        # Clean on the way out too: states stored before per-site filtering
        # may still hold other sites' cookies.
        return filter_storage(state, site)
    except (OSError, ValueError, TypeError, InvalidToken):
        raise VaultError("vault") from None


def save(owner: str, site: str, storage: dict[str, Any]) -> None:
    if not isinstance(storage, dict) or not isinstance(storage.get("cookies"), list) or not isinstance(storage.get("origins"), list):
        raise VaultError("format")
    try:
        plain = json.dumps({"owner": _identity(owner), "site": site, "storage": storage},
                           separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    except (ValueError, TypeError):
        raise VaultError("format") from None
    if len(plain) > MAX_STATE_BYTES:
        raise VaultError("too_large")
    # Only this site's cookies/origins are stored; foreign and IdP cookies
    # captured while browsing never enter another site's session.
    plain = json.dumps({"owner": _identity(owner), "site": site,
                        "storage": filter_storage(storage, site)},
                       separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    target = _path(owner, site)
    cipher = _cipher(owner, site)
    try:
        config.CONFIG_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        config.CONFIG_DIR.chmod(0o700)
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        target.parent.parent.chmod(0o700)
        target.parent.chmod(0o700)
        if not target.exists() and sum(1 for path in target.parent.glob("*.enc") if path.is_file()) >= MAX_SITES:
            raise VaultError("site_limit")
    except OSError:
        raise VaultError("vault") from None
    # Random temp names avoid collisions if two authorized saves race.
    temporary = target.parent / ("." + secrets.token_hex(12) + ".tmp")
    try:
        fd = os.open(str(temporary), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(cipher.encrypt(plain))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except OSError:
        raise VaultError("vault") from None
    finally:
        temporary.unlink(missing_ok=True)
    # The saved visual session is separate from reader cookies, but a change
    # should conservatively invalidate any in-flight reader result for its owner.
    from . import reader
    reader.invalidate_sender(owner)


def remove(owner: str, site: str) -> bool:
    target = _path(owner, site)
    try:
        existed = target.exists()
        target.unlink(missing_ok=True)
    except OSError:
        raise VaultError("vault") from None
    from . import reader
    reader.invalidate_sender(owner)
    return existed
