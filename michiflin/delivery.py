"""Optional server-side delivery adapter. No provider or credential lives here.

Only trusted startup code may register an adapter. Requests can select a method,
but can never name a module, endpoint, credential or executable to load.
"""
from __future__ import annotations

import contextvars
import re
import threading
from contextlib import contextmanager
from typing import Any, BinaryIO, Callable
from urllib.parse import urlsplit

_method = contextvars.ContextVar('delivery_method', default='chat')
_lock = threading.RLock()
_handler: Callable[..., dict[str, Any]] | None = None
_limit = 0


class DeliveryError(ValueError):
    """A non-sensitive, stable error code."""


# Only trusted adapters can report these exact, definitive no-upload outcomes.
# Unknown failures remain uncertain: never infer safety from arbitrary text.
REJECTED_CODES = frozenset({'delivery_capacity', 'delivery_preflight', 'delivery_denied'})


class RejectedDelivery(DeliveryError):
    """The adapter confirmed no successful PUT; only explicit retry is allowed."""


def configure(handler: Callable[..., dict[str, Any]] | None, maximum: int = 0) -> None:
    """Internal startup hook, not an RPC operation."""
    if handler is not None and (not callable(handler) or type(maximum) is not int or maximum <= 0):
        raise DeliveryError('invalid_adapter')
    global _handler, _limit
    with _lock:
        _handler, _limit = handler, maximum if handler is not None else 0


MAX_LINK_BYTES = 4 * 1024 ** 3  # sane ceiling even if an adapter reports ~unlimited


def capabilities() -> dict[str, Any]:
    with _lock:
        return {'link': _handler is not None, 'max_bytes': min(_limit, MAX_LINK_BYTES)}


def current() -> str:
    return _method.get()


@contextmanager
def select(method: Any = 'chat'):
    if method not in ('chat', 'link'):
        raise DeliveryError('delivery_method')
    if method == 'link' and not capabilities()['link']:
        raise DeliveryError('delivery_unavailable')
    token = _method.set(method)
    try:
        yield
    finally:
        _method.reset(token)


def transfer(source: BinaryIO, *, size: int, sha256: str, cancelled: Callable[[], bool],
             progress: Callable[[str, int, int], None], filename: str = "download.bin") -> dict[str, Any]:
    with _lock:
        handler, maximum = _handler, _limit
    if handler is None:
        raise DeliveryError('delivery_unavailable')
    if type(size) is not int or not 0 < size <= min(maximum, MAX_LINK_BYTES) or not isinstance(sha256, str) or not re.fullmatch('[0-9a-f]{64}', sha256):
        raise DeliveryError('delivery_limit')
    if cancelled():
        raise DeliveryError('delivery_interrupted')
    from .util import clean_filename
    filename = clean_filename(str(filename).replace("\\", "/").split("/")[-1])[:180] or "download.bin"
    try:
        result = handler(source, size=size, sha256=sha256, cancelled=cancelled, progress=progress, filename=filename)
        if not isinstance(result, dict):
            raise ValueError()
        if set(result) == {'error'} and isinstance(result['error'], str) and result['error'] in REJECTED_CODES:
            raise RejectedDelivery(result['error'])
        url = result.get('url')
        parsed = urlsplit(url)
        if (not isinstance(url, str) or len(url) > 16384 or any(ord(c) <= 32 or ord(c) == 127 for c in url) or
                parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.fragment or
                result.get('size') != size or result.get('sha256') != sha256):
            raise ValueError()
    except DeliveryError as exc:
        if isinstance(exc, RejectedDelivery) and str(exc) in REJECTED_CODES:
            raise
        # An adapter exception is not a trusted diagnostic channel.
        raise DeliveryError('delivery_uncertain') from None
    except Exception:
        # The adapter may wrap HTTP exceptions that contain credentials/URLs.
        raise DeliveryError('delivery_uncertain') from None
    if cancelled():
        raise DeliveryError('delivery_interrupted')
    # Never expose arbitrary adapter diagnostics or server response objects.
    return {'url': url, 'size': size, 'sha256': sha256}
