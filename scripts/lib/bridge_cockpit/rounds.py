# SPDX-License-Identifier: MIT
"""The Bridges page: who can be asked, and one question to several of them (GET /api/rounds).

Everything goes through ``skills/a2a/scripts/a2a_round.py`` (skills/a2a/references/rounds.md): the
directory, the question, the reading and the files under ``.bridge/a2a-rounds/``. This module starts it,
keeps the last answer in memory and tells every page with one ``rounds`` event that something changed;
the event carries counts and ids, the wording is read with GET /api/rounds.

- **Asking** starts only with the verb ``round_ask``, a click in the dialog that shows every recipient and
  the full text. The page makes the id, the client creates the round once: a second press, a second tab or a
  reload with the same id sends nothing.
- **Reading** is one loop for all pages (`step`): ``poll --due`` at the time the client names. A broker may
  mark an answer as seen when it is read, so what goes through one is read only while a page shows Bridges;
  a round that is open with direct peers alone is read while any page is visible, and nothing without one.
- **Who is there** is looked at when a page opens Bridges and, while one shows it, whenever the client has
  something due (`next_due_at`): what failed after a minute, then less and less often, the rest every 5 minutes.
- Asking takes minutes, so it and every read run on a thread of their own, never under the write lock. An
  ``ask`` on its way outlives a stop of the cockpit and sends to the end (runner.py `terminate_all`); a read is
  ended with it. The next ``list`` shows what became of either.
- What a peer wrote is data: it goes to the page as text and to nothing else.

The client finds its Bridge from the folder it runs in. A root without AGENTS.md and skills/ would make it
write beside its own code, so nothing runs there (`ready`).
"""
from __future__ import annotations

import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .agents import last_json

SCRIPT = "skills/a2a/scripts/a2a_round.py"
FOLDER = Path(".bridge") / "a2a-rounds"
PAGE = "@bridges"
PLACES = ("infra/a2a-peers", "infra/a2a-brokers", "infra/instances")
ID_RE = re.compile(r"r-[0-9a-f]{16}")
KEY_RE = re.compile(r"(?!instances?/)[a-z0-9][a-z0-9-]{0,31}/[a-z0-9][a-z0-9-]{0,63}")
MAX_RECIPIENTS = 10
TEXT_MAX = 4000
# ten recipients, four at once, 120 s each, and the peer lists before; twenty reads, four at once, 60 s each
ASK_TIMEOUT, POLL_TIMEOUT, DIRECTORY_TIMEOUT, SHORT_TIMEOUT = 600, 420, 150, 30
LIST_FRESH_S = 2            # several pages that hear of one change read the list once
LIST_EVERY_S = 60           # with Bridges shown: a round asked in a terminal turns up
LIST_EVERY_AWAY_S = 300     # with another page shown: the count on the tab
SENDING_EVERY_S = 3         # while a question goes out, who has it already
DIRECTORY_EVERY_S = 60      # the client keeps its own ages; this only spares starting it
DIRECTORY_SLOW_S = 300      # the longest wait after looks that keep failing
POLL_GAP_S = 15             # never two reads closer than this
POLL_RETRY_S = 120          # after a read that gave no answer
WAITING = ("queued", "sending", "sent", "in_progress", "needs_you")
UNREAD = ("needs_you", "answered", "declined", "canceled", "failed", "unclear")     # as a2a_round.py counts it
MAX_REFUSED = 20
# errors that prove nothing: the question may be out, so nobody asks again with a new id before looking
MAYBE_OUT = frozenset({"storage", "gone", "unreadable", "no_word"})
PAGE_ROUNDS, PAGE_ROUNDS_MAX = 30, 1000     # answered rounds that nobody closes stay without a limit
PAGE_LIVE = 100                             # rounds that still want something: unread ones have no limit either
# characters nobody sees, marks of direction among them: they make one text look like another
UNSEEN_RE = re.compile("[\u00ad\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")


def argv_ok(argv: list[str], python: str, script: str) -> bool:
    """The exact shapes the runner lets through for a2a_round.py."""
    if len(argv) < 3 or argv[0] != python or argv[1] != script:
        return False
    verb, rest = argv[2], argv[3:]
    is_id = lambda v: bool(ID_RE.fullmatch(v))  # noqa: E731
    if verb == "list":
        return not rest
    if verb == "directory":
        return rest in ([], ["--cached"], ["--refresh"])
    if verb == "poll":
        if len(rest) == 2 and is_id(rest[0]):
            rest = rest[1:]
        return rest in (["--due"], ["--now"])
    if verb == "close":
        return len(rest) == 1 and is_id(rest[0])
    if verb == "read":
        return bool(rest) and is_id(rest[0]) and (len(rest) == 1 or (len(rest) == 3 and rest[1] == "--to" and bool(KEY_RE.fullmatch(rest[2]))))
    if verb != "ask" or len(rest) < 6 or rest[0] != "--id" or not is_id(rest[1]) or rest[2] != "--to" or rest[-2] != "--":
        return False
    keys = rest[3:-2]
    return 1 <= len(keys) <= MAX_RECIPIENTS and all(KEY_RE.fullmatch(k) for k in keys)


