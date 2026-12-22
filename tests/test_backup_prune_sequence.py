"""Synthetic cross-generation prune and anti-rollback sequence tests.

No network, no real credentials, no real deletion: inventories are invented
and the delete callable is a mock.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest
import requests

import backup_prune as prune
import state_backup as backup

NOW = datetime(2026, 12, 22, tzinfo=timezone.utc)


def asset(identity, days_ago, *, sequence=None, size=100, name=None, state="uploaded"):
    when = NOW - timedelta(days=days_ago)
    stamp = when.strftime("%Y%m%dT%H%M%SZ")
    seq = f"-s{sequence:012d}" if sequence is not None else ""
    return {"id": identity, "size": size, "state": state,
            "name": name or f"{backup.ASSET_PREFIX}{stamp}{seq}-{identity:016x}.bin",
            "created_at": when.strftime("%Y-%m-%dT%H:%M:%SZ")}


def inventory():
    # Primary (anchor release) with old snapshots, generation 1 inactive,
    # generation 2 active. 40 snapshots, one per day, ids 1..40 (40 newest).
    primary = [asset(i, 41 - i) for i in range(1, 21)]          # days 40..21 ago
    gen1 = [asset(i, 41 - i) for i in range(21, 36)]            # days 20..6 ago
    gen2 = [asset(i, 41 - i) for i in range(36, 41)]            # days 5..1 ago
    return [{"release_id": 7, "generation": None, "active": False, "assets": primary},
            {"release_id": 8, "generation": 1, "active": False, "assets": gen1},
            {"release_id": 9, "generation": 2, "active": True, "assets": gen2}]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("STATE_BACKUP_NAMESPACE", "STATE_BACKUP_SEQUENCE",
                 "STATE_BACKUP_MIN_SEQUENCE", "STATE_BACKUP_ALLOW_ROLLBACK_TO"):
        monkeypatch.delenv(name, raising=False)
    for method in ("get", "post", "patch", "delete"):
        monkeypatch.setattr(requests, method,
                            Mock(side_effect=AssertionError("unexpected network method")))


def test_plan_protects_newest_anchor_and_active_generation():
    plan = prune.plan_prune(inventory(), now=NOW, min_keep=14, min_age_days=30)
    assert plan["dry_run"] is True
    assert plan["newest_id"] == 40 and plan["anchor_id"] == 1
    assert 40 not in plan["delete"] and 1 not in plan["delete"]
    assert not ({36, 37, 38, 39, 40} & set(plan["delete"]))  # active generation
    assert plan["protected"]["40"] == "newest"
    assert plan["protected"]["1"] == "anchor"
    assert len(plan["keep"]) >= 14
    # Only snapshots older than 30 days can be deleted: ids 1..10, minus anchor.
    assert set(plan["delete"]) <= set(range(2, 11))
    assert plan["confirmation"].startswith(f"prune-{len(plan['delete'])}-")


def test_min_keep_and_min_age_are_configurable_with_hard_floors():
    plan = prune.plan_prune(inventory(), now=NOW, min_keep=30, min_age_days=1)
    assert len(plan["keep"]) >= 30
    assert len(plan["delete"]) <= 10
    with pytest.raises(ValueError):
        prune.plan_prune(inventory(), now=NOW, min_keep=1)
    with pytest.raises(ValueError):
        prune.plan_prune(inventory(), now=NOW, min_age_days=0)
    with pytest.raises(ValueError):
        prune.plan_prune(inventory(), now=NOW, max_delete=0)


def test_unknown_pending_and_malformed_assets_are_never_candidates():
    inv = inventory()
    inv[0]["assets"] += [
        asset(900, 90, name="someone-elses-file.bin"),
        asset(901, 90, name=backup.PENDING_PREFIX + "20260101T000000Z-" + "0" * 16 + ".bin"),
        asset(902, 90, state="starter"),
        {"id": "903", "name": backup.ASSET_PREFIX + "20260101T000000Z-" + "0" * 16 + ".bin",
         "state": "uploaded", "created_at": "2026-01-01T00:00:00Z"},
    ]
    plan = prune.plan_prune(inv, now=NOW, min_keep=2, min_age_days=1)
    assert not ({900, 901, 902, 903} & set(plan["delete"]))
    assert plan["snapshot_count"] == 40


def test_duplicate_ids_and_two_active_generations_fail_closed():
    inv = inventory()
    inv[1]["assets"].append(asset(1, 50))
    with pytest.raises(ValueError, match="duplicate"):
        prune.plan_prune(inv, now=NOW)
    inv = inventory()
    inv[0]["active"] = True
    with pytest.raises(ValueError, match="active"):
        prune.plan_prune(inv, now=NOW)


def test_execute_requires_exact_confirmation_and_deletes_nothing_without_it():
    plan = prune.plan_prune(inventory(), now=NOW, min_keep=2, min_age_days=1)
    delete = Mock()
    for confirmation in ("", "yes", plan["confirmation"] + "x", "prune-0-000000000000"):
        with pytest.raises(ValueError, match="confirmation"):
            prune.execute_prune(plan, delete, confirmation=confirmation, now=NOW)
    delete.assert_not_called()
    result = prune.execute_prune(plan, delete, confirmation=plan["confirmation"], now=NOW)
    assert result["complete"] and result["deleted"] == plan["delete"]
    assert [call.args[0] for call in delete.call_args_list] == plan["delete"]


def test_execute_aborts_when_inventory_changed_since_plan():
    plan = prune.plan_prune(inventory(), now=NOW, min_keep=2, min_age_days=1)
    changed = inventory()
    changed[2]["assets"].append(asset(41, 0))  # a newer snapshot appeared
    delete = Mock()
    with pytest.raises(ValueError, match="changed"):
        prune.execute_prune(plan, delete, confirmation=plan["confirmation"],
                            fresh_inventory=changed, now=NOW)
    delete.assert_not_called()
    # The same inventory revalidates cleanly.
    result = prune.execute_prune(plan, delete, confirmation=plan["confirmation"],
                                 fresh_inventory=inventory(), now=NOW)
    assert result["complete"]


def test_batch_limit_defers_and_error_stops_resumably():
    plan = prune.plan_prune(inventory(), now=NOW, min_keep=2, min_age_days=1, max_delete=3)
    assert len(plan["delete"]) == 3 and plan["deferred"]
    calls = []

    def flaky(asset_id):
        calls.append(asset_id)
        if len(calls) == 2:
            raise RuntimeError("synthetic")

    result = prune.execute_prune(plan, flaky, confirmation=plan["confirmation"], now=NOW)
    assert result["complete"] is False
    assert result["deleted"] == plan["delete"][:1]
    assert result["failed_id"] == plan["delete"][1]
    assert calls == plan["delete"][:2]  # stopped, did not skip ahead


def test_cli_is_dry_run_by_default(monkeypatch, capsys):
    monkeypatch.setattr(backup, "configuration",
                        lambda: ("synthetic", "owner/private", "passphrase"))
    monkeypatch.setattr(prune, "fetch_inventory", lambda *_args: inventory())
    assert prune.main([]) == 0
    out = capsys.readouterr()
    assert json.loads(out.out)["dry_run"] is True
    assert "nothing was deleted" in out.err
    # --execute without the phrase still deletes nothing (delete is a mock
    # that would raise AssertionError via requests if ever reached).
    assert prune.main(["--execute"]) == 1


# --- anti-rollback sequence -------------------------------------------------

def test_sequence_parsing_and_legacy_compatibility(monkeypatch):
    assert backup.snapshot_sequence(asset(1, 1, sequence=42)) == 42
    assert backup.snapshot_sequence(asset(1, 1)) is None
    legacy = [asset(1, 2), asset(2, 1)]
    assert backup.sequence_floor(legacy) == 0
    assert backup.sequence_acceptable(None, 0) is True       # pre-sequence era
    sequenced = [asset(1, 2, sequence=5), asset(2, 1, sequence=9), asset(3, 0)]
    assert backup.sequence_floor(sequenced) == 9
    assert backup.sequence_acceptable(9, 9) is True          # the newest itself
    assert backup.sequence_acceptable(5, 9) is False         # rollback
    assert backup.sequence_acceptable(None, 9) is False      # unsequenced after sequencing
    monkeypatch.setenv("STATE_BACKUP_MIN_SEQUENCE", "12")
    assert backup.sequence_floor(legacy) == 12               # operator-pinned floor
    assert backup.sequence_acceptable(None, 12) is False
    monkeypatch.setenv("STATE_BACKUP_ALLOW_ROLLBACK_TO", "5")
    assert backup.sequence_acceptable(5, 9) is True          # deliberate recovery
    assert backup.sequence_acceptable(4, 9) is False
    monkeypatch.setenv("STATE_BACKUP_MIN_SEQUENCE", "not-a-number")
    with pytest.raises(ValueError):
        backup.sequence_floor(legacy)


def test_sequenced_names_are_managed_and_legacy_names_still_are():
    assert backup._managed(asset(1, 1, sequence=1))
    assert backup._managed(asset(1, 1))
    assert not backup._managed(asset(1, 1, name=backup.ASSET_PREFIX
                                     + "20260101T000000Z-s1-" + "0" * 16 + ".bin"))


def test_archive_embeds_and_replaces_sequence_marker(tmp_path):
    state = tmp_path / "michiflin"
    state.mkdir()
    (state / "michiflin-state.json").write_text('{"version": 5}')
    plain = backup.archive(state, sequence=7)
    assert backup._embedded_sequence(plain) == 7
    # A marker on disk is replaced, not duplicated (extraction rejects dupes).
    (state / backup.SEQUENCE_MARKER).write_text('{"version": 1, "sequence": 7}')
    plain = backup.archive(state, sequence=8)
    assert backup._embedded_sequence(plain) == 8
    backup.safely_extract(plain, tmp_path / "out")
    # Without sequencing the on-disk marker survives, preserving the floor.
    assert backup._embedded_sequence(backup.archive(state)) == 7
    (state / backup.SEQUENCE_MARKER).unlink()
    assert backup._embedded_sequence(backup.archive(state)) is None


def _restore(monkeypatch, tmp_path, items, blobs):
    monkeypatch.setenv("STATE_BACKUP_STORAGE", "releases")
    monkeypatch.setattr(backup, "configuration",
                        lambda: ("synthetic", "owner/private", "passphrase"))
    monkeypatch.setattr(backup, "config_dir", lambda: tmp_path / "absent-state")
    monkeypatch.setattr(backup, "_get_ref", Mock(return_value="a" * 40))
    monkeypatch.setattr(backup, "_release", Mock(return_value={"id": 7}))
    monkeypatch.setattr(backup, "_assets", Mock(return_value=items))
    monkeypatch.setattr(backup, "_download_asset",
                        Mock(side_effect=lambda _t, _r, asset_id: blobs[asset_id]))
    monkeypatch.setattr(backup, "_verify_plaintext", Mock())
    monkeypatch.setattr(backup, "_install_restored", install := Mock())
    return install


def test_restore_refuses_rollback_below_last_accepted_sequence(monkeypatch, tmp_path):
    newest, older = asset(2, 0, sequence=9), asset(1, 1, sequence=5)
    install = _restore(monkeypatch, tmp_path, [older, newest],
                       {2: b"corrupt", 1: b"older-but-valid"})
    monkeypatch.setattr(backup, "decrypt_backup",
                        Mock(side_effect=lambda blob, _p: (_ for _ in ()).throw(ValueError("bad"))
                             if blob == b"corrupt" else b"plaintext"))
    monkeypatch.setattr(backup, "_embedded_sequence", Mock(return_value=5))
    with pytest.raises(RuntimeError, match="anti-rollback"):
        backup.restore()
    install.assert_not_called()
    # The older snapshot was never even downloaded.
    assert backup._download_asset.call_count == 1


def test_restore_accepts_newest_sequenced_and_legacy_snapshots(monkeypatch, tmp_path):
    newest = asset(2, 0, sequence=9)
    install = _restore(monkeypatch, tmp_path, [asset(1, 1, sequence=5), newest],
                       {2: b"blob", 1: b"blob"})
    monkeypatch.setattr(backup, "decrypt_backup", Mock(return_value=b"plaintext"))
    monkeypatch.setattr(backup, "_embedded_sequence", Mock(return_value=9))
    backup.restore()
    install.assert_called_once()

    legacy_install = _restore(monkeypatch, tmp_path, [asset(1, 1)], {1: b"blob"})
    monkeypatch.setattr(backup, "_embedded_sequence", Mock(return_value=None))
    backup.restore()
    legacy_install.assert_called_once()


def test_restore_rejects_marker_mismatch_and_pinned_floor(monkeypatch, tmp_path):
    newest = asset(2, 0, sequence=9)
    install = _restore(monkeypatch, tmp_path, [newest], {2: b"blob"})
    monkeypatch.setattr(backup, "decrypt_backup", Mock(return_value=b"plaintext"))
    monkeypatch.setattr(backup, "_embedded_sequence", Mock(return_value=3))  # renamed asset
    with pytest.raises(RuntimeError):
        backup.restore()
    install.assert_not_called()

    monkeypatch.setenv("STATE_BACKUP_MIN_SEQUENCE", "10")
    install = _restore(monkeypatch, tmp_path, [asset(1, 1)], {1: b"blob"})
    with pytest.raises(RuntimeError, match="anti-rollback"):
        backup.restore()
    install.assert_not_called()
    backup._download_asset.assert_not_called()


def test_save_with_sequence_flag_names_and_records(monkeypatch, tmp_path):
    monkeypatch.setenv("STATE_BACKUP_SEQUENCE", "1")
    state = tmp_path / "michiflin"
    state.mkdir()
    (state / "michiflin-state.json").write_text('{"version": 5}')
    monkeypatch.setattr(backup, "config_dir", lambda: state)
    monkeypatch.setattr(backup, "_assert_private", Mock())
    monkeypatch.setattr(backup, "_ensure_release", Mock(return_value={"id": 7}))
    monkeypatch.setattr(backup, "_mark_ready", Mock())
    monkeypatch.setattr(backup, "_verify_plaintext", Mock())
    uploaded = {}

    def post(url, **kwargs):
        uploaded["name"] = kwargs["params"]["name"]
        uploaded["bytes"] = kwargs["data"]
        return Mock(json=Mock(return_value={"id": 123}), raise_for_status=Mock())

    def patch(url, **kwargs):
        return Mock(json=Mock(return_value={"id": 123, "name": kwargs["json"]["name"],
                                            "state": "uploaded"}),
                    raise_for_status=Mock())

    monkeypatch.setattr(requests, "post", Mock(side_effect=post))
    monkeypatch.setattr(requests, "patch", Mock(side_effect=patch))
    monkeypatch.setattr(backup, "_download_asset", lambda *_args: uploaded["bytes"])
    backup._save_release("synthetic", "owner/private", "passphrase", rotate=False)
    assert "-s000000000001-" in uploaded["name"]
    assert backup._local_sequence() == 1
    plaintext = backup.decrypt_backup(uploaded["bytes"], "passphrase")
    assert backup._embedded_sequence(plaintext) == 1
    # Next save is strictly greater.
    backup._save_release("synthetic", "owner/private", "passphrase", rotate=False)
    assert "-s000000000002-" in uploaded["name"]
    requests.delete.assert_not_called()
