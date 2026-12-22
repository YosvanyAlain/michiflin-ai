"""Queue fairness aging, exclusive claims, dead letters, sent pruning."""
from __future__ import annotations

import time

import pytest

from michiflin import access, queue, state, usage


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setitem(state.data, "jobs", {})
    monkeypatch.setitem(state.data, "sent", [])
    monkeypatch.setitem(state.data, "people", {})
    monkeypatch.setitem(state.data, "settings", {})
    monkeypatch.setattr(state, "save", lambda: None)
    monkeypatch.setattr(state, "_save_soon", lambda: None)
    monkeypatch.setattr(queue, "_blocked", lambda _job: False)
    monkeypatch.setattr(queue, "in_window", lambda *_a, **_k: True)
    monkeypatch.setattr(access, "job_allowed", lambda _job: True)
    monkeypatch.setattr(state, "work_interrupted", lambda *_a: False)
    queue._prepare_turns.clear()
    queue._delivery_turns.clear()
    queue._delivery_job_turns.clear()
    queue._job_claims.clear()
    yield
    queue._job_claims.clear()


def _job(number: int, owner: str, status: str = "queued", **extra):
    job = {"id": str(number), "chat": 30 + number, "addr": owner, "status": status,
           "kind": "file", "title": "x", "name": "x.bin", "todo": [0], "hold": False,
           "not_before": 0, "created": time.time(), "wait_since": time.time(), **extra}
    state.data["jobs"][job["id"]] = job
    return job


def _make_heavy(owner: str) -> None:
    state.set_setting("user_daily_mb", 1)
    state.record_sent(2 * 1024 * 1024, owner)
    assert usage.over_budget(owner)


def test_soft_quota_decides_before_turn_order():
    heavy = _job(1, "heavy@example.invalid")
    _job(2, "light@example.invalid")
    _make_heavy("heavy@example.invalid")
    assert queue._next_queued()["addr"] == "light@example.invalid"
    assert queue._next_queued()["addr"] == "heavy@example.invalid"  # served last, never refused
    assert heavy["status"] == "downloading"


def test_aging_prevents_starvation_in_preparation():
    old = time.time() - queue.AGING_SECONDS - 60
    _job(1, "heavy@example.invalid", created=old, wait_since=old)
    _job(2, "light@example.invalid")
    _make_heavy("heavy@example.invalid")
    # Past the aging threshold the waiting job wins despite the soft quota.
    assert queue._next_queued()["addr"] == "heavy@example.invalid"


def test_aging_prevents_starvation_in_delivery():
    old = time.time() - queue.AGING_SECONDS - 600
    _job(1, "heavy@example.invalid", status="sending", created=old, wait_since=old)
    _job(2, "light@example.invalid", status="sending")
    _make_heavy("heavy@example.invalid")
    assert queue._deliverable()["addr"] == "heavy@example.invalid"


def test_exclusive_claim_per_job():
    job = _job(1, "alice@example.invalid")
    token = queue._try_claim(job, "prepare")
    assert token is not None
    assert queue._try_claim(job, "prepare") is None  # second worker refused
    assert queue._try_claim(job, "deliver") is None
    queue._release_claim(job, token + 999)  # wrong token cannot release
    assert queue._try_claim(job, "prepare") is None
    queue._release_claim(job, token)
    assert queue._try_claim(job, "prepare") is not None


def test_sent_history_pruned_by_age():
    now = time.time()
    state.data["sent"] = [
        [now - 49 * 3600, 100, "a@example.invalid"],   # outside retention
        [now - 3600, 200, "a@example.invalid"],        # kept
        [now + 49 * 3600, 400, "a@example.invalid"],   # absurd future
        ["bogus", 800],                                # malformed
        [now, 50, "a@example.invalid"],                # kept
    ]
    assert state.prune_sent(now) == 3
    assert [item[1] for item in state.data["sent"]] == [200, 50]
    state.record_sent(25, "a@example.invalid")  # recording also prunes
    assert usage.sent_today("a@example.invalid") == 275
    state.data["sent"].append([now + 999999, 10000, "a@example.invalid"])
    assert state.sent_last_day() == 275  # future stamps never count


