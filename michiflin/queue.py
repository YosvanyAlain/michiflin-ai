"""Download queue: prepare (download, verify, split) and deliver parts one by one.

Delivery waits for each part to reach the relay before sending the next, honors the
send window, batch size, delay and optional daily cap, and survives restarts by
re-downloading and resuming when the source hash is unchanged.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import secrets
import stat
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import quote
from typing import Any, BinaryIO, Callable

from . import transfer_limits
from . import access, admin, book_library, chat, config, files, identity_guard, media, names, progress, state, usage, mail_profiles
from . import delivery as delivery_adapter
from .config import MIB
from .util import clean_filename, duration_text, human_size, local_time, tr

log = logging.getLogger("michiflin")

ACTIVE = {"queued", "downloading", "packing", "ready", "sending"}
FINAL = {"done", "failed", "cancelled"}
STATUS_LABELS = {
    "queued": ("⏳ en cola", "⏳ queued"),
    "downloading": ("⬇️ descargando", "⬇️ downloading"),
    "packing": ("🗜️ empaquetando", "🗜️ packing"),
    "ready": ("📦 listo", "📦 ready"),
    "sending": ("📤 enviando", "📤 sending"),
    "done": ("✅ entregado", "✅ delivered"),
    "failed": ("❌ falló", "❌ failed"),
    "cancelled": ("🚫 cancelado", "🚫 cancelled"),
}

PREPARERS = 2  # downloads run side by side, so one long download never blocks everyone else
# Fairness aging: a job waiting this long outranks turn order and the soft
# daily quota, so nobody starves behind a stream of newer arrivals. Below
# the threshold the soft quota decides before turn order.
AGING_SECONDS = 1800
# Retry dead-ends become visible dead letters after this many attempts
# instead of looping forever: held, error-coded, owner-notified where the
# target is verified, and resumable/cancellable by the owner.
DEAD_LETTER_SEND_ZERO = 5
DEAD_LETTER_UNVERIFIED = 10
DEAD_LETTER_SENDER_ERRORS = 5
DEAD_LETTER_CODES = frozenset({"send_rejected", "target_unverified", "daily_cap_below_part",
                               "delivery_unknown", "sender_error"})
_wake = threading.Event()
_claim = threading.Lock()
_admission_lock = threading.RLock()
_pending_admissions: dict[str, tuple[str, int]] = {}
_prepare_turns: dict[str, int] = {}
_delivery_turns: dict[str, int] = {}
_delivery_job_turns: dict[str, int] = {}
_prepare_seq = 0
_delivery_seq = 0
_stop_flags: dict[str, threading.Event] = {}
_job_claims: dict[str, tuple[str, int]] = {}
_claim_seq = 0
_claim_generations: dict[str, int] = {}
_delivery_generations: dict[str, int] = {}
_notices: dict[str, progress.Notice] = {}
_started = False
_locale = "es"


def set_locale(locale: str) -> None:
    global _locale
    _locale = locale or "es"


# ---------------------------------------------------------------------------
# Job storage helpers.
# ---------------------------------------------------------------------------
def jobs() -> dict[str, dict[str, Any]]:
    return state.data["jobs"]


def get(job_id: str) -> dict[str, Any] | None:
    """A user-facing job id must belong to the current authenticated sender."""
    sender = (chat.sender() or state.request_sender() or "").strip().lower()
    with state.lock:
        job = jobs().get(str(job_id).lstrip("#"))
        owner = str(job.get("addr") or "").strip().lower() if job else ""
        return job if job and sender and owner == sender and access.job_allowed(job) else None


LISTENERS: list[Callable[[dict[str, Any], dict[str, Any]], None]] = []


def update(job: dict[str, Any], **values: Any) -> None:
    with state.lock:
        if values.get("status") in {"queued", "ready", "sending"} and job.get("status") != values["status"]:
            values.setdefault("wait_since", time.time())  # fairness aging clock
        job.update(values)
        job["updated"] = time.time()
    state.save()
    for listener in LISTENERS:
        try:
            listener(job, values)
        except Exception:
            log.exception("job listener failed")


def folder(job: dict[str, Any]) -> Path:
    return config.JOB_ROOT / str(job["id"])


def _next_id() -> str:
    with state.lock:
        number = int(state.data["flags"].get("job_seq", 0)) + 1
        state.data["flags"]["job_seq"] = number
    return str(number)


def queue_bytes() -> int:
    total = 0
    if config.JOB_ROOT.exists():
        for item in config.JOB_ROOT.rglob("*"):
            try:
                if item.is_file() and not item.is_symlink():
                    total += item.stat().st_size
            except FileNotFoundError:
                continue  # another worker finished or cleaned this temporary file
    return total


def free_disk() -> int:
    config.private_dir(config.JOB_ROOT)
    return shutil.disk_usage(config.JOB_ROOT).free


def _new_job(chat_id: int, kind: str, url: str, title: str, size: int, **extra: Any) -> dict[str, Any]:
    address = chat.sender().strip().lower()
    delivery = mail_profiles.effective_settings(address, {
        "part_mb": int(state.setting("part_mb")), "batch": int(state.setting("batch")),
        "delay": int(state.setting("delay")), "daily_cap_mb": int(state.setting("daily_cap_mb")),
    })
    job = {
        "id": _next_id(), "chat": chat_id, "delivery_method": delivery_adapter.current(), "kind": kind, "url": url, "title": title, "name": "", "ext": "",
        "mime": "", "label": "", "size_est": size, "size": 0, "quality": 0, "audio_format": state.setting("audio_format"),
        "part_mb": delivery["part_mb"], "part_format": state.setting("part_format"), "status": "queued",
        "delivery_batch": delivery["batch"], "delivery_delay": delivery["delay"],
        "delivery_daily_cap_mb": delivery["daily_cap_mb"],
        "hold": False, "parts": 0, "todo": [], "sent": 0, "sha": "", "created": time.time(), "updated": time.time(), "wait_since": time.time(),
        "error": "", "not_before": 0.0, "retries": 0, "progress": 0, "messages": [], "resumable": False,
        "locale": _locale, "source_msg": progress.hand_off(), "origin": "app" if chat.capturing() else "chat",
        "addr": address, "epoch": config.BOT_EPOCH,
    }
    job.update(extra)
    job["access_session"] = access.session_stamp(address)
    # Explicit arguments and persisted jobs must not bypass a verified per-mailbox ceiling.
    delivery = mail_profiles.effective_settings(address, {
        "part_mb": int(job.get("part_mb", delivery["part_mb"])),
        "batch": int(job.get("delivery_batch", delivery["batch"])),
        "delay": int(job.get("delivery_delay", delivery["delay"])),
        "daily_cap_mb": int(job.get("delivery_daily_cap_mb", delivery["daily_cap_mb"])),
    })
    job["part_mb"] = delivery["part_mb"]
    job["delivery_batch"] = delivery["batch"]
    job["delivery_delay"] = delivery["delay"]
    job["delivery_daily_cap_mb"] = delivery["daily_cap_mb"]
    return job


def source_messages() -> set[int]:
    """Owner messages whose reaction is still pending on an unfinished job."""
    with state.lock:
        return {int(job["source_msg"]) for job in jobs().values() if job.get("source_msg") and job["status"] not in FINAL}


def _person_error(locale: str) -> str:
    """Per-person limit on unfinished jobs; administrators are exempt."""
    address = chat.sender().lower()
    if not address or admin.is_admin(address):
        return ""
    limit = int(state.setting("user_jobs"))
    with _admission_lock, state.lock:
        running = sum(1 for job in jobs().values() if job.get("addr") == address and job["status"] not in FINAL
                      and access.job_allowed(job))
        running += sum(1 for owner, _size in _pending_admissions.values() if owner == address)
    if running >= limit:
        return tr(locale, f"⚠️ Ya tienes {running} descargas en curso (máximo {limit}). Espera a que terminen para que todos tengan su turno.",
                  f"⚠️ You already have {running} downloads in progress (limit {limit}). Wait for them so everyone gets a turn.")
    return ""


def _capacity_error(size: int, locale: str) -> str:
    if delivery_adapter.current() == "link":
        limits = delivery_adapter.capabilities()
        if not limits["link"] or (size and size > limits["max_bytes"]):
            return tr(locale, "Entrega no disponible para ese tamaño.", "Delivery unavailable for that size.")
    with _admission_lock:
        problem = _person_error(locale)
        if problem:
            return problem
        maximum = transfer_limits.maximum(chat.sender(), delivery_adapter.current())
        if size < 0 or (size and size > maximum):
            return tr(locale, f"⚠️ El archivo ({human_size(size)}) supera el máximo de {human_size(maximum)}.",
                      f"⚠️ The file ({human_size(size)}) exceeds the {human_size(maximum)} maximum.")
        with state.lock:
            active = [dict(job) for job in jobs().values() if job["status"] in {"queued", "downloading"} and access.job_allowed(job)]
        # Reserve both the remaining download and a later packing copy. Avoid
        # counting already downloaded bytes twice against the queue ceiling.
        remaining = sum(max(0, int(job.get("size_est") or 0) - int(job.get("progress") or 0)) for job in active)
        packing = sum(max(0, int(job.get("size_est") or 0)) for job in active)
        pending = sum(max(0, amount) for _owner, amount in _pending_admissions.values())
        used = queue_bytes()
        budget = transfer_limits.queue_budget()
        if used + remaining + pending + size > budget or (not size and used + remaining + pending >= budget):
            return tr(locale, "⚠️ La cola está llena. Espera a que termine o usa /cola_limpiar.", "⚠️ The queue is full. Wait or use /queue_clear.")
        if free_disk() - remaining - packing - pending * 2 - size * 2 < config.MIN_FREE_DISK_BYTES:
            return tr(locale, "⚠️ No hay espacio en disco suficiente ahora.", "⚠️ Not enough disk space right now.")
        return ""


def _reserve_admission(size: int, locale: str) -> tuple[str, str]:
    with _admission_lock:
        problem = _capacity_error(size, locale)
        if problem:
            return "", problem
        token = secrets.token_hex(16)
        _pending_admissions[token] = (chat.sender().strip().lower(), size)
        return token, ""


def _release_admission(token: str) -> None:
    with _admission_lock:
        _pending_admissions.pop(token, None)


def _register_job(job: dict[str, Any]) -> dict[str, Any]:
    with state.lock:
        state.check_work_allowed()
        fields = ("addr", "chat", "url", "kind", "quality", "audio_format", "ext", "delivery_method", "book_download")
        for existing in jobs().values():
            if (existing.get("status") not in FINAL and access.job_allowed(existing) and
                    all(existing.get(key, "chat" if key == "delivery_method" else None) == job.get(key, "chat" if key == "delivery_method" else None) for key in fields)):
                return existing
        jobs()[job["id"]] = job
        try:
            state.save()
        except BaseException:
            jobs().pop(job["id"], None)
            raise
    try:
        usage.note(job["addr"], jobs=1)
    except Exception as exc:
        # A saved handoff must not look like a safe-to-repeat failure.
        log.warning("job accounting failed: %s", type(exc).__name__)
    _wake.set()
    return job


def book_filename(title: str, format: str) -> str:
    """Human-readable basename, with byte headroom for .ext.001 on common filesystems."""
    if not isinstance(title, str) or not title.strip() or format not in {"pdf", "epub", "txt"}:
        raise ValueError("invalid_book")
    stem = re.sub(r"[\x00-\x1f\x7f]", " ", title)
    stem = clean_filename(stem, "Libro")
    stem = re.sub(r"\.(?:pdf|epub|txt)$", "", stem, flags=re.I).rstrip(" .") or "Libro"
    # Limit UTF-8 bytes, not characters; no hashes or queue IDs in exported names.
    stem = stem.encode("utf-8")[:160].decode("utf-8", errors="ignore").rstrip(" .") or "Libro"
    if re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", stem.split(".", 1)[0], re.I):
        stem = "Libro " + stem
    return f"{stem}.{format}"


def enqueue_file(chat_id: int, info: files.FileInfo, locale: str, *,
                 book_title: str = "", book_format: str = "") -> tuple[dict[str, Any] | None, str]:
    token, problem = _reserve_admission(info.size, locale)
    if problem:
        return None, problem
    try:
        extra: dict[str, Any] = {}
        filename, ext, mime = info.name, info.ext, info.mime
        if book_title:
            filename = book_filename(book_title, book_format)
            ext, mime = book_format, files.KINDS[book_format][0]
            extra = {"book_download": True, "part_format": "raw", "send_requested": True}
        job = _new_job(chat_id, "file", info.final_url, filename, info.size, name=filename, ext=ext, mime=mime,
                       label=files.describe(ext if book_title else info.kind, locale), resumable=info.resumable,
                       source_url=info.url, locale=locale, **extra)
        job = _register_job(job)
        return job, ""
    finally:
        _release_admission(token)


def enqueue_local(chat_id: int, source: BinaryIO, name: str, size: int, mime: str, locale: str,
                  part_mb: int | None = None) -> tuple[dict[str, Any] | None, str]:
    """Queue an explicit file-kit export without changing or deleting its source.

    A complete copy is committed before the ordinary queue sees this job. If an
    ephemeral runner loses the copy, recovery must pause instead of trying a URL.
    """
    if not chat.sender() or size < 0 or (part_mb is not None and not 1 <= part_mb <= 100):
        return None, tr(locale, "⚠️ Solicitud de envío no válida.", "⚠️ Invalid delivery request.")
    filename = clean_filename(name, "archivo")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    extra: dict[str, Any] = {"name": filename, "ext": ext, "mime": mime or "application/octet-stream", "label": "Archivo" if locale == "es" else "File",
                             "locale": locale, "filekit_local": True, "send_requested": True}
    if part_mb is not None:
        extra["part_mb"] = part_mb
    job = _new_job(chat_id, "file", "", filename, size, **extra)
    token, problem = _reserve_admission(size, locale)
    if problem:
        return None, problem
    root = folder(job)
    created = False
    registered = False
    committed = False
    try:
        root.mkdir(parents=True, exist_ok=False)
        created = True
        work = root / "src"
        work.mkdir()
        target = work / "download.bin"
        digest = hashlib.sha256()
        count = 0
        with target.open("xb") as output:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                state.check_work_allowed()
                count += len(block)
                if count > size:
                    raise ValueError("source_changed")
                if free_disk() - len(block) < config.MIN_FREE_DISK_BYTES:
                    raise ValueError("disk_full")
                digest.update(block)
                output.write(block)
            state.check_work_allowed()
            if count != size:
                raise ValueError("source_changed")
            output.flush()
            os.fsync(output.fileno())
        job.update(source_complete=target.name, source_complete_size=size, source_complete_sha=digest.hexdigest())
        with state.lock:
            state.check_work_allowed()
            jobs()[job["id"]] = job
            registered = True
            state.save()
            committed = True
        try:
            usage.note(job["addr"], jobs=1)
        except Exception as exc:
            # The handoff is already durable: accounting failure must not make
            # the caller believe it is safe to enqueue the same file again.
            log.warning("file kit accounting failed: %s", exc.__class__.__name__)
        _wake.set()
        return job, ""
    except BaseException:
        # Once state.save committed, preserve both the durable job and its bytes;
        # the caller must check the queue rather than assume no handoff occurred.
        if not committed:
            if registered:
                with state.lock:
                    jobs().pop(job["id"], None)
            if created:
                shutil.rmtree(root, ignore_errors=True)
        raise
    finally:
        _release_admission(token)


def enqueue_media(chat_id: int, info: media.MediaInfo, kind: str, quality: int, locale: str, audio_format: str = "", video_format: str = "") -> tuple[dict[str, Any] | None, str]:
    sizes = info.audio_sizes if kind == "audio" else info.video_sizes
    estimate = sizes.get(quality) or (max(sizes.values()) if sizes else 0)
    if kind == "video" and sizes and quality not in sizes:
        fitting = [height for height in sizes if height <= quality]
        estimate = sizes[max(fitting)] if fitting else min(sizes.values())
    fmt = (audio_format or state.setting("audio_format")) if kind == "audio" else (video_format or "mp4")
    if ((kind == "audio" and fmt not in {"mp3", "m4a", "opus"}) or
            (kind == "video" and fmt not in {"mp4", "mkv", "webm"})):
        return None, tr(locale, "⚠️ Formato de salida no válido.", "⚠️ Invalid output format.")
    token, problem = _reserve_admission(estimate, locale)
    if problem:
        return None, problem
    try:
        job = _new_job(chat_id, kind, info.webpage or info.url, info.title, estimate, quality=quality, audio_format=fmt,
                       ext=fmt, label=(tr(locale, "Audio", "Audio") if kind == "audio" else "Video"), duration=info.duration, locale=locale)
        job = _register_job(job)
        return job, ""
    finally:
        _release_admission(token)


def parts_for(size: int, part_mb: int) -> int:
    part = part_mb * MIB
    if not size:
        return 0
    # Archive volumes add a small header, so an exact multiple spills into one more part.
    return 1 if size <= part else -(-(size + 4096) // part)


# ---------------------------------------------------------------------------
# Live status: the job confirmation message is edited with progress and removed at the end.
# ---------------------------------------------------------------------------
def attach_notice(job: dict[str, Any], msg_id: int, head: str) -> None:
    if msg_id and progress.enabled():
        update(job, status_msg=msg_id, status_head=head)


def _verified_target(job: dict[str, Any]) -> bool:
    """Revalidate a persisted job's target before any outbound delivery."""
    if not access.job_allowed(job):
        return False
    if not (config.BOT_VERIFIED_CONTACTS_ONLY or config.EMAIL_KEY_RECOVERY or config.INVITE_AUTO_ACCESS):
        return True
    try:
        address = str(job.get("addr") or "").strip().lower()
        return bool(address and admin.is_allowed(address) and chat.ready() and
                    identity_guard.authorized_chat(chat.rpc(), chat.account(), int(job["chat"]), address))
    except Exception:
        return False


