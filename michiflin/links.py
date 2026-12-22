"""Tappable navigation: URLs become chat commands that prefill the input box.

Delta Chat turns "/command" tokens into taps that fill the draft instead of opening a
browser, so every URL the bot lists is offered as /v_<token>, /pdf_<token>, etc.
Each token is random (~129 bits, lowercase base36: the parser lowercases the
head and splits on "_"), bound to the person it was issued to and to one
canonical action, and expires after state.LINK_TTL_SECONDS. Resolution
requires that same owner and action, so a token cannot be enumerated,
borrowed by another user, or replayed under a different command.
"""
from __future__ import annotations

import re
from urllib.parse import quote

from . import state
from .util import compact, host_of, unlinked

# Every spelling that can carry a link token, mapped to the canonical action
# the token is bound to. Aliases of one command share the binding (a token
# issued as /v_ also works as /leer_); a different command never does.
ACTIONS = {
    "v": "web", "web": "web", "leer": "web", "read": "web", "vista": "web",
    "preview": "web", "abrir": "web", "open": "web",
    "pdf": "pdf",
    "cap": "capture", "captura": "capture", "capturar": "capture",
    "screenshot": "capture",
    "dl": "download", "d": "download", "descargar": "download",
    "bajar": "download", "download": "download",
    "a": "audio", "audio": "audio", "mp3": "audio", "musica": "audio",
    "música": "audio", "music": "audio",
    "vid": "video", "video": "video",
    "info": "info", "calidades": "info", "qualities": "info",
    "mas": "more", "más": "more", "more": "more",
    "subtitulos": "transcript", "transcript": "transcript",
    "subtitles": "transcript", "subs": "transcript",
    "transcripcion": "transcript",
    "estimar": "estimar", "estimate": "estimar",
}

# A current token, or a legacy sequential k<N> id (recognised only so the
# user gets "enlace caducado" instead of a prompt/search; never resolved).
_TOKEN_RE = re.compile(r"(?:[0-9a-z]{%d}|k[0-9a-z]{1,12})\Z" % state.LINK_TOKEN_LENGTH)

_bot_address = ""


def set_bot_address(address: str) -> None:
    global _bot_address
    _bot_address = address or ""


def canonical(action: str) -> str:
    action = (action or "").strip().lower()
    return ACTIONS.get(action, action)


def is_token(value: str) -> bool:
    """True when value looks like a link token (current or legacy)."""
    return bool(_TOKEN_RE.match((value or "").strip().lower()))


def _owner(owner: str | None) -> str:
    """The binding identity: request sender, relay aliases folded to the
    primary grant address so chat and mini-app agree on the owner."""
    if owner is None:
        owner = state.request_sender()
    owner = (owner or "").strip().lower()
    if owner:
        from . import community
        owner = community.canonical_address(owner)
    return owner


def command(action: str, url: str, suffix: str = "", owner: str | None = None) -> str:
    owner = _owner(owner)
    token = state.link_id(url, owner, canonical(action))
    return f"/{action}_{token}" + (f"_{suffix}" if suffix else "")


def mailto(url: str, action: str = "") -> str:
    """HTML link that opens a new message to the bot with the URL (or a command) as body."""
    body = f"{('/' + action + ' ') if action else ''}{url}"
    return f"mailto:{_bot_address}?body={quote(body, safe='')}" if _bot_address else url


def resolve(token: str, action: str = "", owner: str | None = None) -> str:
    """URL only for the owner+action the token was issued to; "" otherwise."""
    return state.resolve_link(token, _owner(owner), canonical(action))


def entry(index: int, title: str, url: str, snippet: str = "", action: str = "v",
          owner: str | None = None) -> str:
    """One compact search/listing line: title, unlinked host, tap command."""
    lines = [f"{index}. {compact(title, 110) or unlinked(host_of(url))}"]
    if snippet:
        lines.append(f"   {compact(snippet, 170)}")
    lines.append(f"   {unlinked(host_of(url))} · {command(action, url, owner=owner)}")
    return "\n".join(lines)
