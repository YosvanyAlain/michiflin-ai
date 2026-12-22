"""Capacity-bounded private backup generations; never publish or delete history.

The original fenced release remains the recovery anchor. Extra releases are
private drafts discoverable by the authorized backup writer. Every generation
is bound to the original release and Git anchor; names alone are not trusted.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

import requests

import state_backup as backup

TAG_PREFIX = backup.RELEASE_TAG + "-g"
TAG_PATTERN = re.compile(re.escape(TAG_PREFIX) + r"([0-9]{6})$")
BODY_MARKER = "\n\nManaged retained-state generation v1\n"
SOFT_ASSET_LIMIT = 900  # includes incomplete uploads; reserve API/retry headroom
MAX_GENERATIONS = 128
MAX_CATALOG_PAGES = 20


def enabled() -> bool:
    value = os.getenv("STATE_BACKUP_GENERATIONS", "0").strip()
    if value not in {"0", "1"}:
        raise ValueError("invalid backup generation policy")
    return value == "1"


def _prefix() -> str:
    policy = os.getenv("STATE_BACKUP_FENCE_REQUIRED", "0").strip()
    if policy not in {"0", "1"}:
        raise ValueError("invalid state-backup fence policy")
    return (backup.RELEASE_WRITER_FENCE if policy == "1" else "") + backup.RELEASE_MARKER


def _metadata(item: dict[str, Any], primary: dict, anchor: str) -> int:
    match = TAG_PATTERN.fullmatch(str(item.get("tag_name") or ""))
    if not match or int(match[1]) <= 0:
        raise ValueError("invalid backup generation tag")
    body = item.get("body")
    if not isinstance(body, str) or not body.startswith(_prefix() + BODY_MARKER):
        raise ValueError("unauthorized backup generation")
    try:
        meta = json.loads(body[len(_prefix() + BODY_MARKER):])
    except (TypeError, ValueError):
        raise ValueError("invalid backup generation metadata") from None
    number = int(match[1])
    if (not isinstance(meta, dict) or type(meta.get("schema")) is not int or meta["schema"] != 1
            or type(meta.get("generation")) is not int or meta["generation"] != number
            or type(meta.get("primary_release_id")) is not int or meta["primary_release_id"] != primary["id"]
            or meta.get("anchor") != anchor or item.get("target_commitish") != anchor
            or type(item.get("id")) is not int or item["id"] <= 0
            or type(item.get("draft")) is not bool):
        raise ValueError("backup generation anchor mismatch")
    return number


def catalog(token: str, repo: str, primary: dict) -> tuple[str, list[dict]]:
    if not str(primary.get("body") or "").startswith(_prefix()):
        raise ValueError("backup primary fence mismatch")
    anchor = backup._get_ref(token, repo, backup.RELEASE_TAG)
    if not anchor or not re.fullmatch(r"[0-9a-f]{40}", anchor):
        raise ValueError("backup primary anchor unavailable")
    found: dict[int, dict] = {}
    for page in range(1, MAX_CATALOG_PAGES + 1):
        response = requests.get(backup._repo_base(repo) + "/releases", headers=backup.headers(token),
                                params={"per_page": 100, "page": page}, timeout=60)
        response.raise_for_status()
        batch = response.json()
        if not isinstance(batch, list):
            raise ValueError("invalid backup generation listing")
        for item in batch:
            if not isinstance(item, dict):
                raise ValueError("invalid backup release metadata")
            if not str(item.get("tag_name") or "").startswith(TAG_PREFIX):
                continue
            number = _metadata(item, primary, anchor)
            if number in found and found[number]["id"] != item["id"]:
                raise ValueError("ambiguous backup generation")
            found[number] = item
            if len(found) > MAX_GENERATIONS:
                raise RuntimeError("backup generation catalog requires operator review")
        if len(batch) < 100:
            return anchor, [found[n] for n in sorted(found)]
    raise RuntimeError("backup generation listing did not terminate")


def write_release(token: str, repo: str, primary: dict) -> dict:
    """Select a non-full generation; a failed create is not blindly repeated."""
    anchor, generations = catalog(token, repo, primary)
    current = generations[-1] if generations else primary
    if len(backup._assets(token, repo, current["id"])) < SOFT_ASSET_LIMIT:
        return current
    if len(generations) >= MAX_GENERATIONS:
        raise RuntimeError("backup generation limit requires operator review")
    number = _metadata(current, primary, anchor) + 1 if generations else 1
    if number > 999999:
        raise RuntimeError("backup generation number exhausted")
    tag = TAG_PREFIX + f"{number:06d}"
    meta = {"schema": 1, "generation": number, "anchor": anchor, "primary_release_id": primary["id"]}
    # The destination is constructed locally: never upload to an API-supplied URL.
    response = requests.post(backup._repo_base(repo) + "/releases", headers=backup.headers(token),
                             json={"tag_name": tag, "target_commitish": anchor,
                                   "name": f"Encrypted retained state — generation {number}",
                                   "body": _prefix() + BODY_MARKER + json.dumps(meta, sort_keys=True),
                                   "draft": True, "prerelease": False}, timeout=60)
    # On a timeout the draft may exist. Leave it untouched; the next independent
    # save discovers it via catalog(), rather than issuing a duplicate create.
    response.raise_for_status()
    created = response.json()
    if not isinstance(created, dict) or _metadata(created, primary, anchor) != number or created["draft"] is not True:
        raise ValueError("new backup generation could not be verified")
    check = requests.get(backup._repo_base(repo) + "/releases/" + str(created["id"]),
                         headers=backup.headers(token), timeout=30)
    check.raise_for_status()
    confirmed = check.json()
    if (not isinstance(confirmed, dict) or _metadata(confirmed, primary, anchor) != number
            or confirmed["id"] != created["id"] or confirmed["draft"] is not True):
        raise ValueError("new backup generation read-back mismatch")
    return confirmed


def restoration_assets(token: str, repo: str, primary: dict) -> list[dict]:
    """Read every managed generation: caller still verifies and decrypts newest.

    An inaccessible/malformed generation fails closed. It must not silently
    revert to the older primary and replay work or lose recent grants.
    """
    _anchor, generations = catalog(token, repo, primary)
    assets: list[dict] = []
    seen: set[int] = set()
    for release in [primary, *generations]:
        for item in backup._assets(token, repo, release["id"]):
            identity = item.get("id")
            if type(identity) is not int or identity <= 0 or identity in seen:
                raise ValueError("ambiguous generation asset metadata")
            seen.add(identity)
            assets.append(item)
    return assets
