"""Per-person file-kit quota: stored bytes/entries and daily counters.

Synthetic data only. Limits are monkeypatched small; the defaults are
generous enough that the pre-existing file-kit suites never notice them.
"""
from __future__ import annotations

import io
import json
import sqlite3

import pytest

from michiflin import config, filekit

USER = "guest@example.invalid"
OWNER = "owner@example.invalid"


@pytest.fixture()
def space(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MIN_FREE_DISK_BYTES", 0)
    monkeypatch.setattr(config, "OWNER_ADDRESS", OWNER)
    monkeypatch.setattr(config, "FILEKIT_USER_MAX_BYTES", 100)
    monkeypatch.setattr(config, "FILEKIT_ADMIN_MAX_BYTES", 0)
    monkeypatch.setattr(config, "FILEKIT_USER_MAX_ENTRIES", 10)
    monkeypatch.setattr(config, "FILEKIT_DAILY_OPS", 100)
    monkeypatch.setattr(config, "FILEKIT_DAILY_WRITE_BYTES", 10_000)
    return filekit.Workspace(USER, tmp_path)


def put(space, name, size):
    space.put("", [{"path": name, "source": io.BytesIO(b"x" * size)}])


def test_stored_quota_blocks_growth_but_not_shrink_or_rename(space):
    put(space, "a.bin", 60)
    with pytest.raises(filekit.FileKitError, match="quota_storage"):
        put(space, "b.bin", 41)
    assert [e["path"] for e in space.view()["entries"]] == ["/a.bin"]  # nothing partial
    put(space, "b.bin", 40)  # exactly at the cap is allowed
    space.rename("/a.bin", "a2.bin")  # no growth: allowed at the cap
    space.remove(["/b.bin"])  # freeing space always works
    put(space, "c.bin", 40)
    quota = space.view()["quota"]
    assert quota["storedBytes"] == 100 and quota["maxStoredBytes"] == 100
    assert quota["exempt"] is False


def test_copy_and_undo_cannot_grow_past_stored_quota(space):
    put(space, "a.bin", 60)
    space.mkdir("", "destino")
    with pytest.raises(filekit.FileKitError, match="quota_storage"):
        space.transfer(["/a.bin"], "/destino", copy=True)
    space.remove(["/a.bin"])
    put(space, "b.bin", 60)


def test_undo_cannot_restore_past_a_lowered_quota(space, monkeypatch):
    monkeypatch.setattr(config, "FILEKIT_USER_MAX_BYTES", 0)
    put(space, "a.bin", 60)
    space.remove(["/a.bin"])
    monkeypatch.setattr(config, "FILEKIT_USER_MAX_BYTES", 50)
    with pytest.raises(filekit.FileKitError, match="quota_storage"):
        space.travel(True)  # restoring 60 bytes would exceed the new cap
    assert space.view()["canUndo"]  # history untouched by the refusal
    monkeypatch.setattr(config, "FILEKIT_USER_MAX_BYTES", 100)
    assert space.travel(True)


def test_entry_quota(space, monkeypatch):
    monkeypatch.setattr(config, "FILEKIT_USER_MAX_ENTRIES", 3)
    space.mkdir("", "uno")
    space.mkdir("", "dos")
    put(space, "tres.bin", 1)
    with pytest.raises(filekit.FileKitError, match="quota_entries"):
        space.mkdir("", "cuatro")
    space.remove(["/dos"])
    space.mkdir("", "cuatro")


def test_daily_ops_quota_and_delete_exemption(space, monkeypatch):
    monkeypatch.setattr(config, "FILEKIT_DAILY_OPS", 2)
    space.mkdir("", "uno")
    space.mkdir("", "dos")
    with pytest.raises(filekit.FileKitError, match="quota_daily"):
        space.mkdir("", "tres")
    space.remove(["/uno"])  # deletes never consume or need quota
    space.clear_history()
    with pytest.raises(filekit.FileKitError, match="quota_daily"):
        space.mkdir("", "tres")
    assert space.view()["quota"]["opsToday"] == 2


def test_daily_write_quota_counts_new_bytes_and_failed_ops_are_free(space, monkeypatch):
    monkeypatch.setattr(config, "FILEKIT_USER_MAX_BYTES", 0)
    monkeypatch.setattr(config, "FILEKIT_DAILY_WRITE_BYTES", 100)
    put(space, "a.bin", 60)
    with pytest.raises(filekit.FileKitError, match="quota_daily"):
        put(space, "b.bin", 41)
    # A conflicting import stages bytes but must not consume quota.
    with pytest.raises(filekit.FileKitError, match="exists"):
        put(space, "a.bin", 10)
    assert space.view()["quota"]["writeBytesToday"] == 60
    put(space, "b.bin", 40)
    # Editing charges the new content gross, even at the same size.
    with pytest.raises(filekit.FileKitError, match="quota_daily"):
        space.write("/a.bin", io.BytesIO(b"y" * 10))
    space.remove(["/a.bin", "/b.bin"])  # still allowed with the day spent


def test_daily_counters_reset_on_local_day_change(space, monkeypatch):
    monkeypatch.setattr(config, "FILEKIT_DAILY_OPS", 1)
    space.mkdir("", "uno")
    with pytest.raises(filekit.FileKitError, match="quota_daily"):
        space.mkdir("", "dos")
    monkeypatch.setattr(filekit.Workspace, "_today", staticmethod(lambda: "2999-01-01"))
    space.mkdir("", "dos")
    assert space.view()["quota"]["opsToday"] == 1


def test_malformed_counter_row_resets_daily_only(space):
    put(space, "a.bin", 60)
    with sqlite3.connect(space.database) as db:
        db.execute("INSERT OR REPLACE INTO meta(key,value) VALUES ('quota',?)",
                   (json.dumps({"day": space._today(), "ops": "muchas", "write": -5}),))
    assert space.view()["quota"]["opsToday"] == 0
    with pytest.raises(filekit.FileKitError, match="quota_storage"):
        put(space, "b.bin", 41)  # stored cap is computed from entries, not counters


def test_owner_admin_exempt_by_default_and_admin_cap_configurable(tmp_path, monkeypatch, space):
    owner = filekit.Workspace(OWNER, tmp_path)
    monkeypatch.setattr(config, "FILEKIT_DAILY_OPS", 1)
    monkeypatch.setattr(config, "FILEKIT_DAILY_WRITE_BYTES", 10)
    monkeypatch.setattr(config, "FILEKIT_USER_MAX_ENTRIES", 1)
    for index in range(5):
        owner.mkdir("", f"carpeta-{index}")
    put(owner, "grande.bin", 500)  # past every user limit, still allowed
    quota = owner.view()["quota"]
    assert quota["exempt"] is True and quota["maxStoredBytes"] == 0 and quota["opsLimit"] == 0
    monkeypatch.setattr(config, "FILEKIT_ADMIN_MAX_BYTES", 600)
    with pytest.raises(filekit.FileKitError, match="quota_storage"):
        put(owner, "otro.bin", 101)


def test_zero_limits_disable_quota(space, monkeypatch):
    for key in ("FILEKIT_USER_MAX_BYTES", "FILEKIT_USER_MAX_ENTRIES",
                "FILEKIT_DAILY_OPS", "FILEKIT_DAILY_WRITE_BYTES"):
        monkeypatch.setattr(config, key, 0)
    for index in range(15):
        put(space, f"f{index}.bin", 50)
    assert space.view()["quota"]["storedBytes"] == 750


def test_quota_is_per_person(tmp_path, space):
    put(space, "a.bin", 100)
    other = filekit.Workspace("otra@example.invalid", tmp_path)
    put(other, "a.bin", 100)  # the first guest's full quota is not shared
    with pytest.raises(filekit.FileKitError, match="quota_storage"):
        put(other, "b.bin", 1)


def test_quota_error_text_is_clear_in_both_locales():
    for code in ("quota_storage", "quota_entries", "quota_daily"):
        assert "cuota" in filekit.error_text(code, "es")
        assert "quota" in filekit.error_text(code, "en")


def test_default_stored_quota_fits_one_maximum_file():
    # A single legitimate maximum-size file (and the 600 MiB streaming RAR
    # extraction) must fit a guest's stored quota; the shared filekit cap
    # and the free-disk floor still bound the host.
    assert config.FILEKIT_USER_MAX_BYTES >= config.MAX_FILE_BYTES
    assert config.FILEKIT_USER_MAX_BYTES >= 600 * config.MIB
