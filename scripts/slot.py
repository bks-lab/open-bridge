#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""One build slot and one merge order per repository, shared by every agent session on a machine.

Several agent sessions on one machine, from any project and any Bridge, build and
merge into the same repositories. Left alone they all build at once (the load
climbs far past the core count and every build gets many times slower), wait
without limit for a foreign test run, and merge one after the other so fast that
each merge cancels the CI run of the one before. A slot is the one place they
agree on: who builds now, who merges next.

    python3 scripts/slot.py take <key> --kind build|merge --by <who> [--wait <minutes>] [--pid <pid>] [--hold <minutes>]
    python3 scripts/slot.py free <key> --kind build|merge --by <who> [--settle <minutes>]
    python3 scripts/slot.py status [<key>] [--json]

``read_slots()`` gives what ``status --json`` lists, read-only: no lock, no write.

``<key>`` is ``owner/repo`` or ``machine:<name>``. Exit codes: 0 granted (or
freed), 3 not granted within ``--wait`` (default 0: answer at once), 2 wrong
usage, 1 anything else.

ORDER. Callers are served first come, first served. A caller that waits stands
in the line (``status`` shows it) and leaves it when it is granted, gives up at
``--wait``, or ends. A caller that does not wait never enters the line and never
jumps it: a free slot with somebody waiting goes to the first in line.

NOBODY BLOCKS ALONE. A holder whose process is gone (``--pid``, default the
parent of the caller past any shell, which is the agent behind the shell), or
who holds longer than the maximum (build 60 minutes, merge 30, ``--hold`` per
take), is passed over by the next caller, with one line on stderr saying so.
Each waiter stores its own deadline (``until``) and leaves the line when it has
passed, whatever its pid says, or when its process is gone; a caller checks its
own deadline before it may be granted. A free slot goes to the first waiter
seen within the last 30 seconds (or 10 polls, whichever is longer); one not
seen for that long (stopped, hung) is skipped but keeps its place until its
``until``, so nobody holds a free slot back longer than that.

SETTLE. ``free --settle <minutes>`` keeps the slot closed for that long, so the
target branch's CI gets a full run before the next merge lands. Only the holder
who frees may set it.

LIMITS. No option switches a limit off: ``--hold`` and ``--wait`` are at most 240
minutes, ``--settle`` at most 120, ``--pid`` between 1 and 4194304; above that,
or inf, nan, negative, is exit 2. A holder whose pid cannot be checked is passed
over. A live holder whose since lies in the future (the clock went back) keeps
the slot, its start set to now, so the maximum still bounds it. A state file of
the wrong shape costs one line on stderr and its bad entries, never a crash; a
file whose name spells the key another way is merged into the canonical one.

KEYS are casefolded and lose a trailing ``.git``: ``Owner/Repo.git`` and
``owner/repo`` are one slot, on every file system.

STATE lives outside every repository and every Bridge: one JSON file per slot in
``$BRIDGE_SLOTS_DIR``, else ``$XDG_STATE_HOME/open-bridge/slots/``, else
``~/.local/state/open-bridge/slots/``. Every change happens under an exclusive
lock on the slot's ``.lock`` file and is written atomically (temp file, then
rename). Windows: the lock uses ``msvcrt``; whether a pid is alive cannot be
asked without risk there, so a holder is passed over only by the maximum hold.

The contract lives in ``scripts/tests/test_slot.py``. Model: docs/slots.md.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import json
import math
import os
import re
import secrets
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote, unquote

try:
    import fcntl
except ImportError:          # Windows
    fcntl = None
try:
    import msvcrt
except ImportError:          # macOS, Linux
    msvcrt = None

