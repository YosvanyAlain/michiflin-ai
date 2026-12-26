"""Environment configuration. Every value has a safe default."""
from __future__ import annotations

import collections
import math
import os
import re
import time
from pathlib import Path
from zoneinfo import ZoneInfo

MIB = 1024 * 1024
APP_NAME = "michiflin"
STARTED_AT = time.monotonic()


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def env_int(name: str, default: int) -> int:
    try:
        return int(float(env(name, str(default))))
    except ValueError:
        return default


def env_bool(name: str, default: str = "0") -> bool:
    """Strict boolean for access gates: a typo must not silently open access."""
    value = env(name, default).lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off", ""}:
        return False
    raise RuntimeError(f"invalid {name}={value!r}; refusing to start")


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


# WEB_SESSION_KEY encrypts every saved browser session and personal API
# vault, with fast HKDF/SHA-256 derivation: a human phrase of 32 characters
# is brute-forceable offline from a leaked backup. Validate at startup and
# fail closed; an absent key stays allowed (those features then refuse to
# store anything, as before). The key itself is never printed or logged.
WEB_SESSION_KEY_GUIDE = (
    "generate one with: python3 -c \"import secrets; "
    "print(secrets.token_urlsafe(48))\"  (or: openssl rand -base64 48). "
    "Keep it stable: rotating it makes previously saved browser sessions "
    "and personal API vaults unreadable."
)


