"""Delta Chat bot wiring: access control, threaded dispatch and startup tasks."""
from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import threading
import time
from collections import deque
from contextlib import nullcontext
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import quote

from deltabot_cli import BotCli
from deltachat2 import (
    EventTypeError,
    EventTypeImapConnected,
    EventTypeIncomingMsg,
    EventTypeSecurejoinInviterProgress,
    EventTypeWebxdcStatusUpdate,
    EventTypeWebxdcRealtimeAdvertisementReceived,
    EventTypeWebxdcRealtimeData,
    EventTypeWarning,
    events,
)

from . import access, admin, agent, ai, browser, chat, coder, commands, config, filekit, filekit_transfer, handover, identity_guard, interaction, links, live_web, maintenance, miniapp, names, net, perf, profile, progress, queue, rates_monitor, state, weather_home
from .util import language_signal, tr

log = logging.getLogger("michiflin")
cli = BotCli(config.APP_NAME)
_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="worker")      # startup and housekeeping
_app_event_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="app-events")
_owner_event_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="owner-events")
_app_event_slots = threading.BoundedSemaphore(64)
_owner_event_slots = threading.BoundedSemaphore(16)
_app_event_lock = threading.Lock()
_app_events_pending: dict[int, bool] = {}  # coalesce duplicate notifications per instance
_join_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="secure-join")
_join_slots = threading.BoundedSemaphore(256)
_realtime_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="realtime")
_realtime_slots = threading.BoundedSemaphore(32)
_chat_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="chat")   # one drainer per busy chat
_chat_locks: dict[int, threading.Lock] = {}
_intake_lock = threading.Lock()
# mdns_enabled is account-wide; serialize any temporary silent mark-seen calls.
_seen_lock = threading.Lock()
_taken: set[int] = set()                   # message ids accepted in this session
_chat_queues: dict[int, deque] = {}
_chat_busy: set[int] = set()
_work_tickets: dict[int, tuple[int, bool]] = {}
_draining = threading.Event()
CATCH_UP_EVERY = 20
MAX_ATTEMPTS = 2
DRAIN_SECONDS = 75
_last_locale: dict[int, str] = {}
_maintenance_notice: dict[str, float] = {}
MAINTENANCE_NOTICE_GAP = 6 * 3600
_readmit_notice: dict[str, float] = {}
_readmit_lock = threading.Lock()
READMIT_GAP = 600


def _language_identity(chat_id: int) -> tuple[str, str]:
    person = state.acting_as()
    return f"{person}:{int(chat_id)}", access.session_stamp(person) if person else ""


def _known_language(chat_id: int) -> str:
    key, grant = _language_identity(chat_id)
    with state.lock:
        item = state.data.get("chat_languages", {}).get(key, {})
        if item.get("grant") == grant and item.get("locale") in {"es", "en"}:
            return item["locale"]
    return ""


def _remember_language(chat_id: int, locale: str) -> None:
    key, grant = _language_identity(chat_id)
    with state.lock:
        records = state.data.setdefault("chat_languages", {})
        item = {"grant": grant, "locale": locale}
        if records.get(key) != item:
            records[key] = item
            state.save()


def _locale(text: str, chat_id: int) -> str:
    """Explicit setting wins; prose can adapt; command aliases never flip a known language."""
    person = state.acting_as()
    with state.lock:
        own = state.data["prefs"].get(person, {}) if person else state.data["settings"]
        mode = own.get("language") if isinstance(own, dict) else None
    if mode in {"es", "en"}:
        return mode
    text = (text or "").strip()
    command = text.startswith("/")
    found = "" if command else language_signal(text)
    known = _known_language(chat_id) or miniapp.observed_locale(chat_id)
    selected = found or known or (names.locale_of(text) if command else "")
    if selected:
        _remember_language(chat_id, selected)
    return selected or "es"


def _welcome_locale(chat_id: int) -> str:
    """Known chat/app language, or empty when a new recipient has not revealed it.

    A global administrator preference is not a new guest's system language.
    The app reports its own language only after the recipient opens and uses it.
    """
    person = state.acting_as()
    with state.lock:
        prefs = state.data["prefs"].get(person) if person else state.data["settings"]
        configured = prefs.get("language") if isinstance(prefs, dict) else None
    if configured in {"es", "en"}:
        return str(configured)
    recent = _known_language(chat_id)
    if recent in {"es", "en"}:
        return recent
    return miniapp.observed_locale(chat_id)


def _process(msg: Any, text: str, locale: str, address: str) -> None:
    chat_id = msg.chat_id
    lock = _chat_locks.setdefault(chat_id, threading.Lock())
    with _intake_lock:
        ticket = _work_tickets.get(int(msg.id))
    with lock, chat.recipient_guard(chat_id, address, int(getattr(msg, "from_id", 0)), msg):
        chat.set_sender(address)
        queue.set_locale(locale)
        if not chat.recipient_allowed(chat_id):
            return  # queued work must not start after the verified contact changes
        # Safe commands from a revoked/re-granted guest must not replay either.
        if not admin.is_admin(address) and not admin.is_allowed(address):
            return
        if not admin.is_admin(address) and ticket is not None and state.work_generation(address) != ticket[0]:
            if state.maintenance_interrupted(ticket[0]):
                chat.text(chat_id, miniapp.maintenance_message(locale))
            return
        progress.begin(chat_id, locale, int(msg.id))
        failed = drop = False
        try:
            has_file = bool(getattr(msg, "file", None))
            parsed = commands.parse((text or "").strip()) if not has_file else None
            key = parsed[0] if parsed else ""
            safe = key in {"app", "chat_commands", "mode", "help", "estado", "health"}
            if admin.is_admin(address) and (key in {"owner_only", "maintenance"} or
                    (key == "admin" and parsed and parsed[1] and names.word_key(parsed[1][0]) in {"allow", "remove", "block"})):
                safe = True  # owner controls stay available in app-only mode and during pauses
            generation, was_paused = ticket or (state.work_generation(address), False)
            if not safe and (was_paused or state.work_interrupted(address, generation)):
                chat.text(chat_id, miniapp.maintenance_message(locale) if state.maintenance_interrupted(generation) else miniapp.interrupted_message(locale))
                return
            # Mode selection precedes paid work or attachment analysis. A signed
            # file-kit import is an existing app request, not a chat-mode opt-in;
            # its own token/session checks below still apply in full.
            app_import = has_file and filekit_transfer.is_import_caption(text)
            if not app_import and interaction.guard(chat_id, locale, safe=safe):
                return
            with nullcontext() if safe else state.guard_work(address, generation):
                if has_file and filekit_transfer.is_import_caption(text):
                    try:
                        filekit_transfer.receive(address, msg, text)
                    except filekit.FileKitError as exc:
                        chat.text(chat_id, "⚠️ " + filekit.error_text(str(exc), locale))
                    else:
                        chat.text(chat_id, tr(locale, "✅ Copia importada al kit del servidor temporal. El adjunto original se conservó.",
                                               "✅ Copy imported into the temporary server file kit. The original attachment was kept."))
                    return
                if text.startswith("/") and commands.dispatch(chat_id, text, locale):
                    return
                if has_file:
                    from . import collab_agent
                    if collab_agent.local_only(text):
                        # Chat attachment analysis can use an online provider;
                        # preserve the original instead of sending or deleting it.
                        chat.text(chat_id, tr(locale, "🔒 Pediste solo local. No envié ni borré el adjunto; usa el Programador local para archivos de texto.",
                                              "🔒 You requested local only. I did not send or delete the attachment; use the local Coder for text files."))
                        return
                    drop = True
                    agent.handle_attachment(chat_id, msg, text, locale)
                    return
                if commands.dispatch(chat_id, text, locale):
                    return
                agent.handle(chat_id, text, locale)
        except state.WorkPaused as exc:
            failed, drop = True, False
            chat.text(chat_id, miniapp.maintenance_message(locale) if exc.maintenance else miniapp.interrupted_message(locale))
        except Exception as exc:
            failed = True
            log.exception("handler error")
            chat.text(chat_id, tr(locale, f"⚠️ Error interno ({exc.__class__.__name__}). Inténtalo de nuevo.", f"⚠️ Internal error ({exc.__class__.__name__}). Please retry."))
        finally:
            progress.end(failed)
            if drop:
                chat.delete([msg.id])


