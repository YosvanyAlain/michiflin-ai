"""Automatic, key-bound admission following a completed private SecureJoin.

An invitation is a bearer capability: do not log, publish or persist its URI.
An address or an old allow-list entry alone never grants community access.
"""
from __future__ import annotations

import copy
import hmac
import logging
import os
import re
import secrets
import threading
import time
from typing import Any

from . import config, state

# Transitions are serialized without holding state.lock during network backup.
# Readers ignore a provisional grant until its required checkpoint is verified.
_transition = threading.RLock()
_pending: set[str] = set()
_STAMP = re.compile(r"^[0-9a-f]{32}$")
_KEY = re.compile(r"^[0-9a-f]{64}$")
_ADDRESS = re.compile(r"[^\s@]{1,128}@[^\s@]{1,255}")
log = logging.getLogger("michiflin")


_RETRYABLE = {"contact_unverified", "chat_invalid", "contact_request_stuck", "key_missing"}
# Reasons worth a durable pending record: the guest completed SecureJoin and
# may become admissible without a new invitation once the cause clears.
# Terminal reasons (banned, bad address, owner, auto-access off, corrupt
# registry) are never recorded, and a pending record is dropped if a later
# attempt turns terminal.
PENDING_REASONS = _RETRYABLE | {"private_mode", "maintenance",
                                "identity_unverified", "exception", "unknown"}
TERMINAL_REASONS = {"banned", "bad_address", "owner_admin",
                    "auto_access_off", "registry_invalid"}
MAX_PENDING_ADMISSIONS = 256
GENERIC_REPLY_GAP = 6 * 3600
MAX_GENERIC_REPLIES = 500
_local = threading.local()


def _reject(reason: str) -> bool:
    """Make a silent admission refusal observable to the owner.

    Only a fixed reason code is logged (warning level reaches the owner's
    Registros buffer): never the address, key or invitation. The guest still
    receives nothing, so no access-mode information leaks to them.
    """
    _local.reason = reason
    if reason != "owner_admin":  # the owner joining is not an incident
        log.warning("secure-join admission rejected: %s", reason)
    return False


def admit_result(rpc: Any, account: int, contact_id: int) -> tuple[bool, str, bool]:
    """(admitted, reason_code, retryable) for the welcome worker.

    Several refusals are plausibly transient at the progress=1000 instant
    (contact metadata, chat encryption view or fingerprint not yet visible
    in the core), so the caller retries those instead of dropping the guest.
    """
    _local.reason = ""
    admitted = admit_from_securejoin(rpc, account, contact_id)
    reason = "" if admitted else getattr(_local, "reason", "") or "unknown"
    return admitted, reason, reason in _RETRYABLE


class CheckpointError(RuntimeError):
    """A change could not be committed to the required encrypted backup."""


def _address(value: str) -> str:
    return str(value or "").strip().casefold()


def _records() -> dict[str, Any]:
    records = state.data.setdefault("invitees", {})
    if not isinstance(records, dict):
        raise ValueError("invalid invitee registry")
    return records


def _checkpoint() -> None:
    if os.getenv("STATE_BACKUP_REQUIRED", "0").strip() == "1":
        import state_backup
        state_backup.save(rotate=False)


def _valid_entry(entry: Any) -> bool:
    if (not isinstance(entry, dict) or entry.get("active") is not True or entry.get("banned") is True
            or not _STAMP.fullmatch(str(entry.get("stamp") or ""))
            or not _KEY.fullmatch(str(entry.get("key") or ""))):
        return False
    try:
        return int(entry.get("chat") or 0) > 9
    except (TypeError, ValueError):
        return False


def _locate_locked(address: str) -> tuple[str, dict[str, Any]] | None:
    """Find a record by primary address OR any verified multi-relay alias."""
    address = _address(address)
    if not address or address in _pending:
        return None
    records = _records()
    direct = records.get(address)
    if _valid_entry(direct):
        return address, direct
    for primary, entry in records.items():
        if primary in _pending or not _valid_entry(entry):
            continue
        aliases = entry.get("aliases")
        if isinstance(aliases, list) and address in aliases:
            return primary, entry
    return None


def canonical_address(address: str) -> str:
    """Map any verified relay alias back to the primary grant key (lowercase)."""
    address = _address(address)
    with state.lock:
        found = _locate_locked(address)
        return found[0] if found else address


