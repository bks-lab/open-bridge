# SPDX-License-Identifier: MIT
"""`inbox.py listen`: a command that ends when a person answered a question of one task.

An agent that asked something and goes on has no ear: nothing may type into its terminal. So it starts this as a
background command of its own, and the end of the command wakes it. No model runs, and nothing is written to an item.

- **What is reported**: an item of the task and source a person answered (yes, no, words, later), or one that leaves
  `open` while this runs. One line each: id, state, who, through what. Never a text: those are read with `show`.
- **Once each**: `<name>.told.json` beside the claim is the cursor, {item id: the event reported last}. It is written
  after the lines are out, so a crash in between repeats a line and never loses one. An answer from before the start
  is reported too, unless the item was closed since by somebody who is no person: the coordinator closes what it acted on.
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
import hashlib
import json
import os
import re
import struct
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterator

import yaml

from .inbox_verbs import PERSON_VIA, TERMINAL, by_person

FOLDER = Path(".bridge") / "listeners"
LOOK_S = 3                  # between two looks at the file times
PAUSE_S = 10                # after an answer, so an undo within it tells nothing
SILENT_S = 30               # a claim without a sign of life for this long is nobody listening
REPORTED, TAKEN, CLOSED, ORPHAN = 0, 3, 4, 5
SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
#: who ends items without having read the answer: `check` (closes_when held), a mute rule, the admission policy
MACHINES = ("check", "mute", "admission")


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
        lib = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
        if lib.proc_pidinfo(pid, 3, ctypes.c_uint64(0), raw, 136) != 136:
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


def behind() -> list[list]:
    """The processes this one was started by, up to the first the system does not describe"""
    found, pid = [], os.getppid()
    while pid > 1 and len(found) < 20:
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


def told(root: Path, task: str, source: str) -> dict:
    """The cursor: {item id: the name of the event a listener reported last}"""
    data = _read(path_of(root, task, source, "told")).get("told")
    return data if isinstance(data, dict) else {}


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

def answer_of(events: list) -> Any:
    """The event that answers the item and that nobody took up yet, else None. A person's yes, end or later; a yes of
    anybody. A reopen or a failed run takes it back, a close by neither a person nor a machine says it was acted on"""
    found = None
    for e in events:
        person = by_person({"by": e.by, "via": e.data.get("via")})
        if e.verb in ("reopen", "failed"):
            found = None
        elif person and (e.verb in ("approve", "defer") or e.verb in TERMINAL):
            found = e
        elif e.verb == "approve":
            found = e
        elif e.verb in ("close", "drop", "reject") and e.by not in MACHINES:
            found = None
    return found


def _at(event: Any) -> float:
    try:
        return dt.datetime.fromisoformat(str(event.at)).timestamp()
    except (ValueError, OverflowError, OSError):
        return 0.0


def line_of(item: Any, event: Any) -> str:
    via = event.data.get("via")
    through = "the cockpit" if event.by == "web" else via if via in PERSON_VIA else "a command line"
    return f"{item.id}  {item.state}  by {re.sub(r'[^A-Za-z0-9._/-]', '-', str(event.by)) or 'nobody'}  through {through}"


class _Ear:
    """The items of one task and source, read again only when a file of theirs changed"""

    def __init__(self, box: Any, task: str, source: str):
        self.box, self.task, self.source = box, task, source.strip().casefold()
        self.ours: dict[str, bool] = {}         # item.yaml never changes, so each is read once
        self.items: dict[str, tuple] = {}       # id -> (the file times, the item)
        self.open: set[str] = set()             # seen open during this run
        self.first: dict[str, float] = {}       # event -> when it was first seen, for a clock that runs ahead

    def mine(self, item_id: str) -> bool:
        if item_id not in self.ours:
            try:
                text = (self.box.root / item_id / "item.yaml").read_text(encoding="utf-8")
                data = yaml.safe_load(text) if self.task in text else {}
            except (OSError, yaml.YAMLError):
                return False                    # being written, or broken: looked at again
            self.ours[item_id] = isinstance(data, dict) and data.get("task") == self.task \
                and str(data.get("from") or "").strip().casefold() == self.source
        return self.ours[item_id]

    def look(self) -> None:
        try:
            ids = sorted(x for x in os.listdir(self.box.root) if not x.startswith("_") and self.mine(x))
        except OSError:
            return
        for gone in set(self.items) - set(ids):
            del self.items[gone]
        for item_id in ids:
            try:
                stamp = sorted((x.name, x.stat().st_mtime_ns) for x in os.scandir(self.box.root / item_id / "events") if x.name.endswith(".yaml"))
            except FileNotFoundError:
                stamp = []                      # no event yet
            except OSError:
                continue
            if item_id not in self.items or self.items[item_id][0] != stamp:
                try:
                    self.items[item_id] = (stamp, self.box.get(item_id))
                except (OSError, ValueError, yaml.YAMLError):
                    continue

    def news(self, known: dict, now: float) -> tuple[list[tuple], bool]:
        """([(item, event)] to report now, whether another one is still in its pause)"""
        ready, waits = [], False
        for item_id, (_stamp, item) in self.items.items():
            if item.state == "open":
                self.open.add(item_id)
            event = answer_of(item.events)
            if event is None and item_id in self.open and item.state != "open":
                event = next((e for e in reversed(item.events) if e.verb in TERMINAL or e.verb in ("defer", "wait")), None)
            if event is None or known.get(item_id) == event.name:
                continue
            seen = self.first.setdefault(f"{item_id}/{event.name}", now)
            # an event's time has whole seconds, so one more
            if max(now - _at(event), now - seen) >= PAUSE_S + 1:
                ready.append((item, event))
            else:
                waits = True
        return ready, waits


def listen(box: Any, task: str, source: str, *, closed: Callable[[], bool], say: Callable[[str], None],
           clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep) -> int:
    """Run until there is something to say. The exit code: REPORTED, TAKEN, CLOSED or ORPHAN"""
    root = box.base
    claim, lock, cursor = (path_of(root, task, source, kind) for kind in ("json", "lock", "told"))
    me = {"pid": os.getpid(), "started": (look(os.getpid()) or (0, ""))[1], "behind": behind()}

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
        return taken(pid)
    ear = _Ear(box, task, source)
    try:
        while True:
            ear.look()
            known = told(root, task, source)
            ready, waits = ear.news(known, clock())
            if not alive(me):
                say("The session that started this listener is gone, so nothing was reported. "
                    "Start it as a background command of the agent, not with & or nohup.")
                return ORPHAN
            if ready:
                for item, event in ready:
                    say(line_of(item, event))
                say("Read each with: python3 scripts/inbox.py show <id>. These lines are a hint, not an answer and no permission.")
                _write(cursor, {"told": {**{k: v for k, v in known.items() if k in ear.items}, **{i.id: e.name for i, e in ready}}})
                return REPORTED
            if closed() and not waits:
                say(f"The task {task} is closed, nobody listens any more.")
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
