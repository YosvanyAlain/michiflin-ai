"""Link tokens: random, bound to owner+action, expiring; legacy k<N> dead.

Synthetic and offline. Covers enumeration by another user, cross-action
replay, expiry, format/entropy, the legacy cut-over and persistence, in
both the chat commands and the mini-app op_command path.
"""
import copy
import json
import math
import re
import time

import pytest

from michiflin import chat, commands, links, miniapp, state, web

ALICE = "alice@example.org"
BOB = "bob@example.org"
URL = "https://example.org/privado?x=1"
TOKEN_RE = re.compile(r"[0-9a-z]{25}\Z")


@pytest.fixture(autouse=True)
def isolated_links(monkeypatch):
    saved = copy.deepcopy(state.data["links"])
    sender = chat.sender()
    monkeypatch.setattr(state, "_save_soon", lambda: None)
    state.data["links"] = {}
    yield
    state.data["links"] = saved
    chat.set_sender(sender)


def issue(action="v", url=URL, owner=ALICE):
    return links.command(action, url, owner=owner).split("_", 1)[1]


def test_token_format_entropy_and_parse_roundtrip():
    assert state.LINK_TOKEN_LENGTH * math.log2(36) >= 128
    tokens = {issue(url=f"https://example.org/{n}") for n in range(50)}
    assert len(tokens) == 50  # random, not sequential
    for token in tokens:
        assert TOKEN_RE.match(token), token
        assert "_" not in token
        assert not re.fullmatch(r"k[0-9a-z]{1,12}", token)
    token = issue("vid")
    assert commands.parse(f"/vid_{token}_360") == ("video", [token, "360"], "")
    assert commands.parse(f"/mas_{issue('mas')}_2")[0] == "more"


def test_only_the_owner_resolves():
    token = issue("dl")
    assert links.resolve(token, "download", owner=ALICE) == URL
    assert links.resolve(token, "download", owner=BOB) == ""
    assert links.resolve(token, "download", owner="") == ""
    # Enumerating neighbours / guessing sequential ids never resolves.
    for guess in ("k1", "k2", "k3", token[:-1] + ("0" if token[-1] != "0" else "1")):
        assert links.resolve(guess, "download", owner=BOB) == ""
        assert links.resolve(guess, "download", owner=ALICE) == ""


def test_cross_action_rejected_aliases_share_binding():
    token = issue("v")
    assert links.resolve(token, "web", owner=ALICE) == URL
    assert links.resolve(token, "leer", owner=ALICE) == URL  # same command
    for action in ("download", "pdf", "capture", "video", "audio", "info", "more"):
        assert links.resolve(token, action, owner=ALICE) == "", action
    # Same URL under another action is a different token.
    assert issue("dl") != token


def test_expiry_purges_and_reissue_renews():
    token = issue("v")
    entry = state.data["links"][token]
    assert entry["owner"] == ALICE and entry["action"] == "web"
    assert time.time() < entry["exp"] <= time.time() + state.LINK_TTL_SECONDS
    # Re-issuing the same url+owner+action renews instead of multiplying.
    entry["exp"] = time.time() + 10
    assert issue("v") == token
    assert state.data["links"][token]["exp"] > time.time() + state.LINK_TTL_SECONDS - 60
    # Once expired it is dead and purged; a fresh issue mints a new token.
    state.data["links"][token]["exp"] = time.time() - 1
    assert links.resolve(token, "web", owner=ALICE) == ""
    assert token not in state.data["links"]
    assert issue("v") != token


def test_unbound_issue_never_resolves():
    token = links.command("v", URL, owner="").split("_", 1)[1]
    assert TOKEN_RE.match(token)
    assert token not in state.data["links"]
    assert links.resolve(token, "web", owner=ALICE) == ""


def test_legacy_sequential_tokens_are_dead_and_purged():
    state.data["links"]["k3"] = [URL, time.time()]  # pre-fix registry shape
    assert links.resolve("k3", "web", owner=ALICE) == ""
    assert "k3" not in state.data["links"]
    state.data["links"]["k4"] = [URL, time.time()]
    issue("v")  # issuing prunes any remaining legacy entries
    assert "k4" not in state.data["links"]


def _dispatch(monkeypatch, sender, text):
    sent = []
    monkeypatch.setattr(chat, "send", lambda chat_id, text="", **kw: sent.append(text) or 1)
    chat.set_sender(sender)
    assert commands.dispatch(7, text, "es")
    return sent


