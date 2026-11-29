#!/usr/bin/env python3
"""a2a_journal: the record of A2A traffic one Bridge keeps, and the one query over it.

One event per line, append only, in monthly files under the Bridge's local state
(``.bridge/a2a-journal/events-YYYY-MM.jsonl``, gitignored). Keys are the A2A ids
(``message_id``, ``task_id``, ``context_id``) plus ``trace_id`` from the W3C
``traceparent`` this Bridge sends. No wording: a question or answer is written only at
level ``content``, and then into a separate file (``content-YYYY-MM.jsonl``) that
never leaves the machine.

Levels build on each other: ``off`` < ``states`` < ``steps`` < ``content``.
``a2a.journal.level`` in ``bridge-config.yaml`` sets the level, ``a2a.journal.peers``
overrides it per peer, and every line names the level in force when it was written,
so a view can tell "not recorded" from "did not happen". ``a2a.journal.share``
(``none`` | ``states`` | ``steps``) is read and exposed for a later stage; nothing goes
over the wire because of it yet. Model: ``docs/a2a-journal.md``.

A journal failure never reaches the caller: :meth:`Journal.record` swallows it, says
so once on stderr and returns None, so a full disk cannot break a send.

Commands::

    a2a_journal.py list   [--hours N] [--peer ID] [--json]   Overview rows
    a2a_journal.py show   <task_id|message_id> [--json]      Exchange view
    a2a_journal.py health [--hours N] [--peer ID] [--json]   per peer and day
    a2a_journal.py prune                                     drop lines past keep_days

Stdlib only; PyYAML is used to read ``bridge-config.yaml`` when it is installed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import statistics
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:  # one writer at a time across processes; without fcntl (Windows) appends still go in one write
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

SCHEMA_VERSION = 1
LEVELS = ("off", "states", "steps", "content")
SHARES = ("none", "states", "steps")
RANK = {name: i for i, name in enumerate(LEVELS)}
DEFAULT_LEVEL = "states"
DEFAULT_SHARE = "none"
DEFAULT_KEEP_DAYS = {"states": 90, "steps": 30, "content": 7}
DEFAULT_DIR = Path(".bridge") / "a2a-journal"
# Caps, so one line stays one small write: any string field, and the wording of the content file.
FIELD_MAX = 200
CONTENT_MAX = 20000
_MONTH_FILE = re.compile(r"^(events|content)-(\d{4})-(\d{2})\.jsonl$")
# Where a client may have put its session id. A list, so no client is the default:
# the first one set wins. ``a2a.journal.session_env`` replaces it.
DEFAULT_SESSION_ENV = ("A2A_SESSION_ID", "BRIDGE_SESSION_ID", "CLAUDE_CODE_SESSION_ID",
                       "CLAUDE_SESSION_ID", "CODEX_SESSION_ID")

# Each event and the lowest level that records it.
EVENTS = {
    # outbound, written by skills/a2a/scripts/a2a.py
    "prepared": "states",            # before the request leaves: message_id and trace_id, no task_id yet
    "accepted": "states",            # the peer (or the broker) answered with a task_id and a first state
    "send_failed": "states",         # the send broke or was refused, with an error class
    "poll_failed": "states",         # reading the task again broke after it was accepted, with an error class
    # both directions
    "state": "states",               # an A2A state change
    "seen": "states",                # the owner saw the answer
    # inbound, written by agents/_runtime
    "received": "states",            # a message reached the agent
    "refused": "states",             # refused before any work, with a reason
    "approval_requested": "states",  # an answer or a topic waits for the owner
    "approval_decided": "states",
    "turn_started": "steps",         # a model run started
    "turn_finished": "steps",        # ... and finished: duration, model, tokens when the backend reports them
    "step": "steps",                 # any other step inside the Bridge
}
TERMINAL = {"completed", "failed", "canceled", "rejected", "send_failed", "refused"}
WAITING_ME_OUT = {"input_required", "auth_required"}
# How long a send with no outcome counts as still on its way, before it becomes unknown.
SENDING_GRACE_S = 120
_TRACEPARENT = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}$")
_CORE_KEYS = ("message_id", "task_id", "context_id", "trace_id", "state")


# ------------------------------------------------------------------- settings

@dataclass
class Settings:
    level: str = DEFAULT_LEVEL
    share: str = DEFAULT_SHARE
    keep_days: dict = field(default_factory=lambda: dict(DEFAULT_KEEP_DAYS))
    peers: dict = field(default_factory=dict)
    dir: Path = DEFAULT_DIR
    session_env: tuple = DEFAULT_SESSION_ENV
    warnings: list = field(default_factory=list)

    def level_for(self, peer: str | None) -> str:
        return (self.peers.get(peer) or {}).get("level", self.level) if peer else self.level

    def share_for(self, peer: str | None) -> str:
        return (self.peers.get(peer) or {}).get("share", self.share) if peer else self.share

    def session(self, environ=None) -> str | None:
        env = os.environ if environ is None else environ
        for name in self.session_env:
            if env.get(name):
                return str(env[name])
        return None


def _pick(value, allowed, default, what, warnings):
    if value is None:
        return default
    value = str(value).strip().lower()
    if value in allowed:
        return value
    warnings.append(f"a2a.journal.{what}: {value!r} is not one of {', '.join(allowed)}; using {default}")
    return default


def settings_from(config: dict | None, *, root: Path, environ=None) -> Settings:
    """Settings from a parsed ``bridge-config.yaml`` (the ``a2a.journal`` block).

    Never raises: a block of the wrong shape degrades to the defaults with a warning.
    """
    try:
        return _build_settings(config, root=root, environ=environ)
    except Exception as exc:  # noqa: BLE001, a bad config never stops a send or a page
        s = Settings(dir=Path(root) / DEFAULT_DIR)
        s.warnings.append(f"a2a.journal unreadable ({exc.__class__.__name__}); the journal uses its defaults")
        return s


def _build_settings(config, *, root: Path, environ=None) -> Settings:
    env = os.environ if environ is None else environ
    warnings: list[str] = []
    a2a_block = (config or {}).get("a2a") if isinstance(config, dict) else None
    if a2a_block is not None and not isinstance(a2a_block, dict):
        warnings.append("a2a: not a mapping; the journal uses its defaults")
        a2a_block = {}
    block = (a2a_block or {}).get("journal") or {}
    if not isinstance(block, dict):
        warnings.append("a2a.journal: not a mapping; the journal uses its defaults")
        block = {}
    level = _pick(env.get("A2A_JOURNAL_LEVEL") or block.get("level"), LEVELS, DEFAULT_LEVEL, "level", warnings)
    share = _pick(block.get("share"), SHARES, DEFAULT_SHARE, "share", warnings)
    keep = dict(DEFAULT_KEEP_DAYS)
    raw_keep = block.get("keep_days")
    if isinstance(raw_keep, (int, float)):
        keep = {k: float(raw_keep) for k in keep}
    elif isinstance(raw_keep, dict):
        for k, v in raw_keep.items():
            if k in keep and isinstance(v, (int, float)):
                keep[k] = float(v)
    elif raw_keep is not None:
        warnings.append("a2a.journal.keep_days: a number or a mapping per level; using the defaults")
    peers: dict[str, dict] = {}
    raw_peers = block.get("peers") or {}
    if not isinstance(raw_peers, dict):
        warnings.append("a2a.journal.peers: a mapping of peer id to {level, share}; ignored")
        raw_peers = {}
    for name, over in raw_peers.items():
        if not isinstance(over, dict):
            continue
        entry = {}
        if "level" in over:
            entry["level"] = _pick(over["level"], LEVELS, level, f"peers.{name}.level", warnings)
        if "share" in over:
            entry["share"] = _pick(over["share"], SHARES, share, f"peers.{name}.share", warnings)
        peers[str(name)] = entry
    raw_dir = env.get("A2A_JOURNAL_DIR") or block.get("dir")
    folder = Path(os.path.expanduser(str(raw_dir))) if raw_dir else DEFAULT_DIR
    if not folder.is_absolute():
        folder = root / folder
    names = block.get("session_env")
    if names is not None and not isinstance(names, list):
        warnings.append("a2a.journal.session_env: a list of variable names; using the defaults")
    session_env = tuple(str(n) for n in names) if isinstance(names, list) and names else DEFAULT_SESSION_ENV
    return Settings(level=level, share=share, keep_days=keep, peers=peers, dir=folder,
                    session_env=session_env, warnings=warnings)


def load_settings(root: Path, environ=None) -> Settings:
    """Read ``a2a.journal`` from ``<root>/bridge-config.yaml``; defaults when absent or unreadable."""
    config: dict = {}
    path = Path(root) / "bridge-config.yaml"
    warnings: list[str] = []
    if path.exists():
        try:
            import yaml  # noqa: PLC0415
            config = yaml.safe_load(path.read_text("utf-8")) or {}
        except ImportError:
            warnings.append("PyYAML is not installed; the journal uses its defaults")
        except Exception as exc:  # noqa: BLE001, a broken config must not stop a send
            warnings.append(f"bridge-config.yaml unreadable ({exc.__class__.__name__}); the journal uses its defaults")
    s = settings_from(config if isinstance(config, dict) else {}, root=Path(root), environ=environ)
    s.warnings[:0] = warnings
    return s


def repo_root(start: Path | None = None) -> Path:
    """The Bridge root: the nearest parent holding AGENTS.md and skills/."""
    here = (start or Path.cwd()).resolve()
    for p in (here, *here.parents):
        if (p / "AGENTS.md").exists() and (p / "skills").is_dir():
            return p
    return Path(__file__).resolve().parents[3]


# ----------------------------------------------------------------- trace context

def new_traceparent() -> tuple[str, str]:
    """A fresh W3C ``traceparent`` header and its trace id."""
    trace_id = secrets.token_hex(16)
    return f"00-{trace_id}-{secrets.token_hex(8)}-01", trace_id


def child_traceparent(trace_id: str) -> str:
    """A ``traceparent`` in an existing trace, with a new span id."""
    return f"00-{trace_id}-{secrets.token_hex(8)}-01"


def trace_id_of(header: str | None) -> str | None:
    m = _TRACEPARENT.match(str(header or "").strip().lower())
    if not m or set(m.group(1)) == {"0"} or set(m.group(2)) == {"0"}:
        return None
    return m.group(1)


# ---------------------------------------------------------------------- write

def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


class Journal:
    """Appends events; never raises into the caller."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._warned = False

    def _warn(self, exc: Exception) -> None:
        if not self._warned:
            self._warned = True
            print(f"a2a journal: not written ({exc.__class__.__name__}: {exc}); the send goes on",
                  file=sys.stderr)

    def record(self, event: str, *, direction: str, peer: str | None, message_id: str | None = None,
               task_id: str | None = None, context_id: str | None = None, trace_id: str | None = None,
               state: str | None = None, session: str | None = None, reason: str | None = None,
               content: str | None = None, now: datetime | None = None, prune: bool = True,
               **fields) -> dict | None:
        """Write one event if the level in force for ``peer`` records it. Returns the line, else None."""
        try:
            need = EVENTS.get(event)
            if need is None:
                return None
            level = self.settings.level_for(peer)
            if RANK[level] < RANK[need]:
                return None
            when = now or datetime.now(timezone.utc)
            line = {"v": SCHEMA_VERSION, "ts": _iso(when), "level": level, "event": event,
                    "direction": direction, "peer": peer,
                    "message_id": message_id, "task_id": task_id, "context_id": context_id,
                    "trace_id": trace_id, "state": state}
            # A subject is the caller's own words: wording, so only the content file may hold it.
            subject = fields.pop("subject", None)
            line.update({k: _cap(v) for k, v in fields.items() if v is not None and k not in line})
            for key in ("message_id", "task_id", "context_id", "trace_id", "state", "peer"):
                line[key] = _cap(line[key])
            local = {k: _cap(v) for k, v in (("session", session), ("reason", reason)) if v}
            if local:
                line["local"] = local
            folder = self.settings.dir
            folder.mkdir(parents=True, exist_ok=True)
            month = when.astimezone(timezone.utc).strftime("%Y-%m")
            with self._lock():
                _append(folder / f"events-{month}.jsonl", line)
                if level == "content" and (content is not None or subject):
                    text = None if content is None else str(content)
                    entry = {"v": SCHEMA_VERSION, "ts": line["ts"], "direction": direction, "peer": line["peer"],
                             "message_id": line["message_id"], "task_id": line["task_id"], "event": event,
                             "text": text[:CONTENT_MAX] if text is not None else None}
                    if text is not None:
                        entry["length"] = len(text)
                    if subject:
                        entry["subject"] = str(subject)[:CONTENT_MAX]
                    if text is not None and len(text) > CONTENT_MAX:
                        entry["truncated"] = True
                    _append(folder / f"content-{month}.jsonl", entry)
            if prune:
                self._prune_daily(when)
            return line
        except Exception as exc:  # noqa: BLE001, the journal must never break a send
            self._warn(exc)
            return None

    @contextmanager
    def _lock(self):
        """Every append and every prune hold ``.lock`` in the journal folder, across processes."""
        if fcntl is None:  # pragma: no cover
            yield
            return
        fd = os.open(self.settings.dir / ".lock", os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)

    def _prune_daily(self, when: datetime) -> None:
        marker = self.settings.dir / ".pruned"
        today = when.astimezone(timezone.utc).strftime("%Y-%m-%d")
        with self._lock():
            try:
                if marker.read_text("utf-8").strip() == today:
                    return
            except OSError:
                pass
            self._prune_locked(when)
            marker.write_text(today + "\n", "utf-8")

    def prune(self, now: datetime | None = None) -> int:
        """Drop every line older than its level's ``keep_days``. Returns how many went.

        Under the journal's lock, so an append in between cannot be lost. A month whose
        last day is past the longest keep_days of its file goes whole, unread.
        """
        if not self.settings.dir.is_dir():
            return 0
        with self._lock():
            return self._prune_locked(now or datetime.now(timezone.utc))

    def _rewrite(self, path: Path, kept: list[str]) -> None:
        """Replace ``path`` by ``kept``, through a temporary file of its own (never a shared name)."""
        fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write("\n".join(kept) + "\n")
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def _prune_locked(self, now: datetime) -> int:
        removed = 0
        folder = self.settings.dir
        for f in sorted(folder.iterdir()):
            m = _MONTH_FILE.match(f.name)
            if not m:
                continue
            content = m.group(1) == "content"
            year, month = int(m.group(2)), int(m.group(3))
            month_end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=timezone.utc)
            classes = ["content"] if content else ["states", "steps"]
            days = [self.settings.keep_days.get(c) for c in classes]
            if all(d is not None for d in days) and now - month_end > timedelta(days=max(days)):
                removed += max(1, sum(1 for raw in f.read_text("utf-8").splitlines() if raw.strip()))
                f.unlink()
                continue
            kept, dropped = [], 0
            for raw in f.read_text("utf-8").splitlines():
                if not raw.strip():
                    continue
                try:
                    e = json.loads(raw)
                    cls = "content" if content else EVENTS.get(e.get("event"), "states")
                    days = self.settings.keep_days.get(cls)
                    if days is not None and now - parse_ts(e["ts"]) > timedelta(days=days):
                        dropped += 1
                        continue
                except (ValueError, KeyError, TypeError):
                    pass   # a line it cannot read stays; pruning is not repair
                kept.append(raw)
            if dropped:
                removed += dropped
                if kept:
                    self._rewrite(f, kept)
                else:
                    f.unlink()
        return removed

    def last_state(self, task_id: str, direction: str | None = None) -> str | None:
        """The newest state this journal holds for ``task_id`` (on one ``direction``), or None.

        One folder can hold both sides of an exchange (a Bridge asking an agent of its
        own, same task id), so a caller asks for its own direction.
        """
        try:
            since = datetime.now(timezone.utc) - timedelta(days=62)
            found = None
            for e in read_events(self.settings.dir, since=since):
                if direction and e.get("direction") != direction:
                    continue
                if e.get("task_id") == task_id and e.get("state"):
                    found = e["state"]
            return found
        except Exception:  # noqa: BLE001
            return None

    def trace_of(self, task_id: str) -> str | None:
        try:
            for e in read_events(self.settings.dir):
                if e.get("task_id") == task_id and e.get("trace_id"):
                    return e["trace_id"]
        except Exception:  # noqa: BLE001
            return None
        return None