# ---------------------------------------------------------------------------
# Reliable intake: every incoming message is taken exactly once, even when a live event is missed or the
# session ends mid-way. The core's bot cursor (get_next_msgs / markseen_msgs) plus a small durable inbox in the
# state make unanswered messages resurface in the next session instead of vanishing.
# ---------------------------------------------------------------------------
def _inbox() -> dict[str, int]:
    return state.data.setdefault("inbox", {})


def _maybe_leave_group(rpc: Any, accid: int, chat_id: int) -> bool:
    """Silently leave a group when public group tools are disabled. Never send a message."""
    if os.getenv("GROUP_PUBLIC_TOOLS", "0") == "1" or not config.AUTO_LEAVE_GROUPS:
        return False
    try:
        rpc.remove_contact_from_chat(accid, int(chat_id), 1)  # SpecialContactId.SELF == 1
        log.info("left group chat %s (private-only mode)", chat_id)
        return True
    except Exception as exc:
        log.debug("could not leave group chat %s (%s); ignoring silently", chat_id, type(exc).__name__)
        return False


def _leave_existing_groups(bot: Any, accid: int) -> None:
    """One-shot startup sweep: quietly leave any groups when private-only mode is active."""
    if os.getenv("GROUP_PUBLIC_TOOLS", "0") == "1" or not config.AUTO_LEAVE_GROUPS:
        return
    try:
        seen: set[int] = set()
        for flags in (0, 1):  # normal (incl. contact requests) & archived
            try:
                for raw in bot.rpc.get_chatlist_entries(accid, flags, None, None):
                    cid = int(raw)
                    if cid > 9:
                        seen.add(cid)
            except Exception:
                continue
        for cid in list(seen)[:400]:
            try:
                info = bot.rpc.get_basic_chat_info(accid, cid)
                kind = getattr(info, "chat_type", "")
                if str(getattr(kind, "value", kind)) == "Group" and getattr(info, "is_self_in_chat", True) is not False:
                    _maybe_leave_group(bot.rpc, accid, cid)
            except Exception:
                continue
    except Exception as exc:
        log.debug("group startup sweep deferred (%s)", type(exc).__name__)


def _maybe_readmit(bot: Any, accid: int, msg: Any, address: str) -> bool:
    """Re-run admission for a verified guest whose SecureJoin event was lost.

    Admission normally fires on the inviter progress=1000 event. If that
    event lands while no session is serving (maintenance, handover, restore
    fail-closed), no pending record exists and the guest was stuck forever:
    every message refused as identity_unverified with no way back except a
    fresh invitation. A directly verified key contact (verifier_id == 1)
    proves a completed SecureJoin with this bot, so their next encrypted
    message safely re-triggers the full welcome path, which re-validates
    ban, private mode and maintenance from scratch. Throttled per address;
    the triggering message itself is still refused, the welcome follows.
    """
    if not config.INVITE_AUTO_ACCESS or config.is_owner_admin(address):
        return False
    if getattr(msg, "show_padlock", None) is not True:
        return False
    now = time.time()
    with _readmit_lock:
        if now - _readmit_notice.get(address, 0.0) < READMIT_GAP:
            return False
        _readmit_notice[address] = now
        if len(_readmit_notice) > 512:
            for stale in [a for a, t in _readmit_notice.items() if now - t >= READMIT_GAP]:
                _readmit_notice.pop(stale, None)
    try:
        contact = bot.rpc.get_contact(accid, int(msg.from_id))
        if (str(getattr(contact, "address", "") or "").lower() != address
                or getattr(contact, "is_verified", None) is not True
                or getattr(contact, "verifier_id", None) != 1
                or getattr(contact, "is_key_contact", None) is not True
                or getattr(contact, "e2ee_avail", None) is not True):
            return False
        members = bot.rpc.get_chat_contacts(accid, int(msg.chat_id))
        if len(members) != 1 or int(members[0]) != int(msg.from_id):
            return False
    except Exception as exc:
        log.warning("readmission check deferred (%s)", type(exc).__name__)
        return False
    log.warning("verified guest without grant; re-running admission")
    _submit_welcome(bot, accid, int(msg.from_id))
    return True