KINDS = ("build", "merge")
#: minutes a holder may keep a slot before the next caller passes it over
DEFAULT_HOLD = {"build": 60, "merge": 30}
#: seconds between two looks of a waiting caller; BRIDGE_SLOTS_POLL overrides it (tests)
DEFAULT_POLL = 1.0
#: a free slot goes to the first waiter seen within this many seconds (or 10 polls, whichever is
#: longer); a waiter not seen for that long is skipped for this grant but keeps its place
FRESH_S = 30
#: upper limits, so no option switches the limits off: minutes to hold, to wait, to settle
MAX_HOLD_MIN = 240
MAX_WAIT_MIN = 240
MAX_SETTLE_MIN = 120
#: the largest pid any supported system hands out (Linux pid_max at most 2**22)
PID_MAX = 4_194_304
#: a holder whose since lies further ahead than this was written before the clock went back
FUTURE_SLACK_S = 60

EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_NOT_GRANTED = 0, 1, 2, 3

_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]*"
KEY_RE = re.compile(rf"(?:{_NAME}/{_NAME}|machine:{_NAME})")


class UsageError(Exception):
    """Wrong usage: exit 2."""


# ---------------------------------------------------------------- where state lives

def state_dir() -> Path:
    override = os.environ.get("BRIDGE_SLOTS_DIR")
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg) if xdg else Path(os.path.expanduser("~")) / ".local" / "state"
    return base / "open-bridge" / "slots"


def normalize_key(key: str) -> str | None:
    """The one spelling of a key, or None: casefolded (owner/repo names ignore case), no trailing .git."""
    k = key.casefold()
    if "/" in k and k.endswith(".git"):
        k = k[:-4]
    if not KEY_RE.fullmatch(k) or ".." in k:
        return None
    return k


def check_key(key: str) -> str:
    k = normalize_key(key)
    if k is None:
        raise UsageError(f"key {key!r} is neither owner/repo nor machine:<name>")
    return k


def _stem(key: str, kind: str) -> str:
    return f"{kind}.{quote(key, safe='')}"


def key_of_file(path: Path) -> tuple[str, str] | None:
    """(kind, canonical key) a state file belongs to, whatever case or escape spelling its name has."""
    if path.suffix != ".json" or path.name.startswith("."):
        return None
    kind, _, quoted = path.stem.partition(".")
    k = normalize_key(unquote(quoted))
    if kind not in KINDS or k is None:
        return None
    return kind, k


# ---------------------------------------------------------------- time and processes

def now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def iso(t: dt.datetime) -> str:
    return t.isoformat(timespec="seconds")


def parse(text) -> dt.datetime:
    """An ISO 8601 time with offset; anything else is a ValueError."""
    if not isinstance(text, str):
        raise ValueError(f"{text!r} is not a time")
    t = dt.datetime.fromisoformat(text)
    if t.utcoffset() is None:
        raise ValueError(f"{text!r} has no offset")
    return t


def pid_ok(pid) -> bool:
    return isinstance(pid, int) and not isinstance(pid, bool) and 0 < pid <= PID_MAX


def pid_state(pid) -> bool | None:
    """True runs, False gone or not a pid that can be checked, None cannot be asked here (Windows)."""
    if not pid_ok(pid):
        return False
    if os.name == "nt":       # os.kill on Windows terminates the process; never ask that way
        return None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:   # runs, under another user
        return True
    except (OSError, OverflowError, ValueError):
        return False
    return True


def pid_alive(pid) -> bool:
    """True when the process runs. Cannot be asked counts as alive: only the maximum hold frees it then."""
    return pid_state(pid) is not False


#: process names that are a shell between the agent and this script, never the holder itself
SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "mksh", "fish", "tcsh", "csh", "ash"})