def web_session_key_problem(value: str) -> str:
    """Why ``value`` is too weak as WEB_SESSION_KEY, or "" when acceptable.

    Heuristic, not a proof of randomness: length, alphabet, distinct
    characters, Shannon entropy estimate, periodicity and character-class
    mix. It rejects phrases, repetitions and sequences that a length-only
    check accepted; a generated token passes with wide margin.
    """
    value = (value or "").strip()
    if not value:
        return ""  # not configured: vault features fail closed on their own
    if len(value) < 32:
        return "it has fewer than 32 characters"
    if any(character.isspace() for character in value):
        return "it contains whitespace, like a passphrase"
    if not re.fullmatch(r"[A-Za-z0-9+/=_-]+", value):
        return "it is not a base64/base64url/hex token"
    # A short period repeated (abcabc..., fixture-only-key-fixture-...) has
    # only the period's entropy, however long the result is.
    for period in range(1, len(value) // 2 + 1):
        if value == (value[:period] * (len(value) // period + 1))[:len(value)]:
            return "it is a short pattern repeated"
    # Long ascending runs (abcd..., 0123...) are a sequence, not randomness.
    run = longest = 1
    for previous, current in zip(value, value[1:]):
        run = run + 1 if ord(current) - ord(previous) == 1 else 1
        longest = max(longest, run)
    if longest >= 10:
        return "it contains long ascending sequences"
    is_hex = bool(re.fullmatch(r"[0-9a-fA-F]+", value))
    if is_hex and len(value) < 64:
        return "a hex key needs at least 64 characters (32 bytes)"
    distinct = len(set(value))
    if distinct < (12 if is_hex else 20):
        return "it uses too few distinct characters"
    counts = collections.Counter(value)
    entropy = -sum((count / len(value)) * math.log2(count / len(value))
                   for count in counts.values()) * len(value)
    if entropy < 160:
        return "its estimated entropy is below 160 bits"
    classes = sum(bool(re.search(pattern, value)) for pattern in
                  (r"[a-z]", r"[A-Z]", r"[0-9]", r"[^A-Za-z0-9]"))
    if not is_hex and classes < 3:
        return "it mixes too few character classes"
    return ""


def validate_web_session_key(value: str | None = None) -> None:
    """Fail closed at startup on a weak WEB_SESSION_KEY, without echoing it."""
    problem = web_session_key_problem(env("WEB_SESSION_KEY") if value is None else value)
    if problem:
        raise RuntimeError(
            f"WEB_SESSION_KEY is too weak ({problem}); refusing to start. "
            + WEB_SESSION_KEY_GUIDE)


validate_web_session_key()


# Access control: an empty allow-list locks the bot. The backup administrator
# is an explicit exception; arbitrary allow-listed guests are never admins.
_EMAIL_RE = re.compile(r"[^\s@]{1,128}@[^\s@]{1,255}")
OWNER_ADDRESS = env("OWNER_ADDRESS").lower()
if OWNER_ADDRESS and not _EMAIL_RE.fullmatch(OWNER_ADDRESS):
    raise RuntimeError("invalid OWNER_ADDRESS; refusing to start")
OWNER_BACKUP_ADDRESS = env("OWNER_BACKUP_ADDRESS").lower()
if OWNER_BACKUP_ADDRESS and not _EMAIL_RE.fullmatch(OWNER_BACKUP_ADDRESS):
    raise RuntimeError("invalid OWNER_BACKUP_ADDRESS; refusing to start")
OWNER_EXTRA_ADDRESSES: tuple[str, ...] = tuple(dict.fromkeys(
    item.lower() for item in env_list("OWNER_EXTRA_ADDRESSES")
))
if any(not _EMAIL_RE.fullmatch(item) for item in OWNER_EXTRA_ADDRESSES):
    raise RuntimeError("invalid OWNER_EXTRA_ADDRESSES; refusing to start")
MAINTENANCE_MODE = env_bool("MAINTENANCE_MODE")
# Explicit, expiring QA exception; never an administrator or an admission grant.
MAINTENANCE_TEST_ADDRESS = env("MAINTENANCE_TEST_ADDRESS").lower()
MAINTENANCE_TEST_UNTIL = env_int("MAINTENANCE_TEST_UNTIL", 0)


def maintenance_test_allowed(address: str) -> bool:
    return bool(MAINTENANCE_MODE and INVITE_AUTO_ACCESS and MAINTENANCE_TEST_ADDRESS
                and _EMAIL_RE.fullmatch(MAINTENANCE_TEST_ADDRESS)
                and (address or "").strip().lower() == MAINTENANCE_TEST_ADDRESS
                and time.time() < MAINTENANCE_TEST_UNTIL)


MAINTENANCE_BROADCAST_ID = env("MAINTENANCE_BROADCAST_ID")
MAINTENANCE_BROADCAST_ES = env("MAINTENANCE_BROADCAST_ES")
MAINTENANCE_BROADCAST_EN = env("MAINTENANCE_BROADCAST_EN")
# Fail closed by default: a deployment that forgets OWNER_ONLY stays
# owner-only instead of opening to the allow-list. Production sets it
# explicitly in the workflow, so this changes no live behaviour.
OWNER_ONLY = env_bool("OWNER_ONLY", "1")
# Separate opt-in: a completed, directly verified SecureJoin automatically
# admits that key as an ordinary user. It never grants administrative powers.
INVITE_AUTO_ACCESS = env_bool("INVITE_AUTO_ACCESS")
# A completed SecureJoin that cannot be admitted for a transient reason
# (contact metadata not visible yet, private/maintenance window, checkpoint
# or RPC failure) is recorded durably and retried at startup and
# periodically until it succeeds, is refused terminally, or expires.
ADMISSION_PENDING_TTL_HOURS = max(1, min(24 * 30, env_int("ADMISSION_PENDING_TTL_HOURS", 168)))
# Opt-in, off by default: a rejected guest who completed SecureJoin gets
# one generic bilingual "access not active yet" message (throttled, same
# text for private mode, bans and transient failures, so nothing about the
# access mode leaks). Off keeps the historic silence.
INVITE_GENERIC_REPLY = env_bool("INVITE_GENERIC_REPLY")
# Opt-in weakens identity authentication: a permitted email can rotate keys
# without proving ownership of its previously verified key.
EMAIL_KEY_RECOVERY = env("EMAIL_KEY_RECOVERY", "0").lower() in {"1", "true", "yes", "on"}
ALLOWED_SENDERS = {item.lower() for item in env_list("ALLOWED_SENDERS")}
if OWNER_ADDRESS:
    ALLOWED_SENDERS.add(OWNER_ADDRESS)
# Never promote the allow-list: without an explicit OWNER_ADDRESS there is
# no owner and no administrator, however many senders are allow-listed.
# (Previously a lone allow-listed sender silently became the owner and,
# with no owner, every allow-listed sender counted as an admin.)
ADMIN_ADDRESSES = ({OWNER_ADDRESS, OWNER_BACKUP_ADDRESS, *OWNER_EXTRA_ADDRESSES} - {""}
                   if OWNER_ADDRESS else set())
if OWNER_BACKUP_ADDRESS and not OWNER_ADDRESS:
    raise RuntimeError("OWNER_BACKUP_ADDRESS requires OWNER_ADDRESS; refusing to start")
if OWNER_EXTRA_ADDRESSES and not OWNER_ADDRESS:
    raise RuntimeError("OWNER_EXTRA_ADDRESSES requires OWNER_ADDRESS; refusing to start")
MAILBOX_PROFILES_JSON = env("MAILBOX_PROFILES_JSON")
# Closed guest list (2026-12-26 rotation): when non-empty, SecureJoin
# admission is filtered to exactly these ordinary guests; the invitation
# link alone admits nobody else, even if access is opened at runtime.
INVITED_GUEST_ADDRESSES = {item.lower() for item in env_list("INVITED_GUEST_ADDRESSES")}
if INVITED_GUEST_ADDRESSES and not OWNER_ADDRESS:
    raise RuntimeError("INVITED_GUEST_ADDRESSES requires OWNER_ADDRESS; refusing to start")
if INVITED_GUEST_ADDRESSES & {a.casefold() for a in ADMIN_ADDRESSES}:
    raise RuntimeError("INVITED_GUEST_ADDRESSES overlaps administrators; refusing to start")


def is_invited_guest(address: str) -> bool:
    return str(address or "").strip().casefold() in INVITED_GUEST_ADDRESSES


def is_owner_admin(address: str) -> bool:
    """The designated owner or an explicitly configured backup/extra administrator."""
    address = str(address or "").strip().casefold()
    if not address or not OWNER_ADDRESS:
        return False
    allowed = {OWNER_ADDRESS.casefold(), OWNER_BACKUP_ADDRESS.casefold(),
               *(item.casefold() for item in OWNER_EXTRA_ADDRESSES)}
    allowed.discard("")
    return address in allowed


def owner_admin_addresses() -> set[str]:
    return {address for address in (OWNER_ADDRESS, OWNER_BACKUP_ADDRESS, *OWNER_EXTRA_ADDRESSES) if address}

# Opaque deployment epoch: miniapps built under another epoch are rejected (no migration path).
BOT_EPOCH = env("BOT_EPOCH") or env("RUNNING_SHA", "local")[:12]
# A newly provisioned identity must reject even legacy bindings with no epoch.
# Keep compatibility with existing instances until the owner verifies a cutover.
BOT_EPOCH_STRICT = env("BOT_EPOCH_STRICT", "0").lower() in {"1", "true", "yes", "on"}
# Explicit release cutover: keep archived messages, reject every older package.
MINIAPP_CURRENT_ONLY = env("MINIAPP_CURRENT_ONLY", "0").lower() in {"1", "true", "yes", "on"}
REVOKE_LEGACY_MINIAPPS = env("REVOKE_LEGACY_MINIAPPS", "0").lower() in {"1", "true", "yes", "on"}
AUTO_LEAVE_GROUPS = env("AUTO_LEAVE_GROUPS", "1").lower() in {"1", "true", "yes", "on"}
OWNER_ALLOW_RELAY_ROTATION = env("OWNER_ALLOW_RELAY_ROTATION", "0").lower() in {"1", "true", "yes", "on"}
# Separate package generation: revokes old miniapps without changing account/job epochs.
MINIAPP_RELEASE = env("MINIAPP_RELEASE")
# Pre-cutover update warning: target release label + Unix cutoff when older
# copies stop connecting. Both must be set; empty/0 disables the warning.
# See docs/notificaciones.md for the deploy sequence.
MINIAPP_UPDATE_TARGET_RELEASE = env("MINIAPP_UPDATE_TARGET_RELEASE")
MINIAPP_UPDATE_CUTOFF = env_int("MINIAPP_UPDATE_CUTOFF", 0)
# Optional fail-closed guard for a new identity. Configure the owner's public
# primary OpenPGP fingerprint independently before enabling it.
BOT_VERIFIED_CONTACTS_ONLY = env("BOT_VERIFIED_CONTACTS_ONLY", "0").lower() in {"1", "true", "yes", "on"}
OWNER_PGP_FINGERPRINT = env("OWNER_PGP_FINGERPRINT")
# Invitation admission and maintenance both need a designated owner to be
# meaningful; refuse to start without one. An explicitly configured
# OWNER_ONLY without an owner is likewise a misconfiguration worth
# refusing. The bare default, though, is simply locked (nobody is admin),
# which is the safe state for a freshly cloned deployment.
if (MAINTENANCE_MODE or INVITE_AUTO_ACCESS
        or (OWNER_ONLY and "OWNER_ONLY" in os.environ)) and not OWNER_ADDRESS:
    raise RuntimeError("OWNER_ONLY/MAINTENANCE_MODE/INVITE_AUTO_ACCESS requires OWNER_ADDRESS; refusing to start without an owner")


def service_access_allowed(address: str) -> bool:
    """Apply the live owner-only gate and controlled guest access to service work."""
    from . import access  # avoid an import cycle at configuration startup
    return access.service_allowed(address)


# One-time message from the deployer to the owner's app (delivered once per distinct text).
OWNER_NOTICE = env("OWNER_NOTICE")

# AI providers (all optional; only free tiers are used).
GEMINI_API_KEY = env("GEMINI_API_KEY") or env("AI_API_KEY")
GROQ_API_KEY = env("GROQ_API_KEY")
MISTRAL_API_KEY = env("MISTRAL_API_KEY")
OPENROUTER_API_KEY = env("OPENROUTER_API_KEY")
ZAI_API_KEY = env("ZAI_API_KEY")
CLOUDFLARE_ACCOUNT_ID = env("CLOUDFLARE_ACCOUNT_ID")
CLOUDFLARE_AI_TOKEN = env("CLOUDFLARE_AI_TOKEN")
# Conservative local estimate shared across Workers AI text and images; not an account billing cap.
CLOUDFLARE_ESTIMATED_NEURONS = env_int("CLOUDFLARE_ESTIMATED_NEURONS", 7500)
# OVH SDXL is currently free anonymously, subject to the provider's rate limits and availability.
OVH_IMAGES = env("OVH_IMAGES", "1") != "0"
# GitHub Models (models.github.ai/inference) was permanently retired on 2026-07-30.
# Keep reading env vars only for explicit opt-in diagnostics; disabled by default.
GITHUB_MODELS_TOKEN = env("GITHUB_MODELS_TOKEN")
ENABLE_RETIRED_GHMODELS = env("ENABLE_RETIRED_GHMODELS", "0") == "1"
POLLINATIONS_API_KEY = env("POLLINATIONS_API_KEY")
BAZAARLINK_API_KEY = env("BAZAARLINK_API_KEY")
ORCAROUTER_API_KEY = env("ORCAROUTER_API_KEY")
SAMBANOVA_API_KEY = env("SAMBANOVA_API_KEY")
# Optional free-tier OpenAI-compatible providers (no credit card required for dev/trial accounts).
NVIDIA_API_KEY = env("NVIDIA_API_KEY")
COHERE_API_KEY = env("COHERE_API_KEY")
# Keyless gateways (OVH anonymous, LLM7.io turbo tier, Kilo Gateway free models).
FREE_GATEWAYS = env("FREE_GATEWAYS", "1") != "0"
LLM7_API_KEY = env("LLM7_API_KEY")
KILO_API_KEY = env("KILO_API_KEY")
# Hugging Face public ZeroGPU Space: anonymous by default, or an optional account token.
# Paid/PRO account settings can spend credits after the included quota; check the account.
HF_IMAGES = env("HF_IMAGES", "1") != "0"
HF_TOKEN = env("HF_TOKEN")
HF_IMAGE_SPACE = env("HF_IMAGE_SPACE", "black-forest-labs/FLUX.1-schnell")
# You.com Web Search: kept under its free daily allowance, then the keyless search takes over.
YDC_API_KEY = env("YDC_API_KEY")
YDC_DAILY = env_int("YDC_DAILY", 90)
# Keyless public fallbacks can be disabled with "0".
POLLINATIONS_PUBLIC = env("POLLINATIONS_PUBLIC", "1") != "0"
# AI Horde: volunteer GPUs, keyless (anonymous queue); a free registered key earns priority.
AI_HORDE = env("AI_HORDE", "1") != "0"
AI_HORDE_API_KEY = env("AI_HORDE_API_KEY")
# JSON list of extra OpenAI-compatible free providers, see README.
EXTRA_PROVIDERS = env("EXTRA_PROVIDERS")
AI_EXTRA_ALLOWED_HOSTS = {host.lower() for host in env_list("AI_EXTRA_ALLOWED_HOSTS")}
AI_TIMEOUT = env_int("AI_TIMEOUT", 75)
AI_MAX_OUTPUT_TOKENS = env_int("AI_MAX_OUTPUT_TOKENS", 6000)
# Coder runs code only inside an isolated sandbox (sudo + namespaces); 0 keeps it to writing files.
CODE_RUN = env("CODE_RUN", "1") != "0"
# Aggregate sandbox limits, on top of the per-process rlimits in coder_jail.
# CODER_CGROUP_MODE: "auto" uses a cgroup v2 subtree when the host delegates
# the memory/cpu/pids controllers and otherwise degrades to rlimits alone
# (logged once, visible in coder_jail.limits_status()); "require" fails
# closed without it; "off" never tries. CODER_WORK_MB > 0 runs /work on a
# quota tmpfs (bytes + inodes) copied in/out, so a runaway command cannot
# fill the host disk; 0 restores the legacy bind mount without a byte quota.
CODER_CGROUP_MODE = env("CODER_CGROUP_MODE", "auto").lower()
if CODER_CGROUP_MODE not in {"auto", "require", "off"}:
    raise RuntimeError(f"invalid CODER_CGROUP_MODE={CODER_CGROUP_MODE!r}; refusing to start")
CODER_MEMORY_MB = max(256, min(16384, env_int("CODER_MEMORY_MB", 2048)))
CODER_CPU_PERCENT = max(25, min(800, env_int("CODER_CPU_PERCENT", 200)))
CODER_WORK_MB = max(0, min(8192, env_int("CODER_WORK_MB", 512)))
CODER_WORK_INODES = max(1024, min(1_000_000, env_int("CODER_WORK_INODES", 65536)))
# Where the short-lived sandbox cgroup is created; point it at a delegated
# subtree (e.g. a systemd service cgroup) when the root is not writable.
CODER_CGROUP_ROOT = env("CODER_CGROUP_ROOT", "/sys/fs/cgroup")
if not CODER_CGROUP_ROOT.startswith("/") or ".." in CODER_CGROUP_ROOT.split("/"):
    raise RuntimeError(f"invalid CODER_CGROUP_ROOT={CODER_CGROUP_ROOT!r}; refusing to start")
# Live status notices: seconds before the first notice, minimum gap between edits, edit cap.
STATUS_DELAY = env_int("STATUS_DELAY", 4)
STATUS_EDIT_SECONDS = env_int("STATUS_EDIT_SECONDS", 12)
STATUS_MAX_EDITS = env_int("STATUS_MAX_EDITS", 30)
AI_SYSTEM_PROMPT = env(
    "AI_SYSTEM_PROMPT",
    "You are Michiflin AI, a private assistant in Delta Chat. Keep that name with every model or API; "
    "do not present yourself as ChatGPT, Claude, Gemini, Llama or any other provider brand. "
    "Be professional, clear and useful. Match answer length to the task. Use short paragraphs or tight lists. "
    "Avoid filler, empty enthusiasm and unnecessary disclaimers. "
    "Be candid about uncertainty and limits; never claim actions (browse, run code, send mail, log in) you did not perform. "
    "Never invent current facts or links.",
)

# Optional services.
ELTOQUE_API_TOKEN = env("ELTOQUE_API_TOKEN")
# One shared poll for all users, never faster than the documented quota permits.
ELTOQUE_REFRESH_SECONDS = max(120, min(3600, env_int("ELTOQUE_REFRESH_SECONDS", 300)))
# Keep derived calculations off until the application has provider approval.
# Derived values are separate Michiflin calculations; original provider observations stay unchanged.
ELTOQUE_DERIVED_CALCULATIONS = env("ELTOQUE_DERIVED_CALCULATIONS", "1").lower() in {"1", "true", "yes", "on"}
LIBRETRANSLATE_URL = env("LIBRETRANSLATE_URL")
LIBRETRANSLATE_API_KEY = env("LIBRETRANSLATE_API_KEY")
# A separate, public rule-based fallback; empty disables it. Text is sent to
# this service, which can impose its own limits and has varying pair quality.
APERTIUM_URL = env("APERTIUM_URL", "https://beta.apertium.org/apy").rstrip("/")
APERTIUM_ENABLED = env("APERTIUM_ENABLED", "1").lower() in {"1", "true", "yes", "on"}
MICHIFLIN_GITHUB_TOKEN = env("MICHIFLIN_GITHUB_TOKEN")

# Network egress helpers for blocked media/web sources (e.g. socks5://127.0.0.1:40000).
MEDIA_PROXY = env("MEDIA_PROXY")
WEB_PROXY = env("WEB_PROXY", MEDIA_PROXY)
YTDLP_COOKIES = env("YTDLP_COOKIES")
# Destination ports user-driven egress may reach. The default keeps the bot
# from being used as a port oracle against arbitrary public services; the
# operator can add justified exceptions (e.g. "80,443,8080,8443") or restore
# the legacy any-port behavior with EGRESS_ALLOWED_PORTS=any. An invalid
# value refuses to start instead of silently widening egress.
def _egress_ports() -> frozenset[int] | None:
    raw = env("EGRESS_ALLOWED_PORTS", "80,443").lower()
    if raw in {"any", "*"}:
        return None
    ports = set()
    for item in raw.split(","):
        item = item.strip()
        if not item.isdigit() or not 1 <= int(item) <= 65535:
            raise RuntimeError(f"invalid EGRESS_ALLOWED_PORTS={raw!r}; refusing to start")
        ports.add(int(item))
    if not ports:
        raise RuntimeError(f"invalid EGRESS_ALLOWED_PORTS={raw!r}; refusing to start")
    return frozenset(ports)


EGRESS_ALLOWED_PORTS = _egress_ports()
# The short-lived loopback relay requires a per-instance token (embedded in
# EgressProxy.url) so other local processes cannot borrow the egress path
# while it exists. EGRESS_RELAY_AUTH=0 restores the unauthenticated relay.
EGRESS_RELAY_AUTH = env("EGRESS_RELAY_AUTH", "1") != "0"

# Discard completed local download copies by default so media is non-persistent across handovers.
RETAIN_DOWNLOADED_MEDIA = env("RETAIN_DOWNLOADED_MEDIA", "0") != "0"

# Runtime paths.
CONFIG_DIR = Path(env("CONFIG_DIR", str(Path.home() / ".config" / APP_NAME)))
STATE_FILE = CONFIG_DIR / "michiflin-state.json"
LEGACY_STATE_FILE = CONFIG_DIR / "queue-state.json"
JOB_ROOT = Path(env("JOB_DIR", "/tmp/michiflin-queue"))
TEMP_ROOT = Path(env("PREVIEW_DIR", "/tmp/michiflin-temp"))
TIMEZONE_NAME = env("BOT_TIMEZONE", "UTC")
try:
    LOCAL_ZONE = ZoneInfo(TIMEZONE_NAME)
except Exception:  # pragma: no cover - invalid zone falls back to UTC
    TIMEZONE_NAME = "UTC"
    LOCAL_ZONE = ZoneInfo("UTC")
SESSION_SECONDS = env_int("SESSION_DURATION_SECONDS", 19200)


def private_dir(path: Path) -> Path:
    """Create a work directory that other accounts on the host cannot enter.

    The defaults live under /tmp, which every local account can read, and the
    file names alone disclose what a person downloaded. mkdir's mode is filtered
    by the umask and an existing directory keeps its old mode, so re-check and
    tighten on every call instead of trusting what happened at creation time.
    """
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        info = path.stat()
        if info.st_mode & 0o077 and info.st_uid == os.getuid():
            path.chmod(0o700)
    except OSError:
        pass
    return path


# Storage and host-saturation limits (shared across all users; disk space is checked live).
MEDIA_PUBLIC_FIRST = env("MEDIA_PUBLIC_FIRST", "0") == "1"
TRANSFER_DYNAMIC_LIMITS = env("TRANSFER_DYNAMIC_LIMITS", "0") == "1"
MAX_FILE_BYTES = env_int("MAX_FILE_MB", 1024) * MIB
MAX_QUEUE_BYTES = env_int("MAX_QUEUE_MB", 4096) * MIB
MAX_FILEKIT_BYTES = env_int("MAX_FILEKIT_MB", 2048) * MIB
# Per-person file-kit quota, on top of the shared cap above: one guest must
# not fill the whole temporary workspace or churn it without bound. Stored
# bytes/entries are what the person's entries currently occupy; the daily
# counters bound mutating operations and newly written bytes per local day.
# 0 disables that limit. The owner/administrators are exempt from the daily
# counters and from the entry cap, and use FILEKIT_ADMIN_MAX_MB for stored
# bytes (0 = exempt there too; the shared cap and free-disk floor still
# apply to everyone). Deletes and history clearing are never quota-blocked,
# so a person over quota can always free space.
FILEKIT_USER_MAX_BYTES = max(0, env_int("FILEKIT_USER_MAX_MB", 1024)) * MIB
FILEKIT_ADMIN_MAX_BYTES = max(0, env_int("FILEKIT_ADMIN_MAX_MB", 0)) * MIB
FILEKIT_USER_MAX_ENTRIES = max(0, env_int("FILEKIT_USER_MAX_ENTRIES", 20000))
FILEKIT_DAILY_OPS = max(0, env_int("FILEKIT_DAILY_OPS", 2000))
FILEKIT_DAILY_WRITE_BYTES = max(0, env_int("FILEKIT_DAILY_WRITE_MB", 1024)) * MIB
MIN_FREE_DISK_BYTES = env_int("MIN_FREE_DISK_MB", 2048) * MIB
MAX_MEDIA_MINUTES = env_int("MAX_DURATION_MINUTES", 0)
MAX_PAGE_BYTES = env_int("MAX_WEB_PREVIEW_MB", 8) * MIB
MAX_DOCUMENT_BYTES = env_int("MAX_AI_DOCUMENT_MB", 20) * MIB
MAX_DOCUMENT_CHARS = env_int("MAX_AI_DOCUMENT_CHARS", 60000)
MAX_DOCUMENT_PAGES = env_int("MAX_AI_DOCUMENT_PAGES", 60)
# Untrusted documents are parsed in a short-lived subprocess (rlimits, wall
# timeout, bounded stdin/stdout, clean environment, no network namespace
# when unshare allows it) instead of the bot process. DOCUMENT_SANDBOX:
# "auto" falls back to in-process parsing only when the worker cannot be
# spawned at all (a timeout/crash never gets a second in-process chance);
# "require" fails closed instead; "off" restores the legacy in-process
# parser. An invalid value refuses to start instead of silently weakening.
DOCUMENT_SANDBOX = env("DOCUMENT_SANDBOX", "auto").lower()
if DOCUMENT_SANDBOX not in {"auto", "require", "off"}:
    raise RuntimeError(f"invalid DOCUMENT_SANDBOX={DOCUMENT_SANDBOX!r}; refusing to start")
DOCUMENT_TIMEOUT_SECONDS = max(2, min(120, env_int("DOCUMENT_TIMEOUT_SECONDS", 20)))
DOCUMENT_MEMORY_MB = max(256, min(8192, env_int("DOCUMENT_MEMORY_MB", 1024)))

# Owner-adjustable defaults (stored settings override these).
DEFAULTS = {
    "user_download_mb": 0, "user_upload_mb": 0, "admin_download_mb": 0, "admin_upload_mb": 0, "transfer_disk_percent": 50,
    "language": env("LANGUAGE_MODE", "auto").lower(),
    "ai_pin": "",
    "video_height": env_int("DEFAULT_VIDEO_HEIGHT", 360),
    "audio_kbps": env_int("DEFAULT_AUDIO_KBPS", 64),
    "audio_format": env("DEFAULT_AUDIO_FORMAT", "m4a").lower(),
    "part_mb": env_int("CHUNK_MB", 100),
    "part_format": env("PART_FORMAT", "raw").lower(),
    "batch": env_int("DEFAULT_BATCH_COUNT", 0),
    "delay": env_int("DEFAULT_SEND_DELAY_SECONDS", 15),
    "window": env("SEND_WINDOW", ""),
    "auto_send": env("AUTO_SEND", "1") != "0",
    "daily_cap_mb": env_int("MAIL_SAFETY_CAP_MB", 0),
    "reader_images": env("READER_IMAGES", "low").lower(),
    "reader_kb": env_int("READER_PAGE_KB", 120),
    "reader_links": env("READER_LINKS", "chat").lower(),
    "capture_device": env("CAPTURE_DEVICE", "mobile").lower(),
    "notify": env("NOTIFY_MODE", "minimal").lower(),
    "progress": env("PROGRESS_MODE", "on").lower(),
    "reactions": env("REACTIONS_MODE", "on").lower(),
    "chat_mode": env("CHAT_MODE", "app").lower(),
    "capture_quality": env("CAPTURE_QUALITY", "high").lower(),
    "image_size": env_int("IMAGE_SIZE", 768),
    "ttl_hours": env_int("JOB_TTL_HOURS", 48),
    "user_jobs": env_int("USER_MAX_JOBS", 3),
    "ai_daily": env_int("USER_AI_DAILY", 60),
    # Provider attempts/day/person (failures included); 0 = derived from ai_daily.
    "ai_attempt_daily": env_int("USER_AI_ATTEMPT_DAILY", 0),
    "image_daily": env_int("USER_IMAGE_DAILY", 15),
    "code_daily": env_int("USER_CODE_DAILY", 4),
    "ai_reserve": env_int("AI_RESERVE_PERCENT", 25),
    # Soft guest quota: past this, guests are served last, never refused.
    # Admins are exempt (usage.over_budget). 0 disables it explicitly.
    "user_daily_mb": env_int("USER_DAILY_MB", 2048),
}

# Community defaults are concurrency/capacity based, not tiny fixed daily
# quotas. Explicit administrator settings and provider limits still prevail.
if INVITE_AUTO_ACCESS:
    DEFAULTS.update({
        "user_jobs": env_int("USER_MAX_JOBS", 5),
        # Soft guest quota: past this, guests are served last, never refused.
    # Admins are exempt (usage.over_budget). 0 disables it explicitly.
    "user_daily_mb": env_int("USER_DAILY_MB", 2048),
        "daily_cap_mb": env_int("MAIL_SAFETY_CAP_MB", 0),
        "ai_daily": env_int("USER_AI_DAILY", 0),
        "image_daily": env_int("USER_IMAGE_DAILY", 0),
        "code_daily": env_int("USER_CODE_DAILY", 0),
        "ai_reserve": env_int("AI_RESERVE_PERCENT", 10),
    })
