#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Which files in a push are not CORE, asked of the scope router.

    git rev-list <range> | push_scope.py <tip-sha>
    git ls-files         | push_scope.py --tree        the same question about files in this directory

scripts/hooks/pre-push calls this for a push to a public or unverified remote.
It prints every added or changed file whose tier is not `core`, one per line, and
exits 0. Any failure is a non-zero exit, and the hook then blocks.

The router reads a file's `scope:` from the current directory. A push is made of
commits, not of the working tree, so the files whose content decides the tier are
written to a temporary directory as the commit holds them, and the router runs
there. Deleting a file publishes nothing, so deletions are not asked about.
"""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROUTER = Path(__file__).resolve().parents[1] / "categorize-commits.py"

# Shipped files that sit in a USER place. The router keeps them `user` on purpose
# (nothing there promotes on its own); a push that changes them is ordinary work.
SHIPPED = re.compile(
    r"^(?:\.gitignore|\.bridge-origin|work/templates/[^/]+"
    r"|work/_learning/(?:README\.md|_schema\.proposal\.yaml|audit-trail\.md|(?:[a-z-]+/){1,2}\.gitkeep))$"
)
# The files classify_file() opens, besides skills/<name>/SKILL.md.
READ_BY_ROUTER = re.compile(r"^(?:identity|infra|workflow|docs|themes|\.claude/agents)/")


def git(*args: str, stdin: bytes | None = None) -> bytes:
    return subprocess.run(["git", *args], input=stdin, check=True, stdout=subprocess.PIPE).stdout


def changed_files(commits: bytes, tip: str) -> dict[str, set[str]]:
    """commit -> files to judge there: the tip where the file still exists, else the last commit that had it."""
    if not commits.strip():
        return {}
    at_tip = set(git("ls-tree", "-r", "-z", "--name-only", tip).decode("utf-8", "surrogateescape").split("\0"))
    out = git("diff-tree", "-r", "-z", "-m", "--root", "--no-renames", "--diff-filter=d", "--name-only",
              "--stdin", stdin=commits).decode("utf-8", "surrogateescape")
    known = set(commits.decode().split())
    found: dict[str, set[str]] = defaultdict(set)
    seen: set[str] = set()
    current = tip
    for token in out.replace("\n", "\0").split("\0"):
        head = token.split(" ", 1)[0]
        if head in known:
            current = head
        elif token and token not in seen:
            seen.add(token)
            found[tip if token in at_tip else current].add(token)
    return found


def write_out(commit: str, paths: set[str], into: Path) -> None:
    """The files the router will open, as `commit` holds them."""
    skills = {"/".join(p.split("/")[:2]) + "/SKILL.md" for p in paths if p.startswith("skills/") and p.count("/") > 1}
    wanted = {p for p in paths if READ_BY_ROUTER.match(p)} | skills
    if any("/assets/logos/" in p for p in paths):      # a logo has the tier of the theme that names it
        wanted |= set(git("ls-tree", "-z", "--name-only", commit, "themes/").decode("utf-8", "surrogateescape").split("\0"))
    for path in filter(None, wanted):
        blob = subprocess.run(["git", "cat-file", "blob", f"{commit}:{path}"],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if blob.returncode == 0:                        # absent: the router fails closed on it
            target = into / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blob.stdout)


def load_router():
    spec = importlib.util.spec_from_file_location("push_scope_router", ROUTER)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def not_core(router, path: str) -> bool:
    return not SHIPPED.match(path) and router.classify_file(path) != "core"


def emit(paths) -> int:
    sys.stdout.buffer.write("".join(f"{p}\n" for p in sorted(paths)).encode("utf-8", "surrogateescape"))
    return 0


def main(argv: list[str]) -> int:
    tip = argv[0]
    router = load_router()
    if tip == "--tree":
        listed = sys.stdin.buffer.read().decode("utf-8", "surrogateescape").split("\n")
        return emit(p for p in listed if p and not_core(router, p))
    root = git("rev-parse", "--show-toplevel").decode().strip()
    os.chdir(root)
    private: set[str] = set()
    for commit, paths in changed_files(sys.stdin.buffer.read(), tip).items():
        with tempfile.TemporaryDirectory() as tmp:
            write_out(commit, paths, Path(tmp))
            os.chdir(tmp)
            try:
                router._LOGO_BY_THEME_CACHE = None
                private |= {p for p in paths if not_core(router, p)}
            finally:
                os.chdir(root)
    return emit(private)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
