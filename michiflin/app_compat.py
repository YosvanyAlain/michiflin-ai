"""Fail-closed compatibility for exact previously shipped WebXDC packages.

The oldest non-retired sources retain exact source verification. Later packages
use independently calculated, pinned fingerprints for the deployed epoch so
retired theme implementations do not need to remain in this source tree.
Unknown epochs and modified manifests fail closed.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path

_PREVIOUS = Path(__file__).resolve().parent / "compat" / "618c355"
_REPLACED = {"index.html", "app.css", "app.js", "brands.js", "coder.js", "core.js", "i18n.js", "live.js"}
_RECENT = Path(__file__).resolve().parent / "compat" / "58a0657"
_RECENT_REPLACED = {"index.html", "app.css", "app.js", "brands.js", "coder.js", "core.js", "i18n.js", "live.js"}
_LATEST = Path(__file__).resolve().parent / "compat" / "582d273"
_LATEST_REPLACED = {"index.html", "app.css", "app.js", "brands.js", "coder.js", "core.js", "i18n.js", "live.js"}
_PUBLISHED = Path(__file__).resolve().parent / "compat" / "e8a104c"
_PUBLISHED_REPLACED = {"index.html", "app.css", "app.js", "brands.js", "coder.js", "core.js", "i18n.js", "live.js"}
_AUDIT_BASE = Path(__file__).resolve().parent / "compat" / "ec7e67e"
_AUDIT_BASE_REPLACED = {"index.html", "app.css", "app.js", "core.js", "i18n.js"}

_PRE_REFRESH = Path(__file__).resolve().parent / "compat" / "pre-refresh"
_PRE_REFRESH_REPLACED = {'app.css', 'core.js', 'i18n.js', 'app.js', 'index.html'}


_KNOWN_BUILDS = Path(__file__).resolve().parent / "compat" / "known-builds.json"
_KNOWN_BUILDS_SHA256 = "282a177ae427159bb09e739bfe609ef9614a8d53b0d694c1ff30121cedcd7104"


def _registered_build(epoch: str, app_dir: str, files: tuple[str, ...], source_dir: Path, replaced: set[str], package: str) -> str:
    try:
        raw = _KNOWN_BUILDS.read_bytes()
        if hashlib.sha256(raw).hexdigest() != _KNOWN_BUILDS_SHA256:
            return ""
        registry = json.loads(raw)
        if registry.get("version") != 1:
            return ""
        entry = registry["packages"][package]
        manifest = (source_dir / "manifest.json").read_bytes()
        if hashlib.sha256(manifest).hexdigest() != entry["manifest_sha256"]:
            return ""
        expected = json.loads(manifest)
        if not isinstance(expected, dict) or not expected:
            return ""
        # The pinned registry identifies already-shipped bytes independently
        # of later edits to current UI files. The manifest itself stays pinned.
        build = entry["builds"].get(hashlib.sha256(epoch.encode()).hexdigest(), "")
        return build if isinstance(build, str) and len(build) == 10 and all(c in "0123456789abcdef" for c in build) else ""
    except (OSError, TypeError, ValueError, UnicodeError, KeyError, AttributeError):
        return ""


_PRIVATE_ARCHIVE_ROOT: Path | None = None


def configure_archive_root(path: Path | None) -> None:
    """Trusted startup only; optional old source bytes are owner-provisioned."""
    global _PRIVATE_ARCHIVE_ROOT
    _PRIVATE_ARCHIVE_ROOT = Path(path) if path is not None else None
    _cached_pinned_build.cache_clear()


def _archive_file(directory: Path, name: str) -> Path:
    local = directory / name
    if local.exists() or _PRIVATE_ARCHIVE_ROOT is None:
        return local
    # No user-supplied paths enter here; manifest paths must be packaged files.
    return _PRIVATE_ARCHIVE_ROOT / directory.name / name


def _uncached_pinned_build(epoch: str, app_dir: str, files: tuple[str, ...], source_dir: Path, replaced: set[str], release: str = "") -> str:
    try:
        expected = json.loads((source_dir / "manifest.json").read_text(encoding="utf-8"))
        if not isinstance(expected, dict) or not expected or not set(expected) <= set(files):
            return ""
        digest = hashlib.sha256()
        digest.update(f"epoch:{epoch}".encode())
        if release:
            digest.update(f"miniapp-release:{release}".encode())
        for name in files:
            if name not in expected:
                continue  # added by a later package, never part of this one
            source = _archive_file(source_dir, name) if name in replaced else Path(app_dir) / name
            data = source.read_bytes()
            if hashlib.sha256(data).hexdigest() != expected[name]:
                return ""
            digest.update(name.encode() + data)
        return digest.hexdigest()[:10]
    except (OSError, TypeError, ValueError, UnicodeError, KeyError):
        return ""


def _pinned_build(epoch: str, app_dir: str, files: tuple[str, ...], source_dir: Path, replaced: set[str], release: str = "") -> str:
    try:
        manifest = source_dir / "manifest.json"
        expected = json.loads(manifest.read_text())
        paths = [manifest] + [(_archive_file(source_dir, name) if name in replaced else Path(app_dir) / name) for name in expected]
        signature = tuple((str(path), path.stat().st_mtime_ns, path.stat().st_size) for path in paths)
        return _cached_pinned_build(epoch, app_dir, files, source_dir, frozenset(replaced), release, signature)
    except (OSError, ValueError, TypeError, KeyError):
        return ""


@lru_cache(maxsize=16)
def _cached_pinned_build(epoch, app_dir, files, source_dir, replaced, release, signature):
    return _uncached_pinned_build(epoch, app_dir, files, source_dir, replaced, release)


def previous_build(epoch: str, app_dir: str, files: tuple[str, ...]) -> str:
    """The exact 618c355 package, or an empty string when it cannot be verified."""
    return _pinned_build(epoch, app_dir, files, _PREVIOUS, _REPLACED)


def recent_build(epoch: str, app_dir: str, files: tuple[str, ...]) -> str:
    """The exact 58a0657 package, or an empty string when it cannot be verified."""
    return _pinned_build(epoch, app_dir, files, _RECENT, _RECENT_REPLACED)


def latest_build(epoch: str, app_dir: str, files: tuple[str, ...]) -> str:
    """The exact 582d273 package, or empty when it cannot be verified."""
    return _pinned_build(epoch, app_dir, files, _LATEST, _LATEST_REPLACED)


def published_build(epoch: str, app_dir: str, files: tuple[str, ...]) -> str:
    """The exact e8a104c package, or empty when it cannot be verified."""
    return _registered_build(epoch, app_dir, files, _PUBLISHED, _PUBLISHED_REPLACED, "e8a104c")


def audit_base_build(epoch: str, app_dir: str, files: tuple[str, ...]) -> str:
    """Preserve the exact package shipped before the local QA corrections."""
    return _registered_build(epoch, app_dir, files, _AUDIT_BASE, _AUDIT_BASE_REPLACED, "ec7e67e")


def pre_refresh_build(epoch: str, app_dir: str, files: tuple[str, ...]) -> str:
    """Recognize the unmodified package already in the owner's chat. Never served anew."""
    return _registered_build(epoch, app_dir, files, _PRE_REFRESH, _PRE_REFRESH_REPLACED, "pre-refresh")


