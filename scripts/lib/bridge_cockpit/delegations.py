# SPDX-License-Identifier: MIT
"""The page "Projects": every open task or stream with `parts:` as one card (GET /api/delegations).

The list says what each part delivers and needs (lib/parts.py), the sessions scan who works, the inbox what waits for
the person, GitHub what is merged and what its CI says. This module puts the four side by side and names where they
contradict each other; the page only draws it. It reads and never writes: an answer goes through the inbox verbs.

- **An agent stands on a part** only when its description begins with the part's id and a colon (skills/delegate).
  Every other agent stands on the card.
- **A contradiction** is a kind and the ids it is about, the words are the page's (text-delegations.js). A source that
  did not answer contradicts nothing: `scanned`, `inbox` and a pull request's state are then unknown.
- **GitHub** is asked through `briefing.py detail`, which keeps an answer for ten minutes, on a thread of its own: at
  most ASK_MAX pull requests a time, never two times within ASK_GAP_S, the ones not looked at for longest first.
- Every page holds `state()` (is there a tab, its count, a number that moves with each change) and reads the rest.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Callable

from .. import parts as pt
from . import details

PAGE = "@delegations"
ASK_MAX = 12                # pull requests per refresh
ASK_GAP_S = 60              # between two refreshes
PULL_FRESH_S = 600          # as long as briefing.py keeps an answer
GIVE_UP = 3                 # calls in a row without an answer end a refresh
ASK_TIMEOUT = 40
DETAIL_MAX = 600
OFF = {"on": False, "waiting": 0, "rev": 0}
ASKS = ("decision", "question")
AGENT_RE = re.compile(r"\s*([a-z0-9][a-z0-9-]*):", re.I)
KEY_RE = re.compile(r"delegate:([^:]+):([^:]+)(?::|\Z)")


def read_task(path: Path) -> dict | None:
    """{title, parts} of an open STATUS.md that has parts, else None"""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    if "parts" not in text:         # spares reading the YAML of every other task
        return None
    front, body = details.split_front(text)
    if str(front.get("status") or "").strip() == "done":
        return None
    parts = details.parts_of(front, details._head(text, body))
    return {"title": details._heading(body) or path.parent.name, "parts": parts} if parts else None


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


def tab_of(sessions: list[dict]) -> dict | None:
    """The tab to go to: of a session at work first"""
    tab = next((x["tab"] for x in sorted(sessions, key=lambda x: not at_work(x)) if x.get("tab")), None)
    return {k: tab.get(k) for k in ("ref", "name", "workspace", "state")} if tab else None


def pull_of(data: Any) -> dict:
    """{state, ci} from an answer of `briefing.py detail`; nothing from an issue or an old kept answer that may have moved on"""
    if not isinstance(data, dict) or data.get("type") != "pr" or (data.get("stale") and data.get("state") != "merged"):
        return {}
    checks = (data.get("pr") or {}).get("checks") or {}
    word = checks.get("state")
    ci = ("failing" if checks.get("failing") or word in ("failure", "error") else "running" if checks.get("running") or word in ("pending", "expected")
          else "passed" if word == "success" else None)
    return {"state": data.get("state") if data.get("state") in ("open", "merged", "closed") else None, "ci": ci}


def question_of(item: dict, titles: dict[str, str]) -> dict | None:
    """An open decision or question of one of these tasks as the page asks it"""
    slug = item.get("task")
    if item.get("state") != "open" or item.get("kind") not in ASKS or slug not in titles or not details.INBOX_ID_RE.match(str(item.get("id"))):
        return None
    named = KEY_RE.match(str(item.get("key") or ""))
    return {"key": f"inbox:{item['id']}", "id": item["id"], "kind": item["kind"], "gate": item.get("gate"), "urgency": item.get("urgency"),
            "summary": str(item.get("summary") or item["id"]), "detail": str(item.get("detail") or "").strip()[:DETAIL_MAX], "task": slug, "title": titles[slug],
            "part": named[2] if named and named[1] == slug else None}


def answered_parts(items: list[dict]) -> set[tuple[str, str]]:
    """(task, part) of every question that named its part and is open no more"""
    named = (KEY_RE.match(str(i.get("key") or "")) for i in items if i.get("kind") in ASKS and i.get("state") in ("approved", "done", "dropped"))
    return {(m[1], m[2]) for m in named if m}


def contradictions(parts: list[dict], asked: bool | None, idle: bool, answered: set[str] = frozenset()) -> list[dict]:
    """Where the list and another source say different things. `asked`: a question that names no part of this list is
    open (None: the inbox did not answer); `idle`: the sessions were read and none of the task is at work;
    `answered`: the parts whose question the person settled already"""
    def of(test: Callable[[dict], bool]) -> list[str]:
        return [p["id"] for p in parts if test(p)]
    found = {"no_question": of(lambda p: p["state"] == "decision" and not p["asks"]) if asked is False else [],
             "still_open": of(lambda p: p["state"] == "done" and p["github"] == "open"),
             "merged": of(lambda p: p["state"] not in ("done", "dropped") and p["github"] == "merged"),
             "closed": of(lambda p: p["state"] != "dropped" and p["github"] == "closed"),
             "nobody": of(lambda p: p["state"] in pt.WORKING and not (p["github"] == "open" and p["ci"] == "running")) if idle else []}
    red = {p["id"] for p in parts if p["ci"] == "failing" and p["github"] == "open"}
    return [{"kind": kind, "parts": ids, **({"red": [i for i in ids if i in red], "answered": [i for i in ids if i in answered]} if kind == "no_question" else {})} for kind, ids in found.items() if ids]


def card_of(task: dict, sessions: list[dict], questions: list[dict] | None, pulls: dict[str, dict], scanned: bool, answered: set[str] = frozenset()) -> dict:
    """One project. `questions`: the open ones of this task, None when the inbox did not answer"""
    raw = task["parts"]["list"]
    by_id, place = {p["id"]: p for p in raw}, columns(raw)
    named: dict[str, list] = {i: [] for i in by_id}
    loose = []
    for x in sessions:
        for a in x["agents"]["running"]:
            word = AGENT_RE.match(a.get("description") or "")
            named.get(word[1].lower() if word else "", loose).append(a)
    asks = {q["part"] for q in questions or []}
    parts = []
    for p in raw:
        i, pull = p["id"], pulls.get(p.get("pr") or "") or {}
        github, ci = pull.get("state"), pull.get("ci")
        hangs = github == "open" and ci == "failing" and (p["state"] in pt.WORKING or (p["state"] == "decision" and i not in asks))
        parts.append({**p, "needs": p.get("needs") or [], "after": [q["id"] for q in raw if i in (q.get("needs") or [])],
                      "waits_for": [n for n in p.get("needs") or [] if not pt.ground(by_id[n])], "column": place[i],
                      "github": github, "ci": ci, "shown": "stuck" if hangs else p["state"], "asks": i in asks, "agents": named[i]})
    running = sum(x["agents"]["running_count"] for x in sessions)
    states = [at_work(x) for x in sessions]
    return {"slug": task["slug"], "stream": task["stream"], "title": task["title"], "problem": task["parts"]["problem"],
            "done": task["parts"]["done"], "total": task["parts"]["total"], "parts": parts, "edges": edges(raw), "agents": loose, "running": running,
            "more_agents": running - len(loose) - sum(len(v) for v in named.values()), "tab": tab_of(sessions), "at_work": True in states,
            "asks": len(questions or []),
            "contradictions": contradictions(parts, None if questions is None else any(i not in by_id for i in asks),
                                             scanned and all(s is False for s in states), answered)}


class Delegations:
    def __init__(self, app: Any):
        self.app = app
        self.lock = threading.Lock()            # the fields below, held for moments only
        self.files: dict[str, tuple] = {}       # path -> (mtime, size, what read_task found)
        self.items: list | None = None          # the inbox as last read; None: it did not answer
        self.scanned = False                    # whether the sessions of this machine were read at all
        self.pulls: dict[str, dict] = {}        # owner/repo#n -> {at, state, ci}
        self.asked_ms: float | None = None
        self.asking = False
        self.built: dict = {"cards": [], "questions": [], "loose": [], "running": 0}
        self.told = ""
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
                    out.append({"slug": slug, "stream": kind == "streams", **kept[2]})
        self.files = seen
        return out

    def ask_github(self, tasks: list[dict]) -> None:
        """Start a refresh for what is due, never two at once; a merged pull request stays merged"""
        now = self.app.clock()
        with self.lock:
            refs = dict.fromkeys(p["pr"] for t in tasks for p in t["parts"]["list"] if p.get("pr") and p["state"] != "dropped")
            due = [r for r in refs if self.pulls.get(r, {}).get("state") != "merged" and not 0 <= now - self.pulls.get(r, {"at": -1e15})["at"] < PULL_FRESH_S * 1000]
            due = sorted(due, key=lambda r: self.pulls.get(r, {}).get("at", 0))[:ASK_MAX]
            if self.asking or not due or (self.asked_ms is not None and 0 <= now - self.asked_ms < ASK_GAP_S * 1000):
                return
            self.asking, self.asked_ms = True, now

        def run() -> None:
            silent = 0
            try:
                for ref in due:
                    found = self.ask_one(ref)
                    with self.lock:
                        self.pulls[ref] = {"at": self.app.clock(), **found}
                    silent = 0 if found else silent + 1
                    if silent >= GIVE_UP:
                        break
            except Exception as exc:  # noqa: BLE001 - what was not answered reads as unknown
                self.app.log_error(f"delegations: GitHub: {exc!r}")
            finally:
                with self.lock:
                    self.asking = False
                self.update()
        self.start_thread(run)

    def ask_one(self, ref: str) -> dict:
        runner = self.app.runner
        run = self.app.run([runner.python, runner.script("scripts/briefing.py"), "--root", str(self.app.root), "detail", ref], ASK_TIMEOUT)
        try:
            return pull_of(json.loads(run.out.strip().splitlines()[-1])) if run.ok else {}
        except (ValueError, IndexError):
            return {}

    # ------------------------------------------------------------ putting them together

    def update(self, inbox: bool = False, tasks: list[dict] | None = None) -> None:
        """Build the page's data anew, with `inbox` from a new reading of it, and tell every page when it changed"""
        self.looked = True
        tasks = self.tasks() if tasks is None else tasks
        built = {"cards": [], "questions": [], "loose": [], "running": 0}
        if tasks:
            if inbox:
                self.items = self.app.inbox_listing()
            built = self.build(tasks)
        said = json.dumps(built, sort_keys=True, default=str)
        with self.lock:
            self.built = built
            if said == self.told or (not tasks and not self.told):
                return
            self.told = said
            self.rev += 1
        self.app.broadcast("delegations", self.state())

    def build(self, tasks: list[dict]) -> dict:
        titles, works = {t["slug"]: t["title"] for t in tasks}, self.app.session_tasks()
        questions = None
        if self.items is not None:
            rows = sorted((i for i in self.items if isinstance(i, dict)), key=lambda i: (i.get("urgency") != "now", str(i.get("created") or "")))
            questions = [q for q in (question_of(i, titles) for i in rows) if q]
        of: dict[str, list] = {slug: [] for slug in titles}
        loose = []
        for x in self.app.sessions.state():
            slug = (works.get(x.get("sid") or "") or {}).get("task")
            if slug in of:
                of[slug].append(x)
            elif not slug and x["agents"]["running_count"]:
                loose.append({"id": x["id"], "name": x["name"], "project": x["project"], "tab": tab_of([x]), "running": x["agents"]["running_count"],
                              "agents": x["agents"]["running"], "more_agents": x["agents"]["running_count"] - len(x["agents"]["running"])})
        with self.lock:
            pulls = dict(self.pulls)
        settled = answered_parts([i for i in self.items or [] if isinstance(i, dict)])
        cards = [card_of(t, of[t["slug"]], None if questions is None else [q for q in questions if q["task"] == t["slug"]], pulls, self.scanned,
                         {part for slug, part in settled if slug == t["slug"]}) for t in tasks]

        def rank(card: dict) -> int:
            asks = card["asks"] or (questions is None and any(p["state"] == "decision" for p in card["parts"]))
            return 0 if asks else 1 if card["contradictions"] or card["problem"] else 2 if card["at_work"] else 3
        cards.sort(key=rank)
        return {"cards": cards, "questions": questions or [], "loose": loose, "running": sum(c["running"] for c in (*cards, *loose)),
                "inbox": questions is not None}

    # ------------------------------------------------------------ when something may have changed

    def on_sessions(self) -> None:
        """After each scan of the sessions; the inbox is not read again for it"""
        self.scanned = True
        tasks = self.tasks()
        self.update(inbox=bool(tasks) and self.items is None, tasks=tasks)
        if tasks and self.app.hub.shows(PAGE):
            self.ask_github(tasks)

    def on_model(self) -> None:
        """After the model changed: an item was filed or answered, a STATUS.md written"""
        self.start_thread(self.changed)

    def changed(self) -> None:
        try:
            if self.tasks() or self.told:
                self.app.inbox_cache = (0.0, None)
                self.update(inbox=True)
        except Exception as exc:  # noqa: BLE001 - this page is an extra, never a reason for the collector to stop
            self.app.log_error(f"delegations: {exc!r}")

    # ------------------------------------------------------------ what the pages get

    def state(self) -> dict:
        if not self.looked:             # the first page after a start: a link to this page needs its tab at once
            self.update()
        with self.lock:
            built = self.built
            waiting = len(built["questions"]) if built.get("inbox", True) else sum(p["state"] == "decision" for c in built["cards"] for p in c["parts"])
            return {"on": bool(built["cards"]), "waiting": waiting, "rev": self.rev}

    def view(self, fresh: bool = False) -> dict:
        """GET /api/delegations; `fresh`: the page just answered something, so the inbox is read past its short cache"""
        if fresh:
            self.app.inbox_cache = (0.0, None)
        tasks = self.tasks()
        self.ask_github(tasks)
        self.update(inbox=True, tasks=tasks)
        with self.lock:
            built = {k: v for k, v in self.built.items() if k != "inbox"}
            return {**built, "rev": self.rev, "sources": {"sessions": self.scanned, "inbox": self.items is not None, "asking": self.asking}}
