# SPDX-License-Identifier: MIT
"""Work that is no project yet: which live session is at something bigger, read from its own transcript and those of
its sub-agents, for the list `seen` of the page "Projects" (delegations.py).

- **The rule** (`big`): at least AGENTS_MIN sub-agents and WITH_AGENTS_MS of activity, or ALONE_MS alone, and the first
  prompt is no routine. It is worked out from the files, never from watching: scans run only while a page is open.
- **Activity** is the time between two events up to GAP_MS apart, over the session's transcript and its sub-agents'
  together, so what overlaps counts once. A file keeps the stretches of its events, never an event.
- **Reading is cheap**: a file is read from where the last scan stopped, at most READ_MAX of all files a scan; the rest
  follows with the next one. One that was truncated or written anew is read anew, a line that does not parse is skipped.
- Of the words only the first prompt is kept, in memory, at most GOAL_MAX characters: it fills in the form of a new
  project. It is never logged and never written.
"""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
from typing import Any

from . import guide
from .sessions import claude_dir, event_ms, transcript_path

AGENTS_MIN = 2
WITH_AGENTS_MS = 20 * 60_000
ALONE_MS = 60 * 60_000
GAP_MS = 10 * 60_000
GOAL_MAX = 600
READ_MAX = 32 * 1024 * 1024
MARK = 256                      # so many bytes at the start and before the place reached tell a file written anew
# what starts with one of these is a run of the house, not work towards a goal (cockpit.projects.routine)
ROUTINE = ("briefing", "debrief", "doc-system", "archive", "checkup", "inbox", "calendar")
# commands of the agent itself: they ask for nothing, the prompt after them is the first one
HARNESS = frozenset("clear compact config context cost effort exit fast help login logout mcp model permissions plugin "
                    "rename resume status theme usage".split())
COMMAND_RE = re.compile(r"<command-name>\s*/?([\w:.-]+)\s*</command-name>")
ARGS_RE = re.compile(r"<command-args>(.*?)</command-args>", re.S)
TYPED_RE = re.compile(r"/([\w:.-]+)(?=\s|\Z)")
# how workplace.py launch_prompt begins for an inbox item, with and without a start note, whatever the mode
INBOX_TAB_RE = re.compile(r"(?:The person gave you a sentence for this start: .{0,200}?inbox\.py show .{0,300}? disagree\. )?"
                          r"You are the tab (?:for|that finds the missing context for) inbox item ", re.S)
# transcripts the agent writes for itself beside the sub-agents a session started
OWN_AGENT_RE = re.compile(r"agent-a(?:compact|prompt_suggestion|side_question)-")


