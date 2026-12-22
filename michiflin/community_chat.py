"""Private feedback tickets and stable legacy identity for the single help group.

The historical storage key/salt remains solely to preserve ticket ownership and bans.
"""
from __future__ import annotations
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any
from . import community, config, state
from .util import tr
_lock = threading.RLock()
_fb_hits: dict[str, list[float]] = {}
MAX_FEEDBACK = 200
FEEDBACK_RATE_MAX = 5
FEEDBACK_RATE_WINDOW = 3600
# Compatibility path for cleanup/tests; retired media is never read by the new group.
MEDIA_DIR = Path(os.getenv("MICHIFLIN_COMM_MEDIA_DIR", "/tmp/michiflin_comm_media"))

class CommunityError(ValueError):
    """Localized user-facing error."""


def _store() -> dict[str, Any]:
    root = state.data.setdefault("community_chat", {})
    if not isinstance(root.get("salt"), str) or len(root["salt"]) < 32:
        root["salt"] = secrets.token_hex(24)
    return root


def _fb_store() -> dict[str, Any]:
    root = state.data.setdefault("feedback_tickets", {})
    root.setdefault("seq", 0)
    root.setdefault("items", [])
    return root


def _canonical_identity(address: str) -> tuple[str, str]:
    """Return (canonical_addr, key_digest_or_addr) — never exposed to clients."""
    canon = community.canonical_address(str(address or "").strip().lower())
    rec = community.record(canon)
    key_digest = str(rec.get("key") or "") if isinstance(rec, dict) else ""
    return canon, (key_digest or canon)


def _uid_for(address: str, salt: str) -> tuple[str, str]:
    """Opaque 10-hex uid + stable key hash (for relay-proof bans)."""
    _canon, key_token = _canonical_identity(address)
    uid = hmac.new(salt.encode("utf-8"), f"uid:{key_token}".encode("utf-8"), hashlib.sha256).hexdigest()[:10]
    key_hash = hmac.new(salt.encode("utf-8"), f"ban:{key_token}".encode("utf-8"), hashlib.sha256).hexdigest()[:20]
    return uid, key_hash






def _is_banned(uid: str, key_hash: str, root: dict[str, Any]) -> bool:
    return uid in (root.get("bans") or {}) or key_hash in (root.get("banned_keys") or [])


















def _check_rate(bucket: dict[str, list[float]], key: str, limit: int, window: int) -> bool:
    now = time.monotonic()
    hits = [t for t in bucket.get(key, []) if now - t < window]
    if len(hits) >= limit:
        bucket[key] = hits
        return False
    hits.append(now)
    bucket[key] = hits
    return True










def handle_community(address: str, args: dict[str, Any], locale: str = "es", display_name: str = "") -> dict[str, Any]:
    from .help_group import handle
    return handle(address, args, locale, display_name)




# ---------------------------------------------------------------------------
# Private Feedback tickets (anonymous uid + alias; zero emails exposed).
# ---------------------------------------------------------------------------
def _feedback_revision(ticket: dict[str, Any]) -> int:
    return max(int(ticket.get("revision") or 0), 1 + len(ticket.get("replies") or []))


def _feedback_read_revision(ticket: dict[str, Any], admin_view: bool) -> int:
    side = "admin" if admin_view else "user"
    current = _feedback_revision(ticket)
    return min(current, max(0, int(ticket.get(side + "_read_revision", current - int(bool(ticket.get("unread_" + side)))))))


def _feedback_unread(ticket: dict[str, Any], admin_view: bool) -> bool:
    return _feedback_read_revision(ticket, admin_view) < _feedback_revision(ticket)


def feedback_audience(actor: str, ticket_id: str) -> set[str]:
    """Internal routing only. No address or UID is returned to the app."""
    with _lock, state.lock:
        root = _store()
        ticket = next((t for t in _fb_store()["items"] if t.get("id") == ticket_id), None)
        if not ticket:
            return set()
        if not config.is_owner_admin(actor):
            return set(config.owner_admin_addresses())
        candidates = {str(e.get("addr") or "").strip().lower()
                      for e in state.data.get("apps", {}).values() if isinstance(e, dict)}
        return {a for a in candidates if a and _uid_for(a, root["salt"])[0] == ticket.get("uid") and a != actor}


