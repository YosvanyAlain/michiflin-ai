"""Local downloaded audio/video copies, never identity keys or original user files."""
from pathlib import Path
import re

MEDIA_SUFFIXES = frozenset({
    '.mp4', '.m4v', '.mkv', '.webm', '.avi', '.mov', '.3gp', '.mpeg', '.mpg',
    '.ts', '.m2ts', '.flv', '.wmv', '.vob', '.ogv',
    '.mp3', '.m4a', '.m4b', '.mka', '.aac', '.ogg', '.opus', '.wav', '.flac',
    '.weba', '.aiff', '.aif', '.wma', '.amr', '.caf',
})
_PART_SUFFIX_RE = re.compile(r'^\.\d{3,4}$')
EPHEMERAL_SUFFIXES = frozenset({'.part', '.ytdl', '.aria2', '.crdownload'})


def is_downloaded_media(name: str, mime: str = '') -> bool:
    parts = Path(str(name)).suffixes
    return (any(part.lower() in MEDIA_SUFFIXES for part in parts)
            or str(mime).lower().startswith(('audio/', 'video/')))


def is_ephemeral_download_blob(name: str, mime: str = '') -> bool:
    """True for downloaded audio/video or temporary split download chunks."""
    if is_downloaded_media(name, mime):
        return True
    parts = [part.lower() for part in Path(str(name)).suffixes]
    if any(part in EPHEMERAL_SUFFIXES for part in parts):
        return True
    # Numbered split download parts (.001, .002, ...) are never keys, DBs, or apps.
    if parts and _PART_SUFFIX_RE.fullmatch(parts[-1]):
        return True
    return False


def account_blob(path: Path, config_dir: Path) -> bool:
    """Constrain deletions to regular non-symlink attachment copies in this account."""
    try:
        root = (config_dir / 'accounts').resolve()
        relative = path.resolve().relative_to(root)
        return (not path.is_symlink() and path.is_file()
                and any(part.endswith('-blobs') for part in relative.parts[:-1])
                and all(not parent.is_symlink() for parent in path.parents if parent != root))
    except (OSError, ValueError):
        return False