def _screen(bot: Any, accid: int, msg: Any) -> tuple | None:
    """Decide whether a message needs work; raises on transient RPC failures so it is retried later."""
    info = bot.rpc.get_basic_chat_info(accid, msg.chat_id)
    kind = getattr(info, "chat_type", "")
    kind_str = str(getattr(kind, "value", kind))
    if kind_str != "Single":
        if kind_str == "Group":
            if os.getenv("GROUP_PUBLIC_TOOLS", "0") == "1":
                if msg.from_id not in (0, 1, 2) and not getattr(msg, "is_info", False):
                    from . import group_tools
                    group_tools.offer(bot, accid, msg, info)
            else:
                _maybe_leave_group(bot.rpc, accid, int(msg.chat_id))
        return None
    if msg.from_id in (0, 1, 2) or getattr(msg, "is_info", False):
        return None
    recovery = state.data.get("flags", {}).get("lightweight_recovery", {})
    if isinstance(recovery, dict) and str(getattr(msg, "id", "")) in recovery.get("skip_message_ids", []):
        return None  # old uncheckpointed work requires a new explicit request
    text = (msg.text or "").strip()
    if not text and not getattr(msg, "file", None):
        return None
    address = str(bot.rpc.get_contact(accid, msg.from_id).address or "").lower()
    # A new identity can opt into a fail-closed key pin. The address alone is
    # not proof that this message came from the intended owner.
    if not identity_guard.authorized_chat(bot.rpc, accid, int(msg.chat_id), address,
                                          contact_id=int(msg.from_id), message=msg):
        # In invitation mode this is where a not-yet-admitted guest lands.
        # Record and alert (throttled) instead of consuming it invisibly;
        # the guest still receives no reply and no read receipt.
        if config.INVITE_AUTO_ACCESS and not config.is_owner_admin(address):
            log.warning("message refused: identity_unverified in chat %s", msg.chat_id)
            # A verified guest with no grant lost their SecureJoin event
            # (maintenance/handover); let this message re-run admission.
            _maybe_readmit(bot, accid, msg, address)
            if admin.record_attempt(address, kind="message", reason="identity_unverified"):
                if not admin.alert_admins(admin.alert_text(address, text)):
                    admin.alert_failed(address, "message", "identity_unverified")
        return None
    from . import community
    address = community.canonical_address(address)
    grant_stamp = access.session_stamp(address)
    state.act_as(address)
    if not admin.is_allowed(address):
        _refuse(address, text, msg.chat_id, int(msg.from_id))
        return None
    locale = _locale(text or str(getattr(msg, "file_name", "")), msg.chat_id)
    if not config.service_access_allowed(address):
        _maintenance_reply(address, msg.chat_id, locale)
        return None
    admin.seen(address)
    if getattr(info, "is_contact_request", False):
        try:
            bot.rpc.accept_chat(accid, msg.chat_id)
        except Exception:
            if config.EMAIL_KEY_RECOVERY:
                raise  # retry instead of responding to an unaccepted request
        if config.EMAIL_KEY_RECOVERY and not identity_guard.authorized_chat(
                bot.rpc, accid, int(msg.chat_id), address, contact_id=int(msg.from_id)):
            raise RuntimeError("accepted chat is not ready for encrypted delivery")
    # Apply an authenticated emergency ON immediately, rather than queueing it
    # behind a slow request in the same chat. Its confirmation stays in order.
    parsed = commands.parse(text) if not getattr(msg, "file", None) else None
    if parsed and parsed[0] == "maintenance" and config.is_owner_admin(address):
        # Do not queue the emergency control behind another request from this chat.
        chat.set_sender(address)
        with chat.recipient_guard(msg.chat_id, address, int(msg.from_id), msg):
            if chat.recipient_allowed(msg.chat_id):
                commands.cmd_maintenance(msg.chat_id, parsed[1], parsed[2], locale)
        return None
    owner_control = bool(config.is_owner_admin(address) and parsed and (
        parsed[0] in {"app", "estado", "health", "owner_only"}
        or (parsed[0] == "admin" and parsed[1] and names.word_key(parsed[1][0]) in {"allow", "remove", "block"})))
    if state.maintenance_active() and not owner_control:
        _maintenance_reply(address, msg.chat_id, locale, force=True)
        return None
    if parsed and parsed[0] == "owner_only" and admin.is_admin(address):
        values = parsed[1] + parsed[2].split()
        if values and values[0].lower() in commands.YES:
            if config.INVITE_AUTO_ACCESS:
                access.close_immediately()  # checkpoint later, outside the event thread
            else:
                access.set_owner_only(True)
            queue.wake()
    ticket = (state.work_generation(address), False)
    if not admin.is_admin(address) and (not admin.is_allowed(address) or access.session_stamp(address) != grant_stamp):
        return None
    with _intake_lock:
        _work_tickets[int(msg.id)] = ticket
    return msg, text, locale, address


def _accept(bot: Any, accid: int, msg: Any) -> None:
    """Single entry point for incoming messages, from live events and from the catch-up loop."""
    msg_id = int(msg.id)
    with _intake_lock:
        if msg_id in _taken or _draining.is_set():
            return
        _taken.add(msg_id)
    try:
        if handover.hold_message(msg):
            # Keep the message unread and recoverable; do not send an MDN or a
            # response to an interaction that the other deployment may have served.
            handover.remember("messages", str(msg_id), {"message_id": msg_id})
            return
    except (handover.FenceNotReady, OSError, TypeError, ValueError) as exc:
        log.warning("handover intake deferred: %s", exc.__class__.__name__)
        with _intake_lock:
            _taken.discard(msg_id)
        return
    try:
        job = _screen(bot, accid, msg)
    except Exception as exc:
        log.warning("intake of a message postponed: %s", exc.__class__.__name__)
        with _intake_lock:
            _taken.discard(msg_id)
        return
    if job is None:
        _done(msg_id, rpc=bot.rpc, account=accid, message=msg)
        return
    chat_id = int(msg.chat_id)
    with state.lock:
        _inbox().setdefault(str(msg_id), 0)
        ticket = (state.work_generation(job[3]), False)
    with _intake_lock:
        _work_tickets.setdefault(msg_id, ticket)
        _chat_queues.setdefault(chat_id, deque()).append(job)
        if chat_id in _chat_busy:
            return
        _chat_busy.add(chat_id)
    _chat_pool.submit(_drain_chat, chat_id)


def _drain_chat(chat_id: int) -> None:
    """Run a chat's messages in order without parking pool threads on a lock."""
    while True:
        with _intake_lock:
            queued = _chat_queues.get(chat_id)
            if not queued or _draining.is_set():
                _chat_busy.discard(chat_id)
                return
            job = queued.popleft()
        msg_id = int(job[0].id)
        with state.lock:
            attempts = _inbox().get(str(msg_id), 0) + 1
            _inbox()[str(msg_id)] = attempts
        state.save()  # persist the work before marking it seen, so a restart can replay it
        try:
            rpc, account = chat.rpc(), chat.account()
            seen = _mark_seen(rpc, account, [msg_id], _receipt_allowed(rpc, account, job[0]))
        except Exception:
            seen = False
        if attempts > MAX_ATTEMPTS:
            log.warning("message skipped after %s interrupted attempts", attempts - 1)
        else:
            try:
                _process(*job)
            except Exception:
                log.exception("message processing failed")
        _done(msg_id, message=job[0], already_seen=seen)


def _receipt_allowed(rpc: Any, account: int, message: Any) -> bool:
    """Never reveal a read receipt to an untrusted sender or group."""
    try:
        if message is None or message.from_id in (0, 1, 2) or getattr(message, "is_info", False):
            return False
        info = rpc.get_basic_chat_info(account, int(message.chat_id))
        kind = getattr(info.chat_type, "value", info.chat_type)
        if str(kind) != "Single" or getattr(info, "is_contact_request", False):
            return False
        address = str(rpc.get_contact(account, int(message.from_id)).address or "").strip().lower()
        return bool(admin.is_allowed(address) and identity_guard.authorized_chat(
            rpc, account, int(message.chat_id), address, contact_id=int(message.from_id), message=message))
    except Exception:
        return False


def _mark_seen(rpc: Any, account: int, ids: list[int], receipt: bool) -> bool:
    """Use Delta Chat's real MDN feature, silently advancing rejected messages.

    MDN configuration is shared by the account. The lock covers both switching
    it off for ignored messages and restoring it, so concurrent workers cannot
    accidentally send a receipt to an unauthorized contact. If switching off
    fails, do not mark that message seen. The core sends a receipt only when
    the sender requested one and the chat permits it.
    """
    with _seen_lock:
        try:
            rpc.set_config(account, "mdns_enabled", "1" if receipt else "0")
            rpc.markseen_msgs(account, ids)
            return True
        except Exception as exc:
            log.warning("markseen postponed: %s", exc.__class__.__name__)
            return False
        finally:
            if not receipt:
                try:
                    rpc.set_config(account, "mdns_enabled", "1")
                except Exception as exc:
                    log.warning("read-receipt setting restore failed: %s", exc.__class__.__name__)


