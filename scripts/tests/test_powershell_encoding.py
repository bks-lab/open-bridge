# SPDX-License-Identifier: MIT
"""Contract for scripts/check-powershell-encoding.py."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
GUARD = REPO / "scripts" / "check-powershell-encoding.py"
UTF8_BOM = b"\xef\xbb\xbf"


class PowerShellEncodingContract(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

        # Configure identity locally for the temporary repository.
        subprocess.run(
            ["git", "config", "user.name", "Encoding Test"],
            cwd=self.root,
            check=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "encoding-test@example.invalid"],
            cwd=self.root,
            check=True,
        )

    def write(self, name: str, content: bytes) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def track(self, *paths: Path) -> None:
        subprocess.run(
            ["git", "add", "--", *[str(p.relative_to(self.root)) for p in paths]],
            cwd=self.root,
            check=True,
        )
        subprocess.run(
            ["git", "commit", "-qm", "Add encoding test fixtures"],
            cwd=self.root,
            check=True,
        )

    def run_guard(self) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(GUARD), str(self.root)],
            cwd=self.root,
            capture_output=True,
            text=True,
        )

    def test_non_ascii_without_bom_is_rejected(self):
        script = self.write("example.ps1", b'Write-Host "\xe2\x80\x94"\n')
        self.track(script)

        result = self.run_guard()

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("example.ps1", result.stdout)
        self.assertIn("UTF-8 BOM", result.stdout)

    def test_non_ascii_with_utf8_bom_is_accepted(self):
        script = self.write(
            "example.ps1",
            UTF8_BOM + 'Write-Host "—"\n'.encode("utf-8"),
        )
        self.track(script)

        result = self.run_guard()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_ascii_without_bom_is_accepted(self):
        script = self.write("example.ps1", b'Write-Host "Hello"\n')
        self.track(script)

        result = self.run_guard()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_untracked_powershell_file_is_ignored(self):
        tracked = self.write("tracked.ps1", b'Write-Host "Hello"\n')
        self.track(tracked)

        self.write("untracked.ps1", b'Write-Host "\xe2\x80\x94"\n')

        result = self.run_guard()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("untracked.ps1", result.stdout)

    def test_all_tracked_powershell_files_are_checked(self):
        valid = self.write("one.ps1", b'Write-Host "Hello"\n')
        invalid = self.write("nested/two.ps1", b'Write-Host "\xe2\x80\x94"\n')
        self.track(valid, invalid)

        result = self.run_guard()

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("nested", result.stdout)
        self.assertIn("two.ps1", result.stdout)


if __name__ == "__main__":
    unittest.main()
