# SPDX-License-Identifier: MIT
"""A served cockpit's writes reach the upstream: which paths a person's action changed, kept until they are committed.

The cockpit compares the work tree before and after a person's action, so a file somebody else left open on this
clone is never swept along. The paths go into a queue file first and are worked off one call at a time by
scripts/work-sync.py, so a server that stops between the two loses nothing. Exit 75 means the commit is safe locally
and the puller's next run pushes it. Anything else stays queued and is tried again.

On the owner's own computer (`shared`, cockpit.sync_inbox) only inbox items go out, so a yes reaches the machine that
acts on it. No puller helps there: 75 stays queued too, and a try that fails again and again waits longer each time.
"""
from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path
from typing import Callable

RETRY_S = 60
RETRY_MAX_S = 900
WATCHED = "work"
PREFIXES = ("work/tasks/", "work/done/", "work/inbox/")
INBOX = "work/inbox/"


class WorkSync:
    def __init__(self, root: Path, state_dir: Path, run: Callable[[list[str], str], int],
                 note: Callable[[str], None] = lambda _: None, shared: bool = False):
        self.root = Path(root)
        self.queue = Path(state_dir) / "work-sync.jsonl"
        self.run = run
        self.note = note
        self.shared = shared
        self.noted: int | None = None      # the exit code last written down: the same one again says nothing new
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stopped = threading.Event()

    def snapshot(self) -> dict[str, int]:
        """Every changed file under work/, by its modification time: a second write to an open file counts too."""
        done = subprocess.run(["git", "-C", str(self.root), "status", "--porcelain=v1", "-z", "--no-renames", "-uall",
                               "--", INBOX if self.shared else WATCHED], capture_output=True, text=True, timeout=60)
        out: dict[str, int] = {}
        for entry in done.stdout.split("\0"):
            if len(entry) > 3:
                path = entry[3:]
                try:
                    out[path] = (self.root / path).stat().st_mtime_ns
                except OSError:
                    out[path] = 0
        return out

    def after(self, before: dict[str, int], person: str) -> list[str]:
        now = self.snapshot()
        paths = sorted(p for p, stamp in now.items() if before.get(p) != stamp)
        if self.shared:                    # an item's own folder, no loose file beside them
            paths = [p for p in paths if p.startswith(INBOX) and p.count("/") > 2]
        else:
            paths = [p for p in paths if p.startswith(PREFIXES) or p == "work/log.md"]
        if paths:
            with self.lock:
                self.queue.parent.mkdir(parents=True, exist_ok=True)
                with open(self.queue, "a", encoding="utf-8") as handle:
                    handle.write(json.dumps({"person": person, "paths": paths}) + "\n")
            self.wake.set()
        return paths

    def pending(self) -> list[dict]:
        with self.lock:
            try:
                lines = self.queue.read_text(encoding="utf-8").splitlines()
            except OSError:
                return []
        return [json.loads(x) for x in lines if x.strip()]

    def _drop_first(self) -> None:
        with self.lock:
            lines = self.queue.read_text(encoding="utf-8").splitlines(keepends=True)
            temp = self.queue.with_suffix(".tmp")
            temp.write_text("".join(lines[1:]), encoding="utf-8")
            temp.replace(self.queue)

    def drain(self) -> bool:
        """Work the queue off in order. False when an entry stays for the next try."""
        while True:
            entries = self.pending()
            if not entries:
                return True
            code = self.run(entries[0]["paths"], entries[0]["person"])
            if code not in ((0,) if self.shared else (0, 75)):
                if not self.shared or code != self.noted:
                    self.note(f"work sync: exit {code}, {len(entries)} waiting")
                self.noted = code
                return False
            self.noted = None
            self._drop_first()

    def loop(self) -> None:
        wait = RETRY_S
        while not self.stopped.is_set():
            self.wake.clear()
            try:
                ok = self.drain()
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                self.note(f"work sync: {error}")
                ok = False
            self.wake.wait(None if ok else wait)
            wait = min(wait * 2, RETRY_MAX_S) if self.shared and not ok else RETRY_S

    def stop(self) -> None:
        self.stopped.set()
        self.wake.set()