def record(address: str) -> dict[str, Any] | None:
    """An independent snapshot; provisional, malformed and inactive grants fail closed."""
    with state.lock:
        found = _locate_locked(address)
        return dict(found[1]) if found else None


def allowed(address: str) -> bool:
    return bool(record(address))


def stamp(address: str) -> str:
    entry = record(address)
    return str(entry["stamp"]) if entry else ""


def addresses() -> list[str]:
    with state.lock:
        records = _records()
        return sorted(name for name, entry in records.items()
                      if name not in _pending and _valid_entry(entry))


def blocked_addresses() -> list[str]:
    with state.lock:
        out: set[str] = set()
        for name, entry in _records().items():
            if isinstance(entry, dict) and entry.get("banned") is True:
                out.add(name)
                for alias in entry.get("aliases") or []:
                    if isinstance(alias, str) and alias:
                        out.add(alias)
        return sorted(out)


def key_banned(fingerprint: str) -> bool:
    from . import identity_guard
    digest = identity_guard._key_digest(fingerprint)
    if not digest:
        return False
    with state.lock:
        return any(
            isinstance(entry, dict) and entry.get("banned") is True
            and hmac.compare_digest(str(entry.get("key") or ""), digest)
            for entry in _records().values()
        )


def matches(address: str, chat_id: int, fingerprint: str, *, learn: bool = True) -> bool:
    """Verify (chat_id, OpenPGP key_digest); optionally auto-link rotated multi-relay addresses.

    Delta Chat 2.62+ profiles use 3-4 Chatmail relays and rotate contact.address
    automatically while preserving the exact OpenPGP key fingerprint and 1:1 chat_id.
    Only addresses reported directly by Delta Chat Core (`learn=True`) are auto-linked;
    caller-supplied expected addresses must already exist (`learn=False`).
    A key change or banned key always fails closed.
    """
    from . import identity_guard
    digest = identity_guard._key_digest(fingerprint)
    if not digest:
        return False
    addr = _address(address)
    try:
        cid = int(chat_id)
    except (TypeError, ValueError):
        return False
    with state.lock:
        # 1. Fast path: primary address or already-known relay alias.
        found = _locate_locked(addr)
        if found:
            _primary, entry = found
            return int(entry["chat"]) == cid and hmac.compare_digest(str(entry["key"]), digest)
        if not learn:
            return False
        # 2. Multi-relay rotation path: same chat_id + exact same verified OpenPGP key.
        for primary, entry in _records().items():
            if primary in _pending or not _valid_entry(entry):
                continue
            if int(entry["chat"]) == cid and hmac.compare_digest(str(entry["key"]), digest):
                if addr and _ADDRESS.fullmatch(addr) and addr != primary:
                    aliases = entry.setdefault("aliases", [])
                    if not isinstance(aliases, list):
                        aliases = []
                        entry["aliases"] = aliases
                    if addr not in aliases:
                        aliases.append(addr)
                        if len(aliases) > 12:
                            del aliases[:-12]
                        try:
                            state.save()
                        except Exception:
                            pass
                return True
        return False


