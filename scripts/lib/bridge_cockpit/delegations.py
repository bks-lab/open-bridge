# SPDX-License-Identifier: MIT
"""The page "Projects": every open task or stream with `parts:` as one card (GET /api/delegations). An empty list is a
project nobody split yet: its card says who is on it (`unsplit`).

The list says what each part delivers and needs (lib/parts.py), the sessions scan who works, the inbox what waits for
the person, GitHub what is merged and what its CI says. This module puts the four side by side and names where they
contradict each other; the page only draws it. It reads and never writes: an answer goes through the inbox verbs.

- **An agent stands on a part** only when its description begins with the part's id and a colon (skills/delegate).
  Every other agent stands on the card.
- **A contradiction** is a kind and the ids it is about, the words are the page's (text-delegations.js). A source that
  did not answer contradicts nothing: `scanned`, `inbox` and a pull request's state are then unknown.
- **GitHub** is asked through `briefing.py detail`, which keeps an answer for ten minutes, on a thread of its own: at
  most ASK_MAX calls a time, never two times within ASK_GAP_S, the ones not looked at for longest first. "Done, but its
  pull request is open" needs an answer read after the list was last written, so such a part is asked past that keep.
- **What a Yes does** (`yes_plan`) is worked out here for the page and again for the click (actions_work.py do_it `said`).
- **Whether the coordinator hears of an answer** is read from the files of `inbox.py listen` (inbox_listen.py) and from
  nothing else: its claim says that somebody listens, its cursor that an answer was reported.
- **Where a card stands** (`band`): now, resting or finished; when it last moved comes from the day in its frontmatter,
  since a git pull writes the file's time anew. What closing it would leave behind (`close_of`) is worked out here for
  the page and again for the click (actions_work.py project_close).
- **Work without a project** (`seen`, `also`) is recognised from the transcripts of the live sessions (recognise.py).
- Every page holds `state()` (is there a tab, its count, a number that moves with each change) and reads the rest.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

from .. import inbox_listen, parts as pt
from ..inbox_verbs import by_person
from . import card as cd, details, model as m
from .recognise import Recogniser
from .text import TABLES

PAGE = "@delegations"
ASK_MAX = 12                # pull requests per refresh
ASK_GAP_S = 60              # between two refreshes
PULL_FRESH_S = 600          # as long as briefing.py keeps an answer
GIVE_UP = 3                 # calls in a row without an answer end a refresh
ASK_TIMEOUT = 40
INBOX_GAP_S = 60            # after an inbox that did not answer
ANSWER_KEPT_S = 86400       # an answer the coordinator has not taken up reads as given for this long
REST_MS = 24 * 3600_000     # a project that did not move for this long steps back
SEEN_NOW_MS = 30 * 60_000    # recognised work quiet for less stands with what runs now
SEEN_GONE_MS = 12 * 3600_000 # and quiet for more it is gone
QUIET_S = 900               # nothing of a task moved for this long before "nobody is at work" is said
DETAIL_MAX = 600
COMMAND_MAX = 2000
OFF = {"on": False, "waiting": 0, "rev": 0}
NOTHING = {"cards": [], "questions": [], "answers": [], "seen": [], "also": [], "running": 0}
UNSPLIT = {"list": [], **pt.overview([]), "problem": None}      # `parts: []` (task.py new --goal)
ASKS = ("decision", "question")
AGENT_RE = re.compile(r"\s*([a-z0-9][a-z0-9-]*):", re.I)
# what the cockpit writes before the words of a person who ends an item (actions_work.py v_settle)
NOTE_RE = re.compile("^(?:" + "|".join(re.escape(t[k]) for t in TABLES.values() for k in ("done_note", "drop_note")) + r")(?::\s*|\Z)")
COORDINATOR = "claude/delegate"     # who files a coordinator's questions (skills/delegate)
KEY_RE = re.compile(r"delegate:([^:]+):([^:]+)(?::|\Z)")


def open_steps(body: str) -> list[str]:
    """The open `- [ ]` lines under "## Next Steps", none inside a code fence and none the template left there"""
    out, inside, fence = [], False, None
    for line in body.splitlines():
        mark = cd.FENCE_RE.match(line)
        if mark:
            fence = None if fence == mark[1] else (fence or mark[1])
        elif not fence and re.match(r"#{1,2}\s", line):
            inside = line.strip("# \t").casefold().startswith("next steps")
        elif inside and not fence:
            step = cd.CHECK_RE.match(line)
            if step and step[1] == " " and not cd._placeholder(step[2]):
                out.append(step[2].strip())
    return out


def end_of_day(value: Any) -> float | None:
    """The end of the day a frontmatter names, on this machine's clock; None where it names none"""
    try:
        return dt.datetime.combine(dt.date.fromisoformat(str(value)[:10]) + dt.timedelta(days=1), dt.time()).timestamp() * 1000
    except (ValueError, OverflowError, OSError):
        return None


