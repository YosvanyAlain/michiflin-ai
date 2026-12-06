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
        assert 'MINIAPP_RELEASE: "ui-premium-20261205-v18"' in wf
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
    def test_anonymous_chat_zero_emails_and_shared_relay_uid(self, monkeypatch, tmp_path):
        from michiflin import community, community_chat, config, identity_guard
        state = _fresh_state(monkeypatch, tmp_path)
        monkeypatch.setattr(config, "OWNER_ADDRESS", "boss@secret-owner.org")
        fp = "ABCDEF0123456789ABCDEF0123456789ABCDEF01"
        _seed_member("alice_1@relay1.org", 22, fp, "00112233445566778899aabbccddeeff")
        assert community.matches("alice_2@relay2.org", 22, fp) is True

        # Reject email-like alias
        with pytest.raises(community_chat.CommunityError):
            community_chat.handle_community("alice_1@relay1.org", {"do": "set_profile", "alias": "alice@relay.org"})

        # Set alias via relay 1
        p = community_chat.handle_community("alice_1@relay1.org", {"do": "set_profile", "alias": "Luna_92", "color": "teal", "emoji": "😺"})
        uid1 = p["profile"]["uid"]

        # Send message from relay 2 -> same uid & alias!
        sent = community_chat.handle_community("alice_2@relay2.org", {"do": "send", "room": "general", "text": "Hola desde relay 2!", "burn": "1h"})
        assert sent["message"]["uid"] == uid1
        assert sent["message"]["alias"] == "Luna_92"
        assert sent["message"]["burn"] == "1h"

        # Admin posts in announcements (member cannot)
        with pytest.raises(community_chat.CommunityError):
            community_chat.handle_community("alice_1@relay1.org", {"do": "send", "room": "anuncios", "text": "nope"})
        community_chat.handle_community("boss@secret-owner.org", {"do": "set_profile", "alias": "AdminBoss"})
        ann = community_chat.handle_community("boss@secret-owner.org", {"do": "send", "room": "anuncios", "text": "Bienvenidos a v6.1!"})
        assert ann["message"]["role"] == "admin"

        # Ensure ZERO emails leak anywhere in public sync payload
        sync = community_chat.handle_community("alice_1@relay1.org", {"do": "sync", "room": "general"})
        blob = json.dumps(sync)
        for secret_email in ("alice_1@relay1.org", "alice_2@relay2.org", "boss@secret-owner.org", "relay1.org", "secret-owner"):
            assert secret_email not in blob

    def test_ephemeral_image_outside_backup_and_expires_before_text(self, monkeypatch, tmp_path):
        from michiflin import community_chat, config
        state = _fresh_state(monkeypatch, tmp_path)
        monkeypatch.setattr(config, "OWNER_ADDRESS", "owner@x.org")
        community_chat.handle_community("u@x.org", {"do": "set_profile", "alias": "FotoUser"})

        b64 = _sample_webp_b64()
        res = community_chat.handle_community("u@x.org", {"do": "send", "room": "general", "text": "Mira esto", "image": b64})
        mid = res["message"]["media"]["id"]
        # Raw base64 must NEVER enter state.data backup
        assert b64 not in json.dumps(state.data)

        got = community_chat.handle_community("u@x.org", {"do": "get_media", "id": mid})
        assert got["expired"] is False
        assert got["data"] == b64

        # Oversized image (> 64 KiB) rejected
        big = base64.b64encode(b"RIFF" + b"\x00" * 70_000).decode("ascii")
        with pytest.raises(community_chat.CommunityError):
            community_chat.handle_community("u@x.org", {"do": "send", "room": "general", "text": "big", "image": big})

        # Simulate image TTL expiry (text still lives 72h!)
        meta_path = community_chat.MEDIA_DIR / f"{mid}.json"
        m = json.loads(meta_path.read_text())
        m["expires_at"] = int(time.time()) - 10
        meta_path.write_text(json.dumps(m))
        got2 = community_chat.handle_community("u@x.org", {"do": "get_media", "id": mid})
        assert got2["expired"] is True
        sync = community_chat.handle_community("u@x.org", {"do": "sync", "room": "general"})
        assert any(m["text"] == "Mira esto" for m in sync["messages"])

    def test_burn_timer_ring_buffer_polls_reactions_and_moderation(self, monkeypatch, tmp_path):
        from michiflin import community_chat, config
        state = _fresh_state(monkeypatch, tmp_path)
        monkeypatch.setattr(config, "OWNER_ADDRESS", "admin@x.org")
        community_chat.handle_community("admin@x.org", {"do": "set_profile", "alias": "Jefe"})
        u1 = community_chat.handle_community("u1@x.org", {"do": "set_profile", "alias": "Uno"})["profile"]["uid"]

        # Poll + vote + react + edit + delete
        pm = community_chat.handle_community("u1@x.org", {
            "do": "send", "room": "general", "text": "Pregunta",
            "poll": {"q": "¿Te gusta?", "options": ["Sí", "Mucho"]},
        })["message"]
        voted = community_chat.handle_community("admin@x.org", {"do": "vote", "room": "general", "id": pm["id"], "option": 1})["message"]
        assert voted["poll"]["total"] == 1
        rx = community_chat.handle_community("admin@x.org", {"do": "react", "room": "general", "id": pm["id"], "emoji": "🔥"})["message"]
        assert rx["reactions"]["🔥"]["n"] == 1
        ed = community_chat.handle_community("u1@x.org", {"do": "edit", "room": "general", "id": pm["id"], "text": "Editado"})["message"]
        assert ed["text"] == "Editado" and ed["edited"] is True

        # Burn timer expires message
        bm = community_chat.handle_community("u1@x.org", {"do": "send", "room": "general", "text": "efimero", "burn": "15m"})["message"]
        for raw in state.data["community_chat"]["rooms"]["general"]["messages"]:
            if raw["id"] == bm["id"]:
                raw["expires_at"] = time.time() - 5
        sync = community_chat.handle_community("u1@x.org", {"do": "sync", "room": "general"})
        assert all(m["id"] != bm["id"] for m in sync["messages"])

        # Moderation: shadow-mute, ban, unban, mod_queue
        community_chat.handle_community("admin@x.org", {"do": "ban", "uid": u1, "reason": "spam"})
        with pytest.raises(community_chat.CommunityError):
            community_chat.handle_community("u1@x.org", {"do": "send", "room": "general", "text": "hola"})
        q = community_chat.handle_community("admin@x.org", {"do": "mod_queue"})
        assert len(q["bans"]) == 1
        assert len(q["audit"]) >= 1
        community_chat.handle_community("admin@x.org", {"do": "unban", "uid": u1})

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
        assert michiflin.__version__ == "6.2.2"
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
    def test_hard_delete_leaves_zero_tombstones_and_notifies_delta_sync(self, monkeypatch, tmp_path):
        from michiflin import community_chat, config
        state = _fresh_state(monkeypatch, tmp_path)
        monkeypatch.setattr(config, "OWNER_ADDRESS", "admin@x.org")
        community_chat.handle_community("u1@x.org", {"do": "set_profile", "alias": "Usuario1"})
        sent = community_chat.handle_community("u1@x.org", {"do": "send", "room": "general", "text": "Borrable"})
        mid = sent["message"]["id"]
        seq_before = sent["seq"]

        # Delete -> completely absent from storage & full sync, returned in removed_ids on delta sync
        community_chat.handle_community("u1@x.org", {"do": "delete", "room": "general", "id": mid})
        assert all(m["id"] != mid for m in state.data["community_chat"]["rooms"]["general"]["messages"])
        full = community_chat.handle_community("u2@x.org", {"do": "sync", "room": "general", "since_seq": 0})
        assert full["messages"] == []
        delta = community_chat.handle_community("u2@x.org", {"do": "sync", "room": "general", "since_seq": seq_before})
        assert mid in delta["removed_ids"]
        assert delta["messages"] == []

    def test_two_non_general_rooms_readonly_by_default_and_pinned_sticky(self, monkeypatch, tmp_path):
        from michiflin import community_chat, config
        state = _fresh_state(monkeypatch, tmp_path)
        monkeypatch.setattr(config, "OWNER_ADDRESS", "admin@x.org")
        community_chat.handle_community("admin@x.org", {"do": "set_profile", "alias": "Admin"})
        community_chat.handle_community("member@x.org", {"do": "set_profile", "alias": "Miembro"})

        for ro_room in ("anuncios", "ayuda"):
            with pytest.raises(community_chat.CommunityError):
                community_chat.handle_community("member@x.org", {"do": "send", "room": ro_room, "text": "no"})
            posted = community_chat.handle_community("admin@x.org", {"do": "send", "room": ro_room, "text": f"Aviso en {ro_room}"})
            assert posted["message"]["role"] == "admin"

        # Pin announcement and backdate expires_at -> pinned without burn survives TTL!
        pin_id = state.data["community_chat"]["rooms"]["anuncios"]["messages"][0]["id"]
        community_chat.handle_community("admin@x.org", {"do": "pin", "room": "anuncios", "id": pin_id})
        state.data["community_chat"]["rooms"]["anuncios"]["messages"][0]["expires_at"] = time.time() - 999
        sync = community_chat.handle_community("member@x.org", {"do": "sync", "room": "anuncios"})
        assert len(sync["messages"]) == 1 and sync["messages"][0]["id"] == pin_id

        # General stays writable for regular member
        g = community_chat.handle_community("member@x.org", {"do": "send", "room": "general", "text": "Hola general"})
        assert g["message"]["text"] == "Hola general"

    def test_admin_reset_all_and_feedback_counts_delete(self, monkeypatch, tmp_path):
        from michiflin import community_chat, config
        _fresh_state(monkeypatch, tmp_path)
        monkeypatch.setattr(config, "OWNER_ADDRESS", "admin@x.org")
        community_chat.handle_community("admin@x.org", {"do": "set_profile", "alias": "Admin"})
        community_chat.handle_community("u@x.org", {"do": "set_profile", "alias": "UserA"})
        community_chat.handle_community("u@x.org", {"do": "send", "room": "general", "text": "msg"})
        t1 = community_chat.handle_feedback("u@x.org", {"do": "submit", "category": "bug", "text": "Bug demo 123"})["ticket"]["id"]
        t2 = community_chat.handle_feedback("u@x.org", {"do": "submit", "category": "idea", "text": "Idea demo 123"})["ticket"]["id"]

        listed = community_chat.handle_feedback("admin@x.org", {"do": "list"})
        assert listed["counts"]["all"] == 2
        assert listed["counts"]["bug"] == 1 and listed["counts"]["idea"] == 1
        assert listed["counts"]["open"] == 2

        # Regular user cannot delete ticket or reset community
        with pytest.raises(community_chat.CommunityError):
            community_chat.handle_feedback("u@x.org", {"do": "delete", "id": t1})
        with pytest.raises(community_chat.CommunityError):
            community_chat.handle_community("u@x.org", {"do": "reset_all"})

        community_chat.handle_feedback("admin@x.org", {"do": "delete", "id": t1})
        assert len(community_chat.handle_feedback("admin@x.org", {"do": "list"})["tickets"]) == 1

        community_chat.handle_community("admin@x.org", {"do": "reset_all", "include_feedback": True})
        assert community_chat.handle_community("admin@x.org", {"do": "sync", "room": "general"})["messages"] == []
        assert community_chat.handle_feedback("admin@x.org", {"do": "list"})["tickets"] == []

    def test_blockrun_keyless_provider_registered(self, monkeypatch):
        from michiflin import ai, config
        monkeypatch.setattr(config, "FREE_GATEWAYS", True)
        ai.build_registry()
        assert "blockrun" in ai._providers
        mkeys = [m.model for m in ai._providers["blockrun"].models]
        assert "nvidia/nemotron-3.5-bolt" in mkeys

