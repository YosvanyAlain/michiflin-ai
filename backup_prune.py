#!/usr/bin/env python3
"""Operator tool: prune encrypted backup snapshots across generations.

Dry-run is the default and the only mode that needs no confirmation. Nothing
here runs automatically: execution requires the exact confirmation phrase
printed by a dry-run plan, and the plan is revalidated against a fresh
inventory before the first deletion, so a snapshot created (or removed)
between planning and execution aborts the run instead of deleting from a
stale list.

Hard protections, which no option can override:

* the newest snapshot overall is never deleted;
* the anchor snapshot (the oldest managed snapshot, the recovery seed) and
  an explicitly named anchor asset are never deleted;
* every asset in the active (current write-target) generation is kept, and
  releases/generations themselves are never deleted, only snapshot assets;
* unknown, pending, malformed or non-uploaded assets are never touched;
* at least ``min_keep`` snapshots and everything younger than
  ``min_age_days`` are retained (both configurable, with safe floors).

Retention mirrors the automatic rotation policy, applied globally across
all generations instead of only the current one: the most recent snapshots
plus representatives of distinct days and ISO weeks. Deletion is batched
(``max_delete`` per run) and stops at the first error, so re-running the
tool resumes where the previous run stopped.

Usage (dry-run):  python backup_prune.py
Usage (execute):  python backup_prune.py --execute --confirm prune-N-xxxxxxxxxxxx
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

import requests

import state_backup as backup

DEFAULT_MIN_KEEP = 14
DEFAULT_MIN_AGE_DAYS = 30
DEFAULT_MAX_DELETE = 200
# Floors no operator option may go below: a prune must always leave a
# recoverable pair, and must never race a just-written snapshot.
MIN_KEEP_FLOOR = 2
MIN_AGE_DAYS_FLOOR = 1


def _validate_options(min_keep: int, min_age_days: int, max_delete: int) -> None:
    for name, value in (("min_keep", min_keep), ("min_age_days", min_age_days),
                        ("max_delete", max_delete)):
        if type(value) is not int:
            raise ValueError(f"{name} must be an integer")
    if min_keep < MIN_KEEP_FLOOR:
        raise ValueError(f"min_keep must be at least {MIN_KEEP_FLOOR}")
    if min_age_days < MIN_AGE_DAYS_FLOOR:
        raise ValueError(f"min_age_days must be at least {MIN_AGE_DAYS_FLOOR}")
    if max_delete < 1:
        raise ValueError("max_delete must be at least 1")


def plan_prune(inventory: list[dict[str, Any]], *, now: datetime | None = None,
               min_keep: int = DEFAULT_MIN_KEEP, min_age_days: int = DEFAULT_MIN_AGE_DAYS,
               max_delete: int = DEFAULT_MAX_DELETE,
               keep_recent: int = backup.KEEP_RECENT, keep_daily: int = backup.KEEP_DAILY,
               keep_weekly: int = backup.KEEP_WEEKLY,
               anchor_asset_id: int | None = None) -> dict[str, Any]:
    """Build a deletion plan from a synthetic or fetched inventory.

    ``inventory`` is a list of generations: ``{"release_id": int,
    "generation": int | None, "active": bool, "assets": [asset, ...]}``
    where generation ``None`` is the primary (anchor) release. Only assets
    that ``state_backup._managed`` accepts are snapshot candidates.
    """
    _validate_options(min_keep, min_age_days, max_delete)
    if keep_recent < 1 or keep_daily < 0 or keep_weekly < 0:
        raise ValueError("retention counts are invalid")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("timezone-aware timestamp required")
    now = now.astimezone(timezone.utc)

    snapshots: list[dict[str, Any]] = []
    seen: set[int] = set()
    active_generations = 0
    for generation in inventory:
        if not isinstance(generation, dict) or not isinstance(generation.get("assets"), list):
            raise ValueError("invalid backup inventory")
        active = generation.get("active") is True
        active_generations += active
        for item in generation["assets"]:
            if not isinstance(item, dict) or not backup._managed(item):
                continue  # unknown/pending/malformed: never a candidate
            if item["id"] in seen:
                raise ValueError("ambiguous backup inventory: duplicate asset id")
            seen.add(item["id"])
            snapshots.append({"id": item["id"], "created": backup._created(item),
                              "size": item.get("size") if type(item.get("size")) is int
                              and item["size"] >= 0 else 0,
                              "generation": generation.get("generation"),
                              "release_id": generation.get("release_id"),
                              "active_generation": active})
    if active_generations > 1:
        raise ValueError("ambiguous backup inventory: several active generations")
    snapshots.sort(key=lambda x: (x["created"], x["id"]), reverse=True)

    protected: dict[int, str] = {}
    if snapshots:
        protected[snapshots[0]["id"]] = "newest"
        protected[snapshots[-1]["id"]] = "anchor"  # oldest seed
    if anchor_asset_id is not None:
        if type(anchor_asset_id) is not int or anchor_asset_id not in seen:
            raise ValueError("anchor asset is not in the inventory")
        protected[anchor_asset_id] = "anchor"
    for snap in snapshots:
        if snap["active_generation"]:
            protected.setdefault(snap["id"], "active_generation")

    keep: set[int] = set(protected)
    keep.update(snap["id"] for snap in snapshots[:keep_recent])
    days: set[object] = set()
    weeks: set[tuple[int, int]] = set()
    for snap in snapshots:
        when = snap["created"]
        if when.date() not in days and len(days) < keep_daily:
            keep.add(snap["id"])
            days.add(when.date())
        year, week, _weekday = when.isocalendar()
        if (year, week) not in weeks and len(weeks) < keep_weekly:
            keep.add(snap["id"])
            weeks.add((year, week))
    # Minimum retained count, newest first, regardless of the policy above.
    for snap in snapshots:
        if len(keep) >= min_keep:
            break
        keep.add(snap["id"])

    cutoff = now - timedelta(days=min_age_days)
    deletable = [snap for snap in snapshots
                 if snap["id"] not in keep and snap["created"] < cutoff]
    deletable.sort(key=lambda x: (x["created"], x["id"]))  # oldest first
    batch, deferred = deletable[:max_delete], deletable[max_delete:]
    delete_ids = [snap["id"] for snap in batch]
    digest = hashlib.sha256(json.dumps(
        {"delete": delete_ids,
         "newest": snapshots[0]["id"] if snapshots else None,
         "total": len(snapshots)}, separators=(",", ":")).encode()).hexdigest()
    return {
        "dry_run": True,
        "delete": delete_ids,
        "deferred": [snap["id"] for snap in deferred],
        "keep": sorted(keep),
        "protected": {str(asset_id): reason for asset_id, reason in sorted(protected.items())},
        "snapshot_count": len(snapshots),
        "bytes_to_free": sum(snap["size"] for snap in batch),
        "newest_id": snapshots[0]["id"] if snapshots else None,
        "anchor_id": snapshots[-1]["id"] if snapshots else None,
        "digest": digest,
        "confirmation": f"prune-{len(delete_ids)}-{digest[:12]}",
        "options": {"min_keep": min_keep, "min_age_days": min_age_days,
                    "max_delete": max_delete},
    }


def execute_prune(plan: dict[str, Any], delete_asset: Callable[[int], None], *,
                  confirmation: str = "",
                  fresh_inventory: list[dict[str, Any]] | None = None,
                  now: datetime | None = None) -> dict[str, Any]:
    """Delete exactly the planned assets, only with explicit confirmation.

    Without the exact confirmation phrase from the plan nothing is deleted.
    When a fresh inventory is supplied the plan is recomputed from it and
    any drift aborts before the first deletion. The first deletion error
    stops the run; already-deleted ids are reported so the operator can
    re-plan and resume.
    """
    if not confirmation or confirmation != plan.get("confirmation"):
        raise ValueError("explicit confirmation required; nothing was deleted")
    if fresh_inventory is not None:
        options = plan.get("options") or {}
        fresh = plan_prune(fresh_inventory, now=now,
                           min_keep=options.get("min_keep", DEFAULT_MIN_KEEP),
                           min_age_days=options.get("min_age_days", DEFAULT_MIN_AGE_DAYS),
                           max_delete=options.get("max_delete", DEFAULT_MAX_DELETE))
        if fresh["digest"] != plan.get("digest"):
            raise ValueError("backup inventory changed since the plan; re-run the dry-run")
    deleted: list[int] = []
    for asset_id in plan.get("delete") or []:
        if str(asset_id) in (plan.get("protected") or {}):
            raise ValueError("plan contains a protected asset; nothing further was deleted")
        try:
            delete_asset(int(asset_id))
        except Exception as exc:  # stop, do not skip: resumable by re-planning
            return {"deleted": deleted, "failed_id": int(asset_id),
                    "error_type": type(exc).__name__, "complete": False}
        deleted.append(int(asset_id))
    return {"deleted": deleted, "failed_id": None, "error_type": None, "complete": True}


def fetch_inventory(token: str, repo: str) -> list[dict[str, Any]]:
    """Read the primary release plus every managed generation (read-only)."""
    import backup_generations

    backup._assert_private(token, repo)
    primary = backup._release(token, repo)
    if primary is None:
        raise RuntimeError("backup release is missing")
    _anchor, generations = backup_generations.catalog(token, repo, primary)
    inventory = [{"release_id": primary["id"], "generation": None,
                  "active": not generations,
                  "assets": backup._assets(token, repo, primary["id"])}]
    for index, release in enumerate(generations):
        number = backup_generations._metadata(release, primary, _anchor)
        inventory.append({"release_id": release["id"], "generation": number,
                          "active": index == len(generations) - 1,
                          "assets": backup._assets(token, repo, release["id"])})
    return inventory


def _delete_asset(token: str, repo: str) -> Callable[[int], None]:
    def delete(asset_id: int) -> None:
        # Construct the URL locally; never follow an API-supplied address.
        response = requests.delete(f"{backup._repo_base(repo)}/releases/assets/{asset_id}",
                                   headers=backup.headers(token), timeout=60)
        if response.status_code not in (204, 404):
            response.raise_for_status()
    return delete


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true",
                        help="actually delete; without it this is a dry-run")
    parser.add_argument("--confirm", default="",
                        help="exact confirmation phrase printed by the dry-run")
    parser.add_argument("--min-keep", type=int, default=DEFAULT_MIN_KEEP)
    parser.add_argument("--min-age-days", type=int, default=DEFAULT_MIN_AGE_DAYS)
    parser.add_argument("--max-delete", type=int, default=DEFAULT_MAX_DELETE)
    args = parser.parse_args(argv)
    try:
        settings = backup.configuration()
        if not settings:
            raise RuntimeError("backup configuration is missing")
        token, repo, _passphrase = settings
        options = {"min_keep": args.min_keep, "min_age_days": args.min_age_days,
                   "max_delete": args.max_delete}
        plan = plan_prune(fetch_inventory(token, repo), **options)
        summary = {key: plan[key] for key in
                   ("snapshot_count", "bytes_to_free", "confirmation", "options")}
        summary["would_delete"] = len(plan["delete"])
        summary["deferred_to_next_run"] = len(plan["deferred"])
        summary["kept"] = len(plan["keep"])
        if not args.execute:
            print(json.dumps({"dry_run": True, **summary}, sort_keys=True, indent=2))
            print("Dry-run only: nothing was deleted. To execute, re-run with "
                  f"--execute --confirm {plan['confirmation']}", file=sys.stderr)
            return 0
        # Re-fetch and revalidate inside execute_prune before deleting.
        result = execute_prune(plan, _delete_asset(token, repo),
                               confirmation=args.confirm,
                               fresh_inventory=fetch_inventory(token, repo))
        print(json.dumps({"dry_run": False, **summary,
                          "deleted": len(result["deleted"]),
                          "complete": result["complete"],
                          "failed_id": result["failed_id"]}, sort_keys=True, indent=2))
        return 0 if result["complete"] else 1
    except Exception as exc:
        # Never print exception messages: they may contain private URLs.
        print(json.dumps({"prune_failed": True, "error_type": type(exc).__name__}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
