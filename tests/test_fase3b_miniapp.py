"""Fase 3b: mini-app bridge hardening (synthetic, no network)."""
import json

from michiflin import access, admin, miniapp


def test_route_unauthorized_never_burns_ledger(monkeypatch):
    monkeypatch.setattr(access, "bound_allowed", lambda entry: False)
    monkeypatch.setattr(admin, "is_allowed", lambda address: True)
    monkeypatch.setattr(miniapp, "_release_allows", lambda *a: True)

    def forbidden(*args, **kwargs):
        raise AssertionError("ledger must not be consumed")

    monkeypatch.setattr(miniapp, "_admit", forbidden)
    entry = {"addr": "guest@example.org", "chat": 1}
    # Malformed payloads included: unhashable lang, infinite retry.
    miniapp._route(1, entry, {"id": "r1", "op": "hello", "lang": [], "retry": float("inf")})


def test_respond_caps_oversized_body(monkeypatch):
    delivered = []
    monkeypatch.setattr(miniapp, "_status_allowed", lambda instance_id: True)
    monkeypatch.setattr(miniapp, "_deliver", lambda instance_id, rid, text: delivered.append(text))
    miniapp.respond(1, "big1", {"blob": "x" * (miniapp.ANSWER_ITEM_BYTES + 10)})
    assert len(delivered) == 1
    body = json.loads(delivered[0])
    assert body["ok"] is False
    assert len(delivered[0].encode()) < 1000


def test_health_detail_only_to_admins(monkeypatch):
    pushes = []
    monkeypatch.setattr(miniapp, "_apps", lambda: {
        "1": {"chat": 10, "addr": "guest@example.org"},
        "2": {"chat": 11, "addr": "admin@example.org"},
    })
    monkeypatch.setattr(admin, "is_admin", lambda address: address == "admin@example.org")
    monkeypatch.setattr(miniapp, "push", lambda chat_id, kind, data, notify="": pushes.append((chat_id, kind, data)))
    miniapp._on_health("models", "clave api caída", "api key down")
    by_chat = {chat_id: (kind, data) for chat_id, kind, data in pushes}
    assert by_chat[10][0] == "models_stale"
    assert "es" not in by_chat[10][1]
    assert by_chat[11][0] == "notice"
