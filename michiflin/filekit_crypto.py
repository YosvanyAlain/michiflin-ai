"""Ephemeral envelopes for sensitive file data carried by WebXDC updates.

Only ciphertext is sent in an update. The X25519 private key lives in this bot
process and is discarded on restart; request/session guards reject stale work.

Envelope v2 (current mini-app) separates every use cryptographically:

    {v: 2, purpose, keyId, sender, exp, ephemeral, nonce, ciphertext}

* ``purpose`` is one of :data:`PURPOSES` (or :data:`REPLY_PURPOSES` for bot
  replies) and is bound into both the HKDF ``info``
  (``michiflin-filekit/v2/<purpose>``) and the AEAD additional data, so an
  envelope sealed for one operation cannot be re-presented for another.
* ``sender`` is an opaque per-process tag for the authenticated sender,
  issued by the bot in the ``list`` response. The bot recomputes the expected
  tag from the verified sender and binds it into the AAD, so a captured
  envelope cannot be re-presented from another workspace/account.
* ``exp`` is a short expiry (unix seconds) bound into the AAD.
* The AAD also carries a hash of the operation context (the cleartext
  arguments, recomputed by the bot), so changing e.g. the target path,
  folder, name or selection inputs invalidates the envelope.
* Each v2 envelope is single-use: the bot remembers consumed
  (purpose, sender, ephemeral, nonce) fingerprints until expiry, so replay
  under a fresh request id is rejected.

Legacy v1 envelopes (no purpose/sender/expiry) are accepted only when the
caller proves the request came from the registered previous mini-app build
(``allow_legacy=True``, decided from the server-verified instance binding,
never from client arguments). Even then they are single-use per purpose,
with the single historical exception that one RAR password envelope may be
presented once for ``rar-list-password`` and once for
``rar-extract-password`` (the old client sealed it once for both steps).
Retiring the previous build registration therefore retires v1 acceptance.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
import time
from typing import Any, Iterable

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .filekit import FileKitError

_INFO_V1 = b"michiflin-filekit-password-v1"
_REPLY_V1 = b"michiflin-filekit-reply-v1"
_PREFIX_V2 = "michiflin-filekit/v2"

PURPOSES = frozenset({
    "import-digest",
    "write-text",
    "join-hash",
    "rar-selection",
    "rar-list-password",
    "rar-extract-password",
    "archive-create-password",
    "archive-extract-password",
})
REPLY_PURPOSES = frozenset({"read-reply", "rar-list-reply"})

# Client envelopes live at most 30 minutes (the RAR password for the extract
# step is sealed before the member listing and waits for the user's choice;
# pending WebXDC requests are abandoned after 45 minutes). Replies get
# 45 minutes, matching the answer-cache / pending-request horizon.
ENVELOPE_TTL = 1800
REPLY_TTL = 2700
CLOCK_SKEW = 300
# Legacy envelopes have no expiry of their own; remember their fingerprints
# for a bounded window so the dual-acceptance period stays replay-resistant
# without growing without bound. The process key rotation on restart is the
# hard bound for v1.
_LEGACY_REPLAY_WINDOW = 6 * 3600
_REPLAY_CACHE_MAX = 32768

_PRIVATE = X25519PrivateKey.generate()
_KEY_ID = secrets.token_urlsafe(16)
_SENDER_SECRET = secrets.token_bytes(32)

_replay_lock = threading.Lock()
# fingerprint -> (retain_until, purposes already consumed)
_replay_cache: dict[bytes, tuple[float, frozenset[str]]] = {}


def _now() -> float:
    return time.time()


def _encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def sender_tag(sender: str) -> str:
    """Opaque per-process tag binding an envelope to one authenticated sender."""
    normalized = str(sender or "").strip().casefold()
    return hmac.new(_SENDER_SECRET, f"{_PREFIX_V2}/sender|{normalized}".encode("utf-8"),
                    hashlib.sha256).hexdigest()[:32]


def public_key(sender: str = "") -> dict[str, Any]:
    public = _PRIVATE.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    info: dict[str, Any] = {"keyId": _KEY_ID, "publicKey": _encode(public), "v": 2}
    if sender:
        info["sender"] = sender_tag(sender)
    return info


def context_hash(fields: Iterable[str]) -> str:
    """Hash an operation context identically in Python and in the mini-app.

    Fields are length-prefixed UTF-8, so no separator ambiguity is possible
    whatever paths or names the user chose.
    """
    digest = hashlib.sha256()
    for field in fields:
        raw = str(field).encode("utf-8")
        digest.update(len(raw).to_bytes(4, "big"))
        digest.update(raw)
    return digest.hexdigest()


def _aad(purpose: str, key_binding: str, tag: str, exp: int, context: Iterable[str]) -> bytes:
    return f"{_PREFIX_V2}|{purpose}|{key_binding}|{tag}|{exp}|{context_hash(context)}".encode("ascii")


def _info(purpose: str) -> bytes:
    return f"{_PREFIX_V2}/{purpose}".encode("ascii")


def _prune_replay_cache(now: float) -> None:
    if len(_replay_cache) <= 1024:
        return
    for fingerprint in [key for key, (until, _used) in _replay_cache.items() if until <= now]:
        del _replay_cache[fingerprint]


def _consume(fingerprint: bytes, purpose: str, retain_until: float, now: float,
             legacy_pair: bool = False) -> None:
    """Record a successfully decrypted envelope as used, or reject a replay.

    Called with ``_replay_lock`` held across the decrypt, so two concurrent
    presentations of the same envelope cannot both succeed.
    """
    _prune_replay_cache(now)
    entry = _replay_cache.get(fingerprint)
    if entry is not None and entry[0] > now:
        used = entry[1]
        # The one historical v1 flow: the same RAR password envelope was
        # sealed once and presented for listing and then for extraction.
        pair = {"rar-list-password", "rar-extract-password"}
        if not (legacy_pair and purpose in pair and used <= pair and purpose not in used):
            raise FileKitError("secret_expired")
        _replay_cache[fingerprint] = (max(entry[0], retain_until), used | {purpose})
        return
    if len(_replay_cache) >= _REPLAY_CACHE_MAX:
        # Fail closed rather than evicting a live fingerprint and reopening
        # its replay window.
        raise FileKitError("secret_expired")
    _replay_cache[fingerprint] = (retain_until, frozenset({purpose}))


def _fields(envelope: Any, max_bytes: int, expected_keys: set[str]) -> tuple[bytes, bytes, bytes]:
    if not isinstance(envelope, dict) or set(envelope) != expected_keys:
        raise ValueError("invalid envelope")
    values = [envelope.get(key) for key in ("ephemeral", "nonce", "ciphertext")]
    if any(not isinstance(value, str) for value in values) or len(values[0]) > 64 \
            or len(values[1]) > 32 or len(values[2]) > (max_bytes + 32) * 2:
        raise ValueError("invalid envelope")
    ephemeral, nonce, ciphertext = (base64.b64decode(value, validate=True) for value in values)
    if len(ephemeral) != 32 or len(nonce) != 12 or not 16 <= len(ciphertext) <= max_bytes + 16:
        raise ValueError("invalid envelope")
    return ephemeral, nonce, ciphertext


def _open(ephemeral: bytes, nonce: bytes, ciphertext: bytes, info: bytes, aad: bytes) -> str:
    peer = X25519PublicKey.from_public_bytes(ephemeral)
    shared = _PRIVATE.exchange(peer)
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=nonce, info=info).derive(shared)
    return ChaCha20Poly1305(key).decrypt(nonce, ciphertext, aad).decode("utf-8")


def _decrypt(envelope: Any, max_bytes: int, *, purpose: str, context: Iterable[str],
             sender: str, allow_legacy: bool) -> str:
    if purpose not in PURPOSES:
        raise FileKitError("secret_invalid")
    context = [str(field) for field in context]
    key_id = envelope.get("keyId") if isinstance(envelope, dict) else None
    if not isinstance(key_id, str) or len(key_id) > 64 or not key_id.isascii() \
            or not hmac.compare_digest(key_id, _KEY_ID):
        raise FileKitError("secret_expired")
    version = envelope.get("v", 1)
    now = _now()
    # Hold the replay lock across check + decrypt + consume so single-use is
    # atomic; ChaCha20-Poly1305 over at most 70 KB is sub-millisecond work.
    with _replay_lock:
        try:
            if version == 2 and type(version) is int:
                if envelope.get("purpose") != purpose:
                    raise FileKitError("secret_invalid")
                tag = envelope.get("sender")
                expected_tag = sender_tag(sender)
                if not isinstance(tag, str) or not hmac.compare_digest(tag, expected_tag):
                    raise FileKitError("secret_invalid")
                exp = envelope.get("exp")
                if type(exp) is not int:
                    raise FileKitError("secret_invalid")
                if exp < now - CLOCK_SKEW or exp > now + ENVELOPE_TTL + CLOCK_SKEW:
                    raise FileKitError("secret_expired")
                ephemeral, nonce, ciphertext = _fields(
                    envelope, max_bytes,
                    {"v", "purpose", "keyId", "sender", "exp", "ephemeral", "nonce", "ciphertext"})
                fingerprint = hashlib.sha256(
                    f"{purpose}|{tag}|".encode("ascii") + ephemeral + nonce).digest()
                entry = _replay_cache.get(fingerprint)
                if entry is not None and entry[0] > now:
                    raise FileKitError("secret_expired")
                text = _open(ephemeral, nonce, ciphertext, _info(purpose),
                             _aad(purpose, _KEY_ID, tag, exp, context))
                _consume(fingerprint, purpose, exp + CLOCK_SKEW, now)
                return text
            if version == 1 and "v" not in envelope:
                if not allow_legacy:
                    raise FileKitError("secret_invalid")
                ephemeral, nonce, ciphertext = _fields(
                    envelope, max_bytes, {"keyId", "ephemeral", "nonce", "ciphertext"})
                fingerprint = hashlib.sha256(b"v1|" + ephemeral + nonce + ciphertext).digest()
                entry = _replay_cache.get(fingerprint)
                if entry is not None and entry[0] > now:
                    pair = {"rar-list-password", "rar-extract-password"}
                    if not (purpose in pair and entry[1] <= pair and purpose not in entry[1]):
                        raise FileKitError("secret_expired")
                text = _open(ephemeral, nonce, ciphertext, _INFO_V1,
                             _INFO_V1 + b"|" + _KEY_ID.encode())
                _consume(fingerprint, purpose, now + _LEGACY_REPLAY_WINDOW, now, legacy_pair=True)
                return text
            raise FileKitError("secret_invalid")
        except FileKitError:
            raise
        except Exception:
            # Do not propagate parser or crypto exceptions that could echo data.
            raise FileKitError("secret_invalid") from None


def decrypt(envelope: Any, *, purpose: str, context: Iterable[str], sender: str,
            allow_legacy: bool = False) -> str:
    text = _decrypt(envelope, 4096, purpose=purpose, context=context,
                    sender=sender, allow_legacy=allow_legacy)
    if len(text) > 1024 or any(char in text for char in "\x00\r\n"):
        raise FileKitError("invalid_password")
    return text


def decrypt_text(envelope: Any, *, purpose: str, context: Iterable[str], sender: str,
                 allow_legacy: bool = False) -> str:
    return _decrypt(envelope, 70000, purpose=purpose, context=context,
                    sender=sender, allow_legacy=allow_legacy)


def encrypt_reply(public_key_b64: Any, data: bytes, *, purpose: str = "read-reply",
                  context: Iterable[str] = (), sender: str = "",
                  version: int = 2) -> dict[str, Any]:
    """Encrypt one response to an ephemeral key held only by the requesting UI.

    Version 2 binds purpose, sender, expiry and operation context exactly like
    client envelopes; version 1 is the legacy format for the registered
    previous build, which cannot open v2 replies.
    """
    try:
        if not isinstance(public_key_b64, str) or len(public_key_b64) != 44 \
                or not isinstance(data, bytes) or len(data) > 300000:
            raise ValueError("invalid reply key or data")
        peer_bytes = base64.b64decode(public_key_b64, validate=True)
        if len(peer_bytes) != 32:
            raise ValueError("invalid reply key")
        peer = X25519PublicKey.from_public_bytes(peer_bytes)
        private = X25519PrivateKey.generate()
        ephemeral = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        shared = private.exchange(peer)
        nonce = secrets.token_bytes(12)
        if version == 1:
            key = HKDF(algorithm=hashes.SHA256(), length=32, salt=nonce, info=_REPLY_V1).derive(shared)
            ciphertext = ChaCha20Poly1305(key).encrypt(
                nonce, data, _REPLY_V1 + b"|" + public_key_b64.encode("ascii"))
            return {"ephemeral": _encode(ephemeral), "nonce": _encode(nonce),
                    "ciphertext": _encode(ciphertext)}
        if version != 2 or purpose not in REPLY_PURPOSES or not sender:
            raise ValueError("invalid reply purpose")
        tag = sender_tag(sender)
        exp = int(_now()) + REPLY_TTL
        key = HKDF(algorithm=hashes.SHA256(), length=32, salt=nonce, info=_info(purpose)).derive(shared)
        ciphertext = ChaCha20Poly1305(key).encrypt(
            nonce, data, _aad(purpose, public_key_b64, tag, exp, [str(f) for f in context]))
        return {"v": 2, "purpose": purpose, "sender": tag, "exp": exp,
                "ephemeral": _encode(ephemeral), "nonce": _encode(nonce),
                "ciphertext": _encode(ciphertext)}
    except Exception:
        raise FileKitError("secret_invalid") from None