def joined(spans: list) -> list:
    """Stretches of time in order, those at most GAP_MS apart as one"""
    out: list = []
    for a, b in sorted(spans):
        if out and a - out[-1][1] <= GAP_MS:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def prompt_of(entry: dict) -> tuple[str, str | None, bool] | None:
    """(what the person wrote, cut to GOAL_MAX, the slash command it starts with, whether an inbox tab was started with it)
    of an event; None where it is no prompt"""
    if entry.get("type") != "user" or any(entry.get(k) for k in ("isSidechain", "isMeta", "isCompactSummary")):
        return None
    content = (entry.get("message") if isinstance(entry.get("message"), dict) else {}).get("content")
    if isinstance(content, list):
        content = "\n".join(b["text"] for b in content if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
    named = COMMAND_RE.search(content) if isinstance(content, str) else None
    if named:
        args = ARGS_RE.search(content)
        text, command = guide.clean(f"/{named[1]} {args[1] if args else ''}"), named[1]
    else:
        text = guide._user_text(content)
        typed = TYPED_RE.match(text or "")
        command = typed[1] if typed else None
    return None if not text or command in HARNESS else (guide.clean(text, GOAL_MAX), command, bool(INBOX_TAB_RE.match(text)))


class Transcript:
    """What is known of one file: how far it was read, when something happened in it, its first prompt"""

    def __init__(self) -> None:
        self.stamp: tuple | None = None     # (mtime, size) it was read to the end at
        self.start_over(None)

    def start_over(self, ino: int | None) -> None:
        self.ino, self.at, self.head, self.tail = ino, 0, b"", b""
        self.spans: list = []
        self.first: tuple[str, str | None, bool] | None = None

    def same(self, fh: Any, st: os.stat_result) -> bool:
        """Whether what was read of the file still stands in it"""
        if self.ino != st.st_ino or st.st_size < self.at or fh.read(len(self.head)) != self.head:
            return False
        fh.seek(self.at - len(self.tail))
        return fh.read(len(self.tail)) == self.tail

    def read(self, path: Path, room: int, prompts: bool) -> int:
        """Read on for at most about `room` bytes and return how many; an unfinished last line waits for its end"""
        began, times, done = self.at, [], False
        try:
            st = path.stat()
            if self.stamp == (st.st_mtime_ns, st.st_size):
                return 0
            with path.open("rb") as fh:
                st = os.fstat(fh.fileno())
                if not self.same(fh, st):
                    self.start_over(st.st_ino)
                fh.seek(self.at)
                began = self.at
                while self.at - began < room:
                    line = fh.readline()
                    if not line.endswith(b"\n"):
                        done = True
                        break
                    self.at += len(line)
                    if len(self.head) < MARK:
                        self.head = (self.head + line)[:MARK]
                    self.tail = line[-MARK:]
                    try:
                        entry = json.loads(line)
                    except (ValueError, RecursionError):
                        continue
                    if not isinstance(entry, dict):
                        continue
                    when = event_ms(entry)
                    if when is not None:
                        times.append([when, when])
                    if prompts and self.first is None:
                        self.first = prompt_of(entry)
        except OSError:         # gone or locked: what was read counts, the next scan tries again
            done = False
        if times:
            self.spans = joined([*self.spans, *times])
        self.stamp = (st.st_mtime_ns, st.st_size) if done else None
        return self.at - began


class Recogniser:
    def __init__(self, routine: tuple = ROUTINE) -> None:
        self.routine = frozenset(routine)
        self.lock = threading.Lock()
        self.files: dict[str, dict[str, Transcript]] = {}   # sid -> path -> what is known of it
        self.found: dict[str, dict] = {}                    # sid -> {agents, active_ms, goal, big}

    def is_routine(self, first: tuple[str, str | None, bool] | None) -> bool:
        return bool(first) and (first[1] in self.routine or first[2])

    def read(self, sessions: list[dict], live: set, base: Path | None = None) -> None:
        """Read on in the transcripts of these sessions; what is known of one that is not `live` any more goes"""
        base, room = base or claude_dir(), READ_MAX
        with self.lock:
            self.files = {sid: v for sid, v in self.files.items() if sid in live}
            found = {sid: v for sid, v in self.found.items() if sid in live}
            for x in sessions:
                sid, main = x["sid"], transcript_path(base, x["cwd"], x["sid"])
                try:
                    agents = [p for p in sorted((main.with_suffix("") / "subagents").glob("agent-*.jsonl")) if not OWN_AGENT_RE.match(p.name)]
                except OSError:
                    agents = []
                known = self.files.get(sid) or {}
                files = self.files[sid] = {str(p): known.get(str(p)) or Transcript() for p in (main, *agents)}
                for path, file in files.items():
                    if room <= 0:
                        break
                    room -= file.read(Path(path), room, path == str(main))
                active = sum(b - a for a, b in joined([s for f in files.values() for s in f.spans]))
                first = files[str(main)].first
                big = (len(agents) >= AGENTS_MIN and active >= WITH_AGENTS_MS or active >= ALONE_MS) and not self.is_routine(first)
                found[sid] = {"agents": len(agents), "active_ms": active, "goal": first[0] if first else "",
                              "big": big or bool((found.get(sid) or {}).get("big"))}
            self.found = found

    def of(self, sid: str) -> dict | None:
        """{agents, active_ms, goal, big} of a session, None while nothing of it was read"""
        with self.lock:
            return self.found.get(sid)