def _done(msg_id: int, *, rpc: Any = None, account: int | None = None,
          message: Any = None, already_seen: bool = False) -> None:
    with _intake_lock:
        _work_tickets.pop(msg_id, None)
    with state.lock:
        completed = _inbox().pop(str(msg_id), None) is not None
        if completed:
            try:
                state.save()
            except (OSError, TypeError, ValueError) as exc:
                log.warning("completed inbox checkpoint postponed: %s", exc.__class__.__name__)
    if not already_seen:
        try:
            rpc = rpc if rpc is not None else chat.rpc()
            account = account if account is not None else chat.account()
            _mark_seen(rpc, account, [msg_id], _receipt_allowed(rpc, account, message))
        except Exception as exc:
            log.debug("markseen postponed: %s", exc.__class__.__name__)


def _catch_up(bot: Any, accid: int) -> None:
    """Pick up messages whose live event never arrived, plus the ones a previous session left unfinished."""
    first = True
    last_pending_retry = time.monotonic()
    while not _draining.is_set():
        # Between sessions is not the only chance: a transient admission
        # cause (private window, checkpoint outage) may clear mid-session.
        if time.monotonic() - last_pending_retry >= 900:
            last_pending_retry = time.monotonic()
            try:
                _join_pool.submit(_retry_pending_admissions, bot, accid)
            except Exception:
                pass
        try:
            ids = set(bot.rpc.get_next_msgs(accid))
            if first:
                with state.lock:
                    ids |= {int(key) for key in _inbox()}
            for msg_id in sorted(ids):
                if msg_id in _taken or _draining.is_set():
                    continue
                try:
                    message = bot.rpc.get_message(accid, msg_id)
                except Exception:
                    with state.lock:
                        _inbox().pop(str(msg_id), None)
                    continue
                _accept(bot, accid, message)
        except Exception as exc:
            log.debug("catch-up failed: %s", exc)
        first = False
        _draining.wait(CATCH_UP_EVERY)


def _start_cursor(bot: Any, accid: int) -> None:
    """First run with the cursor: history older than a few minutes counts as handled."""
    try:
        bot.rpc.set_config(accid, "mdns_enabled", "1")
        # A candidate prepared behind a local proxy must not carry that
        # loopback proxy into production, where it refuses every connection.
        bot.rpc.set_config(accid, "proxy_enabled", "0")
        bot.rpc.set_config(accid, "proxy_url", "")
    except Exception as exc:
        log.warning("read-receipt setting postponed: %s", exc.__class__.__name__)
    if state.flag("intake_cursor_v1"):
        return
    try:
        ids = bot.rpc.get_next_msgs(accid)
        old = []
        for msg_id in ids:
            try:
                stamp = float(getattr(bot.rpc.get_message(accid, msg_id), "timestamp", 0) or 0)
            except Exception:
                stamp = 0
            if time.time() - stamp > 600:
                old.append(msg_id)
        if old and not _mark_seen(bot.rpc, accid, old, False):
            return  # do not claim a seeded cursor if silent marking failed
        state.set_flag("intake_cursor_v1", time.time())
        log.info("intake cursor ready: %s old messages marked handled", len(old))
    except Exception as exc:
        log.warning("intake cursor setup failed: %s", exc)


# ---------------------------------------------------------------------------
# Graceful stop: work in progress finishes, outgoing mail leaves, state is saved, then the core stops.
# ---------------------------------------------------------------------------
def _busy() -> int:
    from . import group_tools
    with _intake_lock:
        return len(_chat_busy) + group_tools.busy()


_stopped = threading.Event()


def _graceful(signum: int, _frame: Any) -> None:
    if _stopped.is_set():
        raise KeyboardInterrupt  # drain finished: leave the core loop, which closes the core cleanly
    if _draining.is_set():
        return
    _draining.set()
    miniapp.pause()
    threading.Thread(target=_shutdown, args=(signal.Signals(signum).name,), name="shutdown", daemon=True).start()


def _shutdown(reason: str) -> None:
    log.info("stopping (%s): finishing work in progress", reason)
    live_web.shutdown()
    deadline = time.time() + DRAIN_SECONDS
    while time.time() < deadline and (_busy() or miniapp.busy()):
        time.sleep(1)
    flush_until = time.time() + 20
    while time.time() < flush_until and chat.pending_outgoing():
        time.sleep(1)
    try:
        state.save()
    except Exception as exc:
        log.warning("final state save failed: %s", exc)
    log.info("stopped cleanly: %s chats busy, %s app operations, %s messages unsent", _busy(), miniapp.busy(), chat.pending_outgoing())
    _stopped.set()
    os.kill(os.getpid(), signal.SIGINT)  # wakes the main loop, which then closes the core


def _watch_updates() -> None:
    """A new commit on the deployed branch makes the session hand over gracefully to a fresh one."""
    running, repo, ref = os.environ.get("RUNNING_SHA", ""), os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_REF_NAME", "")
    marker, token = os.environ.get("RESTART_MARKER", ""), os.environ.get("UPDATE_CHECK_TOKEN", "")
    if not (running and repo and ref and marker):
        return
    seen = 0
    while not _draining.is_set():
        _draining.wait(300)
        try:
            response = net.request(
                "GET", f"https://api.github.com/repos/{repo}/commits/{quote(ref, safe='')}",
                headers={"Accept": "application/vnd.github.sha", "User-Agent": "michiflin",
                         **({"Authorization": f"Bearer {token}"} if token else {})},
                timeout=20, stream=True, follow_redirects=False,
            )
            try:
                if 300 <= response.status_code < 400:
                    raise ValueError("update redirect refused")
                response.raise_for_status()
                latest = next(response.iter_content(chunk_size=64), b"").decode().strip()
            finally:
                response.close()
        except Exception as exc:
            log.debug("update check failed: %s", exc)
            continue
        perf.latest_sha = latest or perf.latest_sha
        seen = seen + 1 if latest and latest != running else 0
        if seen >= 2 and not _busy() and not miniapp.busy():
            log.info("new version published: handing over to a fresh session")
            try:
                with open(marker, "w", encoding="utf-8") as handle:
                    handle.write(latest)
            except OSError:
                pass
            _graceful(signal.SIGTERM, None)
            return


GENERIC_REPLY_TEXT = (
    "Hola 👋 Tu acceso aún no está activo. Si recibiste una invitación, espera un poco "
    "e inténtalo de nuevo más tarde; si el problema sigue, contacta a la persona que te invitó.\n\n"
    "Hello 👋 Your access is not active yet. If you received an invitation, please wait a while "
    "and try again later; if it persists, contact the person who invited you."
)
_pending_retry_lock = threading.Lock()


def _note_pending_quietly(address: str, contact_id: int, reason: str) -> None:
    from . import community
    try:
        community.note_pending(address, int(contact_id), reason)
    except Exception as exc:
        # Best-effort durability on top of the in-process retries; the
        # address and invitation must never appear in logs.
        log.warning("admission pending record deferred (%s)", type(exc).__name__)


