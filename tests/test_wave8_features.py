"""Wave 8 (v6.1.0) tests: multi-relay binding, group auto-leave, anonymous community chat, feedback & modular .xdc."""
from __future__ import annotations

import base64
import json
import os
import tempfile
import time
import types
import zipfile
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _fresh_state(monkeypatch, tmp_path: Path):
    import copy
    from michiflin import state, community_chat
    monkeypatch.setattr(state, "STATE_FILE", tmp_path / "state.json", raising=False)
    monkeypatch.setattr(state, "save", lambda *a, **k: None)
    monkeypatch.setattr(state, "data", copy.deepcopy(state.DEFAULT) if hasattr(state, "DEFAULT") else {})
    monkeypatch.setattr(community_chat, "MEDIA_DIR", tmp_path / "comm_media")
    for attr in ("_msg_rate", "_img_rate", "_fb_rate", "_alias_rate", "_report_rate", "_rate_msg", "_rate_fb"):
        bucket = getattr(community_chat, attr, None)
        if isinstance(bucket, dict):
            bucket.clear()
    return state


def _sample_webp_b64() -> str:
    # Minimal valid RIFF/WEBP header (VP8L 1x1 transparent lossless)
    raw = (
        b"RIFF\x1a\x00\x00\x00WEBPVP8L\x0e\x00\x00\x00"
        b"\x2f\x00\x00\x00\x10\x07\x10\x11\x11\x88\x88\xfe\x07\x00"
    )
    return base64.b64encode(raw).decode("ascii")


def _seed_member(address: str, chat_id: int, fp: str, stamp: str = "a" * 32) -> None:
    from michiflin import community, identity_guard
    digest = identity_guard._key_digest(fp)
    community._records()[address.strip().lower()] = {
        "active": True,
        "banned": False,
        "chat": chat_id,
        "key": digest,
        "stamp": stamp,
        "admitted": time.time(),
    }


class TestMultiRelayIdentity:
    def test_community_alias_auto_links_on_same_verified_key(self, monkeypatch, tmp_path):
        from michiflin import community
        _fresh_state(monkeypatch, tmp_path)
        fp = "A1B2C3D4E5F60718293A4B5C6D7E8F9012345678"
        _seed_member("alice_r1@nine.testrun.org", 15, fp, "1234567890abcdef1234567890abcdef")
        assert community.allowed("alice_r1@nine.testrun.org")
        stamp_orig = community.stamp("alice_r1@nine.testrun.org")

        # User rotates to relay 2, relay 3, relay 4 with the SAME OpenPGP key & chat_id
        for relay in (
            "alice_r2@chatmail.example.org",
            "alice_r3@arcane.example.net",
            "alice_r4@relay.example.io",
        ):
            assert community.matches(relay, 15, fp) is True
            assert community.canonical_address(relay) == "alice_r1@nine.testrun.org"
            assert community.allowed(relay) is True
            assert community.stamp(relay) == stamp_orig

        # Different key on a new address MUST fail closed
        wrong_fp = "FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF"
        assert community.matches("eve@evil.org", 15, wrong_fp) is False
        assert community.allowed("eve@evil.org") is False
        # Wrong chat_id with same key MUST fail closed
        assert community.matches("alice_r5@other.org", 99, fp) is False

    def test_key_ban_blocks_all_rotated_relays(self, monkeypatch, tmp_path):
        from michiflin import community
        _fresh_state(monkeypatch, tmp_path)
        monkeypatch.setattr(community, "_checkpoint", lambda: None)
        fp = "11223344556677889900AABBCCDDEEFF00112233"
        _seed_member("bob_r1@r1.org", 16, fp, "abcdef1234567890abcdef1234567890")
        assert community.matches("bob_r2@r2.org", 16, fp) is True

        community.revoke("bob_r1@r1.org", block=True)
        assert community.key_banned(fp) is True
        assert community.allowed("bob_r1@r1.org") is False
        assert community.allowed("bob_r2@r2.org") is False
        assert community.matches("bob_r3@r3.org", 16, fp) is False
        blocked = community.blocked_addresses()
        assert "bob_r1@r1.org" in blocked
        assert "bob_r2@r2.org" in blocked

    def test_authorized_chat_accepts_verified_relay_rotation(self, monkeypatch, tmp_path):
        from michiflin import community, config, identity_guard
        _fresh_state(monkeypatch, tmp_path)
        monkeypatch.setattr(config, "INVITE_AUTO_ACCESS", True)
        monkeypatch.setattr(config, "BOT_VERIFIED_CONTACTS_ONLY", True)
        monkeypatch.setattr(config, "OWNER_ADDRESS", "owner@r1.org")
        fp = "DEADBEEF00112233445566778899AABBCCDDEEFF"
        _seed_member("user_r1@r1.org", 20, fp, "fedcba9876543210fedcba9876543210")

        fake_rpc = mock.MagicMock()
        fake_rpc.get_basic_chat_info.return_value = types.SimpleNamespace(
            chat_type="Single", is_encrypted=True, is_self_talk=False, is_contact_request=False
        )
        fake_rpc.get_chat_contacts.return_value = [42]
        fake_rpc.get_contact.return_value = types.SimpleNamespace(
            id=42, address="user_r2@r2.org", is_verified=True, is_key_contact=True,
            e2ee_avail=True, verifier_id=1, is_bot=False
        )
        monkeypatch.setattr(identity_guard, "contact_fingerprint", lambda _r, _a, _c: fp)

        # Expected stored binding had user_r1@r1.org, active relay is now user_r2@r2.org with same verified key
        assert identity_guard.authorized_chat(fake_rpc, 1, 20, "user_r1@r1.org") is True
        assert community.canonical_address("user_r2@r2.org") == "user_r1@r1.org"

        # Untrusted expected address MUST fail closed and NEVER be auto-linked
        assert identity_guard.authorized_chat(fake_rpc, 1, 20, "stranger@other.org") is False
        assert community.allowed("stranger@other.org") is False


