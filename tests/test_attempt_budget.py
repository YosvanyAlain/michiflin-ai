"""Propuesta 5: cobro por intento a proveedores (amplificación de coste).

Synthetic only: fake providers, isolated state, no network. Every real call
to a shared provider (failures/retries included) reserves one attempt from a
daily per-person budget before the call; owner/administrators, personal keys
and local routes are exempt.
"""
from __future__ import annotations

import json
import threading

import pytest
import requests

from michiflin import agent, ai, chat, config, images, smart_agent, state, usage

GUEST = "guest@example.org"
OWNER = "owner@example.org"


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(config, "OWNER_ADDRESS", OWNER)
    monkeypatch.setattr(config, "ADMIN_ADDRESSES", {OWNER})
    monkeypatch.setattr(state, "data", {
        "settings": dict(config.DEFAULTS, ai_daily=60, ai_attempt_daily=0, ai_reserve=0,
                         image_daily=15, code_daily=4),
        "prefs": {}, "flags": {}, "jobs": {}, "sent": [], "people": {},
        "usage": {}, "cooldowns": {}, "reasons": {}, "remaining": {},
    })
    monkeypatch.setattr(state, "_save_soon", lambda: None)
    monkeypatch.setattr(state, "save", lambda: None)
    state.act_as(GUEST)
    yield
    state.act_as("")


def set_attempts(limit: int) -> None:
    state.data["settings"]["ai_attempt_daily"] = limit


class Response:
    def __init__(self, status=200, body=None, text=""):
        self.status_code = status
        self.ok = status < 400
        self.headers = {}
        self._body = body or {}
        self.text = text or json.dumps(self._body)

    def json(self):
        return self._body


def ok_response(text="hola"):
    return Response(200, {"choices": [{"message": {"content": text}, "finish_reason": "stop"}]})


def fake_models(monkeypatch, count=4):
    item = ai.Provider("fake", "Fake", "openai", "https://fake.invalid", "k")
    models = [ai.Model("fake", f"m{i}", {"chat", "reason", "fast"}, 1000) for i in range(count)]
    item.models = models
    monkeypatch.setattr(ai, "candidates", lambda role, pin="": list(models))
    monkeypatch.setattr(ai, "provider", lambda key: item if key == "fake" else None)
    monkeypatch.setattr(ai, "available", lambda model: True)
    return item, models


def test_attempt_limit_derivation_and_explicit_setting():
    assert usage.attempt_limit_value() == 240          # ai_daily=60 -> max(240, 4*60)
    state.data["settings"]["ai_daily"] = 10
    assert usage.attempt_limit_value() == 240          # floor: several full smart-agent runs
    state.data["settings"]["ai_daily"] = 100
    assert usage.attempt_limit_value() == 400          # raising ai_daily raises the backstop
    state.data["settings"]["ai_daily"] = 0
    assert usage.attempt_limit_value() == 1200         # unlimited asks still bounded
    set_attempts(7)
    assert usage.attempt_limit_value() == 7            # explicit administrator cap wins
    assert usage.attempt_limit(GUEST) == 7
    assert usage.attempt_limit(OWNER) == 0             # exempt


