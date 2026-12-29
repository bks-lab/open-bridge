#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Commit what a person wrote on an always-on clone, and push it.

    python3 scripts/work-sync.py [--root R] --actor NAME [--shared] [--path work/tasks/x/STATUS.md ...]

A cockpit served on another machine (bridge-cockpit.py serve --served) writes into a clone a puller may reset to
its upstream, so a person's entry has to reach the upstream as soon as it lands. This script commits the named
paths and nothing else, rebases onto the upstream and pushes. Without --path it only pushes what waits.

Only work/tasks/, work/done/, work/inbox/ and work/log.md are accepted: a task's close moves its folder from one to
the other, and the log row names who did it. The generated work/board.md is put back, not committed: the next
render writes it anyway, and a local copy would collide with the next pull.

--shared is for a checkout people and agents work in (cockpit.sync_inbox). It takes inbox items only, commits them and
sends them without touching anything else there: no rebase, no stash, no other file. Where the branch has moved on, or
holds other unpushed commits, the items go out as a commit of their own on top of the upstream; the next merge finds
the same files on both sides.

Exit codes as the puller's: 0 done, 75 the commit stays local and the next run pushes it (no network, a lost race),
65 needs a person (a real conflict, unpushed commits outside the list), 2 a path outside the list, nothing written,
1 anything else.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import posixpath
import subprocess
import sys
import tempfile
from pathlib import Path

PREFIXES = ("work/tasks/", "work/done/", "work/inbox/")
FILES = ("work/log.md",)
GENERATED = ("work/board.md", "work/inbox.md")
PUSH_TRIES = 3
INBOX = "work/inbox/"
# a merge, rebase or pick somebody has under way: a commit now would end up inside it
BUSY = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply")


def allowed(path: str) -> bool:
    if not path or path.startswith("/") or posixpath.normpath(path) != path:
        return False
    return path in FILES or any(path.startswith(p) and len(path) > len(p) for p in PREFIXES)


def sync(root: Path, actor: str, paths: list[str]) -> int:
    def git(*args: str, timeout: float = 120) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=timeout)

    if paths:
        known = [p for p in paths if (root / p).exists()
                 or git("ls-files", "--error-unmatch", "--", p).returncode == 0]
        if known:
            done = git("add", "-A", "--", *known)
            if done.returncode != 0:
                print(f"work sync: {done.stderr.strip()[:200]}", file=sys.stderr)
                return 1
            if git("diff", "--cached", "--quiet", "--", *known).returncode != 0:
                done = git("commit", "-q", "-m", f"work: {actor} {dt.datetime.now():%Y-%m-%d %H:%M}", "--", *known)
                if done.returncode != 0:
                    print(f"work sync: {done.stderr.strip()[:200]}", file=sys.stderr)
                    return 1
    for path in GENERATED:
        if git("ls-files", "--error-unmatch", "--", path).returncode == 0:
            git("checkout", "--", path)
    for _ in range(PUSH_TRIES):
        if git("fetch", "--quiet").returncode != 0:
            print("work sync: fetch failed, the commit stays local", file=sys.stderr)
            return 75
        if git("rev-parse", "--abbrev-ref", "@{u}").returncode != 0:
            print("work sync: the branch has no upstream", file=sys.stderr)
            return 1
        outside = [p for p in git("diff", "--name-only", "@{u}...HEAD").stdout.split() if not allowed(p)]
        if outside:
            print(f"work sync: unpushed commits outside the list ({', '.join(outside[:3])}), not pushing",
                  file=sys.stderr)
            return 65
        if git("rev-list", "--count", "@{u}..HEAD").stdout.strip() == "0":
            return 0
        done = git("rebase", "--autostash", "@{u}")
        if done.returncode != 0:
            git("rebase", "--abort")
            print(f"work sync: rebase failed and was aborted: {done.stderr.strip()[:200]}", file=sys.stderr)
            return 65
        if git("push", "--quiet").returncode == 0:
            return 0
    print("work sync: push failed, the commit stays local", file=sys.stderr)
    return 75


def item_of(path: str) -> str | None:
    """The folder of the inbox item a path lies in; None for anything else."""
    parts = path.split("/")
    return "/".join(parts[:3]) if allowed(path) and path.startswith(INBOX) and len(parts) > 3 else None