def _cap(value):
    """A string field capped at FIELD_MAX characters; anything else as it is."""
    return value[:FIELD_MAX] if isinstance(value, str) else value


def _append(path: Path, line: dict) -> None:
    """One line, one ``os.write`` on an O_APPEND descriptor: lines of two writers never interleave."""
    data = (json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)


def open_journal(root: Path, environ=None) -> Journal:
    return Journal(load_settings(root, environ=environ))


# ----------------------------------------------------------------------- read

def read_events(folder: Path, since: datetime | None = None) -> list[dict]:
    """The events of every exchange that changed from ``since`` on, oldest first, each exchange WHOLE.

    An exchange is chosen by its last event, then comes back with all its events, older
    ones included, so its kind, opened time and peer are right. Unreadable lines are
    skipped. The journal is bounded by keep_days, so reading every month file is cheap.
    """
    folder = Path(folder)
    if not folder.is_dir():
        return []
    out = []
    for f in sorted(folder.glob("events-????-??.jsonl")):
        for raw in f.read_text("utf-8").splitlines():
            try:
                e = json.loads(raw)
                e["_t"] = parse_ts(e["ts"])
            except (ValueError, KeyError, TypeError):
                continue
            e["_raw"] = raw   # the exact line, for the Raw JSON of an exchange
            out.append(e)
    out.sort(key=lambda e: e["_t"])
    if since is None:
        return out
    keep = {id(e) for ex in _exchanges(out) if ex["events"][-1]["_t"] >= since for e in ex["events"]}
    return [e for e in out if id(e) in keep]