def has_entry(folder: Path) -> bool:
    return folder.is_dir() and any(not f.name.startswith("_") for f in folder.glob("*.yaml"))


def available(root: Path, sources: tuple = ()) -> bool:
    """Whether the page has anybody to show: a peer, a broker, a source of the config or another Bridge."""
    try:
        return bool(sources) or any(has_entry(root / p) for p in PLACES)
    except OSError:
        return False


def seen_only(value: Any) -> Any:
    """What others wrote, without the characters nobody sees."""
    if isinstance(value, str):
        return UNSEEN_RE.sub("", value)
    if isinstance(value, dict):
        return {k: seen_only(v) for k, v in value.items()}
    return [seen_only(v) for v in value] if isinstance(value, list) else value


def is_over(round_: dict) -> bool:
    """What came back was looked at and nobody is waited for: nothing in it wants the person any more."""
    return not any((x.get("status") in WAITING and not round_.get("closed_at")) or (x.get("status") in UNREAD and not x.get("read_at"))
                   for x in round_.get("recipients") or [])


def has_failed(directory: dict) -> bool:
    """Whether anybody in it could not be reached, or a source did not answer."""
    entries = [e for e in directory.get("entries") or [] if isinstance(e, dict)]
    states = [x.get("state") or {} for e in entries for x in (e, *(e.get("routes") or []))]
    return any(st.get("kind") == "unreachable" for st in states) or any(not x.get("ok") for x in directory.get("sources") or [])


def ms_of(value: Any) -> float | None:
    try:
        at = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).timestamp() * 1000