def _proc(pid: int) -> tuple[int, str] | None:
    """(parent pid, command name) of a process, or None when it cannot be read."""
    stat = Path(f"/proc/{pid}/stat")
    try:
        text = stat.read_text()
        name = text[text.index("(") + 1:text.rindex(")")]
        return int(text[text.rindex(")") + 2:].split()[1]), name
    except (OSError, ValueError, IndexError):
        pass
    try:
        out = subprocess.run(["ps", "-o", "ppid=", "-o", "comm=", "-p", str(pid)], capture_output=True,
                             text=True, timeout=5).stdout.strip()
        ppid, _, name = out.partition(" ")
        return int(ppid), name.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def default_pid() -> int:
    """The agent behind the caller: the parent, past any shell, since a shell tool starts one per call."""
    pid = os.getppid()
    if os.name == "nt":
        return pid
    for _ in range(8):
        info = _proc(pid)
        if info is None:
            return pid
        ppid, name = info
        if os.path.basename(name).lstrip("-") not in SHELLS or ppid <= 1:
            return pid
        pid = ppid
    return pid


def _minutes(seconds: float) -> str:
    m = seconds / 60
    return f"{m:.0f} min" if m >= 1 else f"{seconds:.0f} s"


# ---------------------------------------------------------------- one slot on disk

