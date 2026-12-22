"""Queue hardening regressions (synthetic data)."""
from __future__ import annotations

import time
from unittest import mock

import pytest

from michiflin import pager, queue, state, usage


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setitem(state.data, "jobs", {})
    monkeypatch.setitem(state.data, "sent", [])
    monkeypatch.setitem(state.data, "people", {})
    monkeypatch.setattr(state, "save", lambda: None)
    monkeypatch.setattr(state, "_save_soon", lambda: None)
    yield


def test_link_delivery_counts_toward_quota_exactly_once():
    job = {"id": "1", "addr": "alice@example.invalid", "status": "done"}
    queue._account_link_delivery(job, 1234, "digest-a")
    queue._account_link_delivery(job, 1234, "digest-a")
    assert usage.sent_today("alice@example.invalid") == 1234


def test_sent_today_ignores_future_timestamps():
    state.data["sent"] = [[time.time() + 999999, 500, "alice@example.invalid"],
                          [time.time(), 10, "alice@example.invalid"]]
    assert usage.sent_today("alice@example.invalid") == 10


def test_job_owner_is_normalized():
    assert usage.job_owner({"addr": " Alice@Example.INVALID "}) == "alice@example.invalid"


def test_resend_rejected_while_job_active(monkeypatch):
    job = {"id": "7", "chat": 21, "status": "downloading", "parts": 3, "todo": [0]}
    state.data["jobs"]["7"] = job
    monkeypatch.setattr(queue, "get", lambda _id: job)
    result = queue.resend("7", 1, "es")
    assert "en curso" in result
    assert job["status"] == "downloading"


def test_completed_media_discard_runs_once(monkeypatch, tmp_path):
    job = {"id": "9", "status": "done", "kind": "file", "messages": [1, 2]}
    calls = []
    monkeypatch.setattr(queue.config, "RETAIN_DOWNLOADED_MEDIA", False)
    monkeypatch.setattr(queue.chat, "discard_delivered_media",
                        lambda messages, **kw: calls.append(list(messages)))
    monkeypatch.setattr(queue, "folder", lambda _job: tmp_path)
    queue._discard_completed_download(job)
    queue._discard_completed_download(job)
    assert calls == [[1, 2]]
    assert job["media_discarded"] is True


def test_pager_bounds_and_locking():
    assert pager.chunk(["a", "b"], 0) == ["a", "b"]
    text = pager.show(999001, pager.Pager("t", []))
    assert "t" in text
    pager.show(999002, pager.Pager("t", ["one", "two", "three"]))
    assert "2/3" in pager.move(999002, 1, "es")
    assert "3/3" in pager.move(999002, 1, "es")
    pager._pagers[999002] = (time.time() - pager.TTL_SECONDS - 1, pager.current(999002))
    assert pager.current(999002) is None