def read_content(folder: Path) -> list[dict]:
    """Every line of the content files (level content only), oldest first, each with its exact line."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    out = []
    for f in sorted(folder.glob("content-????-??.jsonl")):
        for raw in f.read_text("utf-8").splitlines():
            try:
                c = json.loads(raw)
                c["_t"] = parse_ts(c["ts"])
            except (ValueError, KeyError, TypeError):
                continue
            c["_raw"] = raw
            out.append(c)
    out.sort(key=lambda c: c["_t"])
    return out


def short_id(ident: str | None) -> str | None:
    """A uuid-like id cut to its first block for a table; anything short stays as it is."""
    if not ident:
        return ident
    head = str(ident).split("-")[0]
    return head if len(head) >= 6 and len(str(ident)) > 14 else str(ident)


def _max_level(levels) -> str:
    known = [lv for lv in levels if lv in RANK]
    return max(known, key=RANK.get) if known else "off"


def _exchanges(events: list[dict]) -> list[dict]:
    """Group events into exchanges: by task_id, or by message_id until a task_id is known."""
    task_of = {(e.get("direction"), e["message_id"]): e["task_id"]
               for e in events if e.get("message_id") and e.get("task_id")}
    groups: dict[tuple, list[dict]] = {}
    for e in events:
        d = e.get("direction")
        ident = (e.get("task_id") or task_of.get((d, e.get("message_id"))) or e.get("message_id")
                 or e.get("ref") or (f"trace:{e['trace_id']}" if e.get("trace_id") else None))
        if not ident:
            continue
        groups.setdefault((d, ident), []).append(e)
    return [{"direction": d, "id": ident, "events": evs} for (d, ident), evs in groups.items()]


def _row(ex: dict, now: datetime) -> dict:
    evs = ex["events"]
    first, last = evs[0], evs[-1]
    pick = lambda key: next((e[key] for e in evs if e.get(key)), None)  # noqa: E731
    state = None
    error = None
    for e in evs:
        name = e.get("event")
        if name == "prepared":
            state = state or "sending"
        elif name in ("accepted", "state") and e.get("state"):
            state = e["state"]
        elif name == "send_failed":
            state, error = "send_failed", e.get("error")
        elif name == "poll_failed":
            error = e.get("error")
        elif name == "received":
            state = state or "received"
        elif name == "refused":
            state, error = "refused", e.get("cause")
        elif name == "approval_requested":
            state = "awaiting_approval"
        elif name == "approval_decided" and state == "awaiting_approval":
            state = "working"
        elif name in ("turn_started", "turn_finished", "step") and state == "received":
            state = "working"
    if state == "sending" and (now - last["_t"]).total_seconds() > SENDING_GRACE_S:
        state = "unknown"
    direction = ex["direction"]
    lost_sight = last.get("event") == "poll_failed"
    if state in ("unknown", "send_failed") or (lost_sight and state not in TERMINAL):
        waiting = "me"
    elif state in TERMINAL:
        waiting = "none"
    elif direction == "out":
        waiting = "me" if state in WAITING_ME_OUT else "machine"
    elif state == "awaiting_approval":
        waiting = "me"
    elif state in WAITING_ME_OUT:
        waiting = "peer_human"
    else:
        waiting = "machine"
    kind = pick("kind") or "question"
    tabs = ["inbound" if direction == "in" else "outbound"]
    if waiting != "none":
        tabs.append("open")
    if kind == "info":
        tabs.append("info_only")
    local = next((e["local"] for e in evs if e.get("local")), {})
    tokens = [e["tokens"] for e in evs if isinstance(e.get("tokens"), (int, float))]
    return {
        "id": ex["id"], "short_id": short_id(ex["id"]), "direction": direction, "peer": pick("peer"), "kind": kind, "subject": pick("subject"),
        "state": state or "unknown", "waiting_on": waiting, "error": error,
        "opened": first["ts"], "last_change": last["ts"],
        "message_id": pick("message_id"), "task_id": pick("task_id"), "context_id": pick("context_id"),
        "trace_id": pick("trace_id"), "agent": pick("agent"),
        "reason": local.get("reason"), "session": local.get("session"),
        "recorded_level": _max_level(e.get("level") for e in evs),
        "count": sum(int(e.get("count") or 1) for e in evs if e.get("event") == "refused") or None,
        "events": len(evs), "tokens": sum(tokens) if tokens else None, "tabs": tabs,
    }


def _window(events: list[dict], now: datetime, hours: float | None, peer: str | None) -> list[dict]:
    rows = [(_row(ex, now), ex) for ex in _exchanges(events)]
    cutoff = now - timedelta(hours=hours) if hours else None
    out = []
    for row, ex in rows:
        if peer and row["peer"] != peer:
            continue
        if cutoff and ex["events"][-1]["_t"] < cutoff:
            continue
        out.append((row, ex))
    out.sort(key=lambda p: p[1]["events"][-1]["_t"], reverse=True)
    return out


def overview(events: list[dict], *, now: datetime | None = None, hours: float | None = None,
             peer: str | None = None, settings: Settings | None = None) -> dict:
    """Overview rows, newest first, with the count per tab (Inbound, Outbound, Open, Info-only)."""
    now = now or datetime.now(timezone.utc)
    rows = [r for r, _ in _window(events, now, hours, peer)]
    counts = {tab: sum(1 for r in rows if tab in r["tabs"]) for tab in ("inbound", "outbound", "open", "info_only")}
    s = settings or Settings()
    return {"generated": _iso(now), "hours": hours, "peer": peer, "level": s.level, "share": s.share,
            "counts": counts, "rows": rows}


def _chain_entry(e: dict, opened: datetime, previous: datetime) -> dict:
    """Every field of the event as written (the Exchange view shows them all), plus its offset from
    the start (``at_ms``), from the step before (``delta_ms``) and on which side it happened."""
    entry = {k: v for k, v in e.items() if not k.startswith("_") and v is not None}
    entry["level"] = e.get("level")
    entry["at_ms"] = int((e["_t"] - opened).total_seconds() * 1000)
    entry["delta_ms"] = int((e["_t"] - previous).total_seconds() * 1000)
    entry["where"] = "me" if e.get("direction") == "in" or e.get("event") in ("prepared", "send_failed") else "peer"
    return entry


QUESTION_EVENTS = ("prepared", "received")


def _content_of(ex: dict, content: list[dict] | None) -> list[dict]:
    """The content lines of one exchange: same direction, and its message id or task id."""
    if not content:
        return []
    ids = {e.get("message_id") for e in ex["events"]} | {e.get("task_id") for e in ex["events"]}
    ids.discard(None)
    return [c for c in content if c.get("direction") == ex["direction"]
            and (c.get("message_id") in ids or c.get("task_id") in ids)]


def exchange(events: list[dict], ident: str, *, now: datetime | None = None,
             settings: Settings | None = None, direction: str | None = None,
             content: list[dict] | None = None) -> dict | None:
    """One exchange as a chain of events, with the gaps a lower level leaves named as not recorded.

    Outbound and inbound may share a task id (a Bridge asking an agent of its own):
    ``direction`` picks one, and the answer names the other under ``also``.
    """
    now = now or datetime.now(timezone.utc)
    matches = []
    for ex in _exchanges(events):
        row = _row(ex, now)
        if ident in (row["id"], row["message_id"], row["task_id"]):
            matches.append((ex, row))
    picked = [m for m in matches if direction in (None, m[1]["direction"])]
    for ex, row in picked[:1]:
        also = [{"direction": r["direction"], "id": r["id"]} for x, r in matches if x is not ex]
        opened = ex["events"][0]["_t"]
        chain = [_chain_entry(e, opened, ex["events"][i - 1]["_t"] if i else opened)
                 for i, e in enumerate(ex["events"])]
        mine = _content_of(ex, content)
        level = row["recorded_level"]
        if row["direction"] == "in":
            has_steps = any(e.get("event") in ("turn_started", "turn_finished", "step") for e in ex["events"])
            if RANK.get(level, 0) >= RANK["steps"]:
                steps = "recorded" if has_steps else "none"
            else:
                steps = "not_recorded"
                chain.append({"event": "gap", "what": "steps", "recorded": False, "level": level,
                              "why": f"recorded at level {level}; steps need level steps"})
        else:
            steps = "not_recorded"
            chain.append({"event": "gap", "what": "peer_steps", "recorded": False,
                          "why": "the peer's steps come back only through its share level, not built yet"})
        if row["waiting_on"] != "none":
            chain.append({"event": "wait", "waiting_on": row["waiting_on"], "since": row["last_change"],
                          "running_ms": int((now - ex["events"][-1]["_t"]).total_seconds() * 1000)})
        texts = [{"role": "question" if c.get("event") in QUESTION_EVENTS else "answer", "event": c.get("event"),
                  "ts": c.get("ts"), "text": c.get("text"), "subject": c.get("subject"),
                  "length": c.get("length", len(c.get("text") or "")), "truncated": bool(c.get("truncated"))}
                 for c in mine]
        return {"row": row, "chain": chain, "steps": steps, "tokens": row["tokens"],
                "waiting_on": row["waiting_on"], "also": also, "generated": _iso(now),
                "total_ms": int((ex["events"][-1]["_t"] - opened).total_seconds() * 1000),
                "content": texts, "content_status": "recorded" if texts else "not_recorded",
                "content_level": level,
                "raw": {"events": [e["_raw"] for e in ex["events"] if e.get("_raw")],
                        "content": [c["_raw"] for c in mine if c.get("_raw")]}}
    return None


LOG_MAX = 500


def log(events: list[dict], *, now: datetime | None = None, hours: float | None = None, peer: str | None = None,
        direction: str | None = None, event: str | None = None, q: str | None = None, limit: int = LOG_MAX,
        settings: Settings | None = None) -> dict:
    """Every event as written, newest first, each with the exchange it belongs to (``xid``).

    Filters: direction, peer, event type, and ``q`` as a substring of any id. The list is
    cut at ``limit``; ``total`` says how many matched.
    """
    now = now or datetime.now(timezone.utc)
    s = settings or Settings()
    xid = {}
    for ex in _exchanges(events):
        for e in ex["events"]:
            xid[id(e)] = ex["id"]
    cutoff = now - timedelta(hours=hours) if hours else None
    needle = (q or "").strip().lower()
    keys = ("message_id", "task_id", "context_id", "trace_id", "ref")
    rows = []
    for e in reversed(events):
        if cutoff and e["_t"] < cutoff:
            continue
        if direction and e.get("direction") != direction:
            continue
        if peer and e.get("peer") != peer:
            continue
        if event and e.get("event") != event:
            continue
        if needle and not any(needle in str(e.get(k) or "").lower() for k in keys):
            continue
        row = {k: v for k, v in e.items() if not k.startswith("_")}
        row["xid"] = xid.get(id(e))
        rows.append(row)
    return {"generated": _iso(now), "hours": hours, "level": s.level, "total": len(rows),
            "rows": rows[:max(1, int(limit))], "event_types": sorted(EVENTS),
            "peers": sorted({str(e.get("peer")) for e in events if e.get("peer")})}


def health(events: list[dict], *, now: datetime | None = None, hours: float | None = None,
           peer: str | None = None, settings: Settings | None = None) -> dict:
    """Per peer and day: traffic both ways, outcomes, how fast a peer accepts, turn time, tokens."""
    now = now or datetime.now(timezone.utc)
    s = settings or Settings()
    buckets: dict[tuple, dict] = {}
    for row, ex in _window(events, now, hours, peer):
        key = (row["peer"], row["opened"][:10])
        b = buckets.setdefault(key, {"peer": row["peer"], "day": row["opened"][:10], "out": 0, "in": 0,
                                     "completed": 0, "errors": 0, "refused": 0, "open": 0, "_accept": [], "_turn": [],
                                     "tokens": 0, "_levels": set()})
        b["out" if row["direction"] == "out" else "in"] += 1
        b["completed"] += row["state"] == "completed"
        b["errors"] += row["state"] in ("send_failed", "failed", "refused", "unknown")
        b["refused"] += row["count"] or 0
        b["open"] += row["waiting_on"] != "none"
        b["tokens"] += row["tokens"] or 0
        b["_levels"].add(row["recorded_level"])
        prep = next((e["_t"] for e in ex["events"] if e.get("event") == "prepared"), None)
        acc = next((e["_t"] for e in ex["events"] if e.get("event") == "accepted"), None)
        if prep and acc:
            b["_accept"].append((acc - prep).total_seconds() * 1000)
        b["_turn"] += [e["duration_ms"] for e in ex["events"]
                       if e.get("event") == "turn_finished" and isinstance(e.get("duration_ms"), (int, float))]
    rows = []
    for b in buckets.values():
        rows.append({
            **{k: v for k, v in b.items() if not k.startswith("_")},
            "median_accept_ms": int(statistics.median(b["_accept"])) if b["_accept"] else None,
            "median_turn_ms": int(statistics.median(b["_turn"])) if b["_turn"] else None,
            "recorded_levels": sorted(b["_levels"], key=RANK.get),
            "level_now": s.level_for(b["peer"]), "share_now": s.share_for(b["peer"]),
        })
    rows.sort(key=lambda r: (r["day"], str(r["peer"])), reverse=True)
    names = {r["peer"] for r in rows} | set(s.peers)
    if peer:
        names &= {peer}
    peers = {n: {"peer": n, "level_now": s.level_for(n), "share_now": s.share_for(n)} for n in sorted(map(str, names))}
    return {"generated": _iso(now), "hours": hours, "peer": peer, "level": s.level, "share": s.share,
            "rows": rows, "peers": peers}


# ------------------------------------------------------------------------ cli

def plain(obj):
    """A view as JSON can carry it: the parsed timestamps the query keeps on each event left out."""
    if isinstance(obj, dict):
        return {k: plain(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, list):
        return [plain(v) for v in obj]
    return obj


def _print_rows(view: dict) -> None:
    c = view["counts"]
    print(f"inbound {c['inbound']}  outbound {c['outbound']}  open {c['open']}  info-only {c['info_only']}")
    for r in view["rows"]:
        arrow = "->" if r["direction"] == "out" else "<-"
        print(f"{r['last_change'][:16].replace('T', ' ')}  {arrow} {r['peer'] or '(anonymous)':<14} {r['kind']:<9} "
              f"{r['state']:<18} waiting on {r['waiting_on']:<10} {r['id']}"
              + (f"  ({r['reason']})" if r.get("reason") else ""))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="a2a_journal", description="Read the A2A journal of this Bridge.")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("list", "health", "log"):
        q = sub.add_parser(name)
        q.add_argument("--hours", type=float, default=48)
        q.add_argument("--peer")
        q.add_argument("--json", action="store_true")
        q.add_argument("--dir", type=Path)
        if name == "log":
            q.add_argument("--direction", choices=["in", "out"])
            q.add_argument("--event", choices=sorted(EVENTS))
            q.add_argument("--q", help="a substring of any id")
            q.add_argument("--limit", type=int, default=LOG_MAX)
    sh = sub.add_parser("show")
    sh.add_argument("id")
    sh.add_argument("--direction", choices=["in", "out"])
    sh.add_argument("--json", action="store_true")
    sh.add_argument("--dir", type=Path)
    pr = sub.add_parser("prune")
    pr.add_argument("--dir", type=Path)
    args = p.parse_args(argv)
    settings = load_settings(repo_root())
    if args.dir:
        settings.dir = args.dir
    for w in settings.warnings:
        print(f"a2a journal: {w}", file=sys.stderr)
    now = datetime.now(timezone.utc)
    if args.cmd == "prune":
        print(f"removed {Journal(settings).prune(now=now)} line(s)")
        return 0
    if args.cmd == "show":
        found = exchange(read_events(settings.dir), args.id, now=now, settings=settings, direction=args.direction,
                         content=read_content(settings.dir))
        if found is None:
            print(json.dumps({"error": "not_found", "id": args.id}) if args.json else f"no exchange {args.id}")
            return 1
        if args.json:
            print(json.dumps(plain(found), ensure_ascii=False))
        else:
            r = found["row"]
            print(f"{r['direction']} {r['peer']} {r['kind']} {r['state']}, waiting on {r['waiting_on']}")
            for step in found["chain"]:
                print("  " + "  ".join(f"{k}={v}" for k, v in step.items()))
        return 0
    since = now - timedelta(hours=args.hours) if args.hours else None
    events = read_events(settings.dir, since=since)
    if args.cmd == "log":
        view = log(events, now=now, hours=args.hours, peer=args.peer, direction=args.direction, event=args.event,
                   q=args.q, limit=args.limit, settings=settings)
        if args.json:
            print(json.dumps(plain(view), ensure_ascii=False))
        else:
            for r in view["rows"]:
                ids = " ".join(f"{k}={r[k]}" for k in ("message_id", "task_id", "trace_id") if r.get(k))
                print(f"{r['ts']}  {r['direction']:<3} {str(r.get('peer') or '(anonymous)'):<14} {r['event']:<18} "
                      f"{r.get('state') or r.get('error') or r.get('cause') or '':<16} {ids}")
        return 0
    if args.cmd == "list":
        view = overview(events, now=now, hours=args.hours, peer=args.peer, settings=settings)
        if args.json:
            print(json.dumps(plain(view), ensure_ascii=False))
        else:
            _print_rows(view)
        return 0
    view = health(events, now=now, hours=args.hours, peer=args.peer, settings=settings)
    if args.json:
        print(json.dumps(plain(view), ensure_ascii=False))
    else:
        for r in view["rows"]:
            print(f"{r['day']}  {r['peer'] or '(anonymous)':<14} out {r['out']:<3} in {r['in']:<3} errors {r['errors']:<3} "
                  f"open {r['open']:<3} accept {r['median_accept_ms']} ms  turn {r['median_turn_ms']} ms  "
                  f"levels {','.join(r['recorded_levels'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