def _clear_pending_quietly(address: str) -> None:
    from . import community
    try:
        community.clear_pending(address)
    except Exception as exc:
        log.warning("admission pending clear deferred (%s)", type(exc).__name__)


def _generic_reply(bot: Any, accid: int, contact_id: int, address: str) -> bool:
    """Opt-in generic rejection reply (INVITE_GENERIC_REPLY, off by default).

    Only for a directly verified key contact in an encrypted single chat --
    i.e. someone who completed SecureJoin -- with the exact same text for
    private mode, bans and transient failures, throttled durably to one per
    address+chat every 6 hours. Enabling it accepts the contact request so
    the message can be delivered; it never grants access.
    """
    if not config.INVITE_GENERIC_REPLY or not config.INVITE_AUTO_ACCESS \
            or config.is_owner_admin(address):
        return False
    from . import community
    try:
        contact = bot.rpc.get_contact(accid, int(contact_id))
        if (str(getattr(contact, "address", "") or "").lower() != address
                or getattr(contact, "is_verified", None) is not True
                or getattr(contact, "verifier_id", None) != 1
                or getattr(contact, "is_key_contact", None) is not True
                or getattr(contact, "e2ee_avail", None) is not True):
            return False
        chat_id = int(bot.rpc.create_chat_by_contact_id(accid, int(contact_id)))
        info = bot.rpc.get_basic_chat_info(accid, chat_id)
        kind = getattr(info.chat_type, "value", info.chat_type)
        members = bot.rpc.get_chat_contacts(accid, chat_id)
        if (chat_id <= 9 or str(kind) != "Single" or info.is_encrypted is not True
                or info.is_self_talk is not False
                or len(members) != 1 or int(members[0]) != int(contact_id)):
            return False
        if not community.generic_reply_due(address, chat_id):
            return False
        if getattr(info, "is_contact_request", False):
            bot.rpc.accept_chat(accid, chat_id)
            if bot.rpc.get_basic_chat_info(accid, chat_id).is_contact_request is not False:
                return False
        state.check_work_allowed()
        from deltachat2 import MessageData
        bot.rpc.send_msg(accid, chat_id, MessageData(text=GENERIC_REPLY_TEXT))
        community.note_generic_reply(address, chat_id)
        return True
    except Exception as exc:
        log.warning("generic admission reply deferred (%s)", type(exc).__name__)
        return False


def _welcome_result(bot: Any, accid: int, contact_id: int,
                    *, final: bool = False) -> tuple[bool, bool, str]:
    """(done, admitted, reason) for one SecureJoin-completed contact.

    done=False asks the bounded worker to retry. A transient refusal is
    recorded durably (community.note_pending) from the first observation,
    so a crash or restart between sessions retries it at startup and
    periodically until expiry; admission is re-validated from scratch on
    every attempt and is idempotent, so retries never duplicate a grant.
    """
    from . import community
    address = ""
    admitted = False
    try:
        if not chat.ready():
            chat.bind(bot, accid)
        address = str(bot.rpc.get_contact(accid, contact_id).address or "").lower()
        if config.INVITE_AUTO_ACCESS and not config.is_owner_admin(address):
            admitted, reason, retryable = community.admit_result(bot.rpc, accid, contact_id)
            if not admitted:
                if reason in community.PENDING_REASONS:
                    _note_pending_quietly(address, contact_id, reason)
                elif reason in community.TERMINAL_REASONS:
                    _clear_pending_quietly(address)
                if retryable and not final:
                    return False, False, reason  # metadata may not be visible in the core yet
                if reason != "owner_admin" and admin.record_attempt(
                        address, kind="admission", reason=reason):
                    pending_note = ("Queda registrado y se reintentará automáticamente; "
                                    "no hace falta repetir la invitación."
                                    if reason in community.PENDING_REASONS else
                                    "Revisa Registros; si el acceso está abierto, pide que repita la invitación.")
                    if not admin.alert_admins(
                            f"🛡️ Invitación rechazada: {address}\nMotivo: {reason}. {pending_note}"):
                        admin.alert_failed(address, "admission", reason)
                _generic_reply(bot, accid, contact_id, address)
                return True, False, reason
        if not admin.is_allowed(address):
            log.warning("secure-join welcome refused: not_allowed")
            if admitted and config.INVITE_AUTO_ACCESS:
                # Granted, then access closed before the welcome: keep a
                # pending record so reopening/restart finishes the job.
                _note_pending_quietly(address, contact_id, "private_mode")
                if final:
                    _generic_reply(bot, accid, contact_id, address)
            return True, admitted, "not_allowed"
        chat_id = int(bot.rpc.create_chat_by_contact_id(accid, contact_id))
        if not identity_guard.authorized_chat(bot.rpc, accid, chat_id, address, contact_id=contact_id,
                                              allow_rotation=config.EMAIL_KEY_RECOVERY and (not config.INVITE_AUTO_ACCESS or config.is_owner_admin(address))):
            log.warning("secure-join welcome refused: identity_unverified")
            if config.INVITE_AUTO_ACCESS and not config.is_owner_admin(address):
                _note_pending_quietly(address, contact_id, "identity_unverified")
            return False, admitted, "identity_unverified"  # grant exists; core identity view may still be settling
        if config.EMAIL_KEY_RECOVERY and (not config.INVITE_AUTO_ACCESS or config.is_owner_admin(address)):
            info = bot.rpc.get_basic_chat_info(accid, chat_id)
            if getattr(info, "is_contact_request", False):
                bot.rpc.accept_chat(accid, chat_id)
            if not identity_guard.authorized_chat(bot.rpc, accid, chat_id, address, contact_id=contact_id):
                return True, admitted, "identity_unverified"
        lock = _chat_locks.setdefault(chat_id, threading.Lock())
        with lock, chat.recipient_guard(chat_id, address, contact_id):
            chat.set_sender(address)
            miniapp.welcome(chat_id, _welcome_locale(chat_id))
        if address:
            _clear_pending_quietly(address)
        return True, True, ""
    except Exception as exc:
        # The email address and invitation must never appear in logs.
        log.warning("secure-join welcome deferred (%s)", type(exc).__name__)
        if address and config.INVITE_AUTO_ACCESS and not config.is_owner_admin(address):
            _note_pending_quietly(address, contact_id, "exception")
            if final and not admitted:
                _generic_reply(bot, accid, contact_id, address)
        return False, admitted, "exception"


def _welcome(bot: Any, accid: int, contact_id: int) -> bool:
    """Process only a successful inviter event; False asks the bounded worker to retry."""
    return _welcome_result(bot, accid, contact_id)[0]


def _submit_welcome(bot: Any, accid: int, contact_id: int) -> None:
    if not _join_slots.acquire(blocking=False):
        log.warning("secure-join capacity reached; recording a durable pending admission")
        if config.INVITE_AUTO_ACCESS:
            try:
                address = str(bot.rpc.get_contact(accid, contact_id).address or "").lower()
                if address and not config.is_owner_admin(address):
                    _note_pending_quietly(address, contact_id, "unknown")
            except Exception:
                pass
        return
    def run() -> None:
        try:
            delays = (0, 5, 20, 60)
            for index, delay in enumerate(delays):
                if delay and _draining.wait(delay):
                    return
                if _welcome_result(bot, accid, contact_id,
                                   final=index == len(delays) - 1)[0]:
                    return
        finally:
            _join_slots.release()
    try:
        _join_pool.submit(run)
    except Exception:
        _join_slots.release()
        raise