class RoundsError(Exception):
    """The client refused or gave no answer; ``code`` is one of its own (references/rounds.md)."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code, self.message = code, message


class Rounds:
    def __init__(self, app: Any):
        self.app = app
        self.lock = threading.Lock()            # the fields below, held for moments only
        self.reading = threading.Lock()         # one `list` at a time; whoever waited takes its answer
        self.cond = threading.Condition()
        self.stopped = False
        self.rev = 0
        self.listed: dict = {"rounds": [], "unread": 0, "next_due_at": None, "unreadable": []}
        self.listed_ms: float | None = None
        self.reads = 0                          # how many times the list was begun
        self.error: dict | None = None
        self.directory: dict | None = None
        self.directory_ms: float | None = None
        self.asking = False                     # a directory read runs
        self.misses = 0                         # directory reads in a row in which something failed
        self.shown = False                      # whether a visible page showed Bridges at the last turn of the loop
        self.sending: list[str] = []
        self.refused: dict[str, dict] = {}
        self.polling = False
        self.not_before = 0.0

    # ------------------------------------------------------------ the client

    def ready(self) -> bool:
        return (self.app.root / "AGENTS.md").is_file() and (self.app.root / "skills").is_dir()

    def on(self) -> bool:
        return available(self.app.root, tuple(getattr(self.app.cfg, "a2a_sources", ()) or ()))

    def call(self, *rest: str, timeout: float = SHORT_TIMEOUT) -> dict:
        """One call of the client, its JSON; RoundsError when it refused or said nothing."""
        if not self.ready():
            raise RoundsError("no_bridge")
        runner = self.app.runner
        run = self.app.run([runner.python, runner.script(SCRIPT), *rest], timeout)
        data = last_json(run.out)
        if not isinstance(data, dict):
            raise RoundsError("no_word")
        error = data.get("error")
        if isinstance(error, dict):
            raise RoundsError(str(error.get("code") or "no_word")[:40], str(error.get("message") or "")[:500])
        return data

    def start_thread(self, run: Callable[[], None]) -> None:
        threading.Thread(target=run, name="bridge-cockpit-rounds", daemon=True).start()

    # ------------------------------------------------------------ what the pages get

    def state(self) -> dict:
        """What every page holds: whether there is a tab, its count, and a number that moves with each change."""
        with self.lock:
            return {"on": self.on(), "unread": self.listed["unread"], "rev": self.rev, "polling": self.polling, "sending": list(self.sending)}

    def tell(self) -> None:
        with self.lock:
            self.rev += 1
        self.app.broadcast("rounds", self.state())

    def view(self, fresh: bool = False, limit: int = PAGE_ROUNDS, want: str = "") -> dict:
        """GET /api/rounds: the rounds and the directory as last read; an old directory is asked again beside it.
        Of the rounds that still want something the newest PAGE_LIVE (`left_out` counts the rest), of the others the
        newest `limit` (`more`), and always the one that is asked for by its id."""
        if self.refresh():
            self.tell()                 # the other pages hold an older list
        if self.directory is None:
            try:
                self.directory = self.call("directory", "--cached")
            except RoundsError:
                pass
        self.ask_directory(fresh)
        with self.lock:
            over, live = [], []
            for r in self.listed["rounds"]:
                (over if is_over(r) else live).append(r.get("id"))
            more, left_out = ({x for x in ids if x != want} for ids in (over[max(0, limit):], live[PAGE_LIVE:]))
            shown = [{**r, "recipients": seen_only(r.get("recipients") or [])} for r in self.listed["rounds"] if r.get("id") not in more | left_out]
            return {**self.listed, "rounds": shown, "more": len(more), "left_out": len(left_out),
                    "directory": seen_only(self.directory), "error": self.error, "sending": list(self.sending), "rev": self.rev,
                    "refused": [{"id": k, **v} for k, v in self.refused.items()], "polling": self.polling, "asking": self.asking}

    def refresh(self, max_age_s: float = LIST_FRESH_S) -> bool:
        """Read the list unless it is younger than that; True when it differs from the last one. One read serves all who
        wait for it: its age counts from its end, and with 0 (something was just changed) from any begun after the call."""
        begun = self.reads
        with self.reading:
            if self.reads > begun and max_age_s <= 0:
                return False
            now = self.app.clock()
            if self.listed_ms is not None and 0 <= now - self.listed_ms < max_age_s * 1000:
                return False
            self.reads += 1
            try:
                data, error = self.call("list"), None
            except RoundsError as exc:
                data, error = None, {"code": exc.code, "message": exc.message}
            with self.lock:
                before = (self.listed, self.error)
                if data is not None:
                    self.listed = {"rounds": data.get("rounds") or [], "unread": int(data.get("unread") or 0),
                                   "next_due_at": data.get("next_due_at"), "unreadable": data.get("unreadable") or []}
                self.error, self.listed_ms = error, self.app.clock()
                return (self.listed, self.error) != before

    def ask_directory(self, fresh: bool) -> None:
        """Start the client for the directory, never twice at once; with `fresh` for all of it, else for what is due."""
        now = self.app.clock()
        with self.lock:
            wait = min(DIRECTORY_EVERY_S * 2 ** max(0, min(self.misses, 9) - 1), DIRECTORY_SLOW_S)
            old = self.directory_ms is None or not 0 <= now - self.directory_ms < wait * 1000
            if self.asking or not (fresh or old) or not self.ready():
                return
            self.asking = True

        def run() -> None:
            failed = True
            try:
                found = self.call("directory", *(["--refresh"] if fresh else []), timeout=DIRECTORY_TIMEOUT)
                with self.lock:
                    self.directory = found
                failed = has_failed(found)
            except Exception as exc:  # noqa: BLE001 - the last directory stays, its rows and sources say their age
                self.app.log_error(f"rounds: the directory: {exc!r}")
            finally:
                with self.lock:
                    self.asking, self.directory_ms = False, self.app.clock()        # the wait counts from the end
                    self.misses = self.misses + 1 if failed else 0
                self.tell()
        self.start_thread(run)

    def look_again(self) -> None:
        """While a page shows Bridges: the client once more when it has something to look at again, or never answered."""
        due = ms_of(self.directory.get("next_due_at")) if self.directory else 0
        if due is not None and due <= self.app.clock():
            self.ask_directory(False)

    # ------------------------------------------------------------ the verbs

    def ask(self, rid: str, keys: list[str], text: str) -> None:
        if not self.ready():
            raise RoundsError("no_bridge")
        with self.lock:
            if rid in self.sending:
                return
            self.sending.append(rid)
            self.refused.pop(rid, None)

        def run() -> None:
            said = None
            try:
                self.call("ask", "--id", rid, "--to", *keys, "--", text, timeout=ASK_TIMEOUT)
            except RoundsError as exc:
                said = {"code": exc.code, "message": exc.message}
            except Exception as exc:  # noqa: BLE001 - the page has to hear that this one ended
                self.app.log_error(f"rounds: {rid}: {type(exc).__name__}")
                said = {"code": "no_word", "message": ""}
            self.refresh(0)
            with self.lock:
                self.sending.remove(rid)
                there = any(r.get("id") == rid for r in self.listed["rounds"])
                # an id taken is a refusal although its round is there; every other word is about a round not made
                if said and (said["code"] == "id_taken" or not there):
                    self.refused[rid] = {**said, "maybe_out": said["code"] in MAYBE_OUT}
                    for old in list(self.refused)[:-MAX_REFUSED]:
                        del self.refused[old]
            self.tell()
            self.wake()
        self.start_thread(run)
        self.tell()
        self.wake()

    def poll_now(self, rid: str | None = None) -> bool:
        """"Check now"; False while a read runs already."""
        if not self.ready():
            raise RoundsError("no_bridge")
        if not self.claim_poll():
            return False
        self.start_thread(lambda: self.poll([rid, "--now"] if rid else ["--now"]))
        self.tell()
        return True

    def read(self, rid: str, key: str | None = None) -> None:
        self.call("read", rid, *(["--to", key] if key else []))
        self.changed()

    def close(self, ids: list[str]) -> None:
        """One round at once, more of them beside the request; one that is gone stops none of the others."""
        if len(ids) == 1:
            self.call("close", ids[0])
            self.changed()
            return

        def run() -> None:
            for rid in ids:
                try:
                    self.call("close", rid)
                except RoundsError as exc:
                    self.app.log_error(f"rounds: close {rid}: {exc.code}")
            self.changed()
        self.start_thread(run)

    def changed(self) -> None:
        self.refresh(0)
        self.tell()

    # ------------------------------------------------------------ the loop

    def claim_poll(self) -> bool:
        with self.lock:
            if self.polling:
                return False
            self.polling = True
            return True

    def poll(self, *calls: list[str]) -> None:
        """The reads of one turn, claimed before; then the list anew and a word to the pages."""
        gap = POLL_GAP_S
        try:
            for rest in calls:
                self.call("poll", *rest, timeout=POLL_TIMEOUT)
        except Exception as exc:  # noqa: BLE001 - the times stand in the files, the next turn goes on from them
            gap = POLL_RETRY_S
            self.app.log_error(f"rounds: poll: {exc!r}")
        finally:
            with self.lock:
                self.polling = False
                self.not_before = self.app.clock() + gap * 1000
            self.changed()

    def due_calls(self, shown: bool) -> list[list[str]]:
        """What to read now: everything with the page shown, else only the rounds no broker has a part in."""
        now, out = self.app.clock(), []
        due = ms_of(self.listed["next_due_at"])
        if due is None or due > now:
            return []
        if shown:
            return [["--due"]]
        for r in self.listed["rounds"]:
            # without a time it is not read any more (no usable task id): a broker in it does not matter
            open_ = [x for x in r.get("recipients") or [] if x.get("status") in WAITING and x.get("next_poll_at")]
            times = [ms_of(x.get("next_poll_at")) for x in open_]
            if not r.get("closed_at") and all(x.get("via") is None for x in open_) and any(t is not None and t <= now for t in times):
                out.append([r["id"], "--due"])
        return out

    def step(self) -> float:
        """One turn of the loop; returns the seconds until the next one."""
        app = self.app
        shown = app.hub.shows(PAGE)
        with self.lock:
            if shown and not self.shown:
                self.misses = 0             # somebody came to look: a failure does not stand until a long wait is over
            self.shown = shown
            busy = bool(self.sending)
        if not app.client_count() or not self.on() or not self.ready():
            return 2.0
        if shown:
            self.look_again()
        if self.refresh(SENDING_EVERY_S if busy else LIST_EVERY_S if shown else LIST_EVERY_AWAY_S):
            self.tell()
        if app.clock() >= self.not_before:
            calls = self.due_calls(shown)
            if calls and self.claim_poll():
                self.poll(*calls)
        return 1.0

    def loop(self) -> None:
        while True:
            try:
                wait = self.step()
            except Exception as exc:  # noqa: BLE001 - the loop never dies of one turn
                self.app.log_error(f"rounds: {exc!r}")
                wait = 30.0
            with self.cond:
                if self.stopped:
                    return
                self.cond.wait(timeout=wait)
                if self.stopped:
                    return

    def wake(self) -> None:
        with self.cond:
            self.cond.notify_all()

    def shutdown(self) -> None:
        with self.cond:
            self.stopped = True
            self.cond.notify_all()