def sync_shared(root: Path, actor: str, items: list[str]) -> int:
    """Commit the folders of these inbox items and bring them to the upstream; index, files and branch of whoever works
    here stay as they are, but for that one commit."""
    def git(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=120,
                              env={**os.environ, **env} if env else None)

    def out(*args: str) -> str:
        return git(*args).stdout.strip()

    def say(code: int, text: str) -> int:
        print(f"work sync: {text}", file=sys.stderr)
        return code

    def entry(rev: str, path: str) -> str:
        """`mode type sha` of a path in a commit, "" where it is not there"""
        return out("ls-tree", rev, "--", path).split("\t")[0]

    if any(Path(root, out("rev-parse", "--git-path", x)).exists() for x in BUSY):
        return say(75, "a merge or rebase is under way, trying again later")
    if git("symbolic-ref", "-q", "HEAD").returncode != 0:
        return say(75, "no branch is checked out, trying again later")
    known = [i for i in items if (root / i).is_dir() or out("ls-files", "--", i)]
    if known and out("status", "--porcelain", "-uall", "--", *known):
        message = f"inbox: {actor} {dt.datetime.now():%Y-%m-%d %H:%M}"
        for step in (("add", "-A", "--", *known), ("commit", "-q", "-m", message, "--", *known)):
            done = git(*step)
            if done.returncode != 0:      # mostly another git holding the lock
                return say(75, f"not committed: {done.stderr.strip()[-200:]}")
    head = out("symbolic-ref", "HEAD")
    remote, _, target = out("for-each-ref", "--format=%(upstream:remotename) %(upstream:remoteref)", head).partition(" ")
    if not (remote and target):
        return say(1, "the branch has no upstream")
    for _ in range(PUSH_TRIES):
        if git("fetch", "--quiet", remote).returncode != 0:
            return say(75, "fetch failed, the commit stays local")
        up, base = out("rev-parse", "@{u}"), out("merge-base", "@{u}", "HEAD")
        if not (up and base):
            return say(65, "the branch and its upstream share no history")
        send, clash = {}, []
        for path in out("-c", "core.quotePath=false", "diff", "--name-only", "--no-renames", base, "HEAD", "--",
                        *known).splitlines() if known else []:
            ours, theirs = entry("HEAD", path), entry(up, path)
            if ours == theirs:
                continue
            if theirs != entry(base, path):
                clash.append(path)        # changed on both sides: theirs stays, a person merges
            else:
                send[path] = ours
        if send:
            ahead = out("-c", "core.quotePath=false", "diff", "--name-only", base, "HEAD").splitlines()
            commit = "HEAD"
            if base != up or not all(p.startswith(INBOX) for p in ahead):
                with tempfile.TemporaryDirectory() as tmp:
                    env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
                    ok = git("read-tree", up, env=env).returncode == 0
                    for path, e in send.items():
                        step = ("--add", "--cacheinfo", f"{e.split()[0]},{e.split()[2]},{path}") if e else ("--force-remove", path)
                        ok = ok and git("update-index", *step, env=env).returncode == 0
                    tree = git("write-tree", env=env).stdout.strip() if ok else ""
                commit = tree and out("commit-tree", tree, "-p", up, "-m", f"inbox: {actor} {dt.datetime.now():%Y-%m-%d %H:%M}")
                if not commit:
                    return say(1, "the commit for the upstream could not be built")
            done = git("push", "--quiet", remote, f"{commit}:{target}")
            if done.returncode != 0:
                refused = done.stderr.strip()[-200:]
                continue                  # mostly somebody was faster: look again
        if clash:
            return say(65, f"changed on both sides ({', '.join(clash[:3])}), merge it by hand")
        return 0
    return say(75, f"push failed, the commit stays local: {refused}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="work-sync.py", description="Commit and push a person's entries.")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--actor", required=True)
    parser.add_argument("--path", action="append", default=[])
    parser.add_argument("--shared", action="store_true", help="a checkout others work in: inbox items only, nothing else is touched")
    args = parser.parse_args(argv)
    bad = [p for p in args.path if not (item_of(p) if args.shared else allowed(p))]
    if bad:
        print(f"work sync: outside the list: {bad[0][:120]}", file=sys.stderr)
        return 2
    if args.shared:
        return sync_shared(Path(args.root), args.actor, sorted({item_of(p) for p in args.path}))
    return sync(Path(args.root), args.actor, args.path)


if __name__ == "__main__":
    sys.exit(main())
