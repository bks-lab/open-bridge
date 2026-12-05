#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Require a UTF-8 BOM for tracked PowerShell files containing non-ASCII bytes.

Windows PowerShell 5.1 can interpret a BOM-less script using the system's
ANSI code page. Non-ASCII UTF-8 bytes can consequently corrupt strings and
cause parsing failures.

ASCII-only PowerShell files remain valid without a BOM.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
UTF8_BOM = b"\xef\xbb\xbf"


def main() -> int:
    """Validate every tracked PowerShell file."""
    repo = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPO

    try:
        result = subprocess.run(
            ["git", "ls-files", "-z", "--", "*.ps1"],
            cwd=repo,
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"ERROR: Could not list tracked PowerShell files: {exc}",
              file=sys.stderr)
        return 1

    files = [
        repo / name.decode("utf-8")
        for name in result.stdout.split(b"\0")
        if name
    ]

    if not files:
        print("check-powershell-encoding: no tracked .ps1 files found")
        return 0

    failures = 0

    for path in files:
        try:
            content = path.read_bytes()
        except OSError as exc:
            print(f"ERROR: Cannot read {path.relative_to(repo)}: {exc}",
                  file=sys.stderr)
            failures += 1
            continue

        if any(byte >= 0x80 for byte in content) and not content.startswith(UTF8_BOM):
            print(
                f"FAIL: {path.relative_to(repo)} contains non-ASCII bytes "
                "but has no UTF-8 BOM (EF BB BF)."
            )
            failures += 1

    if failures:
        print(
            f"\ncheck-powershell-encoding: {failures} of "
            f"{len(files)} PowerShell files failed."
        )
        return 1

    print(
        f"check-powershell-encoding: all {len(files)} tracked "
        "PowerShell files passed."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