class TestGroupAutoLeave:
    def test_workflow_disables_public_groups_and_enables_auto_leave(self):
        wf = (ROOT / ".github" / "workflows" / "michiflin.yml").read_text()
        assert 'MINIAPP_RELEASE: "international-v19"' in wf
        assert 'GROUP_PUBLIC_TOOLS: "0"' in wf
        assert 'AUTO_LEAVE_GROUPS: "1"' in wf

    def test_maybe_leave_group_removes_self(self, monkeypatch):
        from michiflin import app as bot_app, config
        monkeypatch.setattr(config, "AUTO_LEAVE_GROUPS", True)
        monkeypatch.setenv("GROUP_PUBLIC_TOOLS", "0")
        rpc = mock.MagicMock()
        rpc.get_chat_contacts.return_value = [1, 77, 88]
        bot_app._maybe_leave_group(rpc, 1, 999)
        rpc.remove_contact_from_chat.assert_called_once_with(1, 999, 1)

    def test_leave_existing_groups_skips_private_chats(self, monkeypatch):
        from michiflin import app as bot_app, config
        monkeypatch.setattr(config, "AUTO_LEAVE_GROUPS", True)
        monkeypatch.setenv("GROUP_PUBLIC_TOOLS", "0")
        rpc = mock.MagicMock()
        rpc.get_chatlist_entries.return_value = [10, 20, 30]
        def info(_acc, cid):
            return types.SimpleNamespace(chat_type="Group" if cid == 20 else "Single", is_self_in_chat=True)
        rpc.get_basic_chat_info.side_effect = info
        rpc.get_chat_contacts.return_value = [1, 55]
        bot_app._leave_existing_groups(types.SimpleNamespace(rpc=rpc), 1)
        rpc.remove_contact_from_chat.assert_called_once_with(1, 20, 1)


class TestCommunityChatAndFeedback:



    def test_private_feedback_tickets_isolated_and_anonymous(self, monkeypatch, tmp_path):
        from michiflin import community_chat, config
        _fresh_state(monkeypatch, tmp_path)
        monkeypatch.setattr(config, "OWNER_ADDRESS", "owner@x.org")
        community_chat.handle_community("u1@secret.org", {"do": "set_profile", "alias": "Sol"})

        sub = community_chat.handle_feedback("u1@secret.org", {"do": "submit", "category": "idea", "text": "Excelente app!", "version": "6.1.0"})
        tid = sub["ticket"]["id"]
        assert tid.startswith("FB-") or tid.startswith("#FB-")

        # Another user cannot see u1's ticket
        other = community_chat.handle_feedback("u2@other.org", {"do": "list"})
        assert other["tickets"] == []

        # Admin sees all tickets with zero email leaks and can reply + close
        adm = community_chat.handle_feedback("owner@x.org", {"do": "list"})
        assert len(adm["tickets"]) == 1
        assert "u1@secret.org" not in json.dumps(adm)
        community_chat.handle_feedback("owner@x.org", {"do": "reply", "id": tid, "text": "¡Gracias!"})
        community_chat.handle_feedback("owner@x.org", {"do": "close", "id": tid})
        mine = community_chat.handle_feedback("u1@secret.org", {"do": "list"})
        assert mine["tickets"][0]["status"] == "closed"
        assert len(mine["tickets"][0]["replies"]) == 1


class TestModularPackage:
    def test_version_and_modular_xdc_entries(self, monkeypatch, tmp_path):
        import michiflin
        from michiflin import config, miniapp
        assert michiflin.__version__ == "6.2.13"
        monkeypatch.setattr(config, "TEMP_ROOT", tmp_path)
        xdc = miniapp.build()
        assert xdc.exists()
        with zipfile.ZipFile(xdc) as zf:
            names = set(zf.namelist())
        expected = {
            "index.html", "app.css", "app.js",
            "styles/wave7.css", "styles/community.css",
            "i18n/es.js", "i18n/en.js", "i18n/index.js",
            "components/changelog.js", "components/onboarding.js",
            "views/help.js", "views/community.js",
        }
        assert expected.issubset(names), f"Missing: {expected - names}"
        assert "i18n.js" not in names


class TestWave9CommunityPolishAndKeylessAI:



    def test_blockrun_keyless_provider_registered(self, monkeypatch):
        from michiflin import ai, config
        monkeypatch.setattr(config, "FREE_GATEWAYS", True)
        ai.build_registry()
        assert "blockrun" in ai._providers
        mkeys = [m.model for m in ai._providers["blockrun"].models]
        assert "nvidia/nemotron-3.5-bolt" in mkeys

