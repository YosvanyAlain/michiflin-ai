"""Fase 3c: estado/backup/utilidades hardening (synthetic, offline)."""
import io
import tarfile

import pytest

import state_backup as backup
from michiflin import tools, transfer_limits


def _tar(members):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as archive:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return output.getvalue()


def test_empty_backup_does_not_verify():
    with pytest.raises(ValueError):
        backup._verify_plaintext(_tar([("michiflin/keep.txt", b"x")]))


def test_duplicate_member_rejected(tmp_path):
    data = _tar([("michiflin/a.txt", b"one"), ("michiflin/./a.txt", b"two")])
    with pytest.raises(ValueError):
        backup.safely_extract(data, tmp_path)


def test_tools_cache_capped():
    tools._cache.clear()
    for i in range(300):
        tools._cached(f"k{i}", 600, lambda: [1])
    assert len(tools._cache) <= 256
    tools._cache.clear()


def test_transfer_limit_clamps_provider():
    assert transfer_limits.maximum("a@example.org", "chat", provider=-5) == 0