def _sending_job(tmp_path, monkeypatch, size: int = 10, **extra):
    part = tmp_path / "x.bin"
    part.write_bytes(b"x" * size)
    fields = {"parts": 1, "sent": 0, "part_files": [str(part)], "part_mb": 10,
              "delivery_batch": 0, "delivery_delay": 0, "delivery_daily_cap_mb": 0,
              "locale": "es", "size": size, "label": "", **extra}
    job = _job(1, "alice@example.invalid", status="sending", **fields)
    monkeypatch.setattr(queue, "_verified_target", lambda _job: True)
    monkeypatch.setattr(queue.mail_profiles, "part_limit_bytes", lambda _addr: None)
    monkeypatch.setattr(queue.mail_profiles, "effective_settings",
                        lambda _addr, values: dict(values))
    notices = []
    monkeypatch.setattr(queue, "_status", lambda _job, line, timer=True: notices.append(line))
    monkeypatch.setattr(queue, "_notify", lambda _job, message: notices.append(message))
    return job, notices


def test_send_zero_dead_letters_after_bounded_attempts(tmp_path, monkeypatch):
    job, notices = _sending_job(tmp_path, monkeypatch)
    monkeypatch.setattr(queue.chat, "send", lambda *a, **k: 0)
    for _ in range(queue.DEAD_LETTER_SEND_ZERO):
        job["not_before"] = 0
        queue._send_one(job)
    assert job["hold"] is True
    assert job["error"] == "send_rejected"
    assert job["dead_letter_at"] > 0
    assert any("pausado" in notice for notice in notices)  # owner notified
    assert "requiere revisión" in queue.status_label(job, "es")
    assert "rechazado" in queue.describe_job(job, "es")
    assert queue.readiness_snapshot()["dead_letter_nonterminal"] == 1
    # Explicit owner resume is the exit: dead letter and counters clear.
    monkeypatch.setattr(queue, "get", lambda _id: job)
    assert "continúa" in queue.hold("1", False, "es")
    assert job["hold"] is False and not job["dead_letter_at"] and job["error"] == ""
    assert job["send_zero_attempts"] == 0


def test_daily_cap_below_part_dead_letters_immediately(tmp_path, monkeypatch):
    job, notices = _sending_job(tmp_path, monkeypatch, size=2 * 1024 * 1024,
                                delivery_daily_cap_mb=1)
    sent = []
    monkeypatch.setattr(queue.chat, "send", lambda *a, **k: sent.append(1) or 5)
    queue._send_one(job)
    assert sent == []  # never attempted
    assert job["hold"] is True and job["error"] == "daily_cap_below_part"
    assert any("tope diario" in notice for notice in notices)


def test_unverified_target_backs_off_then_dead_letters(tmp_path, monkeypatch):
    job, _notices = _sending_job(tmp_path, monkeypatch)
    monkeypatch.setattr(queue, "_verified_target", lambda _job: False)
    for _ in range(queue.DEAD_LETTER_UNVERIFIED):
        job["not_before"] = 0
        queue._send_one(job)
    assert job["hold"] is True and job["error"] == "target_unverified"
    assert job["dead_letter_at"] > 0
    assert "verificarse" in queue.describe_job(job, "es")  # visible in queue list


def test_dead_letter_notice_not_repeated(tmp_path, monkeypatch):
    job, notices = _sending_job(tmp_path, monkeypatch)
    assert queue._dead_letter(job, "send_rejected", "aviso") is True
    assert queue._dead_letter(job, "send_rejected", "aviso") is False
    assert notices.count("aviso") == 2  # status + notify, once each
