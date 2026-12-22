"""WEB_SESSION_KEY startup validation and per-site cookie filtering.

Synthetic keys and cookies only; no real session data.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

from michiflin import config, web_vault

# Generated for this test file only; not a real credential.
STRONG = "edtA0wXhq0a7Zkpf1PBPbs_uc9CQgYl8qfjDKcDdqmRgqRRWSQjHFzbuq7X7yGo8"
STRONG_HEX = "4b3519945c4d463244cc026f23853ef0bc8c1fa15c896b2128acab81ea898570"
ALICE = "alice@example.org"


@pytest.mark.parametrize("weak", [
    "short",
    "x" * 48,                                   # one character repeated
    "fixture-only-key-" * 4,                    # short pattern repeated
    "correct horse battery staple correct horse",  # passphrase with spaces
    "correcthorsebatterystaplecorrecthorse",    # passphrase, few distinct chars
    "synthetic-unit-test-key-which-is-long-enough",  # words joined by dashes
    "abcdefghijklmnopqrstuvwxyz0123456789ABCD",   # ascending sequence
    "0123456789abcdef" * 4,                     # hex pattern repeated
    "a1b2c3d4" * 4,                             # short hex
    "ALLCAPSANDDIGITS1234567890ALLCAPS123",     # two character classes
])
def test_weak_keys_are_rejected_with_guidance_and_never_echoed(weak):
    assert config.web_session_key_problem(weak)
    with pytest.raises(RuntimeError) as error:
        config.validate_web_session_key(weak)
    message = str(error.value)
    assert "refusing to start" in message
    assert "secrets.token_urlsafe(48)" in message  # generation guide
    assert weak not in message                     # key never printed


@pytest.mark.parametrize("strong", [STRONG, STRONG_HEX, ""])
def test_strong_or_absent_keys_pass(strong):
    assert config.web_session_key_problem(strong) == ""
    config.validate_web_session_key(strong)  # must not raise


def test_startup_import_fails_closed_on_weak_key():
    root = Path(__file__).resolve().parent.parent
    env = {**os.environ, "WEB_SESSION_KEY": "fixture-only-key-" * 4}
    result = subprocess.run(
        [sys.executable, "-c", "from michiflin import config"],
        cwd=root, env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode != 0
    assert "WEB_SESSION_KEY is too weak" in result.stderr
    assert "fixture-only-key" not in result.stderr
    env["WEB_SESSION_KEY"] = STRONG
    result = subprocess.run(
        [sys.executable, "-c", "from michiflin import config"],
        cwd=root, env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr


def cookie(name, domain):
    return {"name": name, "value": "v", "domain": domain, "path": "/",
            "expires": -1, "httpOnly": True, "secure": True, "sameSite": "Lax"}


def names(storage):
    return sorted(item["name"] for item in storage["cookies"])


def test_host_site_keeps_only_cookies_sent_to_that_host():
    storage = {"cookies": [
        cookie("host-only", "www.example.com"),
        cookie("domain", ".example.com"),          # sent to www: kept
        cookie("parent-host-only", "example.com"),  # not sent to www: dropped
        cookie("subdomain", ".api.www.example.com"),  # never sent to www
        cookie("sibling", ".api.example.com"),
        cookie("foreign", ".other.example"),
        cookie("lookalike", ".www.example.com.evil.example"),
        cookie("public-suffix", ".co.uk"),
        cookie("malformed", "..example.com"),
        cookie("empty", ""),
    ], "origins": [
        {"origin": "https://www.example.com", "localStorage": []},
        {"origin": "https://example.com", "localStorage": []},
        {"origin": "https://api.example.com", "localStorage": []},
        {"origin": "http://www.example.com", "localStorage": []},
    ]}
    filtered = web_vault.filter_storage(storage, "host:www.example.com")
    assert names(filtered) == ["domain", "host-only"]
    assert [o["origin"] for o in filtered["origins"]] == ["https://www.example.com"]


def test_named_site_keeps_service_domains_and_exact_idp_only():
    storage = {"cookies": [
        cookie("yt", ".youtube.com"),
        cookie("m-yt", "m.youtube.com"),
        cookie("short", ".youtu.be"),
        cookie("idp", "accounts.google.com"),       # explicit IdP allowlist
        cookie("google-wide", ".google.com"),       # would leak to all Google
        cookie("gmail", "mail.google.com"),
        cookie("facebook", ".facebook.com"),
        cookie("lookalike", ".youtube.com.evil.example"),
    ], "origins": [
        {"origin": "https://www.youtube.com", "localStorage": []},
        {"origin": "https://accounts.google.com", "localStorage": []},
        {"origin": "https://mail.google.com", "localStorage": []},
    ]}
    filtered = web_vault.filter_storage(storage, "youtube")
    assert names(filtered) == ["idp", "m-yt", "short", "yt"]
    assert sorted(o["origin"] for o in filtered["origins"]) == [
        "https://accounts.google.com", "https://www.youtube.com"]


def test_vault_filters_on_save_and_on_load(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path / "state")
    storage = {"cookies": [cookie("mine", ".example.com"),
                           cookie("foreign", ".other.example")],
               "origins": [{"origin": "https://other.example", "localStorage": []}],
               "unexpected": "dropped"}
    with mock.patch.dict(os.environ, {"WEB_SESSION_KEY": STRONG}):
        web_vault.save(ALICE, "host:www.example.com", storage)
        loaded = web_vault.load(ALICE, "host:www.example.com")
    assert names(loaded) == ["mine"]
    assert loaded["origins"] == []
    assert "unexpected" not in loaded
