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
- **Work without a project** (`seen`, `also`, and `ended` of the last days) is recognised from the transcripts
  (recognise.py). `beyond` counts what this page does not show.
- **What a pull request says** (`pull_of`), in plain words on the card: a conflict with its target, and of its CI not
  started, cancelled, red, running or green, as lib/pull_ci.py reads it for task.py too (`required_unknown`: green, but
  the required checks could not be read). `behind`: the commits of the target branch it lacks, where that is known.
- **Checked, CI running** (`ci_wait`): a part in `decision` that is checked waits for the CI of its open pull request,
  not for the person, as long as that runs. Derived, never a state of its own (lib/parts.py).
- **The coordinator ended** (`gone`): nobody is there for a project with something open, and a session linked to it,
  or a listener of its coordinator, is gone. Only where no live session of this Bridge tied to no task is at work or in a
  state nobody could read: any such one could be the coordinator, not tied yet, and the card names them (`unseen`) with
  no start. A start this page made counts as on its way for START_GRACE_S, or until a session ties. Its card offers Resume, the same start as "Start the coordinator", and only on
  a click. **It stands still** (`still`): no part, pull request or session of it moved for `cockpit.projects.still_minutes`
  while nothing waits for the person; one sentence says what it waits for, where that is known.
- **The signal in the terminal** (terminal_signal.py) is told every build: the cards and the workspaces of each
  card's tabs (`spaces`), the control tab never among them.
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
from . import sessions as ss
from .history import STATUS_WORD_RE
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
NOW_MS = 30 * 60_000         # what moved within this stands with what runs now
GONE_MS = 12 * 3600_000      # recognised work quiet for longer has ended
ENDED_MS = 3 * 24 * 3600_000 # and is offered for this long
ENDED_MAX = 20
CLOSE_LIST_MAX = 10          # the steps and the inbox items a close names, the rest as a number
CLOSE_TEXT_MAX = 200
LOOK_GAP_MS = 60_000         # between two looks for ended sessions, only while a page asks
START_GRACE_S = 300         # a start this page made counts as on its way for this long, or until a session ties
QUIET_S = 900               # nothing of a task moved for this long before "nobody is at work" is said
DETAIL_MAX = 600
COMMAND_MAX = 2000
OFF = {"on": False, "waiting": 0, "rev": 0}
NOTHING = {"cards": [], "questions": [], "answers": [], "seen": [], "also": [], "ended": [], "running": 0}
UNSPLIT = {"list": [], **pt.overview([]), "problem": None}      # `parts: []` (task.py new --goal)
ASKS = ("decision", "question")
WAITS = (*ASKS, "draft")        # what of the inbox waits for the person
STATUS_RE = re.compile(r"^status:\s*[\"']?([a-z_-]+)", re.M)
AGENT_RE = re.compile(r"\s*([a-z0-9][a-z0-9-]*):", re.I)
# what the cockpit writes before the words of a person who ends an item (actions_work.py v_settle)
NOTE_RE = re.compile("^(?:" + "|".join(re.escape(t[k]) for t in TABLES.values() for k in ("done_note", "drop_note")) + r")(?::\s*|\Z)")
SID_RE = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
COORDINATOR = "claude/delegate"     # who files a coordinator's questions (skills/delegate)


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
    """The last moment of the day a frontmatter names, on this machine's clock; None where it names none"""
    try:
        return dt.datetime.combine(dt.date.fromisoformat(str(value)[:10]) + dt.timedelta(days=1), dt.time()).timestamp() * 1000 - 1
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
    if str(front.get("status") or "").strip() == "done" and front.get("parts") == []:
        return None                 # over, and nobody ever split it: no project to show
    parts = dict(UNSPLIT) if front.get("parts") == [] else details.parts_of(front, details._head(text, body))
    return {"title": details._heading(body) or path.parent.name, "parts": parts, "status": str(front.get("status") or "").strip() or None,
            "day_ms": end_of_day(front.get("last_updated")), "steps": open_steps(body), "next_said": said_next(front.get("next"))} if parts else None


def said_next(value: Any) -> str | None:
    """The next step a task names itself (`next: {what}` or `next: "..."`), one line"""
    what = value.get("what") if isinstance(value, dict) else value
    return " ".join(what.split())[:300] or None if isinstance(what, str) else None


