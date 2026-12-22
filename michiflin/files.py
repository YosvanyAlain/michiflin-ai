"""Direct-link inspection: resolve share pages, probe size/resume support, detect real file type."""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import secrets
import shutil
import tempfile
import time
from dataclasses import dataclass, asdict
from email.message import Message
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, unquote, urlparse

import requests

from . import net
from .config import MIB
from .util import clean_filename, tr

# (signature check, extension, mime, Spanish description, English description)
KINDS: dict[str, tuple[str, str, str]] = {
    "pdf": ("application/pdf", "Documento PDF", "PDF document"),
    "zip": ("application/zip", "Archivo comprimido ZIP", "ZIP archive"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "Documento de Word", "Word document"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "Hoja de cálculo de Excel", "Excel spreadsheet"),
    "pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "Presentación de PowerPoint", "PowerPoint presentation"),
    "odt": ("application/vnd.oasis.opendocument.text", "Documento OpenDocument", "OpenDocument text"),
    "epub": ("application/epub+zip", "Libro electrónico EPUB", "EPUB e-book"),
    "xdc": ("application/zip", "Mini app de Delta Chat (.xdc)", "Delta Chat mini app (.xdc)"),
    "apk": ("application/vnd.android.package-archive", "Aplicación Android (APK)", "Android app (APK)"),
    "xapk": ("application/zip", "Paquete Android XAPK/APKS", "Android XAPK/APKS bundle"),
    "jar": ("application/java-archive", "Archivo Java (JAR)", "Java archive (JAR)"),
    "rar": ("application/vnd.rar", "Archivo comprimido RAR", "RAR archive"),
    "7z": ("application/x-7z-compressed", "Archivo comprimido 7-Zip", "7-Zip archive"),
    "gz": ("application/gzip", "Archivo comprimido GZIP", "GZIP archive"),
    "bz2": ("application/x-bzip2", "Archivo comprimido BZIP2", "BZIP2 archive"),
    "xz": ("application/x-xz", "Archivo comprimido XZ", "XZ archive"),
    "zst": ("application/zstd", "Archivo comprimido Zstandard", "Zstandard archive"),
    "tar": ("application/x-tar", "Archivo TAR", "TAR archive"),
    "exe": ("application/vnd.microsoft.portable-executable", "Programa de Windows (EXE)", "Windows program (EXE)"),
    "msi": ("application/x-msi", "Instalador de Windows (MSI)", "Windows installer (MSI)"),
    "doc": ("application/msword", "Documento de Office antiguo (DOC/XLS/PPT)", "Legacy Office document"),
    "elf": ("application/x-executable", "Ejecutable de Linux (ELF)", "Linux executable (ELF)"),
    "deb": ("application/vnd.debian.binary-package", "Paquete Debian (DEB)", "Debian package (DEB)"),
    "iso": ("application/x-iso9660-image", "Imagen de disco ISO", "ISO disk image"),
    "dmg": ("application/x-apple-diskimage", "Imagen de disco macOS (DMG)", "macOS disk image (DMG)"),
    "png": ("image/png", "Imagen PNG", "PNG image"),
    "jpg": ("image/jpeg", "Imagen JPEG", "JPEG image"),
    "gif": ("image/gif", "Imagen GIF", "GIF image"),
    "webp": ("image/webp", "Imagen WebP", "WebP image"),
    "bmp": ("image/bmp", "Imagen BMP", "BMP image"),
    "ico": ("image/x-icon", "Icono", "Icon"),
    "svg": ("image/svg+xml", "Imagen vectorial SVG", "SVG vector image"),
    "heic": ("image/heic", "Imagen HEIC", "HEIC image"),
    "mp4": ("video/mp4", "Video MP4", "MP4 video"),
    "m4a": ("audio/mp4", "Audio M4A", "M4A audio"),
    "mov": ("video/quicktime", "Video QuickTime (MOV)", "QuickTime video (MOV)"),
    "3gp": ("video/3gpp", "Video 3GP", "3GP video"),
    "mkv": ("video/x-matroska", "Video Matroska (MKV)", "Matroska video (MKV)"),
    "webm": ("video/webm", "Video WebM", "WebM video"),
    "avi": ("video/x-msvideo", "Video AVI", "AVI video"),
    "flv": ("video/x-flv", "Video FLV", "FLV video"),
    "ts": ("video/mp2t", "Video MPEG-TS", "MPEG-TS video"),
    "mp3": ("audio/mpeg", "Audio MP3", "MP3 audio"),
    "ogg": ("audio/ogg", "Audio OGG", "OGG audio"),
    "opus": ("audio/opus", "Audio Opus", "Opus audio"),
    "flac": ("audio/flac", "Audio FLAC", "FLAC audio"),
    "wav": ("audio/wav", "Audio WAV", "WAV audio"),
    "aac": ("audio/aac", "Audio AAC", "AAC audio"),
    "mid": ("audio/midi", "MIDI", "MIDI"),
    "sqlite": ("application/vnd.sqlite3", "Base de datos SQLite", "SQLite database"),
    "rtf": ("application/rtf", "Documento RTF", "RTF document"),
    "ttf": ("font/ttf", "Fuente TrueType", "TrueType font"),
    "otf": ("font/otf", "Fuente OpenType", "OpenType font"),
    "woff2": ("font/woff2", "Fuente WOFF2", "WOFF2 font"),
    "json": ("application/json", "Datos JSON", "JSON data"),
    "xml": ("application/xml", "Documento XML", "XML document"),
    "csv": ("text/csv", "Tabla CSV", "CSV table"),
    "txt": ("text/plain", "Texto", "Text"),
    "html": ("text/html", "Página web", "Web page"),
    "torrent": ("application/x-bittorrent", "Archivo torrent", "Torrent file"),
    "bin": ("application/octet-stream", "Archivo binario", "Binary file"),
}
EXTENSION_ALIASES = {"jpeg": "jpg", "htm": "html", "tgz": "gz", "oga": "ogg", "m4v": "mp4", "midi": "mid", "xls": "doc", "ppt": "doc", "apks": "xapk"}


