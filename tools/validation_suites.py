#!/usr/bin/env python3
"""Discover every current test exactly once across the existing CI matrix.

Classification is scheduling only: no test is excluded because of its name.
Retired files are not referenced, and newly added tests enter CI automatically.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SUITES = ("logic", "browser", "notifications", "mobile", "filekit")


def partition(root: Path = ROOT) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {name: [] for name in SUITES}
    for path in sorted((root / "tests").rglob("test_*.py")):
        name = path.stem
        content = path.read_text(encoding="utf-8")
        if name.startswith("test_filekit"):
            suite = "filekit"
        elif "notification" in name or name.startswith("test_notice_") or name == "test_ui_refresh":
            suite = "notifications"
        elif any(word in name for word in ("mobile", "android", "sheet_accessibility", "slow_add_forms", "interface_coherence", "admin_compact", "admin_limits")) or name == "test_5_1_browser":
            suite = "mobile"
        elif "browser" in name or "browser_fixture" in content or "sync_playwright" in content:
            suite = "browser"
        else:
            suite = "logic"
        groups[suite].append(path.relative_to(root).as_posix())
    return groups


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=SUITES, nargs="?")
    parser.add_argument("--list", action="store_true", help="Print the complete matrix without executing tests")
    args = parser.parse_args(argv)
    groups = partition()
    if args.list:
        print(json.dumps(groups, indent=2))
        return 0
    if args.suite is None:
        parser.error("select one suite or use --list")
    files = groups[args.suite]
    if not files:
        parser.error("refusing an empty validation suite")
    return subprocess.call([sys.executable, "-m", "pytest", "-q", "--tb=short", *files], cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