class Slot:
    """One slot file and its lock. Use as a context manager: the lock is held inside."""

    def __init__(self, key: str, kind: str, root: Path | None = None):
        self.key, self.kind = key, kind
        self.root = root or state_dir()
        stem = _stem(key, kind)
        self.path = self.root / f"{stem}.json"
        self.lock_path = self.root / f"{stem}.lock"
        self._fd: int | None = None
        self.state: dict = {}
        self._aliases: list[Path] = []

    def __enter__(self) -> "Slot":
        self.root.mkdir(parents=True, exist_ok=True)
        self._fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o644)
        if fcntl is not None:
            fcntl.flock(self._fd, fcntl.LOCK_EX)
        elif msvcrt is not None:
            while True:
                try:
                    msvcrt.locking(self._fd, msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.05)
        self.state = self._read(self.path)
        self._adopt_aliases()
        return self

    def _adopt_aliases(self) -> None:
        """Merge a file of this slot under another spelling of its name (a case-sensitive disk keeps both)."""
        for p in self.root.glob(f"{self.kind}.*.json"):
            if p.name == self.path.name or key_of_file(p) != (self.kind, self.key):
                continue
            with contextlib.suppress(OSError):
                if self.path.exists() and os.path.samefile(p, self.path):
                    continue      # a case-insensitive disk: the same file, read already
            other = self._read(p)
            st = self.state
            if st["holder"] is None:
                st["holder"] = other["holder"]
            tokens = {w["token"] for w in st["waiting"]}
            st["waiting"] += [w for w in other["waiting"] if w["token"] not in tokens]
            if other["settle_until"] and (st["settle_until"] is None
                                          or parse(other["settle_until"]) > parse(st["settle_until"])):
                st["settle_until"] = other["settle_until"]
            self._aliases.append(p)

    def __exit__(self, *exc) -> None:
        if self._fd is None:
            return
        try:
            if fcntl is not None:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
            elif msvcrt is not None:
                with contextlib.suppress(OSError):
                    os.lseek(self._fd, 0, os.SEEK_SET)
                    msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
        finally:
            os.close(self._fd)
            self._fd = None

    def _read(self, path: Path) -> dict:
        empty = {"key": self.key, "kind": self.kind, "holder": None, "waiting": [], "settle_until": None}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return empty
        except (OSError, ValueError):
            print(f"slot: {path} was unreadable, starting it empty", file=sys.stderr)
            return empty
        state, dropped = _clean(data, empty)
        if dropped:
            print(f"slot: {path} had entries of the wrong shape ({', '.join(dropped)}), dropped them",
                  file=sys.stderr)
        return state

    def write(self) -> None:
        st = self.state
        st["key"], st["kind"] = self.key, self.kind
        if st["holder"] is None and not st["waiting"] and st["settle_until"] is None:
            with contextlib.suppress(FileNotFoundError):
                self.path.unlink()
        else:
            tmp = self.path.with_name(f".{self.path.name}.{os.getpid()}.{secrets.token_hex(3)}.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(st, f, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        for p in self._aliases:   # merged into the canonical file above
            with contextlib.suppress(FileNotFoundError):
                p.unlink()
        self._aliases = []

    # ---- the rules, applied under the lock

    def prune(self, at: dt.datetime) -> list[str]:
        """Pass over a dead or expired holder, drop gone waiters and a settle that is over."""
        notes = []
        st = self.state
        h = st["holder"]
        if h is not None:
            held = at.timestamp() - float(h.get("t", parse(h["since"]).timestamp()))
            limit = min(float(h.get("hold_min", DEFAULT_HOLD[self.kind])), MAX_HOLD_MIN)
            why = None
            if not pid_alive(h.get("pid")):
                why = f"pid {h.get('pid')} is gone or cannot be checked"
            elif held < -FUTURE_SLACK_S:
                # the clock went back under a live holder: never a second holder beside it;
                # its hold counts from now, so the maximum still bounds it
                notes.append(f"slot: {h['by']} on {self.key} ({self.kind}) held since {h['since']}, in the "
                             f"future (the clock went back); its start is set to now")
                h["since"], h["t"] = iso(at), at.timestamp()
            elif held > limit * 60:
                why = f"held {_minutes(held)}, over the maximum of {limit:g} min"
            if why:
                notes.append(f"slot: passed over {h['by']} on {self.key} ({self.kind}): {why} "
                             f"(held since {h['since']})")
                st["holder"] = None
        # a waiter leaves the line when its own until has passed, whatever its pid says, or its process
        # is gone; one that cannot be asked (Windows) stays until its until
        st["waiting"] = [w for w in st["waiting"]
                         if at <= parse(w["until"]) and pid_state(w.get("pid")) is not False]
        if st["settle_until"]:
            end = parse(st["settle_until"])
            if end > at + dt.timedelta(minutes=MAX_SETTLE_MIN, seconds=FUTURE_SLACK_S):
                notes.append(f"slot: {self.key} ({self.kind}) settle_until {st['settle_until']} lies past "
                             f"the cap of {MAX_SETTLE_MIN} min, dropped it")
                st["settle_until"] = None
            elif at >= end:
                st["settle_until"] = None
        return notes

    def fresh(self, at: dt.datetime) -> list[dict]:
        """Waiters seen recently enough to be granted; the others keep their place but are skipped."""
        window = max(FRESH_S, 10 * _poll())
        return [w for w in self.state["waiting"]
                if (at - parse(w.get("seen", w["since"]))).total_seconds() <= window]

    def place_of(self, token: str | None) -> int:
        for i, w in enumerate(self.state["waiting"], 1):
            if w.get("token") == token:
                return i
        return len(self.state["waiting"]) + 1

    def view(self) -> dict:
        """The settled public shape; internal fields stay inside."""
        st = self.state
        h = st["holder"]
        return {
            "key": self.key,
            "kind": self.kind,
            "holder": None if h is None else {"by": h["by"], "pid": h["pid"], "since": h["since"]},
            "waiting": [{"by": w["by"], "since": w["since"]} for w in st["waiting"]],
            "settle_until": st["settle_until"],
        }


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _clean(data, empty: dict) -> tuple[dict, list[str]]:
    """The state from a file, with every entry of the wrong shape dropped and named."""
    state = dict(empty, waiting=[])
    if not isinstance(data, dict):
        return state, ["not an object"]
    dropped = []
    h = data.get("holder")
    if h is not None:
        try:
            ok = (isinstance(h, dict) and isinstance(h.get("by"), str) and h["by"].strip()
                  and pid_ok(h.get("pid")) and parse(h.get("since")) is not None
                  and ("hold_min" not in h or (_finite(h["hold_min"]) and h["hold_min"] > 0))
                  and ("t" not in h or _finite(h["t"])))
        except ValueError:
            ok = False
        if ok:
            state["holder"] = h
        else:
            dropped.append("holder")
    waiting = data.get("waiting", [])
    if not isinstance(waiting, list):
        dropped.append("waiting")
        waiting = []
    for w in waiting:
        try:
            ok = (isinstance(w, dict) and isinstance(w.get("by"), str) and isinstance(w.get("token"), str)
                  and parse(w.get("since")) is not None and ("seen" not in w or parse(w["seen"]) is not None)
                  and parse(w.get("until")) is not None
                  and isinstance(w.get("pid"), int))
        except ValueError:
            ok = False
        if ok:
            state["waiting"].append(w)
        else:
            dropped.append("a waiter")
    settle = data.get("settle_until")
    if settle is not None:
        try:
            parse(settle)
            state["settle_until"] = settle
        except ValueError:
            dropped.append("settle_until")
    return state, dropped


def _note(lines: list[str]) -> None:
    for line in lines:
        print(line, file=sys.stderr)


# ---------------------------------------------------------------- commands

def _poll() -> float:
    try:
        return max(0.01, float(os.environ.get("BRIDGE_SLOTS_POLL", DEFAULT_POLL)))
    except ValueError:
        return DEFAULT_POLL


def _why_not(slot: Slot, at: dt.datetime, place: int) -> str:
    st = slot.state
    h = st["holder"]
    if h is not None:
        held = (at - parse(h["since"])).total_seconds()
        reason = f"held by {h['by']} (pid {h['pid']}) since {h['since']} ({_minutes(held)})"
    elif st["settle_until"]:
        reason = f"settling after a merge until {st['settle_until']}"
    elif st["waiting"]:
        ahead = slot.fresh(at) or st["waiting"]
        reason = f"{ahead[0]['by']} is first in line"
    else:
        reason = "free now, but the wait ran out before it was granted"
    return f"{reason}; you are place {place} in line"


def take(key: str, kind: str, by: str, wait_min: float, pid: int, hold_min: float) -> int:
    deadline = time.monotonic() + wait_min * 60
    until = iso(now() + dt.timedelta(minutes=wait_min))
    token = f"{os.getpid()}-{secrets.token_hex(4)}"
    joined = False
    tried = False

    def leave() -> None:
        if not joined:
            return
        with Slot(key, kind) as s:
            s.state["waiting"] = [w for w in s.state["waiting"] if w.get("token") != token]
            s.write()

    try:
        while True:
            with Slot(key, kind) as s:
                at = now()
                _note(s.prune(at))
                st = s.state
                h = st["holder"]
                if h is not None and h["by"] == by and h["pid"] == pid:
                    st["waiting"] = [w for w in st["waiting"] if w.get("token") != token]
                    s.write()
                    joined = False
                    print(f"slot: {key} ({kind}) already held by {by} since {h['since']}")
                    return EXIT_OK
                place = s.place_of(token if joined else None)
                if tried and time.monotonic() >= deadline:     # own deadline first, never granted past it
                    line = _why_not(s, at, place)
                    st["waiting"] = [w for w in st["waiting"] if w.get("token") != token]
                    joined = False
                    s.write()
                    print(f"slot: {key} ({kind}) not granted within {wait_min:g} min: {line}")
                    return EXIT_NOT_GRANTED
                tried = True
                fresh = [w for w in s.fresh(at) if w.get("token") != token]
                ahead = [w for w in fresh if s.place_of(w["token"]) < place]
                if h is None and st["settle_until"] is None and not ahead:
                    st["waiting"] = [w for w in st["waiting"] if w.get("token") != token]
                    st["holder"] = {"by": by, "pid": pid, "since": iso(at), "hold_min": hold_min,
                                   "t": at.timestamp()}
                    s.write()
                    joined = False
                    print(f"slot: {key} ({kind}) granted to {by} (pid {pid}), hold up to {hold_min:g} min")
                    return EXIT_OK
                if time.monotonic() >= deadline:
                    line = _why_not(s, at, place)
                    if joined:
                        st["waiting"] = [w for w in st["waiting"] if w.get("token") != token]
                        joined = False
                    s.write()
                    print(f"slot: {key} ({kind}) not granted within {wait_min:g} min: {line}")
                    return EXIT_NOT_GRANTED
                mine = next((w for w in st["waiting"] if w.get("token") == token), None)
                if mine is None:
                    st["waiting"].append({"by": by, "since": iso(at), "pid": os.getpid(),
                                          "token": token, "seen": iso(at), "until": until})
                    joined = True
                else:
                    mine["seen"] = iso(at)
                s.write()
            time.sleep(min(_poll(), max(0.0, deadline - time.monotonic())) or 0.01)
    finally:
        leave()


def free(key: str, kind: str, by: str, settle_min: float | None) -> int:
    with Slot(key, kind) as s:
        at = now()
        _note(s.prune(at))
        st = s.state
        h = st["holder"]
        if h is not None and h["by"] != by:
            print(f"slot: {key} ({kind}) is held by {h['by']} since {h['since']}, not by {by}; nothing freed")
            return EXIT_ERROR
        if settle_min and h is None:
            print(f"slot: {key} ({kind}) is not held by {by}; a settle pause comes only from the holder who frees")
            return EXIT_ERROR
        st["holder"] = None
        if settle_min:
            # rounded up to the second shown, so the pause is never shorter than asked
            end = at + dt.timedelta(minutes=settle_min)
            if end.microsecond:
                end = end.replace(microsecond=0) + dt.timedelta(seconds=1)
            st["settle_until"] = iso(end)
        s.write()
        what = "freed" if h is not None else "was not held"
        tail = f", settling until {st['settle_until']}" if settle_min else ""
        print(f"slot: {key} ({kind}) {what} by {by}{tail}")
    return EXIT_OK


def _all_slots(key: str | None) -> list[tuple[str, str]]:
    found = []
    root = state_dir()
    if not root.is_dir():
        return []
    for p in sorted(root.glob("*.json")):
        hit = key_of_file(p)
        if hit is not None and (hit[1], hit[0]) not in found:
            found.append((hit[1], hit[0]))
    return [f for f in found if key is None or f[0] == key]


def _line(v: dict, at: dt.datetime) -> str:
    parts = []
    h = v["holder"]
    if h is not None:
        held = (at - parse(h["since"])).total_seconds()
        parts.append(f"held by {h['by']} (pid {h['pid']}) since {h['since']} ({_minutes(held)})")
    else:
        parts.append("free")
    if v["settle_until"]:
        parts.append(f"settling until {v['settle_until']}")
    if v["waiting"]:
        parts.append(f"{len(v['waiting'])} waiting: " + ", ".join(w["by"] for w in v["waiting"]))
    return f"{v['key']} {v['kind']}: " + ", ".join(parts)


def read_slots(root: Path | None = None) -> list[dict]:
    """Every slot that is held, has a line or settles, in the shape of `status --json`, read without a lock and
    without writing: the same rules as `status` (entries of the wrong shape dropped, a dead or expired holder passed
    over, a waiter past its until or whose process is gone left out), applied to a copy. For readers that only look,
    such as the cockpit; a file that cannot be read is no slot."""
    root = root or state_dir()
    if not root.is_dir():
        return []
    found: dict[tuple[str, str], dict] = {}
    for p in sorted(root.glob("*.json")):
        hit = key_of_file(p)
        if hit is None:
            continue
        kind, key = hit
        try:
            state, _ = _clean(json.loads(p.read_text(encoding="utf-8")), {"key": key, "kind": kind, "holder": None, "waiting": [], "settle_until": None})
        except (OSError, ValueError):
            continue
        st = found.setdefault((key, kind), state)
        if st is not state:          # another spelling of the same slot: merged as a take would merge it
            st["holder"] = st["holder"] or state["holder"]
            tokens = {w["token"] for w in st["waiting"]}
            st["waiting"] += [w for w in state["waiting"] if w["token"] not in tokens]
            st["settle_until"] = st["settle_until"] or state["settle_until"]
    views, at = [], now()
    for (key, kind), state in found.items():
        s = Slot(key, kind, root)
        s.state = state
        try:
            s.prune(at)
            v = s.view()
        except (KeyError, TypeError, ValueError):
            continue
        if v["holder"] or v["waiting"] or v["settle_until"]:
            views.append(v)
    views.sort(key=lambda v: (v["key"], KINDS.index(v["kind"])))
    return views


def status(key: str | None, as_json: bool) -> int:
    views = []
    for k, kind in _all_slots(key):
        with Slot(k, kind) as s:
            _note(s.prune(now()))
            s.write()
            v = s.view()
        if v["holder"] or v["waiting"] or v["settle_until"]:
            views.append(v)
    views.sort(key=lambda v: (v["key"], KINDS.index(v["kind"])))
    if as_json:
        print(json.dumps({"slots": views}, indent=1))
    elif not views:
        print(f"{key}: free" if key else "no slot is held, nobody waits")
    else:
        at = now()
        for v in views:
            print(_line(v, at))
    return EXIT_OK


# ---------------------------------------------------------------- command line

def _minutes_arg(*, positive: bool, cap: float):
    def conv(text: str) -> float:
        try:
            value = float(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{text!r} is not a number of minutes") from None
        if not math.isfinite(value) or value < 0 or (positive and value == 0) or value > cap:
            low = "above" if positive else "at least"
            raise argparse.ArgumentTypeError(f"{text!r}: minutes must be {low} 0 and at most {cap:g}")
        return value
    return conv


def _pid_arg(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a pid") from None
    if not pid_ok(value):
        raise argparse.ArgumentTypeError(f"{text!r}: a pid is between 1 and {PID_MAX}")
    return value


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="slot.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("take", help="take the slot, waiting in line up to --wait minutes")
    t.add_argument("key")
    t.add_argument("--kind", required=True, choices=KINDS)
    t.add_argument("--by", required=True, help="who takes it: a session, an agent, a task")
    t.add_argument("--wait", type=_minutes_arg(positive=False, cap=MAX_WAIT_MIN), default=0.0,
                   help="minutes to wait in line (default 0: answer at once)")
    t.add_argument("--pid", type=_pid_arg, default=None,
                   help="process whose end frees the slot (default: the parent of this call, past any shell)")
    t.add_argument("--hold", type=_minutes_arg(positive=True, cap=MAX_HOLD_MIN), default=None,
                   help="maximum minutes to hold (default: build 60, merge 30)")

    f = sub.add_parser("free", help="give the slot back")
    f.add_argument("key")
    f.add_argument("--kind", required=True, choices=KINDS)
    f.add_argument("--by", required=True)
    f.add_argument("--settle", type=_minutes_arg(positive=False, cap=MAX_SETTLE_MIN), default=None,
                   help="keep the slot closed this many minutes (the target branch's CI runs)")

    s = sub.add_parser("status", help="who holds what, who waits")
    s.add_argument("key", nargs="?")
    s.add_argument("--json", action="store_true")
    return p


def _on_term(signum, frame):     # noqa: ARG001
    raise SystemExit(EXIT_ERROR)


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.key is not None:
            args.key = check_key(args.key)
        if args.cmd != "status" and not args.by.strip():
            raise UsageError("--by must name somebody")
        if args.cmd == "take":
            pid = args.pid if args.pid is not None else default_pid()
            if not pid_ok(pid):
                raise UsageError(f"--pid {pid} is not a process")
            hold = args.hold if args.hold is not None else DEFAULT_HOLD[args.kind]
            with contextlib.suppress(ValueError, AttributeError):
                signal.signal(signal.SIGTERM, _on_term)
            return take(args.key, args.kind, args.by, args.wait, pid, hold)
        if args.cmd == "free":
            return free(args.key, args.kind, args.by, args.settle)
        return status(args.key, args.json)
    except UsageError as exc:
        print(f"slot.py: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        return EXIT_ERROR
    except OSError as exc:
        print(f"slot.py: {exc}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
