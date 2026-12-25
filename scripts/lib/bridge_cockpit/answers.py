# SPDX-License-Identifier: MIT
"""An answer of the page "Projects" told to the coordinator that asked for it (`cockpit.tell_coordinator`, off).

A coordinator (skills/delegate) files its question in the inbox and waits at the prompt of its terminal tab. When a
person answered, this module writes one fixed line into that tab: read this inbox item. Never the question, the answer
or any other free text (`line_for`).

- **Which answers**: a person's (delegations.by_person) to a question from `claude/delegate` with an open task, given
  since the switch came on. An answer is its event file in the inbox, so a repeated yes is the same answer.
- **Which tab**: the one session known to work on the task (linked by its tab or by hand, or proven by its own
  transcript), idle, in a tab that waits at an empty prompt. Several: only the one provable coordinator. Anything not
  known for certain means wait; `choose` names why, the words are the page's (text-delegations.js).
- **At most once**: the record goes to `sending` on disk (FILE, in the state dir) and a claim every cockpit of this
  Bridge sees (CLAIMS) is made before the line goes out, the result is written after. A `sending` found at the start,
  or a send that did not come back well, is `unclear` and never sent again.
- **When**: on a thread of its own, started after a collect pass (an answer went in) and after a tab poll while
  something waits. With no page open the tab poll is asked for once in LOOK_S as long as something waits. Nothing
  waiting: no work.
- **Nobody there**: nothing starts by itself; the page offers `coordinator_start` (actions_work.py).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import threading
from pathlib import Path
from typing import Any, Callable

from . import asks as ak, delegations as dg, details, model as m
from .sessions import _json, claude_dir, transcript_path
from .store import atomic_write_json, read_json

SOURCE = "claude/delegate"
FILE = "answers.json"
CLAIMS = Path(".bridge") / "answers-told"     # beside every cockpit's own state dir: each cockpit of this Bridge sees it
GRACE_S = 10                # an answer can be taken back this long before anybody hears of it
EXPIRES_S = 86400
KEPT_S = 3 * 86400          # what is over is forgotten after this
CLAIM_S = 120               # a claim still `sending` after this belongs to a cockpit that ended meanwhile
LOOK_S = 60                 # between two looks while no page is open
SEND_TIMEOUT = 30
NEXT_LINE_S = 5             # a tab that was just written to is read by its session first
OVER = ("delivered", "unclear", "expired")
TOLD = ("delivered", "unclear")
ADDS = re.compile(r"inbox\.py\s+(?:--\S+\s+\S+\s+)*add\b(.*?)(?=inbox\.py\s|\Z)", re.S)


def line_for(iid: Any) -> str:
    """The one line a coordinator gets: fixed words and the id, which has to be one"""
    if not isinstance(iid, str) or not details.INBOX_ID_RE.match(iid):
        raise ValueError("not an inbox id")
    return (f"The cockpit: a person answered inbox item {iid}. Read it with python3 scripts/inbox.py show {iid} "
            "and act on that item only, as skills/delegate/SKILL.md says.")


def proof_in(entry: Any) -> set[str]:
    """The tasks a line of a transcript proves its session to coordinate: it was started with the coordinator's prompt
    (workplace.py DELEGATE_PROMPT), or it filed a question of the task as claude/delegate itself"""
    message = entry.get("message") if isinstance(entry, dict) else None
    if not isinstance(message, dict) or entry.get("isSidechain"):
        return set()
    content, found = message.get("content"), set()
    if entry.get("type") == "user":
        first = content if isinstance(content, str) else next((b.get("text") for b in content or [] if isinstance(b, dict) and b.get("type") == "text"), None)
        named = re.match(r"\s*You are the coordinator of the task ([a-z0-9][a-z0-9-]*)\. Read ", first or "")
        return {named[1]} if named else set()
    if entry.get("type") == "assistant" and isinstance(content, list):
        for block in content:
            call = block.get("input") if isinstance(block, dict) and block.get("type") == "tool_use" else None
            for words in ADDS.findall(str(call.get("command") or "")) if isinstance(call, dict) else []:
                task = re.search(r"--task[ =]+[\"']?([a-z0-9][a-z0-9-]*)(?![\w-])", words)
                if task and re.search(rf"--from[ =]+[\"']?{SOURCE}(?![\w/-])", words):
                    found.add(task[1])
    return found


class Answers:
    def __init__(self, app: Any):
        self.app = app
        self.on = bool(getattr(app.cfg, "tell_coordinator", False)) and not app.cfg.served
        self.lock = threading.Lock()                # the fields below, held for moments only
        self.records: dict[str, dict] = {}          # "<item>|<event file>" -> what became of telling this answer
        self.since: float | None = None             # when the switch came on: answers from before are not told
        self.running = self.again = self.look = False
        self.owner: int | None = None               # the thread at work: the tab poll it makes itself wakes nobody
        self.proofs: dict[str, tuple] = {}          # transcript -> (read up to, the tasks it proves)
        self.wrote: dict[str, float] = {}           # tab -> when a line went into it
        self.me = hashlib.sha256(str(app.state_dir).encode("utf-8")).hexdigest()[:12]
        self.load()

    def start_thread(self, run: Callable[[], None]) -> None:
        threading.Thread(target=run, name="bridge-cockpit-answers", daemon=True).start()

    # ------------------------------------------------------------ what is kept

    def load(self) -> None:
        path = Path(self.app.state_dir) / FILE
        data = read_json(path)
        data = data if isinstance(data, dict) else {}
        found = data.get("records") if isinstance(data.get("records"), dict) else {}
        self.records = {k: r for k, r in found.items() if isinstance(r, dict) and all(isinstance(r.get(f), str) for f in ("id", "event", "task", "state"))
                        and isinstance(r.get("at_ms"), (int, float)) and isinstance(r.get("moved_ms"), (int, float))}
        self.since = data.get("since") if isinstance(data.get("since"), (int, float)) else None
        for r in self.records.values():
            if r["state"] == "sending":     # it ended between the intent and the result: whether it arrived is unknown
                r.update(state="unclear", why=None)
        if not self.on:
            if self.since is not None:      # what waited when the switch went off is not told once it is on again
                self.since, self.records = None, {k: r for k, r in self.records.items() if r["state"] != "waiting"}
                self.try_save()
        elif self.since is None:
            self.since = self.app.clock()
            self.try_save()

    def save(self) -> None:
        """Raises OSError when it cannot be kept: then nothing may be sent"""
        with self.lock:
            data = {"since": self.since, "records": {k: dict(r) for k, r in self.records.items()}}
        atomic_write_json(Path(self.app.state_dir) / FILE, data)

    def try_save(self) -> None:
        try:
            self.save()
        except OSError as exc:
            self.app.log_error(f"answers: not kept: {exc!r}")

    def put(self, r: dict, state: str, why: str | None = None) -> bool:
        """The record in this state; True when that is news"""
        with self.lock:
            if (r["state"], r.get("why")) == (state, why):
                return False
            if r["state"] != state:
                r["moved_ms"] = self.app.clock()
            r.update(state=state, why=why)
            if state in TOLD:
                r["told"] = state
            return True

    def waiting(self) -> list[dict]:
        with self.lock:
            return [r for r in self.records.values() if r["state"] == "waiting"]

    # ------------------------------------------------------------ the claim every cockpit of this Bridge sees

    def claim_path(self, r: dict) -> Path:
        return self.app.root / CLAIMS / f"{r['id']}--{hashlib.sha256(r['event'].encode('utf-8')).hexdigest()[:12]}.json"

    def claim_text(self, state: str) -> str:
        return json.dumps({"state": state, "by": self.me, "at_ms": self.app.clock()})

    def claimed(self, r: dict) -> str | None:
        """What another cockpit made of this answer: delivered, unclear, `sending` while it is at it; None: nothing"""
        path = self.claim_path(r)
        data = read_json(path)
        if not isinstance(data, dict):
            return "unclear" if path.exists() else None         # one that does not read was begun by somebody
        if data.get("state") in TOLD:
            return data["state"]
        at = data.get("at_ms")
        return "sending" if isinstance(at, (int, float)) and self.app.clock() - at < CLAIM_S * 1000 else "unclear"

    def claim(self, r: dict) -> bool:
        """This answer is this cockpit's to tell; False when another one was first. Raises OSError"""
        path = self.claim_path(r)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(self.claim_text("sending"))
            handle.flush()
            os.fsync(handle.fileno())
        return True

    # ------------------------------------------------------------ which answers

    def takes(self, item: Any) -> bool:
        """Whether the answer to this inbox item is told to its coordinator instead of starting an agent: the switch is
        on, the terminal can be read and written to, and the question is a coordinator's"""
        return bool(self.on and isinstance(item, dict) and item.get("from") == SOURCE and item.get("task") and item.get("kind") in dg.ASKS
                    and {"send", "screen"} <= set(self.app.driver_caps()))

    def takes_id(self, iid: Any) -> bool:
        if not self.on or not iid:
            return False
        return any(self.takes(i) for i in self.app.inbox_listing() or [] if isinstance(i, dict) and i.get("id") == iid)

    def state_of(self, item: dict) -> str | None:
        """The state its part has in the list of its task; None: no such part, or no list"""
        named = dg.part_of(item)
        return next((p["state"] for t in self.app.delegations.tasks() if t["slug"] == item["task"] for p in t["parts"]["list"] if p["id"] == named), None)

    def discover(self) -> bool:
        """A record for each answer that has none; True when there was one"""
        items = self.app.inbox_listing()
        now, news = self.app.clock(), False
        for item in items or []:
            if not isinstance(item, dict) or item.get("from") != SOURCE or item.get("kind") not in dg.ASKS or item.get("state") == "open":
                continue
            iid, slug = item.get("id"), item.get("task")
            given = (details.inbox_facts(self.app.root, iid) or {}).get("answer") if isinstance(iid, str) else None
            if not given or not given.get("event") or not dg.by_person(given) or slug not in self.app.open_slugs():
                continue
            try:
                at = dt.datetime.fromisoformat(str(given["at"])).timestamp() * 1000
            except ValueError:
                continue
            key = f"{iid}|{given['event']}"
            # the event's time has whole seconds
            if key in self.records or at < (self.since or now) - 1000 or now - at >= EXPIRES_S * 1000:
                continue
            state = self.state_of(item)
            changed = next((t["changed_ms"] for t in self.app.delegations.tasks() if t["slug"] == slug), 0)
            if state not in (None, "decision") and changed > at:
                continue                    # taken up already
            with self.lock:
                self.records[key] = {"id": iid, "event": given["event"], "task": slug, "part": dg.part_of(item), "part_state": state, "how": given["verb"],
                                     "summary": str(item.get("summary") or iid)[:200], "at_ms": at, "moved_ms": now, "state": "waiting", "why": "soon"}
            news = True
        return news

    def stands(self, r: dict) -> bool:
        """Whether there is still something to tell: the same answer is in force, its task open, its part not taken up"""
        given = (details.inbox_facts(self.app.root, r["id"]) or {}).get("answer")
        if not given or given.get("event") != r["event"] or r["task"] not in self.app.open_slugs():
            return False
        return r.get("part_state") != "decision" or self.state_of({"task": r["task"], "key": f"delegate:{r['task']}:{r['part']}:"}) in (None, "decision")

    # ------------------------------------------------------------ which tab

    def proven(self, session: dict, slug: str) -> bool:
        """Whether the session's own transcript says that it coordinates this task; read on from where it was last read"""
        path = transcript_path(self.app.sessions.base or claude_dir(), session["cwd"], session["sid"])
        at, tasks = self.proofs.get(str(path), (0, frozenset()))
        try:
            size = path.stat().st_size
            if size < at:
                at, tasks = 0, frozenset()
            if size > at:
                found = set(tasks)
                with open(path, "rb") as handle:
                    handle.seek(at)
                    for raw in handle:
                        if not raw.endswith(b"\n"):
                            break           # still being written
                        at += len(raw)
                        if b"You are the coordinator of the task" in raw or SOURCE.encode() in raw:
                            try:
                                found |= proof_in(json.loads(raw))
                            except ValueError:
                                pass
                tasks = frozenset(found)
        except OSError:
            return False
        self.proofs[str(path)] = (at, tasks)
        return slug in tasks

    def candidates(self, slug: str) -> list[dict]:
        """The live sessions that certainly work on this task"""
        works, refused, out = self.app.session_tasks(), self.app.store.session_refused(), []
        for x in self.app.sessions.state():
            known = works.get(x["sid"]) or {}
            if slug in (refused.get(x["sid"]) or {}):
                continue
            if known.get("how") in ("tab", "hand"):
                if known["task"] == slug:
                    out.append(x)
            elif x.get("tab_slug") == slug or self.proven(x, slug):
                out.append(x)
        return out

    def tab_open(self, slug: str) -> bool:
        return any(m.is_live(t) and t.get("slug") == slug for t in self.app.tabs.tab_list())

    def choose(self, slug: str) -> tuple[dict | None, str | None]:
        """(the session to tell, None), or (None, why not now), from what the last poll saw"""
        app = self.app
        if not {"send", "screen"} <= set(app.driver_caps()):
            return None, "cannot"
        if slug in app.collector.starting_items():
            return None, "starting"
        if not app.delegations.scanned or app.tabs.error:
            return None, "unsure"
        found = self.candidates(slug)
        if not found:
            return None, "unsure" if self.tab_open(slug) else "absent"
        if len(found) > 1:
            found = [x for x in found if self.proven(x, slug)]
            if len(found) != 1:
                return None, "several"
        x = found[0]
        if not x.get("tab") or x["tab"].get("is_control"):
            return None, "no_tab"
        ref = x["tab"]["ref"]
        tab = app.tabs.find(ref)
        if tab is None or sum((y.get("tab") or {}).get("ref") == ref for y in app.sessions.state()) != 1:
            return None, "unsure"
        if tab["state"] == "needs-you":
            return None, "dialog"
        if tab["state"] == "working" or x.get("status") in ("busy", "shell") or app.clock() - self.wrote.get(ref, -1e15) < NEXT_LINE_S * 1000:
            return None, "busy"
        if tab["state"] != "waiting" or x.get("status") != "idle":
            return None, "unsure"
        return x, None

    def prompt(self, session: dict) -> str | None:
        """Why the screen of this session's tab, read now, keeps a line from being written; None: an empty prompt"""
        text = self.app.tab_screen(session["tab"]["ref"], fresh=True)[0]
        reads = ak.prompt_of(text) if text is not None else None
        return None if reads == "empty" else "typed" if reads == "typed" else "unsure"

    def idle_now(self, session: dict) -> bool:
        """The session's own file, read now: the same session, alive and idle"""
        data = _json((self.app.sessions.base or claude_dir()) / "sessions" / f"{session['pid']}.json")
        return isinstance(data, dict) and data.get("sessionId") == session["sid"] and data.get("status") == "idle" and self.app.sessions.alive(session["pid"])

    # ------------------------------------------------------------ telling it

    def tell(self, r: dict) -> bool:
        """One waiting answer: told when it can be, else the reason noted. True when the record changed"""
        now = self.app.clock()
        if not self.stands(r):
            return self.put(r, "over")
        if now - r["at_ms"] >= EXPIRES_S * 1000:
            return self.put(r, "expired")
        if now - r["at_ms"] < GRACE_S * 1000:
            return self.put(r, "waiting", "soon")
        theirs = self.claimed(r)
        if theirs:
            return self.put(r, *(("waiting", "elsewhere") if theirs == "sending" else (theirs, None)))
        session, why = self.choose(r["task"])
        why = why or self.prompt(session)
        if why:
            return self.put(r, "waiting", why)
        with self.app.actions.write_lock:       # an undo never falls between the last look and the line
            return self.send(r, session["sid"])

    def send(self, r: dict, sid: str) -> bool:
        path, line = self.claim_path(r), line_for(r["id"])
        self.put(r, "sending")
        try:
            self.save()
            mine = self.claim(r)
        except OSError as exc:
            self.app.log_error(f"answers: not sent, it could not be kept: {exc!r}")
            return self.put(r, "waiting", "unsure") or True
        if not mine:
            self.put(r, "waiting", "elsewhere")
            return True
        why: str | None = "unsure"
        try:
            self.app.tabs.poll(asks=False)
            session, why = self.choose(r["task"])
            if session and (session["sid"] != sid or not self.idle_now(session) or not self.stands(r)):
                session, why = None, "busy"
            why = why or self.prompt(session)       # the screen last
        finally:
            if why:                                 # nothing was written: the answer is free again
                path.unlink(missing_ok=True)
                self.put(r, "waiting", why)
        if why:
            return True
        ref, done = session["tab"]["ref"], "unclear"
        r["tab"] = session["tab"]["name"]
        self.wrote[ref] = self.app.clock()
        try:
            if self.app.run(self.app.workplace("send", ref, "--", line), SEND_TIMEOUT).ok:
                done = "delivered"
        except Exception as exc:  # noqa: BLE001 - whether it arrived is not known, so it is never sent again
            self.app.log_error(f"answers: {exc!r}")
        self.put(r, done)
        self.try_save()
        try:
            atomic_write_json(path, json.loads(self.claim_text(done)))
        except OSError as exc:                      # it stays `sending` and reads as unclear for the others
            self.app.log_error(f"answers: {exc!r}")
        return True

    def forget(self) -> bool:
        """What was over long ago, here and among the claims"""
        now = self.app.clock()
        old = [k for k, r in self.records.items() if r["state"] != "waiting" and now - r["moved_ms"] >= KEPT_S * 1000]
        with self.lock:
            for k in old:
                del self.records[k]
        for path in (self.app.root / CLAIMS).glob("*.json"):
            data = read_json(path)
            if isinstance(data, dict) and isinstance(data.get("at_ms"), (int, float)) and now - data["at_ms"] >= KEPT_S * 1000:
                path.unlink(missing_ok=True)
        return bool(old)

    # ------------------------------------------------------------ when

    def kick(self, look: bool = False) -> None:
        """One look on a thread of its own; asked for during one, it follows that one"""
        with self.lock:
            self.look = self.look or look
            if self.running:
                self.again = True
                return
            self.running = True
        self.start_thread(self.turn)

    def turn(self) -> None:
        self.owner = threading.get_ident()
        while True:
            with self.lock:
                look, self.look, self.again = self.look, False, False
            try:
                self.work(look)
            except Exception as exc:  # noqa: BLE001 - an extra, never a reason for the cockpit to stop
                self.app.log_error(f"answers: {exc!r}")
            except BaseException:
                with self.lock:
                    self.running, self.owner = False, None
                raise
            with self.lock:
                if not self.again:
                    self.running, self.owner = False, None
                    return

    def work(self, look: bool) -> None:
        news = False
        if look:
            news = self.discover() | self.forget()
        for r in self.waiting():
            if getattr(self.app, "stopping", False):
                return
            news |= self.tell(r)
        if news:
            self.try_save()
            self.app.delegations.update()
        rest = self.waiting()
        if rest:
            soon = [GRACE_S - (self.app.clock() - r["at_ms"]) / 1000 for r in rest if r.get("why") == "soon"]
            self.app.tabs.schedule(max(1.0, min(soon)) if soon else LOOK_S)

    def on_sessions(self) -> None:
        """After each tab poll, on its thread: something waits, so its tab may be free now"""
        if self.on and self.owner != threading.get_ident() and self.waiting():
            self.kick()

    def on_model(self) -> None:
        """After something under work/ changed: an answer, an undo, a part taken up"""
        if self.on:
            self.kick(look=True)

    # ------------------------------------------------------------ for the page and the verbs

    def taken_back(self, iid: str) -> str | None:
        """An item was reopened (under the write lock): what waited is not told any more; `delivered` or `unclear` when
        its coordinator knows of the answer already"""
        with self.lock:
            mine = [r for r in self.records.values() if r["id"] == iid and r["state"] in ("waiting", *OVER)]
            told = next((r["state"] for r in sorted(mine, key=lambda r: -r["at_ms"]) if r["state"] in TOLD), None)
            for r in mine:
                r.update(state="over", why=None, moved_ms=self.app.clock())
        if mine:
            self.try_save()
        return told

    def told_before(self, iid: str) -> str | None:
        """Whether the coordinator knows of an answer this item had before: `delivered`, or `unclear` when none surely
        arrived"""
        with self.lock:
            known = {r["told"] for r in self.records.values() if r["id"] == iid and r.get("told")}
        return next((state for state in TOLD if state in known), None)

    def nobody(self, slug: str) -> bool:
        """Certainly no session and no open tab on this task, and none on its way"""
        return self.choose(slug)[1] == "absent"

    def view(self) -> list[dict]:
        """What the page says of each answer: waiting, or for a day what became of it"""
        now, can = self.app.clock(), "launch" in self.app.driver_caps() if self.on else False
        with self.lock:
            rows = [dict(r) for r in self.records.values()] if self.on else []
        out = []
        for r in sorted(rows, key=lambda r: r["at_ms"]):
            if r["state"] == "sending" or r["state"] == "waiting" or (r["state"] in OVER and now - r["moved_ms"] < EXPIRES_S * 1000 and self.stands(r)):
                out.append({"id": r["id"], "task": r["task"], "part": r.get("part"), "how": r.get("how"), "summary": r.get("summary"), "tab": r.get("tab"),
                            "at_ms": r["at_ms"], "state": "waiting" if r["state"] == "sending" else r["state"], "why": r.get("why"),
                            "restart": bool(can and r["state"] == "waiting" and r.get("why") == "absent")})
        return out
