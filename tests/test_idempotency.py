"""Propuesta 4: idempotency nonces on mini-app mutations + op/args digest
in the anti-replay ledger. Synthetic, no network, no real credentials."""
import time

import pytest

from michiflin import access, admin, config, miniapp, state

NONCE = "0123456789abcdef0123456789abcdef"
NONCE2 = "fedcba9876543210fedcba9876543210"


class SyncPool:
    def submit(self, fn, *args):
        fn(*args)


@pytest.fixture()
def bridge(monkeypatch):
    saved = {key: state.data.get(key) for key in ("app_seen", "app_nonces", "apps")}
    state.data["app_seen"] = {}
    state.data["app_nonces"] = {}
    state.data["apps"] = {
        "500": {"chat": 7, "addr": "owner@example.org"},
        "501": {"chat": 8, "addr": "guest@example.org"},
        "502": {"chat": 9, "addr": "owner@example.org"},
    }
    miniapp._answers.clear()
    miniapp._seen_ref = None
    out = []
    calls = []

    def echo(chat_id, args, locale):
        calls.append(dict(args))
        return {"n": len(calls)}

    miniapp.OPS["echo_mut"] = echo
    monkeypatch.setattr(miniapp, "_release_allows", lambda *a: True)
    monkeypatch.setattr(miniapp, "compatible_build", lambda entry: True)
    monkeypatch.setattr(miniapp, "_verified_binding", lambda entry: True)
    monkeypatch.setattr(miniapp, "_status_allowed", lambda instance_id: True)
    monkeypatch.setattr(miniapp, "_pool", SyncPool())
    monkeypatch.setattr(access, "bound_allowed", lambda entry: True)
    monkeypatch.setattr(admin, "is_allowed", lambda address: True)
    monkeypatch.setattr(admin, "is_admin", lambda address: address == "owner@example.org")
    monkeypatch.setattr(admin, "seen", lambda address: None)
    monkeypatch.setattr(config, "service_access_allowed", lambda address: True)
    monkeypatch.setattr(miniapp.chat, "send_update",
                        lambda instance, payload, notify=None, **kw: out.append((instance, payload)) or True)

    def send(rid, args=None, nonce=None, instance=500, addr="owner@example.org",
             op="echo_mut", retry=0, session=None):
        request = {"t": "req", "id": rid, "op": op, "args": args or {}, "lang": "es",
                   "retry": retry, "session": miniapp.BOOT_SESSION if session is None else session}
        if nonce is not None:
            request["nonce"] = nonce
        miniapp._route(instance, {"chat": 7, "addr": addr}, request)

    def answers(rid):
        return [payload for _instance, payload in out
                if payload.get("t") == "res" and payload.get("re") == rid]

    yield send, answers, calls, out
    miniapp.OPS.pop("echo_mut", None)
    miniapp._answers.clear()
    miniapp._seen_ref = None
    for key, value in saved.items():
        if value is None:
            state.data.pop(key, None)
        else:
            state.data[key] = value


def test_double_send_same_intention_executes_once(bridge):
    send, answers, calls, _out = bridge
    send("r1", {"do": "add", "text": "hola"}, nonce=NONCE)
    send("r2", {"do": "add", "text": "hola"}, nonce=NONCE)  # double tap, new rid
    assert len(calls) == 1
    assert answers("r1")[0]["data"] == {"n": 1}
    # The duplicate receives the original result under its own rid.
    assert answers("r2")[0]["ok"] is True
    assert answers("r2")[0]["data"] == {"n": 1}


def test_new_intention_executes_again(bridge):
    send, answers, calls, _out = bridge
    send("r1", {"do": "add", "text": "hola"}, nonce=NONCE)
    send("r2", {"do": "add", "text": "hola"}, nonce=NONCE2)  # fresh nonce: new intention
    assert len(calls) == 2
    assert answers("r2")[0]["data"] == {"n": 2}


def test_nonce_of_another_sender_does_not_dedupe(bridge):
    send, answers, calls, _out = bridge
    send("r1", {"do": "add", "text": "hola"}, nonce=NONCE)
    send("r2", {"do": "add", "text": "hola"}, nonce=NONCE,
         instance=501, addr="guest@example.org")
    assert len(calls) == 2
    assert answers("r2")[0]["data"] == {"n": 2}


