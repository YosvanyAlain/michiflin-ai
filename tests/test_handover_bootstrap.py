"""Regression: a fresh miniapp must bootstrap through the armed replay fence.

QA en vivo (2026-12-23): the shipped WebXDC builds request ids as 20 random
base36 characters with no embedded timestamp, while hold_update only let
session-less requests through when the id was the older 13-character
timestamped format. A new instance (no stored botSession) therefore got
silence on hello and could never learn the current session; the same applied
to any instance after a bot restart rotated BOOT_SESSION.

The fence exists so requests queued before a cutover are not executed by the
new deployment against restored state (double work/charges). The fix must not
open it to those queued requests or to revoked instances:

- hello with the shipped 20-char id is exempt: it is a read-only SAFE_REPLAY
  bootstrap, and instance admission/revocation is decided by the caller
  before the fence and rechecked in _route/handle, so a superseded,
  incompatible or unbound instance never reaches it.
- Every other session-less request still needs a post-cutoff timestamp in
  its id (legacy 13-char or the aligned 20-char client format).
"""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest import mock

import pytest

BOUNDARY = 1_793_676_800  # same synthetic cutoff as the other fence tests
SESSION = "current-boot-session"
# Exactly what the shipped core.js generates: 10 crypto bytes, each rendered
# as two base36 chars, sliced to 20. No timestamp anywhere in it.
SHIPPED_RID20 = "0a1b2c3d4e5f6g7h8i9j"


def base36(number: int) -> str:
    alphabet = "0123456789abcdefghijklmnopqrstuvwxyz"
    result = ""
    while number:
        number, remainder = divmod(number, 36)
        result = alphabet[remainder] + result
    return result or "0"


def rid13(when_s: int) -> str:
    return base36(when_s * 1000) + "abcde"


def rid20(when_s: int) -> str:
    """Aligned client format: 8-char base36 ms timestamp + 12 random chars."""
    return base36(when_s * 1000).rjust(8, "0") + "x7k2p9q4w8z1"


@pytest.fixture
def armed(monkeypatch):
    from michiflin import handover, state
    monkeypatch.setenv("MICHIFLIN_CLEAN_REPLAY_FENCE_REQUIRED", "1")
    monkeypatch.setitem(state.data, "flags",
                        {handover.CLEAN_FLAG: {"version": 1, "cutoff": BOUNDARY}})
    monkeypatch.setitem(state.data, handover.HOLD, {})
    monkeypatch.setattr(state, "save", lambda: None)
    return handover


def req(rid, op="hello", session=""):
    return {"t": "req", "id": rid, "op": op, "args": {}, "session": session}


def test_shipped_rid20_hello_bootstraps_without_session(armed):
    # The exact QA failure: fresh instance, session "", shipped rid format.
    assert not armed.hold_update(req(SHIPPED_RID20), SESSION)
    # Same after a bot restart: the stored session is stale, not current.
    assert not armed.hold_update(req(SHIPPED_RID20, session="stale-session"), SESSION)
    # Clock skew / queued pre-cutover hello in the aligned format: hello is
    # read-only, so answering it executes nothing from before the cutoff.
    assert not armed.hold_update(req(rid20(BOUNDARY - 3600)), SESSION)


def test_hello_exemption_is_narrow(armed):
    # Only t=req + op=hello + the shipped 20-char shape. Anything else with
    # no session and no post-cutoff timestamp stays held, hello included.
    assert armed.hold_update({"t": "req_chunk", "id": SHIPPED_RID20, "op": "hello"}, SESSION)
    assert armed.hold_update(req(SHIPPED_RID20[:-1]), SESSION)          # 19 chars
    assert armed.hold_update(req(SHIPPED_RID20 + "k"), SESSION)         # 21 chars
    assert armed.hold_update(req(SHIPPED_RID20.upper()), SESSION)       # not base36-lower
    assert armed.hold_update(req("unknown-format"), SESSION)
    assert armed.hold_update(req(rid13(BOUNDARY - 1)), SESSION)         # legacy old hello