def _finish_job(job: dict[str, Any], outcome: str) -> None:
    if _verified_target(job):
        progress.finish_job(job.get("source_msg", 0), outcome)
        _discard_completed_download(job)


def _discard_completed_download(job: dict[str, Any]) -> None:
    if (job.get("preserve_handover_metadata") or config.RETAIN_DOWNLOADED_MEDIA
            or job.get("status") != "done" or job.get("inflight") or job.get("media_discarded")
            or not re.fullmatch(r"[0-9a-z]+", str(job.get("id", "")))):
        return
    # Mark first: the janitor must not rescan every chat for this job on
    # every pass until its TTL expires.
    job["media_discarded"] = True
    base = folder(job)
    if not base.is_symlink() and base.resolve().parent == config.JOB_ROOT.resolve():
        shutil.rmtree(base, ignore_errors=True)
    if job.get("kind") in {"video", "audio"}:
        # Packed video/audio parts may have only a .7z.001 or opaque blob name.
        # The authenticated completed job, not a guessed extension, proves origin.
        chat.discard_delivered_media(job.get("messages") or [], include_archives=True)
    else:
        chat.discard_delivered_media(job.get("messages") or [])


def _status(job: dict[str, Any], line: str, timer: bool = True) -> None:
    if (not _verified_target(job) or not progress.enabled()
            or not chat.ready() or job.get("origin") == "app"):
        return
    head = job.get("status_head") or f"📥 #{job['id']} {(job.get('name') or job['title'])[:100]}"
    locale = job.get("locale", "es")
    body = f"{head}\n{line}\n{names.cmd(locale, 'cancel', job['id'])} · {names.cmd(locale, 'queue')}"
    notice = _notices.get(job["id"])
    if (notice is None or notice.closed) and not job.get("status_msg") and time.time() - float(job.get("created") or 0) < 10:
        return  # the confirmation message is about to be attached
    if notice is None or notice.closed:
        notice = progress.Notice(int(job["chat"]), job.get("locale", "es"), body, delay=0, msg_id=int(job.get("status_msg") or 0),
                                 on_shown=lambda msg_id: update(job, status_msg=msg_id), since=float(job.get("created") or 0),
                                 interrupted=lambda: not _verified_target(job))
        _notices[job["id"]] = notice
    notice.set(body, timer)


def _status_done(job: dict[str, Any]) -> None:
    notice = _notices.pop(job["id"], None)
    if notice is not None:
        notice.close()
    elif job.get("status_msg") and _verified_target(job):
        chat.delete_for_all([int(job["status_msg"])])
    if job.get("status_msg") and _verified_target(job):
        update(job, status_msg=0)


def _rate_line(job: dict[str, Any], done: int, total: int, sample: dict[str, float]) -> str:
    locale = job.get("locale", "es")
    now = time.monotonic()
    if not sample:
        sample.update(t=now, b=float(done), speed=0.0)
    elif now - sample["t"] >= 3:
        current = (done - sample["b"]) / (now - sample["t"])
        sample["speed"] = current if not sample["speed"] else sample["speed"] * 0.5 + current * 0.5
        sample.update(t=now, b=float(done))
    speed = f" · {human_size(int(sample['speed']))}/s" if sample["speed"] > 0 else ""
    if total:
        percent = min(100, int(done * 100 / total))
        left = ""
        if sample["speed"] > 0 and total > done:
            left = " · ~" + progress.elapsed_text((total - done) / sample["speed"])
        return tr(locale, "⬇️ Descargando", "⬇️ Downloading") + f" {percent}% · {human_size(done) if done else '0 B'}/{human_size(total)}{speed}{left}"
    return tr(locale, "⬇️ Descargando", "⬇️ Downloading") + f" {human_size(done) if done else '0 B'}{speed}"


# ---------------------------------------------------------------------------
# Preparation.
# ---------------------------------------------------------------------------
def _checkpoint(stop: Callable[[], bool] | None) -> None:
    if stop and stop():
        raise InterruptedError()


def _ensure_space(additional: int = 0) -> None:
    if free_disk() - max(0, additional) < config.MIN_FREE_DISK_BYTES:
        raise ValueError("disk_full")


def _sha256(path: Path, stop: Callable[[], bool] | None = None) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            _checkpoint(stop)
            digest.update(block)
    _checkpoint(stop)
    return digest.hexdigest()


def _run_interruptible(command: list[str], timeout: int, stop: Callable[[], bool] | None = None,
                       cwd: str | None = None) -> subprocess.CompletedProcess:
    """Stop only this job's packer when the switch is activated; never purge other jobs."""
    if stop is None:
        return subprocess.run(command, cwd=cwd, capture_output=True, timeout=timeout)
    _checkpoint(stop)
    _ensure_space()
    process = subprocess.Popen(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    deadline = time.monotonic() + timeout
    try:
        while True:
            _checkpoint(stop)
            _ensure_space()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout)
            try:
                out, err = process.communicate(timeout=min(0.5, remaining))
                _checkpoint(stop)
                return subprocess.CompletedProcess(command, process.returncode, out, err)
            except subprocess.TimeoutExpired:
                continue
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()


SEGMENT_FORMATS = {"mp4": "mp4", "m4a": "mp4", "webm": "webm", "mp3": "mp3", "opus": "ogg", "ogg": "ogg"}


def short_stem(name: str, limit: int = 40) -> str:
    """Short, export-friendly file stem: no brackets, no long titles."""
    stem = name.rsplit(".", 1)[0] if "." in name else name
    stem = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", stem)
    stem = re.sub(r"[_\s]+", " ", clean_filename(stem, "file")).strip(" -_")
    return stem[:limit].rstrip(" -_.") or "file"


def _probe_duration(path: Path) -> float:
    if not shutil.which("ffprobe"):
        return 0.0
    try:
        result = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                capture_output=True, text=True, timeout=60)
        return float(result.stdout.strip() or 0)
    except (subprocess.SubprocessError, ValueError):
        return 0.0


def _segments(named: Path, out: Path, job: dict[str, Any], part_bytes: int,
              stop: Callable[[], bool] | None = None) -> list[Path]:
    """Cut media into independently playable pieces under the part size (stream copy, no re-encode)."""
    ext = named.suffix.lstrip(".").lower()
    muxer = SEGMENT_FORMATS.get(ext)
    if not muxer or not shutil.which("ffmpeg"):
        return []
    _checkpoint(stop)
    duration = float(job.get("duration") or 0) or _probe_duration(named)
    _checkpoint(stop)
    if not duration:
        return []
    size = named.stat().st_size
    seconds = max(10.0, duration * part_bytes * 0.9 / size)
    for _attempt in range(4):
        _checkpoint(stop)
        for item in out.glob("seg*"):
            item.unlink()
        command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(named), "-map", "0", "-c", "copy",
                   "-f", "segment", "-segment_time", f"{seconds:.2f}", "-reset_timestamps", "1", "-segment_format", muxer]
        if muxer == "mp4":
            command += ["-segment_format_options", "movflags=+faststart"]
        result = _run_interruptible(command + [str(out / f"seg%03d.{ext}")], timeout=1800, stop=stop)
        pieces = sorted(out.glob(f"seg*.{ext}"))
        if result.returncode != 0 or not pieces:
            return []
        biggest = max(piece.stat().st_size for piece in pieces)
        if biggest <= part_bytes:
            stem = short_stem(job["name"])
            final = []
            for index, piece in enumerate(pieces, 1):
                _checkpoint(stop)
                target = out / f"{stem} ({index}-{len(pieces)}).{ext}"
                if not _tag_segment(piece, target, muxer, _marker(job["id"], index, len(pieces), f"{stem}.{ext}"),
                                    f"{stem} ({index}-{len(pieces)})", stop):
                    piece.replace(target)
                piece.unlink(missing_ok=True)
                final.append(target)
            # Metadata tagging can grow a segment beyond the checked input size.
            # Fall back to exact raw pieces rather than hand RPC an oversized file.
            if any(path.stat().st_size > part_bytes for path in final):
                for path in final:
                    path.unlink(missing_ok=True)
                return []
            return final
        seconds *= part_bytes / biggest * 0.9
    for item in out.glob("seg*"):
        item.unlink()
    return []