def test_reserve_is_atomic_under_concurrency():
    set_attempts(25)
    results = []
    threads = [threading.Thread(target=lambda: results.append(usage.reserve_attempt(GUEST)))
               for _ in range(100)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results.count(True) == 25
    assert usage.attempts_used_today(GUEST) == 25


def test_owner_admin_and_system_are_exempt():
    set_attempts(1)
    for _ in range(10):
        assert usage.reserve_attempt(OWNER)
        assert usage.reserve_attempt("")
    assert usage.attempts_used_today(OWNER) == 0
    assert usage.quota_view(OWNER) is None
    assert usage.quota_view(GUEST)["attempt"] == {"used": 0, "limit": 1}


def test_failures_charge_and_amplification_is_bounded(monkeypatch):
    set_attempts(3)
    fake_models(monkeypatch, count=8)
    calls = []

    def failing(item, model, messages, images_, max_tokens):
        calls.append(model.model)
        return Response(429, {"error": "rate limit"}), "", 0

    monkeypatch.setattr(ai, "_openai", failing)
    result = ai.complete([{"role": "user", "content": "hi"}], "reason", max_attempts=8)
    assert result.error == "attempt_quota"
    assert len(calls) == 3                              # N attempts = N provider calls, then stop
    assert usage.attempts_used_today(GUEST) == 3        # failures charged
    assert usage.used_today(GUEST, "ask") == 0          # visible quota still only counts successes
    # Exhausted budget blocks before any further provider call.
    state.act_as(GUEST)
    again = ai.complete([{"role": "user", "content": "hi"}], "reason", max_attempts=8)
    assert again.error == "attempt_quota"
    assert len(calls) == 3
    assert "intentos de IA" in ai.describe_error("attempt_quota", "es")
    assert "AI attempts" in ai.describe_error("attempt_quota", "en")


def test_each_attempt_charges_once_success_or_fallback(monkeypatch):
    set_attempts(10)
    fake_models(monkeypatch)
    outcomes = [Response(429, {"error": "busy"}), ok_response("vale")]
    monkeypatch.setattr(ai, "_openai", lambda *a: (outcomes.pop(0), "vale" if not outcomes else "", 0))
    result = ai.complete([{"role": "user", "content": "hi"}], "chat")
    assert result.ok
    assert usage.attempts_used_today(GUEST) == 2        # failed try + successful try
    assert usage.used_today(GUEST, "ask") == 1          # one visible unit per request, as before


def test_max_tokens_retry_is_a_second_charged_attempt(monkeypatch):
    set_attempts(10)
    item, models = fake_models(monkeypatch, count=1)
    replies = [(Response(400, text="max_tokens exceed the limit of 4096"), "", 0),
               (ok_response("vale"), "vale", 0)]
    monkeypatch.setattr(ai, "_openai", lambda *a: replies.pop(0))
    result = ai._call(item, models[0], [{"role": "user", "content": "hi"}], None, 8000)
    assert result.ok
    assert usage.attempts_used_today(GUEST) == 2


def test_no_call_no_charge_cloudflare_local_guard_refunds(monkeypatch):
    set_attempts(10)
    from michiflin import cf_safety

    item = ai.Provider("cloudflare", "Cloudflare", "openai", "https://fake.invalid", "k")
    model = ai.Model("cloudflare", "m", {"chat"}, 100)
    monkeypatch.setattr(cf_safety, "reserve", lambda amount: False)
    result = ai._call(item, model, [{"role": "user", "content": "hi"}], None, 100)
    assert result.error == "quota"
    assert usage.attempts_used_today(GUEST) == 0        # refunded: no provider call was made


def test_personal_key_is_exempt(monkeypatch):
    set_attempts(1)
    from michiflin import personal_ai

    item = ai.Provider("personal-x", "Mine", "openai", "", "", personal=True)
    model = ai.Model("personal-x", "m", {"chat"}, 0)
    monkeypatch.setattr(personal_ai, "complete", lambda *a: ("hola", 3, "stop"))
    for _ in range(3):
        assert ai._call(item, model, [{"role": "user", "content": "hi"}], None, 100).ok
    assert usage.attempts_used_today(GUEST) == 0


def test_smart_agent_run_is_bounded_by_attempt_budget(monkeypatch):
    set_attempts(3)
    fake_models(monkeypatch, count=8)
    calls = []
    action = json.dumps({"tool": "calculator", "input": "1+1"})

    def loop(item, model, messages, images_, max_tokens):
        calls.append(model.model)
        return ok_response(action), action, 0

    monkeypatch.setattr(ai, "_openai", loop)
    monkeypatch.setattr(smart_agent, "_local_action", lambda *a: None)
    result = smart_agent.run("calcula algo paso a paso", "es")
    assert len(calls) == 3                              # rounds stop when the budget does
    assert usage.attempts_used_today(GUEST) == 3
    assert "intentos de IA" in result["text"]


def test_failed_images_charge_per_source_and_stop(monkeypatch):
    set_attempts(2)
    sources = [images.Source(f"s{i}:m", f"S{i}", 100) for i in range(5)]
    monkeypatch.setattr(images, "sources", lambda: list(sources))
    tried = []

    def failing(source, prompt, width, height, patient=False):
        tried.append(source.key)
        raise requests.RequestException("down")

    monkeypatch.setattr(images, "_run", failing)
    result = images.generate("un gato", translate=False)
    assert result.error == "attempt_quota"
    assert len(tried) == 2
    assert usage.attempts_used_today(GUEST) == 2
    assert usage.used_today(GUEST, "image") == 0


def test_image_local_budget_refund_and_personal_exempt(monkeypatch):
    set_attempts(10)
    monkeypatch.setattr(images, "sources", lambda: [images.Source("cf:m", "CF", 100)])
    monkeypatch.setattr(images, "_run", lambda *a, **k: (_ for _ in ()).throw(images._BudgetError()))
    assert images.generate("un gato", translate=False).error == "quota"
    assert usage.attempts_used_today(GUEST) == 0        # no provider call: refunded

    state.act_as(GUEST)
    monkeypatch.setattr(images, "sources",
                        lambda: [images.Source("personal-x:m", "Mine", 0, personal=True)])
    monkeypatch.setattr(images, "_run", lambda *a, **k: (_ for _ in ()).throw(images._SourceError("response")))
    assert images.generate("un gato", "personal-x:m", translate=False).error == "response"
    assert usage.attempts_used_today(GUEST) == 0        # own key: exempt


def test_transcription_charges_failures_and_blocks(monkeypatch):
    set_attempts(1)
    groq = ai.Provider("groq", "Groq", "openai", "https://fake.invalid", "k")
    monkeypatch.setattr(ai, "provider", lambda key: groq if key == "groq" else None)
    posts = []

    def failing_post(*args, **kwargs):
        posts.append(args)
        return Response(500, {})

    monkeypatch.setattr(ai.requests, "post", failing_post)
    assert ai.transcribe(b"audio", "v.ogg", "audio/ogg") == ""
    assert len(posts) == 1
    assert usage.attempts_used_today(GUEST) == 1        # failed transcription charged
    assert ai.transcribe(b"audio", "v.ogg", "audio/ogg") == ""
    assert len(posts) == 1                              # blocked before calling again


def test_local_and_no_ai_routes_do_not_charge(monkeypatch):
    set_attempts(1)
    sent = []
    monkeypatch.setattr(chat, "text", lambda chat_id, text, *a, **k: sent.append(text))
    monkeypatch.setattr(chat, "sender", lambda: GUEST)
    agent.handle(7, "calcula 2+2*3", "es")              # local calculator route
    assert sent and "8" in sent[-1]
    with ai.isolated():                                  # agent without AI: fails closed, no call
        assert not ai.complete([{"role": "user", "content": "hi"}], "chat").ok
    assert usage.attempts_used_today(GUEST) == 0


def test_old_people_rows_without_attempts_field_still_work(monkeypatch):
    monkeypatch.setattr(config, "service_access_allowed", lambda address: True)
    from michiflin.util import utc_day

    state.data["people"][GUEST] = {utc_day(): [10, 1, 2, 3, 4, 5]}  # pre-attempts row shape
    assert usage.attempts_used_today(GUEST) == 0
    assert usage.reserve_attempt(GUEST)
    assert usage.attempts_used_today(GUEST) == 1
    report = usage.report()
    person = next(p for p in report["people"] if p["address"] == GUEST)
    assert person["attempts"] == 1
    assert report["windows"]["day"]["attempts"] == 1
    assert report["ai"]["attempt"] == 240