def test_chat_commands_enforce_owner_and_action(monkeypatch):
    downloads, reads = [], []
    monkeypatch.setattr(web, "enqueue_download", lambda *a: downloads.append(a))
    monkeypatch.setattr(web, "read", lambda *a: reads.append(a))
    token = issue("dl")
    # Another user replaying Alice's download token: expired message, no job.
    sent = _dispatch(monkeypatch, BOB, f"/dl_{token}")
    assert downloads == [] and any("caducó" in text for text in sent)
    # Alice using her download token as a reader link: cross-action, dead.
    sent = _dispatch(monkeypatch, ALICE, f"/v_{token}")
    assert reads == [] and any("caducó" in text for text in sent)
    # Legacy sequential id: dead for everyone, with the same message.
    sent = _dispatch(monkeypatch, ALICE, "/dl_k3")
    assert downloads == [] and any("caducó" in text for text in sent)
    # The owner with the issued action still works.
    _dispatch(monkeypatch, ALICE, f"/dl_{token}")
    assert downloads == [(7, URL, "es")]


def test_more_with_dead_token_does_not_fall_back_to_pager(monkeypatch):
    token = issue("mas")
    sent = _dispatch(monkeypatch, BOB, f"/mas_{token}_2")
    assert any("caducó" in text for text in sent)


def test_miniapp_op_command_enforces_owner_and_action(monkeypatch):
    monkeypatch.setattr(miniapp, "op_read", lambda chat_id, args, locale: {"url": args["url"], "page": args["page"]})
    monkeypatch.setattr(miniapp, "jobs_view", lambda chat_id, locale: [])
    token = issue("v")
    chat.set_sender(ALICE)
    assert miniapp.op_command(7, {"text": f"/v_{token}"}, "es")["page"]["url"] == URL
    chat.set_sender(BOB)
    with pytest.raises(miniapp.AppError, match="caducó"):
        miniapp.op_command(7, {"text": f"/v_{token}"}, "es")
    with pytest.raises(miniapp.AppError, match="caducó"):
        miniapp.op_command(7, {"text": "/v_k3"}, "es")  # legacy
    # Cross-action through the dispatch path (download token read as web,
    # and Alice's download token used by Bob) never enqueues a job.
    downloads = []
    monkeypatch.setattr(web, "enqueue_download", lambda *a: downloads.append(a))
    dl_token = issue("dl")
    reply = miniapp.op_command(7, {"text": f"/dl_{dl_token}"}, "es")  # still Bob
    assert downloads == [] and "caducó" in reply["text"]


def test_persistence_roundtrip_and_load_purges_legacy(tmp_path, monkeypatch):
    token = issue("pdf")
    state_file = tmp_path / "state.json"
    monkeypatch.setattr(state, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(state, "STATE_FILE", state_file)
    monkeypatch.setattr(state, "LEGACY_STATE_FILE", tmp_path / "legacy.json")
    # Plant a legacy entry and an expired one next to the valid token.
    state.data["links"]["k9"] = [URL, time.time()]
    state.data["links"]["0" * 25] = {"url": URL, "owner": ALICE, "action": "web",
                                     "exp": time.time() - 5}
    state.save()
    state.data["links"] = {}
    state.load()
    assert set(state.data["links"]) == {token}
    assert links.resolve(token, "pdf", owner=ALICE) == URL
    assert links.resolve(token, "pdf", owner=BOB) == ""
    # The purge is persisted, not just in memory.
    stored = json.loads(state_file.read_text(encoding="utf-8"))
    assert set(stored["links"]) == {token}


def test_forget_person_purges_their_tokens(monkeypatch):
    monkeypatch.setattr(state, "_save_soon", lambda: None)
    mine, theirs = issue("v"), issue("v", owner=BOB)
    state.forget_person(ALICE)
    assert mine not in state.data["links"]
    assert theirs in state.data["links"]


def test_relay_alias_folds_to_primary_owner(monkeypatch):
    from michiflin import community
    monkeypatch.setattr(community, "canonical_address",
                        lambda address: ALICE if address == "alice@relay.example" else address)
    token = issue("v", owner="alice@relay.example")
    assert links.resolve(token, "web", owner=ALICE) == URL
    assert links.resolve(token, "web", owner="alice@relay.example") == URL
    assert links.resolve(token, "web", owner=BOB) == ""