def _marker(job_id: Any, index: int, total: int, name: str) -> str:
    """Part number plus the original file name, so renamed copies can still be ordered and named."""
    return f"michiflin:{job_id}:{index}/{total}:{quote(name, safe='')[:150]}"


def _tag_segment(piece: Path, target: Path, muxer: str, marker: str, title: str,
                 stop: Callable[[], bool] | None = None) -> bool:
    """Embed the part number in the file itself: the join tool reads it back even after a phone renames the file."""
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(piece), "-map", "0", "-c", "copy",
               "-metadata", f"comment={marker}", "-metadata", f"title={title}"]
    if muxer == "mp4":
        command += ["-movflags", "+faststart"]
    if muxer == "mp3":
        command += ["-id3v2_version", "3"]
    try:
        result = _run_interruptible(command + ["-f", muxer, str(target)], timeout=600, stop=stop)
    except subprocess.SubprocessError:
        result = None
    if result is None or result.returncode != 0 or not target.exists() or target.stat().st_size < piece.stat().st_size * 0.9:
        target.unlink(missing_ok=True)
        return False
    return True


def _copy_source(source: Path, target: Path, stop: Callable[[], bool] | None) -> None:
    """Copy without moving the original, checking maintenance between blocks."""
    with source.open("rb") as incoming, target.open("wb") as outgoing:
        while True:
            _checkpoint(stop)
            block = incoming.read(1024 * 1024)
            if not block:
                break
            _ensure_space(len(block))
            outgoing.write(block)
    _checkpoint(stop)


def _split(source: Path, job: dict[str, Any], stop: Callable[[], bool] | None = None) -> list[Path]:
    """Return the parts to send: playable segments for media, raw pieces or volumes for files."""
    _checkpoint(stop)
    part_bytes = int(job["part_mb"]) * MIB
    out = folder(job) / "parts"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    named = folder(job) / "named" / job["name"]
    named.parent.mkdir(parents=True, exist_ok=True)
    named.unlink(missing_ok=True)
    # Keep the completed source until *all* parts and their hashes are committed.
    # A hard link avoids doubling large files on the normal same-filesystem path.
    try:
        os.link(source, named)
    except OSError:
        _copy_source(source, named, stop)
    _checkpoint(stop)
    if named.stat().st_size <= part_bytes:
        final = out / job["name"]
        named.replace(final)
        return [final]
    # A kit export is an exact copy, not a request to remux it as media.
    # Ordinary video/audio downloads retain their existing playable segments.
    if not job.get("filekit_local") and not job.get("book_download") and (job["kind"] in {"video", "audio"} or named.suffix.lstrip(".").lower() in SEGMENT_FORMATS):
        pieces = _segments(named, out, job, part_bytes, stop)
        if pieces:
            job["part_format"] = "segments"
            named.unlink(missing_ok=True)
            return pieces
        job["part_format"] = "raw"
    stem = job["name"].rsplit(".", 1)[0] if job.get("book_download") else short_stem(job["name"])
    ext = job["name"].rsplit(".", 1)[-1][:8] if "." in job["name"] else "bin"
    method = job["part_format"]
    seven = shutil.which("7z") or shutil.which("7zz")
    if method in {"7z", "zip"} and seven:
        short = named.with_name(f"{stem}.{ext}")
        named.replace(short)
        archive = out / f"{stem}.{method}"
        command = [seven, "a", f"-t{method}", "-mx0", f"-v{job['part_mb']}m", "-bd", "-y"]
        if method == "7z":
            command += ["-mtm=off", "-mtc=off", "-mta=off"]
        command += [str(archive), short.name]
        result = _run_interruptible(command, cwd=str(short.parent), timeout=3600, stop=stop)
        if result.returncode == 0:
            short.unlink(missing_ok=True)
            prefix = f"{stem}.{method}."
            return sorted(path for path in out.iterdir() if path.name.startswith(prefix))
        short.replace(named)
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
    job["part_format"] = "raw"
    parts: list[Path] = []
    with named.open("rb") as handle:
        index = 1
        while True:
            _checkpoint(stop)
            block = handle.read(part_bytes)
            if not block:
                break
            _ensure_space(len(block))
            target = out / f"{stem}.{ext}.{index:03d}"
            target.write_bytes(block)
            parts.append(target)
            index += 1
    named.unlink(missing_ok=True)
    return parts


def _retained_progress(job: dict[str, Any], work: Path) -> int:
    if work.is_symlink():
        return 0
    name = str(job.get("source_complete") or "")
    source = work / name if name and Path(name).name == name else None
    marked_size = job.get("source_complete_size")
    if source and not source.is_symlink() and source.is_file() and source.stat().st_size == int(marked_size if marked_size is not None else -1):
        return source.stat().st_size
    partial = work / "download.bin"
    if job["kind"] == "file" and job.get("resumable") and not partial.is_symlink() and partial.is_file():
        return partial.stat().st_size
    if job["kind"] in {"audio", "video"}:
        sizes = []
        for attempt in work.glob(".resume-*"):
            if not attempt.is_symlink() and attempt.is_dir():
                sizes.append(sum(path.stat().st_size for path in attempt.glob("media.*")
                                 if not path.is_symlink() and path.is_file() and not path.name.endswith((".ytdl", ".temp"))))
        return max(sizes, default=0)
    return 0


def _account_link_delivery(job: dict[str, Any], size: int, digest: str) -> None:
    """Link delivery counts toward the soft quota and usage, exactly once."""
    if job.get("accounted_link") == digest:
        return
    job["accounted_link"] = digest
    address = str(job.get("addr") or "")
    state.record_sent(size, address)
    usage.note(address, bytes=size)


def _prepare_link(job: dict[str, Any], source: Path, size: int, digest: str, interrupted: Callable[[], bool]) -> None:
    """External output is never split, mailed or retried after uncertain handoff."""
    _checkpoint(interrupted)
    phase = job.get("delivery_phase")
    if phase == "complete" and job.get("result_link") and job.get("sha") == digest:
        _account_link_delivery(job, size, digest)
        update(job, status="done", done_at=time.time(), hold=False, todo=[])
        _status_done(job)
        return
    if phase in {"started", "uncertain", "complete"}:
        update(job, status="queued", hold=True, error="delivery_review")
        return
    limits = delivery_adapter.capabilities()
    if not limits["link"] or size > limits["max_bytes"]:
        update(job, status="queued", hold=True, error="delivery_unavailable")
        return

    def progress(phase: str, done: int, total: int) -> None:
        _checkpoint(interrupted)
        job["delivery_progress"] = max(0, min(int(done), size))
        job["delivery_stage"] = "verifying" if phase == "verifying" else "uploading"
        locale = job.get("locale", "es")
        label = tr(locale, "Verificando", "Verifying") if phase == "verifying" else tr(locale, "Transfiriendo", "Transferring")
        _status(job, label + " · " + human_size(job["delivery_progress"]))

    # Persist intent BEFORE contacting the adapter. A crash cannot cause replay.
    update(job, delivery_phase="started", delivery_stage="connecting", delivery_progress=0,
           status="packing", size=size, sha=digest, todo=[], parts=0)
    try:
        fd = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != size:
                raise delivery_adapter.DeliveryError("delivery_source_changed")
            result = delivery_adapter.transfer(handle, size=size, sha256=digest, cancelled=interrupted, progress=progress, filename=str(job.get("name") or source.name))
        _checkpoint(interrupted)
        with state.lock:
            _checkpoint(interrupted)
            _account_link_delivery(job, size, digest)
            update(job, result_link=result["url"], delivery_phase="complete", delivery_progress=size,
                   status="done", done_at=time.time(), hold=False, error="", todo=[], parts=0)
        _status(job, tr(job.get("locale", "es"), "Enlace listo", "Link ready"), timer=False)
        _status_done(job)  # close notice/reaction; the source is retained
    except delivery_adapter.RejectedDelivery as exc:
        # A definite rejection is not an ambiguous handoff: no PUT succeeded,
        # so a bounded automatic retry is safe for capacity (507) only.
        if job.get("status") != "cancelled":
            attempts = int(job.get("delivery_capacity_attempts") or 0)
            delays = (600, 1800, 3600)
            if str(exc) == "delivery_capacity" and attempts < len(delays):
                update(job, delivery_phase="rejected", delivery_stage="rejected", delivery_progress=0,
                       result_link="", status="queued", hold=False, error=str(exc),
                       delivery_capacity_attempts=attempts + 1,
                       not_before=time.time() + delays[attempts])
                _status(job, _error_text(str(exc), job.get("locale", "es")), timer=False)
            else:
                update(job, delivery_phase="rejected", delivery_stage="rejected", delivery_progress=0,
                       result_link="", status="queued", hold=True, error=str(exc))
                _status(job, _error_text(str(exc), job.get("locale", "es")), timer=False)
    except Exception:
        # Never log provider errors or URLs, and never silently fall back to mail.
        if job.get("status") == "cancelled":
            update(job, delivery_phase="uncertain", error="delivery_review")
        else:
            code = "delivery_verification" if job.get("delivery_stage") == "verifying" else "delivery_review"
            update(job, delivery_phase="uncertain", status="queued", hold=True, error=code)


