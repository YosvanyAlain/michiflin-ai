"""Fase 3b: agent/AI hardening (synthetic, no network)."""
from michiflin import agent, chat, images, local_ai, smart_agent


def test_smart_agent_url_only_web_ports():
    assert smart_agent._url("https://example.org/page")
    assert smart_agent._url("https://example.org:443/page")
    assert smart_agent._url("http://example.org:80/page")
    assert smart_agent._url("http://example.org:2379/v2/keys") == ""
    assert smart_agent._url("https://example.org:6379/") == ""
    assert smart_agent._url("http://example.org:443/") == ""


def test_secret_shaped_text_never_reaches_search_without_local_model(monkeypatch):
    sent = []
    searched = []
    monkeypatch.setattr(chat, "text", lambda chat_id, text: sent.append(text))
    monkeypatch.setattr(chat, "sender", lambda: "guest@example.org")
    monkeypatch.setattr(local_ai, "privacy_mode", lambda: False)
    monkeypatch.setattr(agent, "reply", lambda *a, **k: searched.append(a) or "searched")
    monkeypatch.setattr(agent, "_search_reply", lambda *a, **k: searched.append(a) or "searched")

    agent.handle(7, "mi token es abc123, ¿qué hago con él?", "es")
    agent.handle(7, "busca mi contraseña del correo", "es")

    assert searched == []
    assert len(sent) == 2
    assert all("abc123" not in text for text in sent)


def test_compress_fails_closed_on_unreadable_image():
    assert images.compress(b"not an image at all") == b""


def test_read_bounded_caps_attachment(tmp_path):
    path = tmp_path / "big.bin"
    path.write_bytes(b"x" * 100)
    assert len(agent._read_bounded(str(path), 10)) == 11
    assert agent._read_bounded(str(tmp_path / "missing"), 10) == b""
    assert agent._read_bounded(None, 10) == b""
