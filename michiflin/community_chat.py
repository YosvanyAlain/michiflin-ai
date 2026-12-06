"""Privacy-preserving in-miniapp Community Chat and Private Feedback tickets.

Design invariants:
- ZERO email addresses or OpenPGP fingerprints are ever returned to any client.
  Every member is represented by an opaque server-salted HMAC uid + user-chosen alias.
- Pull-only by default: users who never open Comunidad receive zero status updates
  and zero Delta Chat notifications.
- Ephemeral storage budget:
  * Text messages live in a compact ring buffer (max 300/room) with automatic TTL
    expiration (24h / 72h / 7d) plus optional per-message burn timers (15m / 1h / 24h).
  * Temporary images (max 65 KB, client-compressed WebP/JPEG/PNG, EXIF stripped by
    canvas re-encode) are stored ONLY in volatile /tmp storage (TTL 4h, LRU cap 20 MB)
    and NEVER written into the encrypted state backup.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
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

ROOMS: tuple[dict[str, Any], ...] = (
    {"id": "anuncios", "es": "Anuncios", "en": "Notices", "admin_only": True, "default_locked": True, "default_ttl": 168,
     "desc_es": "Novedades oficiales y avisos del administrador.",
     "desc_en": "Official releases and admin notices."},
    {"id": "general", "es": "General", "en": "General", "admin_only": False, "default_locked": False, "default_ttl": 72,
     "desc_es": "Charla abierta con alias privado.",
     "desc_en": "Open chat with private aliases."},
)
ROOM_IDS = frozenset(r["id"] for r in ROOMS)
ALLOWED_REACTIONS = ("👍", "❤️", "😂", "🔥", "👀")
ALLOWED_COLORS = ("teal", "blue", "violet", "rose", "amber", "emerald", "indigo", "slate")
ALLOWED_EMOJIS = ("😺", "🦊", "🦉", "🐢", "🐙", "🐝", "🌟", "⚡", "🚀", "📚", "🎵", "🌿", "🎲", "🧭", "🛡️", "💬")
BURN_SECONDS = {"": 0, "15m": 900, "1h": 3600, "24h": 86400}
MUTE_SECONDS = {"off": 0, "15m": 900, "1h": 3600, "24h": 86400, "7d": 604800, "perm": 315360000}
VALID_TTL_HOURS = (24, 72, 168)
VALID_SLOW_MODES = (0, 10, 30, 60)

MAX_MESSAGES_PER_ROOM = 300
MAX_TEXT_LEN = 800
EDIT_WINDOW_SECONDS = 300
RENAME_COOLDOWN_SECONDS = 86400
MAX_REPORTS = 120
MAX_AUDIT = 120
MAX_FEEDBACK = 200
FEEDBACK_RATE_MAX = 5
FEEDBACK_RATE_WINDOW = 3600

# Volatile media cache — strictly OUTSIDE encrypted backups!
MEDIA_DIR = Path(os.getenv("MICHIFLIN_COMM_MEDIA_DIR", "/tmp/michiflin_comm_media"))
MEDIA_MAX_BYTES = 65_536       # 64 KiB raw binary cap per image
MEDIA_TTL_SECONDS = 4 * 3600   # 4 hours max
MEDIA_QUOTA_BYTES = 20 * 1024 * 1024  # 20 MiB total LRU cap

_ALIAS_RE = re.compile(r"^[A-Za-z0-9ÁÉÍÓÚáéíóúÑñÜü._-]{3,20}$")
_RESERVED_ALIAS_RE = re.compile(r"(?:^|[._-])(admin|administrador|moderator|moderador|mod|michiflin|bot|system|sistema|owner|staff|oficial|official)(?:$|[._-])", re.I)
_LINK_RE = re.compile(r"(?:https?://|www\.|[a-z0-9-]+\.(?:com|net|org|io|ru|cn|tk|xyz|me|gg|t\.me)/)", re.I)
_MENTION_RE = re.compile(r"@([A-Za-z0-9ÁÉÍÓÚáéíóúÑñÜü._-]{3,20})")
_MEDIA_ID_RE = re.compile(r"^[0-9a-f]{16,32}$")

_rate_hits: dict[str, list[float]] = {}
_fb_hits: dict[str, list[float]] = {}
_last_send_room: dict[tuple[str, str], float] = {}


class CommunityError(ValueError):
    """Localized user-facing error for community/feedback operations."""


def _store() -> dict[str, Any]:
    root = state.data.setdefault("community_chat", {})
    if not isinstance(root.get("salt"), str) or len(root["salt"]) < 32:
        root["salt"] = secrets.token_hex(24)
    root.setdefault("seq", 0)
    root.setdefault("profiles", {})     # uid -> {alias, alias_cf, color, emoji, renamed_at, notify, joined_at}
    root.setdefault("mods", [])         # [uid, ...]
    root.setdefault("mutes", {})        # uid -> until_ts
    root.setdefault("shadows", [])      # [uid, ...]
    root.setdefault("bans", {})         # uid -> {reason, at, key_hash}
    root.setdefault("banned_keys", [])  # [key_hash, ...]
    rooms = root.setdefault("rooms", {})
    for meta in ROOMS:
        rid = meta["id"]
        room = rooms.setdefault(rid, {})
        room.setdefault("ttl_hours", int(meta.get("default_ttl") or 72))
        room.setdefault("slow_mode", 0)
        room.setdefault("locked", bool(meta.get("default_locked")))
        room.setdefault("block_links", False)
        room.setdefault("pinned", [])
        room.setdefault("messages", [])
        room.setdefault("removed", [])
    # One-time v6.2 migration: default both non-General rooms to read-only (admin can still toggle anytime).
    if not root.get("rooms_ro_v2"):
        rooms["anuncios"]["locked"] = True
        if "ayuda" in rooms:
            rooms["ayuda"]["locked"] = True
        root["rooms_ro_v2"] = True
    root.setdefault("reports", [])
    root.setdefault("audit", [])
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


def _role_for(address: str, uid: str, root: dict[str, Any]) -> str:
    if config.is_owner_admin(str(address or "").strip().lower()):
        return "admin"
    if uid in (root.get("mods") or []):
        return "mod"
    return "user"


def _is_staff(role: str) -> bool:
    return role in {"admin", "mod"}


def _is_banned(uid: str, key_hash: str, root: dict[str, Any]) -> bool:
    return uid in (root.get("bans") or {}) or key_hash in (root.get("banned_keys") or [])


def _audit(root: dict[str, Any], actor_uid: str, actor_alias: str, action: str, detail: str) -> None:
    log = root.setdefault("audit", [])
    log.append({
        "at": int(time.time()),
        "by": actor_alias or actor_uid,
        "action": action[:40],
        "detail": detail[:160],
    })
    if len(log) > MAX_AUDIT:
        del log[:-MAX_AUDIT]


def _detect_image_mime(raw: bytes) -> str:
    if len(raw) < 12:
        return ""
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    return ""


def _prune_media_files(now: float) -> None:
    try:
        if not MEDIA_DIR.exists():
            return
        files: list[tuple[float, int, Path]] = []
        total = 0
        for p in MEDIA_DIR.iterdir():
            if not p.is_file() or not p.name.endswith(".json"):
                continue
            try:
                st = p.stat()
                if now - st.st_mtime > MEDIA_TTL_SECONDS:
                    p.unlink(missing_ok=True)
                    continue
                files.append((st.st_mtime, st.st_size, p))
                total += st.st_size
            except OSError:
                continue
        if total > MEDIA_QUOTA_BYTES:
            files.sort(key=lambda item: item[0])  # oldest first (LRU)
            for _mt, sz, p in files:
                if total <= MEDIA_QUOTA_BYTES * 0.8:
                    break
                try:
                    p.unlink(missing_ok=True)
                    total -= sz
                except OSError:
                    pass
    except OSError:
        pass


def _save_temp_image(b64_data: str, locale: str) -> dict[str, Any]:
    cleaned = str(b64_data or "").strip()
    if cleaned.startswith("data:"):
        cleaned = cleaned.split(",", 1)[-1]
    if not cleaned or len(cleaned) > 96_000:
        raise CommunityError(tr(locale, "La imagen supera el límite temporal (64 KB).",
                                "Image exceeds the temporary limit (64 KB)."))
    try:
        raw = base64.b64decode(cleaned, validate=True)
    except (ValueError, TypeError):
        raise CommunityError(tr(locale, "Imagen inválida.", "Invalid image.")) from None
    if not raw or len(raw) > MEDIA_MAX_BYTES:
        raise CommunityError(tr(locale, "La imagen comprimida debe pesar menos de 64 KB.",
                                "Compressed image must be under 64 KB."))
    mime = _detect_image_mime(raw)
    if not mime:
        raise CommunityError(tr(locale, "Solo se admiten imágenes WebP, JPEG o PNG.",
                                "Only WebP, JPEG or PNG images are supported."))
    now = time.time()
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(MEDIA_DIR, 0o700)
    except OSError:
        pass
    _prune_media_files(now)
    mid = secrets.token_hex(12)
    expires_at = int(now + MEDIA_TTL_SECONDS)
    record = {"mime": mime, "size": len(raw), "expires_at": expires_at, "data": base64.b64encode(raw).decode("ascii")}
    (MEDIA_DIR / f"{mid}.json").write_text(json.dumps(record), encoding="utf-8")
    return {"id": mid, "mime": mime, "size": len(raw), "expires_at": expires_at}


def _read_temp_image(mid: str) -> dict[str, Any] | None:
    if not _MEDIA_ID_RE.fullmatch(str(mid or "")):
        return None
    p = MEDIA_DIR / f"{mid}.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if int(data.get("expires_at") or 0) <= time.time():
            p.unlink(missing_ok=True)
            return None
        return data
    except (OSError, ValueError, TypeError):
        return None


def _delete_temp_image(mid: str) -> None:
    if _MEDIA_ID_RE.fullmatch(str(mid or "")):
        try:
            (MEDIA_DIR / f"{mid}.json").unlink(missing_ok=True)
        except OSError:
            pass


def _purge_expired(root: dict[str, Any], now: float) -> bool:
    """Purge expired text messages & stale mutes. Returns True if state changed."""
    changed = False
    mutes = root.get("mutes") or {}
    for u in [k for k, until in list(mutes.items()) if float(until or 0) <= now]:
        mutes.pop(u, None)
        changed = True
    for rid in ROOM_IDS:
        room = root["rooms"][rid]
        ttl = int(room.get("ttl_hours") or 72) * 3600
        pinned_set = set(room.get("pinned") or [])
        msgs = room.get("messages") or []
        kept: list[dict[str, Any]] = []
        room_changed = False
        for m in msgs:
            # Strip any legacy deleted tombstones so zero ghost notices remain.
            if m.get("deleted"):
                room_changed = True
                continue
            # Keep pinned admin/staff messages (without an explicit burn timer) from expiring away.
            is_pinned_sticky = m.get("id") in pinned_set and not m.get("burn")
            exp = float(m.get("expires_at") or (float(m.get("at") or 0) + ttl))
            if not is_pinned_sticky and exp <= now:
                media = m.get("media")
                if isinstance(media, dict) and media.get("id"):
                    _delete_temp_image(str(media["id"]))
                room_changed = True
                continue
            kept.append(m)
        if len(kept) > MAX_MESSAGES_PER_ROOM:
            for dropped in kept[:-MAX_MESSAGES_PER_ROOM]:
                media = dropped.get("media")
                if isinstance(media, dict) and media.get("id"):
                    _delete_temp_image(str(media["id"]))
            kept = kept[-MAX_MESSAGES_PER_ROOM:]
            room_changed = True
        if room_changed:
            changed = True
            room["messages"] = kept
            alive_ids = {m["id"] for m in kept}
            room["pinned"] = [pid for pid in (room.get("pinned") or []) if pid in alive_ids]
    return changed


def _public_message(msg: dict[str, Any], viewer_uid: str, now: float) -> dict[str, Any]:
    """Serialize a message cleanly without any email/key metadata."""
    reactions_out: dict[str, dict[str, Any]] = {}
    for emoji, uids in (msg.get("reactions") or {}).items():
        if uids:
            reactions_out[emoji] = {"n": len(uids), "me": viewer_uid in uids}
    poll_out = None
    poll = msg.get("poll")
    if isinstance(poll, dict):
        opts = []
        total_votes = 0
        for idx, opt in enumerate(poll.get("options") or []):
            voters = opt.get("voters") or []
            total_votes += len(voters)
            opts.append({"i": idx, "label": opt["label"], "n": len(voters), "me": viewer_uid in voters})
        poll_out = {"q": poll.get("q", ""), "total": total_votes, "options": opts}
    media_out = None
    media = msg.get("media")
    if isinstance(media, dict) and media.get("id"):
        exp = int(media.get("expires_at") or 0)
        alive = exp > now and (MEDIA_DIR / f"{media['id']}.json").is_file()
        media_out = {
            "id": media["id"],
            "mime": media.get("mime", "image/webp"),
            "size": int(media.get("size") or 0),
            "expires_at": exp,
            "expired": not alive,
        }
    return {
        "id": msg["id"],
        "seq": int(msg["seq"]),
        "room": msg["room"],
        "uid": msg["uid"],
        "me": msg["uid"] == viewer_uid,
        "alias": msg["alias"],
        "color": msg.get("color", "teal"),
        "emoji": msg.get("emoji", "💬"),
        "role": msg.get("role", "user"),
        "text": msg.get("text", ""),
        "at": int(msg["at"]),
        "edited": bool(msg.get("edited")),
        "deleted": bool(msg.get("deleted")),
        "burn": msg.get("burn", ""),
        "expires_at": int(msg.get("expires_at") or 0),
        "reply": msg.get("reply"),
        "reactions": reactions_out,
        "poll": poll_out,
        "media": media_out,
        "mentions": msg.get("mentions") or [],
    }


def _check_rate(bucket: dict[str, list[float]], key: str, limit: int, window: int) -> bool:
    now = time.monotonic()
    hits = [t for t in bucket.get(key, []) if now - t < window]
    if len(hits) >= limit:
        bucket[key] = hits
        return False
    hits.append(now)
    bucket[key] = hits
    return True


def _validate_alias(raw: str, role: str, uid: str, root: dict[str, Any], locale: str) -> str:
    alias = str(raw or "").strip().lstrip("@")
    if not _ALIAS_RE.fullmatch(alias):
        raise CommunityError(tr(locale,
            "El alias debe tener 3–20 caracteres (letras, números, . _ -).",
            "Alias must be 3–20 characters (letters, numbers, . _ -)."))
    if not _is_staff(role) and _RESERVED_ALIAS_RE.search(alias):
        raise CommunityError(tr(locale,
            "Ese alias contiene una palabra reservada del equipo.",
            "That alias uses a reserved staff word."))
    cf = alias.casefold()
    for other_uid, prof in (root.get("profiles") or {}).items():
        if other_uid != uid and str(prof.get("alias_cf") or "") == cf:
            raise CommunityError(tr(locale,
                "Ese alias ya está en uso. Elige otro.",
                "That alias is already taken. Please choose another."))
    return alias


def _require_profile(uid: str, root: dict[str, Any], locale: str) -> dict[str, Any]:
    prof = (root.get("profiles") or {}).get(uid)
    if not isinstance(prof, dict) or not prof.get("alias"):
        raise CommunityError(tr(locale, "Elige primero tu alias privado para participar.",
                                "Pick your private alias first to join."))
    return prof


def _find_msg(root: dict[str, Any], room_id: str, msg_id: str) -> dict[str, Any] | None:
    if room_id not in ROOM_IDS:
        return None
    for m in root["rooms"][room_id]["messages"]:
        if m.get("id") == msg_id:
            return m
    return None


def _bump_seq(root: dict[str, Any]) -> int:
    root["seq"] = int(root.get("seq") or 0) + 1
    return root["seq"]


def handle_community(address: str, args: dict[str, Any], locale: str = "es") -> dict[str, Any]:
    """Dispatch all in-miniapp Community Chat operations."""
    action = str(args.get("do") or "sync").strip().lower()
    now = time.time()
    with _lock, state.lock:
        root = _store()
        dirty = _purge_expired(root, now)
        uid, key_hash = _uid_for(address, root["salt"])
        role = _role_for(address, uid, root)
        banned = _is_banned(uid, key_hash, root) and role != "admin"
        profile = (root.get("profiles") or {}).get(uid)

        if banned and action not in {"sync", "status"}:
            raise CommunityError(tr(locale,
                "Tu acceso a la comunidad fue suspendido por moderación.",
                "Your community access was suspended by moderation."))

        if action == "summary":
            if banned or not isinstance(profile, dict) or not profile.get("alias"):
                return {"subscribed": False, "rooms": []}
            return {"subscribed": True, "rooms": [
                {"id": meta["id"], "seq": max((int(m.get("seq") or 0)
                    for m in root["rooms"][meta["id"]]["messages"]
                    if not m.get("deleted") and not m.get("shadow") and m.get("uid") != uid), default=0)}
                for meta in ROOMS]}

        if action == "set_profile":
            alias = _validate_alias(args.get("alias", ""), role, uid, root, locale)
            color = str(args.get("color") or "teal").lower()
            if color not in ALLOWED_COLORS:
                color = "teal"
            emoji = str(args.get("emoji") or ("🛡️" if role == "admin" else "😺"))
            if emoji not in ALLOWED_EMOJIS:
                emoji = "😺"
            if isinstance(profile, dict) and profile.get("alias"):
                if profile["alias"].casefold() != alias.casefold() and role != "admin":
                    last_ren = float(profile.get("renamed_at") or 0)
                    if now - last_ren < RENAME_COOLDOWN_SECONDS:
                        hrs = max(1, int((RENAME_COOLDOWN_SECONDS - (now - last_ren)) // 3600))
                        raise CommunityError(tr(locale,
                            f"Puedes cambiar tu alias de nuevo en ~{hrs} h.",
                            f"You can change your alias again in ~{hrs} h."))
                renamed_at = now if profile["alias"].casefold() != alias.casefold() else profile.get("renamed_at", 0)
                profile.update({"alias": alias, "alias_cf": alias.casefold(), "color": color,
                                "emoji": emoji, "renamed_at": int(renamed_at)})
            else:
                profile = {
                    "alias": alias, "alias_cf": alias.casefold(), "color": color,
                    "emoji": emoji, "renamed_at": 0, "notify": "off", "joined_at": int(now),
                }
                root["profiles"][uid] = profile
            state.save()
            return {"ok": True, "profile": _public_profile(uid, profile, role, root, now)}

        if action == "set_notify":
            prof = _require_profile(uid, root, locale)
            mode = str(args.get("mode") or "off").lower()
            if mode not in {"off", "mentions"}:
                mode = "off"
            prof["notify"] = mode
            state.save()
            return {"ok": True, "notify": mode}

        if action == "get_media":
            mid = str(args.get("id") or "")
            item = _read_temp_image(mid)
            if not item:
                return {"id": mid, "expired": True}
            return {"id": mid, "expired": False, "mime": item["mime"], "size": item["size"],
                    "expires_at": item["expires_at"], "data": item["data"]}

        if action == "send":
            prof = _require_profile(uid, root, locale)
            room_id = str(args.get("room") or "general").lower()
            if room_id not in ROOM_IDS:
                raise CommunityError(tr(locale, "Sala desconocida.", "Unknown room."))
            meta = next(r for r in ROOMS if r["id"] == room_id)
            room = root["rooms"][room_id]
            if meta["admin_only"] and role != "admin":
                raise CommunityError(tr(locale, "Solo el administrador puede publicar en Anuncios.",
                                        "Only the administrator can post in Announcements."))
            if room.get("locked") and not _is_staff(role):
                raise CommunityError(tr(locale, "Esta sala está temporalmente en modo solo lectura.",
                                        "This room is temporarily in read-only mode."))
            mute_until = float((root.get("mutes") or {}).get(uid) or 0)
            if mute_until > now and not _is_staff(role):
                mins = max(1, int((mute_until - now) // 60))
                raise CommunityError(tr(locale,
                    f"Estás silenciado por moderación (~{mins} min restantes).",
                    f"You are muted by moderation (~{mins} min left)."))
            if not _is_staff(role):
                if not _check_rate(_rate_hits, uid, 8, 60):
                    raise CommunityError(tr(locale, "Demasiados mensajes seguidos. Espera unos segundos.",
                                            "Too many messages in a row. Please wait a few seconds."))
                slow = int(room.get("slow_mode") or 0)
                if slow > 0:
                    prev = _last_send_room.get((uid, room_id), 0.0)
                    wait = slow - (time.monotonic() - prev)
                    if wait > 0:
                        raise CommunityError(tr(locale,
                            f"Modo lento activo: espera {int(wait) + 1} s.",
                            f"Slow mode active: wait {int(wait) + 1} s."))
            text = re.sub(r"\r\n?", "\n", str(args.get("text") or "")).strip()
            text = re.sub(r"\n{4,}", "\n\n\n", text)
            if len(text) > MAX_TEXT_LEN:
                raise CommunityError(tr(locale,
                    f"Máximo {MAX_TEXT_LEN} caracteres por mensaje.",
                    f"Maximum {MAX_TEXT_LEN} characters per message."))
            if room.get("block_links") and not _is_staff(role) and _LINK_RE.search(text):
                raise CommunityError(tr(locale, "Los enlaces externos están desactivados en esta sala.",
                                        "External links are disabled in this room."))
            image_b64 = str(args.get("image") or "").strip()
            media = _save_temp_image(image_b64, locale) if image_b64 else None
            poll_in = args.get("poll")
            poll_obj = None
            if isinstance(poll_in, dict):
                pq = str(poll_in.get("q") or "").strip()[:160]
                raw_opts = [str(o or "").strip()[:60] for o in (poll_in.get("options") or []) if str(o or "").strip()]
                if pq and 2 <= len(raw_opts) <= 4:
                    poll_obj = {"q": pq, "options": [{"label": o, "voters": []} for o in raw_opts]}
            if not text and not media and not poll_obj:
                raise CommunityError(tr(locale, "Escribe un mensaje o adjunta una imagen.",
                                        "Write a message or attach an image."))
            burn = str(args.get("burn") or "")
            if burn not in BURN_SECONDS:
                burn = ""
            ttl_sec = BURN_SECONDS[burn] if burn else int(room.get("ttl_hours") or 72) * 3600
            reply_obj = None
            reply_to = str(args.get("reply_to") or "").strip()
            if reply_to:
                target = _find_msg(root, room_id, reply_to)
                if target and not target.get("deleted"):
                    reply_obj = {
                        "id": target["id"],
                        "alias": target["alias"],
                        "snippet": (target.get("text") or ("🖼️ Imagen" if target.get("media") else "📊 Encuesta"))[:90],
                    }
            mentions = sorted({m.casefold() for m in _MENTION_RE.findall(text)})[:6]
            seq = _bump_seq(root)
            msg = {
                "id": f"m{seq}-{secrets.token_hex(3)}",
                "seq": seq,
                "room": room_id,
                "uid": uid,
                "alias": prof["alias"],
                "color": prof.get("color", "teal"),
                "emoji": prof.get("emoji", "💬"),
                "role": role,
                "text": text,
                "at": int(now),
                "edited": False,
                "deleted": False,
                "shadow": uid in (root.get("shadows") or []) and not _is_staff(role),
                "burn": burn,
                "expires_at": int(now + ttl_sec),
                "reply": reply_obj,
                "reactions": {},
                "poll": poll_obj,
                "media": media,
                "mentions": mentions,
            }
            room["messages"].append(msg)
            if len(room["messages"]) > MAX_MESSAGES_PER_ROOM:
                dropped = room["messages"].pop(0)
                if isinstance(dropped.get("media"), dict):
                    _delete_temp_image(str(dropped["media"].get("id") or ""))
            _last_send_room[(uid, room_id)] = time.monotonic()
            state.save()
            return {"ok": True, "seq": seq, "message": _public_message(msg, uid, now)}

        if action == "edit":
            _require_profile(uid, root, locale)
            room_id = str(args.get("room") or "general").lower()
            m = _find_msg(root, room_id, str(args.get("id") or ""))
            if not m or m.get("deleted"):
                raise CommunityError(tr(locale, "Mensaje no encontrado.", "Message not found."))
            if m["uid"] != uid:
                raise CommunityError(tr(locale, "Solo puedes editar tus propios mensajes.",
                                        "You can only edit your own messages."))
            if now - float(m.get("at") or 0) > EDIT_WINDOW_SECONDS:
                raise CommunityError(tr(locale, "Pasaron más de 5 minutos; ya no se puede editar.",
                                        "Over 5 minutes elapsed; message can no longer be edited."))
            text = re.sub(r"\r\n?", "\n", str(args.get("text") or "")).strip()
            if not text or len(text) > MAX_TEXT_LEN:
                raise CommunityError(tr(locale, "Texto inválido o demasiado largo.", "Invalid or too long text."))
            if root["rooms"][room_id].get("block_links") and not _is_staff(role) and _LINK_RE.search(text):
                raise CommunityError(tr(locale, "Los enlaces están desactivados en esta sala.",
                                        "Links are disabled in this room."))
            m["text"] = text
            m["edited"] = True
            m["seq"] = _bump_seq(root)
            state.save()
            return {"ok": True, "seq": m["seq"], "message": _public_message(m, uid, now)}

        if action == "delete":
            prof = _require_profile(uid, root, locale)
            room_id = str(args.get("room") or "general").lower()
            m = _find_msg(root, room_id, str(args.get("id") or ""))
            if not m:
                raise CommunityError(tr(locale, "Mensaje no encontrado.", "Message not found."))
            if m["uid"] != uid and not _is_staff(role):
                raise CommunityError(tr(locale, "No tienes permiso para borrar este mensaje.",
                                        "You do not have permission to delete this message."))
            if isinstance(m.get("media"), dict):
                _delete_temp_image(str(m["media"].get("id") or ""))
            room = root["rooms"][room_id]
            mid = m["id"]
            room["messages"] = [x for x in room["messages"] if x.get("id") != mid]
            room["pinned"] = [pid for pid in (room.get("pinned") or []) if pid != mid]
            seq = _bump_seq(root)
            rem = room.setdefault("removed", [])
            rem.append({"id": mid, "seq": seq})
            if len(rem) > 120:
                del rem[:-120]
            if m["uid"] != uid:
                _audit(root, uid, prof["alias"], "delete", f"#{room_id} @{m['alias']} ({mid})")
            state.save()
            return {"ok": True, "seq": seq, "removed_id": mid}

        if action == "react":
            _require_profile(uid, root, locale)
            room_id = str(args.get("room") or "general").lower()
            emoji = str(args.get("emoji") or "")
            if emoji not in ALLOWED_REACTIONS:
                raise CommunityError(tr(locale, "Reacción no permitida.", "Unsupported reaction."))
            m = _find_msg(root, room_id, str(args.get("id") or ""))
            if not m or m.get("deleted"):
                raise CommunityError(tr(locale, "Mensaje no encontrado.", "Message not found."))
            rx = m.setdefault("reactions", {})
            voters = rx.setdefault(emoji, [])
            if uid in voters:
                voters.remove(uid)
            else:
                voters.append(uid)
            if not voters:
                rx.pop(emoji, None)
            m["seq"] = _bump_seq(root)
            state.save()
            return {"ok": True, "seq": m["seq"], "message": _public_message(m, uid, now)}

        if action == "vote":
            _require_profile(uid, root, locale)
            room_id = str(args.get("room") or "general").lower()
            m = _find_msg(root, room_id, str(args.get("id") or ""))
            if not m or m.get("deleted") or not isinstance(m.get("poll"), dict):
                raise CommunityError(tr(locale, "Encuesta no encontrada.", "Poll not found."))
            opts = m["poll"]["options"]
            try:
                choice = int(args.get("option", -1))
            except (TypeError, ValueError):
                choice = -1
            if not 0 <= choice < len(opts):
                raise CommunityError(tr(locale, "Opción inválida.", "Invalid option."))
            for idx, opt in enumerate(opts):
                voters = opt.setdefault("voters", [])
                if uid in voters:
                    voters.remove(uid)
                if idx == choice:
                    voters.append(uid)
            m["seq"] = _bump_seq(root)
            state.save()
            return {"ok": True, "seq": m["seq"], "message": _public_message(m, uid, now)}

        if action == "report":
            prof = _require_profile(uid, root, locale)
            room_id = str(args.get("room") or "general").lower()
            m = _find_msg(root, room_id, str(args.get("id") or ""))
            if not m:
                raise CommunityError(tr(locale, "Mensaje no encontrado.", "Message not found."))
            reason = str(args.get("reason") or "").strip()[:180] or "Sin motivo"
            reports = root.setdefault("reports", [])
            reports.append({
                "id": f"r-{secrets.token_hex(4)}",
                "at": int(now),
                "room": room_id,
                "msg_id": m["id"],
                "target_uid": m["uid"],
                "target_alias": m["alias"],
                "snippet": (m.get("text") or tr(locale, "Adjunto", "Attachment"))[:120],
                "by_alias": prof["alias"],
                "reason": reason,
                "open": True,
            })
            if len(reports) > MAX_REPORTS:
                del reports[:-MAX_REPORTS]
            state.save()
            return {"ok": True}

        # --- Moderation actions (Admin / Mod only) ---
        if action in {"pin", "unpin", "mute", "shadow_mute", "ban", "unban", "purge_user", "clear_room", "reset_all", "room_config", "set_mod", "mod_queue", "resolve_report"}:
            if not _is_staff(role):
                raise CommunityError(tr(locale, "Requiere permisos de moderación.", "Moderation privileges required."))
            actor_alias = (profile or {}).get("alias") or ("Admin" if role == "admin" else "Mod")
            if action in {"pin", "unpin"}:
                room_id = str(args.get("room") or "general").lower()
                mid = str(args.get("id") or "")
                room = root["rooms"].get(room_id)
                if not room:
                    raise CommunityError(tr(locale, "Sala desconocida.", "Unknown room."))
                pins = room.setdefault("pinned", [])
                if action == "pin":
                    if _find_msg(root, room_id, mid) and mid not in pins:
                        pins.insert(0, mid)
                        del pins[3:]
                        _audit(root, uid, actor_alias, "pin", f"#{room_id} {mid}")
                else:
                    room["pinned"] = [p for p in pins if p != mid]
                    _audit(root, uid, actor_alias, "unpin", f"#{room_id} {mid}")
                state.save()
                return {"ok": True, "pinned": room["pinned"]}

            if action == "mute":
                target = str(args.get("uid") or "").strip()
                dur = str(args.get("duration") or "1h")
                if not target or target == uid or dur not in MUTE_SECONDS:
                    raise CommunityError(tr(locale, "Parámetros inválidos.", "Invalid parameters."))
                if dur == "off":
                    root["mutes"].pop(target, None)
                else:
                    root["mutes"][target] = int(now + MUTE_SECONDS[dur])
                _audit(root, uid, actor_alias, "mute", f"{target} -> {dur}")
                state.save()
                return {"ok": True}

            if action == "shadow_mute":
                target = str(args.get("uid") or "").strip()
                enabled = bool(args.get("enabled", True))
                if not target or target == uid:
                    raise CommunityError(tr(locale, "Usuario inválido.", "Invalid user."))
                shadows = root.setdefault("shadows", [])
                if enabled and target not in shadows:
                    shadows.append(target)
                elif not enabled and target in shadows:
                    shadows.remove(target)
                _audit(root, uid, actor_alias, "shadow_mute", f"{target} -> {enabled}")
                state.save()
                return {"ok": True}

            if action == "ban":
                target = str(args.get("uid") or "").strip()
                if not target or target == uid:
                    raise CommunityError(tr(locale, "Usuario inválido.", "Invalid user."))
                reason = str(args.get("reason") or "").strip()[:120]
                t_alias = (root["profiles"].get(target) or {}).get("alias") or target
                root["bans"][target] = {"alias": t_alias, "reason": reason, "at": int(now)}
                # Also strip mod status if any
                if target in root["mods"]:
                    root["mods"].remove(target)
                _audit(root, uid, actor_alias, "ban", f"@{t_alias} ({target}) {reason}".strip())
                state.save()
                return {"ok": True}

            if action == "unban":
                target = str(args.get("uid") or "").strip()
                removed = root["bans"].pop(target, None)
                if removed:
                    _audit(root, uid, actor_alias, "unban", f"{target}")
                    state.save()
                return {"ok": True}

            if action == "purge_user":
                target = str(args.get("uid") or "").strip()
                room_id = str(args.get("room") or "general").lower()
                count = max(1, min(50, int(args.get("count") or 10)))
                room = root["rooms"].get(room_id)
                if not target or not room:
                    raise CommunityError(tr(locale, "Parámetros inválidos.", "Invalid parameters."))
                removed_ids: list[str] = []
                drop_set: set[str] = set()
                for m in reversed(room["messages"]):
                    if len(drop_set) >= count:
                        break
                    if m.get("uid") == target:
                        if isinstance(m.get("media"), dict):
                            _delete_temp_image(str(m["media"].get("id") or ""))
                        drop_set.add(m["id"])
                        removed_ids.append(m["id"])
                if drop_set:
                    room["messages"] = [x for x in room["messages"] if x.get("id") not in drop_set]
                    room["pinned"] = [pid for pid in (room.get("pinned") or []) if pid not in drop_set]
                    seq = _bump_seq(root)
                    rem = room.setdefault("removed", [])
                    for rid_item in removed_ids:
                        rem.append({"id": rid_item, "seq": seq})
                    if len(rem) > 120:
                        del rem[:-120]
                _audit(root, uid, actor_alias, "purge", f"#{room_id} {target} ({len(removed_ids)} msgs)")
                state.save()
                return {"ok": True, "removed": len(removed_ids), "removed_ids": removed_ids}

            if action == "clear_room":
                if role != "admin":
                    raise CommunityError(tr(locale, "Solo el administrador principal puede vaciar una sala.",
                                            "Only the main administrator can clear a room."))
                room_id = str(args.get("room") or "general").lower()
                room = root["rooms"].get(room_id)
                if not room:
                    raise CommunityError(tr(locale, "Sala desconocida.", "Unknown room."))
                old_ids = []
                for m in room.get("messages") or []:
                    old_ids.append(m.get("id"))
                    if isinstance(m.get("media"), dict):
                        _delete_temp_image(str(m["media"].get("id") or ""))
                room["messages"] = []
                room["pinned"] = []
                seq = _bump_seq(root)
                rem = room.setdefault("removed", [])
                for oid in old_ids[-120:]:
                    if oid:
                        rem.append({"id": oid, "seq": seq})
                if len(rem) > 120:
                    del rem[:-120]
                _audit(root, uid, actor_alias, "clear_room", f"#{room_id} ({len(old_ids)} msgs)")
                state.save()
                return {"ok": True, "cleared": len(old_ids), "seq": seq}

            if action == "reset_all":
                if role != "admin":
                    raise CommunityError(tr(locale, "Solo el administrador principal puede reiniciar la comunidad.",
                                            "Only the main administrator can reset the community."))
                for meta in ROOMS:
                    rm = root["rooms"][meta["id"]]
                    for m in rm.get("messages") or []:
                        if isinstance(m.get("media"), dict):
                            _delete_temp_image(str(m["media"].get("id") or ""))
                    rm["messages"] = []
                    rm["pinned"] = []
                    rm["removed"] = []
                    rm["locked"] = bool(meta.get("default_locked"))
                    rm["ttl_hours"] = int(meta.get("default_ttl") or 72)
                    rm["slow_mode"] = 0
                    rm["block_links"] = False
                root["reports"] = []
                root["audit"] = []
                if args.get("clear_bans"):
                    root["bans"] = {}
                    root["banned_keys"] = []
                    root["mutes"] = {}
                    root["shadows"] = []
                if args.get("include_feedback"):
                    fb_root = _fb_store()
                    fb_root["items"] = []
                    fb_root["seq"] = 0
                seq = _bump_seq(root)
                state.save()
                return {"ok": True, "seq": seq}

            if action == "room_config":
                room_id = str(args.get("room") or "general").lower()
                room = root["rooms"].get(room_id)
                if not room:
                    raise CommunityError(tr(locale, "Sala desconocida.", "Unknown room."))
                if "ttl_hours" in args and int(args["ttl_hours"]) in VALID_TTL_HOURS:
                    room["ttl_hours"] = int(args["ttl_hours"])
                if "slow_mode" in args and int(args["slow_mode"]) in VALID_SLOW_MODES:
                    room["slow_mode"] = int(args["slow_mode"])
                if "locked" in args:
                    room["locked"] = bool(args["locked"])
                if "block_links" in args:
                    room["block_links"] = bool(args["block_links"])
                _audit(root, uid, actor_alias, "room_config", f"#{room_id} ttl={room['ttl_hours']}h slow={room['slow_mode']}s lock={room['locked']}")
                state.save()
                return {"ok": True}

            if action == "set_mod":
                if role != "admin":
                    raise CommunityError(tr(locale, "Solo el administrador principal puede nombrar moderadores.",
                                            "Only the main administrator can manage moderators."))
                target = str(args.get("uid") or "").strip()
                enabled = bool(args.get("enabled", True))
                mods = root.setdefault("mods", [])
                if enabled and target and target not in mods:
                    mods.append(target)
                elif not enabled and target in mods:
                    mods.remove(target)
                _audit(root, uid, actor_alias, "set_mod", f"{target} -> {enabled}")
                state.save()
                return {"ok": True, "mods": list(mods)}

            if action == "resolve_report":
                rid = str(args.get("id") or "")
                for r in root.get("reports") or []:
                    if r.get("id") == rid:
                        r["open"] = False
                        _audit(root, uid, actor_alias, "resolve_report", rid)
                        state.save()
                        break
                return {"ok": True}

            if action == "mod_queue":
                return {
                    "reports": [r for r in reversed(root.get("reports") or []) if r.get("open")][:40],
                    "audit": list(reversed(root.get("audit") or []))[:40],
                    "bans": [{"uid": k, **v} for k, v in (root.get("bans") or {}).items()],
                    "mutes": [{"uid": k, "alias": (root["profiles"].get(k) or {}).get("alias", k), "until": v}
                              for k, v in (root.get("mutes") or {}).items() if float(v or 0) > now],
                    "shadows": [{"uid": k, "alias": (root["profiles"].get(k) or {}).get("alias", k)}
                                for k in (root.get("shadows") or [])],
                    "mods": [{"uid": k, "alias": (root["profiles"].get(k) or {}).get("alias", k)}
                             for k in (root.get("mods") or [])],
                }

        # --- Default: pull-only delta sync ---
        room_id = str(args.get("room") or "general").lower()
        if room_id not in ROOM_IDS:
            room_id = "general"
        try:
            since_seq = max(0, int(args.get("since_seq") or 0))
        except (TypeError, ValueError):
            since_seq = 0
        room = root["rooms"][room_id]
        raw_msgs = room["messages"]
        visible = [
            m for m in raw_msgs
            if (not m.get("shadow") or m.get("uid") == uid or _is_staff(role))
            and int(m.get("seq") or 0) > since_seq
        ]
        pinned_msgs = []
        for pid in (room.get("pinned") or []):
            pm = _find_msg(root, room_id, pid)
            if pm and not pm.get("deleted"):
                pinned_msgs.append({"id": pm["id"], "alias": pm["alias"],
                                    "snippet": (pm.get("text") or tr(locale, "Encuesta", "Poll"))[:110]})
        removed_ids = [
            str(r.get("id")) for r in (room.get("removed") or [])
            if since_seq > 0 and int(r.get("seq") or 0) > since_seq and r.get("id")
        ]
        rooms_out = []
        for meta in ROOMS:
            rm = root["rooms"][meta["id"]]
            rm_msgs = rm["messages"]
            last_at = int(rm_msgs[-1]["at"]) if rm_msgs else 0
            rooms_out.append({
                "id": meta["id"],
                "name": meta["en"] if locale == "en" else meta["es"],
                "desc": meta["desc_en"] if locale == "en" else meta["desc_es"],
                "admin_only": meta["admin_only"],
                "ttl_hours": int(rm.get("ttl_hours") or 72),
                "slow_mode": int(rm.get("slow_mode") or 0),
                "locked": bool(rm.get("locked")),
                "block_links": bool(rm.get("block_links")),
                "count": sum(1 for x in rm_msgs if not x.get("deleted") and not x.get("shadow")),
                "last_at": last_at,
            })
        if dirty:
            try:
                state.save()
            except Exception:
                pass
        return {
            "seq": int(root.get("seq") or 0),
            "now": int(now),
            "room": room_id,
            "rooms": rooms_out,
            "pinned": pinned_msgs,
            "messages": [_public_message(m, uid, now) for m in visible[-120:] if not m.get("deleted")],
            "removed_ids": removed_ids,
            "me": _public_profile(uid, profile, role, root, now),
            "banned": banned,
            "member_count": len(root.get("profiles") or {}),
            "open_reports": sum(1 for r in (root.get("reports") or []) if r.get("open")) if _is_staff(role) else 0,
            "colors": list(ALLOWED_COLORS),
            "emojis": list(ALLOWED_EMOJIS),
            "reactions": list(ALLOWED_REACTIONS),
        }


def _public_profile(uid: str, prof: dict[str, Any] | None, role: str, root: dict[str, Any], now: float) -> dict[str, Any]:
    mute_until = int((root.get("mutes") or {}).get(uid) or 0)
    return {
        "uid": uid,
        "role": role,
        "alias": prof.get("alias", "") if isinstance(prof, dict) else "",
        "color": prof.get("color", "teal") if isinstance(prof, dict) else "teal",
        "emoji": prof.get("emoji", "🛡️" if role == "admin" else "😺") if isinstance(prof, dict) else ("🛡️" if role == "admin" else "😺"),
        "notify": prof.get("notify", "off") if isinstance(prof, dict) else "off",
        "muted_until": mute_until if mute_until > now else 0,
    }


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
        prof = (croot.get("profiles") or {}).get(uid)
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
            fb["seq"] = 0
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
