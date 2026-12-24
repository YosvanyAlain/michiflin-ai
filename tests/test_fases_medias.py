"""Fases 1-2 correcciones medias: alcance por rol, topes, libros, aviso, agente."""
from __future__ import annotations

import pytest

from michiflin import access, chat, commands, config, miniapp, queue, state

GUEST = "guest@example.org"
OTHER = "other@example.org"
OWNER = "owner@example.org"


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(config, "OWNER_ADDRESS", OWNER)
    monkeypatch.setattr(config, "ADMIN_ADDRESSES", {OWNER})
    monkeypatch.setattr(state, "data", {
        "settings": dict(config.DEFAULTS), "prefs": {}, "flags": {},
        "jobs": {
            "1": {"id": "1", "chat": 1, "addr": OTHER, "status": "queued"},
            "2": {"id": "2", "chat": 2, "addr": OTHER, "status": "downloading"},
            "3": {"id": "3", "chat": 3, "addr": GUEST, "status": "queued"},
        },
        "sent": [], "people": {}, "usage": {}, "cooldowns": {}, "reasons": {},
        "remaining": {}, "notes": {}, "link_queue": {},
    })
    monkeypatch.setattr(state, "_save_soon", lambda: None)
    monkeypatch.setattr(state, "save", lambda: None)
    monkeypatch.setattr(access, "job_allowed", lambda job: True)
    yield
    chat.set_sender("")


def capture(monkeypatch, sender):
    sent = []
    monkeypatch.setattr(chat, "text", lambda chat_id, text, **kw: sent.append(text))
    chat.set_sender(sender)
    return sent


def test_own_counts_ignore_other_people():
    assert queue.own_active_count(GUEST) == 1
    assert queue.own_ahead_count(state.data["jobs"]["3"]) == 0
    state.data["jobs"]["0"] = {"id": "0", "chat": 3, "addr": GUEST, "status": "queued"}
    assert queue.own_ahead_count(state.data["jobs"]["3"]) == 1


def test_estado_health_model_normal_hide_globals(monkeypatch):
    sent = capture(monkeypatch, GUEST)
    commands.cmd_estado(3, [], "", "es")
    commands.cmd_health(3, [], "", "es")
    commands.cmd_model(3, [], "", "es")
    text = "\n".join(sent)
    assert "tu cola 1" in text and "Tu cola: 1" in text
    for leak in ("disco libre", "reinicio", "ffmpeg", "uso/límite", "/"):
        if leak == "/":
            continue
        assert leak not in text


def test_estado_health_admin_keep_full_view(monkeypatch):
    sent = capture(monkeypatch, OWNER)
    commands.cmd_estado(1, [], "", "es")
    commands.cmd_health(1, [], "", "es")
    text = "\n".join(sent)
    assert "cola 3 activa" in text and "disco libre" in text


def test_miniapp_views_redact_for_normal(monkeypatch):
    capture(monkeypatch, GUEST)
    health = miniapp.health_view()
    assert health["active"] == 1
    assert health["disk_free"] is None and health["queue_bytes"] is None
    assert health["restart"] is None and health["tools"] == {}
    estado = miniapp.op_estado(3, {}, "es")
    assert estado["active_jobs"] == 1
    models = miniapp.models_view()
    for provider in models["providers"]:
        if not provider["personal"]:
            assert provider["used"] == 0 and provider["daily"] == 0
            assert all(m["used"] == 0 and m["daily"] == 0 for m in provider["models"])


def test_note_cap_boundary(monkeypatch):
    capture(monkeypatch, GUEST)
    ok = miniapp.op_notas(3, {"do": "add", "text": "x" * miniapp.MAX_NOTE_CHARS}, "es")
    assert ok["ok"]
    with pytest.raises(miniapp.AppError):
        miniapp.op_notas(3, {"do": "add", "text": "x" * (miniapp.MAX_NOTE_CHARS + 1)}, "es")


def test_payload_cap_boundary(monkeypatch):
    # handle() must reject just over the ceiling with a clear error, before dispatch.
    replies = []
    monkeypatch.setattr(miniapp, "respond", lambda i, rid, data, error="": replies.append(error))
    monkeypatch.setattr(miniapp, "_release_allows", lambda i, e: True)
    monkeypatch.setattr(miniapp, "_verified_binding", lambda e: True)
    monkeypatch.setattr(miniapp.access, "bound_allowed", lambda e: True)
    monkeypatch.setattr(miniapp.admin, "is_allowed", lambda a: True)
    monkeypatch.setattr(miniapp.config, "service_access_allowed", lambda a: True)
    entry = {"chat": 3, "addr": GUEST}
    # {"text":"..."} overhead is 11 bytes with compact separators.
    over = "x" * (miniapp.MAX_REQUEST_BYTES - 10)
    miniapp.handle(9, entry, {"id": "r1", "op": "notas", "lang": "es",
                              "args": {"text": over}})
    assert replies and "demasiado grande" in replies[-1]


def test_gutenberg_timeout_is_error_not_empty_ok(monkeypatch):
    import requests
    from michiflin import book_legacy, book_library

    def timeout(*a, **kw):
        raise requests.Timeout("slow")

    monkeypatch.setattr(book_library, "bounded_source_search", timeout)
    with pytest.raises(book_library.BookError) as exc:
        book_legacy.search("a" * 64, "gutenberg", "cervantes", 1, "", locale="es")
    assert str(exc.value) == "network_timeout"
    assert book_library.failure_code(requests.Timeout()) == "network_timeout"


def test_remove_warns_securejoin(monkeypatch):
    from michiflin import admin as admin_mod
    sent = capture(monkeypatch, OWNER)
    monkeypatch.setattr(admin_mod, "revoke", lambda address, block=False: True)
    commands.cmd_admin(1, ["remove"], GUEST, "es")
    assert "SecureJoin" in sent[-1]


def test_agent_greeting_feedback_library(monkeypatch):
    from michiflin import agent, book_library
    sent = capture(monkeypatch, GUEST)
    agent.handle(3, "Hola, ¿qué puedes hacer?", "es")
    assert "fuentes" in sent[-1] or "Michiflin" in sent[-1]
    agent.handle(3, "Quiero enviar una sugerencia", "es")
    assert "sugerencia:" in sent[-1]
    monkeypatch.setattr(book_library, "bounded_source_search",
                        lambda *a, **kw: {"books": [{"title": "Don Quijote", "authors": ["Cervantes"]}]})
    agent.handle(3, "busca un libro de Cervantes", "es")
    assert "Don Quijote" in sent[-1]


def test_live_deny_unavailable_and_logs(monkeypatch, caplog):
    import json as _json
    import logging
    from michiflin import live_web
    sent = []
    monkeypatch.setattr(live_web, "_identity", lambda i: ({"chat": 3}, OWNER))
    monkeypatch.setattr(live_web.admin, "is_admin", lambda a: True)
    monkeypatch.setattr(live_web.state, "maintenance_active", lambda: False)
    import michiflin.miniapp as _m
    monkeypatch.setattr(_m, "compatible_build", lambda e: True)
    class RPC:
        def send_webxdc_realtime_data(self, acc, inst, data):
            sent.append(_json.loads(bytes(data)))
    monkeypatch.setattr(live_web.chat, "rpc", lambda: RPC())
    monkeypatch.setattr(live_web.chat, "account", lambda: 1)
    with caplog.at_level(logging.WARNING, logger="michiflin.live_web"):
        live_web._deny(42, "a" * 32, "es")
    assert sent and sent[0]["error"] == "unavailable"
    assert "deny_unavailable" in caplog.text and "a" * 32 not in caplog.text
