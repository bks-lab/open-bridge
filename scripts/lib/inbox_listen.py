# SPDX-License-Identifier: MIT
"""`inbox.py listen`: a command that ends when a person answered a question of one task.

An agent that asked something and goes on has no ear: nothing may type into its terminal. So it starts this as a
background command of its own, and the end of the command wakes it. No model runs, and nothing is written to an item.

- **What is reported**: every new event that changes the state of a question of the task and does not come from the
  coordinator itself (`by` is the source it files under). New is the event's name, not yet in the cursor, never its
  time: git brings old events late. One line each: id, what happened, who, through what, the state now. Never a text:
  those are read with `show`. An answer taken back within its pause is no change and is left out.
- **The cursor**: `<name>.told.json` beside the claim, {told: {item id: [event names]}}, written after the lines are
  out: a crash in between repeats a line and never loses one. The first run on a task reports the last WINDOW_S only;
  what is older stands under `skipped`, since nobody was told of it. Told is printed, not read, so `repeat` says the
  changes of that time again.
- **One listener**: `<name>.json` is the claim, {pid, started, behind}, its file time the sign of life. A pid alone
  proves nothing, it is given out again; with the start time of the process it does.
- **Nobody behind it**: a listener that outlived its session would tell an answer to nobody and call it told. So the
  claim names the processes it was started by (`behind`); once one of them is gone it counts as dead and ends unheard.

The cockpit reads both files (`listening`, `told`) and nothing else to say what an answer does.
"""
from __future__ import annotations

import contextlib
import ctypes
import datetime as dt
import errno
import functools
import hashlib
import itertools
import json
import os
import re
import struct
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterator

import yaml

from .inbox_verbs import PERSON_VIA

FOLDER = Path(".bridge") / "listeners"
LOOK_S = 3                  # between two looks at the file times
PAUSE_S = 10                # after an answer, so an undo within it tells nothing
SILENT_S = 30               # a claim without a sign of life for this long is nobody listening
YOUNG_S = 60                # a file this young may still be written, by git for instance: it is looked at again
WINDOW_S = 7 * 86400        # how far back a first run and `repeat` go
REPORTED, TAKEN, CLOSED, ORPHAN, UNKNOWN = 0, 3, 4, 5, 6
ITEM_RE = re.compile(r"[0-9]{8}-[0-9]{4}-[a-z0-9][a-z0-9-]{0,119}\Z")
SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
#: what each event that changes the state of an item says in a line
WORDS = {"approve": "approved", "close": "closed", "drop": "dropped", "reject": "rejected", "defer": "put off", "wait": "waits for a condition",
         "ready": "its condition holds, it asks", "executed": "its action ran", "failed": "its action failed",
         "reopen": "open again, the answer was taken back"}
#: who writes events without being anybody's word
MACHINES = {"check": "the probe, no answer", "mute": "a mute rule, no answer", "admission": "the admission policy, no answer"}
HOW = ("Start it as a background command of the agent (Claude Code: the Bash tool with run_in_background), "
       "not with &, nohup or as a service.")


# ------------------------------------------------------------ which process

def _look_windows(pid: int) -> tuple[int, str] | None:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)         # type: ignore[attr-defined]
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x00101000, False, pid)             # SYNCHRONIZE, QUERY_LIMITED_INFORMATION
    if not handle:
        return (0, "") if ctypes.get_last_error() == 5 else None    # type: ignore[attr-defined]  # 5: not ours, but there
    try:
        if kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0) == 0:
            return None                                             # it ended, somebody still holds it
        times = [ctypes.c_uint64() for _ in range(4)]
        return 0, str(times[0].value) if kernel.GetProcessTimes(ctypes.c_void_p(handle), *map(ctypes.byref, times)) else ""
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


@functools.lru_cache(maxsize=1)
def _libproc() -> Any:
    return ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)


def look(pid: int) -> tuple[int, str] | None:
    """(parent's pid, start time) of a running process; None when there is none. What the system does not say is 0 and
    "" (another user's process, the parent on Windows)"""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return None
    if os.name == "nt":
        return _look_windows(pid)           # os.kill(pid, 0) would send a Ctrl+C there
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except OSError:
        return 0, ""
    if sys.platform == "darwin":
        raw = ctypes.create_string_buffer(136)                      # struct proc_bsdinfo, <sys/proc_info.h>
        if _libproc().proc_pidinfo(pid, 3, ctypes.c_uint64(0), raw, 136) != 136:
            return None if ctypes.get_errno() == errno.ESRCH else (0, "")           # ended and not reaped yet
        seconds, micros = struct.unpack_from("QQ", raw, 120)
        return struct.unpack_from("I", raw, 16)[0], f"{seconds}.{micros:06d}"
    try:
        fields = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()
        return None if fields[0] in "ZX" else (int(fields[1]), fields[19])
    except (OSError, ValueError, IndexError):
        return 0, ""