def handle_feedback(address: str, args: dict[str, Any], locale: str = "es") -> dict[str, Any]:
    action = str(args.get("do") or "list").strip().lower()
    now = int(time.time())
    is_owner = config.is_owner_admin(str(address or "").strip().lower())
    with _lock, state.lock:
        croot = _store()
        fb = _fb_store()
        uid, _ = _uid_for(address, croot["salt"])
        prof = (state.data.get("help_group", {}).get("members") or {}).get(uid) or (croot.get("profiles") or {}).get(uid)
        alias = (prof or {}).get("alias") or f"user-{uid[:5]}"
        items: list[dict[str, Any]] = fb["items"]

        visible = list(reversed(items)) if is_owner else [t for t in reversed(items) if t.get("uid") == uid]
        if action == "summary":
            unread = [t for t in visible if _feedback_unread(t, is_owner)]
            return {"active": bool(is_owner or visible), "unread_count": len(unread),
                    "tickets": [{"id": t["id"], "revision": _feedback_revision(t)} for t in unread[:80]]}

        if action in {"get", "read"}:
            tid = str(args.get("id") or "").strip().upper()
            ticket = next((t for t in visible if t.get("id") == tid), None)
            if ticket is None:
                raise CommunityError(tr(locale, "Ticket no encontrado.", "Ticket not found."))
            if action == "read":
                revision = args.get("revision")
                if type(revision) is not int or not 1 <= revision <= _feedback_revision(ticket):
                    raise CommunityError(tr(locale, "Revisión de lectura inválida.", "Invalid read revision."))
                side = "admin" if is_owner else "user"
                ticket[side + "_read_revision"] = max(revision, _feedback_read_revision(ticket, is_owner))
                ticket["unread_" + side] = _feedback_unread(ticket, is_owner)
                ticket[side + "_read_at"] = now
                state.save()
            return {"ok": True, "ticket": _public_ticket(ticket, uid, is_owner)}

        if action == "submit":
            if not is_owner and not _check_rate(_fb_hits, uid, FEEDBACK_RATE_MAX, FEEDBACK_RATE_WINDOW):
                raise CommunityError(tr(locale,
                    "Límite de 5 envíos de feedback por hora. Intenta más tarde.",
                    "Limit of 5 feedback tickets per hour. Please try again later."))
            cat = str(args.get("category") or "idea").lower()
            if cat not in {"bug", "idea", "ai", "other"}:
                cat = "other"
            text = re.sub(r"\r\n?", "\n", str(args.get("text") or "")).strip()
            if len(text) < 5 or len(text) > 1200:
                raise CommunityError(tr(locale,
                    "Describe tu mensaje entre 5 y 1200 caracteres.",
                    "Write between 5 and 1200 characters."))
            ver = str(args.get("version") or "")[:20]
            fb["seq"] = int(fb.get("seq") or 0) + 1
            code = f"FB-{fb['seq']:03d}"
            ticket = {
                "id": code,
                "uid": uid,
                "alias": alias,
                "category": cat,
                "text": text,
                "version": ver,
                "at": now,
                "status": "open",
                "replies": [],
                "unread_user": False,
                "unread_admin": True,
                "revision": 1, "user_read_revision": 1, "admin_read_revision": 0,
            }
            items.append(ticket)
            if len(items) > MAX_FEEDBACK:
                del items[:-MAX_FEEDBACK]
            state.save()
            return {"ok": True, "ticket": _public_ticket(ticket, uid, is_owner)}

        if action == "reply":
            tid = str(args.get("id") or "").strip().upper()
            text = re.sub(r"\r\n?", "\n", str(args.get("text") or "")).strip()
            if not text or len(text) > 1000:
                raise CommunityError(tr(locale, "Respuesta vacía o demasiado larga.", "Empty or too long reply."))
            ticket = next((x for x in items if x.get("id") == tid), None)
            if not ticket:
                raise CommunityError(tr(locale, "Ticket no encontrado.", "Ticket not found."))
            if not is_owner and ticket.get("uid") != uid:
                raise CommunityError(tr(locale, "Sin permiso para responder este ticket.",
                                        "No permission to reply to this ticket."))
            if not is_owner and ticket.get("status") != "open":
                raise CommunityError(tr(locale, "Este ticket está cerrado.",
                                        "This ticket is closed."))
            # Materialize the old read positions BEFORE advancing the content revision.
            ticket["admin_read_revision"] = _feedback_read_revision(ticket, True)
            ticket["user_read_revision"] = _feedback_read_revision(ticket, False)
            ticket["revision"] = _feedback_revision(ticket) + 1
            ticket.setdefault("replies", []).append({
                "revision": ticket["revision"],
                "by": "admin" if is_owner else "user",
                "alias": "Admin" if is_owner else alias,
                "text": text,
                "at": now,
            })
            ticket[("admin" if is_owner else "user") + "_read_revision"] = ticket["revision"]
            if is_owner:
                ticket["unread_user"] = True
                ticket["unread_admin"] = False
            else:
                ticket["unread_admin"] = True
            state.save()
            return {"ok": True, "ticket": _public_ticket(ticket, uid, is_owner)}

        if action in {"close", "reopen"}:
            tid = str(args.get("id") or "").strip().upper()
            ticket = next((x for x in items if x.get("id") == tid), None)
            if not ticket:
                raise CommunityError(tr(locale, "Ticket no encontrado.", "Ticket not found."))
            if not is_owner and (action == "reopen" or ticket.get("uid") != uid):
                raise CommunityError(tr(locale, "Sin permiso.", "Permission denied."))
            ticket["status"] = "closed" if action == "close" else "open"
            state.save()
            return {"ok": True, "ticket": _public_ticket(ticket, uid, is_owner)}

        if action == "delete":
            if not is_owner:
                raise CommunityError(tr(locale, "Solo el administrador puede eliminar tickets.",
                                        "Only the administrator can delete tickets."))
            tid = str(args.get("id") or "").strip().upper()
            before = len(items)
            fb["items"] = [x for x in items if x.get("id") != tid]
            if len(fb["items"]) == before:
                raise CommunityError(tr(locale, "Ticket no encontrado.", "Ticket not found."))
            state.save()
            return {"ok": True, "deleted": tid}

        if action == "clear_all":
            if not is_owner:
                raise CommunityError(tr(locale, "Solo el administrador puede vaciar los tickets.",
                                        "Only the administrator can clear all tickets."))
            cleared = len(items)
            fb["items"] = []
            # Keep seq monotonic: reusing FB-001 would let a stale push or UI
            # point at a different person's new ticket.
            state.save()
            return {"ok": True, "cleared": cleared}

        # Default: list (owner sees all; users see only their own tickets)
        visible = list(reversed(items)) if is_owner else [x for x in reversed(items) if x.get("uid") == uid]
        counts = {"all": len(visible), "open": 0, "closed": 0, "idea": 0, "bug": 0, "ai": 0, "other": 0}
        for x in visible:
            counts["open" if x.get("status") == "open" else "closed"] += 1
            cat = x.get("category") if x.get("category") in {"idea", "bug", "ai", "other"} else "other"
            counts[cat] += 1
        return {
            "admin": is_owner,
            "tickets": [_public_ticket(x, uid, is_owner) for x in visible[:80]],
            "open_count": sum(1 for x in items if x.get("status") == "open"),
            "counts": counts,
        }


def _public_ticket(t: dict[str, Any], viewer_uid: str, is_owner: bool) -> dict[str, Any]:
    return {
        "id": t["id"],
        "alias": t.get("alias", "anon"),
        "mine": t.get("uid") == viewer_uid,
        "category": t.get("category", "other"),
        "text": t.get("text", ""),
        "version": t.get("version", ""),
        "at": int(t.get("at") or 0),
        "status": t.get("status", "open"),
        "replies": list(t.get("replies") or []),
        "revision": _feedback_revision(t),
        "unread": _feedback_unread(t, is_owner),
        "recipient_read_revision": _feedback_read_revision(t, not is_owner),
        "can_reply": is_owner or (t.get("uid") == viewer_uid and t.get("status") == "open"),
    }
