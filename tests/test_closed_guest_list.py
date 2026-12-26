"""Closed guest list: exactly the invited ordinary guest, nobody else."""
import os

os.environ.setdefault("OWNER_ADDRESS", "owner@example.test")

from michiflin import access, community, config  # noqa: E402
import state_backup  # noqa: E402

GUEST = "guest@example.test"
OTHER = "other@example.test"


def test_invited_guest_allowed_in_owner_only(monkeypatch):
    monkeypatch.setattr(config, "OWNER_ONLY", True)
    monkeypatch.setattr(config, "INVITE_AUTO_ACCESS", True)
    monkeypatch.setattr(config, "MAINTENANCE_MODE", False)
    monkeypatch.setattr(config, "INVITED_GUEST_ADDRESSES", {GUEST})
    monkeypatch.setattr(community, "allowed", lambda a: a == GUEST)
    assert access.service_allowed(GUEST)
    assert not access.service_allowed(OTHER)


def test_admission_rejects_unlisted(monkeypatch):
    monkeypatch.setattr(config, "INVITE_AUTO_ACCESS", True)
    monkeypatch.setattr(config, "MAINTENANCE_MODE", False)
    monkeypatch.setattr(config, "INVITED_GUEST_ADDRESSES", {GUEST})

    class Contact:
        address = OTHER
        is_verified = True
        verifier_id = 1
        is_key_contact = True
        e2ee_avail = True

    class Rpc:
        def get_contact(self, _a, _c):
            return Contact()

    assert not community.admit_from_securejoin(Rpc(), 1, 15)


def test_v2_marker_valid(monkeypatch):
    epoch = "a" * 48
    monkeypatch.setenv("STATE_BACKUP_NAMESPACE", "owner-clean-v2")
    monkeypatch.setenv("MICHIFLIN_CLEAN_EPOCH", epoch)
    marker = {"version": 2, "confirmed": True, "fresh_account": True, "epoch": epoch,
              "owner_address": "owner@example.test", "owner_fingerprint": "A" * 40,
              "bot_fingerprint": "B" * 40, "owner_chat": 12,
              "verifier_address": "qa@example.test", "verifier_fingerprint": "C" * 40,
              "verifier_chat": 12}
    assert state_backup._clean_origin_valid(marker)
    assert state_backup._backup_names()[0] == "michiflin-owner-clean2-state-"
    marker["version"] = 1
    assert not state_backup._clean_origin_valid(marker)