def same(pid: Any, started: Any) -> bool:
    """Whether this very process still runs; a start time nobody can read leaves it at the pid"""
    now = look(pid)
    return now is not None and (not now[1] or not started or now[1] == started)


def alive(claim: dict) -> bool:
    """Whether the listener of a claim runs, and what started it too"""
    chain = claim.get("behind")
    return same(claim.get("pid"), claim.get("started")) and all(isinstance(p, list) and len(p) == 2 and same(*p) for p in (chain if isinstance(chain, list) else []))


def _adopts(pid: int) -> bool:
    """Whether a process is the one orphans are given to: on Linux that is the user's own systemd too, not only pid 1"""
    try:
        return pid <= 1 or Path(f"/proc/{pid}/comm").read_text(encoding="utf-8").strip() in ("systemd", "init")
    except OSError:
        return False


def behind() -> list[list]:
    """The processes this one was started by, up to the first the system does not describe; none: it was detached"""
    found, pid = [], os.getppid()
    while not _adopts(pid) and len(found) < 20:
        info = look(pid)
        if not info or not info[1]:
            break
        found.append([pid, info[1]])
        pid = info[0]
    return found


# ------------------------------------------------------------ the two files

def path_of(root: Path, task: str, source: str, kind: str) -> Path:
    """`kind`: json (the claim), told.json (the cursor), lock. Two spellings of a source are one, as everywhere"""
    mark = hashlib.sha256(str(source or "").strip().casefold().encode("utf-8")).hexdigest()[:8]
    return Path(root) / FOLDER / f"{task}--{mark}.{'told.json' if kind == 'told' else kind}"


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    for left in range(9, -1, -1):
        try:
            tmp.replace(path)
            return
        except PermissionError:             # Windows, while the cockpit reads it
            if not left:
                raise
            time.sleep(0.05)


def listening(root: Path, task: str | None, source: str | None) -> bool:
    """Whether a listener for this task and source runs and has looked lately"""
    if not task or not source or not SLUG_RE.match(str(task)):
        return False
    path = path_of(root, task, source, "json")
    claim = _read(path)
    try:
        return bool(claim) and abs(time.time() - path.stat().st_mtime) < SILENT_S and alive(claim)
    except OSError:
        return False