def test_sessionless_non_hello_still_needs_post_cutoff_timestamp(armed):
    for op in ("estado", "ask", "notas", "code", "repair", "models"):
        # A queued pre-cutover request from the shipped client stays held:
        # exempting it would replay possibly billable work after a restore.
        assert armed.hold_update(req(SHIPPED_RID20, op=op), SESSION), op
        assert armed.hold_update(req(rid20(BOUNDARY - 1), op=op), SESSION), op
        assert armed.hold_update(req(rid13(BOUNDARY - 1), op=op), SESSION), op
        # Fresh requests in either timestamped format pass without a session,
        # so a mutation after a restart gets session_changed, not silence.
        assert not armed.hold_update(req(rid20(BOUNDARY + 1), op=op), SESSION), op
        assert not armed.hold_update(req(rid13(BOUNDARY + 1), op=op), SESSION), op
    # Chunked code requests follow the same rule via their id.
    assert armed.hold_update({"t": "req_chunk", "id": SHIPPED_RID20}, SESSION)
    assert not armed.hold_update({"t": "req_chunk", "id": rid20(BOUNDARY + 1)}, SESSION)
    # A current session still passes regardless of id shape (QA-verified).
    assert not armed.hold_update(req(SHIPPED_RID20, op="estado", session=SESSION), SESSION)


def _dispatch(monkeypatch, updates, entry):
    from michiflin import access, chat, miniapp
    rpc = SimpleNamespace(get_webxdc_status_updates=lambda *_a: json.dumps(updates))
    miniapp._paused.clear()
    with mock.patch.object(miniapp, "_instance", return_value=entry), \
         mock.patch.object(access, "bound_allowed", return_value=True), \
         mock.patch.object(miniapp, "_verified_binding", return_value=True), \
         mock.patch.object(chat, "rpc", return_value=rpc), \
         mock.patch.object(chat, "account", return_value=1), \
         mock.patch.object(miniapp, "_route") as route:
        miniapp.on_status_update(22)
    return route


def test_dispatch_routes_rid20_hello_and_holds_the_rest(armed, monkeypatch):
    from michiflin import state
    entry = {"serial": 0, "addr": "person@example.invalid", "chat": 17, "build": "current"}
    updates = [
        {"serial": 1, "payload": req(SHIPPED_RID20)},                              # bootstrap
        {"serial": 2, "payload": req(SHIPPED_RID20, op="notas")},                 # queued work
        {"serial": 3, "payload": req(rid13(BOUNDARY - 1))},                       # legacy old
        {"serial": 4, "payload": req(rid20(BOUNDARY + 1), op="estado")},          # fresh aligned
    ]
    route = _dispatch(monkeypatch, updates, entry)
    assert [call.args[2]["id"] for call in route.call_args_list] == [SHIPPED_RID20, rid20(BOUNDARY + 1)]
    assert entry["serial"] == 4
    assert sorted(state.data[armed.HOLD]["updates"]) == ["22:2", "22:3"]


def test_revoked_instances_never_reach_the_hello_exemption(armed, monkeypatch):
    """Superseded / incompatible / unbound instances are stopped before the
    fence, so exempting hello does not reopen them."""
    from michiflin import access, chat, config, miniapp, state

    updates = [{"serial": 1, "payload": req(SHIPPED_RID20)}]
    rpc = SimpleNamespace(get_webxdc_status_updates=lambda *_a: json.dumps(updates))
    miniapp._paused.clear()

    def attempt(entry, *, current_only=False, bound=True):
        monkeypatch.setitem(state.data, "apps", {"22": entry})
        monkeypatch.setattr(config, "MINIAPP_CURRENT_ONLY", current_only)
        monkeypatch.setattr(config, "REVOKE_LEGACY_MINIAPPS", current_only)
        with mock.patch.object(access, "bound_allowed", return_value=bound), \
             mock.patch.object(miniapp, "_verified_binding", return_value=True), \
             mock.patch.object(chat, "rpc", return_value=rpc) as rpc_mock, \
             mock.patch.object(chat, "account", return_value=1), \
             mock.patch.object(miniapp, "_route") as route:
            miniapp.on_status_update(22)
        route.assert_not_called()
        return rpc_mock

    base = {"serial": 0, "addr": "person@example.invalid", "chat": 17,
            "build": miniapp.app_build(), "epoch": config.BOT_EPOCH}
    # Superseded by a newer copy: _instance denies it, updates never read.
    attempt({**base, "superseded_by": 23}).assert_not_called()
    # Retired build under the production current-only policy.
    attempt({**base, "build": "retiredbuild"}, current_only=True).assert_not_called()
    # Binding revoked (access removed): read is refused before the fence.
    attempt(dict(base), bound=False).assert_not_called()