def test_same_sender_other_instance_dedupes(bridge):
    send, answers, calls, _out = bridge
    send("r1", {"do": "add", "text": "hola"}, nonce=NONCE)
    send("r2", {"do": "add", "text": "hola"}, nonce=NONCE, instance=502)
    assert len(calls) == 1
    assert answers("r2")[0]["data"] == {"n": 1}


def test_same_rid_different_op_or_args_rejected(bridge):
    send, answers, calls, _out = bridge
    send("r1", {"do": "add", "text": "hola"}, nonce=NONCE)
    send("r1", {"do": "add", "text": "otro"}, nonce=NONCE, retry=1)
    assert len(calls) == 1
    assert answers("r1")[-1]["ok"] is False
    assert answers("r1")[-1]["code"] == "request_mismatch"
    # The original cached answer survives and a correct resend still gets it.
    send("r1", {"do": "add", "text": "hola"}, nonce=NONCE, retry=1)
    assert len(calls) == 1
    assert answers("r1")[-1]["data"] == {"n": 1}
    # A different op under the same rid is rejected too.
    send("r1", {}, nonce=NONCE, retry=2, op="estado")
    assert answers("r1")[-1]["code"] == "request_mismatch"


def test_same_nonce_different_args_rejected(bridge):
    send, answers, calls, _out = bridge
    send("r1", {"do": "add", "text": "hola"}, nonce=NONCE)
    send("r2", {"do": "add", "text": "otro"}, nonce=NONCE)
    assert len(calls) == 1
    assert answers("r2")[0]["ok"] is False
    assert answers("r2")[0]["code"] == "request_mismatch"
    # The rejected rid was not burned: it can still carry a fresh intention.
    send("r2", {"do": "add", "text": "otro"}, nonce=NONCE2)
    assert len(calls) == 2
    assert answers("r2")[-1]["data"] == {"n": 2}


def test_same_rid_same_op_args_returns_cache(bridge):
    send, answers, calls, _out = bridge
    send("r1", {"b": 2, "a": 1}, nonce=NONCE)
    send("r1", {"a": 1, "b": 2}, nonce=NONCE, retry=1)  # key order is not a mismatch
    assert len(calls) == 1
    assert [a["data"] for a in answers("r1")] == [{"n": 1}, {"n": 1}]


def test_old_client_without_nonce_keeps_rid_protection(bridge):
    send, answers, calls, _out = bridge
    send("r1", {"do": "add", "text": "hola"})
    send("r1", {"do": "add", "text": "hola"}, retry=1)
    assert len(calls) == 1
    assert [a["data"] for a in answers("r1")] == [{"n": 1}, {"n": 1}]
    # ...and gains digest protection: same rid, other args is refused.
    send("r1", {"do": "add", "text": "otro"}, retry=2)
    assert len(calls) == 1
    assert answers("r1")[-1]["code"] == "request_mismatch"
    # A malformed nonce is ignored, not an error.
    send("r2", {"do": "add", "text": "hola"}, nonce="short")
    assert len(calls) == 2


def test_duplicate_while_running_acks_then_gets_result(bridge, monkeypatch):
    send, answers, calls, out = bridge
    # Simulate the original still running: admitted, no answer yet.
    digest = miniapp._request_digest("echo_mut", {"do": "add"})
    assert miniapp._admit("r1", 0, 500, digest=digest,
                          sender="owner@example.org", nonce=NONCE) == "new"
    send("r2", {"do": "add"}, nonce=NONCE)
    assert calls == []
    acks = [payload for instance, payload in out if instance == 500 and payload.get("t") == "ack"]
    assert len(acks) == 1 and acks[0]["re"] == "r2" and isinstance(acks[0].get("at"), int)
    # When the original finishes, the waiting duplicate gets its result.
    miniapp.respond(500, "r1", {"n": 1})
    assert answers("r2")[0]["data"] == {"n": 1}
    # And a later retry of the duplicate rid is answered from cache.
    send("r2", {"do": "add"}, nonce=NONCE, retry=1)
    assert answers("r2")[-1]["data"] == {"n": 1}
    assert calls == []