def read_task(path: Path) -> dict | None:
    """{title, parts, status, day_ms, steps} of an open STATUS.md that has parts, also an empty list of them, else None"""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    if "parts" not in text:         # spares reading the YAML of every other task
        return None
    front, body = details.split_front(text)
    if str(front.get("status") or "").strip() == "done":
        return None
    parts = dict(UNSPLIT) if front.get("parts") == [] else details.parts_of(front, details._head(text, body))
    return {"title": details._heading(body) or path.parent.name, "parts": parts, "status": str(front.get("status") or "").strip() or None,
            "day_ms": end_of_day(front.get("last_updated")), "steps": open_steps(body)} if parts else None


def written_ms(task: dict, now: float) -> float:
    """When a task was last written to: the end of the day it names, never later than its file's time or now. A pull
    writes the file's time anew, so that one alone counts only without a day"""
    return min(task["changed_ms"], now, *([task["day_ms"]] if task["day_ms"] is not None else []))


def band_of(task: dict, card: dict, held: bool, known: bool, busy: bool, asked: bool, moved_ms: float, now: float) -> str:
    """`finished`, `now` or `resting`. `known`: the inbox and the sessions answered, so nothing is taken for none;
    `busy`: somebody is at work or on the way; `asked`: a question waits for the person"""
    states = [p["state"] for p in card["parts"]]
    if (known and not (task["stream"] or card["problem"] or busy or asked or held or card["contradictions"])
            and "done" in states and set(states) <= {"done", "dropped"}):
        return "finished"
    return "now" if busy or asked or now - moved_ms < REST_MS else "resting"


def close_of(task: dict, card: dict, items: list[str] | None, busy: bool) -> dict | None:
    """What closing a project would leave behind, each a number, and `saw`, the mark of it that a click carries; None
    where it cannot be closed. `items`: the ids that still wait in the inbox, None when it did not answer"""
    if task["stream"] or busy:
        return None
    pulls = sorted({p["pr"] for p in card["parts"] if p["github"] == "open"})
    seen = [task["status"], [[p["id"], p["state"]] for p in card["parts"]], task["steps"], items, pulls]
    return {"saw": hashlib.sha256(json.dumps(seen).encode("utf-8")).hexdigest()[:16], "steps": len(task["steps"]),
            "items": None if items is None else len(items), "parts": sum(p["state"] not in ("done", "dropped") for p in card["parts"]), "pulls": len(pulls)}


def columns(parts: list[dict]) -> dict[str, int]:
    """How many steps of `needs` stand before each part, the longest way; the list has no circle (parts.problems)"""
    needs, out = {p["id"]: p.get("needs") or [] for p in parts}, {}
    while len(out) < len(needs):
        for i, before in needs.items():
            if i not in out and all(n in out for n in before):
                out[i] = 1 + max((out[n] for n in before), default=-1)
    return out


def edges(parts: list[dict]) -> list[list[str]]:
    """[from, to] for each need, without the ones another need brings along already"""
    needs = {p["id"]: p.get("needs") or [] for p in parts}
    behind: dict[str, set] = {}
    for i in sorted(needs, key=columns(parts).get):
        behind[i] = set(needs[i]).union(*(behind[n] for n in needs[i])) if needs[i] else set()
    return [[n, i] for i, before in needs.items() for n in dict.fromkeys(before) if not any(n in behind[m] for m in before)]


def at_work(session: dict) -> bool | None:
    """Whether a session does something right now; None when that is not known"""
    if session.get("status") == "busy" or (session.get("agents") or {}).get("running_count") or session.get("workflows"):
        return True
    return None if session.get("status") == "unknown" else False


def surely_idle(session: dict) -> bool:
    """Known to rest: neither in a shell command nor in a state nobody could read"""
    return session.get("status") == "idle" and at_work(session) is False


def nobody_there(own: list[dict], free: list[dict], moved_ms: float, now: float) -> bool:
    """Whether it is certain that no session works on a task. `own`: its sessions; only without one could any of `free`,
    those that belong to no task, be its coordinator. `moved_ms`: when something of the task or of one of them last moved"""
    return all(surely_idle(x) for x in own or free) and now - moved_ms >= QUIET_S * 1000


def tab_of(sessions: list[dict]) -> dict | None:
    """The tab to go to: of a session at work first"""
    tab = next((x["tab"] for x in sorted(sessions, key=lambda x: not at_work(x)) if x.get("tab")), None)
    return {k: tab.get(k) for k in ("ref", "name", "workspace", "state")} if tab else None


def pull_of(data: Any) -> dict:
    """{state, ci, read} from an answer of `briefing.py detail`, `read` its own time where it says it; nothing from an
    issue or an old kept answer that may have moved on"""
    if not isinstance(data, dict) or data.get("type") != "pr" or (data.get("stale") and data.get("state") != "merged"):
        return {}
    checks = (data.get("pr") or {}).get("checks") or {}
    word = checks.get("state")
    ci = ("failing" if checks.get("failing") or word in ("failure", "error") else "running" if checks.get("running") or word in ("pending", "expected")
          else "passed" if word == "success" else None)
    try:
        read = dt.datetime.fromisoformat(data["fetched_at"]).timestamp() * 1000
    except (KeyError, TypeError, ValueError):
        read = None
    return {"state": data.get("state") if data.get("state") in ("open", "merged", "closed") else None, "ci": ci, "read": read}