def _prepare(job: dict[str, Any], generation: int | None = None) -> None:
    if job.get("delivery_method") == "link" and job.get("delivery_phase") == "rejected" and job.get("hold"):
        return  # only an explicit resume may re-admit a definite rejection
    stop = _stop_flags.setdefault(job["id"], threading.Event())
    owner = usage.job_owner(job)
    admitted = state.work_generation(owner) if generation is None else generation
    interrupted = lambda: stop.is_set() or not access.job_allowed(job) or state.work_interrupted(owner, admitted)
    _checkpoint(interrupted)
    maximum = transfer_limits.maximum(str(job.get("addr") or ""), job.get("delivery_method", "chat"))
    if job.get("delivery_method", "chat") != "chat":
        limits = delivery_adapter.capabilities()
        if job.get("delivery_method") != "link" or not limits["link"]:
            update(job, status="queued", hold=True, error="delivery_unavailable")
            return
        maximum = min(maximum, limits["max_bytes"])
    # Files may have disappeared after startup (for example on an ephemeral
    # runner). Protect any surviving packing artifacts before clearing them.
    try:
        preserved = _recover_packing_source(job)
    except (OSError, TypeError, ValueError):
        preserved = False
    if not preserved:
        update(job, status="queued", hold=True, error="source_preservation")
        return
    work = folder(job) / "src"
    work.mkdir(parents=True, exist_ok=True)
    # _split clears reproducible packing artifacts only after the completed
    # source has been read and checked; a failed re-download keeps old bytes.
    name = str(job.get("source_complete") or "")
    candidate = work / name if name and Path(name).name == name else None
    marked_size = job.get("source_complete_size")
    if candidate and (candidate.is_symlink() or not candidate.is_file() or candidate.stat().st_size != int(marked_size if marked_size is not None else -1)):
        candidate = None
    retained = _retained_progress(job, work)
    values: dict[str, Any] = {"status": "downloading", "progress": retained, "error": ""}
    if int(job.get("progress") or 0) > retained:
        values["recovery_note"] = "progress_lost"
    update(job, **values)
    sample: dict[str, float] = {}
    _status(job, tr(job.get("locale", "es"), "⬇️ Iniciando descarga…", "⬇️ Starting download…"))

    def progress(done: int, total: int = 0) -> None:
        job["progress"] = done
        if total and not job.get("size_est"):
            job["size_est"] = total
        _status(job, _rate_line(job, done, total or int(job.get("size_est") or 0), sample))

    def integrity(note: str) -> None:
        if note == "range_unverified" and not job.get("range_unverified"):
            update(job, range_unverified=True)

    if job["kind"] == "file":
        # Revalidate before downloading (and before delivering a retained
        # copy): a persisted or legacy job must not fetch or hand over an
        # Archive loan/restricted file that enqueue-time checks never saw
        # or that stopped being public while it waited. Non-Archive and
        # local filekit jobs are unaffected.
        checked: dict = {}
        guard = lambda target: book_library.guard_download_url(target, checked)
        if not job.get("filekit_local") and job.get("url"):
            guarded = guard(str(job["url"]))
            if guarded != job["url"]:
                update(job, url=guarded)
        source = candidate or (work / "download.bin")
        if source.is_symlink() or (source.exists() and not source.is_file()):
            update(job, status="queued", hold=True, error="source_preservation")
            return
        if candidate is None:
            if job.get("filekit_local"):
                # There is no network source to recover on a new runner.
                update(job, status="queued", hold=True, error="source_preservation", recovery_note="progress_lost")
                return
            if not retained and job.get("range_unverified"):
                update(job, range_unverified=False)
            with media.bounded_download(maximum):
                files.download(job["url"], source, int(job.get("size_est") or 0), bool(job.get("resumable")), progress,
                               interrupted, maximum, integrity, config.MIN_FREE_DISK_BYTES, url_guard=guard)
            # Only a completed download gets this marker; partial range downloads
            # continue to use the existing resumable path instead.
            update(job, source_complete=source.name, source_complete_size=source.stat().st_size, source_complete_sha="")
        _checkpoint(interrupted)
        if not job.get("filekit_local"):
            with source.open("rb") as handle:
                head = handle.read(65536)
            hint = job["ext"] if job.get("ext") else ""
            kind = files.sniff(head, hint)
            if kind not in {"bin", "txt", "html"} and kind != hint and hint not in {"tar.gz", "xls", "ppt", "msi", "apks", "xapk"}:
                stem = job["name"].rsplit(".", 1)[0] if "." in job["name"] else job["name"]
                update(job, ext=kind, name=clean_filename(f"{stem}.{kind}"), mime=files.KINDS[kind][0], label=files.describe(kind, job.get("locale", "es")))
    else:
        source = candidate
        if source is None:
            with media.bounded_download(maximum):
                source = media.download(job["url"], work, job["kind"], int(job["quality"]), job.get("audio_format", "m4a"),
                                        lambda done, total: progress(done, total), interrupted)
            if source.parent != work:
                raise ValueError("media_error")
            update(job, source_complete=source.name, source_complete_size=source.stat().st_size, source_complete_sha="")
        _checkpoint(interrupted)
        ext = source.suffix.lstrip(".").lower() or job["ext"]
        mime = files.KINDS.get(ext, files.KINDS["bin"])[0]
        quality = f"{job['quality']}p" if job["kind"] == "video" else f"{job['quality']}k"
        update(job, ext=ext, mime=mime, name=clean_filename(f"{job['title'][:90]} [{quality}].{ext}", "media"))
    size = source.stat().st_size
    if size > maximum:
        raise ValueError("too_large")
    digest = _sha256(source, interrupted)
    recorded_source_sha = str(job.get("source_complete_sha") or "")
    if recorded_source_sha and recorded_source_sha != digest:
        # A same-sized local copy can still be corrupt. Keep it and every old
        # artifact for review rather than replacing either copy.
        update(job, status="queued", hold=True, error="source_preservation")
        return
    if job.get("delivery_method", "chat") != "chat":
        if job.get("delivery_method") != "link":
            update(job, status="queued", hold=True, error="delivery_method")
            return
        _prepare_link(job, source, size, digest, lambda: interrupted() or bool(job.get("hold")))
        return
    # Re-evaluate current provider ceilings for persisted work before splitting;
    # an old preference or restored queue must not preserve an unsafe part size.
    safe_delivery = mail_profiles.effective_settings(str(job.get("addr") or ""), {
        "part_mb": int(job["part_mb"]),
        "batch": int(job.get("delivery_batch", state.setting("batch"))),
        "delay": int(job.get("delivery_delay", state.setting("delay"))),
        "daily_cap_mb": int(job.get("delivery_daily_cap_mb", state.setting("daily_cap_mb"))),
    })
    if int(job.get("sent") or 0) and safe_delivery["part_mb"] < int(job["part_mb"]):
        update(job, status="queued", hold=True, error="mailbox_limit_changed")
        return  # never repartition a partially delivered series into duplicates
    update(job, part_mb=safe_delivery["part_mb"], delivery_batch=safe_delivery["batch"],
           delivery_delay=safe_delivery["delay"], delivery_daily_cap_mb=safe_delivery["daily_cap_mb"])
    previous = job.get("sha")
    sent_before = int(job.get("sent") or 0)
    update(job, status="packing", size=size, progress=size, source_complete_sha=digest)
    if size > int(job["part_mb"]) * MIB:
        _status(job, tr(job.get("locale", "es"), f"🗜️ Empaquetando {human_size(size)} en partes…", f"🗜️ Packing {human_size(size)} into parts…"))
    parts = _split(source, job, interrupted)
    _checkpoint(interrupted)
    if not parts:
        raise ValueError("pack_error")
    todo = job.get("todo") or []
    note = ""
    if previous and previous != digest and sent_before:
        todo = list(range(len(parts)))
        note = "changed"
        update(job, sent=0, messages=[])
    elif not todo or not previous:
        todo = [index for index in range(len(parts)) if index >= sent_before] if previous == digest else list(range(len(parts)))
    todo = [index for index in todo if index < len(parts)]
    if not todo and previous == digest and sent_before >= len(parts):
        # A restart may have occurred after the last delivered part was recorded.
        # Do not turn an empty todo list back into a full resend.
        update(job, status="done", done_at=time.time(), todo=[], sha=digest, parts=len(parts),
               part_files=[str(path) for path in parts], source_complete="", source_complete_size=0, source_complete_sha="")
        _status_done(job)
        _finish_job(job, "done")
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(folder(job) / "named", ignore_errors=True)
        return
    if not todo:
        todo = list(range(len(parts)))
    next_status = "sending" if state.setting("auto_send") or job.get("send_requested") else "ready"
    part_sha = [_sha256(path, interrupted) for path in parts] if len(parts) > 1 else []
    _checkpoint(interrupted)
    update(job, sha=digest, parts=len(parts), part_files=[str(path) for path in parts], todo=todo, status=next_status, restart_note=note,
           part_sha=part_sha, source_complete=source.name, source_complete_size=size, source_complete_sha=digest,
           part_sizes=[path.stat().st_size for path in parts] if len(parts) > 1 else [])
    # Keep the verified original until confirmed completion. A size rejection
    # must repack locally, not fetch a mutable/challenge-protected source again.
    shutil.rmtree(folder(job) / "named", ignore_errors=True)
    if note:
        _notify(job, tr(job.get("locale", "es"), f"♻️ #{job['id']}: la fuente cambió tras el reinicio; se reenvía desde la parte 1.",
                        f"♻️ #{job['id']}: the source changed after restart; resending from part 1."))
    if next_status == "ready":
        _status(job, tr(job.get("locale", "es"), f"📦 Listo: {len(parts)} parte(s) · /enviar_{job['id']}", f"📦 Ready: {len(parts)} part(s) · /send_{job['id']}"), timer=False)
    if next_status == "ready" and state.setting("notify") == "normal":
        _notify(job, tr(job.get("locale", "es"), f"📦 #{job['id']} listo: {len(parts)} partes. /enviar_{job['id']}", f"📦 #{job['id']} ready: {len(parts)} parts. /send_{job['id']}"))


def _blocked(job: dict[str, Any]) -> bool:
    """Globally paused queue, access and maintenance controls, or downloads of one person paused by an administrator."""
    owner = usage.job_owner(job)
    return (not access.job_allowed(job) or state.maintenance_active() or bool(state.flag("queue_paused"))
            or owner in (state.flag("limited") or []))


def _try_claim(job: dict[str, Any], kind: str) -> int | None:
    """Exclusive per-job worker claim; None when another worker owns the job.

    Selection alone is not enough: cancel+retry can requeue a job while its
    first preparer is still running, and a second preparer must not prepare
    the same job concurrently. The claim is released by the owning loop.
    """
    global _claim_seq
    with _claim:
        key = str(job["id"])
        if key in _job_claims:
            return None
        _claim_seq += 1
        _job_claims[key] = (kind, _claim_seq)
        return _claim_seq


def _release_claim(job: dict[str, Any], token: int | None) -> None:
    if token is None:
        return
    with _claim:
        current = _job_claims.get(str(job["id"]))
        if current is not None and current[1] == token:
            _job_claims.pop(str(job["id"]), None)


def _wait_seconds(job: dict[str, Any], now: float) -> float:
    try:
        since = float(job.get("wait_since") or job.get("created") or now)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, now - since)


def _age_rank(job: dict[str, Any], now: float) -> tuple[int, float]:
    wait = _wait_seconds(job, now)
    return (0, -wait) if wait >= AGING_SECONDS else (1, 0.0)


def _dead_letter(job: dict[str, Any], code: str, notice: str) -> bool:
    """Park a job that cannot progress, visibly, instead of retrying forever.

    Held + error-coded (existing owner operations keep working: resume
    clears the dead letter, cancel discards it), logged for the operator,
    and notified to the owner when the target is verified. Returns False
    when the same dead letter was already recorded, so notices never spam.
    """
    if job.get("dead_letter_at") and job.get("error") == code and job.get("hold"):
        return False
    log.warning("job %s dead-lettered: %s", job.get("id"), code)
    update(job, hold=True, error=code, dead_letter_at=time.time())
    _status(job, notice, timer=False)
    _notify(job, notice)
    return True


def _clear_dead_letter(job: dict[str, Any]) -> dict[str, Any]:
    """Field resets for an explicit owner resume/retry/resend."""
    values: dict[str, Any] = {"dead_letter_at": 0, "send_zero_attempts": 0,
                              "unverified_attempts": 0, "sender_errors": 0}
    if job.get("error") in DEAD_LETTER_CODES:
        values["error"] = ""
    return values


def _next_queued() -> dict[str, Any] | None:
    """Take turns by person without starving someone who previously used more."""
    global _prepare_seq
    with _claim, state.lock:
        busy: dict[str, int] = {}
        for job in jobs().values():
            if job["status"] in {"downloading", "packing"} and access.job_allowed(job):
                owner = usage.job_owner(job)
                busy[owner] = busy.get(owner, 0) + 1
        pending = [job for job in jobs().values() if job["status"] == "queued" and not job.get("hold")
                   and float(job.get("not_before") or 0) <= time.time() and not _blocked(job)]
        if not pending:
            _prepare_turns.clear()
            return None
        owners = {usage.job_owner(item) for item in pending} | set(busy)
        for owner in list(_prepare_turns):
            if owner not in owners:
                _prepare_turns.pop(owner, None)
        for owner in owners:
            _prepare_turns.setdefault(owner, _prepare_seq)
        now = time.time()
        def prepare_key(item: dict[str, Any]) -> tuple:
            over, busy_count, sent, number = usage.priority(item, busy)
            return (*_age_rank(item, now), over, _prepare_turns[usage.job_owner(item)], busy_count, sent, number)
        job = min(pending, key=prepare_key)
        _prepare_seq += 1
        _prepare_turns[usage.job_owner(job)] = _prepare_seq
        _claim_generations[str(job["id"])] = state.work_generation(usage.job_owner(job))
        job["status"] = "downloading"
        return job


def _preparer() -> None:
    while True:
        try:
            _prepare_loop()
        except Exception as exc:
            # A corrupt persisted job or a failing save/notify must not kill
            # a preparer thread for the rest of the session.
            log.warning("preparer loop error: %s", type(exc).__name__)
            time.sleep(5)


