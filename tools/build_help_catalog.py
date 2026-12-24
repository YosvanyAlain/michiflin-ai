#!/usr/bin/env python3
"""Regenerate webxdc/views/help-catalog.js from michiflin/help_catalog.py.

The catalog is the single source for chat help, miniapp help and the local
model's Michiflin knowledge.  Run this after editing help_catalog.py; the
test suite fails when the generated file drifts from the source.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from michiflin import help_catalog  # noqa: E402

TARGET = ROOT / "webxdc" / "views" / "help-catalog.js"


def main() -> int:
    TARGET.write_text(help_catalog.js_source(), encoding="utf-8")
    print(f"wrote {TARGET.relative_to(ROOT)} ({help_catalog.catalog_version()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
