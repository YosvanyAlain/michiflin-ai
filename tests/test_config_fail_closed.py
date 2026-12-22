"""Fail-closed configuration defaults, checked in a fresh interpreter.

config.py reads the environment at import time, so each case runs in a
subprocess with a synthetic environment and prints the resolved values.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROBE = (
    "import json; from michiflin import config; "
    "print(json.dumps({'owner_only': config.OWNER_ONLY, 'owner': config.OWNER_ADDRESS, "
    "'admins': sorted(config.ADMIN_ADDRESSES), "
    "'is_admin_guest': config.is_owner_admin('guest@example.org')}))"
)


def _probe(env: dict[str, str]) -> dict:
    clean = {k: v for k, v in os.environ.items()
             if k not in {"OWNER_ONLY", "OWNER_ADDRESS", "OWNER_BACKUP_ADDRESS",
                          "OWNER_EXTRA_ADDRESSES", "ALLOWED_SENDERS",
                          "INVITE_AUTO_ACCESS", "MAINTENANCE_MODE"}}
    clean.update(env)
    clean["PYTHONPATH"] = str(ROOT)
    result = subprocess.run([sys.executable, "-c", PROBE], env=clean,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_owner_only_is_the_default():
    values = _probe({"OWNER_ADDRESS": "owner@example.org"})
    assert values["owner_only"] is True


def test_allow_list_never_promotes_to_owner_or_admin():
    values = _probe({"ALLOWED_SENDERS": "guest@example.org"})
    assert values["owner"] == ""
    assert values["admins"] == []
    assert values["is_admin_guest"] is False
    values = _probe({"ALLOWED_SENDERS": "guest@example.org,other@example.org",
                     "OWNER_ONLY": "0"})
    assert values["owner"] == ""
    assert values["admins"] == []


def test_explicit_production_settings_unchanged():
    # The production workflow sets OWNER_ONLY=0 + INVITE_AUTO_ACCESS=1 with
    # an explicit owner; that combination must resolve exactly as before.
    values = _probe({"OWNER_ADDRESS": "owner@example.org", "OWNER_ONLY": "0",
                     "INVITE_AUTO_ACCESS": "1"})
    assert values["owner_only"] is False
    assert values["admins"] == ["owner@example.org"]


def test_invite_mode_without_owner_refuses_to_start():
    clean = {k: v for k, v in os.environ.items()
             if k not in {"OWNER_ADDRESS", "INVITE_AUTO_ACCESS"}}
    clean.update({"INVITE_AUTO_ACCESS": "1", "PYTHONPATH": str(ROOT)})
    result = subprocess.run([sys.executable, "-c", "import michiflin.config"],
                            env=clean, capture_output=True, text=True, timeout=60)
    assert result.returncode != 0
    assert "requires OWNER_ADDRESS" in result.stderr