def _retry_pending_admissions(bot: Any, accid: int) -> int:
    """Retry durable pending admissions (startup + periodic); returns count.

    Each record goes through the full welcome path again, so key/chat/ban/
    access-mode are re-validated and an already-admitted guest is not
    granted twice. Terminal refusals and successes clear the record inside
    _welcome_result; transient failures keep it until expiry.
    """
    if maintenance.silent() or not config.INVITE_AUTO_ACCESS or _draining.is_set():
        return 0
    if not _pending_retry_lock.acquire(blocking=False):
        return 0
    from . import community
    tried = 0
    try:
        for entry in community.pending_admissions():
            if _draining.is_set():
                break
            tried += 1
            try:
                _welcome_result(bot, accid, int(entry["contact"]), final=True)
            except Exception as exc:  # _welcome_result already guards; belt and braces
                log.warning("pending admission retry deferred (%s)", type(exc).__name__)
    finally:
        _pending_retry_lock.release()
    return tried
def _bootstrap_invitees(bot: Any, accid: int) -> None:
    """Finish a welcome after a crash, without adopting any historic allow-list."""
    if maintenance.silent() or not config.INVITE_AUTO_ACCESS:
        return
    # SecureJoins completed in an earlier session that could not be
    # admitted then get their retry before the welcome sweep.
    _retry_pending_admissions(bot, accid)
    from . import community
    for address in community.addresses():
        if _draining.is_set() or not admin.is_allowed(address):
            continue
        try:
            entry = community.record(address)
            chat_id = int(entry["chat"]) if entry else 0
            members = bot.rpc.get_chat_contacts(accid, chat_id)
            if len(members) != 1 or not identity_guard.authorized_chat(bot.rpc, accid, chat_id, address, contact_id=int(members[0])):
                continue
            lock = _chat_locks.setdefault(chat_id, threading.Lock())
            with lock, chat.recipient_guard(chat_id, address, int(members[0])):
                chat.set_sender(address)
                # Recover a missing first welcome, never upgrade inactive chats
                # merely because the bot restarted.
                if not miniapp._bound_apps(chat_id):
                    miniapp.welcome(chat_id, _welcome_locale(chat_id))
        except Exception as exc:
            log.warning("invitee welcome deferred (%s)", type(exc).__name__)


def _bootstrap_verified_owner(bot: Any, accid: int) -> None:
    """Offer the new miniapp in the already verified owner chat, once bound."""
    if maintenance.silent() or config.EMAIL_KEY_RECOVERY or not (config.BOT_EPOCH_STRICT and config.BOT_VERIFIED_CONTACTS_ONLY and config.OWNER_ONLY):
        return
    try:
        marker = json.loads((config.CONFIG_DIR / ".verified-identity-v1.json").read_text(encoding="utf-8"))
        if (marker.get("confirmed") is not True or marker.get("epoch") != config.BOT_EPOCH
                or str(marker.get("owner_address") or "").casefold() != config.OWNER_ADDRESS.casefold()
                or identity_guard.normalize_fingerprint(marker.get("owner_fingerprint", ""))
                   != identity_guard.normalize_fingerprint(config.OWNER_PGP_FINGERPRINT)):
            return
        chat_id = int(marker["owner_chat"])
        members = bot.rpc.get_chat_contacts(accid, chat_id)
        if len(members) != 1 or not identity_guard.authorized_chat(bot.rpc, accid, chat_id, config.OWNER_ADDRESS,
                                                                    contact_id=int(members[0])):
            return
        lock = _chat_locks.setdefault(chat_id, threading.Lock())
        with lock, chat.recipient_guard(chat_id, config.OWNER_ADDRESS, int(members[0])):
            chat.set_sender(config.OWNER_ADDRESS)
            # A temporary RPC lookup failure is not evidence that an old app
            # disappeared. Keep its binding and wait for the owner to interact.
            if (chat.recipient_allowed(chat_id) and not miniapp._bound_apps(chat_id)
                    and not miniapp.latest_instance(chat_id)):
                miniapp.welcome(chat_id, _welcome_locale(chat_id))
    except Exception as exc:
        log.warning("verified-owner startup deferred (%s)", type(exc).__name__)


def _bootstrap_email_recovery(bot: Any, accid: int) -> None:
    """Restore automatic welcomes for configured admins without reading text.

    In opt-in email mode the newest encrypted incoming message may identify a
    replacement key. This is deliberately vulnerable to address impersonation;
    no wider address list or historical guest grant is activated here.
    """
    if maintenance.silent() or not config.EMAIL_KEY_RECOVERY:
        return
    try:
        addresses = {address.casefold() for address in config.owner_admin_addresses() if admin.is_allowed(address)}
        if not addresses:
            return
        # Only the two explicitly configured admins may be unblocked. No other
        # historical address or individual grant is restored by this step.
        for address in addresses:
            admin._set_blocked_contact(address, False)
        candidates: dict[str, tuple[int, int, int, Any]] = {}
        entries: list[int] = []
        for flags in (0, 1):
            entries.extend(int(x) for x in bot.rpc.get_chatlist_entries(accid, flags, None, None) if int(x) > 9)
        # A contact request or hidden chat may not appear in the normal list.
        # Look up only the explicitly configured administrator addresses.
        priority: list[int] = []
        for address in addresses:
            try:
                for contact in bot.rpc.get_contacts(accid, 0, address):
                    if str(contact.address or "").strip().casefold() != address:
                        continue
                    target = int(bot.rpc.get_chat_id_by_contact_id(accid, int(contact.id)) or 0)
                    if target > 9:
                        priority.append(target)
            except Exception:
                continue
        for chat_id in list(dict.fromkeys(priority + entries))[:500]:
            try:
                info = bot.rpc.get_basic_chat_info(accid, chat_id)
                kind = getattr(info.chat_type, "value", info.chat_type)
                if str(kind) != "Single" or info.is_encrypted is not True or info.is_self_talk is not False:
                    continue
                members = bot.rpc.get_chat_contacts(accid, chat_id)
                if len(members) != 1:
                    continue
                contact_id = int(members[0])
                address = str(bot.rpc.get_contact(accid, contact_id).address or "").strip().casefold()
                if address not in addresses:
                    continue
                bound = identity_guard.current_email_chat(address)
                if bound:
                    if bound == chat_id and getattr(info, "is_contact_request", False):
                        # A crash may have happened after the new key was saved
                        # but before its pending contact request was accepted.
                        contact = bot.rpc.get_contact(accid, contact_id)
                        fingerprint = identity_guard.contact_fingerprint(bot.rpc, accid, contact_id)
                        if (contact.is_key_contact is True and contact.e2ee_avail is True
                                and identity_guard._email_binding(address, chat_id, fingerprint, False)):
                            bot.rpc.accept_chat(accid, chat_id)
                    if bound == chat_id and identity_guard.authorized_chat(bot.rpc, accid, chat_id, address, contact_id=contact_id):
                        candidates[address] = (2**63 - 1, chat_id, contact_id, None)
                    continue
                for msg_id in reversed(bot.rpc.get_message_ids(accid, chat_id, False, False)[-40:]):
                    msg = bot.rpc.get_message(accid, int(msg_id))
                    if int(msg.from_id) != contact_id or msg.show_padlock is not True or getattr(msg, "is_info", False):
                        continue
                    # Inspect without learning or retiring a key: only after
                    # all candidate chats are compared may the newest bind.
                    if not identity_guard.authorized_chat(bot.rpc, accid, chat_id, address,
                                                          contact_id=contact_id, message=msg, _inspect_recovery=True):
                        continue
                    timestamp = int(getattr(msg, "received_timestamp", 0) or 0)
                    old = candidates.get(address)
                    if old is None or (timestamp, int(msg_id)) > (old[0], int(getattr(old[3], "id", 0) or 0)):
                        candidates[address] = (timestamp, chat_id, contact_id, msg)
                    break
            except Exception:
                continue
        for address, (_, chat_id, contact_id, msg) in candidates.items():
            if msg is not None and not identity_guard.authorized_chat(bot.rpc, accid, chat_id, address,
                                                                       contact_id=contact_id, message=msg):
                continue
            info = bot.rpc.get_basic_chat_info(accid, chat_id)
            if getattr(info, "is_contact_request", False):
                bot.rpc.accept_chat(accid, chat_id)
            if not identity_guard.authorized_chat(bot.rpc, accid, chat_id, address, contact_id=contact_id):
                continue
            lock = _chat_locks.setdefault(chat_id, threading.Lock())
            with lock, chat.recipient_guard(chat_id, address, contact_id):
                chat.set_sender(address)
                if chat.recipient_allowed(chat_id) and not miniapp._bound_apps(chat_id):
                    miniapp.welcome(chat_id, _welcome_locale(chat_id))
    except Exception as exc:
        log.warning("email recovery startup deferred (%s)", type(exc).__name__)