_MOBILE_BEFORE = Path(__file__).resolve().parent / "compat" / "mobile-before"
_MOBILE_REPLACED = {"index.html", "app.css", "app.js", "brands.js", "coder.js", "core.js", "i18n.js", "live.js"}


def mobile_previous_build(epoch: str, app_dir: str, files: tuple[str, ...]) -> str:
    """Keep the owner's existing app working while the mobile refresh is installed."""
    return _pinned_build(epoch, app_dir, files, _MOBILE_BEFORE, _MOBILE_REPLACED)


_POLISH_BEFORE = Path(__file__).resolve().parent / "compat" / "polish-before"
_POLISH_REPLACED = {"i18n.js", "index.html", "app.css", "app.js", "core.js", "brands.js", "books.js", "utilities.js", "live.js"}


def polish_previous_build(epoch: str, app_dir: str, files: tuple[str, ...]) -> str:
    """The exact mobile/library app already delivered, never shipped anew."""
    return _pinned_build(epoch, app_dir, files, _POLISH_BEFORE, _POLISH_REPLACED)


def community_previous_build(epoch: str, release: str, app_dir: str, files: tuple[str, ...]) -> str:
    """Exact pre-community package remains usable; never re-admit older retired apps."""
    directory = Path(__file__).resolve().parent / "compat" / "community-before"
    try:
        if hashlib.sha256((directory / "manifest.json").read_bytes()).hexdigest() != "e19445e21551c01c78855a8fa19299ce5e0f868a9fe92e75ef5ecb9feaa35178":
            return ""
    except OSError:
        return ""
    # Live changed in the integrated package too. Use the archived, manifest-
    # verified bytes only when optional compatibility is explicitly enabled;
    # MINIAPP_CURRENT_ONLY still rejects every previous build in miniapp.py.
    return _pinned_build(epoch, app_dir, files, directory, {"index.html", "app.css", "app.js", "i18n.js", "core.js", "books.js", "live.js"}, release)


