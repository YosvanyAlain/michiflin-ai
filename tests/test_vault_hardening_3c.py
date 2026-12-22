"""Fase 3c: vaults/donations hardening (synthetic, offline)."""
import os
from types import SimpleNamespace

import pytest

from michiflin import api_donations, config, personal_ai, social_vault


@pytest.fixture
def vault_env(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB_SESSION_KEY", "s" * 64)
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    return tmp_path


def test_social_vault_roundtrip_and_oversized(vault_env):
    social_vault.save("facebook", "a@example.org", {"token": "synthetic"})
    assert social_vault.load("facebook", "a@example.org")["token"] == "synthetic"
    path = social_vault.path("facebook", "a@example.org")
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    with path.open("ab") as handle:
        handle.write(b"x" * 1_100_000)
    with pytest.raises(social_vault.AccountError):
        social_vault.load("facebook", "a@example.org")


def test_social_vault_temp_not_preplanted(vault_env):
    social_vault.save("tiktok", "a@example.org", {"token": "one"})
    planted = social_vault.path("tiktok", "a@example.org").with_suffix(".tmp")
    planted.write_text("planted")
    os.chmod(planted, 0o644)
    social_vault.save("tiktok", "a@example.org", {"token": "two"})
    assert social_vault.load("tiktok", "a@example.org")["token"] == "two"
    assert planted.read_text() == "planted"  # never reused/truncated


def test_donation_assets_paginate(monkeypatch):
    pages = {1: [{"id": i, "name": f"a{i}"} for i in range(100)],
             2: [{"id": 150, "name": "mine.enc"}]}
    def request(method, url, token, **kwargs):
        page = int(url.rsplit("page=", 1)[1])
        return SimpleNamespace(status_code=200, json=lambda: pages[page])
    monkeypatch.setattr(api_donations, "_request", request)
    assets = api_donations._assets("owner/private", "synthetic", 7)
    assert assets[-1]["name"] == "mine.enc" and len(assets) == 101


def test_donation_repo_validation(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "synthetic")
    monkeypatch.setenv("STATE_BACKUP_REPO", "../evil")
    with pytest.raises(personal_ai.PersonalError):
        api_donations._configuration()