def part_of(item: dict) -> str | None:
    """The part a question names in its key (`delegate:<task>:<part>:...`)"""
    named = KEY_RE.match(str(item.get("key") or ""))
    return named[2] if named and named[1] == item.get("task") else None


def question_of(item: dict, card: dict) -> dict | None:
    """An open decision or question of a task as the page asks it; what its yes does is added by the caller"""
    if item.get("state") != "open" or not details.INBOX_ID_RE.match(str(item.get("id"))):
        return None
    return {"key": f"inbox:{item['id']}", "id": item["id"], "kind": item["kind"], "gate": item.get("gate"), "urgency": item.get("urgency"),
            "summary": str(item.get("summary") or item["id"]), "detail": str(item.get("detail") or "").strip()[:DETAIL_MAX], "task": card["slug"], "title": card["title"],
            "part": part_of(item)}


def held_of(item: dict) -> dict | None:
    """A question that exists but asks nobody now: put off until a day, or waiting for a condition"""
    if item.get("state") == "deferred":
        return {"state": "deferred", "until": str(item["deferred_until"]) if item.get("deferred_until") else None}
    return {"state": "waiting", "until": None} if item.get("state") == "waiting" else None


def answer_of(item: dict, given: dict | None, now: float) -> dict | None:
    """What a question that asks nobody any more was told, from the event that answered it (details.py _answer):
    {kind, fresh, how, text}. `approved` and `answered` (closed or dropped, for ANSWER_KEPT_S): by a person, and not
    taken up yet; `again`: by a person, and the question was filed once more since; `unsure`: a yes that names no
    person, about which nothing is said for ANSWER_KEPT_S. None: no answer, or an old one"""
    if item.get("state") in ("open", "deferred", "waiting") or not given:
        return None
    try:
        fresh = now - dt.datetime.fromisoformat(str(given["at"])).timestamp() * 1000 < ANSWER_KEPT_S * 1000
    except ValueError:
        return None
    yes = item.get("state") == "approved"
    if by_person(given):
        kind = "again" if given["again"] else "approved" if yes else "answered" if fresh else None
    else:
        kind = "unsure" if yes and fresh else None
    return {"kind": kind, "fresh": fresh, "how": given["verb"], "text": NOTE_RE.sub("", given["text"] or "").strip()[:DETAIL_MAX]} if kind else None


def saw_of(item: dict) -> str:
    """The mark of an item's whole command: a yes carries the one of the command the page showed"""
    return hashlib.sha256(json.dumps(item["action"]["argv"], default=str).encode("utf-8")).hexdigest()[:16]


def command_of(item: dict) -> str | None:
    """The command a yes to this item runs, as the item's own card shows it (details.py action_display)"""
    argv = item["action"].get("argv") if isinstance(item.get("action"), dict) else None
    text = " ".join(str(a) for a in argv) if isinstance(argv, list) else ""
    return (text if len(text) <= COMMAND_MAX else f"{text[:COMMAND_MAX]} ...") or None


def contradictions(parts: list[dict], asked: bool | None, idle: bool) -> list[dict]:
    """Where the list and another source say different things. `asked`: a question that names no part of this list
    exists (None: the inbox did not answer); `idle`: it is certain that no session works on the task"""
    def of(test: Callable[[dict], bool]) -> list[str]:
        return [p["id"] for p in parts if test(p)]
    found = {"no_question": of(lambda p: p["state"] == "decision" and not p["asks"] and not p["held"] and not (p["answer"] or p["again"] or p["unsure"])) if asked is False else [],
             "still_open": of(lambda p: p["state"] == "done" and p["github"] == "open"),
             "merged": of(lambda p: p["state"] not in ("done", "dropped") and p["github"] == "merged"),
             "closed": of(lambda p: p["state"] != "dropped" and p["github"] == "closed"),
             "nobody": of(lambda p: p["state"] in pt.WORKING and not (p["github"] == "open" and p["ci"] == "running")) if idle else []}
    red = {p["id"] for p in parts if p["ci"] == "failing" and p["github"] == "open"}
    return [{"kind": kind, "parts": ids, **({"red": [i for i in ids if i in red]} if kind == "no_question" else {})} for kind, ids in found.items() if ids] \
        + [{"kind": "asked_again", "parts": [p["id"]], "answer": p["again"]} for p in parts if p["again"]]