def _zip_kind(head: bytes, hint: str) -> str:
    if b"[Content_Types].xml" in head or b"word/" in head or b"xl/" in head or b"ppt/" in head:
        for marker, kind in ((b"word/", "docx"), (b"xl/", "xlsx"), (b"ppt/", "pptx")):
            if marker in head:
                return kind
        return hint if hint in {"docx", "xlsx", "pptx"} else "docx"
    if b"mimetypeapplication/epub+zip" in head:
        return "epub"
    if b"mimetypeapplication/vnd.oasis.opendocument" in head:
        return "odt"
    if b"AndroidManifest.xml" in head or b"classes.dex" in head or hint == "apk":
        return "apk"
    if hint in {"xdc", "xapk", "jar", "apk", "docx", "xlsx", "pptx", "epub", "odt"}:
        return hint
    if b"manifest.toml" in head and b"index.html" in head:
        return "xdc"
    if b"META-INF/MANIFEST.MF" in head:
        return "jar"
    return "zip"


def sniff(head: bytes, hint: str = "") -> str:
    """Return a key of KINDS from the first bytes; hint is the name-derived extension."""
    hint = EXTENSION_ALIASES.get(hint, hint)
    if not head:
        return hint if hint in KINDS else "bin"
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK\x03\x04") or head.startswith(b"PK\x05\x06"):
        return _zip_kind(head, hint)
    checks = [
        (b"Rar!\x1a\x07", "rar"), (b"7z\xbc\xaf\x27\x1c", "7z"), (b"\x1f\x8b", "gz"), (b"BZh", "bz2"),
        (b"\xfd7zXZ\x00", "xz"), (b"\x28\xb5\x2f\xfd", "zst"), (b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpg"),
        (b"GIF8", "gif"), (b"BM", "bmp"), (b"\x00\x00\x01\x00", "ico"), (b"ID3", "mp3"), (b"fLaC", "flac"),
        (b"MThd", "mid"), (b"FLV", "flv"), (b"SQLite format 3", "sqlite"), (b"{\\rtf", "rtf"),
        (b"\x7fELF", "elf"), (b"!<arch>\ndebian", "deb"), (b"d8:announce", "torrent"), (b"wOF2", "woff2"),
        (b"\x00\x01\x00\x00\x00", "ttf"), (b"OTTO", "otf"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "doc"),
        (b"MZ", "exe"),
    ]
    for signature, kind in checks:
        if head.startswith(signature):
            if kind == "doc" and hint == "msi":
                return "msi"
            if kind == "bmp" and hint != "bmp" and len(head) > 14 and head[6:10] != b"\x00\x00\x00\x00":
                continue
            if kind == "ico" and hint != "ico":
                continue
            return kind
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head[:4] == b"RIFF" and head[8:11] == b"AVI":
        return "avi"
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in {b"M4A ", b"M4B ", b"M4P "}:
            return "m4a"
        if brand.startswith(b"qt"):
            return "mov"
        if brand.startswith(b"3g"):
            return "3gp"
        if brand in {b"heic", b"heix", b"mif1", b"msf1"}:
            return "heic"
        return "mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm" if b"webm" in head[:64] else "mkv"
    if head.startswith(b"OggS"):
        return "opus" if b"OpusHead" in head[:80] else "ogg"
    if head[:2] in {b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"}:
        return "mp3"
    if head[:2] in {b"\xff\xf1", b"\xff\xf9"}:
        return "aac"
    if head[0:1] == b"\x47" and len(head) > 188 and head[188:189] == b"\x47":
        return "ts"
    if len(head) > 262 and head[257:262] == b"ustar":
        return "tar"
    if head.startswith(b"koly") or hint == "dmg":
        return "dmg" if hint == "dmg" else "bin"
    text = head[:2048].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if text.startswith((b"<!doctype html", b"<html", b"<head", b"<!--")) or b"<html" in text[:512]:
        return "html"
    if text.startswith(b"<svg") or (text.startswith(b"<?xml") and b"<svg" in text):
        return "svg"
    if text.startswith(b"<?xml"):
        return "xml"
    if text[:1] in {b"{", b"["} and hint in {"json", ""}:
        return "json"
    try:
        head[:4096].decode("utf-8")
        printable = b"\x00" not in head[:4096]
    except UnicodeDecodeError:
        printable = False
    if printable:
        return hint if hint in {"csv", "txt", "json", "xml", "svg", "srt", "md"} and hint in KINDS else "txt"
    if hint == "iso" or hint in KINDS:
        return hint
    return "bin"


def describe(kind: str, locale: str) -> str:
    entry = KINDS.get(kind, KINDS["bin"])
    return entry[2] if locale == "en" else entry[1]


@dataclass
class FileInfo:
    url: str
    final_url: str
    name: str
    ext: str
    mime: str
    kind: str
    size: int
    resumable: bool
    source: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Share-page resolvers.
# ---------------------------------------------------------------------------
class ProbeBlocked(ValueError):
    """A website rejected a cautious routing probe; do not try another path."""

    def __init__(self, code: str, final_url: str):
        super().__init__(code)
        self.final_url = final_url


def _check_probe_response(response: requests.Response, stop_on_block: bool) -> None:
    if stop_on_block and response.status_code in {401, 403, 429, 451, 503}:
        raise ProbeBlocked(f"http_{response.status_code}", str(response.url or ""))


def _drive(url: str) -> str:
    match = re.search(r"/file/d/([\w-]{10,})", url) or re.search(r"[?&]id=([\w-]{10,})", url)
    return f"https://drive.usercontent.google.com/download?id={match.group(1)}&export=download&confirm=t" if match else url


def _dropbox(url: str) -> str:
    url = re.sub(r"([?&])dl=0", r"\1dl=1", url)
    return url if "dl=1" in url or "raw=1" in url else url + ("&" if "?" in url else "?") + "dl=1"


def _mediafire(url: str, *, stop_on_block: bool = False) -> str:
    response = net.fetch(url, timeout=(15, 30), retry_blocked=not stop_on_block, stream=True)
    try:
        _check_probe_response(response, stop_on_block)
        if stop_on_block:
            # A cautious routing probe must not download an unbounded share
            # page before it can recognize a verification challenge.
            from . import reader
            prefix = bytearray()
            for chunk in response.iter_content(chunk_size=16384):
                if chunk:
                    prefix.extend(chunk[:200_000 - len(prefix)])
                if len(prefix) >= 200_000:
                    break
            text = reader.decode_page(bytes(prefix), response.headers.get("Content-Type", ""))
            if reader._challenge_markup(text):
                raise ProbeBlocked("challenge", str(response.url or ""))
        else:
            # Bounded read: a hostile or broken share page must not load an
            # unbounded body into RAM (the gateway budget is per-request).
            from . import reader
            text = reader.decode_page(net.read_limited(response, 1_000_000),
                                      response.headers.get("Content-Type", ""))
        match = re.search(r'href="(https://download\d*\.mediafire\.com/[^"]+)"', text) or re.search(r'"(https://download\d*\.mediafire\.com/[^"]+)"', text)
        return match.group(1) if match else url
    finally:
        response.close()


def _github(url: str) -> str:
    match = re.match(r"https://github\.com/([^/]+)/([^/]+)/blob/(.+)", url)
    return f"https://raw.githubusercontent.com/{match.group(1)}/{match.group(2)}/{match.group(3)}" if match else url


RESOLVERS: list[tuple[str, Callable[[str], str], str]] = [
    (r"(^|\.)drive\.google\.com$", _drive, "Google Drive"),
    (r"(^|\.)dropbox\.com$", _dropbox, "Dropbox"),
    (r"(^|\.)mediafire\.com$", _mediafire, "MediaFire"),
    (r"^github\.com$", _github, "GitHub"),
]


def resolve(url: str, *, stop_on_block: bool = False) -> tuple[str, str]:
    host = (urlparse(url).hostname or "").lower()
    for pattern, function, label in RESOLVERS:
        if re.search(pattern, host):
            try:
                if function is _mediafire and stop_on_block:
                    return _mediafire(url, stop_on_block=True), label
                return function(url), label
            except ProbeBlocked:
                raise
            except (requests.RequestException, ValueError):
                return url, label
    return url, ""


def _disposition_name(header: str) -> str:
    if not header:
        return ""
    message = Message()
    message["content-disposition"] = header
    name = message.get_filename() or ""
    star = re.search(r"filename\*\s*=\s*(?:UTF-8|utf-8)''([^;]+)", header)
    if star:
        name = unquote(star.group(1))
    return name.strip().strip('"')


def probe(url: str, *, stop_on_block: bool = False, url_guard: Callable[[str], str] | None = None) -> FileInfo:
    """Fetch initial bytes; cautious web routing stops instead of retrying restrictions."""
    resolved, source = resolve(url, stop_on_block=stop_on_block)
    response = net.fetch(resolved, stream=True, headers={"Range": "bytes=0-65535", "Accept-Encoding": "identity"},
                         timeout=(15, 40), retry_blocked=not stop_on_block, url_guard=url_guard)
    try:
        _check_probe_response(response, stop_on_block)
        if response.status_code >= 400:
            raise ValueError(f"http_{response.status_code}")
        head = b""
        for chunk in response.iter_content(chunk_size=16384):
            head += chunk
            if len(head) >= 65536:
                break
        final_url = response.url
        content_range = response.headers.get("Content-Range", "")
        total = re.search(r"/(\d+)$", content_range)
        if response.status_code == 206 and total:
            size, resumable = int(total.group(1)), True
        else:
            size = int(response.headers.get("Content-Length") or 0) if response.status_code == 200 else 0
            resumable = response.headers.get("Accept-Ranges", "").lower() == "bytes"
        content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
        name = _disposition_name(response.headers.get("Content-Disposition", ""))
    finally:
        response.close()
    if not name:
        path_name = unquote(Path(urlparse(final_url).path).name) or unquote(Path(urlparse(resolved).path).name)
        query = parse_qs(urlparse(final_url).query)
        name = (query.get("filename") or query.get("file") or [path_name])[0]
    name = clean_filename(name, "archivo")
    hint = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    kind = sniff(head, hint)
    if stop_on_block and (kind == "html" or "html" in content_type):
        from . import reader
        if reader._challenge_markup(reader.decode_page(head, content_type)):
            raise ProbeBlocked("challenge", str(final_url or ""))
    if kind == "bin" and content_type:
        guessed = (mimetypes.guess_extension(content_type) or "").lstrip(".")
        kind = EXTENSION_ALIASES.get(guessed, guessed) if guessed in KINDS or EXTENSION_ALIASES.get(guessed) in KINDS else kind
    ext = hint if kind in {"bin", "txt"} and hint else kind
    if kind == "doc" and hint in {"xls", "ppt", "doc", "msi"}:
        ext = hint
    if kind == "xapk" and hint in {"xapk", "apks"}:
        ext = hint
    if kind == "gz" and name.lower().endswith(".tar.gz"):
        ext = "tar.gz"
    stem = name[: -(len(hint) + 1)] if hint and name.lower().endswith("." + hint) else name
    if name.lower().endswith(".tar.gz"):
        stem = name[:-7]
    final_name = clean_filename(f"{stem}.{ext}" if ext else stem, "archivo")
    mime = KINDS.get(kind, KINDS["bin"])[0] if kind not in {"bin", "txt"} else (content_type or KINDS.get(kind, KINDS["bin"])[0])
    return FileInfo(url, final_url, final_name, ext, mime, kind, size, resumable, source)


def card(info: FileInfo, locale: str, part_mb: int) -> list[str]:
    from .util import human_size, unlinked, host_of

    parts = max(1, -(-info.size // (part_mb * MIB))) if info.size else 0
    lines = [
        f"📦 {info.name}",
        f"{describe(info.kind, locale)} · .{info.ext or '?'} · {info.mime}",
        tr(locale, f"Tamaño: {human_size(info.size)}" + (f" ({info.size:,} B)".replace(",", ".") if info.size else " (desconocido)"),
           f"Size: {human_size(info.size)}" + (f" ({info.size:,} B)" if info.size else " (unknown)")),
        tr(locale, f"Origen: {info.source or unlinked(host_of(info.final_url))} · {'reanudable' if info.resumable else 'sin reanudación'}",
           f"Source: {info.source or unlinked(host_of(info.final_url))} · {'resumable' if info.resumable else 'not resumable'}"),
    ]
    if parts > 1:
        lines.append(tr(locale, f"Se enviará en {parts} partes de {part_mb} MB.", f"Will be sent in {parts} parts of {part_mb} MB."))
    elif info.size:
        lines.append(tr(locale, "Se enviará en un solo mensaje.", "Will be sent as a single message."))
    return lines


def _strong_etag(value: str) -> str:
    """Return only a syntactically valid strong HTTP ETag, never a weak validator."""
    tag = str(value or "").strip()
    return tag if len(tag) <= 512 and re.fullmatch(r'"[\x21\x23-\x7e\x80-\xff]*"', tag) else ""


def _resume_metadata_path(target: Path) -> Path:
    return target.with_name(target.name + ".resume.json")


def _save_resume_metadata(target: Path, url: str, etag: str) -> None:
    """Store an opaque URL digest and validator, atomically and without secrets in logs."""
    path = _resume_metadata_path(target)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("source_preservation")
    body = {"version": 1, "url_sha256": hashlib.sha256(url.encode("utf-8")).hexdigest(), "etag": _strong_etag(etag)}
    temporary = ""
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, prefix=".resume-", delete=False) as handle:
            temporary = handle.name
            json.dump(body, handle, separators=(",", ":"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def _load_resume_metadata(target: Path, url: str) -> dict[str, str] | None:
    path = _resume_metadata_path(target)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("source_preservation")
    if not path.exists():
        return None  # partial made by an older version
    try:
        if path.stat().st_size > 4096:
            raise ValueError("metadata")
        data = json.loads(path.read_text(encoding="utf-8"))
        if (not isinstance(data, dict) or data.get("version") != 1
                or data.get("url_sha256") != hashlib.sha256(url.encode("utf-8")).hexdigest()
                or not isinstance(data.get("etag"), str)):
            raise ValueError("metadata")
        etag = data["etag"]
        if etag and not _strong_etag(etag):
            raise ValueError("metadata")
        return {"etag": etag}
    except (OSError, TypeError, ValueError, UnicodeError):
        raise ValueError("source_preservation") from None


def download(url: str, target: Path, size: int, resumable: bool, progress: Callable[[int], None] | None = None,
             stop: Callable[[], bool] | None = None, max_bytes: int = 0,
             integrity: Callable[[str], None] | None = None, min_free_bytes: int = 0,
             url_guard: Callable[[str], str] | None = None) -> int:
    """Download with guarded HTTP Range resumption; return the final byte count.

    Strong ETags are saved before writing and used with If-Range. Legacy or
    validator-less partials can still resume, but are explicitly reported as
    unverified: a dishonest or validator-less server can change the source.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    attempts = 0
    while True:
        if stop and stop():
            raise InterruptedError()
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError("source_preservation")
        done = target.stat().st_size if target.exists() else 0
        metadata = _load_resume_metadata(target, url) if done else None
        if size and done == size:
            if resumable and not (metadata and metadata["etag"]) and integrity:
                integrity("range_unverified")
            return done
        if size and done > size:
            raise ValueError("source_changed")
        headers = {"Accept-Encoding": "identity"}
        if done and resumable:
            headers["Range"] = f"bytes={done}-"
            if metadata and metadata["etag"]:
                headers["If-Range"] = metadata["etag"]
        elif done:
            # A server without Range support cannot resume this file. Preserve
            # the old bytes under a fresh name until a new download succeeds.
            old = target.with_name(target.name + ".previous-" + secrets.token_hex(8))
            os.link(target, old)
            target.unlink()
            done, metadata = 0, None
        try:
            response = net.fetch(url, stream=True, headers=headers, timeout=(20, 90), url_guard=url_guard)
            try:
                if stop and stop():
                    raise InterruptedError()
                response_headers = getattr(response, "headers", {})
                raw_etag = str(response_headers.get("ETag", "") or "").strip()
                observed_etag = _strong_etag(raw_etag)
                if metadata and metadata["etag"] and raw_etag and raw_etag != metadata["etag"]:
                    raise ValueError("source_changed")
                if response.status_code == 416 and done:
                    match = re.fullmatch(r"bytes\s+\*/(\d+)", str(response_headers.get("Content-Range", "")), re.I)
                    if not match or int(match.group(1)) != done or (size and size != done):
                        raise ValueError("range_invalid")
                    return done
                if response.status_code >= 400:
                    raise ValueError(f"http_{response.status_code}")
                if response.status_code not in {200, 206}:
                    raise ValueError("range_invalid")
                if done and response.status_code != 206:
                    # If-Range can return 200 when the object changed; never
                    # truncate the partial or join bytes from different versions.
                    raise ValueError("source_changed")
                length = 0
                if response.status_code == 206:
                    match = re.fullmatch(r"bytes\s+(\d+)-(\d+)/(\d+|\*)", str(response_headers.get("Content-Range", "")), re.I)
                    if not match:
                        raise ValueError("range_invalid")
                    start, end = int(match.group(1)), int(match.group(2))
                    total = int(match.group(3)) if match.group(3) != "*" else 0
                    if start != done or end < start or (total and end >= total) or (size and total and size != total):
                        raise ValueError("range_invalid")
                    if not total and not size:
                        raise ValueError("range_invalid")
                    length = end - start + 1
                    if not size and total:
                        size = total
                    if done and not (metadata and metadata["etag"]) and integrity:
                        integrity("range_unverified")
                elif response.status_code == 200 and not done:
                    declared = str(response_headers.get("Content-Length", ""))
                    if declared.isdigit():
                        if size and int(declared) != size:
                            raise ValueError("source_changed")
                        if not size:
                            size = int(declared)
                if not done:
                    # Persist the identity before writing even the first block.
                    _save_resume_metadata(target, url, observed_etag)
                mode = "ab" if done else "wb"
                received, last = 0, time.monotonic()
                with target.open(mode) as handle:
                    for chunk in response.iter_content(chunk_size=256 * 1024):
                        if stop and stop():
                            raise InterruptedError()
                        if not chunk:
                            continue
                        if length and received + len(chunk) > length:
                            raise ValueError("range_invalid")
                        if size and done + len(chunk) > size:
                            raise ValueError("source_changed")
                        if max_bytes and done + len(chunk) > max_bytes:
                            raise ValueError("too_large")
                        # Content-Length may be unknown or dishonest. Keep the
                        # partial for a later Range retry rather than filling
                        # the host and endangering the account database.
                        if min_free_bytes and shutil.disk_usage(target.parent).free - len(chunk) < min_free_bytes:
                            raise ValueError("disk_full")
                        handle.write(chunk)
                        done += len(chunk)
                        received += len(chunk)
                        if progress and time.monotonic() - last > 3:
                            progress(done)
                            last = time.monotonic()
                if length and received != length:
                    raise requests.ConnectionError("incomplete range")
                if size and done < size and response.status_code == 200:
                    if not resumable:
                        raise ValueError("network")
                    raise requests.ConnectionError("incomplete response")
            finally:
                response.close()
            if not size or done == size:
                return done
            if done > size:
                raise ValueError("source_changed")
        except (requests.RequestException, OSError) as exc:
            if isinstance(exc, InterruptedError):
                raise
            attempts += 1
            if attempts > 6:
                raise ValueError("network") from exc
            deadline = time.monotonic() + min(60, 5 * attempts)
            while time.monotonic() < deadline:
                if stop and stop():
                    raise InterruptedError()
                time.sleep(min(1, max(0, deadline - time.monotonic())))