def _prepare_loop() -> None:
    while True:
        _wake.wait(5)
        _wake.clear()
        while True:
            job = _next_queued()
            if job is None:
                break
            owner = usage.job_owner(job)
            with _claim:
                generation = _claim_generations.pop(str(job["id"]), state.work_generation(owner))
            token = _try_claim(job, "prepare")
            if token is None:
                # Cancel+retry requeued this job while its first preparer is
                # still running; never prepare the same job twice at once.
                with state.lock:
                    if job.get("status") == "downloading":
                        job["status"] = "queued"
                log.warning("job %s already claimed; preparation deferred", job["id"])
                break
            try:
                with state.person(job.get("addr", "")):
                    _prepare(job, generation)
            except InterruptedError:
                _interrupted_preparation(job)
            except Exception as exc:
                if state.work_interrupted(owner, generation) or job.get("status") == "cancelled":
                    _interrupted_preparation(job)
                    continue
                text = str(exc)
                known = {"too_large", "disk_full", "network", "source_preservation", "source_changed", "range_invalid", "bot_check", "private", "unavailable", "geo", "media_error", "pack_error", "vault", "isolation_unavailable", "proxy_unavailable", "proxy_invalid", "http_forbidden", "rate_limited", "format_unavailable", "ffmpeg_missing", "javascript_missing", "source_restricted", "source_unavailable", "source_rate_limited"}
                code = text if text in known or re.fullmatch(r"http_\d{3}", text) else exc.__class__.__name__
                # Provider exceptions can include signed URLs or credentials.
                log.warning("job %s failed: %s", job["id"], code)
                update(job, status="failed", error=code)
                # Keep reusable sources and partials for an explicit retry; normal
                # expiry or a user-requested cleanup still controls storage.
                _status_done(job)
                _finish_job(job, "failed")
                _notify(job, tr(job.get("locale", "es"), f"❌ #{job['id']} {job['title'][:60]}: {_error_text(code, 'es')}",
                                f"❌ #{job['id']} {job['title'][:60]}: {_error_text(code, 'en')}") + "\n" + names.cmd(job.get("locale", "es"), "retry", job["id"]))
            finally:
                _release_claim(job, token)
            _wake.set()


def _interrupted_preparation(job: dict[str, Any]) -> None:
    if job.get("status") == "cancelled":
        shutil.rmtree(folder(job), ignore_errors=True)
        _status_done(job)
        return
    # Preserve source *and* packing artifacts during the pause. The next
    # successful preparation clears reproducible artifacts only after it has
    # verified a complete source; otherwise they may be the last surviving copy.
    previous = int(job.get("progress") or 0)
    try:
        retained = _retained_progress(job, folder(job) / "src")
        values: dict[str, Any] = {"status": "queued", "progress": retained, "error": ""}
    except (OSError, TypeError, ValueError):
        retained = 0
        values = {"status": "queued", "progress": 0, "hold": True, "error": "source_preservation"}
    if previous > retained:
        values["recovery_note"] = "progress_lost"
    update(job, **values)
    _status(job, tr(job.get("locale", "es"), "⏸️ Trabajo pausado; continuará al terminar la pausa.",
                    "⏸️ Job paused; it will continue when the pause ends."), timer=False)
    _wake.set()


def _error_text(code: str, locale: str) -> str:
    if code == "delivery_capacity":
        return tr(locale, "El almacén de enlaces está lleno (507): no se subió nada y tu archivo se conservó. Reintentaré solo unas veces; si sigue lleno, reanúdalo desde Descargas o pídelo por el chat con /seguir_ID chat y te lo envío en partes.",
                  "The link storage is full (507): nothing was uploaded and your file was retained. I will retry a few times on my own; if it stays full, resume it from Downloads or ask for it in chat with /resume_ID chat and I will send it in parts.")
    if code == "delivery_preflight":
        return tr(locale, "No se pudo preparar la conexión con el servicio. La subida no comenzó y el archivo se conservó. Puedes reanudarlo manualmente.",
                  "The service connection could not be prepared. The upload did not start and the file was retained. You can resume manually.")
    if code == "delivery_denied":
        return tr(locale, "El servicio rechazó la autorización de subida. El archivo se conservó. Puedes reanudarlo manualmente para solicitar una autorización nueva.",
                  "The service rejected upload authorization. The file was retained. You can resume manually to request fresh authorization.")
    if code == "delivery_verification":
        return tr(locale, "No se pudo verificar el archivo subido. Se conservó el original; no se repetirá la subida automáticamente.",
                  "The uploaded file could not be verified. The original was retained; the upload will not be repeated automatically.")
    if code == "delivery_review":
        return tr(locale, "No se confirmó la subida o su verificación. Se conservó el archivo; requiere revisión antes de repetirla.",
                  "The upload or its verification was not confirmed. The file was retained; review is needed before uploading again.")
    if code.startswith("delivery_"):
        return tr(locale, "Entrega no disponible; se conservó el archivo.", "Delivery unavailable; the file was retained.")
    if code in {"bot_check", "private", "unavailable", "geo", "media_error", "too_large", "disk_full", "vault", "isolation_unavailable", "proxy_unavailable", "proxy_invalid", "http_forbidden", "rate_limited", "format_unavailable", "ffmpeg_missing", "javascript_missing"}:
        return media.describe_error(code, locale).removeprefix("⚠️ ")
    if code.startswith("http_"):
        return tr(locale, f"el servidor respondió {code[5:]}", f"the server answered {code[5:]}")
    if code == "source_preservation":
        return tr(locale, "archivo anterior protegido; requiere revisión antes de reanudar",
                  "previous source protected; review is required before resuming")
    if code == "source_changed":
        return tr(locale, "el origen cambió o no aceptó la reanudación; se conservó el archivo parcial",
                  "the source changed or did not accept resumption; the partial file was retained")
    if code == "range_invalid":
        return tr(locale, "el servidor respondió con un rango incompatible; se conservó el archivo parcial",
                  "the server returned an incompatible range; the partial file was retained")
    if code == "pack_error":
        return tr(locale, "no se pudo dividir en partes", "splitting into parts failed")
    if code == "network":
        return tr(locale, "la conexión falló repetidamente", "the connection failed repeatedly")
    if code == "send_rejected":
        return tr(locale, "el envío fue rechazado repetidamente; pausado para revisión",
                  "sending was repeatedly rejected; paused for review")
    if code == "target_unverified":
        return tr(locale, "el destino no pudo verificarse; pausado para revisión",
                  "the destination could not be verified; paused for review")
    if code == "daily_cap_below_part":
        return tr(locale, "el tope diario es menor que una parte; no podrá enviarse así",
                  "the daily cap is smaller than one part; it can never send like this")
    if code == "delivery_unknown":
        return tr(locale, "entrega incierta; revisa el chat antes de repetir",
                  "delivery uncertain; check the chat before retrying")
    if code == "sender_error":
        return tr(locale, "errores repetidos de envío; pausado para revisión",
                  "repeated delivery errors; paused for review")
    if code == "source_restricted":
        return tr(locale, "ese archivo de Internet Archive no es público confirmado (préstamo o restringido); no se descargó",
                  "that Internet Archive file is not confirmed public (loan or restricted); it was not downloaded")
    if code in {"source_unavailable", "source_rate_limited"}:
        return tr(locale, "no se pudo confirmar que el archivo de Internet Archive sea público; no se descargó, reintenta más tarde",
                  "the Internet Archive file could not be confirmed public; it was not downloaded, retry later")
    return tr(locale, f"error interno ({code})", f"internal error ({code})")


# ---------------------------------------------------------------------------
# Delivery.
# ---------------------------------------------------------------------------
def in_window(now: float | None = None, job: dict[str, Any] | None = None) -> bool:
    """Inside the delivery window of the job's owner (or of the acting person)."""
    if job is not None:
        with state.person(job.get("addr", "")):
            return in_window(now)
    window = str(state.setting("window") or "").strip()
    if not window or "-" not in window:
        return True
    try:
        start, end = [int(part.split(":")[0]) * 60 + int((part.split(":") + ["0"])[1]) for part in window.split("-", 1)]
    except ValueError:
        return True
    current = local_time(now or time.time(), "%H:%M")
    minutes = int(current[:2]) * 60 + int(current[3:])
    return start <= minutes < end if start <= end else minutes >= start or minutes < end


def _caption(job: dict[str, Any], index: int) -> str:
    locale = job.get("locale", "es")
    total = int(job["parts"])
    if total == 1:
        return f"📦 {job['name']}\n{job.get('label', '')} · {human_size(job['size'])}"
    method = job.get("part_format")
    title = job.get("title") or job["name"]
    if method == "segments":
        icon = "🎧" if job["kind"] == "audio" else "🎬"
        lines = [f"{icon} {title[:100]} · {index + 1}/{total}"]
        if index == 0:
            lines.append(tr(locale, f"{human_size(job['size'])} en {total} partes. Cada parte se reproduce sola, en orden.",
                            f"{human_size(job['size'])} in {total} parts. Each part plays on its own, in order."))
        if index == total - 1:
            lines.append(tr(locale, "✅ Última parte.", "✅ Last part."))
        return "\n".join(lines)
    lines = [f"📦 {job['name']} · {index + 1}/{total}"]
    if index == 0:
        if method == "raw":
            how = tr(locale, "Exporta todas las partes a la misma carpeta conservando sus nombres y numeración (.001, .002…). Abre la .001 con 7-Zip o ZArchiver para unirlas.",
                     "Export all parts to the same folder, keeping their names and numbering (.001, .002…). Open .001 with 7-Zip or ZArchiver to join them.")
        else:
            how = tr(locale, f"Guarda todas las partes juntas y abre la .{method}.001 con ZArchiver o 7-Zip.",
                     f"Keep all parts together and open the .{method}.001 with ZArchiver or 7-Zip.")
        lines.append(f"{job.get('label', '')} · {human_size(job['size'])} · {how}")
    if index == total - 1:
        lines.append(tr(locale, f"✅ Última parte. SHA-256 del original: {job['sha'][:16]}…", f"✅ Last part. Original SHA-256: {job['sha'][:16]}…"))
    return "\n".join(lines)


def _is_webxdc(job: dict[str, Any]) -> bool:
    paths = job.get("part_files") or []
    try:
        with zipfile.ZipFile(paths[0]) as archive:
            return "index.html" in archive.namelist()
    except (OSError, IndexError, zipfile.BadZipFile):
        return False


def _viewtype(job: dict[str, Any]) -> str:
    if int(job["parts"]) != 1 and job.get("part_format") != "segments":
        return "File"
    ext = str(job.get("ext") or job["name"].rsplit(".", 1)[-1]).lower()
    if ext == "xdc" and _is_webxdc(job):
        return "Webxdc"  # arrives as a mini app that opens right in the chat, with its own name and icon
    if job["kind"] == "audio" or str(job.get("mime", "")).startswith("audio/") or ext in {"m4a", "mp3", "opus", "ogg"}:
        return "Audio"
    if ext == "mp4" and (job["kind"] == "video" or job.get("part_format") == "segments"):
        return "Video"
    return "File"


def _notify(job: dict[str, Any], message: str) -> None:
    if _verified_target(job) and chat.ready():
        # Recheck after acquiring the send lock; the recipient may have changed.
        chat.send(int(job["chat"]), message, interrupted=lambda: not _verified_target(job))


def _deliverable() -> dict[str, Any] | None:
    """Take turns per person and per job, one part at a time, without starvation."""
    global _delivery_seq
    now = time.time()
    with state.lock:
        candidates = [job for job in jobs().values() if job["status"] == "sending" and not job.get("hold")
                      and float(job.get("not_before") or 0) <= now and job.get("todo") and not _blocked(job)]
        candidates = [job for job in candidates if in_window(now, job)]
        if not candidates:
            _delivery_turns.clear()
            _delivery_job_turns.clear()
            return None
        owners = {usage.job_owner(item) for item in candidates}
        identifiers = {str(item["id"]) for item in candidates}
        for owner in list(_delivery_turns):
            if owner not in owners:
                _delivery_turns.pop(owner, None)
        for key in list(_delivery_job_turns):
            if key not in identifiers:
                _delivery_job_turns.pop(key, None)
        for owner in owners:
            _delivery_turns.setdefault(owner, _delivery_seq)
        for key in identifiers:
            _delivery_job_turns.setdefault(key, _delivery_seq)
        def deliver_key(item: dict[str, Any]) -> tuple:
            over, _busy_count, sent, number = usage.priority(item)
            return (*_age_rank(item, now), over, _delivery_turns[usage.job_owner(item)],
                    _delivery_job_turns[str(item["id"])], sent, number)
        job = min(candidates, key=deliver_key)
        _delivery_seq += 1
        _delivery_turns[usage.job_owner(job)] = _delivery_seq
        _delivery_job_turns[str(job["id"])] = _delivery_seq
        _delivery_generations[str(job["id"])] = state.work_generation(usage.job_owner(job))
        return job


