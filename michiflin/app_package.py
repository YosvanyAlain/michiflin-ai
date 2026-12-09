"""Current WebXDC package resource substitutions.

Archive engines and their complete licensed sources are host-only resources;
they are not included in the client miniapp.
"""
from __future__ import annotations
from collections.abc import Iterable

_PACKAGING_SUBSTITUTIONS = {"icon.png": ("icon.png", "icon-compact.png")}


def entries(names: Iterable[str]) -> tuple[tuple[str, str], ...]:
    """Return ordered (archive name, on-disk name) pairs without duplicates."""
    result = tuple(_PACKAGING_SUBSTITUTIONS.get(name, (name, name)) for name in names)
    if len({archive_name for archive_name, _ in result}) != len(result):
        raise ValueError("duplicate miniapp archive name")
    return result
