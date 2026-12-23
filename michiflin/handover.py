"""Non-destructive replay fence for the explicit return to older GitHub state.

Messages held here stay in Delta Chat, and WebXDC update serials are recorded
with their instance ids. No old request is executed or deleted. New requests
use their timestamped id or the new process's unguessable session; the one
exception is the read-only hello bootstrap in the shipped 20-char id shape,
without which a fresh instance could never learn that session (see
hold_update).
"""
from __future__ import annotations

import os
import re
from typing import Any

from . import state

SOURCE_ASSET_ID = 699441108
FLAG = "github_native_cutover_v1"
HOLD = "github_native_held_v1"
CLEAN_FLAG = "clean_handover_replay_v1"


class FenceNotReady(RuntimeError):
    """Do not take messages before the verified cutover cutoff is loaded."""


def cutoff() -> float | None:
    with state.lock:
        flags = state.data.get("flags")
        marker = flags.get(FLAG) if isinstance(flags, dict) else None
        clean = flags.get(CLEAN_FLAG) if isinstance(flags, dict) else None
    clean_required = os.getenv("MICHIFLIN_CLEAN_REPLAY_FENCE_REQUIRED", "0").strip() == "1"
    if clean is not None or clean_required:
        if not isinstance(clean, dict) or clean.get("version") != 1 or type(clean.get("cutoff")) is not int:
            raise FenceNotReady("clean handover marker unavailable")
        marker = clean
    else:
        required = os.getenv("MICHIFLIN_NATIVE_FENCE_REQUIRED", "0").strip() == "1"
        if marker is None and not required:
            return None  # other installations retain their existing behavior
        if not isinstance(marker, dict) or marker.get("source_asset_id") != SOURCE_ASSET_ID:
            raise FenceNotReady("cutover marker unavailable")
    try:
        result = float(marker["cutoff"])
    except (KeyError, TypeError, ValueError):
        raise FenceNotReady("cutover cutoff unavailable") from None
    if not 1_000_000_000 < result < 4_000_000_000:
        raise FenceNotReady("cutover cutoff invalid")
    return result


def hold_message(message: Any) -> bool:
    boundary = cutoff()
    if boundary is None:
        return False
    try:
        sent = float(getattr(message, "timestamp", 0) or 0)
    except (ValueError, TypeError):
        sent = 0
    return not (sent > boundary)


def _rid_created_ms(rid: Any) -> int | None:
    """Creation time embedded in a request id, or None if it carries none.

    Two timestamped shapes exist: the legacy 13-char id (base36 ms plus five
    random chars) and the current 20-char id (eight base36 ms chars plus
    twelve random chars). The 20-char ids shipped before that alignment are
    purely random; their leading digits stay far below any real cutoff, so
    they never parse as post-cutoff by accident.
    """
    if not isinstance(rid, str):
        return None
    if re.fullmatch(r"[0-9a-z]{13}", rid):
        stamp = rid[:-5]
    elif re.fullmatch(r"[0-9a-z]{20}", rid):
        stamp = rid[:8]
    else:
        return None
    try:
        return int(stamp, 36)
    except ValueError:
        return None


def hold_update(payload: Any, current_session: str) -> bool:
    boundary = cutoff()
    if boundary is None or not isinstance(payload, dict) or payload.get("t") not in {"req", "req_chunk"}:
        return False
    # A process-only token cannot appear in the earlier deployment's requests.
    if payload.get("session") == current_session and current_session:
        return False
    rid = payload.get("id")
    # Bootstrap exemption, deliberately narrow. The shipped WebXDC used
    # purely random 20-char ids, so a fresh instance (or one whose stored
    # session went stale at a restart) could never pass this fence to learn
    # the current session from hello. hello is a read-only snapshot with no
    # provider calls or billable side effects, and answering it executes
    # nothing queued before the cutoff; instance admission and revocation
    # are decided by the caller before this fence and rechecked on routing,
    # so superseded/incompatible/unbound instances never reach this branch.
    # Every other session-less request still needs a post-cutoff timestamp.
    if (payload.get("t") == "req" and payload.get("op") == "hello"
            and isinstance(rid, str) and re.fullmatch(r"[0-9a-z]{20}", rid)):
        return False
    created_ms = _rid_created_ms(rid)
    if created_ms is None:
        return True  # older/unknown formats stay held, not discarded
    return not (created_ms > int(boundary * 1000))


def remember(kind: str, identity: str, details: dict[str, Any]) -> None:
    """Checkpoint references for later review without copying/deleting payloads."""
    if kind not in {"messages", "updates"}:
        raise ValueError("invalid hold kind")
    with state.lock:
        all_held = state.data.setdefault(HOLD, {})
        if not isinstance(all_held, dict):
            raise FenceNotReady("invalid held-record ledger")
        group = all_held.setdefault(kind, {})
        if not isinstance(group, dict):
            raise FenceNotReady("invalid held-record group")
        if identity not in group:
            group[identity] = details
            state.save()  # no cursor is advanced if the checkpoint fails