def _size_rejection(error: str) -> bool:
    """Recognize permanent SMTP/provider errors about message size, not quota or transport failures."""
    text = str(error or "").lower()
    return any(marker in text for marker in (
        "message too large", "message size", "maximum message", "size limit", "size exceeds", "size too large",
        "maximum size", "exceeds the maximum size", "exceeds maximum size", "attachment too large", "message is too big",
        "message exceeds", "demasiado grande", "tamaño máximo", "tamaño excede", "5.3.4",
    ))


def _retain_repack_source(job: dict[str, Any]) -> bool:
    """Recover only an exact, hashed original; never join playable segments by guessing."""
    base = folder(job)
    if base.is_symlink() or any((base / name).is_symlink() for name in ("src", "parts", "named")):
        return False
    expected = int(job.get("size") or 0)
    digest = str(job.get("sha") or "")
    if expected <= 0 or not re.fullmatch(r"[0-9a-f]{64}", digest):
        return False
    work = base / "src"
    name = str(job.get("source_complete") or "")
    original = work / name if name and Path(name).name == name else None
    candidates = [original] if original is not None else []
    paths = job.get("part_files") or []
    if len(paths) == 1:
        part = Path(paths[0])
        if part.resolve().parent == (base / "parts").resolve():
            candidates.append(part)
    for source in candidates:
        if source.is_symlink() or not source.is_file() or source.stat().st_size != expected:
            continue
        if _sha256(source) != digest:
            continue
        work.mkdir(parents=True, exist_ok=True)
        target = work / ("download.bin" if job.get("kind") == "file" else "media" + source.suffix)
        if target != source:
            if target.exists() or target.is_symlink():
                return False
            try:
                os.link(source, target)
            except OSError:
                _copy_source(source, target, None)
        update(job, source_complete=target.name, source_complete_size=expected, source_complete_sha=digest)
        return True
    return False


