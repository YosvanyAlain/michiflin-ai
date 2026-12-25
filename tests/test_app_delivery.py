"""Synthetic delivery tests: automatic apps must not race or discard data."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from michiflin import admin, app_compat, chat, config, live_web, miniapp, state

OWNER = "owner@example.invalid"
CHAT = 91


@pytest.fixture
def app_state(monkeypatch):
    old = {"chat": CHAT, "addr": OWNER, "build": "old-build", "locale": "en", "sent": time.time() - 3600,
           "serial": 0, "epoch": "test-epoch", "access_session": ""}
    monkeypatch.setitem(state.data, "apps", {"100": old})
    monkeypatch.setitem(state.data, "chat_interfaces", {})
    monkeypatch.setattr(state, "save", lambda: None)
    monkeypatch.setattr(config, "BOT_EPOCH", "test-epoch")
    monkeypatch.setattr(config, "BOT_EPOCH_STRICT", True)
    monkeypatch.setattr(config, "BOT_VERIFIED_CONTACTS_ONLY", False)
    monkeypatch.setattr(miniapp, "_verified_binding", lambda _entry: True)
    monkeypatch.setattr(miniapp.access, "bound_allowed", lambda entry: entry.get("addr") == OWNER)
    monkeypatch.setattr(admin, "is_allowed", lambda address: address == OWNER)
    monkeypatch.setattr(config, "service_access_allowed", lambda address: address == OWNER)
    monkeypatch.setattr(miniapp, "app_build", lambda: "new-build")
    monkeypatch.setattr(miniapp, "build", lambda: Path("/tmp/synthetic-app.xdc"))
    monkeypatch.setattr(chat, "sender", lambda: OWNER)
    monkeypatch.setattr(live_web, "_identity", lambda msg_id: (state.data["apps"][str(msg_id)], OWNER))
    monkeypatch.setattr(miniapp, "_upgraded", {})
    monkeypatch.setattr(miniapp, "_pointed", {})
    return old


@pytest.mark.parametrize("other", ["welcome", "point"])
def test_concurrent_first_welcome_and_pointer_send_at_most_one_app(app_state, monkeypatch, other):
    """A first delivery and a competing help path share one handoff lock."""
    state.data["apps"] = {}
    sent, errors = [], []
    entered, release = threading.Event(), threading.Event()

    def send(_chat_id, text="", **kwargs):
        if kwargs.get("viewtype") != "Webxdc":
            return 900
        sent.append(text)
        entered.set()
        assert release.wait(3)
        return 201

    monkeypatch.setattr(chat, "send", send)
    monkeypatch.setattr(miniapp, "latest_instance", lambda _chat: 0)
    def run(action):
        try:
            action()
        except BaseException as exc:
            errors.append(exc)
    first = threading.Thread(target=run, args=(lambda: miniapp.welcome(CHAT, "en"),), daemon=True)
    second_action = (lambda: miniapp.welcome(CHAT, "es")) if other == "welcome" else (lambda: miniapp.point_to_app(CHAT, "es"))
    second = threading.Thread(target=run, args=(second_action,), daemon=True)
    try:
        first.start()
        assert entered.wait(2)
        second.start()
    finally:
        release.set()
        first.join(3)
        if second.ident is not None:
            second.join(3)
    assert not first.is_alive() and not second.is_alive() and not errors
    assert len(sent) == 1 and "201" in state.data["apps"]


@pytest.mark.parametrize("path", ["welcome", "point"])
def test_older_authorized_app_is_never_automatically_replaced(app_state, monkeypatch, path):
    monkeypatch.setattr(miniapp, "latest_instance", lambda _chat: 0)
    send = mock.Mock(return_value=201)
    monkeypatch.setattr(chat, "send", send)
    if path == "welcome":
        miniapp.welcome(CHAT, "es")
    else:
        miniapp.point_to_app(CHAT, "es")
    assert not any(call.kwargs.get("viewtype") == "Webxdc" for call in send.call_args_list)
    assert set(state.data["apps"]) == {"100"}


def test_two_welcome_texts_after_a_transient_lookup_failure_are_deduplicated(app_state, monkeypatch):
    """A welcome followed by an automatic pointer must not send another welcome."""
    state.data["apps"] = {}
    sent = []

    def send(_chat, text="", **kwargs):
        sent.append((text, kwargs))
        return 200 + len(sent)

    def unreadable_message(*_args):
        raise ConnectionError("synthetic temporary core outage")

    monkeypatch.setattr(chat, "send", send)
    monkeypatch.setattr(chat, "rpc", lambda: SimpleNamespace(get_message=unreadable_message))
    monkeypatch.setattr(chat, "account", lambda: 1)
    miniapp.welcome(CHAT, "en")
    miniapp.point_to_app(CHAT, "es")
    apps = [text for text, kwargs in sent if kwargs.get("viewtype") == "Webxdc"]
    assert apps == [""]
    assert "201" in state.data["apps"]
    assert any("/app" in text for text, kwargs in sent if not kwargs.get("viewtype"))


def test_repeated_welcome_does_not_resend_a_known_current_app(app_state, monkeypatch):
    app_state.update(build="new-build", sent=time.time() - 3600)
    send = mock.Mock(return_value=201)
    monkeypatch.setattr(chat, "send", send)
    miniapp.welcome(CHAT, "es")
    send.assert_not_called()
    assert "100" in state.data["apps"]


def test_temporary_lookup_failure_does_not_automatically_replace_known_current_app(app_state, monkeypatch):
    app_state.update(build="new-build", sent=time.time() - 3600)
    monkeypatch.setattr(miniapp, "latest_instance", lambda _chat: 0)
    send = mock.Mock(return_value=201)
    monkeypatch.setattr(chat, "send", send)
    miniapp.point_to_app(CHAT, "es")
    assert all(not call.kwargs.get("viewtype") == "Webxdc" for call in send.call_args_list)
    assert "100" in state.data["apps"]


def test_foreign_epoch_binding_does_not_suppress_a_new_welcome(app_state, monkeypatch):
    app_state.update(build="new-build", epoch="older-identity", sent=time.time())
    send = mock.Mock(return_value=201)
    monkeypatch.setattr(chat, "send", send)
    miniapp.welcome(CHAT, "es")
    send.assert_called_once()
    assert set(state.data["apps"]) == {"100", "201"}


def test_first_contact_still_receives_one_app(app_state, monkeypatch):
    state.data["apps"] = {}
    send = mock.Mock(return_value=201)
    monkeypatch.setattr(chat, "send", send)
    miniapp.welcome(CHAT, "es")
    miniapp.welcome(CHAT, "en")
    send.assert_called_once()
    assert "201" in state.data["apps"]


@pytest.mark.parametrize('current_only', [False, True])
def test_app_command_replaces_current_and_retired(app_state, monkeypatch, current_only):
    from michiflin import commands

    monkeypatch.setattr(config, 'MINIAPP_CURRENT_ONLY', current_only)
    app_state.update(build="old-build" if current_only else "new-build", sent=time.time() - 3600)
    monkeypatch.setattr(miniapp, "latest_instance", lambda _chat: 0 if current_only else 100)
    send = mock.Mock(return_value=201)
    monkeypatch.setattr(chat, "send", send)
    commands.cmd_app(CHAT, [], "", "es")
    send.assert_called_once()
    assert set(state.data["apps"]) == {"100", "201"}
    if current_only:
        assert state.data["apps"]["100"]["superseded_by"] == 201
    else:  # window open: previous copies keep connecting until the cut-off
        assert "superseded_by" not in state.data["apps"]["100"]


def test_revoked_binding_does_not_suppress_a_new_welcome(app_state, monkeypatch):
    app_state.update(build="new-build", addr="revoked@example.invalid")
    send = mock.Mock(return_value=201)
    monkeypatch.setattr(chat, "send", send)
    miniapp.welcome(CHAT, "es")
    send.assert_called_once()
    assert set(state.data["apps"]) == {"100", "201"}


@pytest.mark.parametrize("path", ["welcome", "point"])
def test_regranted_recipient_does_not_get_an_automatic_duplicate(app_state, monkeypatch, path):
    # The prior binding remains unauthorized; its mere existence only blocks
    # automatic delivery. Nothing here reactivates or updates its old grant.
    guest = "guest@example.invalid"
    app_state.update(addr=guest, access_session="old-grant")
    original = dict(app_state)
    monkeypatch.setattr(chat, "sender", lambda: guest)
    monkeypatch.setattr(miniapp.access, "bound_allowed", lambda entry: entry.get("access_session") == "new-grant")
    monkeypatch.setattr(miniapp, "send_app", send_app := mock.Mock())
    monkeypatch.setattr(chat, "send", send_text := mock.Mock(return_value=202))
    if path == "welcome":
        miniapp.welcome(CHAT, "es")
    else:
        miniapp.point_to_app(CHAT, "es")
    send_app.assert_not_called()
    assert app_state == original and set(state.data["apps"]) == {"100"}
    if path == "point":
        assert send_text.call_count == 1
        assert not send_text.call_args.kwargs.get("viewtype")
        assert "/app" not in send_text.call_args.args[1]


@pytest.mark.parametrize('path', ['welcome', 'point'])
def test_current_only_retired_app_blocks_automatic_replacement_without_granting_access(app_state, monkeypatch, path):
    monkeypatch.setattr(config, 'MINIAPP_CURRENT_ONLY', True)
    monkeypatch.setattr(miniapp, 'latest_instance', lambda _chat: 0)
    monkeypatch.setattr(miniapp, 'send_app', send_app := mock.Mock())
    monkeypatch.setattr(chat, 'send', send_text := mock.Mock(return_value=202))
    original = dict(app_state)
    assert miniapp._instance(100) is None  # the old build cannot operate the bot
    assert miniapp._registered_app_for_sender(CHAT)  # but its existence must still block auto-delivery
    if path == 'welcome':
        miniapp.welcome(CHAT, 'es')
    else:
        miniapp.point_to_app(CHAT, 'es')
        assert '/app' in send_text.call_args.args[1]
    send_app.assert_not_called()
    assert state.data['apps']['100'] == original


def test_current_only_revoked_grant_is_not_treated_as_retired_authorized_app(app_state, monkeypatch):
    monkeypatch.setattr(config, 'MINIAPP_CURRENT_ONLY', True)
    monkeypatch.setattr(miniapp, 'latest_instance', lambda _chat: 0)
    monkeypatch.setattr(miniapp.access, 'bound_allowed', lambda _entry: False)
    monkeypatch.setattr(miniapp, 'send_app', send_app := mock.Mock())
    monkeypatch.setattr(chat, 'send', send_text := mock.Mock(return_value=202))
    miniapp.point_to_app(CHAT, 'es')
    send_app.assert_not_called()
    assert '/app' not in send_text.call_args.args[1]
    assert set(state.data['apps']) == {'100'}


def test_unknown_historical_address_blocks_automatic_delivery_conservatively(app_state, monkeypatch):
    app_state.update(addr="", access_session="old-grant")
    monkeypatch.setattr(miniapp.access, "bound_allowed", lambda _entry: False)
    monkeypatch.setattr(miniapp, "send_app", send_app := mock.Mock())
    miniapp.welcome(CHAT, "es")
    send_app.assert_not_called()


def test_authorized_hello_remembers_actual_app_language(app_state, monkeypatch):
    app_state.update(build="new-build", locale="en")
    update = {"serial": 1, "payload": {"t": "req", "id": "synthetic", "op": "hello", "lang": "es", "args": {}}}
    rpc = SimpleNamespace(get_webxdc_status_updates=lambda *_args: json.dumps([update]))
    monkeypatch.setattr(chat, "rpc", lambda: rpc)
    monkeypatch.setattr(chat, "account", lambda: 1)
    route = mock.Mock()
    monkeypatch.setattr(miniapp, "_route", route)
    miniapp.on_status_update(100)
    assert app_state["locale"] == "es"
    assert app_state["language_observed"] is True
    assert miniapp.observed_locale(CHAT) == "es"
    assert app_state["serial"] == 1
    route.assert_called_once()


def test_explicit_update_uses_the_observed_app_language(app_state, monkeypatch):
    app_state.update(build="current-build", locale="en")
    update = {"serial": 1, "payload": {"t": "req", "id": "synthetic", "op": "hello", "lang": "es", "args": {}}}
    rpc = SimpleNamespace(get_webxdc_status_updates=lambda *_args: json.dumps([update]))
    monkeypatch.setattr(chat, "rpc", lambda: rpc)
    monkeypatch.setattr(chat, "account", lambda: 1)
    monkeypatch.setattr(miniapp, "_route", mock.Mock())
    miniapp.on_status_update(100)
    send = mock.Mock(return_value=201)
    monkeypatch.setattr(miniapp, "replace_app", send)
    miniapp.op_reinstall(CHAT, {"_app_instance_id": 100}, miniapp.observed_locale(CHAT))
    send.assert_called_once_with(100, CHAT, "es", OWNER)


def test_unapproved_request_cannot_change_the_remembered_language(app_state, monkeypatch):
    app_state.update(build="new-build", locale="en")
    update = {"serial": 1, "payload": {"t": "req", "id": "synthetic", "op": "hello", "lang": "es", "args": {}}}
    rpc = SimpleNamespace(get_webxdc_status_updates=lambda *_args: json.dumps([update]))
    monkeypatch.setattr(chat, "rpc", lambda: rpc)
    monkeypatch.setattr(chat, "account", lambda: 1)
    monkeypatch.setattr(admin, "is_allowed", lambda _address: False)
    monkeypatch.setattr(miniapp, "_route", mock.Mock())
    miniapp.on_status_update(100)
    assert app_state["locale"] == "en"


def test_sweeper_reads_pending_updates_without_broadcasting_on_startup(app_state, monkeypatch):
    """A restart alone must not deliver an app or a maintenance notice to any chat."""
    from michiflin import maintenance

    other = {"chat": 92, "addr": "other@example.invalid", "build": "older", "locale": "en", "serial": 0}
    state.data["apps"]["101"] = other
    monkeypatch.setattr(maintenance, "get", lambda: {"revision": 3, "active": True})
    monkeypatch.setattr(maintenance, "silent", lambda: False)
    monkeypatch.setattr(maintenance, "sync_profile", mock.Mock())
    monkeypatch.setattr(miniapp, "on_status_update", mock.Mock())
    monkeypatch.setattr(miniapp, "_prune_seen", lambda: None)
    monkeypatch.setattr(miniapp.time, "sleep", mock.Mock(side_effect=StopIteration))
    send = mock.Mock()
    replace = mock.Mock()
    push = mock.Mock()
    monkeypatch.setattr(chat, "send", send)
    monkeypatch.setattr(miniapp, "replace_app", replace)
    monkeypatch.setattr(miniapp, "push", push)
    with pytest.raises(StopIteration):
        miniapp.sweep_forever()
    assert {call.args[0] for call in miniapp.on_status_update.call_args_list} == {100, 101}
    miniapp.time.sleep.assert_called_once_with(15.0)  # local fallback cadence, not an extra message
    send.assert_not_called()
    replace.assert_not_called()
    push.assert_not_called()


def test_reader_baseline_is_not_accepted_by_lite_package(app_state):
    assert app_compat.stable_v19_build("test-epoch", str(miniapp.APP_DIR), miniapp.APP_FILES) == ""
    assert not miniapp.compatible_build({"build":"3fdb13b2ed","epoch":"test-epoch"})
    assert miniapp.compatible_build({"build":miniapp.app_build(),"epoch":config.BOT_EPOCH})


def test_community_v19_admitted_only_during_update_window(app_state, monkeypatch):
    build = app_compat.community_v19_build(config.BOT_EPOCH, str(miniapp.APP_DIR), miniapp.APP_FILES)
    assert build and build != miniapp.app_build()
    entry = {"build": build, "epoch": config.BOT_EPOCH}
    monkeypatch.setattr(config, "MINIAPP_CURRENT_ONLY", False)
    assert miniapp.compatible_build(entry)
    monkeypatch.setattr(config, "MINIAPP_CURRENT_ONLY", True)
    assert not miniapp.compatible_build(entry)


def test_prism_v20_admitted_only_during_update_window(app_state, monkeypatch):
    build = app_compat.prism_v20_build(config.BOT_EPOCH, str(miniapp.APP_DIR), miniapp.APP_FILES)
    assert build and build != miniapp.app_build()
    entry = {"build": build, "epoch": config.BOT_EPOCH}
    monkeypatch.setattr(config, "MINIAPP_CURRENT_ONLY", False)
    assert miniapp.compatible_build(entry)
    monkeypatch.setattr(config, "MINIAPP_CURRENT_ONLY", True)
    assert not miniapp.compatible_build(entry)


def test_removed_baseline_fails_closed_even_with_tampered_snapshot(app_state, tmp_path):
    import shutil
    old=tmp_path/'stable-v19'
    shutil.copytree(Path(app_compat.__file__).parent/'compat/stable-v19',old)
    (old/'app.js').write_bytes(b'tampered')
    assert app_compat._uncached_pinned_build('test-epoch',str(miniapp.APP_DIR),miniapp.APP_FILES,old,{'app.js'},'international-v19')==''


def test_adding_unrelated_file_does_not_revive_retired_reader_package(app_state, tmp_path):
    import shutil
    current=tmp_path/'webxdc';shutil.copytree(miniapp.APP_DIR,current)
    (current/'synthetic-new.js').write_bytes(b'new asset')
    assert app_compat.stable_v19_build('test-epoch',str(current),(*miniapp.APP_FILES,'synthetic-new.js'))==''


def test_removed_reader_baseline_cannot_run_work_on_lite_server(app_state):
    assert not miniapp.compatible_build({'build':'3fdb13b2ed','epoch':'test-epoch'})


def test_hello_from_old_app_does_not_create_a_new_instance(app_state, monkeypatch):
    """A hello is not consent to send a new instance."""
    from concurrent.futures import Future

    class Immediate:
        def submit(self, function, *args):
            future = Future()
            try:
                future.set_result(function(*args))
            except Exception as exc:
                future.set_exception(exc)
            return future

    state.data["apps"]["101"] = {"chat": 92, "addr": "other@example.invalid", "build": "old-build"}
    monkeypatch.setitem(miniapp.OPS, "hello", lambda _chat, _args, _locale: {"hello": True})
    monkeypatch.setattr(miniapp, "_workers", Immediate())
    monkeypatch.setattr(miniapp, "respond", mock.Mock())
    monkeypatch.setattr(miniapp, "_local_ai_disclosure", lambda _instance: None)
    monkeypatch.setattr(state, "maintenance_active", lambda: False)
    monkeypatch.setattr(state, "maintenance_interrupted", lambda _generation: False)
    replace = mock.Mock(return_value=201)
    monkeypatch.setattr(miniapp, "replace_app", replace)
    miniapp.handle(100, dict(app_state), {"id": "interactive-hello", "op": "hello", "lang": "es", "args": {}})
    replace.assert_not_called()
    assert "100" in state.data["apps"] and "101" in state.data["apps"]


def test_invitee_bootstrap_does_not_upgrade_an_inactive_chat(app_state, monkeypatch):
    """Only a missing first welcome may be recovered at startup."""
    from contextlib import nullcontext
    from michiflin import app, community, identity_guard, maintenance

    monkeypatch.setattr(config, "INVITE_AUTO_ACCESS", True)
    monkeypatch.setattr(maintenance, "silent", lambda: False)
    monkeypatch.setattr(community, "addresses", lambda: [OWNER])
    monkeypatch.setattr(community, "record", lambda _address: {"chat": CHAT})
    monkeypatch.setattr(identity_guard, "authorized_chat", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(chat, "recipient_guard", lambda *_args, **_kwargs: nullcontext())
    monkeypatch.setattr(miniapp, "_bound_apps", lambda _chat: [app_state])
    welcome = mock.Mock()
    monkeypatch.setattr(miniapp, "welcome", welcome)
    bot = SimpleNamespace(rpc=SimpleNamespace(get_chat_contacts=lambda *_args: [11]))
    previous_sender, previous_person = chat.sender(), state.acting_as()
    try:
        app._bootstrap_invitees(bot, 1)
    finally:
        chat.set_sender(previous_sender)
        state.act_as(previous_person)
    welcome.assert_not_called()


def test_double_explicit_update_is_coalesced_without_deleting_original(app_state, monkeypatch):
    entered, release, errors = threading.Event(), threading.Event(), []
    calls = []
    def replace(instance, chat_id, locale, address):
        calls.append((instance, chat_id, locale, address))
        entered.set()
        assert release.wait(3)
        return 201
    monkeypatch.setattr(miniapp, "replace_app", replace)
    results = []
    def request():
        try:
            results.append(miniapp.op_reinstall(CHAT, {"_app_instance_id": 100}, "en"))
        except BaseException as exc:
            errors.append(exc)
    one, two = threading.Thread(target=request), threading.Thread(target=request)
    try:
        one.start()
        assert entered.wait(2)
        two.start()
    finally:
        release.set()
        one.join(3)
        if two.ident is not None:
            two.join(3)
    assert not errors and not one.is_alive() and not two.is_alive()
    assert calls == [(100, CHAT, "en", OWNER)] and "100" in state.data["apps"]
    assert len(results) == 2 and all(item["sent"] for item in results)
    assert sum(bool(item.get("already")) for item in results) == 1


def test_old_app_manual_update_uses_server_instance_not_client_spoof(app_state, monkeypatch):
    from concurrent.futures import Future
    class Immediate:
        def submit(self, function, *args):
            future = Future()
            try:
                future.set_result(function(*args))
            except Exception as exc:
                future.set_exception(exc)
            return future
    monkeypatch.setattr(miniapp, "_workers", Immediate())
    monkeypatch.setattr(miniapp, "respond", mock.Mock())
    monkeypatch.setattr(state, "maintenance_active", lambda: False)
    monkeypatch.setattr(state, "maintenance_interrupted", lambda _generation: False)
    replace = mock.Mock(return_value=201)
    monkeypatch.setattr(miniapp, "replace_app", replace)
    miniapp.handle(100, dict(app_state), {"id": "install", "op": "reinstall", "lang": "en", "args": {"_app_instance_id": 999}})
    replace.assert_called_once_with(100, CHAT, "en", OWNER)
    assert "100" in state.data["apps"]


def test_old_app_keeps_owner_access_controls_but_not_normal_work(app_state, monkeypatch):
    from concurrent.futures import Future
    class Immediate:
        def submit(self, function, *args):
            future = Future()
            try:
                future.set_result(function(*args))
            except Exception as exc:
                future.set_exception(exc)
            return future
    monkeypatch.setattr(miniapp, "_workers", Immediate())
    monkeypatch.setattr(state, "maintenance_active", lambda: False)
    monkeypatch.setattr(state, "maintenance_interrupted", lambda _generation: False)
    monkeypatch.setattr(config, "is_owner_admin", lambda address: address == OWNER)
    response = mock.Mock()
    monkeypatch.setattr(miniapp, "respond", response)
    admin_op, work = mock.Mock(return_value={"ok": True}), mock.Mock(return_value={"ok": True})
    monkeypatch.setitem(miniapp.OPS, "admin", admin_op)
    monkeypatch.setitem(miniapp.OPS, "ask", work)
    miniapp.handle(100, dict(app_state), {"id": "owner-control", "op": "admin", "lang": "es", "args": {"do": "allow_one"}})
    admin_op.assert_called_once()
    miniapp.handle(100, dict(app_state), {"id": "old-work", "op": "ask", "lang": "es", "args": {}})
    work.assert_not_called()
    assert "Pedir app nueva" in response.call_args.args[3]


def test_old_app_guest_cannot_bypass_owner_control_gate(app_state, monkeypatch):
    monkeypatch.setattr(config, "is_owner_admin", lambda _address: False)
    monkeypatch.setattr(state, "maintenance_active", lambda: False)
    response, administrative = mock.Mock(), mock.Mock()
    monkeypatch.setattr(miniapp, "respond", response)
    monkeypatch.setitem(miniapp.OPS, "admin", administrative)
    miniapp.handle(100, dict(app_state), {"id": "guest-control", "op": "admin", "lang": "es", "args": {"do": "allow_one"}})
    administrative.assert_not_called()
    assert "Pedir app nueva" in response.call_args.args[3]


def test_owner_can_regrant_one_guest_from_preserved_old_app(app_state, monkeypatch):
    """An upgrade must not lock the real owner out of the access controls."""
    from concurrent.futures import Future
    from michiflin import access
    class Immediate:
        def submit(self, function, *args):
            future = Future()
            try:
                future.set_result(function(*args))
            except Exception as exc:
                future.set_exception(exc)
            return future

    guest = "friend@example.invalid"
    access.reset()
    monkeypatch.setattr(config, "OWNER_ADDRESS", OWNER)
    monkeypatch.setattr(config, "OWNER_BACKUP_ADDRESS", "")
    monkeypatch.setattr(config, "OWNER_ONLY", True)
    monkeypatch.setattr(config, "INVITE_AUTO_ACCESS", False)
    monkeypatch.setattr(config, "MAINTENANCE_MODE", False)
    monkeypatch.setattr(config, "service_access_allowed", access.service_allowed)
    monkeypatch.setattr(miniapp, "_workers", Immediate())
    monkeypatch.setattr(state, "maintenance_active", lambda: False)
    monkeypatch.setattr(state, "maintenance_interrupted", lambda _generation: False)
    monkeypatch.setattr(state, "work_interrupted", lambda *_args: False)
    monkeypatch.setattr(admin, "_set_blocked_contact", lambda *_args: True)
    monkeypatch.setattr(admin, "snapshot", lambda: {})
    monkeypatch.setattr(miniapp.usage, "report", lambda *_args: {})
    monkeypatch.setattr(miniapp.perf, "snapshot", lambda: {})
    monkeypatch.setitem(state.data, "access", {"allowed": [], "blocked": [], "attempts": {}, "alerts": True})
    app_state["build"] = app_compat.stable_v19_build("test-epoch", str(miniapp.APP_DIR), miniapp.APP_FILES)
    response = mock.Mock()
    monkeypatch.setattr(miniapp, "respond", response)
    try:
        nonce = access.snapshot()["nonce"]
        miniapp.handle(100, dict(app_state), {"id": "grant-one", "op": "admin", "lang": "es", "session": miniapp.BOOT_SESSION,
                                               "args": {"do": "allow_one", "address": guest, "minutes": 60, "nonce": nonce}})
        assert access.service_allowed(guest)
        assert not access.service_allowed("someone-else@example.invalid")
        assert not access.bound_allowed({"chat": 92, "addr": guest, "access_session": "old-grant"})
        assert response.call_args.args[2]["message"] == "Hecho."
        assert not response.call_args.args[3]
    finally:
        access.reset()


@pytest.mark.parametrize('old', ['925b474bbe', '35e3d9314d', 'c7544a8050'])
def test_retired_packages_do_not_regain_access(app_state, monkeypatch, old):
    monkeypatch.setattr(config, 'MINIAPP_CURRENT_ONLY', True)
    assert not miniapp.compatible_build({'build':old, 'epoch':'test-epoch'})
    assert not miniapp.discloses_infobars({'build':old, 'epoch':'test-epoch'})
    monkeypatch.setattr(config, 'BOT_EPOCH', 'unrelated-epoch')
    assert not miniapp.compatible_build({'build':old, 'epoch':'test-epoch'})


@pytest.mark.parametrize('existing', [0, 100])
def test_explicit_device_recovery_sends_copy_even_when_server_retains_message(app_state, monkeypatch, existing):
    app_state.update(build='new-build')
    original = dict(app_state)
    monkeypatch.setattr(miniapp, 'latest_instance', lambda _chat: existing)
    send = mock.Mock(return_value=201)
    monkeypatch.setattr(chat, 'send', send)
    assert miniapp.request_app(CHAT, 'es', recover=True) == 201
    send.assert_called_once()
    assert send.call_args.kwargs['viewtype'] == 'Webxdc'
    assert state.data['apps']['100'] == original  # window open: not retired
    assert set(state.data['apps']) == {'100', '201'}


def test_consecutive_explicit_recoveries_send_one_copy(app_state, monkeypatch):
    app_state.update(build='new-build')
    monkeypatch.setattr(miniapp, 'latest_instance', lambda _chat: 201)
    send = mock.Mock(return_value=201)
    monkeypatch.setattr(chat, 'send', send)
    assert miniapp.request_app(CHAT, 'es', recover=True) == 201
    assert miniapp.request_app(CHAT, 'es', recover=True) == 201
    assert sum(c.kwargs.get('viewtype') == 'Webxdc' for c in send.call_args_list) == 1


def test_failed_explicit_recovery_does_not_claim_success_or_block_a_later_attempt(app_state, monkeypatch):
    app_state.update(build='new-build')
    monkeypatch.setattr(miniapp, 'latest_instance', lambda _chat: 100)
    monkeypatch.setattr(miniapp, 'send_app', send := mock.Mock(side_effect=[0, 201]))
    assert miniapp.request_app(CHAT, 'es', recover=True) == 0
    assert miniapp.request_app(CHAT, 'es', recover=True) == 201
    assert send.call_count == 2
    assert set(state.data['apps']) == {'100'}


@pytest.mark.parametrize('allowed,verified', [(False, True), (True, False), (False, False)])
def test_recovery_never_bypasses_current_access_or_verified_binding(app_state, monkeypatch, allowed, verified):
    app_state.update(build='new-build')
    monkeypatch.setattr(admin, 'is_allowed', lambda _addr: allowed)
    monkeypatch.setattr(miniapp, '_verified_binding', lambda _entry: verified)
    monkeypatch.setattr(miniapp, 'send_app', send := mock.Mock())
    assert miniapp.request_app(CHAT, 'es', recover=True) == 0
    send.assert_not_called()


def test_recovery_does_not_reactivate_a_revoked_historical_binding(app_state, monkeypatch):
    monkeypatch.setattr(miniapp.access, 'bound_allowed', lambda _entry: False)
    monkeypatch.setattr(miniapp, 'send_app', send := mock.Mock())
    monkeypatch.setattr(chat, 'send', mock.Mock(return_value=202))
    assert miniapp.request_app(CHAT, 'es', recover=True) == 0
    send.assert_not_called()


def test_recovery_command_forwards_explicit_flag(app_state, monkeypatch):
    from michiflin import commands
    monkeypatch.setattr(miniapp, 'request_app', request := mock.Mock(return_value=201))
    commands.cmd_app(CHAT, ['recuperar'], '', 'es')
    request.assert_called_once_with(CHAT, 'es', recover=True)


def test_plain_app_recovers_unavailable_message_preserving_local_data(app_state, monkeypatch):
    app_state.update(build='new-build')
    original = dict(app_state)
    monkeypatch.setattr(chat, 'send', send := mock.Mock(return_value=201))
    assert miniapp.request_app(CHAT, 'es') == 201
    assert send.call_args.kwargs['viewtype'] == 'Webxdc'
    assert 'actualizado' not in send.call_args.args[1]
    assert state.data['apps']['100'] == original  # window open: not retired
    assert set(state.data['apps']) == {'100', '201'}
    assert miniapp._instance(100) is not None  # previous keeps connecting in window
    assert miniapp._instance(201) is not None


def test_repeated_explicit_app_requests_always_answer_and_coalesce_double_taps(app_state, monkeypatch):
    app_state.update(build='new-build')
    monkeypatch.setattr(miniapp, 'latest_instance', lambda _chat: 201)
    monkeypatch.setattr(chat, 'send', send := mock.Mock(return_value=201))
    assert miniapp.request_app(CHAT, 'es') == 201
    assert miniapp.request_app(CHAT, 'es') == 201
    assert send.call_count == 2
    assert send.call_args_list[0].kwargs.get('viewtype') == 'Webxdc'
    assert not send.call_args_list[1].kwargs.get('viewtype')
    assert '/app' in send.call_args_list[1].args[1]


def test_missing_message_passive_pointer_explains_recovery_without_claiming_client_copy(app_state, monkeypatch):
    app_state.update(build='new-build')
    monkeypatch.setattr(miniapp, 'latest_instance', lambda _chat: 0)
    monkeypatch.setattr(chat, 'send', send := mock.Mock(return_value=202))
    miniapp.point_to_app(CHAT, 'es')
    assert '/app' in send.call_args.args[1]
    assert 'no se ha eliminado' not in send.call_args.args[1]
    assert not send.call_args.kwargs.get('viewtype')


@pytest.mark.parametrize('strict', [False, True])
def test_superseded_copy_cannot_route_or_receive_even_without_release_fence(app_state, monkeypatch, strict):
    monkeypatch.setattr(config, 'MINIAPP_CURRENT_ONLY', strict)
    monkeypatch.setattr(config, 'REVOKE_LEGACY_MINIAPPS', strict)
    app_state.update(build='new-build')
    admitted = dict(app_state)
    monkeypatch.setattr(chat, 'send', mock.Mock(return_value=201))
    miniapp.request_app(CHAT, 'es')
    if not strict:  # window open: previous copy still routes/receives
        assert miniapp._release_allows(100, admitted)
        assert miniapp._status_allowed(100)
        return
    assert not miniapp._release_allows(100, admitted)
    assert not miniapp._status_allowed(100)
    monkeypatch.setattr(chat, 'send_update', update := mock.Mock())
    assert not miniapp._send_status(100, {'t': 'push'})
    update.assert_not_called()
    assert miniapp._status_allowed(201)


def test_replacement_failure_keeps_old_copy_and_all_server_data(app_state, monkeypatch):
    app_state.update(build='new-build')
    original = dict(app_state)
    jobs = [{'id': 'preserved', 'status': 'held'}]
    monkeypatch.setitem(state.data, 'jobs', jobs)
    monkeypatch.setattr(chat, 'send', mock.Mock(return_value=0))
    assert miniapp.request_app(CHAT, 'es') == 0
    assert state.data['apps']['100'] == original
    assert miniapp._instance(100) is not None
    assert state.data['jobs'] is jobs


def test_replacement_does_not_retire_other_people_or_another_epoch(app_state, monkeypatch):
    app_state.update(build='new-build')
    other = {**app_state, 'addr': 'other@example.invalid'}
    foreign = {**app_state, 'epoch': 'other-epoch'}
    state.data['apps'].update({'101': other, '102': foreign})
    monkeypatch.setattr(chat, 'send', mock.Mock(return_value=201))
    miniapp.request_app(CHAT, 'es')
    assert 'superseded_by' not in other
    assert 'superseded_by' not in foreign


def test_recovery_after_short_double_tap_gap_replaces_again(app_state, monkeypatch):
    app_state.update(build='new-build')
    monkeypatch.setattr(chat, 'send', mock.Mock(return_value=201))
    assert miniapp.request_app(CHAT, 'es') == 201
    state.data['apps']['201']['sent'] -= miniapp.APP_REQUEST_GAP + 1
    monkeypatch.setattr(chat, 'send', mock.Mock(return_value=202))
    assert miniapp.request_app(CHAT, 'es') == 202
    assert miniapp._instance(100) is not None and miniapp._instance(201) is not None
    assert miniapp._instance(202) is not None