def shipped_ui_build(epoch: str, release: str, value: str) -> bool:
    """Exact recent release hashes only; never grants a chat or a revoked identity."""
    try:
        raw = (Path(__file__).resolve().parent / "compat" / "ui-release-builds.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != "7d9cb4058b5288ba22afb68ed4ae0d8e94dda4f8584023e7a628b64ce7875f04":
            return False
        record = json.loads(raw)
        return (hashlib.sha256(epoch.encode()).hexdigest() == record['epoch_sha256']
                and release == record['release'] and value in record['builds'])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def stable_v19_build(epoch: str, app_dir: str, files: tuple[str, ...]) -> str:
    """Reviewed baseline, independent of future backend/release labels."""
    source = Path(__file__).resolve().parent / "compat" / "stable-v19"
    return _pinned_build(epoch, app_dir, files, source,
                         {"i18n/es.js", "i18n/en.js", "styles/community.css", "app.js", "app.css", "views/community.js", "components/changelog.js", "notifications.js", "books.js", "views/help.js", "utilities.js", "live.js", "core.js"},
                         "international-v19")


def community_v19_build(epoch: str, app_dir: str, files: tuple[str, ...]) -> str:
    """Exact international-v19 community package shipped 2026-12-24.

    Admitted only while MINIAPP_CURRENT_ONLY is off (the announced
    update-notice window); closing the window retires it with the rest.
    icon.png carries the packaged icon-compact bytes, as shipped.
    """
    source = Path(__file__).resolve().parent / "compat" / "community-v19"
    return _pinned_build(epoch, app_dir, files, source,
                         {"app.js", "books.js", "components/changelog.js",
                          "core.js", "icon.png", "index.html",
                          "styles/wave7.css", "views/help-catalog.js",
                          "views/help.js"},
                         "international-v19")


def prism_v20_build(epoch: str, app_dir: str, files: tuple[str, ...]) -> str:
    """Exact international-v20 Prism package shipped 2026-12-24.

    Admitted only while MINIAPP_CURRENT_ONLY is off (the announced
    update-notice window); closing the window retires it with the rest.
    icon.png carries the packaged icon-compact bytes, as shipped.
    """
    source = Path(__file__).resolve().parent / "compat" / "prism-v20"
    return _pinned_build(epoch, app_dir, files, source,
                         {"books.js", "components/changelog.js", "core.js",
                          "icon.png", "styles/prism.css",
                          "views/help-catalog.js"},
                         "international-v20")