def test_duplicate_after_answer_lost_does_not_reexecute(bridge):
    send, answers, calls, _out = bridge
    send("r1", {"do": "add"}, nonce=NONCE)
    miniapp._answers.clear()  # restart: ledger survives, answer cache does not
    send("r2", {"do": "add"}, nonce=NONCE, session="stale-session")
    assert len(calls) == 1
    assert answers("r2")[0]["ok"] is False
    assert answers("r2")[0]["code"] == "session_changed"


def test_legacy_seen_entry_upgrades_with_digest(bridge):
    send, answers, calls, _out = bridge
    state.data["app_seen"]["old1"] = [time.time(), 0]  # pre-digest entry
    miniapp._answers["old1"] = {"state": "done", "ts": time.time(),
                                "body": '{"t":"res","re":"old1","ok":true,"data":{"n":9},"error":""}',
                                "acked": 0.0}
    send("old1", {"do": "add"}, retry=1)
    assert calls == []
    assert answers("old1")[0]["data"] == {"n": 9}
    send("old1", {"do": "delete"}, retry=2)  # digest now enforced
    assert answers("old1")[-1]["code"] == "request_mismatch"


def test_reads_ignore_nonce(bridge):
    send, answers, calls, _out = bridge
    send("r1", {}, nonce=NONCE, op="estado")
    send("r2", {}, nonce=NONCE, op="estado")
    assert answers("r1")[0]["ok"] is True
    assert answers("r2")[0]["ok"] is True
    assert state.data["app_nonces"] == {}


def test_mutation_classification():
    m = miniapp._is_mutation
    # Reads: no nonce needed.
    for op in ("hello", "models", "health", "repair", "estado", "search", "read",
               "rates", "weather", "translate", "books", "youtube_thumbs"):
        assert m(op, {}) is False, op
    assert m("queue", {}) is False and m("admin", {}) is False
    assert m("settings", {}) is False
    assert m("notas", {"do": "list"}) is False and m("enlaces", {}) is False
    assert m("owner_only", {}) is False and m("maintenance_notice", {}) is False
    assert m("personal_ai", {"do": "status"}) is False
    assert m("youtube_account", {"do": "poll"}) is False
    assert m("action", {"kind": "transcript"}) is False
    assert m("filekit", {"action": "list"}) is False
    assert m("community", {"do": "sync"}) is False
    assert m("feedback", {"do": "list"}) is False and m("feedback", {}) is False
    assert m("guidance", {}) is False and m("invitacion", {}) is False
    # Mutations and billable work.
    for op in ("ask", "image", "code", "command", "reinstall", "weather_settings"):
        assert m(op, {}) is True, op
    assert m("queue", {"do": "resend"}) is True
    assert m("admin", {"do": "allow"}) is True
    assert m("settings", {"set": {"x": 1}}) is True and m("settings", {"pin": "k"}) is True
    assert m("notas", {"do": "add"}) is True and m("enlaces", {"do": "next"}) is True
    assert m("owner_only", {"enabled": True}) is True
    assert m("maintenance_notice", {"active": True}) is True
    assert m("personal_ai", {"do": "add"}) is True
    assert m("youtube_account", {"do": "disconnect"}) is True
    assert m("action", {"kind": "download"}) is True
    assert m("filekit", {"action": "delete"}) is True
    assert m("community", {"do": "send"}) is True
    assert m("feedback", {"do": "submit"}) is True
    assert m("guidance", {"dismiss": True}) is True
    assert m("invitacion", {"refresh": True}) is True
    assert m("unknown_future_op", {}) is True  # fail-safe
    # Every registered op is classified (no crash on empty args).
    for op in miniapp.OPS:
        assert isinstance(m(op, {}), bool), op


def test_digest_ignores_volatile_fields():
    a = miniapp._request_digest("owner_only", {"enabled": True, "nonce": "aaa"})
    b = miniapp._request_digest("owner_only", {"enabled": True, "nonce": "bbb"})
    assert a == b  # rotating control nonce is not part of the intention
    assert a != miniapp._request_digest("owner_only", {"enabled": False, "nonce": "aaa"})
    assert a != miniapp._request_digest("admin", {"enabled": True})