def admit_from_securejoin(rpc: Any, account: int, contact_id: int) -> bool:
    """Called only for the core's successful inviter-progress=1000 event.

    Also validate a directly verified key, an encrypted single chat, the
    address and the current access mode. Key changes need another successful
    SecureJoin; administrator email recovery never applies to invitees.
    """
    if not config.INVITE_AUTO_ACCESS:
        return _reject("auto_access_off")
    from . import access, identity_guard
    contact = rpc.get_contact(account, int(contact_id))
    address = _address(getattr(contact, "address", ""))
    if config.MAINTENANCE_MODE and not config.maintenance_test_allowed(address):
        return _reject("maintenance")
    if not _ADDRESS.fullmatch(address):
        return _reject("bad_address")
    if config.is_owner_admin(address):
        return _reject("owner_admin")
    if config.INVITED_GUEST_ADDRESSES and not config.is_invited_guest(address):
        return _reject("not_invited")
    if (getattr(contact, "is_verified", None) is not True or getattr(contact, "verifier_id", None) != 1
            or getattr(contact, "is_key_contact", None) is not True or getattr(contact, "e2ee_avail", None) is not True):
        return _reject("contact_unverified")
    chat_id = int(rpc.create_chat_by_contact_id(account, int(contact_id)))
    info = rpc.get_basic_chat_info(account, chat_id)
    kind = getattr(info.chat_type, "value", info.chat_type)
    members = rpc.get_chat_contacts(account, chat_id)
    if (chat_id <= 9 or str(kind) != "Single" or info.is_encrypted is not True or info.is_self_talk is not False
            or len(members) != 1 or int(members[0]) != int(contact_id)):
        return _reject("chat_invalid")
    fingerprint = identity_guard.contact_fingerprint(rpc, account, int(contact_id))
    digest = identity_guard._key_digest(fingerprint)
    if not digest:
        return _reject("key_missing")
    if key_banned(fingerprint):
        return _reject("banned")
    # Decide before any side effect: a refused guest's chat is not accepted.
    with _transition:
        mode = access.snapshot()
        if (mode["private_mode"] and not config.is_invited_guest(address)
                and not (config.maintenance_test_allowed(address) and not mode["owner_only"])):
            return _reject("private_mode")
        with state.lock:
            previous = _records().get(address)
            if isinstance(previous, dict) and previous.get("banned") is True:
                return _reject("banned")
    # SecureJoin, not a mere incoming message, is the reason to accept a request.
    if getattr(info, "is_contact_request", False):
        rpc.accept_chat(account, chat_id)
        info = rpc.get_basic_chat_info(account, chat_id)
        if info.is_contact_request is not False:
            return _reject("contact_request_stuck")
    with _transition:
        mode = access.snapshot()
        if (mode["private_mode"] and not config.is_invited_guest(address)
                and not (config.maintenance_test_allowed(address) and not mode["owner_only"])):
            return _reject("private_mode")
        with state.lock:
            records = _records()
            previous = copy.deepcopy(records.get(address))
            if previous is not None and not isinstance(previous, dict):
                return _reject("registry_invalid")
            if previous and previous.get("banned") is True:
                return _reject("banned")
            if (previous and previous.get("active") is True and previous.get("key") == digest
                    and int(previous.get("chat") or 0) == chat_id and _STAMP.fullmatch(str(previous.get("stamp") or ""))):
                return True
            now = time.time()
            first = float((previous or {}).get("first_join") or now)
            _pending.add(address)
            records[address] = {"active": True, "banned": False, "chat": chat_id, "key": digest,
                                "stamp": secrets.token_hex(16), "first_join": first, "last_join": now}
            try:
                state.save()
            except Exception:
                if previous is None:
                    records.pop(address, None)
                else:
                    records[address] = previous
                _pending.discard(address)
                raise
        try:
            _checkpoint()
        except Exception as exc:
            with state.lock:
                if previous is None:
                    records.pop(address, None)
                else:
                    records[address] = previous
                _pending.discard(address)
                try:
                    state.save()
                except Exception:
                    pass
            raise CheckpointError("invite checkpoint failed; admission postponed") from exc
        with state.lock:
            _pending.discard(address)
        return True


def _pending_records() -> dict[str, Any]:
    records = state.data.setdefault("admission_pending", {})
    if not isinstance(records, dict):
        # Corrupt shape: self-heal empty rather than wedging admission;
        # grants live in "invitees" and are untouched by this.
        log.warning("admission pending registry malformed; resetting it")
        records = state.data["admission_pending"] = {}
    return records


def _prune_pending_locked(now: float) -> bool:
    records = _pending_records()
    stale = [address for address, entry in records.items()
             if not isinstance(entry, dict)
             or float(entry.get("expires") or 0) <= now
             or type(entry.get("contact")) is not int or entry["contact"] <= 2]
    for address in stale:
        records.pop(address, None)
    return bool(stale)


def note_pending(address: str, contact_id: int, reason: str,
                 *, now: float | None = None) -> bool:
    """Durably record a completed SecureJoin that could not be admitted yet.

    Keyed by address, so repeated events/retries update one record instead
    of duplicating it; expiry is fixed at the first observation and is not
    extended by retries. Admission itself is re-validated from scratch on
    every retry (key, chat, ban, access mode), so a pending record alone
    never grants anything. Raises if the state cannot be saved; callers
    treat that as best-effort on top of the in-process retries.
    """
    address = _address(address)
    if (reason not in PENDING_REASONS or not _ADDRESS.fullmatch(address)
            or config.is_owner_admin(address)
            or type(contact_id) is not int or contact_id <= 2):
        return False
    now = time.time() if now is None else now
    with state.lock:
        _prune_pending_locked(now)
        records = _pending_records()
        entry = records.get(address)
        if entry is None:
            if len(records) >= MAX_PENDING_ADMISSIONS:
                log.warning("admission pending registry full; not recording")
                return False
            ttl = max(1, int(getattr(config, "ADMISSION_PENDING_TTL_HOURS", 168) or 168)) * 3600
            entry = {"contact": contact_id, "reason": reason, "first": now,
                     "last": now, "attempts": 0, "expires": now + ttl}
            records[address] = entry
        entry["contact"] = contact_id
        entry["reason"] = reason
        entry["last"] = now
        entry["attempts"] = int(entry.get("attempts") or 0) + 1
        state.save()
    return True