_core_seen: dict[str, float] = {}
_CORE_EVENTS = (EventTypeWarning, EventTypeError, EventTypeImapConnected,
                EventTypeIncomingMsg, EventTypeSecurejoinInviterProgress)
# Harmless, unfixable Delta Chat Core warnings that flood logs & Admin -> Registros
# (never suppresses EventTypeError or unexpected real failures):
# - IPv6 probe failure (os error 101 Network unreachable) on IPv4-only runners before instant IPv4 fallback
# - MDN read-receipt requests intentionally ignored by bots
# - Remote delete requests targeting messages already absent/pruned
# - Unencrypted incoming mail rejected by design
# - Single transient SMTP retry emitted while falling back from IPv6 to IPv4
_BENIGN_CORE_WARNINGS = (
    "network unreachable (os error 101)",
    "requested a read receipt to",
    "fetched unencrypted message, ignoring",
    "send_smtp_messages failed: failed to send message: retry.",
)


def _is_benign_core_warning(text: str) -> bool:
    low = text.lower()
    if any(needle in low for needle in _BENIGN_CORE_WARNINGS):
        return True
    return "delete message:" in low and "not found." in low


@cli.on(events.RawEvent(func=lambda event: isinstance(event, _CORE_EVENTS)))
def on_core_event(bot: Any, accid: int, event: Any) -> None:
    """Surface core connectivity problems and handshakes in the service log."""
    if isinstance(event, EventTypeIncomingMsg):
        log.info("incoming message in chat %s", event.chat_id)
        return
    if isinstance(event, EventTypeSecurejoinInviterProgress):
        log.info("secure join progress %s for contact %s", event.progress, event.contact_id)
        if int(event.progress) == 1000:
            _submit_welcome(bot, accid, int(event.contact_id))
        return
    # Preserve more diagnostic context, but sanitize before deduplication or logging.
    text = admin.redact_log(str(getattr(event, "msg", "")))[:2000]
    if isinstance(event, EventTypeWarning) and _is_benign_core_warning(text):
        log.debug("core (ignored benign warning): %s", text)
        return
    key = text.split(":", 2)[-1][:80]
    now = time.time()
    if now - _core_seen.get(key, 0) < 600:
        return
    _core_seen[key] = now
    level = logging.ERROR if isinstance(event, EventTypeError) else logging.WARNING
    if isinstance(event, EventTypeImapConnected):
        level = logging.INFO
    log.log(level, "core: %s", text)


@cli.on(events.RawEvent(func=lambda event: isinstance(event, EventTypeWebxdcStatusUpdate)))
def on_app_update(bot: Any, accid: int, event: Any) -> None:
    if _draining.is_set():
        return
    if not chat.ready():
        chat.bind(bot, accid)
    msg_id = int(event.msg_id)
    with state.lock:
        entry = miniapp._instance(msg_id)
        if entry:
            entry["active"] = time.time()  # an overflowed event remains eligible for the next sweep
        owner = bool(entry and admin.is_admin(str(entry.get("addr") or "")))
    slots, pool = (_owner_event_slots, _owner_event_pool) if owner else (_app_event_slots, _app_event_pool)
    with _app_event_lock:
        if msg_id in _app_events_pending:
            _app_events_pending[msg_id] = True
            return
        if not slots.acquire(blocking=False):
            return  # the periodic sweep re-reads the durable update later
        _app_events_pending[msg_id] = False
    def dispatch() -> None:
        removed = False
        try:
            for _ in range(4):
                miniapp.on_status_update(msg_id, from_event=True)
                with _app_event_lock:
                    if not _app_events_pending.get(msg_id):
                        _app_events_pending.pop(msg_id, None)
                        removed = True
                        break
                    _app_events_pending[msg_id] = False
        finally:
            if not removed:
                with _app_event_lock:
                    _app_events_pending.pop(msg_id, None)
            slots.release()
    try:
        pool.submit(dispatch)
    except Exception:
        with _app_event_lock:
            _app_events_pending.pop(msg_id, None)
        slots.release()
        raise


@cli.on(events.RawEvent(func=lambda event: isinstance(event, (EventTypeWebxdcRealtimeAdvertisementReceived, EventTypeWebxdcRealtimeData))))
def on_app_realtime(bot: Any, accid: int, event: Any) -> None:
    if _draining.is_set():
        return
    if not chat.ready():
        chat.bind(bot, accid)
    if not _realtime_slots.acquire(blocking=False):
        return
    def dispatch() -> None:
        try:
            if isinstance(event, EventTypeWebxdcRealtimeAdvertisementReceived):
                live_web.advertisement(int(event.msg_id))
            elif len(event.data) <= live_web.MAX_MESSAGE:
                live_web.receive(int(event.msg_id), event.data)
        finally:
            _realtime_slots.release()
    _realtime_pool.submit(dispatch)


@cli.on(events.NewMessage)
def on_message(bot: Any, accid: int, event: Any) -> None:
    if not chat.ready():
        chat.bind(bot, accid)
    _accept(bot, accid, event.msg)


