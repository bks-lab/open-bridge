# SPDX-License-Identifier: MIT
"""Work that is no project yet: which session is at something bigger, or was, read from its own transcript and those of
its sub-agents, for the lists `seen` and `ended` of the page "Projects" (delegations.py).

- **The rule** (`big`): at least AGENTS_MIN sub-agents and WITH_AGENTS_MS of activity, or ALONE_MS alone, and the first
  prompt is no routine. It is worked out from the files, never from watching: scans run only while a page is open.
- **Activity** is the time between two events up to GAP_MS apart, over the session's transcript and its sub-agents'
  together, so what overlaps counts once. A file keeps the stretches of its events, never an event.
- **A session whose task was closed** starts over there: only what came after counts (`since`).
- **A run of a program** (`headless`) is no person's work: every `entrypoint` of its transcript begins with HEADLESS. A run that a
  person went on with, and one that names none, is a person's.
- **Which task it works on** (`strong`): one it wrote to, or named in NAMED_MIN events. Reading one STATUS.md is no work.
- **Reading is cheap**: a file is read from where the last scan stopped, at most READ_MAX of all files a scan; the rest
  follows with the next one. One that was truncated or written anew is read anew, a line that does not parse is skipped.
- Of the words only the title and the first PROMPTS_MAX prompts are kept, in memory, at most GOAL_MAX characters each: one
  fills in the form of a new project. They are never logged and never written.
"""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
from typing import Any

from . import guide
from .sessions import claude_dir, event_ms, event_texts, transcript_path

AGENTS_MIN = 2
WITH_AGENTS_MS = 20 * 60_000
ALONE_MS = 60 * 60_000
GAP_MS = 10 * 60_000
GOAL_MAX = 600
GOAL_MIN = 20                   # a shorter prompt ("test", "go on") says nothing about a goal
PROMPTS_MAX = 10
NAMED_MIN = 3
HEADLESS = "sdk-"                # `claude -p` and the SDKs; `cli` and `claude-desktop` are a person's
READ_MAX = 64 * 1024 * 1024
RECENT = 400                    # a task named further back than so many events is no longer what a session is at
LONG = 64 * 1024                # a longer line is mostly a picture or a file: only its time is looked for (time_in)
MARK = 256                      # so many bytes at the start and before the place reached tell a file written anew
# what starts with one of these is a run of the house, not work towards a goal (cockpit.projects.routine)
ROUTINE = ("briefing", "debrief", "doc-system", "archive", "checkup", "inbox", "calendar")
# commands of the agent itself: they ask for nothing, the prompt after them is the first one
HARNESS = frozenset("clear compact config context cost effort exit fast help login logout mcp model permissions plugin "
                    "rename resume status theme usage".split())
ARGS_RE = re.compile(r"<command-args>(.*?)</command-args>", re.S)
TYPED_RE = re.compile(r"/([\w:.-]+)(?=\s|\Z)")
# how workplace.py launch_prompt begins for an inbox item, with and without a start note, whatever the mode
INBOX_TAB_RE = re.compile(r"(?:The person gave you a sentence for this start: .{0,200}?inbox\.py show .{0,300}? disagree\. )?"
                          r"You are the tab (?:for|that finds the missing context for) inbox item ", re.S)
# a prompt a program wrote (workplace.py): the person's own comes after it
STARTED_RE = re.compile(r"The person gave you a sentence for this start: |You are the (?:[\w-]+ ){0,3}(?:tab|coordinator) ")
# nothing but what was pasted: a placeholder, an address, a path, a fenced block
PASTE_RE = re.compile(r"(?:\s*(?:\[(?:Pasted text|Image)[^\]]*\]|https?://\S+|~?/\S+))+\s*|\s*```.*```\s*", re.S)
# what stands in a prompt and is none: a text that was pasted, a command the person ran in the shell, and its output
BLOCK_RE = re.compile(r"<(pasted_content|bash-input|bash-stdout|bash-stderr)\b[^>]*>.*?</\1>", re.S)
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
SLUG = r"([a-z0-9][a-z0-9-]{0,79})(?![A-Za-z0-9_-])"
KEY_RE = re.compile(r"(?<![A-Za-z0-9_-])task:" + SLUG)
PATH_RE = re.compile(r"work/(?:tasks|streams)/" + SLUG)
CALL_RE = re.compile(r"(?<![\w.-])task\.py\s+([a-z][a-z-]*)(?:\s+--?[A-Za-z][\w-]*)*(?:\s+--)?\s+[\"']?" + SLUG)
READS = ("parts", "review")     # the verbs of task.py that change no task
EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# a shell command that writes into the path right after it
SHELL_WRITE_RE = re.compile(r"(?:>|\btee(?:\s+-a)?\s|\bsed\s+-i\b[^|;&\n]*\s)\s*[\"']?\S*\Z")
MAYBE = (b"task:", b"task.py", b"work/tasks/", b"work/streams/")