def card_of(task: dict, sessions: list[dict], questions: list[dict] | None, held: list[tuple[str | None, dict]], pulls: dict[str, dict], idle: bool, twin: bool = False,
            given: list[tuple[str | None, dict]] | None = None) -> dict:
    """One project. `questions`: the open ones of this task, None when the inbox did not answer; `held`: (part, held_of)
    of the others that exist; `given`: (part, answer_of) of the newest question of a part, and of
    those that name none; `twin`: a task and a stream share the slug, so whose question is missing is not known"""
    raw = task["parts"]["list"]
    by_id, place = {p["id"]: p for p in raw}, columns(raw)
    named: dict[str, list] = {i: [] for i in by_id}
    loose = []
    for x in sessions:
        for a in x["agents"]["running"]:
            word = AGENT_RE.match(a.get("description") or "")
            named.get(word[1].lower() if word else "", loose).append(a)
    asks, off, told = {q["part"] for q in questions or []}, dict(held), dict(given or [])
    asked = None if questions is None or twin else any(i not in by_id for i in (*asks, *off, *told))
    parts = []
    for p in raw:
        i, pull = p["id"], pulls.get(p.get("pr") or "") or {}
        if p["state"] == "done" and pull.get("state") == "open" and pull["read"] < task["changed_ms"]:
            pull = {}               # read before the list was last written: it may have been merged since
        github, ci = pull.get("state"), pull.get("ci")
        said = told.get(i) if p["state"] == "decision" and i not in asks and i not in off else None
        answer = said["kind"] if said and said["kind"] in ("approved", "answered") else None
        unasked = p["state"] == "decision" and asked is False and i not in asks and i not in off and not said
        hangs = github == "open" and ci == "failing" and (p["state"] in pt.WORKING or unasked)
        parts.append({**p, "needs": p.get("needs") or [], "after": [q["id"] for q in raw if i in (q.get("needs") or [])],
                      "waits_for": [n for n in p.get("needs") or [] if not pt.ground(by_id[n])], "column": place[i],
                      "github": github, "ci": ci, "shown": "stuck" if hangs else "answered" if answer else p["state"], "answer": answer,
                      "again": {k: said[k] for k in ("how", "text")} if said and said["kind"] == "again" else None, "unsure": bool(said and said["kind"] == "unsure"), "asks": i in asks, "held": None if i in asks else off.get(i),
                      "agents": named[i]})
    running = sum(x["agents"]["running_count"] for x in sessions)
    return {"key": task["key"], "slug": task["slug"], "stream": task["stream"], "title": task["title"], "problem": task["parts"]["problem"],
            "done": task["parts"]["done"], "total": task["parts"]["total"], "parts": parts, "edges": edges(raw), "agents": loose, "running": running,
            "more_agents": running - len(loose) - sum(len(v) for v in named.values()), "tab": tab_of(sessions), "at_work": any(at_work(x) for x in sessions),
            "asks": len(questions or []), "contradictions": contradictions(parts, asked, idle and not twin)}