def _maintenance_reply(address: str, chat_id: int, locale: str, force: bool = False) -> None:
    """Notify an authorized user; operational maintenance answers each attempt."""
    now = time.time()
    if not force and now - _maintenance_notice.get(address, 0.0) < MAINTENANCE_NOTICE_GAP:
        return
    _maintenance_notice[address] = now
    if state.maintenance_active():
        chat.text(chat_id, miniapp.maintenance_message(locale))
    else:
        chat.text(chat_id, tr(locale,
              "🛠️ Michiflin está en mantenimiento y temporalmente solo lo puede usar su dueño.",
              "🛠️ Michiflin is under maintenance and temporarily available only to its owner."))


def _refuse(address: str, text: str, chat_id: int, contact_id: int = 0) -> None:
    """Unknown contacts get no reply: the attempt is logged, admins are alerted and the contact is blocked."""
    log.warning("message from an unauthorized contact in chat %s", chat_id)
    if admin.record_attempt(address, text):
        if not admin.alert_admins(admin.alert_text(address, text)):
            admin.alert_failed(address)
    admin.block_unknown(address, contact_id)


def _housekeeping() -> None:
    while True:
        time.sleep(1800)
        try:
            if not access.preserve_history():
                chat.prune_history(3600, keep=queue.source_messages() | miniapp.instance_ids() | {int(key) for key in _inbox()})
            if not access.preserve_history():
                for item in config.TEMP_ROOT.glob("*"):
                    if item.is_file() and time.time() - item.stat().st_mtime > 3600:
                        item.unlink(missing_ok=True)
            state.save()
        except Exception as exc:
            log.warning("housekeeping: %s", exc)


def _background_after_maintenance(function: Any) -> None:
    """Defer startup work while paused; retry safe setup after a pause transition."""
    while not _draining.is_set():
        if state.maintenance_active():
            _draining.wait(1)
            continue
        epoch = state.maintenance_generation()
        function()
        if state.maintenance_generation() == epoch:
            return


@cli.on_start
def on_start(bot: Any, args: Any) -> None:
    accounts = bot.rpc.get_all_account_ids()
    if not accounts:
        return
    accid = args.account or accounts[0]
    chat.bind(bot, accid)
    try:
        if profile.ensure_profile(bot.rpc, accid):
            log.info("bot profile status updated")
    except Exception as exc:
        log.warning("bot profile status could not be updated (%s)", type(exc).__name__)
    links.set_bot_address(chat.self_address())
    state.load()
    access.restore_policy()
    # Restore the owner's operational pause after a restart; access gates remain separate.
    from . import maintenance
    notice_state = state.data.get("maintenance_notice") or {}
    if (not maintenance.silent() and (maintenance.get()["active"] or notice_state.get("profile_suffix"))
            and not maintenance.sync_profile()):
        log.warning("maintenance notice profile could not be updated")
    if not access.preserve_history():
        shutil.rmtree(config.TEMP_ROOT, ignore_errors=True)
    config.private_dir(config.TEMP_ROOT)
    # Never purge pending mail automatically: the owner must explicitly choose
    # whether to remove old messages, especially during a state migration.
    ai.build_registry()
    threading.Thread(target=_background_after_maintenance, args=(ai.discover,), name="discover", daemon=True).start()
    threading.Thread(target=_background_after_maintenance, args=(ai.health_check,), name="ai-health", daemon=True).start()
    from . import book_library
    threading.Thread(target=_background_after_maintenance, args=(book_library.warm_up,), name="books-warmup", daemon=True).start()
    threading.Thread(target=lambda: log.info("coder sandbox: %s", "isolated" if coder.isolation() else "off, files only"),
                     name="coder-probe", daemon=True).start()
    if browser.available():
        threading.Thread(target=_background_after_maintenance, args=(browser.warm_up,), name="browser-warmup", daemon=True).start()
    threading.Thread(target=maintenance.scheduler, name="maintenance-scheduler", daemon=True).start()
    threading.Thread(target=rates_monitor.run, args=(_draining,), name="eltoque-monitor", daemon=True).start()
    threading.Thread(target=weather_home.run, args=(_draining,), name="weather-home", daemon=True).start()
    from . import runtime_extensions
    try:
        runtime_extensions.load()
    except ValueError:
        log.warning("private runtime unavailable; optional delivery disabled")
    queue.start()
    _start_cursor(bot, accid)
    from . import owner_recovery
    _pool.submit(owner_recovery.deliver)
    _pool.submit(owner_recovery.deliver_requested_refresh)
    _pool.submit(_bootstrap_verified_owner, bot, accid)
    _pool.submit(_bootstrap_email_recovery, bot, accid)
    _pool.submit(_leave_existing_groups, bot, accid)
    if config.INVITE_AUTO_ACCESS:
        _join_pool.submit(_bootstrap_invitees, bot, accid)
    threading.Thread(target=_catch_up, args=(bot, accid), name="catch-up", daemon=True).start()
    threading.Thread(target=_watch_updates, name="update-watch", daemon=True).start()
    threading.Thread(target=_housekeeping, name="housekeeping", daemon=True).start()
    if not maintenance.silent():
        threading.Thread(target=miniapp.deliver_owner_notice, name="owner-notice", daemon=True).start()
    threading.Thread(target=miniapp.deliver_update_broadcast, name="update-broadcast", daemon=True).start()
    threading.Thread(target=miniapp.deliver_update_notice_broadcast, name="update-notice-broadcast", daemon=True).start()
    threading.Thread(target=miniapp.deliver_maintenance_broadcast, name="maintenance-broadcast", daemon=True).start()
    threading.Thread(target=miniapp.sweep_forever, name="app-sweep", daemon=True).start()
    log.info("Michiflin AI ready: %s providers", len(ai.providers()))
    _resume_github_handover()


def _resume_github_handover() -> None:
    """End the verified handover pause once, without unsolicited announcements.

    The persisted marker is written first: an interrupted transition fails
    closed instead of disabling a later maintenance chosen by the owner.
    """
    flag = "github_handover_resumed_v1"
    if (os.getenv("MICHIFLIN_GITHUB_RESUME_ONCE") != "1" or state.flag(flag)
            or not maintenance.silent_active() or not chat.ready()):
        return
    notice = maintenance.get()
    state.set_flag(flag, True)
    maintenance.set_notice(False, notice["es"], notice["en"], minutes=0)
    log.info("GitHub handover initialized; quiet maintenance ended")


class _Redact(logging.Filter):
    """Server logs may be public: e-mail addresses and invite links never reach them."""
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg, record.args = admin.redact_log(record.getMessage()), None
        if record.exc_info:
            import traceback
            record.exc_text = admin.redact_log("".join(traceback.format_exception(*record.exc_info)))
        return True


@cli.on_init
def on_init(bot: Any, args: Any) -> None:
    bot.logger.addFilter(_Redact())


def main() -> None:
    config.validate_web_session_key()  # fail closed before anything starts
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for handler in logging.getLogger().handlers:
        handler.addFilter(_Redact())
    admin.install_log_buffer()
    signal.signal(signal.SIGTERM, _graceful)
    signal.signal(signal.SIGINT, _graceful)  # background jobs start with SIGINT ignored; it must reach us
    try:
        cli.start()
    except KeyboardInterrupt:
        pass
