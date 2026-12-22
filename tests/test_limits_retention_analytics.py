"""Tests for unlimited daily downloads, host saturation caps, ephemeral media & 1d/7d/30d admin analytics."""
from __future__ import annotations

import io
import tarfile
import time
from pathlib import Path

import pytest

import state_backup
from michiflin import config, filekit, media_retention, queue, state, usage

REPO = Path(__file__).resolve().parent.parent


def _isolated_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config, "JOB_ROOT", tmp_path / "queue")
    monkeypatch.setattr(config, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(config, "OWNER_ADDRESS", "owner@example.test")
    monkeypatch.setattr(config, "OWNER_ONLY", False)
    monkeypatch.setattr(config, "service_access_allowed", lambda _addr: True)
    monkeypatch.setattr(state, "data", {
        "settings": dict(config.DEFAULTS),
        "prefs": {},
        "flags": {},
        "jobs": {},
        "sent": [],
        "people": {},
    })
    monkeypatch.setattr(state, "_save_soon", lambda: None)
    monkeypatch.setattr(state, "save", lambda: None)


def test_workflow_sets_soft_guest_quota_and_shared_host_caps():
    wf = (REPO / ".github" / "workflows" / "michiflin.yml").read_text(encoding="utf-8")
    assert "USER_DAILY_MB: ${{ vars.USER_DAILY_MB || '2048' }}" in wf
    assert 'MAX_FILE_MB: "2048"' in wf
    assert 'TRANSFER_DYNAMIC_LIMITS: "1"' in wf
    assert 'MAX_QUEUE_MB: "4096"' in wf
    assert 'MAX_FILEKIT_MB: "2048"' in wf
    assert 'MIN_FREE_DISK_MB: "2048"' in wf
    assert 'RETAIN_DOWNLOADED_MEDIA: "0"' in wf
    assert 'STATE_BACKUP_INCLUDE_MEDIA: "0"' in wf
    assert 'STATE_BACKUP_INCLUDE_BLOBS: "0"' in wf


def test_unlimited_daily_downloads_never_marks_over_budget(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _isolated_state(tmp_path, monkeypatch)
    monkeypatch.setitem(config.DEFAULTS, "user_daily_mb", 0)
    state.data["settings"]["user_daily_mb"] = 0
    now = time.time()
    # Even after 10 GiB delivered in the last 24h, user is NOT over budget when user_daily_mb == 0.
    state.data["sent"] = [[now - 60, 10 * 1024 * 1024 * 1024, "alice@example.test"]]
    assert usage.over_budget("alice@example.test") is False


def test_filekit_shared_host_cap_blocks_multi_user_saturation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _isolated_state(tmp_path, monkeypatch)
    fk_root = tmp_path / "queue" / "_filekit"
    monkeypatch.setattr(config, "MAX_FILE_BYTES", 5 * 1024 * 1024)
    monkeypatch.setattr(config, "MAX_FILEKIT_BYTES", 3 * 1024 * 1024)
    monkeypatch.setattr(config, "MIN_FREE_DISK_BYTES", 1)
    monkeypatch.setattr(filekit, "_staging_bytes", 0)

    ws_a = filekit.Workspace("alice@example.test", root=fk_root)
    ws_b = filekit.Workspace("bob@example.test", root=fk_root)

    # Alice uploads 2 MiB -> succeeds (within 3 MiB shared cap).
    oid_a, sz_a, _ = ws_a._stage(io.BytesIO(b"a" * (2 * 1024 * 1024)))
    assert sz_a == 2 * 1024 * 1024
    assert (ws_a.objects / oid_a).is_file()

    # Bob tries to upload 2 MiB simultaneously/next -> 2 + 2 = 4 > 3 MiB shared cap -> disk_full!
    with pytest.raises(filekit.FileKitError) as exc:
        ws_b._stage(io.BytesIO(b"b" * (2 * 1024 * 1024)))
    assert str(exc.value) == "disk_full"
    # No leftover .part files and reservation counter returns to 0.
    assert list(ws_b.objects.iterdir()) == []
    assert filekit._staging_bytes == 0
    assert 2 * 1024 * 1024 <= filekit.total_bytes(fk_root) < 2 * 1024 * 1024 + 256 * 1024


def test_queue_capacity_blocks_host_saturation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _isolated_state(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "MAX_FILE_BYTES", 1024 * config.MIB)
    monkeypatch.setattr(config, "MAX_QUEUE_BYTES", 2048 * config.MIB)
    monkeypatch.setattr(config, "MIN_FREE_DISK_BYTES", 512 * config.MIB)
    monkeypatch.setattr(queue, "queue_bytes", lambda: 1800 * config.MIB)
    monkeypatch.setattr(queue, "free_disk", lambda: 10000 * config.MIB)
    # 1800 + 400 = 2200 MiB > 2048 MiB shared cap -> refused.
    err = queue._capacity_error(400 * config.MIB, "es")
    assert err != ""
    # Single file over MAX_FILE_BYTES -> refused.
    err_big = queue._capacity_error(1200 * config.MIB, "es")
    assert err_big != ""


def test_media_non_persistent_by_default_in_backups(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("STATE_BACKUP_INCLUDE_MEDIA", raising=False)
    monkeypatch.delenv("STATE_BACKUP_INCLUDE_BLOBS", raising=False)

    def _info(name: str, size: int = 1024) -> tarfile.TarInfo:
        t = tarfile.TarInfo(name)
        t.size = size
        t.type = tarfile.REGTYPE
        return t

    # Downloaded media, extra AV suffixes, partial downloads & numbered split parts are ALL excluded.
    for dropped in (
        "accounts/a/dc.db-blobs/video.mp4",
        "accounts/a/dc.db-blobs/song.mp3",
        "accounts/a/dc.db-blobs/stream.ts",
        "accounts/a/dc.db-blobs/clip.flv",
        "accounts/a/dc.db-blobs/dl.mp4.part",
        "accounts/a/dc.db-blobs/movie.mkv.ytdl",
        "accounts/a/dc.db-blobs/archive.zip.001",
        "accounts/a/temp.tmp",
    ):
        assert state_backup._skip_bulky(_info(dropped)) is None, dropped

    # Essential identity, DB, miniapp and small avatars stay intact.
    for kept in (
        "accounts/a/dc.db",
        "accounts/a/dc.db-blobs/avatar.png",
        "accounts/a/dc.db-blobs/michiflin.xdc",
        "accounts/a/dc.db-blobs/key.asc",
        "state.json",
    ):
        assert state_backup._skip_bulky(_info(kept)) is not None, kept

    assert media_retention.is_ephemeral_download_blob("clip.wmv") is True
    assert media_retention.is_ephemeral_download_blob("bundle.002") is True
    assert media_retention.is_ephemeral_download_blob("michiflin.xdc") is False


def test_usage_retains_35_days_and_builds_day_week_month_analytics(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _isolated_state(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "RETAIN_DOWNLOADED_MEDIA", False)
    now = time.time()

    def _day_ago(n: int) -> str:
        return time.strftime("%Y-%m-%d", time.gmtime(now - 86400 * n))

    # Seed Alice with activity today (0d), 5 days ago (week), 20 days ago (month), and 45 days ago (stale).
    state.data["people"] = {
        "alice@example.test": {
            _day_ago(45): [999, 9, 9, 9, 0, 0],
            _day_ago(20): [500 * 1024 * 1024, 4, 20, 10, 2, 1],
            _day_ago(5): [300 * 1024 * 1024, 2, 12, 6, 1, 0],
            _day_ago(0): [100 * 1024 * 1024, 1, 5, 3, 0, 1],
        },
        "bob@example.test": {
            _day_ago(2): [200 * 1024 * 1024, 2, 8, 4, 0, 0],
        },
    }
    # Add 36 more historical entries to verify note() keeps RETENTION_DAYS (35) and drops oldest.
    usage.note("alice@example.test", requests=1)
    assert _day_ago(20) in state.data["people"]["alice@example.test"]
    assert _day_ago(5) in state.data["people"]["alice@example.test"]
    assert _day_ago(0) in state.data["people"]["alice@example.test"]

    # Fill 40 distinct days and confirm pruning caps at RETENTION_DAYS (35).
    for d in range(1, 41):
        state.data["people"]["charlie@example.test"] = state.data["people"].get("charlie@example.test", {})
        state.data["people"]["charlie@example.test"][_day_ago(d)] = [10, 0, 1, 0, 0, 0]
    usage.note("charlie@example.test", requests=1)
    assert len(state.data["people"]["charlie@example.test"]) == usage.RETENTION_DAYS

    rep = usage.report(extra_addresses=["idle@example.test"])
    assert rep["days"] == 7
    assert rep["retention_days"] == 35
    assert len(rep["series"]) == 30
    assert rep["windows"]["day"]["bytes"] == 100 * 1024 * 1024
    assert rep["windows"]["week"]["bytes"] == 600 * 1024 * 1024 + 60  # +6 days * 10B for charlie
    assert rep["windows"]["month"]["bytes"] == 1100 * 1024 * 1024 + 290  # +29 days * 10B for charlie
    assert rep["windows"]["day"]["jobs"] == 1
    assert rep["windows"]["week"]["jobs"] == 5
    assert rep["windows"]["month"]["jobs"] == 9
    assert rep["host_limits"]["retain_media"] is False
    assert rep["host_limits"]["user_daily_mb"] == 2048

    by_addr = {p["address"]: p for p in rep["people"]}
    alice = by_addr["alice@example.test"]
    # Legacy flat fields preserved
    assert alice["today"] == 100 * 1024 * 1024
    assert alice["bytes"] == 400 * 1024 * 1024
    assert alice["period_bytes"] == 400 * 1024 * 1024
    # New windows
    assert alice["windows"]["day"]["bytes"] == 100 * 1024 * 1024
    assert alice["windows"]["week"]["bytes"] == 400 * 1024 * 1024
    assert alice["windows"]["month"]["bytes"] == 900 * 1024 * 1024
    assert alice["active_days_7"] == 2
    assert alice["active_days_30"] == 3
    assert alice["last_active"] == _day_ago(0)
    assert "idle@example.test" in by_addr
    assert by_addr["idle@example.test"]["last_active"] == ""


def test_default_soft_quota_marks_guest_but_never_admin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    _isolated_state(tmp_path, monkeypatch)
    assert config.DEFAULTS["user_daily_mb"] == 2048
    now = time.time()
    over = 2049 * 1024 * 1024
    state.data["sent"] = [[now - 60, over, "alice@example.test"],
                          [now - 60, over, "owner@example.test"]]
    monkeypatch.setattr(config, "OWNER_ADDRESS", "owner@example.test")
    monkeypatch.setattr(config, "ADMIN_ADDRESSES", {"owner@example.test"})
    assert usage.over_budget("alice@example.test") is True
    assert usage.over_budget("owner@example.test") is False