class Delegations:
    def __init__(self, app: Any):
        self.app = app
        self.lock = threading.Lock()            # the fields below, held for moments only
        self.building = threading.Lock()        # one build at a time, so the last one saw the newest of every source
        self.files: dict[str, tuple] = {}       # path -> (mtime, size, what read_task found)
        self.items: list | None = None          # the inbox as last read; None: it did not answer
        self.reads = self.read = 0              # readings of the inbox begun, and the newest one that came in
        self.failed_ms: float | None = None     # when the inbox last did not answer
        self.moved: dict[str, float] = {}       # card key -> when a session was last seen at work on it
        self.scanned = False                    # whether the sessions of this machine were read at all
        self.pulls: dict[str, dict] = {}        # owner/repo#n -> {at, state, ci, read}
        self.asked_ms: float | None = None
        self.asking = False
        self.recognised = Recogniser(app.cfg.projects_routine)
        self.titles: dict[str, tuple] = {}      # STATUS.md without parts -> (mtime, size, title)
        self.built: dict = dict(NOTHING)
        self.told = ""
        self.begun: set[str] = set()            # tasks whose coordinator a click starts right now
        self.failed: dict[str, str] = {}        # slug -> why its coordinator did not start, until one is there
        self.looked = False                     # whether anything was built yet
        self.rev = 0

    def start_thread(self, run: Callable[[], None]) -> None:
        threading.Thread(target=run, name="bridge-cockpit-delegations", daemon=True).start()

    # ------------------------------------------------------------ the sources

    def tasks(self) -> list[dict]:
        out, seen = [], {}
        for kind in ("tasks", "streams"):
            for path in sorted((self.app.root / "work" / kind).glob("*/STATUS.md")):
                slug = path.parent.name
                try:
                    st = path.stat()
                except OSError:
                    continue
                if not details.SLUG_RE.match(slug):
                    continue
                kept = self.files.get(str(path))
                if not kept or kept[:2] != (st.st_mtime_ns, st.st_size):
                    kept = (st.st_mtime_ns, st.st_size, read_task(path))
                seen[str(path)] = kept
                if kept[2]:
                    out.append({"key": f"{kind}/{slug}", "slug": slug, "stream": kind == "streams", "changed_ms": st.st_mtime_ns / 1e6, **kept[2]})
        self.files = seen
        return out

    def task_note(self, slug: str) -> dict | None:
        """{slug, title, stream} of an open task without parts"""
        for kind in ("tasks", "streams"):
            path = self.app.root / "work" / kind / slug / "STATUS.md"
            try:
                st = path.stat()
                kept = self.titles.get(str(path))
                if not kept or kept[:2] != (st.st_mtime_ns, st.st_size):
                    kept = (st.st_mtime_ns, st.st_size, details._heading(details.split_front(path.read_text(encoding="utf-8", errors="replace"))[1]) or slug)
                    self.titles[str(path)] = kept
            except OSError:
                continue
            return {"slug": slug, "title": kept[2], "stream": kind == "streams"}
        return None

    def read_inbox(self, force: bool = False) -> None:
        """The inbox anew; one that did not answer is left alone for INBOX_GAP_S, unless the person just answered"""
        now = self.app.clock()
        with self.lock:
            if not force and self.failed_ms is not None and 0 <= now - self.failed_ms < INBOX_GAP_S * 1000:
                return
            self.reads += 1
            mine = self.reads
        rows = self.app.inbox_listing()
        with self.lock:
            if mine > self.read:            # a later reading may have come in first
                self.read, self.items, self.failed_ms = mine, rows, None if rows is not None else now

    def ask_github(self, tasks: list[dict]) -> None:
        """Start a refresh for what is due, never two at once; a merged pull request stays merged"""
        now = self.app.clock()
        # each pull request with the time an answer about it must be younger than (a part the list calls done)
        needed: dict[str, float] = {}
        for t in tasks:
            for p in t["parts"]["list"]:
                if p.get("pr") and p["state"] != "dropped":
                    needed[p["pr"]] = max(needed.get(p["pr"], 0), t["changed_ms"] if p["state"] == "done" else 0)
        with self.lock:
            kept = dict(self.pulls)
            old = {r for r, at in needed.items() if kept.get(r, {}).get("state") == "open" and kept[r]["read"] < at}
            due = [r for r in needed if r in old or (kept.get(r, {}).get("state") != "merged" and not 0 <= now - kept.get(r, {"at": -1e15})["at"] < PULL_FRESH_S * 1000)]
            due.sort(key=lambda r: (r not in old, kept.get(r, {}).get("at", 0)))
            if self.asking or not due or (self.asked_ms is not None and 0 <= now - self.asked_ms < ASK_GAP_S * 1000):
                return
            self.asking, self.asked_ms = True, now

        def run() -> None:
            silent = calls = 0
            try:
                for ref in due:
                    if calls >= ASK_MAX or silent >= GIVE_UP:
                        break
                    found = self.ask_one(ref, ref in old)
                    calls += 1
                    if ref not in old and found.get("state") == "open" and found["read"] < needed[ref] and calls < ASK_MAX:
                        found = self.ask_one(ref, True)         # briefing.py kept it from before the list was written
                        calls += 1
                    with self.lock:
                        self.pulls[ref] = {"at": self.app.clock(), **found}
                    silent = 0 if found else silent + 1
            except Exception as exc:  # noqa: BLE001 - what was not answered reads as unknown
                self.app.log_error(f"delegations: GitHub: {exc!r}")
            finally:
                with self.lock:
                    self.asking = False
                self.update(tell=True)          # also without news: the page says that GitHub is being asked
        self.start_thread(run)

    def ask_one(self, ref: str, fresh: bool = False) -> dict:
        runner, began = self.app.runner, self.app.clock()
        run = self.app.run([runner.python, runner.script("scripts/briefing.py"), "--root", str(self.app.root), "detail", ref, *(["--fresh"] if fresh else [])], ASK_TIMEOUT)
        try:
            found = pull_of(json.loads(run.out.strip().splitlines()[-1])) if run.ok else {}
        except (ValueError, IndexError):
            return {}
        return {**found, "read": found["read"] if found["read"] is not None else began} if found else {}

    # ------------------------------------------------------------ what a yes does

    def works(self, slug: str | None, *items: str | None) -> bool:
        """Whether a session or an open tab works on the task or one of these items, every way the server knows, or is on
        its way"""
        return (any(slug and x["task"] == slug for x in self.app.session_tasks().values())
                or any(m.is_live(t) and ((slug and t.get("slug") == slug) or t.get("item") in items) for t in self.app.tabs.tab_list())
                or bool({slug, *items} & (self.begun | set(self.app.collector.starting_items()))))

    def nobody(self, slug: str) -> bool:
        """Certainly no coordinator: nobody listens and nobody works on the task or on an item of it"""
        with self.lock:
            items = [i for i in self.items or [] if isinstance(i, dict) and i.get("task") == slug]
        return not inbox_listen.listening(self.app.root, slug, COORDINATOR) and not self.works(slug, *(i.get("id") for i in items))

    def start_begins(self, slug: str) -> None:
        """A coordinator starts: every page shows the card so before the start is over"""
        with self.lock:
            self.begun = self.begun | {slug}
        self.on_answer()

    def start_came(self, slug: str, failed: str | None) -> None:
        """What the start of a coordinator came to: why it failed, None when it did not"""
        with self.lock:
            self.begun = self.begun - {slug}
            self.failed.pop(slug, None)
            if failed:
                self.failed[slug] = failed[:DETAIL_MAX]

    def on_it(self, slug: str, sessions: list[dict], works: dict) -> str:
        """Who is on a project that is not split yet: `nobody`; `unaware`, only sessions a person linked to it by hand,
        which do not know of it; `splitting`, a coordinator, there or on its way"""
        if self.nobody(slug):
            return "nobody"
        by_hand = sessions and all((works.get(x.get("sid") or "") or {}).get("how") == "hand" for x in sessions)
        there = (inbox_listen.listening(self.app.root, slug, COORDINATOR) or slug in self.begun | self.app.collector.starting_items()
                 or any(m.is_live(t) and t.get("slug") == slug for t in self.app.tabs.tab_list()))
        return "unaware" if by_hand and not there else "splitting"

    def back_of(self, item: dict) -> str | None:
        """Whether the coordinator heard (`told`) or will hear (`waits`) that the answer to its question was taken back"""
        if item.get("from") != COORDINATOR:
            return None
        events = [SimpleNamespace(name=e["event"], verb=e.get("verb"), by=e.get("by"), at=e.get("at"), data=e)
                  for e in (details.inbox_facts(self.app.root, str(item.get("id"))) or {}).get("events", ())]
        return inbox_listen.taken_back(events, inbox_listen.told(self.app.root, item["task"], COORDINATOR).get(item["id"], ()), COORDINATOR)

    def yes_plan(self, item: dict) -> dict:
        """What the yes to this inbox item does right now: {do: run, command, saw}, its own action on the next pass;
        {do: start}, an agent; {do: approve, why}, only the yes, since the one who asked listens and is told (`listens`),
        a session or a tab works on the task already (`works`) or no driver could start one (`no_driver`)"""
        command = command_of(item)
        if command:
            return {"do": "run", "command": command, "saw": saw_of(item)}
        if inbox_listen.listening(self.app.root, item.get("task"), item.get("from")):
            return {"do": "approve", "why": "listens"}
        if self.works(item.get("task"), item.get("id")):
            return {"do": "approve", "why": "works"}
        return {"do": "start"} if "launch" in self.app.driver_caps() else {"do": "approve", "why": "no_driver"}

    # ------------------------------------------------------------ putting them together

    def update(self, inbox: bool = False, tasks: list[dict] | None = None, force: bool = False, tell: bool = False) -> None:
        """Build the page's data anew, with `inbox` from a new reading of it (`force`: even right after one that
        failed), and tell every page when it changed, or in any case with `tell`"""
        self.looked = True
        if inbox and (self.tasks() if tasks is None else tasks):
            self.read_inbox(force)
        with self.building:
            tasks = self.tasks()
            built = self.build(tasks)
            bare = not (tasks or built["seen"] or built["also"])
            if bare:
                built = dict(NOTHING)
            # the time something moved goes on with every line of a transcript: told by the minute
            said = json.dumps({**built, **{k: [{**x, "quiet_since_ms": (x["quiet_since_ms"] or 0) // 60_000} for x in built[k]] for k in ("cards", "seen")}},
                              sort_keys=True, default=str)
            with self.lock:
                self.built = built
                if (said == self.told and not tell) or (bare and not self.told):
                    return
                self.told = said
                self.rev += 1
        self.app.broadcast("delegations", self.state())

    def build(self, tasks: list[dict]) -> dict:
        works, now = self.app.session_tasks(), self.app.clock()
        of_slug: dict[str, list] = {}           # a task before a stream of the same name
        for t in tasks:
            of_slug.setdefault(t["slug"], []).append(t)

        def card_for(item: dict) -> dict:
            named, both = part_of(item), of_slug[item["task"]]
            return next((t for t in both if any(p["id"] == named for p in t["parts"]["list"])), both[0])
        with self.lock:
            pulls, items = dict(self.pulls), self.items
        questions: list[dict] = []
        asks: dict[str, list] = {t["key"]: [] for t in tasks}
        held: dict[str, list] = {t["key"]: [] for t in tasks}
        given: dict[str, list] = {t["key"]: [] for t in tasks}
        answers: list[dict] = []                # of a coordinator's questions, each with whether it was told
        newest: dict[tuple, tuple] = {}         # (card, part) -> when its newest question was filed and answered, answer_of
        for i in sorted((i for i in items or [] if isinstance(i, dict) and i.get("kind") in ASKS and i.get("task") in of_slug),
                        key=lambda i: (i.get("urgency") != "now", str(i.get("created") or ""))):
            card, off = card_for(i), held_of(i)
            q = question_of(i, card)
            if not q and not off and i.get("from") == COORDINATOR:
                event = (details.inbox_facts(self.app.root, str(i.get("id"))) or {}).get("answer")
                if (answer_of(i, event, now) or {}).get("kind") in ("approved", "answered"):
                    answers.append({"id": i["id"], "card": card["key"], "told": event["event"] in inbox_listen.told(self.app.root, i["task"], COORDINATOR).get(i["id"], ())})
            if q:
                # a yes only where the question is one, and never for what is the person's alone to do
                questions.append({**q, "card": card["key"], "mine": i.get("from") == COORDINATOR, "back": self.back_of(i), "yes": self.yes_plan(i) if q["kind"] == "decision" and q["gate"] != "only-you" else None})
                asks[card["key"]].append(q)
            elif off:
                held[card["key"]].append((part_of(i), off))
            elif any(p["state"] == "decision" and part_of(i) in (None, p["id"]) for p in card["parts"]["list"]):
                event = (details.inbox_facts(self.app.root, str(i.get("id"))) or {}).get("answer")
                told, at = answer_of(i, event, now), (str(i.get("created") or ""), (event or {}).get("at") or "")
                if part_of(i) is None:
                    if told and told["fresh"]:
                        given[card["key"]].append((None, told))
                elif at >= newest.get((card["key"], part_of(i)), (("", ""),))[0]:
                    newest[card["key"], part_of(i)] = (at, told)        # an older question never speaks for a newer one
        for (key, named), (_, told) in newest.items():
            if told:
                given[key].append((named, told))
        own: dict[str, list] = {t["key"]: [] for t in tasks}
        apart, free = [], []                    # the sessions without a card, the control tab left out
        for x in self.app.sessions.state():
            slug = (works.get(x.get("sid") or "") or {}).get("task")
            if slug in of_slug:
                own[of_slug[slug][0]["key"]].append(x)
            elif not (x.get("tab") or {}).get("is_control"):        # the control tab works on no project of its own
                apart.append((x, slug))
                if not slug:
                    free.append(x)
        free_moved = max((self.app.sessions.moved_ms(x["sid"]) for x in free), default=0)
        cards = []
        waiting: dict[str, list] = {}           # slug -> the inbox items that would stay behind when it closes
        for i in items or []:
            if isinstance(i, dict) and i.get("task") in of_slug and i.get("state") in ("open", "deferred", "waiting"):
                waiting.setdefault(i["task"], []).append(str(i.get("id")))
        with self.lock:
            coming = self.begun | set(self.app.collector.starting_items())
        for t in tasks:
            key, mine = t["key"], own[t["key"]]
            if any(at_work(x) for x in mine):
                self.moved[key] = now
            moved = max(t["changed_ms"], self.moved.get(key, 0), *(self.app.sessions.moved_ms(x["sid"]) for x in mine), 0 if mine else free_moved)
            cards.append(card_of(t, mine, None if items is None else asks[key], held[key], pulls,
                                 self.scanned and nobody_there(mine, free, moved, now), len(of_slug[t["slug"]]) > 1, given[key]))
            one, busy = cards[-1], cards[-1]["at_work"] or t["slug"] in coming
            # an inbox that did not answer may hold the question of a part that waits for the person
            asked = bool(one["asks"]) or (items is None and any(p["state"] == "decision" for p in one["parts"]))
            quiet = min(now, max(written_ms(t, now), self.moved.get(key, 0), *(self.app.sessions.moved_ms(x["sid"]) for x in mine), 0))
            one.update({"status": t["status"], "next": t["parts"]["can_start"], "quiet_since_ms": None if busy else int(quiet),
                        "band": band_of(t, one, bool(held[key]), items is not None and self.scanned, busy, asked, quiet, now),
                        "close": close_of(t, one, None if items is None else sorted(waiting.get(t["slug"], [])), busy)})

        can = bool(cards) and "launch" in self.app.driver_caps()
        for card in cards:
            # a coordinator to start: somebody has to hear of an answer, given or to come, and nobody is there
            asks_one = any(q["card"] == card["key"] and q["mine"] for q in questions) or any(a["card"] == card["key"] and not a["told"] for a in answers)
            whole = not card["parts"] and not card["problem"]
            card["unsplit"] = self.on_it(card["slug"], own[card["key"]], works) if whole else None
            idle = card["band"] == "resting" and bool(card["next"])      # it rests, and something in it could go on
            card["start"] = can and (asks_one or whole or idle) and self.nobody(card["slug"])
            with self.lock:
                card["failed"] = self.failed.get(card["slug"]) if card["start"] else None

        def rank(card: dict) -> int:
            waits = card["asks"] or (items is None and any(p["state"] == "decision" for p in card["parts"]))
            return 0 if waits else 1 if card["contradictions"] or card["problem"] else 2 if card["at_work"] else 3
        cards.sort(key=rank)
        seen, also = self.without_project(apart, now)
        return {"cards": cards, "questions": questions, "answers": answers, "seen": seen, "also": also,
                "running": sum(c["running"] for c in cards) + sum(x["agents"]["running_count"] for x, _ in apart), "inbox": items is not None}

    def without_project(self, sessions: list[tuple[dict, str | None]], now: float) -> tuple[list[dict], list[dict]]:
        """(seen, also): the work recognised in these (session, slug of a task without parts), and what else is at
        work right now, below the rule, a routine, or hidden by the person"""
        hidden, seen, also = self.app.store.work_hidden(), [], []
        for x, slug in sessions:
            sid, busy, tab = x.get("sid") or "", bool(at_work(x)), tab_of([x])
            known = self.recognised.of(sid) or {}
            quiet = min(now, self.app.sessions.moved_ms(sid) or x.get("since_ms") or 0)
            row = {"id": x["id"], "sid": x.get("sid"), "name": x["name"], "workspace": tab["workspace"] if tab else None, "tab": tab}
            if known.get("big") and sid not in hidden:
                if busy or now - quiet <= SEEN_GONE_MS:
                    count, listed = x["agents"]["running_count"], x["agents"]["running"]
                    seen.append({**row, "project": x["project"], "agents": listed, "running": count, "more_agents": count - len(listed),
                                 "active_min": known["active_ms"] // 60_000, "started_ms": x.get("started_ms"), "quiet_since_ms": None if busy else int(quiet),
                                 "band": "now" if busy or now - quiet < SEEN_NOW_MS else "resting",
                                 "task": self.task_note(slug) if slug else None, "goal": known["goal"]})
            elif busy:
                also.append(row)
        seen.sort(key=lambda s: (s["band"] != "now", s["started_ms"] or 0))
        return seen, also

    def recognise(self) -> None:
        """Read on in the transcripts of the sessions that have no card; the scan names only this Bridge's own"""
        works, slugs, live = self.app.session_tasks(), {t["slug"] for t in self.tasks()}, self.app.sessions.state()
        self.recognised.read([x for x in live if x.get("sid") and x.get("cwd") and not (x.get("tab") or {}).get("is_control")
                              and (works.get(x["sid"]) or {}).get("task") not in slugs], {x.get("sid") for x in live}, self.app.sessions.base)

    def closing(self, slug: str) -> tuple[str, dict] | None:
        """(title, close_of) of a project as every source has it right now, None where it cannot be closed"""
        self.app.inbox_cache = (0.0, None)
        self.update(inbox=True, force=True)
        with self.lock:
            card = next((c for c in self.built["cards"] if c["slug"] == slug and not c["stream"]), None)
        return (card["title"], card["close"]) if card and card["close"] else None

    # ------------------------------------------------------------ when something may have changed

    def on_sessions(self) -> None:
        """After each scan of the sessions, on the thread of the tab poll: the inbox is never read on it"""
        self.scanned = True
        try:
            self.recognise()
        except Exception as exc:  # noqa: BLE001 - the cards stand without it
            self.app.log_error(f"delegations: transcripts: {exc!r}")
        tasks = self.tasks()
        self.update(tasks=tasks)
        now = self.app.clock()
        if tasks and self.items is None and not (self.failed_ms is not None and 0 <= now - self.failed_ms < INBOX_GAP_S * 1000):
            self.on_model()
        if tasks and self.app.hub.shows(PAGE):
            self.ask_github(tasks)

    def on_model(self) -> None:
        """After the model changed: an item was filed or answered, a STATUS.md written"""
        self.start_thread(self.changed)

    def on_answer(self) -> None:
        """After an answer went in: the other pages hear of it now, not when what follows it (an agent's start) is over"""
        self.start_thread(lambda: self.changed(True))

    def changed(self, force: bool = False) -> None:
        try:
            if self.tasks() or self.told:
                self.app.inbox_cache = (0.0, None)
                self.update(inbox=True, force=force)
        except Exception as exc:  # noqa: BLE001 - this page is an extra, never a reason for the collector to stop
            self.app.log_error(f"delegations: {exc!r}")

    # ------------------------------------------------------------ what the pages get

    def state(self) -> dict:
        if not self.looked:             # the first page after a start: a link to this page needs its tab at once
            self.update()
        with self.lock:
            built = self.built
            waiting = len(built["questions"]) if built.get("inbox", True) else sum(p["state"] == "decision" for c in built["cards"] for p in c["parts"])
            return {"on": bool(built["cards"] or built["seen"]), "waiting": waiting, "rev": self.rev}

    def view(self, fresh: bool = False) -> dict:
        """GET /api/delegations; `fresh`: the page just answered something, so the inbox is read past its short cache"""
        if fresh:
            self.app.inbox_cache = (0.0, None)
        tasks = self.tasks()
        self.ask_github(tasks)
        self.update(inbox=True, tasks=tasks, force=fresh)
        with self.lock:
            built = {k: v for k, v in self.built.items() if k != "inbox"}
            return {**built, "rev": self.rev, "sources": {"sessions": self.scanned, "inbox": self.items is not None or not tasks, "asking": self.asking}}