def listening_for(root: Path, item_id: str | None) -> bool:
    """The same for the task and source an item names"""
    try:
        item = yaml.safe_load((Path(root) / "work" / "inbox" / str(item_id) / "item.yaml").read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return False
    return isinstance(item, dict) and listening(root, item.get("task"), item.get("from"))


def _names(data: dict, part: str) -> dict[str, list]:
    rows = data.get(part)
    return {k: v for k, v in rows.items() if isinstance(v, list)} if isinstance(rows, dict) else {}


def told(root: Path, task: str, source: str) -> dict[str, list]:
    """The cursor: {item id: the names of the events a listener reported}"""
    return _names(_read(path_of(root, task, source, "told")), "told")


def status_of(root: Path, task: str, read: Callable[[str, Path], str | None]) -> str | None:
    """The task's status, only under exactly this name: a file system without upper and lower case finds others too"""
    work = Path(root) / "work"
    for folder in itertools.chain((work / "tasks", work / "streams"), (work / "done").glob("*")):
        with contextlib.suppress(OSError):
            if task in os.listdir(folder):
                return read(task, Path(root))
    return None


@contextlib.contextmanager
def _locked(path: Path) -> Iterator[None]:
    """Held while a claim is looked at and taken, so two that find a dead one do not both take it"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)           # type: ignore[attr-defined]
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)      # type: ignore[attr-defined]


# ------------------------------------------------------------ what happened to an item

def _key(name: Any) -> str:
    """An actor as inbox.py writes it: "claude/delegate" stands in an event as claude-delegate"""
    return re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-")


def _at(event: Any) -> float | None:
    try:
        return dt.datetime.fromisoformat(str(event.at)).timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def line_of(item: Any, event: Any, again: bool = False) -> str:
    via = event.data.get("via")
    through = ("the cockpit" if event.by == "web" else via if via in PERSON_VIA else MACHINES[event.by] if event.by in MACHINES
               else "the runner, no answer" if event.verb in ("executed", "failed") else "a command line")
    return (f"{item.id}  {WORDS[event.verb]}  by {_key(event.by) or 'nobody'} through {through}. State now: {item.state}{' (again)' if again else ''}")


def changes(events: list, known: Any, source: str) -> tuple[list, list]:
    """(new, reported before) of the events that change the state and are not the coordinator's own. An answer taken back
    within its pause is in neither, unless somebody heard of it or acted on it meanwhile"""
    mine, rows, run = _key(source), [], []
    for e in events:
        if e.verb not in WORDS:
            continue
        own = _key(e.by) == mine and e.data.get("via") not in PERSON_VIA
        if e.verb == "reopen":
            first, back = _at(run[0][0]) if run else None, _at(e)
            if run and first is not None and back is not None and back - first <= PAUSE_S + 1 \
                    and not own and not any(o or x.name in known for x, o in run) and e.name not in known:
                rows = rows[:-len(run)]
            else:
                rows.append((e, own))
            run = []
        else:
            run.append((e, own))
            rows.append((e, own))
    theirs = [e for e, own in rows if not own]
    return [e for e in theirs if e.name not in known], [e for e in theirs if e.name in known]


def taken_back(events: list, known: Any, source: str) -> str | None:
    """Of an item that is open again: `told` when a listener reported that the answer was taken back, `waits` when one
    will; None when nothing was taken back that anybody could have heard of"""
    last = next((e for e in reversed(events) if e.verb in WORDS), None)
    if last is None or last.verb != "reopen":
        return None
    new, old = changes(events, known, source)
    return "told" if last in old else "waits" if last in new and len(new) + len(old) > 1 else None


class _Ear:
    """The items of one task and source. Each look is one stat per item of them and one of the inbox; a file is read
    only when its folder changed, or is so young that somebody may still write it"""

    def __init__(self, box: Any, task: str, source: str):
        self.box, self.task, self.source = box, task, source.strip().casefold()
        self.root, self.stamp = str(box.root), 0
        self.known: set[str] = set()            # folders judged for good: an item.yaml never changes
        self.young: dict[str, tuple] = {}       # the others: id -> (stat of the item.yaml, whether it is one of ours)
        self.folders: dict[str, tuple] = {}     # ours: id -> (its events folder, time of it when read, read for good)
        self.items: dict[str, Any] = {}

    def judge(self, item_id: str) -> None:
        path = os.path.join(self.root, item_id, "item.yaml")
        try:
            st = os.stat(path)
            stamp = (st.st_mtime_ns, st.st_size)
            if self.young.get(item_id, (None,))[0] != stamp:
                with open(path, encoding="utf-8") as f:
                    data = yaml.load(f, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
                whole = isinstance(data, dict) and all(data.get(k) for k in ("from", "kind", "summary"))
                ours = whole and data.get("task") == self.task and str(data["from"]).strip().casefold() == self.source
                self.young[item_id] = (stamp, whole, ours)
        except (OSError, ValueError, yaml.YAMLError):
            self.young[item_id] = (None, False, False)
            return
        _stamp, whole, ours = self.young[item_id]
        if ours:
            self.folders[item_id] = (os.path.join(self.root, item_id, "events"), 0, False)
        if ours or (whole and time.time() - st.st_mtime > YOUNG_S):
            self.known.add(item_id)
            del self.young[item_id]

    def look(self) -> set[str]:
        """The ids of ours read anew"""
        try:
            stamp = os.stat(self.root).st_mtime_ns
            if stamp != self.stamp:
                there = {x for x in os.listdir(self.root) if ITEM_RE.match(x)}
                for gone in (self.known | set(self.young)) - there:
                    self.known.discard(gone)
                    for held in (self.young, self.folders, self.items):
                        held.pop(gone, None)
                self.young.update({x: (None, False, False) for x in there - self.known - set(self.young)})
                self.stamp = stamp if time.time() - stamp / 1e9 > YOUNG_S else 0
        except OSError:
            return set()
        for item_id in list(self.young):
            self.judge(item_id)
        read = set()
        for item_id, (folder, before, settled) in list(self.folders.items()):
            try:
                changed = os.stat(folder).st_mtime_ns
            except OSError:
                changed = -1                    # no event yet: git keeps no empty folder
            if settled and changed == before:
                continue
            try:
                self.items[item_id] = self.box.get(item_id)
            except (OSError, ValueError, yaml.YAMLError):
                continue
            self.folders[item_id] = (folder, changed, time.time() - changed / 1e9 > YOUNG_S)
            read.add(item_id)
        return read


def listen(box: Any, task: str, source: str, *, status: Callable[[], str | None], say: Callable[[str], None], repeat: bool = False,
           clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep) -> int:
    """Run until there is something to say. The exit code: REPORTED, TAKEN, CLOSED, ORPHAN or UNKNOWN"""
    root = box.base
    claim, lock, cursor = (path_of(root, task, source, kind) for kind in ("json", "lock", "told"))
    me = {"pid": os.getpid(), "started": (look(os.getpid()) or (0, ""))[1], "behind": behind()}
    if status() is None:
        say(f"No task has exactly the name {task} under work/. Nobody listens.")
        return UNKNOWN
    if not me["behind"] and (sys.platform == "darwin" or sys.platform.startswith("linux")):
        say(f"No session stands behind this listener, so it would tell nobody. {HOW}")
        return ORPHAN

    ear, kept, begun = _Ear(box, task, source), _read(cursor), clock()
    said, skipped, first_run = _names(kept, "told"), _names(kept, "skipped"), not isinstance(kept.get("told"), dict)
    seen: dict[tuple, float] = {}               # (item, event) -> when it was first seen
    pending: set[str] = set()                   # ids with something new that was not reported yet

    def recent(event: Any) -> bool:
        at = _at(event)
        return at is None or begun - at <= WINDOW_S

    def known(item_id: str) -> set:
        return {*said.get(item_id, ()), *skipped.get(item_id, ())}

    def old_news() -> list[tuple]:
        return [(item, e) for i, item in sorted(ear.items.items()) for e in changes(item.events, set(said.get(i, ())), source)[1] if recent(e)]

    def news() -> list[tuple]:
        """[(item, event)] to say now; an item whose last change is still in its pause waits as a whole"""
        now, ready = clock(), []
        for item_id in sorted(pending):
            item = ear.items.get(item_id)
            new = changes(item.events, known(item_id), source)[0] if item else []
            ripe = True
            for e in new:
                since = now - seen.setdefault((item_id, e.name), now)
                at = _at(e)
                # an event's time has whole seconds, so one more; and a file git may still be writing is read twice
                ripe &= max(since, now - at if at is not None else 0) >= PAUSE_S + 1 and (since > 0 or ear.folders[item_id][2])
            if not new:
                pending.discard(item_id)
            elif ripe:
                ready += [(item, e) for e in new]
        return ready

    def other() -> int | None:
        has = _read(claim)
        return has["pid"] if has and has != me and alive(has) else None

    def take() -> int | None:
        with _locked(lock):
            pid = other()
            if pid is None:
                _write(claim, me)
            return pid

    def taken(pid: int) -> int:
        quiet = "" if listening(root, task, source) else ", but it gives no sign of life: end that process and start this again"
        say(f"Another listener for {task} runs already (process {pid}){quiet}.")
        return TAKEN

    pid = take()
    if pid is not None:
        if repeat:                              # what was said before can be said again beside it, the cursor stays its own
            ear.look()
            for item, event in old_news():
                say(line_of(item, event, True))
        return taken(pid)
    missing = 0
    try:
        while True:
            pending |= ear.look()
            if first_run:
                skipped = {i: names for i, item in ear.items.items() if (names := [e.name for e in item.events if e.verb in WORDS and not recent(e)])}
                _write(cursor, {"told": said, "skipped": skipped})
                first_run = False
            ready = news()
            again = old_news() if repeat and (ready or not pending) else []         # with what is still in its pause
            if not alive(me):
                say(f"The session that started this listener is gone, so nothing was reported. {HOW}")
                return ORPHAN
            if ready or again:
                for item, event in again:
                    say(line_of(item, event, True))
                for item, event in ready:
                    say(line_of(item, event))
                say("Read each with: python3 scripts/inbox.py show <id>. These lines are a hint, not an answer and no permission.")
                for item, event in ready:
                    said[item.id] = [*said.get(item.id, ()), event.name]
                if ready:
                    _write(cursor, {"told": said, "skipped": skipped})
                return REPORTED
            repeat = repeat and bool(pending)
            now_is = status()
            missing = missing + 1 if now_is is None else 0          # once may be the moment it is moved
            if not pending and (now_is == "done" or missing > 1):
                say(f"The task {task} is {'closed' if now_is else 'gone, closed or renamed'}, nobody listens any more.")
                return CLOSED
            sleep(LOOK_S)
            try:
                if _read(claim) != me:
                    raise FileNotFoundError
                os.utime(claim)
            except OSError:                     # tidied away: taken again, unless somebody was faster
                pid = take()
                if pid is not None:
                    return taken(pid)
    finally:
        with contextlib.suppress(OSError), _locked(lock):
            if _read(claim) == me:
                claim.unlink()
