#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""List the data rooms this Bridge knows (infra/data-rooms/, docs/data-rooms.md).

  python3 scripts/data-rooms.py list          # one line per room
  python3 scripts/data-rooms.py list --json   # for a program: format, version, rooms, warnings

Reads files of this Bridge only and contacts no room. Exit 1 when an entry was left out (named on stderr).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import data_rooms  # noqa: E402

FORMAT = "open-bridge/data-rooms"
VERSION = 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1], help="the Bridge to read")
    listing = ap.add_subparsers(dest="verb", required=True).add_parser("list", help="the rooms, by title")
    listing.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        found = data_rooms.read(args.root)
    except ImportError:
        print("data-rooms: PyYAML is missing (pip install pyyaml)", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"format": FORMAT, "version": VERSION, **found}, ensure_ascii=False))
    else:
        for r in found["rooms"]:
            print(f"{r['id']}: {r['title']} | {r['url']} | {r['audience']}" + (" | planned" if r["status"] == "planned" else ""))
    for w in found["warnings"]:
        print(f"data-rooms: left out {w}", file=sys.stderr)
    return 1 if found["warnings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