def _retry_with_smaller_parts(job: dict[str, Any], error: str) -> bool:
    """Repack a retained original after a definite size rejection, never redownload blindly."""
    current = int(job.get("part_mb") or 0)
    attempts = int(job.get("size_retry_count") or 0)
    if not _size_rejection(error) or current <= 1 or int(job.get("sent") or 0) or attempts >= 10:
        return False
    next_size = max(1, current * 3 // 4)
    limit = mail_profiles.part_limit_bytes(str(job.get("addr") or ""))
    if limit is not None:
        next_size = min(next_size, max(1, limit // MIB))
    if next_size >= current:
        return False
    if not _retain_repack_source(job):
        update(job, hold=True, error="source_preservation")
        notice = tr(job.get("locale", "es"),
                    "⚠️ El mensaje fue rechazado por tamaño. No queda un original local verificado para dividirlo; el trabajo se pausó sin descargar ni reenviar automáticamente.",
                    "⚠️ The message was rejected for size. No verified local original remains to split; the job was held without automatically downloading or resending.")
        _status(job, notice, timer=False)
        _notify(job, notice)
        return True
    update(job, part_mb=next_size, size_retry_count=attempts + 1, status="queued", hold=False,
           send_requested=True, not_before=0, parts=0, todo=[], part_files=[], part_sha=[], part_sizes=[],
           sha="", sent=0, messages=[], retries=0, error="message_too_large")
    locale = job.get("locale", "es")
    notice = tr(locale, f"📨 El proveedor rechazó el tamaño del mensaje. Reintentando con partes de {next_size} MB.",
                f"📨 The provider rejected the message size. Retrying with {next_size} MB parts.")
    _status(job, notice, timer=False)
    _notify(job, notice)
    _wake.set()
    return True


def _send_one(job: dict[str, Any]) -> None:
    if job.get("delivery_method", "chat") != "chat":
        update(job, status="queued", hold=True, error="delivery_method")
        return  # never deliver an external job as an attachment
    owner = usage.job_owner(job)
    with state.lock:
        generation = _delivery_generations.pop(str(job["id"]), state.work_generation(owner))
        if _blocked(job) or state.work_interrupted(owner, generation) or job.get("hold"):
            return
    if not _verified_target(job):
        # Old/mismatched chat IDs must not receive data, but silently
        # retrying every few seconds forever helps nobody: back off, then
        # park it as a visible dead letter (log + queue list; no notice can
        # be sent to an unverified target).
        attempts = int(job.get("unverified_attempts") or 0) + 1
        if attempts >= DEAD_LETTER_UNVERIFIED:
            locale = job.get("locale", "es")
            _dead_letter(job, "target_unverified", tr(
                locale, f"⚠️ #{job['id']} pausado: el destino no pudo verificarse.",
                f"⚠️ #{job['id']} paused: the destination could not be verified."))
        else:
            update(job, unverified_attempts=attempts,
                   not_before=time.time() + min(900, 60 * attempts))
        return
    if job.get("unverified_attempts"):
        update(job, unverified_attempts=0)
    inflight = job.get("inflight") if isinstance(job.get("inflight"), dict) else None
    index = int(inflight["index"]) if inflight else int(job["todo"][0])
    locale = job.get("locale", "es")
    delivery = mail_profiles.effective_settings(str(job.get("addr") or ""), {
        "part_mb": int(job.get("part_mb", state.setting("part_mb"))),
        "batch": int(job.get("delivery_batch", state.setting("batch"))),
        "delay": int(job.get("delivery_delay", state.setting("delay"))),
        "daily_cap_mb": int(job.get("delivery_daily_cap_mb", state.setting("daily_cap_mb"))),
    })
    if not inflight and job.get("delivery_delay") != delivery["delay"]:
        # A newly tightened profile also applies to queued work; wait from now if the previous send time is unknown.
        wait_until = max(float(job.get("not_before") or 0), time.time() + int(delivery["delay"]))
        update(job, delivery_delay=delivery["delay"], not_before=wait_until)
        return
    if inflight:
        size = int(inflight.get("size") or 0)
        msg_id = int(inflight.get("msg_id") or 0)
        if not msg_id:
            _dead_letter(job, "delivery_unknown", tr(
                locale, "⚠️ Entrega incierta: revisa el chat antes de repetir para evitar duplicados.",
                "⚠️ Delivery uncertain: check the chat before retrying to avoid duplicates."))
            return
    else:
        paths = job.get("part_files") or []
        path = Path(paths[index]) if index < len(paths) else None
        if path is None or not path.exists():
            update(job, status="queued")
            _wake.set()
            return
        size = path.stat().st_size
        limit = mail_profiles.part_limit_bytes(str(job.get("addr") or ""))
        if limit is not None and size > limit:
            if mail_profiles.small_mailbox(str(job.get("addr") or "")) and _retry_with_smaller_parts(job, "message too large"):
                return  # reject locally before handing an oversized part to RPC
            already_blocked = bool(job.get("profile_blocked"))
            update(job, hold=True, profile_blocked=True)
            if not already_blocked:
                limit_mb = limit // MIB
                notice = tr(locale, f"⚠️ Perfil verificado: esta parte supera el límite seguro de {limit_mb} MB. No se enviará. Cancela y vuelve a crear el trabajo con partes menores.",
                            f"⚠️ Verified profile: this part exceeds the safe {limit_mb} MB limit. It will not be sent. Cancel and recreate the job with smaller parts.")
                _status(job, notice, timer=False)
                _notify(job, notice)
            return
        cap = int(delivery["daily_cap_mb"]) * MIB
        if cap and size > cap:
            # No future day can ever fit this part under the cap.
            _dead_letter(job, "daily_cap_below_part", tr(
                locale,
                f"⚠️ #{job['id']} pausado: tu tope diario ({human_size(cap)}) es menor que una parte ({human_size(size)}), así nunca podrá enviarse. Sube el tope o cancela y vuelve a encolarlo con partes menores; luego continúa con /seguir_{job['id']}.",
                f"⚠️ #{job['id']} paused: your daily cap ({human_size(cap)}) is smaller than one part ({human_size(size)}), so it can never send. Raise the cap or cancel and requeue with smaller parts; then resume with /resume_{job['id']}."))
            return
        if cap and usage.sent_today(usage.job_owner(job)) + size > cap:
            update(job, not_before=time.time() + 1800)
            _status(job, tr(locale, "🕒 Tope diario de envío alcanzado; sigue más tarde.", "🕒 Daily send cap reached; continuing later."), timer=False)
            return
        total = int(job["parts"])
        label = f" {index + 1}/{total}" if total > 1 else ""
        _status(job, tr(locale, f"📤 Enviando{label} · {human_size(size)}", f"📤 Sending{label} · {human_size(size)}"))
        # Recheck immediately before handing a part to Delta Chat without holding
        # state.lock during the RPC. A persisted intent prevents blind resends.
        basic_interrupted = lambda: (_blocked(job) or state.work_interrupted(owner, generation)
                                     or job.get("hold") or job.get("status") != "sending")
        interrupted = lambda: basic_interrupted() or not _verified_target(job)
        if interrupted():
            return

        def mark_handoff() -> bool:
            # The chat was verified just before this callback by chat.send;
            # do not run RPC/GPG while holding the state lock.
            with state.lock:
                if basic_interrupted():
                    return False
                job["inflight"] = {"index": index, "size": size, "msg_id": 0}
            state.save()
            return True

        msg_id = chat.send(int(job["chat"]), _caption(job, index), file=path, filename=path.name,
                           viewtype=_viewtype(job), interrupted=interrupted, before_handoff=mark_handoff)
        if not msg_id:
            if job.get("inflight"):
                _dead_letter(job, "delivery_unknown", tr(
                    locale, "⚠️ Entrega incierta: revisa el chat antes de repetir para evitar duplicados.",
                    "⚠️ Delivery uncertain: check the chat before retrying to avoid duplicates."))
            elif not interrupted():
                attempts = int(job.get("send_zero_attempts") or 0) + 1
                if attempts >= DEAD_LETTER_SEND_ZERO:
                    _dead_letter(job, "send_rejected", tr(
                        locale,
                        f"⚠️ #{job['id']} pausado: el envío fue rechazado {attempts} veces. Continúa con /seguir_{job['id']} para reintentar o cancélalo.",
                        f"⚠️ #{job['id']} paused: sending was rejected {attempts} times. Resume with /resume_{job['id']} to retry or cancel it."))
                else:
                    update(job, send_zero_attempts=attempts, not_before=time.time() + 60 * attempts)
            return
        update(job, inflight={"index": index, "size": size, "msg_id": msg_id}, send_zero_attempts=0)
    cancel_stop = _stop_flags.setdefault(job["id"], threading.Event())
    class DeliveryStop:
        def is_set(self) -> bool:
            # Retain the existing message id for reconciliation after the pause;
            # stopping the poll never pretends to retract an RPC already handed off.
            return (cancel_stop.is_set() or _blocked(job) or job.get("hold")
                    or state.work_interrupted(owner, generation))
    outcome = chat.wait_delivery(msg_id, 1200, DeliveryStop())
    if outcome == "delivered":
        state.record_sent(size, usage.job_owner(job))
        usage.note(job.get("addr", ""), bytes=size)
        with state.lock:
            job["todo"] = [item for item in job["todo"] if item != index]
            job["sent"] = int(job.get("sent") or 0) + 1
            job["messages"] = (job.get("messages") or []) + [msg_id]
            job["retries"] = 0
            job["inflight"] = None
            if not job["todo"]:
                job["status"] = "done"
                job["done_at"] = time.time()
        update(job)
        batch = int(delivery["batch"])
        if not job["todo"]:
            _status_done(job)
            _finish_job(job, "done")
            return
        if batch and int(job["sent"]) % batch == 0:
            update(job, hold=True)
            _status(job, tr(locale, f"⏸️ {job['sent']}/{job['parts']} enviadas · /seguir_{job['id']}", f"⏸️ {job['sent']}/{job['parts']} sent · /resume_{job['id']}"), timer=False)
            _notify(job, tr(job.get("locale", "es"), f"⏸️ #{job['id']}: {job['sent']}/{job['parts']} enviadas. Continúa con /seguir_{job['id']}",
                            f"⏸️ #{job['id']}: {job['sent']}/{job['parts']} sent. Continue with /resume_{job['id']}"))
            return
        update(job, not_before=time.time() + int(delivery["delay"]))
        _status(job, tr(locale, f"📤 {job['sent']}/{job['parts']} partes entregadas", f"📤 {job['sent']}/{job['parts']} parts delivered"))
        return
    if outcome == "stopped":
        return
    if outcome in {"timeout", "missing"}:
        # The message may still be delivered. Keep its id and require review;
        # resuming only checks that same id, rather than sending another copy.
        _dead_letter(job, "delivery_unknown", tr(
            locale, "⚠️ Sin confirmación: revisa el chat antes de repetir para evitar duplicados.",
            "⚠️ No confirmation: check the chat before retrying to avoid duplicates."))
        return
    delivery_error = chat.message_error(msg_id) if outcome == "failed" else ""
    update(job, inflight=None)
    chat.delete([msg_id])
    if outcome == "failed" and _retry_with_smaller_parts(job, delivery_error):
        return
    retries = int(job.get("retries") or 0) + 1
    if retries > 3 or outcome == "timeout":
        update(job, hold=True, retries=0)
        _status(job, tr(locale, f"⚠️ Pausado en la parte {index + 1} · /seguir_{job['id']}", f"⚠️ Paused at part {index + 1} · /resume_{job['id']}"), timer=False)
        reason = tr(job.get("locale", "es"), "sin confirmación del servidor", "no server confirmation") if outcome == "timeout" else tr(job.get("locale", "es"), "el envío falló 3 veces", "sending failed 3 times")
        _notify(job, tr(job.get("locale", "es"), f"⚠️ #{job['id']} parte {index + 1}: {reason}. Pausado; /seguir_{job['id']} para reintentar.",
                        f"⚠️ #{job['id']} part {index + 1}: {reason}. Paused; /resume_{job['id']} to retry."))
        return
    update(job, retries=retries, not_before=time.time() + 60 * retries)


def _sender() -> None:
    while True:
        time.sleep(3)
        try:
            if not chat.ready():
                continue
            job = _deliverable()
            if job is None:
                _window_notices()
                continue
            token = _try_claim(job, "deliver")
            if token is None:
                continue  # another worker already owns this job
            try:
                with state.person(job.get("addr", "")):
                    _send_one(job)
                if job.get("sender_errors"):
                    update(job, sender_errors=0)
            except Exception as exc:
                log.warning("delivery error on #%s: %s", job.get("id"), type(exc).__name__)
                try:
                    errors = int(job.get("sender_errors") or 0) + 1
                    if errors >= DEAD_LETTER_SENDER_ERRORS:
                        locale = job.get("locale", "es")
                        _dead_letter(job, "sender_error", tr(
                            locale,
                            f"⚠️ #{job['id']} pausado tras errores repetidos de envío. Revisa y continúa con /seguir_{job['id']} o cancélalo.",
                            f"⚠️ #{job['id']} paused after repeated delivery errors. Review it and resume with /resume_{job['id']} or cancel it."))
                    else:
                        update(job, sender_errors=errors, not_before=time.time() + 120)
                except Exception:
                    pass
            finally:
                _release_claim(job, token)
        except Exception as exc:
            # The only sender thread must survive corrupt jobs and RPC faults.
            log.warning("sender loop error: %s", type(exc).__name__)
            time.sleep(5)


def _window_notices() -> None:
    with state.lock:
        waiting = [job for job in jobs().values() if job["status"] == "sending" and not job.get("hold")]
    for job in waiting:
        if _blocked(job) or in_window(job=job):
            continue
        with state.person(job.get("addr", "")):
            window = state.setting("window")
            _status(job, tr(job.get("locale", "es"), f"🕒 Esperando la ventana de envío ({window})",
                            f"🕒 Waiting for the send window ({window})"), timer=False)


def _janitor() -> None:
    while True:
        time.sleep(600)
        try:
            cleanup()
        except Exception as exc:
            log.warning("cleanup error: %s", exc)


def cleanup() -> None:
    pruned = state.prune_sent()  # age-prune the quota history even if idle
    ttl = int(state.setting("ttl_hours")) * 3600
    now = time.time()
    with state.lock:
        expired = [job for job in jobs().values() if access.job_allowed(job)
                   and not job.get("preserve_handover_metadata")
                   and job["status"] in FINAL and now - float(job.get("updated") or 0) > ttl]
        for job in expired:
            jobs().pop(job["id"], None)
    for job in expired:
        shutil.rmtree(folder(job), ignore_errors=True)
    if not config.RETAIN_DOWNLOADED_MEDIA:
        for job in list(jobs().values()):
            if access.job_allowed(job) and not job.get("preserve_handover_metadata"):
                _discard_completed_download(job)
    # In retention mode, delivered files remain available until disk gets tight.
    if free_disk() < config.MIN_FREE_DISK_BYTES * 2:
        with state.lock:
            done = sorted((job for job in jobs().values() if job["status"] == "done"
                           and not job.get("preserve_handover_metadata")
                           and access.job_allowed(job)), key=lambda item: float(item.get("done_at") or 0))
        for job in done:
            shutil.rmtree(folder(job), ignore_errors=True)
            if free_disk() >= config.MIN_FREE_DISK_BYTES * 2:
                break
    if expired or pruned:
        state.save()


def _recover_packing_source(job: dict[str, Any]) -> bool:
    """Protect a missing or legacy packing source before any artifact is removed.

    A stored marker is not proof that its file still exists. If the bytes are
    absent, recover one unambiguous complete local copy, or hold the job when
    surviving artifacts cannot be identified safely. No remote durability is
    implied; when no local copy exists the ordinary download must start again.
    """
    marker = str(job.get("source_complete") or "")
    base = folder(job)
    if base.is_symlink() or any((base / name).is_symlink() for name in ("src", "named", "parts")):
        return False
    if job.get("status") != "packing" and not marker:
        return True
    try:
        marked_size = int(job.get("source_complete_size") or 0)
        packed_size = int(job.get("size") or 0)
        expected = marked_size if marker else packed_size
    except (TypeError, ValueError):
        return False
    work = folder(job) / "src"
    if work.is_symlink() or (marker and (Path(marker).name != marker or marker in {".", ".."})):
        return False
    if marker:
        source = work / marker
        if source.is_symlink():
            return False
        if source.exists():
            # A wrong-sized marker may be a useful partial or a different file;
            # never overwrite it even if another candidate happens to exist.
            return (source.is_file() and (marked_size > 0 or (job.get("filekit_local") and marked_size == 0))
                    and source.stat().st_size == marked_size
                    and (job.get("status") != "packing" or not packed_size or packed_size == marked_size))

    named = folder(job) / "named"
    parts = folder(job) / "parts"
    if named.is_symlink() or parts.is_symlink():
        return False
    named_items = list(named.iterdir()) if named.is_dir() else []
    part_items = list(parts.iterdir()) if parts.is_dir() else []
    if expected <= 0:
        # With no trustworthy complete size, do not guess which artifact is a source.
        return not marker and not named_items and not part_items

    if job.get("kind") == "file":
        source_items = [work / "download.bin"]
    else:
        source_items = [path for path in work.glob("media*")
                        if re.fullmatch(r"(?:media\.[a-zA-Z0-9]{1,8}|media-result-[0-9a-f]{16}\.[a-zA-Z0-9]{1,8})", path.name)]
    candidates = [path for path in source_items if not path.is_symlink() and path.is_file() and path.stat().st_size == expected]
    surviving = [path for path in source_items if path.exists() or path.is_symlink()]
    if len(candidates) > 1 or len(surviving) != len(candidates):
        return False  # do not overwrite an incomplete or competing source
    if candidates:
        job["source_complete"] = candidates[0].name
        job["source_complete_size"] = expected
        return True

    valid_named = [path for path in named_items if not path.is_symlink() and path.is_file() and path.stat().st_size == expected]
    if len(named_items) > 1:
        return False  # a second full or partial named file is ambiguous
    # A previous version may have moved a small, complete file into parts/.
    name = str(job.get("name") or "")
    whole = parts / name if name and Path(name).name == name else None
    valid_whole = (whole is not None and not whole.is_symlink() and whole.is_file()
                   and expected <= int(job.get("part_mb") or 0) * MIB and whole.stat().st_size == expected)
    if valid_named and valid_whole and not valid_named[0].samefile(whole):
        return False  # two different complete-looking copies: never guess
    old_source = valid_named[0] if valid_named else whole if valid_whole else None
    if old_source is None:
        if named_items or part_items or any(path.is_symlink() for path in source_items):
            return False  # incomplete or ambiguous artifacts remain for review
        if marker:
            job["source_complete"] = ""
            job["source_complete_size"] = 0
            job["source_complete_sha"] = ""
        return True  # no completed local source remains; re-download is necessary

    target_name = marker or ("download.bin" if job.get("kind") == "file" else "media" + (old_source.suffix or ".bin"))
    target = work / target_name
    try:
        work.mkdir(parents=True, exist_ok=True)
        if target.exists() or target.is_symlink():
            return False  # never overwrite a different surviving local file
        os.link(old_source, target)  # preserve the old copy until packing succeeds
    except OSError:
        return False
    job["source_complete"] = target.name
    job["source_complete_size"] = expected
    return True


def recover() -> None:
    """After a restart, preserve local sources and re-prepare unfinished jobs."""
    stale = []
    with state.lock:
        for job in jobs().values():
            if not access.job_allowed(job):
                continue  # preserve historical non-owner jobs without starting or cleaning them
            if job.get("preserve_status_on_recovery") and job.get("hold"):
                continue  # the uncertain handoff stays byte-for-byte unchanged until review
            if job.get("status_msg") and not job.get("preserve_status_on_recovery"):
                stale.append(int(job["status_msg"]))
                job["status_msg"] = 0
            if job["status"] in ACTIVE:
                try:
                    preserved = _recover_packing_source(job)
                except (OSError, TypeError, ValueError):
                    preserved = False
                if not preserved:
                    job["hold"] = True
                    job["error"] = "source_preservation"
                    log.warning("job %s paused to preserve an old packaging source", job.get("id", "?"))
                paths = job.get("part_files") or []
                if job.get("inflight"):
                    # Reconcile the already handed-off message before any re-download.
                    job["status"] = "sending"
                    job["not_before"] = 0
                elif job["status"] == "sending" and job.get("parts") and not job.get("todo"):
                    job["status"] = "done"
                    job["done_at"] = time.time()
                elif job["status"] in {"downloading", "packing"} or not paths or not all(Path(path).exists() for path in paths):
                    previous = int(job.get("progress") or 0)
                    try:
                        retained = _retained_progress(job, folder(job) / "src")
                    except (OSError, TypeError, ValueError):
                        retained = 0
                        job["hold"] = True
                        job["error"] = "source_preservation"
                    job["status"] = "queued"
                    job["progress"] = retained
                    if previous > retained:
                        # On ephemeral runners state may outlive the actual bytes.
                        # Show the loss rather than claiming the old progress survived.
                        job["recovery_note"] = "progress_lost"
                    if job.get("parts"):
                        job["send_requested"] = True
    state.save()
    if stale and chat.ready():
        chat.delete_for_all(stale)


def start() -> None:
    global _started
    if _started:
        return
    _started = True
    config.private_dir(config.JOB_ROOT)
    recover()
    if not config.RETAIN_DOWNLOADED_MEDIA:
        try:
            cleanup()
        except Exception as exc:
            log.warning("startup media cleanup error: %s", exc)
    workers = [(_preparer, f"preparer-{index + 1}") for index in range(PREPARERS)]
    for target, name in (*workers, (_sender, "sender"), (_janitor, "janitor")):
        threading.Thread(target=target, name=name, daemon=True).start()
    _wake.set()


# ---------------------------------------------------------------------------
# Owner operations.
# ---------------------------------------------------------------------------
def status_label(job: dict[str, Any], locale: str) -> str:
    pair = STATUS_LABELS.get(job["status"], (job["status"], job["status"]))
    label = pair[1] if locale == "en" else pair[0]
    if state.maintenance_active() and job["status"] not in FINAL:
        label += tr(locale, " · 🛠️ mantenimiento", " · 🛠️ maintenance")
    if job.get("dead_letter_at") and job["status"] not in FINAL:
        label += tr(locale, " · ⚠️ requiere revisión", " · ⚠️ needs review")
    elif job.get("hold") and job["status"] not in FINAL:
        label += tr(locale, " · ⏸️ pausa manual", " · ⏸️ manually paused")
    return label


def recovery_warning(job: dict[str, Any], locale: str) -> str:
    warnings = []
    if job.get("preserve_handover_metadata") and job.get("hold") and job.get("inflight"):
        warnings.append(tr(locale, "Entrega anterior pausada para revisión: comprueba el chat antes de reanudar para evitar duplicados.",
                           "Earlier delivery paused for review: check the chat before resuming to avoid duplicates."))
    if job.get("recovery_note") == "progress_lost":
        warnings.append(tr(locale,
                           "Parte del progreso local anterior no estaba disponible tras la pausa o el reinicio; solo se conservan los bytes guardados.",
                           "Some previous local progress was unavailable after a pause or restart; only the stored bytes are retained."))
    if job.get("range_unverified"):
        warnings.append(tr(locale, "No se pudo verificar si el origen cambió al reanudar; debes verificar el archivo.",
                           "The source could not be verified when resuming; verify the file."))
    return " ".join(warnings)


def describe_job(job: dict[str, Any], locale: str, detailed: bool = False) -> str:
    size = job.get("size") or job.get("size_est") or 0
    head = f"#{job['id']} {job.get('name') or job['title']}"[:110]
    lines = [head, f"   {status_label(job, locale)} · {human_size(size)}"]
    if job["status"] in {"queued", "downloading", "packing"} and size and job.get("progress"):
        lines[-1] += f" · {min(100, int(job.get('progress', 0) * 100 / max(1, size)))}%"
    if job.get("parts"):
        delivered = int(job["parts"]) - len(job.get("todo") or []) if job["status"] in {"sending", "done", "ready"} else int(job.get("sent") or 0)
        lines[-1] += f" · {delivered}/{job['parts']} " + tr(locale, "partes", "parts")
    if float(job.get("not_before") or 0) > time.time() + 60:
        lines.append("   🕒 " + local_time(float(job["not_before"]), "%d/%m %H:%M"))
    if (job["status"] == "failed" or job.get("error") == "source_preservation" or job.get("dead_letter_at")) and job.get("error"):
        lines.append(f"   {_error_text(job['error'], locale)}")
    if warning := recovery_warning(job, locale):
        lines.append(f"   ⚠️ {warning}")
    ops = []
    if job["status"] in ACTIVE:
        ops.append(names.cmd(locale, "resume" if job.get("hold") or job["status"] == "ready" else "pause", job["id"]))
        ops.append(names.cmd(locale, "cancel", job["id"]))
    elif job["status"] == "failed":
        ops.append(names.cmd(locale, "retry", job["id"]))
    elif job["status"] == "done" and detailed:
        ops.append(names.cmd(locale, "resend", job["id"], 1))
    if detailed:
        if job.get("kind") != "file" and job.get("duration"):
            lines.append(f"   ⏱️ {duration_text(job['duration'])}")
        if job.get("sha"):
            lines.append(f"   SHA-256 {job['sha'][:24]}…")
    if ops:
        lines.append("   " + " · ".join(ops))
    return "\n".join(lines)


def list_text(chat_id: int, locale: str) -> str:
    with state.lock:
        mine = sorted((job for job in jobs().values() if int(job["chat"]) == chat_id
                       and access.job_allowed(job)), key=lambda item: int(item["id"]))
    if not mine:
        return tr(locale, "📭 La cola está vacía.", "📭 The queue is empty.")
    active = [job for job in mine if job["status"] not in FINAL]
    finished = [job for job in mine if job["status"] in FINAL][-5:]
    used = queue_bytes()
    used_text = human_size(used) if used else "0 B"
    lines = [tr(locale, f"📥 Cola · {len(active)} activas · {used_text} en disco", f"📥 Queue · {len(active)} active · {used_text} on disk")]
    window = state.setting("window")
    if window:
        lines.append(tr(locale, f"Ventana de envío: {window}" + ("" if in_window() else " (fuera de horario)"), f"Send window: {window}" + ("" if in_window() else " (outside)")))
    lines.append("")
    lines += [describe_job(job, locale) for job in active + finished]
    if finished:
        lines += ["", names.cmd(locale, "queue", "clear")]
    return "\n".join(lines)


def hold(job_id: str, value: bool, locale: str) -> str:
    job = get(job_id)
    if not job or job["status"] in FINAL:
        return tr(locale, "⚠️ Trabajo no encontrado o terminado.", "⚠️ Job not found or finished.")
    if not value:
        if job.get("delivery_method") == "link" and job.get("delivery_phase") in {"started", "uncertain"}:
            return tr(locale, "⚠️ Esta subida requiere revisión. Reanudar no la repetirá ni la enviará como adjunto; se conserva el archivo.",
                      "⚠️ This upload needs review. Resume will not repeat it or send it as an attachment; the file is retained.")
        if job.get("error") == "source_preservation":
            return tr(locale, "⚠️ El archivo anterior está protegido. No se reanudará hasta que lo revise el administrador.",
                      "⚠️ The previous source is protected. It will not resume until an administrator reviews it.")
        inflight = job.get("inflight")
        if isinstance(inflight, dict) and not inflight.get("msg_id"):
            return tr(locale, "⚠️ Entrega incierta: revisa el chat. Para evitar duplicados no se reenviará automáticamente; cancela y crea otro trabajo solo si es necesario.",
                      "⚠️ Delivery uncertain: check the chat. To avoid duplicates it will not be resent automatically; cancel and create another job only if needed.")
        if job.get("profile_blocked"):
            paths = job.get("part_files") or []
            index = int((job.get("todo") or [0])[0])
            path = Path(paths[index]) if index < len(paths) else None
            limit = mail_profiles.part_limit_bytes(str(job.get("addr") or ""))
            if path and path.exists() and limit is not None and path.stat().st_size > limit:
                return tr(locale, "⚠️ El límite verificado sigue bloqueando esta parte. Cancela el trabajo y vuelve a encolarlo con partes menores.",
                          "⚠️ The verified limit still blocks this part. Cancel the job and requeue it with smaller parts.")
        status = "sending" if job["status"] == "ready" else job["status"]
        update(job, hold=False, profile_blocked=False, status=status, not_before=0, send_requested=True,
               delivery_capacity_attempts=0, **_clear_dead_letter(job))
        _wake.set()
        return tr(locale, f"▶️ #{job['id']} continúa.", f"▶️ #{job['id']} resumed.")
    update(job, hold=True)
    _status(job, tr(locale, f"⏸️ Pausado · /seguir_{job['id']}", f"⏸️ Paused · /resume_{job['id']}"), timer=False)
    return tr(locale, f"⏸️ #{job['id']} pausado.", f"⏸️ #{job['id']} paused.")


def convert_to_chat(job_id: str, locale: str) -> str:
    """Definite link rejection -> deliver the retained source in chat parts."""
    job = get(job_id)
    if not job or job["status"] in FINAL:
        return tr(locale, "⚠️ Trabajo no encontrado o terminado.", "⚠️ Job not found or finished.")
    if job.get("delivery_method") != "link" or job.get("delivery_phase") != "rejected":
        return tr(locale, "⚠️ Solo se pasa al chat una subida a enlace rechazada; el archivo se conserva.",
                  "⚠️ Only a rejected link upload can move to chat delivery; the file is retained.")
    update(job, delivery_method="chat", delivery_phase="", delivery_stage="", delivery_progress=0,
           result_link="", status="queued", hold=False, error="", not_before=0,
           delivery_capacity_attempts=0, send_requested=True, **_clear_dead_letter(job))
    _wake.set()
    return tr(locale, f"📦 #{job['id']}: te lo envío por el chat en partes.",
              f"📦 #{job['id']}: sending it in chat, in parts.")


def cancel(job_id: str, locale: str) -> str:
    job = get(job_id)
    if not job or job["status"] in FINAL:
        return tr(locale, "⚠️ Trabajo no encontrado o terminado.", "⚠️ Job not found or finished.")
    _stop_flags.setdefault(job["id"], threading.Event()).set()
    update(job, status="cancelled", hold=False)
    shutil.rmtree(folder(job), ignore_errors=True)
    _status_done(job)
    _finish_job(job, "")
    return tr(locale, f"🚫 #{job['id']} cancelado.", f"🚫 #{job['id']} cancelled.")


def retry(job_id: str, locale: str) -> str:
    job = get(job_id)
    if not job or job["status"] not in {"failed", "cancelled"}:
        return tr(locale, "⚠️ Solo se reintentan trabajos fallidos o cancelados.", "⚠️ Only failed or cancelled jobs can be retried.")
    _stop_flags.pop(job["id"], None)
    update(job, status="sending" if job.get("inflight") else "queued", hold=False, not_before=0,
           **{**_clear_dead_letter(job), "error": ""})
    _finish_job(job, "working")
    _wake.set()
    return tr(locale, f"🔁 #{job['id']} en cola de nuevo.", f"🔁 #{job['id']} queued again.")


def resend(job_id: str, part: int, locale: str) -> str:
    job = get(job_id)
    if not job or not job.get("parts"):
        return tr(locale, "⚠️ Trabajo no encontrado.", "⚠️ Job not found.")
    if job["status"] in {"downloading", "packing", "sending"}:
        return tr(locale, "⚠️ Ese trabajo está en curso; espera a que termine o cancélalo.",
                  "⚠️ That job is in progress; wait for it to finish or cancel it.")
    if not 1 <= part <= int(job["parts"]):
        return tr(locale, f"⚠️ Parte fuera de rango (1–{job['parts']}).", f"⚠️ Part out of range (1–{job['parts']}).")
    todo = sorted(set((job.get("todo") or []) + [part - 1]))
    paths = job.get("part_files") or []
    missing = not paths or not Path(paths[part - 1]).exists()
    update(job, todo=todo, status="queued" if missing else "sending", hold=False, not_before=0, send_requested=True,
           **_clear_dead_letter(job))
    _wake.set()
    return tr(locale, f"🔁 #{job['id']}: reenviando parte {part}.", f"🔁 #{job['id']}: resending part {part}.")


def schedule(job_id: str, when: str, locale: str) -> str:
    job = get(job_id)
    if not job or job["status"] in FINAL:
        return tr(locale, "⚠️ Trabajo no encontrado o terminado.", "⚠️ Job not found or finished.")
    from datetime import datetime, timedelta

    try:
        hour, minute = [int(item) for item in when.replace(".", ":").split(":")[:2]]
        now = datetime.now(config.LOCAL_ZONE)
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
    except (ValueError, IndexError):
        return tr(locale, "Uso: /programar_ID HH:MM", "Usage: /schedule_ID HH:MM")
    status = "sending" if job["status"] == "ready" else job["status"]
    update(job, not_before=target.timestamp(), status=status, send_requested=True, hold=False)
    return tr(locale, f"🕒 #{job['id']} se enviará desde {target.strftime('%d/%m %H:%M')}.", f"🕒 #{job['id']} will send from {target.strftime('%d/%m %H:%M')}.")


def clear_finished(chat_id: int, locale: str) -> str:
    with state.lock:
        finished = [job for job in jobs().values() if int(job["chat"]) == chat_id and job["status"] in FINAL
                    and access.job_allowed(job)]
        for job in finished:
            jobs().pop(job["id"], None)
    for job in finished:
        shutil.rmtree(folder(job), ignore_errors=True)
    state.save()
    return tr(locale, f"🧹 {len(finished)} trabajos terminados eliminados.", f"🧹 {len(finished)} finished jobs removed.")


def wake() -> None:
    _wake.set()


def active_count() -> int:
    with state.lock:
        return sum(1 for job in jobs().values() if job["status"] in ACTIVE and access.job_allowed(job))


def own_active_count(address: str) -> int:
    """Active jobs belonging to one person; safe to show that person."""
    address = (address or "").strip().lower()
    if not address:
        return 0
    with state.lock:
        return sum(1 for job in jobs().values()
                   if job["status"] in ACTIVE and usage.job_owner(job) == address
                   and access.job_allowed(job))


def own_ahead_count(job: dict[str, Any]) -> int:
    """Own earlier jobs still ahead; never reveals other people's queue."""
    owner = usage.job_owner(job)
    with state.lock:
        return sum(1 for item in jobs().values()
                   if item["status"] in {"queued", "downloading", "packing"}
                   and int(item["id"]) < int(job["id"]) and usage.job_owner(item) == owner)


def readiness_snapshot() -> dict[str, Any]:
    """Owner-only diagnostic callers: include dormant jobs hidden by access gates.

    active_count() intentionally filters by current access and cannot establish
    that reopening maintenance will not wake old work. This read never mutates.
    """
    with state.lock:
        pending = [job for job in jobs().values() if job.get("status") not in FINAL]
        counts: dict[str, int] = {}
        for job in pending:
            status = str(job.get("status") or "unknown")
            counts[status] = counts.get(status, 0) + 1
        return {"nonterminal_total": len(pending),
                "held_nonterminal": sum(bool(job.get("hold")) for job in pending),
                "dead_letter_nonterminal": sum(bool(job.get("dead_letter_at")) for job in pending),
                "by_status": counts, "queue_paused": bool(state.flag("queue_paused"))}