def time_in(line: bytes) -> dict | None:
    """The time of a long line without reading its JSON: {timestamp} where the key stands in it exactly once"""
    key = b'"timestamp":"'
    at = line.find(key)
    if at < 0 or line.find(key, at + 1) >= 0 or not line.endswith(b"}\n"):
        return None
    return {"timestamp": line[at + len(key):at + len(key) + 40].split(b'"')[0].decode("ascii", "replace")}


def prompt_of(entry: dict) -> tuple[str, str | None, bool] | None:
    """(what the person wrote, cut to GOAL_MAX, the slash command it starts with, whether an inbox tab was started with it)
    of an event; None where it is no prompt. With a command the words are what stands after it. An event whose `origin`
    names something else than a person (a sub-agent's report, a schedule) is no prompt"""
    if entry.get("type") != "user" or any(entry.get(k) for k in ("isSidechain", "isMeta", "isCompactSummary")):
        return None
    origin = entry.get("origin")
    if isinstance(origin, dict) and origin.get("kind") not in (None, "human"):
        return None
    content = (entry.get("message") if isinstance(entry.get("message"), dict) else {}).get("content")
    if isinstance(content, list):
        content = "\n".join(b["text"] for b in content if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
    content = BLOCK_RE.sub(" ", content) if isinstance(content, str) else ""
    text = guide._user_text(content) or ""
    typed = TYPED_RE.match(text)
    if not text or (typed and typed[1] in HARNESS):
        return None
    args = ARGS_RE.search(content)
    said = text if not typed else args[1] if args else text[typed.end():]
    return guide.clean(said, GOAL_MAX), typed[1] if typed else None, bool(INBOX_TAB_RE.match(text))


def goal_of(prompts: list, since: float = 0, routine: frozenset = frozenset(ROUTINE)) -> str:
    """The first of these (when, prompt_of) that says what the person wants, after `since`; "" without one. The words
    after a routine command never do"""
    for when, (text, command, _) in prompts:
        if (when or 0) >= since and command not in routine and len(text) >= GOAL_MIN and not PASTE_RE.fullmatch(text) and not STARTED_RE.match(text):
            return text
    return ""


def paths_in(text: str, roots: tuple) -> list[tuple[str, int]]:
    """(slug, where) of the task folders a text names, relative or under this Bridge's root, never under another one"""
    return [(x[1], x.start()) for x in PATH_RE.finditer(text)
            if text.endswith(roots, 0, x.start()) or not re.match(r"[A-Za-z0-9_./~-]", text[x.start() - 1:x.start()])]


def tasks_in(entry: dict, roots: tuple) -> tuple[set, set]:
    """(named, written to): the slugs in an event's words and tool calls, and those of them a tool call writes to"""
    named: set = set()
    wrote: set = set()
    for text in event_texts(entry) or []:
        named |= {x[1] for x in KEY_RE.finditer(text)} | {x[2] for x in CALL_RE.finditer(text)} | {slug for slug, _ in paths_in(text, roots)}
    content = (entry.get("message") if isinstance(entry.get("message"), dict) else {}).get("content")
    for block in content if named and entry.get("type") == "assistant" and isinstance(content, list) else ():
        if not isinstance(block, dict) or block.get("type") != "tool_use" or not isinstance(block.get("input"), dict):
            continue
        given = block["input"]
        if block.get("name") in EDITS:
            wrote |= {slug for slug, _ in paths_in(str(given.get("file_path") or given.get("notebook_path") or ""), roots)}
        elif isinstance(given.get("command"), str):
            line = given["command"]
            wrote |= {x[2] for x in CALL_RE.finditer(line) if x[1] not in READS}
            wrote |= {slug for slug, at in paths_in(line, roots) if SHELL_WRITE_RE.search(line[max(0, at - 400):at])}
    return named, wrote


class Transcript:
    """What is known of one file: how far it was read, when something happened in it, its title, its first prompts and
    the tasks it names: {slug: [events that name it, whether it wrote to it, the last event that names it alone, the last
    one that ties it strongly: a write, or a mention from the NAMED_MIN-th on]}"""

    def __init__(self) -> None:
        self.broken = False                 # it is not there, or nobody may read it
        self.locked = False                 # it is there, and nobody may read it
        self.stamp: tuple | None = None     # (mtime, size) it was read to the end at; None: there is more to read
        self.start_over(None)

    def start_over(self, ino: int | None) -> None:
        self.ino, self.at, self.head, self.tail = ino, 0, b"", b""
        self.spans: list = []
        self.title: str | None = None
        self.named_by_hand = False
        self.headless: bool | None = None       # None: no event said how the session was started
        self.prompts: list = []
        self.tasks: dict[str, list] = {}
        self.events = 0

    def same(self, fh: Any, st: os.stat_result) -> bool:
        """Whether what was read of the file still stands in it"""
        if self.ino != st.st_ino or fh.read(len(self.head)) != self.head:
            return False
        fh.seek(self.at - len(self.tail))
        return fh.read(len(self.tail)) == self.tail

    def read(self, path: Path, room: float, main: bool = False, roots: tuple = ()) -> int:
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
                        # the result of a tool is no prompt and names no task
                        entry = time_in(line) if len(line) > LONG and (not main or b'"tool_result"' in line) else None
                        entry = entry or json.loads(line)
                    except (ValueError, RecursionError):
                        continue
                    if not isinstance(entry, dict):
                        continue
                    when = event_ms(entry)
                    if when is not None:
                        times.append([when, when])
                    if main:
                        self.take(entry, when, line, roots)
            self.broken = self.locked = False
        except OSError as exc:         # gone or locked: what was read counts, the next scan tries again
            done, self.broken, self.locked = False, True, not isinstance(exc, FileNotFoundError)
        if times:
            self.spans = joined([*self.spans, *times])
        self.stamp = (st.st_mtime_ns, st.st_size) if done else None
        return self.at - began

    def take(self, entry: dict, when: int | None, line: bytes, roots: tuple) -> None:
        """What an event of the session itself says about it"""
        kind = entry.get("type")
        if kind in ("ai-title", "custom-title"):
            title = guide.clean(entry.get("customTitle" if kind == "custom-title" else "aiTitle"), 80)
            if title and (kind == "custom-title" or not self.named_by_hand):
                self.title, self.named_by_hand = title, kind == "custom-title"
        if isinstance(entry.get("entrypoint"), str):
            self.headless = entry["entrypoint"].startswith(HEADLESS) and self.headless is not False
        if len(self.prompts) < PROMPTS_MAX:
            prompt = prompt_of(entry)
            if prompt:
                self.prompts.append((when, prompt))
        if kind not in ("user", "assistant"):
            return
        self.events += 1
        if any(k in line for k in MAYBE):
            named, wrote = tasks_in(entry, roots)
            for slug in named:
                known = self.tasks.setdefault(slug, [0, False, 0, 0])
                known[0] += 1
                known[1] = known[1] or slug in wrote
                if len(named) == 1:
                    known[2] = self.events
                if slug in wrote or known[0] >= NAMED_MIN:
                    known[3] = self.events


class Recogniser:
    def __init__(self, routine: tuple = ROUTINE) -> None:
        self.routine = frozenset(routine)
        self.lock = threading.Lock()                        # one reading at a time; who asks never waits for it
        self.files: dict[str, dict[str, Transcript]] = {}   # sid -> path -> what is known of it, the session's own first
        self.once: set = set()                              # (sid, since) that met the rule: they stay

    def is_routine(self, prompts: list) -> bool:
        return bool(prompts) and (prompts[0][1][1] in self.routine or prompts[0][1][2])

    def read(self, sessions: list[dict], live: set, base: Path | None = None, roots: tuple = (), room: float | None = None, brief: bool = False) -> None:
        """Read on in the transcripts of these sessions ({sid, cwd}, or {sid, path}); what is known of one that is not
        `live` any more goes. `roots`: the ways this Bridge's root is written (sessions.root_spellings); `brief`: leave out
        the sub-agents of a session that meets the rule alone"""
        base, room, under = base or claude_dir(), READ_MAX if room is None else room, tuple(f"{r.rstrip('/')}/" for r in roots if r)
        with self.lock:
            files = {sid: v for sid, v in self.files.items() if sid in live}
            order = []
            for x in sessions:
                main = x.get("path") or transcript_path(base, x["cwd"], x["sid"])
                try:
                    agents = [p for p in sorted((main.with_suffix("") / "subagents").glob("agent-*.jsonl")) if not OWN_AGENT_RE.match(p.name)]
                except OSError:
                    agents = []
                known = files.get(x["sid"]) or {}
                files[x["sid"]] = {str(p): known.get(str(p)) or Transcript() for p in (main, *agents)}
                order.append(list(files[x["sid"]].items()))
            # the sessions' own transcripts first: they say who is at which task
            for main, *_ in order:
                room -= main[1].read(Path(main[0]), room, True, under) if room > 0 else 0
            for main, *agents in order:
                if brief and sum(b - a for a, b in main[1].spans) >= ALONE_MS:
                    continue
                for path, file in agents:
                    room -= file.read(Path(path), room) if room > 0 else 0
            self.files, self.once = files, {k for k in self.once if k[0] in live}

    def of(self, sid: str, since: float = 0) -> dict | None:
        """{agents, active_ms, goal, big, title, headless} of a session, counted from `since` on; None where nothing of it was read"""
        files = list((self.files.get(sid) or {}).values())
        if not files:
            return None
        spans = [[max(a, since), b] for f in files for a, b in f.spans if b > since]
        agents = sum(1 for f in files[1:] if not since or (f.spans and f.spans[0][0] >= since))
        active = sum(b - a for a, b in joined(spans))
        if (agents >= AGENTS_MIN and active >= WITH_AGENTS_MS or active >= ALONE_MS) and not self.is_routine(files[0].prompts):
            self.once.add((sid, since))
        return {"agents": agents, "active_ms": active, "goal": goal_of(files[0].prompts, since, self.routine), "big": (sid, since) in self.once, "title": files[0].title,
                "headless": bool(files[0].headless)}

    def through(self, sid: str) -> bool:
        """Whether a session's own transcript was read to its end; before that nothing it did not do is known"""
        file = next(iter((self.files.get(sid) or {}).values()), None)
        return file is not None and file.stamp is not None

    def pending(self, sid: str) -> bool:
        """Whether there is more to read of a session's own transcript, so what it is at may not be known yet"""
        file = next(iter((self.files.get(sid) or {}).values()), None)
        return file is None or (file.stamp is None and not file.broken)

    def locked(self, sid: str) -> bool:
        """Whether a session's own transcript is there and cannot be read"""
        file = next(iter((self.files.get(sid) or {}).values()), None)
        return file is not None and file.locked

    def at_task(self, sid: str) -> list[str]:
        """The tasks a session named alone in an event not long ago, the last one first"""
        file = next(iter((self.files.get(sid) or {}).values()), None)
        found = [(last, slug) for slug, (_, _, last, _) in list(file.tasks.items()) if last and file.events - last < RECENT] if file else []
        return [slug for _, slug in sorted(found, reverse=True)]

    def strong(self, sid: str) -> list[str]:
        """The tasks a session works or worked on by its own transcript: it wrote to one or named it often. The one it did
        so for last comes first, however long ago that is: a long run does not name its task again and again"""
        file = next(iter((self.files.get(sid) or {}).values()), None)
        found = list(file.tasks.items()) if file else []
        return [slug for slug, known in sorted(found, key=lambda t: -t[1][3]) if known[3]]
