"""Complete user purge: invitees and unknown fields leave no trace.

All data is synthetic; other users and the owner must survive untouched.
"""
from __future__ import annotations

import copy
import json

import pytest

from michiflin import person_purge, purge_users, state

OWNER = "owner@example.org"
ALICE = "alice@example.org"
ALIAS = "alice@relay.example"
BOB = "bob@example.org"


def sample() -> dict:
    return {
        "version": 5,
        "settings": {"language": "es"},
        "people": {OWNER: {"ask": [1]}, ALICE: {"ask": [2]}, BOB: {"ask": [3]}},
        "prefs": {ALICE: {"language": "en"}, BOB: {"language": "es"}},
        "notes": {ALICE: [{"text": "alice note"}], OWNER: [{"text": "owner note"}]},
        "link_queue": {ALICE: [{"url": "https://example.org/a"}], BOB: []},
        "invitees": {
            ALICE: {"active": True, "banned": False, "chat": 21, "key": "a" * 64,
                    "stamp": "b" * 32, "aliases": [ALIAS]},
            BOB: {"active": True, "banned": False, "chat": 22, "key": "c" * 64,
                  "stamp": "d" * 32, "aliases": []},
        },
        "invite_policy": {"closed": False, "until": 0.0},
        "chat_interfaces": {f"{ALICE}:21": "app", f"{BOB}:22": "full",
                            f"{OWNER}:10": "app"},
        "chat_languages": {f"{ALIAS}:21": "en", f"{BOB}:22": "es"},
        "ui_guidance": {ALICE: True, BOB: True},
        "weather_home": {"hash-a": {"address": ALICE, "city": "X"},
                         "hash-b": {"address": BOB, "city": "Y"}},
        "personal_ai_budgets": {"2026-12-22": {"provider": 3}},
        "links": {"tok-a": {"url": "https://example.org", "owner": ALICE},
                  "tok-b": {"url": "https://example.org", "owner": BOB},
                  "shared": "keep"},
        "jobs": {"job-a": {"addr": ALICE, "chat": 21}, "job-b": {"addr": BOB, "chat": 22},
                 "job-owner": {"addr": OWNER, "chat": 10}, "job-unknown": {"state": "x"}},
        "apps": {"1": {"addr": ALICE}, "2": {"addr": BOB}},
        "sent": [[1, 2, OWNER], [1, 2, ALICE], [1, 2, ALIAS], [1, 2, BOB], [1, 2, "?"]],
        "access": {"allowed": [OWNER, ALICE, BOB], "blocked": [ALICE],
                   "attempts": {ALICE: 3, BOB: 1}, "alerts": True},
        "flags": {"limited": [ALICE, BOB], "other_flag": 3},
        # Fields this runtime does not know about, in every shape.
        "future_field": {ALICE: {"anything": 1}, BOB: {"anything": 2},
                         "shared": {"keep": True}},
        "future_list": [{"user": ALICE, "score": 1}, {"user": BOB, "score": 2},
                        f"note about {ALIAS}", "plain"],
        "future_nested": {"deep": {"deeper": {f"chat:{ALICE}:21": {"x": 1},
                                              f"chat:{BOB}:22": {"x": 2}}},
                          "mention": f"last seen {ALICE}", "owner_mention": OWNER},
    }


def assert_no_trace(clean: dict, *addresses: str) -> None:
    blob = json.dumps(clean, ensure_ascii=False).casefold()
    for address in addresses:
        assert address not in blob, f"{address} still present in purged state"


def test_purge_person_removes_invitees_and_unknown_fields_without_trace():
    data = sample()
    clean, counts = purge_users.purge_person(data, ALICE, owner=OWNER)
    assert_no_trace(clean, ALICE, ALIAS)
    assert counts["invitees"] == 1 and counts["future_field"] >= 1
    # Other users and the owner are untouched, shared data preserved.
    assert clean["people"][BOB] == data["people"][BOB]
    assert clean["people"][OWNER] == data["people"][OWNER]
    assert clean["invitees"][BOB] == data["invitees"][BOB]
    assert clean["future_field"]["shared"] == {"keep": True}
    assert clean["future_field"][BOB] == {"anything": 2}
    assert clean["links"]["shared"] == "keep"
    assert clean["jobs"]["job-unknown"] == {"state": "x"}
    assert [row[2] for row in clean["sent"]] == [OWNER, BOB, "?"]
    assert clean["settings"] == data["settings"]
    assert clean["personal_ai_budgets"] == data["personal_ai_budgets"]
    # Input is not mutated.
    assert ALICE in data["invitees"] and ALICE in data["future_field"]


def test_purging_by_alias_purges_primary_and_all_aliases():
    clean, _counts = person_purge.purge_person(sample(), ALIAS, owner=OWNER)
    assert_no_trace(clean, ALICE, ALIAS)
    assert BOB in clean["invitees"]


def test_purge_refuses_owner_and_invalid_addresses():
    with pytest.raises(ValueError):
        person_purge.purge_person(sample(), OWNER, owner=OWNER)
    with pytest.raises(ValueError):
        person_purge.purge_person(sample(), "not-an-address", owner=OWNER)


def test_owner_projection_removes_invitees_budgets_and_unknowns():
    data = sample()
    clean, counts = purge_users._owner_projection(data, OWNER, {21, 22}, set())
    assert_no_trace(clean, ALICE, ALIAS, BOB)
    assert clean["people"][OWNER] == data["people"][OWNER]
    assert clean["invitees"] == {}
    assert counts["invitees"] == 2
    assert clean["future_field"] == {"shared": {"keep": True}}
    assert clean["links"] == {"shared": "keep"}
    assert clean["flags"][purge_users.MARKER] is True
    assert clean["settings"] == data["settings"]


def test_state_purge_person_is_complete_and_owner_safe(monkeypatch):
    saved = copy.deepcopy(state.data)
    monkeypatch.setattr(state, "_save_soon", lambda: None)
    monkeypatch.setattr(state.config, "OWNER_ADDRESS", OWNER)
    monkeypatch.setattr(state.config, "ADMIN_ADDRESSES", {OWNER})
    try:
        state.data.clear()
        state.data.update(sample())
        assert state.purge_person(OWNER) is False
        assert ALICE in state.data["invitees"]  # unchanged
        assert state.purge_person(ALICE) is True
        assert_no_trace(state.data, ALICE, ALIAS)
        assert BOB in state.data["invitees"]
        assert state.data["people"][OWNER] == {"ask": [1]}
    finally:
        state.data.clear()
        state.data.update(saved)


def test_forget_person_keeps_enforcement_tombstones(monkeypatch):
    saved = copy.deepcopy(state.data)
    monkeypatch.setattr(state, "_save_soon", lambda: None)
    try:
        state.data.clear()
        state.data.update(sample())
        state.forget_person(ALICE)
        # Personal records gone...
        for field in ("prefs", "people", "notes", "link_queue", "ui_guidance"):
            assert ALICE not in state.data[field]
        assert all(entry.get("address") != ALICE
                   for entry in state.data["weather_home"].values())
        assert "tok-a" not in state.data["links"] and "tok-b" in state.data["links"]
        # ...but the grant/ban record and blocked list survive a revoke.
        assert ALICE in state.data["invitees"]
        assert ALICE in state.data["access"]["blocked"]
        assert BOB in state.data["people"]
    finally:
        state.data.clear()
        state.data.update(saved)