def status_of(path: Path) -> str | None:
    """The status of a STATUS.md without reading its YAML"""
    try:
        found = STATUS_RE.search(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None
    return found[1] if found else None


def over_by_status(task: dict) -> bool:
    """A task whose status says done and in which no part is open"""
    return task["status"] == "done" and all(p["state"] in ("done", "dropped") for p in task["parts"]["list"])


def written_ms(task: dict, now: float) -> float:
    """When a task was last written to: the end of the day it names, never later than its file's time or now. A pull
    writes the file's time anew, so that one alone counts only without a day"""
    return min(task["changed_ms"], now, *([task["day_ms"]] if task["day_ms"] is not None else []))


def band_of(task: dict, card: dict, held: bool, known: bool, busy: bool, asked: bool, moved_ms: float, now: float) -> str:
    """`finished`, `now` or `resting`. `known`: the inbox and the sessions answered, so nothing is taken for none;
    `busy`: somebody is at work or on the way, or it is not certain that nobody is; `asked`: a question waits for the person, in the inbox or in a tab.
    A task whose status says done is finished when no part of it is open; with an open part it is not, and its card
    says so (`status_open`)"""
    states = [p["state"] for p in card["parts"]]
    if task["status"] == "done" and not task["stream"] and not card["problem"] and set(states) <= {"done", "dropped"}:
        return "finished"           # its status says so and nothing in it is open; with an open part it stays (status_open)
    if (known and not (task["stream"] or card["problem"] or busy or asked or held or card["contradictions"])
            and "done" in states and set(states) <= {"done", "dropped"}):
        return "finished"
    return "now" if busy or asked or now - moved_ms < NOW_MS else "resting"


def close_of(task: dict, card: dict, items: list[tuple[str, str]] | None, busy: bool, perhaps: list[dict]) -> dict | None:
    """What closing a project would leave behind, and `saw`, the mark of all of it (also of what is not listed) that a
    click carries; None where it cannot be closed: a stream, somebody there (`busy`), or a status nobody could read, which
    an undo could not give back. `items`: (id, summary) of what still waits in the inbox, None when it did not answer.
    `unread`: the list of parts does not hold, so what is open in it is not known. `perhaps`: the sessions that only looked at
    the task; where something in it is still open one of them may be at it, so they are named and the mark covers them"""
    if task["stream"] or busy or not STATUS_WORD_RE.match(task["status"] or ""):
        return None
    over = card["parts"] and all(p["state"] in ("done", "dropped") for p in card["parts"])
    near = [] if over else sorted(({"id": x["id"], "name": x["name"]} for x in perhaps), key=lambda x: x["id"])
    pulls = sorted({p["pr"] for p in card["parts"] if p["github"] == "open"})
    seen = [task["status"], [[p["id"], p["state"]] for p in card["parts"]], task["steps"], items and [i for i, _ in items], pulls, card["problem"], task["next_said"], [x["id"] for x in near]]
    return {"saw": hashlib.sha256(json.dumps(seen).encode("utf-8")).hexdigest()[:16], 
            "steps": [s[:CLOSE_TEXT_MAX] for s in task["steps"][:CLOSE_LIST_MAX]], "steps_more": max(0, len(task["steps"]) - CLOSE_LIST_MAX),
            "items": None if items is None else [{"id": i, "summary": s[:CLOSE_TEXT_MAX]} for i, s in items[:CLOSE_LIST_MAX]],
            "items_more": max(0, len(items or []) - CLOSE_LIST_MAX),
            "parts": [p["id"] for p in card["parts"] if p["state"] not in ("done", "dropped")], "pulls": pulls,
            "unread": bool(card["problem"]), "next": task["next_said"], "there": near}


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


CI_WORDS = ("failing", "running", "not_started", "cancelled", "passed")


def ci_of(checks: Any) -> tuple[str | None, bool | None]:
    """(ci, required_known) as briefing.py detail read them with lib/pull_ci.py, the meaning task.py uses too; (None,
    None) for an answer kept from before that has no such word: it is asked again within ten minutes"""
    word = checks.get("ci") if isinstance(checks, dict) else None
    return (word, bool(checks.get("required_known"))) if word in CI_WORDS else (None, None)


def pull_of(data: Any) -> dict:
    """{state, ci, read, conflict, behind, moved} from an answer of `briefing.py detail`, `read` its own time where it
    says it, `moved` when GitHub last saw it change; nothing from an issue or an old kept answer that may have moved on"""
    if not isinstance(data, dict) or data.get("type") != "pr" or (data.get("stale") and data.get("state") != "merged"):
        return {}
    pr = data.get("pr") if isinstance(data.get("pr"), dict) else {}
    behind = pr.get("behind")

    def ms(key: str) -> float | None:
        try:
            return dt.datetime.fromisoformat(str(data[key]).replace("Z", "+00:00")).timestamp() * 1000
        except (KeyError, TypeError, ValueError):
            return None
    mergeable = pr.get("mergeable")
    ci, required = ci_of(pr.get("checks"))
    return {"state": data.get("state") if data.get("state") in ("open", "merged", "closed") else None, "ci": ci, "required_known": required, "read": ms("fetched_at"),
            "conflict": True if mergeable == "conflicting" else False if mergeable == "mergeable" else None,
            "behind": behind if isinstance(behind, int) and not isinstance(behind, bool) and behind >= 0 else None, "moved": ms("updated")}


def ci_wait(part: dict) -> bool:
    """A checked part in `decision` whose open pull request's CI still runs: it waits for that, not for the person"""
    return pt.ci_wait(part, part.get("ci") if part.get("github") == "open" else None)


def waits_you(part: dict) -> bool:
    """A part the list says waits for the person, and that does not only wait for its CI"""
    return part["state"] == "decision" and part.get("shown") != "ci_wait"


def part_of(item: dict) -> str | None:
    """The part a question names in its key (`delegate:<task>:<part>:...`), read as task.py parts reads it"""
    return pt.question_part(item)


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


def anyway_of(candidates: list[dict] | None) -> str | None:
    """The mark of the sessions a "Start anyway" was confirmed beside; another set by now is no confirmation"""
    if not candidates:
        return None
    return hashlib.sha256(json.dumps(sorted(str(x.get("sid") or x.get("id")) for x in candidates)).encode("utf-8")).hexdigest()[:16]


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
    found = {"no_question": of(lambda p: waits_you(p) and not p["asks"] and not p["held"] and not (p["answer"] or p["again"] or p["unsure"])) if asked is False else [],
             "still_open": of(lambda p: p["state"] == "done" and p["github"] == "open"),
             "merged": of(lambda p: p["state"] not in ("done", "dropped") and p["github"] == "merged"),
             "closed": of(lambda p: p["state"] != "dropped" and p["github"] == "closed"),
             "nobody": of(lambda p: p["state"] in pt.WORKING and not (p["github"] == "open" and p["ci"] == "running")) if idle else []}
    red = {p["id"] for p in parts if p["ci"] == "failing" and p["github"] == "open"}
    return [{"kind": kind, "parts": ids, **({"red": [i for i in ids if i in red]} if kind == "no_question" else {})} for kind, ids in found.items() if ids] \
        + [{"kind": "asked_again", "parts": [p["id"]], "answer": p["again"]} for p in parts if p["again"]]


def lines_of(raw: list[dict], parts: list[dict], questions: list[dict] | None, sessions: list[dict], slots: dict | None = None,
             silent: set | None = None) -> dict:
    """The open parts one line each, made by the function task.py parts uses (lib/parts.py open_lines), with what only
    this page knows: who works on each (the agents named for it; for a part at work that no agent names, the sessions of
    the project that are at work; not known while a session's state cannot be read), the text of its first question
    (lib/parts.py ask_order), the decisions known to have none (`silent`), and an answer not taken up yet, which waits
    for nobody"""
    ci = {p["pr"]: p["ci"] for p in parts if p.get("pr") and p["github"] == "open" and p["ci"]}
    asks: dict[str, str] = {}
    for q in questions or []:
        if q["part"] and q["part"] not in asks:
            asks[q["part"]] = " ".join(q["summary"].split())
    unknown = any(at_work(x) is None for x in sessions)
    at = [{"kind": "session", "name": (x.get("tab") or {}).get("name") or x.get("name") or "session"} for x in sessions if at_work(x)]
    named = {p["id"]: [{"kind": "agent", "name": a.get("description") or a.get("type") or "agent"} for a in p["agents"]] for p in parts}
    who = {i: named[i] or (None if unknown else at if by["state"] in pt.WORKING else []) for i, by in ((p["id"], p) for p in parts)}
    out = pt.open_lines(raw, ci, asks, who, slots, silent if silent is not None else set())
    shown = {p["id"]: p for p in parts}
    for x in out["open"]:
        if shown[x["id"]]["shown"] == "answered":
            x.update(word="answered", waits={"on": None})
    return out


_SLOT: dict = {}


def read_slots() -> list[dict]:
    """The build and merge slots as scripts/slot.py read_slots reads them, read-only; none where that fails"""
    try:
        if "slot" not in _SLOT:
            import importlib.util
            spec = importlib.util.spec_from_file_location("bridge_cockpit_slot", Path(__file__).resolve().parents[2] / "slot.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _SLOT["slot"] = mod
        return _SLOT["slot"].read_slots()
    except Exception:       # noqa: BLE001  (a slot that cannot be read is no wait, never a page that fails)
        return []


def card_of(task: dict, sessions: list[dict], questions: list[dict] | None, held: list[tuple[str | None, dict]], pulls: dict[str, dict], idle: bool, twin: bool = False,
            given: list[tuple[str | None, dict]] | None = None, slots: dict | None = None) -> dict:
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
    parts, silent = [], set()
    for p in raw:
        i, pull = p["id"], pulls.get(p.get("pr") or "") or {}
        if p["state"] == "done" and pull.get("state") == "open" and pull["read"] < task["changed_ms"]:
            pull = {}               # read before the list was last written: it may have been merged since
        github, ci = pull.get("state"), pull.get("ci")
        word = None
        said = told.get(i) if p["state"] == "decision" and i not in asks and i not in off else None
        answer = said["kind"] if said and said["kind"] in ("approved", "answered") else None
        unasked = p["state"] == "decision" and asked is False and i not in asks and i not in off and not said
        word = pt.word_of(p, ci if github == "open" else None, i in asks, unasked)       # the same word as its line
        if unasked:
            silent.add(i)
        parts.append({**p, "needs": p.get("needs") or [], "after": [q["id"] for q in raw if i in (q.get("needs") or [])],
                      "waits_for": [n for n in p.get("needs") or [] if not pt.ground(by_id[n])], "column": place[i],
                      "github": github, "ci": ci, "conflict": pull.get("conflict") if github == "open" else None, "behind": pull.get("behind") if github == "open" else None,
                      "required_unknown": github == "open" and ci == "passed" and pull.get("required_known") is False,
                      "shown": "stuck" if word == "stuck" else "answered" if answer else word, "answer": answer,
                      "again": {k: said[k] for k in ("how", "text")} if said and said["kind"] == "again" else None, "unsure": bool(said and said["kind"] == "unsure"), "asks": i in asks, "held": None if i in asks else off.get(i),
                      "agents": named[i]})
    running = sum(x["agents"]["running_count"] for x in sessions)
    return {"lines": lines_of(raw, parts, questions, sessions, slots, silent), "status_open": [p["id"] for p in raw if p["state"] not in ("done", "dropped")] if task["status"] == "done" else [],
            "key": task["key"], "slug": task["slug"], "stream": task["stream"], "title": task["title"], "problem": task["parts"]["problem"],
            "done": task["parts"]["done"], "total": task["parts"]["total"], "parts": parts, "edges": edges(raw), "agents": loose, "running": running,
            "more_agents": running - len(loose) - sum(len(v) for v in named.values()), "tab": tab_of(sessions), "at_work": any(at_work(x) for x in sessions),
            "asks": len(questions or []), "contradictions": contradictions(parts, asked, idle and not twin)}


def still_waits(card: dict, task: dict) -> dict | None:
    """What a project that stands still waits for, where that is known: {kind, parts} or {kind: note, text}"""
    pulls = [p for p in card["parts"] if p["github"] == "open"]
    for kind, test in (("conflict", lambda p: p["conflict"]), ("red", lambda p: p["ci"] == "failing"), ("ci", lambda p: p["ci"] == "running"),
                       ("no_ci", lambda p: p["ci"] in ("not_started", "cancelled"))):
        if ids := [p["id"] for p in pulls if test(p)]:
            return {"kind": kind, "parts": ids}
    if card["next"]:
        return {"kind": "start", "parts": list(card["next"])}
    return {"kind": "note", "text": task["next_said"]} if task["next_said"] else None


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
        self.plain: dict[str, str | None] = {}  # path of an open task without parts -> its status
        self.tied: dict[str, str] = {}          # live session -> the card it stood on last
        self.closed: dict[str, float] = {}       # slug of a task that is not open -> when it closed
        self.before = Recogniser(app.cfg.projects_routine)      # of the sessions that ended
        self.past: dict[str, dict] = {}         # sid -> {moved, cwd} of those
        self.look_ms: float | None = None
        self.reading = False                    # a live session is not read to its end yet
        self.unread = 0                         # live sessions whose transcript nobody may read
        self.looked_back = not app.cfg.projects_recognise       # whether that was done once
        self.looking = False
        self.built: dict = dict(NOTHING)
        self.told = ""
        self.begun: set[str] = set()            # tasks whose coordinator a click starts right now
        self.failed: dict[str, str] = {}        # slug -> why its coordinator did not start, until one is there
        self.looked = False                     # whether anything was built yet
        self.spaces: dict[str, list] = {}       # card key -> the workspaces of its tabs, as the last build found them
        self.started: dict[str, float] = {}     # slug -> when a start of its coordinator from here answered "started"
        self.parts_seen: dict[str, tuple] = {}  # card key -> (what its parts say, since when they say it)
        self.bare_moved: dict[str, float] = {}  # card key -> when a tab of it that no session is known in was last at work
        self.last_seen: dict[str, float] = {}   # linked session -> when it was last seen alive, kept for once it has ended
        self.last_pid: dict[str, tuple] = {}    # linked session -> (pid, process start) when last seen: a /clear keeps both
        self.rev = 0

    def start_thread(self, run: Callable[[], None]) -> None:
        threading.Thread(target=run, name="bridge-cockpit-delegations", daemon=True).start()

    # ------------------------------------------------------------ the sources

    def tasks(self) -> list[dict]:
        out, seen, plain = [], {}, {}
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
                    task = read_task(path)
                    kept = (st.st_mtime_ns, st.st_size, task, None if task else status_of(path))
                seen[str(path)] = kept
                if not kept[2] and kept[3] != "done":
                    plain[str(path)] = kept[3]
                if kept[2]:
                    out.append({"key": f"{kind}/{slug}", "slug": slug, "stream": kind == "streams", "changed_ms": st.st_mtime_ns / 1e6, **kept[2]})
        self.files, self.plain = seen, plain
        return out

    def ties(self) -> dict:
        """The tasks of each live session as this page takes them, {sid: {task, how, weak, since_ms, others}}.

        `task` is the one it stands on: its link, by hand or by its tab; else the open one its transcript ties it to
        strongly (recognise.py strong), the last such, until another takes its place; else the one it was seen on or
        named last, which is `weak`, a note. A transcript not read to its end yet leaves what was seen as it is. `others`
        are the open tasks it was ever strongly tied to besides, and the one it named last: like a weak tie, for whoever
        starts an agent has to be certain. A pair the person refused ("Not this task") is none of all this"""
        ties, refused, slugs = self.app.session_tasks(), self.app.store.session_refused(), self.app.open_slugs()
        out = {}
        for x in self.app.sessions.state():
            sid, no = x.get("sid") or "", refused.get(x.get("sid") or "") or {}
            tie, read = ties.get(sid), self.app.cfg.projects_recognise
            strong = [s for s in self.recognised.strong(sid) if s in slugs and s not in no] if read else []
            last = [s for s in self.recognised.at_task(sid) if s in slugs and s not in no][:1] if read else []
            if tie and tie.get("how") != "seen":
                weak = False
            elif strong and (not tie or self.recognised.through(sid)):
                tie, weak = {"how": "seen", "since_ms": None, **(tie or {}), "task": strong[0]}, False
            elif tie:
                weak = read and self.recognised.through(sid)
            elif last:
                tie, weak = {"task": last[0], "how": "seen", "since_ms": None}, True
            else:
                continue
            out[sid] = {**tie, "weak": weak, "others": [s for s in dict.fromkeys([*strong, *last]) if s != tie["task"]]}
        return out

    def tied_to(self, sid: str, slug: str | None) -> str | None:
        """`slug` where this page ties a session to it in any way; without one the task it stands on"""
        tie = self.ties().get(sid)
        return None if not tie else tie["task"] if slug is None else slug if slug in (tie["task"], *tie["others"]) else None

    def closed_ms(self, slug: str) -> float | None:
        """When a task that is not open any more was closed: the end of the day it names, never later than its file's time"""
        if slug not in self.closed:
            times = []
            for path in (self.app.root / "work" / "done").glob(f"*/{slug}/STATUS.md"):
                try:
                    day = end_of_day(details.split_front(path.read_text(encoding="utf-8", errors="replace"))[0].get("closed"))
                    times.append(min(path.stat().st_mtime * 1000, float("inf") if day is None else day))
                except OSError:
                    continue
            if not times:               # it may be closed on another machine and come with a pull
                return None
            self.closed[slug] = max(times)
        return self.closed[slug]

    def asks_in(self, session: dict) -> bool:
        return self.tab_asks(session.get("tab") or {})

    def tab_asks(self, tab: dict) -> bool:
        """Whether a tab needs the person: a dialog, or a question it wrote; an idle prompt asks nothing"""
        if tab.get("state") == "needs-you":
            return True
        ask = self.app.tabs.asks_now().get(tab.get("ref")) if tab.get("state") == "waiting" else None
        return bool(ask) and bool(ask.get("yes_no") or ask.get("asks") or ask.get("options")) and not (self.app.tabs.find(tab["ref"]) or {}).get("idle")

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
                        self.pulls[ref] = {"at": self.app.clock(), **found, "changed": self.changed_at(self.pulls.get(ref), found)}
                    silent = 0 if found else silent + 1
            except Exception as exc:  # noqa: BLE001 - what was not answered reads as unknown
                self.app.log_error(f"delegations: GitHub: {exc!r}")
            finally:
                with self.lock:
                    self.asking = False
                self.update(tell=True)          # also without news: the page says that GitHub is being asked
        self.start_thread(run)

    def changed_at(self, old: dict | None, found: dict) -> float | None:
        """When a pull request was last seen to change: what GitHub says of it, or the moment its state, its CI, a
        conflict or how far it is behind came out otherwise than before"""
        if not found:
            return (old or {}).get("changed")
        keys = ("state", "ci", "conflict", "behind")
        seen = self.app.clock() if old and any(old.get(k) != found.get(k) for k in keys) and old.get("state") is not None else None
        return max([x for x in (seen, (old or {}).get("changed"), found.get("moved")) if x is not None], default=None)

    def ask_one(self, ref: str, fresh: bool = False) -> dict:
        runner, began = self.app.runner, self.app.clock()
        run = self.app.run([runner.python, runner.script("scripts/briefing.py"), "--root", str(self.app.root), "detail", ref, *(["--fresh"] if fresh else [])], ASK_TIMEOUT)
        try:
            found = pull_of(json.loads(run.out.strip().splitlines()[-1])) if run.ok else {}
        except (ValueError, IndexError):
            return {}
        return {**found, "read": found["read"] if found["read"] is not None else began} if found else {}

    # ------------------------------------------------------------ what a yes does

    def works(self, slug: str | None, *items: str | None, ties: dict | None = None) -> bool:
        """Whether a session or an open tab works on the task or one of these items, every way the server knows, or is on
        its way. A session that only looked at the task counts too: whoever starts an agent has to be certain.
        `ties`: as a build read them once for all its cards; a click reads them anew"""
        return (any(slug and slug in (x["task"], *x["others"]) for x in (self.ties() if ties is None else ties).values())
                or any(m.is_live(t) and ((slug and t.get("slug") == slug) or t.get("item") in items) for t in self.app.tabs.tab_list())
                or bool({slug, *items} & (self.begun | self.in_grace() | set(self.app.collector.starting_items()))))

    def in_grace(self) -> set[str]:
        """The tasks whose coordinator this page started within START_GRACE_S and no session tied to yet"""
        now = self.app.clock()
        with self.lock:
            return {s for s, at in self.started.items() if 0 <= now - at < START_GRACE_S * 1000}

    def candidates(self, slug: str, ties: dict | None = None, gone: dict | None = None) -> list[dict]:
        """The live sessions of this Bridge that could be the coordinator of `slug` nobody tied yet. Only for a project
        whose coordinator was seen and is gone (`gone`, gone_of; looked up when not given), and only sessions that
        started after it was last seen: tied to no task (or only weakly), at work or in a state nobody could read; never
        the control tab, a run of a program, or one the person said is not this task. {id, sid, name, tab}"""
        ties = self.ties() if ties is None else ties
        sessions = self.app.sessions.state()
        gone = self.gone_of(slug, {x.get("sid") for x in sessions}) if gone is None else gone
        if not gone:
            return []
        refused = self.app.store.session_refused()
        out = []
        for x in sessions:
            tie = ties.get(x.get("sid") or "")
            if (tie and not tie["weak"]) or (x.get("tab") or {}).get("is_control") or (self.recognised.of(x.get("sid") or "") or {}).get("headless") \
                    or slug in (refused.get(x.get("sid") or "") or {}):
                continue
            # its own start (its first transcript entry) where known; where it cannot be told it may be the coordinator
            began = x.get("began_ms")
            if (not isinstance(began, (int, float)) or began > gone["since_ms"]) and not surely_idle(x):
                out.append({"id": x["id"], "sid": x.get("sid"), "name": x["name"], "tab": tab_of([x])})
        return out

    def unheld(self, slug: str, ties: dict | None = None) -> bool:
        """Nobody listens and nobody works on the task or on an item of it, as far as the ties go, and no live session
        runs in the process of its coordinator last seen"""
        with self.lock:
            items = [i for i in self.items or [] if isinstance(i, dict) and i.get("task") == slug]
        return self.scanned and not self.reading and not inbox_listen.listening(self.app.root, slug, COORDINATOR) \
            and not self.works(slug, *(i.get("id") for i in items), ties=ties) and not self.same_process(slug)

    def same_process(self, slug: str) -> list[dict]:
        """The live sessions in the process of a coordinator of `slug` that has ended: after a /clear the same process
        goes on under a new session id, and it is that coordinator, never one that ended. The same process is the same
        pid AND the same process start: a pid the system gave to a later process is a new one"""
        links = self.app.store.session_links()
        sessions = self.app.sessions.state()
        live = {x.get("sid") for x in sessions}
        procs = {self.last_pid[sid] for sid, link in links.items() if link.get("task") == slug and sid not in live and sid in self.last_pid}
        return [x for x in sessions if (x.get("pid"), x.get("started_ms")) in procs] if procs else []

    def nobody(self, slug: str, ties: dict | None = None) -> bool:
        """Certainly no coordinator: unheld, and no session tied to nothing is at work that could be it"""
        return self.unheld(slug, ties) and not self.candidates(slug, ties)

    def is_control(self, tab: dict | None, started_for: str | None) -> bool:
        """Whether a tab steers the others, so no card sends words there: the control tab, and with the relay off, where
        none is singled out (tabs.py pick_control), every tab of the control workspace that was not started for a task"""
        name = self.app.cfg.control
        return bool(tab) and (bool(tab.get("is_control")) or tab.get("ref") == self.app.tabs.control_ref()
                              or (not started_for and bool(name) and tab.get("workspace") == name))

    def tabs_of(self, slug: str, items: set) -> list[dict]:
        """The live tabs of a task or of an item of it, with or without a session in them, never the control tab"""
        return [t for t in self.app.tabs.tab_list() if m.is_live(t) and not self.is_control(t, t.get("slug") or t.get("item")) and (t.get("slug") == slug or t.get("item") in items)]

    def there(self, slug: str, sessions: list[tuple[dict, bool]], tabs: list[dict], coming: bool) -> dict:
        """Who is on a task, as far as anybody can tell: {maybe, who}. `maybe`: it is not certain that nobody works or
        waits there; a session that only looked at the task, or stands on another one by now (weak), does not count for that,
        only for a start. `sessions`: every one with a tie to it, as (session, weak); a tab counts as resting only at its
        prompt with nothing asked, a session only when it is surely idle. `who`: those the card itself does not show and
        that stand in the way, each {id, sid, name, tab}"""
        rests = lambda x: surely_idle(x) and not self.asks_in(x)       # noqa: E731
        hears = inbox_listen.listening(self.app.root, slug, COORDINATOR)
        beside = [x for x, weak in sessions if weak or self.is_control(x.get("tab"), x.get("tab_slug")) or not (x.get("tab") or at_work(x))]
        shown = len(sessions) > len(beside) or tabs or coming or hears
        return {"maybe": bool(coming or hears or any(not rests(x) for x, weak in sessions if not weak) or any(t.get("state") != "waiting" or self.tab_asks(t) for t in tabs)),
                "who": [{"id": x["id"], "sid": x.get("sid"), "name": x["name"], "tab": tab_of([x])} for x in beside if not shown or not rests(x)]}

    def start_begins(self, slug: str) -> None:
        """A coordinator starts: every page shows the card so before the start is over"""
        with self.lock:
            self.begun = self.begun | {slug}
        self.on_answer()

    def start_came(self, slug: str, failed: str | None) -> None:
        """What the start of a coordinator came to: why it failed, None when it did not. One that started counts as on
        its way for START_GRACE_S, since its tab and its session show only a while later"""
        with self.lock:
            self.begun = self.begun - {slug}
            self.failed.pop(slug, None)
            if failed:
                self.failed[slug] = failed[:DETAIL_MAX]
                self.started.pop(slug, None)
            else:
                self.started[slug] = self.app.clock()

    def on_it(self, slug: str, sessions: list[dict], works: dict) -> str:
        """Who is on a project that is not split yet: `nobody`; `maybe`, only a session that looked at it; `unaware`, only sessions a person linked to it by hand,
        which do not know of it; `splitting`, a coordinator, there or on its way"""
        if self.nobody(slug, works):
            return "nobody"
        by_hand = sessions and all((works.get(x.get("sid") or "") or {}).get("how") == "hand" for x in sessions)
        there = (inbox_listen.listening(self.app.root, slug, COORDINATOR) or slug in self.begun | self.app.collector.starting_items()
                 or any(m.is_live(t) and t.get("slug") == slug for t in self.app.tabs.tab_list()))
        return "unaware" if by_hand and not there else "splitting" if sessions or there else "maybe"

    def back_of(self, item: dict) -> str | None:
        """Whether the coordinator heard (`told`) or will hear (`waits`) that the answer to its question was taken back"""
        if item.get("from") != COORDINATOR:
            return None
        events = [SimpleNamespace(name=e["event"], verb=e.get("verb"), by=e.get("by"), at=e.get("at"), data=e)
                  for e in (details.inbox_facts(self.app.root, str(item.get("id"))) or {}).get("events", ())]
        return inbox_listen.taken_back(events, inbox_listen.told(self.app.root, item["task"], COORDINATOR).get(item["id"], ()), COORDINATOR)

    def yes_plan(self, item: dict, ties: dict | None = None) -> dict:
        """What the yes to this inbox item does right now: {do: run, command, saw}, its own action on the next pass;
        {do: start}, an agent; {do: approve, why}, only the yes, since the one who asked listens and is told (`listens`),
        a session or a tab works on the task already (`works`) or no driver could start one (`no_driver`)"""
        command = command_of(item)
        if command:
            return {"do": "run", "command": command, "saw": saw_of(item)}
        if inbox_listen.listening(self.app.root, item.get("task"), item.get("from")):
            return {"do": "approve", "why": "listens"}
        if self.works(item.get("task"), item.get("id"), ties=ties) or self.reading or not self.scanned:
            return {"do": "approve", "why": "works"}
        return {"do": "start"} if "launch" in self.app.driver_caps() else {"do": "approve", "why": "no_driver"}

    # ------------------------------------------------------------ putting them together

    def update(self, inbox: bool = False, tasks: list[dict] | None = None, force: bool = False, tell: bool = False) -> None:
        """Build the page's data anew, with `inbox` from a new reading of it (`force`: even right after one that
        failed), and tell every page when it changed, or in any case with `tell`"""
        self.looked = True
        if inbox:
            self.read_inbox(force)
        with self.building:
            tasks = self.tasks()
            built = self.build(tasks)
            bare = not (tasks or built["seen"] or built["also"] or built["ended"])
            if bare:
                built = {**NOTHING, "beyond": built["beyond"], "inbox": built["inbox"]}
            self.signal(built)
            # the time something moved goes on with every line of a transcript: told by the minute
            said = json.dumps({**built, **{k: [{**x, "quiet_since_ms": (x["quiet_since_ms"] or 0) // 60_000} for x in built[k]] for k in ("cards", "seen")}},
                              sort_keys=True, default=str)
            with self.lock:
                self.built = built
                if not tell and (said == self.told or (bare and not self.told)):
                    return
                self.told = said
                self.rev += 1
        self.app.broadcast("delegations", self.state())

    def build(self, tasks: list[dict]) -> dict:
        works, now = self.ties(), self.app.clock()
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
                        key=pt.ask_order):
            card, off = card_for(i), held_of(i)
            if over_by_status(card):            # its status says it is over and nothing is open: a question left behind (`beyond`)
                continue
            q = question_of(i, card)
            if not q and not off and i.get("from") == COORDINATOR:
                event = (details.inbox_facts(self.app.root, str(i.get("id"))) or {}).get("answer")
                if (answer_of(i, event, now) or {}).get("kind") in ("approved", "answered"):
                    answers.append({"id": i["id"], "card": card["key"], "told": event["event"] in inbox_listen.told(self.app.root, i["task"], COORDINATOR).get(i["id"], ())})
            if q:
                # a yes only where the question is one, and never for what is the person's alone to do
                questions.append({**q, "card": card["key"], "mine": i.get("from") == COORDINATOR, "back": self.back_of(i), "yes": self.yes_plan(i, works) if q["kind"] == "decision" and q["gate"] != "only-you" else None})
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
        apart, free = [], []                    # the sessions without a card, without the control tab and runs of a program
        for x in self.app.sessions.state():
            tie = works.get(x.get("sid") or "") or {}
            slug = tie.get("task")
            if slug in of_slug and not tie["weak"]:
                own[of_slug[slug][0]["key"]].append(x)
            elif not (x.get("tab") or {}).get("is_control"):        # the control tab works on no project of its own
                if not (self.recognised.of(x.get("sid") or "") or {}).get("headless"):
                    apart.append((x, slug))
                if not slug or tie["weak"]:
                    free.append(x)
        free_moved = max((self.app.sessions.moved_ms(x["sid"]) for x in free), default=0)
        live = {x.get("sid") for x in self.app.sessions.state()}
        self.last_seen = {**{sid: at for sid, at in self.last_seen.items() if sid in self.app.store.session_links()}, **{sid: now for sid in live if sid}}
        links = self.app.store.session_links()
        self.last_pid = {**{sid: pid for sid, pid in self.last_pid.items() if sid in links},
                         **{x["sid"]: (x["pid"], x.get("started_ms")) for x in self.app.sessions.state() if x.get("sid") in links and isinstance(x.get("pid"), int)}}
        self.tied = {**{sid: s for sid, s in self.tied.items() if sid in live}, **{x["sid"]: key.split("/", 1)[1] for key, v in own.items() for x in v}}
        cards = []
        rest: dict[str, list] = {}              # card -> its tabs at their prompt while certainly nobody works
        spaces: dict[str, list] = {}            # card -> the workspaces its tabs stand in (terminal_signal.py)
        waiting: dict[str, list] = {}           # slug -> the inbox items that would stay behind when it closes
        for i in items or []:
            if isinstance(i, dict) and i.get("task") in of_slug and i.get("state") in ("open", "deferred", "waiting"):
                waiting.setdefault(i["task"], []).append((str(i.get("id")), " ".join(str(i.get("summary") or i.get("id")).split())))
        with self.lock:      # a session tied to a task ends the grace of its start
            self.started = {s: at for s, at in self.started.items() if not (s in of_slug and own[of_slug[s][0]["key"]])}
        coming = self.begun | self.in_grace() | set(self.app.collector.starting_items())
        slots = read_slots() if any(p.get("repo") for t in tasks for p in t["parts"]["list"]) else []
        for t in tasks:
            key, mine = t["key"], own[t["key"]]
            tied = [(x, tie["weak"] or tie["task"] != t["slug"]) for x in self.app.sessions.state() for tie in (works.get(x.get("sid") or ""),)
                    if tie and t["slug"] in (tie["task"], *tie["others"])]
            tabs = self.tabs_of(t["slug"], {i.get("id") for i in items or [] if isinstance(i, dict) and i.get("task") == t["slug"]})
            near = self.there(t["slug"], tied, tabs, t["slug"] in coming)
            # the tabs none of its sessions is known in: another agent's (Codex), or one whose session belongs elsewhere
            bare = [x for x in tabs if x["ref"] not in {(y.get("tab") or {}).get("ref") for y in mine}]
            works_here = any(at_work(x) for x in mine) or any(x.get("state") == "working" for x in bare)
            if works_here:
                self.moved[key] = now
            if any(x.get("state") == "working" for x in bare):      # whose transcript nobody reads here
                self.bare_moved[key] = now
            moved = max(t["changed_ms"], self.moved.get(key, 0), *(self.app.sessions.moved_ms(x["sid"]) for x in mine), 0 if mine else free_moved)
            cards.append(card_of(t, mine, None if items is None else asks[key], held[key], pulls,
                                 self.scanned and not near["maybe"] and all(surely_idle(x) for x, _ in tied) and nobody_there(mine, free, moved, now), len(of_slug[t["slug"]]) > 1, given[key],
                                 pt.slot_lines(t["slug"], t["parts"]["list"], slots)))
            one, busy = cards[-1], works_here or t["slug"] in coming
            # an inbox that did not answer may hold the question of a part that waits for the person
            places = [x["tab"] for x in mine if x.get("tab") and not self.is_control(x["tab"], x.get("tab_slug"))] + bare
            tab_asks = any(self.tab_asks(x) for x in places)
            # the tab to go to: the one that asks, then one at work, then the first
            at = {x["tab"]["ref"] for x in mine if x.get("tab") and at_work(x)} | {x["ref"] for x in bare if x.get("state") == "working"}
            place = min(places, key=lambda x: (not self.tab_asks(x), x["ref"] not in at), default=None)
            spaces[key] = sorted({x["ws_ref"] for x in places if isinstance(x.get("ws_ref"), str) and x["ws_ref"]})
            asked = bool(one["asks"]) or tab_asks or (items is None and any(waits_you(p) for p in one["parts"]))
            quiet = min(now, max(written_ms(t, now), self.moved.get(key, 0), *(self.app.sessions.moved_ms(x["sid"]) for x in mine), 0))
            maybe = near["maybe"] or not self.scanned
            one.update({"at_work": works_here, "tab": tab_of([{"tab": place}]) if place else None, "there": near["who"], "status": t["status"],
                        # the one reason against a close that nothing else on the card shows
                        "no_close": "status" if not t["stream"] and not STATUS_WORD_RE.match(t["status"] or "") else None, "next_said": t["next_said"], "tab_asks": tab_asks, "starting": t["slug"] in coming, "next": t["parts"]["can_start"], "quiet_since_ms": None if busy else int(quiet),
                        "band": band_of(t, one, bool(held[key]), items is not None and self.scanned, busy or maybe, asked, quiet, now),
                        "close": close_of(t, one, None if items is None else sorted(waiting.get(t["slug"], [])), busy or maybe or tab_asks or self.reading, [x for x, weak in tied if weak])})
            # nothing of it moved for long, and nothing waits for the person or for a day the person set
            moved_last = self.activity_of(t, one, mine, pulls, now)
            # a part that waits for the person, with or without a question in the inbox, is waiting, not standing still
            one["waits_you"] = [p["id"] for p in one["parts"] if waits_you(p)]
            # a task in review with nothing left to build waits for the person's acceptance, not standing still
            one["accept"] = (t["status"] == "review" and not t["stream"] and not one["problem"] and bool(one["parts"])
                             and all(p["state"] in ("done", "dropped") for p in one["parts"]))
            # a session counted as its coordinator (the same process after a /clear) that works moves the project
            calm = not (one["accept"] or asked or one["waits_you"] or held[key] or any(not surely_idle(x) for x in self.same_process(t["slug"])) or one["band"] == "finished" or t["slug"] in coming or t["status"] == "backlog")
            one["still"] = {"since_ms": int(moved_last), "waits": still_waits(one, t)} if calm and now - moved_last >= self.app.cfg.projects_still_min * 60_000 else None
            if one["band"] == "finished":           # nothing is started there, so a session that only looked is no news
                one["there"] = [x for x in one["there"] if x["id"] not in {y["id"] for y, weak in tied if weak}]
            rest[key] = [x for x in places if x.get("state") == "waiting"] if not (busy or maybe) else []

        can = bool(cards) and "launch" in self.app.driver_caps()
        self.parts_seen = {k: v for k, v in self.parts_seen.items() if k in {c["key"] for c in cards}}
        self.bare_moved = {k: v for k, v in self.bare_moved.items() if k in {c["key"] for c in cards}}
        for card in cards:
            # a coordinator to start: somebody has to hear of an answer, given or to come, and nobody is there
            asks_one = any(q["card"] == card["key"] and q["mine"] for q in questions) or any(a["card"] == card["key"] and not a["told"] for a in answers)
            whole = not card["parts"] and not card["problem"]
            card["unsplit"] = self.on_it(card["slug"], own[card["key"]], works) if whole else None
            idle = card["band"] == "resting" and bool(card["next"])      # it rests, and something in it could go on
            held_by_none = self.unheld(card["slug"], works)
            # its coordinator was there and ended, with something still open: Resume, on a click only. Where a session
            # tied to nothing works that started after it was last seen, it may be the coordinator: not seen, and a
            # start beside it only as "Start anyway", confirmed with their names
            left = not card["parts"] or any(p["state"] not in ("done", "dropped") for p in card["parts"])
            ended = self.gone_of(card["slug"], live) if held_by_none and left and card["band"] != "finished" else None
            maybe_it = self.candidates(card["slug"], works, ended) if ended else []
            empty = held_by_none and not maybe_it
            alone = can and empty
            card["gone"] = ended if empty else None
            card["unseen"] = maybe_it or None
            card["anyway"] = anyway_of(maybe_it) if maybe_it and can else None
            if card["gone"] or card["unseen"]:
                card["still"] = None                # that it ended, or who may be it, says more
            card["start"] = alone and (asks_one or whole or idle or bool(card["gone"]))
            card["go_on"] = None
            if card["band"] != "finished" and alone:
                card["go_on"] = {"how": "start"}
            elif card["band"] != "finished" and rest[card["key"]]:
                card["go_on"], card["tab"] = {"how": "tab"}, tab_of([{"tab": rest[card["key"]][0]}])      # the tab a message goes to
            with self.lock:
                card["failed"] = self.failed.get(card["slug"]) if alone else None

        def rank(card: dict) -> int:
            waits = card["asks"] or card["tab_asks"] or (items is None and any(waits_you(p) for p in card["parts"]))
            return 0 if waits else 1 if card["contradictions"] or card["problem"] else 2 if card["at_work"] else 3
        cards.sort(key=rank)
        seen, also = self.without_project(apart, now)
        beyond = {"tasks": len(self.plain), "tasks_doing": sum(s == "doing" for s in self.plain.values()),
                  "inbox": None if items is None else sum(isinstance(i, dict) and i.get("state") == "open" and i.get("kind") in WAITS
                                                          and i.get("id") not in {q["id"] for q in questions} for i in items),
                  "closed": None if items is None else sum(self.left_behind(i) for i in items)}
        self.spaces = spaces
        return {"cards": cards, "questions": questions, "answers": answers, "seen": seen, "also": also,
                "ended": self.ended(apart, set(of_slug), live, now), "beyond": beyond,
                "running": sum(c["running"] for c in cards) + sum(x["agents"]["running_count"] for x, _ in apart), "inbox": items is not None}

    def activity_of(self, task: dict, card: dict, sessions: list[dict], pulls: dict, now: float) -> float:
        """When something of a project last moved: a part's state, a pull request of it, one of its sessions, a tab of it
        nobody reads. What its parts say is compared with the last build; the first build takes the time it was written"""
        key = task["key"]
        said = json.dumps([[p["id"], p["state"], p.get("pr"), bool(p.get("checked"))] for p in task["parts"]["list"]])
        kept = self.parts_seen.get(key)
        since = kept[1] if kept and kept[0] == said else now if kept else written_ms(task, now)
        self.parts_seen[key] = (said, since)
        pr = [(pulls.get(p["pr"]) or {}).get("changed") or 0 for p in task["parts"]["list"] if p.get("pr")]
        # a session at work whose transcript is not known to move (none found yet) is not taken for still
        return min(now, max(since, *pr, self.bare_moved.get(key, 0), *(self.app.sessions.moved_ms(x["sid"]) or (now if at_work(x) else 0) for x in sessions), 0))

    def gone_of(self, slug: str, live: set) -> dict | None:
        """{since_ms, name} of the coordinator of a task that was there and is not any more: the newest session linked to
        the task that has ended, or a listener of its coordinator whose process is gone. None where none was ever seen"""
        found = [((self.past.get(sid) or {}).get("moved") or self.last_seen.get(sid) or link.get("at_ms") or 0, link.get("name") or sid[:8])
                 for sid, link in self.app.store.session_links().items() if link.get("task") == slug and sid not in live]
        claim = inbox_listen.path_of(self.app.root, slug, COORDINATOR, "json")
        try:
            if claim.is_file() and not inbox_listen.listening(self.app.root, slug, COORDINATOR):
                found.append((claim.stat().st_mtime * 1000, None))
        except OSError:
            pass
        if not found:
            return None
        at, name = max(found, key=lambda x: x[0])
        return {"since_ms": int(at), "name": name}

    def signal(self, built: dict) -> None:
        """Each project's progress and status on the workspaces of its tabs (terminal_signal.py); never in the way. Not
        before the sessions were scanned and the inbox was read once: a first guess would only flicker in the terminal"""
        if not self.scanned or (self.items is None and self.read == 0):
            return
        try:
            # a project whose status says done has ended for the terminal, also where the page still names an open part of it
            self.app.terminal_signal.show([c for c in built["cards"] if c.get("status") != "done"], self.spaces, built.get("inbox", True))
        except Exception as exc:  # noqa: BLE001 - the signal is an extra
            self.app.log_error(f"delegations: signal: {exc!r}")

    def left_behind(self, item: Any) -> bool:
        """Whether an open question of a coordinator belongs to a project that is closed by now"""
        if not isinstance(item, dict) or item.get("state") != "open" or item.get("kind") not in ASKS or item.get("from") != COORDINATOR:
            return False
        slug = item.get("task")
        if not isinstance(slug, str) or not details.SLUG_RE.match(slug):
            return False
        here = [kept for path, kept in self.files.items() if Path(path).parent.name == slug]
        return all(over_by_status(kept[2]) if kept[2] else kept[3] == "done" for kept in here) if here else self.closed_ms(slug) is not None

    def without_project(self, sessions: list[tuple[dict, str | None]], now: float) -> tuple[list[dict], list[dict]]:
        """(seen, also): the work recognised in these (session, slug of a task without parts), and what else is at
        work right now, below the rule, a routine, or hidden by the person"""
        hidden, seen, also = self.app.store.work_hidden(), [], []
        for x, slug in sessions:
            sid, busy, tab = x.get("sid") or "", bool(at_work(x)), tab_of([x])
            known, asks = self.recognised.of(sid, self.since(sid)) or {}, self.asks_in(x)
            quiet = min(now, self.app.sessions.moved_ms(sid) or x.get("since_ms") or 0)
            row = {"id": x["id"], "sid": x.get("sid"), "name": x["name"], "workspace": tab["workspace"] if tab else None, "tab": tab}
            if known.get("big") and sid not in hidden:
                if busy or asks or now - quiet <= GONE_MS:
                    count, listed = x["agents"]["running_count"], x["agents"]["running"]
                    seen.append({**row, "project": x["project"], "agents": listed, "running": count, "more_agents": count - len(listed),
                                 "active_min": known["active_ms"] // 60_000, "started_ms": x.get("started_ms"), "quiet_since_ms": None if busy else int(quiet),
                                 "band": "now" if busy or asks or now - quiet < NOW_MS else "resting", "tab_asks": asks,
                                 "task": self.task_note(slug) if slug else None, "goal": known["goal"]})
            elif busy:
                also.append(row)
        seen.sort(key=lambda s: (s["band"] != "now", s["started_ms"] or 0))
        return seen, also

    def since(self, sid: str) -> float:
        """From when on the work of a session counts: the close of the task it is linked to or stood on, else 0"""
        slug = (self.app.store.session_links().get(sid) or {}).get("task") or self.tied.get(sid)
        return 0 if not slug or slug in self.app.open_slugs() else self.closed_ms(slug) or 0

    def ended(self, sessions: list[tuple[dict, str | None]], cards: set, live: set, now: float) -> list[dict]:
        """The bigger work of sessions that ended, or are quiet for long, and that no project holds, newest first"""
        hidden, links, open_now = self.app.store.work_hidden(), self.app.store.session_links(), self.app.open_slugs()
        self.closed = {slug: at for slug, at in self.closed.items() if slug not in open_now}
        out = []
        for x, slug in sessions:
            sid = x.get("sid") or ""
            moved = self.app.sessions.moved_ms(sid)
            known = None if at_work(x) or self.asks_in(x) or not GONE_MS < now - moved <= ENDED_MS else self.recognised.of(sid, self.since(sid))
            if known and known["big"] and sid not in hidden:
                out.append({"id": x["id"], "sid": sid, "name": x["name"], "ended_ms": int(moved), "task": self.task_note(slug) if slug else None, "goal": known["goal"]})
        for sid, was in self.past.items():
            if sid in live or sid in hidden or now - was["moved"] > ENDED_MS:
                continue
            slug = (links.get(sid) or {}).get("task") or next((s for s in self.before.strong(sid) if s in open_now or self.closed_ms(s) is not None), None)
            known = None if slug in cards else self.before.of(sid, self.closed_ms(slug) or 0 if slug and slug not in open_now else 0)
            if known and known["big"] and not known["headless"]:
                out.append({"id": sid[:8], "sid": sid, "name": self.past_name(sid), "ended_ms": int(was["moved"]),
                            "task": self.task_note(slug) if slug else None, "goal": known["goal"]})
        return sorted(out, key=lambda e: -e["ended_ms"])[:ENDED_MAX]

    def past_name(self, sid: str) -> str:
        return (self.before.of(sid) or {}).get("title") or (self.app.store.session_links().get(sid) or {}).get("name") or sid[:8]

    def session_of(self, sid: str) -> dict | None:
        """{name, cwd} of a live session, or of one that ended and is known here"""
        found = next((x for x in self.app.sessions.state() if x.get("sid") == sid), None)
        return found or ({"name": self.past_name(sid), "cwd": self.past[sid]["cwd"]} if sid in self.past else None)

    def taken(self, sid: str) -> bool:
        """Whether a session cannot become a project: linked to an open task by hand or by its tab, or on a card"""
        tie = self.ties().get(sid) or {}
        return sid in self.app.open_links() or (bool(tie) and not tie["weak"] and tie["task"] in {t["slug"] for t in self.tasks()})

    def look_back(self) -> None:
        """Look for sessions that ended, on a thread of its own: only when a page asks, a minute apart at least. A
        transcript that did not change is not read again (recognise.py)"""
        now = self.app.clock()
        if not self.app.cfg.projects_recognise:
            return
        with self.lock:
            if self.looking or (self.look_ms is not None and 0 <= now - self.look_ms < LOOK_GAP_MS):
                return
            self.looking, self.look_ms = True, now

        def run() -> None:
            try:
                self.past = self.find_past(now)
                self.before.read([{"sid": sid, "path": v["path"]} for sid, v in self.past.items()], set(self.past), None, self.spellings(), float("inf"), brief=True)
            except Exception as exc:  # noqa: BLE001 - the rest of the page stands without it
                self.app.log_error(f"delegations: ended sessions: {exc!r}")
            finally:
                with self.lock:
                    first, self.looking, self.looked_back = not self.looked_back, False, True
            self.update(tell=first)         # the page says that it is still being read
        self.start_thread(run)

    def spellings(self) -> tuple:
        return ss.root_spellings(self.app.root, ss.own_folders(self.app.root))

    def find_past(self, now: float) -> dict[str, dict]:
        """{sid: {path, moved, cwd}} of the transcripts of the last days in the folders of this Bridge and its worktrees"""
        own, live, out = ss.own_folders(self.app.root), {x.get("sid") for x in self.app.sessions.state()}, {}
        projects = (self.app.sessions.base or ss.claude_dir()) / "projects"
        for folder in {ss.project_slug(str(p)) for p in (self.app.root, *own)}:
            for path in (projects / folder).glob("*.jsonl"):
                moved = ss._mtime_ms(path)
                if path.stem in live or not SID_RE.fullmatch(path.stem) or now - moved > ENDED_MS:
                    continue
                cwd = (self.past.get(path.stem) or {}).get("cwd") or ss.session_cwd(path)
                # two folders can share a name in there, so the transcript's own folder decides
                if cwd and ss.place_of(Path(cwd), own)[0]:
                    out[path.stem] = {"path": path, "cwd": cwd, "moved": max([moved, *(ss._mtime_ms(p) for p in (path.with_suffix("") / "subagents").glob("agent-*.jsonl"))])}
        return out

    def recognise(self) -> None:
        """Read on in the transcripts of the live sessions, the control tab's left out; the scan names only this Bridge's
        own. One that is linked is read too: it may work on another task beside that"""
        if not self.app.cfg.projects_recognise:         # no transcript is read for this page
            return
        live = self.app.sessions.state()
        mine = [x for x in live if x.get("sid") and x.get("cwd") and not (x.get("tab") or {}).get("is_control")]
        self.recognised.read(mine, {x.get("sid") for x in live}, self.app.sessions.base, self.spellings())
        self.reading = any(self.recognised.pending(x["sid"]) for x in mine)
        self.unread = sum(self.recognised.locked(x["sid"]) for x in mine)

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
            known = built.get("inbox", True)
            waiting = len(built["questions"]) if known else sum(waits_you(p) for c in built["cards"] for p in c["parts"])
            # a tab that asks, where no question of that card is counted already
            waiting += sum(c["tab_asks"] and not (c["asks"] if known else any(waits_you(p) for p in c["parts"])) for c in built["cards"])
            waiting += sum(x["tab_asks"] for x in built["seen"])
            return {"on": bool(built["cards"] or built["seen"]), "waiting": waiting, "rev": self.rev}

    def view(self, fresh: bool = False) -> dict:
        """GET /api/delegations; `fresh`: the page just answered something, so the inbox is read past its short cache"""
        if fresh:
            self.app.inbox_cache = (0.0, None)
        tasks = self.tasks()
        self.ask_github(tasks)
        self.look_back()
        self.update(inbox=True, tasks=tasks, force=fresh)
        bridges = [b["name"] for b in self.app.bridges.state()]     # only when a page asks: it reads the registry
        with self.lock:
            built = {k: v for k, v in self.built.items() if k != "inbox"}
            built["beyond"] = {**built["beyond"], "bridges": bridges}
            return {**built, "rev": self.rev, "sources": {"sessions": self.scanned, "read": not self.reading and not self.unread, "reading": self.reading, "unread": self.unread, "ended": self.looked_back, "inbox": self.items is not None or not tasks, "asking": self.asking}}
