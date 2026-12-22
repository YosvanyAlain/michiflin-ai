"""Durable pending admission + opt-in generic rejection reply (synthetic)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest import mock

import pytest

from michiflin import access, admin, app, chat, community, config, identity_guard, miniapp, person_purge, state

OWNER = "owner@example.invalid"
ALICE = "alice@example.invalid"
FINGERPRINT = "A" * 40


class Rpc:
    def __init__(self, address=ALICE):
        self.contact = SimpleNamespace(address=address, is_verified=True, verifier_id=1,
                                       is_key_contact=True, e2ee_avail=True)
        self.info = SimpleNamespace(chat_type="Single", is_encrypted=True, is_self_talk=False,
                                    is_contact_request=False)
        self.members = [15]
        self.fingerprint = FINGERPRINT
        self.accepted = False
        self.sent = []

    def get_contact(self, *_args):
        return self.contact

    def create_chat_by_contact_id(self, *_args):
        return 21

    def get_basic_chat_info(self, *_args):
        return self.info

    def get_chat_contacts(self, *_args):
        return self.members

    def accept_chat(self, *_args):
        self.accepted = True
        self.info.is_contact_request = False

    def send_msg(self, _accid, chat_id, data):
        self.sent.append((chat_id, data.text))
        return 900 + len(self.sent)


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    access.reset()
    for key, value in {
        "OWNER_ADDRESS": OWNER, "OWNER_BACKUP_ADDRESS": "", "ADMIN_ADDRESSES": {OWNER},
        "OWNER_ONLY": False, "MAINTENANCE_MODE": False, "INVITE_AUTO_ACCESS": True,
        "INVITE_GENERIC_REPLY": False, "EMAIL_KEY_RECOVERY": False,
        "BOT_EPOCH_STRICT": False, "ALLOWED_SENDERS": set(),
    }.items():
        monkeypatch.setattr(config, key, value)
    for key, value in {
        "invitees": {}, "invite_policy": {}, "apps": {}, "settings": {}, "prefs": {},
        "people": {}, "flags": {}, "admission_pending": {}, "admission_reply": {},
        "access": {"allowed": [], "blocked": [], "attempts": {}, "alerts": True},
    }.items():
        monkeypatch.setitem(state.data, key, value)
    monkeypatch.setattr(state, "save", lambda: None)
    monkeypatch.setattr(community, "_checkpoint", lambda: None)
    monkeypatch.setattr(identity_guard, "contact_fingerprint", lambda rpc, *_: rpc.fingerprint)
    monkeypatch.setattr(chat, "ready", lambda: True)
    monkeypatch.setattr(miniapp, "welcome", mock.Mock())
    monkeypatch.setattr(admin, "alert_admins", mock.Mock(return_value=1))
    community._pending.clear()
    yield
    community._pending.clear()
    access.reset()


def bot(rpc):
    return SimpleNamespace(rpc=rpc)


def test_transient_refusal_is_recorded_durably_and_retried_at_startup():
    rpc = Rpc()
    rpc.contact.is_verified = False  # core metadata not visible yet
    done, admitted, reason = app._welcome_result(bot(rpc), 1, 15)
    assert (done, admitted, reason) == (False, False, "contact_unverified")
    pending = community.pending_admissions()
    assert len(pending) == 1 and pending[0]["address"] == ALICE
    assert pending[0]["contact"] == 15 and pending[0]["attempts"] == 1
    assert not admin.is_allowed(ALICE)
    # A later session: metadata now visible, startup retry admits + welcomes.
    rpc.contact.is_verified = True
    assert app._retry_pending_admissions(bot(rpc), 1) == 1
    assert admin.is_allowed(ALICE)
    assert community.pending_admissions() == []
    miniapp.welcome.assert_called_once()
    # Retrying again is a no-op: no duplicate grant or welcome.
    stamp = access.session_stamp(ALICE)
    assert app._retry_pending_admissions(bot(rpc), 1) == 0
    assert access.session_stamp(ALICE) == stamp
    miniapp.welcome.assert_called_once()


def test_pending_record_dedupes_and_expires_without_extension(monkeypatch):
    monkeypatch.setattr(config, "ADMISSION_PENDING_TTL_HOURS", 1)
    start = 1_000_000.0
    assert community.note_pending(ALICE, 15, "private_mode", now=start)
    assert community.note_pending(ALICE, 15, "maintenance", now=start + 1800)
    pending = community.pending_admissions(now=start + 1800)
    assert len(pending) == 1 and pending[0]["attempts"] == 2
    assert pending[0]["expires"] == start + 3600  # fixed at first observation
    assert community.pending_admissions(now=start + 3601) == []
    assert state.data["admission_pending"] == {}


def test_terminal_refusals_are_never_pending_and_clear_old_records():
    assert not community.note_pending(ALICE, 15, "banned")
    assert not community.note_pending(ALICE, 15, "bad_address")
    assert community.note_pending(ALICE, 15, "private_mode")
    rpc = Rpc()
    assert community.admit_from_securejoin(rpc, 1, 15)
    assert community.revoke(ALICE, block=True)  # ban ends any pending retry
    assert community.pending_admissions() == []
    done, admitted, reason = app._welcome_result(bot(rpc), 1, 15, final=True)
    assert (done, admitted, reason) == (True, False, "banned")
    assert community.pending_admissions() == []
    assert community.unblock(ALICE)
    assert community.pending_admissions() == []  # unblock alone resurrects nothing
    assert not admin.is_allowed(ALICE)


def test_private_mode_pending_admits_after_reopen(monkeypatch):
    rpc = Rpc()
    access.close_immediately()
    done, admitted, reason = app._welcome_result(bot(rpc), 1, 15, final=True)
    assert (done, admitted, reason) == (True, False, "private_mode")
    assert len(community.pending_admissions()) == 1
    assert not rpc.accepted  # refused guest's chat was not accepted
    access.reset()
    monkeypatch.setattr(config, "OWNER_ONLY", False)
    assert app._retry_pending_admissions(bot(rpc), 1) == 1
    assert admin.is_allowed(ALICE) and community.pending_admissions() == []


def test_checkpoint_failure_becomes_pending_not_lost(monkeypatch):
    rpc = Rpc()
    monkeypatch.setattr(community, "_checkpoint",
                        lambda: (_ for _ in ()).throw(OSError("offline")))
    done, admitted, reason = app._welcome_result(bot(rpc), 1, 15, final=True)
    assert (done, admitted, reason) == (False, False, "exception")
    assert len(community.pending_admissions()) == 1
    assert not admin.is_allowed(ALICE)
    monkeypatch.setattr(community, "_checkpoint", lambda: None)
    assert app._retry_pending_admissions(bot(rpc), 1) == 1
    assert admin.is_allowed(ALICE) and community.pending_admissions() == []


def test_pending_cap_and_owner_exclusion(monkeypatch):
    assert not community.note_pending(OWNER, 15, "private_mode")
    assert not community.note_pending(ALICE, 1, "private_mode")  # special contact id
    for index in range(community.MAX_PENDING_ADMISSIONS):
        assert community.note_pending(f"guest{index}@example.invalid", 15, "unknown")
    assert not community.note_pending(ALICE, 15, "unknown")
    assert len(community.pending_admissions()) == community.MAX_PENDING_ADMISSIONS


def test_generic_reply_is_off_by_default():
    rpc = Rpc()
    access.close_immediately()
    app._welcome_result(bot(rpc), 1, 15, final=True)
    assert rpc.sent == []  # historic silence preserved


def test_generic_reply_same_text_for_private_banned_and_transient(monkeypatch):
    monkeypatch.setattr(config, "INVITE_GENERIC_REPLY", True)
    texts = []
    # Private mode.
    rpc = Rpc()
    access.close_immediately()
    app._welcome_result(bot(rpc), 1, 15, final=True)
    texts.append(rpc.sent[0][1])
    access.reset()
    monkeypatch.setattr(config, "OWNER_ONLY", False)
    # Banned (fresh throttle record).
    state.data["admission_reply"] = {}
    assert community.admit_from_securejoin(rpc, 1, 15)
    assert community.revoke(ALICE, block=True)
    rpc.sent.clear()
    app._welcome_result(bot(rpc), 1, 15, final=True)
    texts.append(rpc.sent[0][1])
    # Transient (key not visible yet), after retries are exhausted.
    # A contact_unverified guest gets no reply: there is no trusted
    # identity to answer yet, which the throttle test covers.
    state.data["admission_reply"] = {}
    assert community.unblock(ALICE)
    rpc.fingerprint = ""
    rpc.sent.clear()
    app._welcome_result(bot(rpc), 1, 15, final=True)
    texts.append(rpc.sent[0][1])
    assert texts[0] == texts[1] == texts[2] == app.GENERIC_REPLY_TEXT
    lowered = texts[0].lower()
    for leak in ("privado", "private mode", "banead", "banned", "bloquead", "blocked",
                 "mantenimiento", "maintenance", "invitación rechazada"):
        assert leak not in lowered


def test_generic_reply_throttled_durably_and_needs_verified_contact(monkeypatch):
    monkeypatch.setattr(config, "INVITE_GENERIC_REPLY", True)
    rpc = Rpc()
    access.close_immediately()
    app._welcome_result(bot(rpc), 1, 15, final=True)
    app._welcome_result(bot(rpc), 1, 15, final=True)
    assert len(rpc.sent) == 1  # 6-hour throttle survives in state
    assert state.data["admission_reply"][ALICE]["chat"] == 21
    # An unverified contact never gets the reply, flag or not.
    state.data["admission_reply"] = {}
    rpc.contact.is_verified = False
    rpc.sent.clear()
    app._welcome_result(bot(rpc), 1, 15, final=True)
    assert rpc.sent == []


def test_generic_reply_accepts_contact_request_only_under_flag(monkeypatch):
    monkeypatch.setattr(config, "INVITE_GENERIC_REPLY", True)
    rpc = Rpc()
    rpc.info.is_contact_request = True
    access.close_immediately()
    app._welcome_result(bot(rpc), 1, 15, final=True)
    assert rpc.accepted and len(rpc.sent) == 1
    assert not admin.is_allowed(ALICE)  # delivery is not admission


def test_pending_and_reply_records_are_purged_with_the_person():
    assert community.note_pending(ALICE, 15, "private_mode")
    community.note_generic_reply(ALICE, 21)
    clean, counts = person_purge.purge_person(state.data, ALICE, owner=OWNER)
    assert clean["admission_pending"] == {} and clean["admission_reply"] == {}
    assert counts["admission_pending"] == 1 and counts["admission_reply"] == 1


def _guest_message(**over):
    msg = SimpleNamespace(chat_id=21, from_id=15, text="/comandos", file=None,
                          file_name="", is_info=False, show_padlock=True, id=77)
    for key, value in over.items():
        setattr(msg, key, value)
    return msg


def test_verified_guest_message_reruns_lost_admission(monkeypatch):
    """SecureJoin event lost in maintenance: next message re-admits."""
    rpc = Rpc()
    submitted = []
    monkeypatch.setattr(app, "_submit_welcome",
                        lambda b, accid, cid: submitted.append((accid, cid)))
    app._readmit_notice.clear()
    assert app._screen(bot(rpc), 1, _guest_message()) is None  # still refused
    assert submitted == [(1, 15)]
    # Throttled: a burst of messages does not re-submit.
    assert app._screen(bot(rpc), 1, _guest_message(id=78)) is None
    assert submitted == [(1, 15)]


def test_unverified_or_plaintext_message_never_readmits(monkeypatch):
    rpc = Rpc()
    submitted = []
    monkeypatch.setattr(app, "_submit_welcome",
                        lambda b, accid, cid: submitted.append(cid))
    app._readmit_notice.clear()
    rpc.contact.is_verified = False
    assert app._screen(bot(rpc), 1, _guest_message()) is None
    rpc.contact.is_verified = True
    rpc.contact.verifier_id = 42  # verified by someone else, not this bot
    app._readmit_notice.clear()
    assert app._screen(bot(rpc), 1, _guest_message(id=79)) is None
    rpc.contact.verifier_id = 1
    app._readmit_notice.clear()
    assert app._screen(bot(rpc), 1, _guest_message(id=80, show_padlock=False)) is None
    assert submitted == []


def test_readmission_admits_and_welcomes_end_to_end():
    rpc = Rpc()
    app._readmit_notice.clear()
    assert app._screen(bot(rpc), 1, _guest_message()) is None
    # _submit_welcome runs async in production; drive the same path inline.
    done, admitted, _reason = app._welcome_result(bot(rpc), 1, 15)
    assert done and admitted and community.allowed(ALICE)
    miniapp.welcome.assert_called()