def clear_pending(address: str) -> bool:
    """Drop the pending record once admitted or refused terminally."""
    address = _address(address)
    with state.lock:
        if _pending_records().pop(address, None) is None:
            return False
        state.save()
    return True


def pending_admissions(*, now: float | None = None) -> list[dict[str, Any]]:
    """Unexpired pending records, oldest first; expired ones are pruned."""
    now = time.time() if now is None else now
    with state.lock:
        if _prune_pending_locked(now):
            try:
                state.save()
            except Exception:
                pass  # pruning again next time is harmless
        return [{"address": address, **entry}
                for address, entry in sorted(
                    _pending_records().items(),
                    key=lambda item: float(item[1].get("first") or 0))]


def generic_reply_due(address: str, chat_id: int, *, now: float | None = None) -> bool:
    """Whether the opt-in generic rejection reply may be sent now.

    One per address+chat per GENERIC_REPLY_GAP, recorded durably only
    after a successful send (note_generic_reply), so restarts cannot be
    used to make the bot repeat itself.
    """
    address = _address(address)
    if not _ADDRESS.fullmatch(address) or type(chat_id) is not int or chat_id <= 9:
        return False
    now = time.time() if now is None else now
    with state.lock:
        sent = state.data.get("admission_reply", {})
        entry = sent.get(address) if isinstance(sent, dict) else None
        if isinstance(entry, dict) and entry.get("chat") == chat_id:
            return now - float(entry.get("at") or 0) >= GENERIC_REPLY_GAP
    return True


def note_generic_reply(address: str, chat_id: int, *, now: float | None = None) -> None:
    address = _address(address)
    now = time.time() if now is None else now
    with state.lock:
        sent = state.data.setdefault("admission_reply", {})
        if not isinstance(sent, dict):
            sent = state.data["admission_reply"] = {}
        sent[address] = {"chat": chat_id, "at": now}
        if len(sent) > MAX_GENERIC_REPLIES:
            for stale in sorted(sent, key=lambda key: float(
                    sent[key].get("at") or 0) if isinstance(sent[key], dict) else 0
            )[:len(sent) - MAX_GENERIC_REPLIES]:
                sent.pop(stale, None)
        state.save()


def revoke(address: str, *, block: bool = False) -> bool:
    """Invalidate a grant without deleting messages, jobs or personal data."""
    address = canonical_address(address)  # revoking a relay alias revokes the grant
    if not _ADDRESS.fullmatch(address) or config.is_owner_admin(address):
        return False
    with _transition:
        with state.lock:
            records = _records()
            old = records.get(address)
            if old is not None and not isinstance(old, dict):
                return False
            if old is None and not block:
                return False
            item = dict(old or {})
            item.update(active=False, banned=bool(block), stamp=secrets.token_hex(16))
            records[address] = item
            _pending_records().pop(address, None)  # a revocation ends any pending retry
            state.save()
        try:
            _checkpoint()
        except Exception as exc:
            # Keep the immediate denial; do not pretend the remote checkpoint
            # succeeded. A restart could otherwise restore an older grant.
            raise CheckpointError("revocation could not be backed up") from exc
    return True


def unblock(address: str) -> bool:
    """Remove an explicit ban; a new verified SecureJoin is still required."""
    address = canonical_address(address)
    if not _ADDRESS.fullmatch(address) or config.is_owner_admin(address):
        return False
    with _transition:
        with state.lock:
            records = _records()
            old = records.get(address)
            if isinstance(old, dict):
                item = dict(old)
                item.update(active=False, banned=False, stamp=secrets.token_hex(16))
                records[address] = item
            # Unblocking still requires a new SecureJoin: no pending retry
            # from before the ban may resurrect admission on its own.
            _pending_records().pop(address, None)
            state.save()
        try:
            _checkpoint()
        except Exception as exc:
            raise CheckpointError("unblock could not be backed up") from exc
    return True
