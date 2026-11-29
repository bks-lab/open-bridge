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
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA_VERSION = 1
LEVELS = ("off", "states", "steps", "content")
SHARES = ("none", "states", "steps")
RANK = {name: i for i, name in enumerate(LEVELS)}
DEFAULT_LEVEL = "states"
DEFAULT_SHARE = "none"
DEFAULT_KEEP_DAYS = {"states": 90, "steps": 30, "content": 7}
DEFAULT_DIR = Path(".bridge") / "a2a-journal"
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
    """Settings from a parsed ``bridge-config.yaml`` (the ``a2a.journal`` block)."""
    env = os.environ if environ is None else environ
    block = ((config or {}).get("a2a") or {}).get("journal") or {}
    if not isinstance(block, dict):
        block = {}
    warnings: list[str] = []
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
    peers: dict[str, dict] = {}
    for name, over in (block.get("peers") or {}).items():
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
            line.update({k: v for k, v in fields.items() if v is not None and k not in line})
            local = {k: v for k, v in (("session", session), ("reason", reason)) if v}
            if local:
                line["local"] = local
            folder = self.settings.dir
            folder.mkdir(parents=True, exist_ok=True)
            month = when.astimezone(timezone.utc).strftime("%Y-%m")
            _append(folder / f"events-{month}.jsonl", line)
            if content is not None and level == "content":
                _append(folder / f"content-{month}.jsonl", {
                    "v": SCHEMA_VERSION, "ts": line["ts"], "direction": direction, "peer": peer,
                    "message_id": message_id, "task_id": task_id, "event": event, "text": content})
            if prune:
                self._prune_daily(when)
            return line
        except Exception as exc:  # noqa: BLE001, the journal must never break a send
            self._warn(exc)
            return None

    def _prune_daily(self, when: datetime) -> None:
        marker = self.settings.dir / ".pruned"
        today = when.astimezone(timezone.utc).strftime("%Y-%m-%d")
        try:
            if marker.read_text("utf-8").strip() == today:
                return
        except OSError:
            pass
        self.prune(now=when)
        marker.write_text(today + "\n", "utf-8")

    def prune(self, now: datetime | None = None) -> int:
        """Drop every line older than its level's ``keep_days``. Returns how many went."""
        now = now or datetime.now(timezone.utc)
        removed = 0
        folder = self.settings.dir
        if not folder.is_dir():
            return 0
        for f in sorted(folder.glob("*-????-??.jsonl")):
            content = f.name.startswith("content-")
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
                    tmp = f.with_suffix(".tmp")
                    tmp.write_text("\n".join(kept) + "\n", "utf-8")
                    tmp.replace(f)
                else:
                    f.unlink()
        return removed

    def last_state(self, task_id: str) -> str | None:
        """The newest state this journal holds for ``task_id``, or None."""
        try:
            since = datetime.now(timezone.utc) - timedelta(days=62)
            found = None
            for e in read_events(self.settings.dir, since=since):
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


def _append(path: Path, line: dict) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n")


def open_journal(root: Path, environ=None) -> Journal:
    return Journal(load_settings(root, environ=environ))


# ----------------------------------------------------------------------- read

def read_events(folder: Path, since: datetime | None = None) -> list[dict]:
    """Every event in ``folder`` (from ``since`` on), oldest first. Unreadable lines are skipped."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    first = since.astimezone(timezone.utc).strftime("%Y-%m") if since else ""
    out = []
    for f in sorted(folder.glob("events-????-??.jsonl")):
        if f.stem.removeprefix("events-") < first:
            continue
        for raw in f.read_text("utf-8").splitlines():
            try:
                e = json.loads(raw)
                e["_t"] = parse_ts(e["ts"])
            except (ValueError, KeyError, TypeError):
                continue
            if since is None or e["_t"] >= since:
                out.append(e)
    out.sort(key=lambda e: e["_t"])
    return out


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
        ident = e.get("task_id") or task_of.get((d, e.get("message_id"))) or e.get("message_id")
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
    if state in ("unknown", "send_failed"):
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
        "id": ex["id"], "direction": direction, "peer": pick("peer"), "kind": kind, "subject": pick("subject"),
        "state": state or "unknown", "waiting_on": waiting, "error": error,
        "opened": first["ts"], "last_change": last["ts"],
        "message_id": pick("message_id"), "task_id": pick("task_id"), "context_id": pick("context_id"),
        "trace_id": pick("trace_id"), "agent": pick("agent"),
        "reason": local.get("reason"), "session": local.get("session"),
        "recorded_level": _max_level(e.get("level") for e in evs),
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


def _chain_entry(e: dict, opened: datetime) -> dict:
    keep = ("event", "ts", "state", "direction", "agent", "turn", "outcome", "duration_ms", "model",
            "tokens", "input_tokens", "output_tokens", "error", "cause", "verdict", "auto", "what", "kind")
    entry = {k: e[k] for k in keep if e.get(k) is not None}
    entry["level"] = e.get("level")
    entry["at_ms"] = int((e["_t"] - opened).total_seconds() * 1000)
    entry["where"] = "me" if e.get("direction") == "in" or e.get("event") in ("prepared", "send_failed") else "peer"
    return entry


def exchange(events: list[dict], ident: str, *, now: datetime | None = None,
             settings: Settings | None = None) -> dict | None:
    """One exchange as a chain of events, with the gaps a lower level leaves named as not recorded."""
    now = now or datetime.now(timezone.utc)
    for ex in _exchanges(events):
        row = _row(ex, now)
        if ident not in (row["id"], row["message_id"], row["task_id"]):
            continue
        opened = ex["events"][0]["_t"]
        chain = [_chain_entry(e, opened) for e in ex["events"]]
        level = row["recorded_level"]
        if row["direction"] == "in":
            has_steps = any(e.get("event") in ("turn_started", "turn_finished", "step") for e in ex["events"])
            if RANK.get(level, 0) >= RANK["steps"]:
                steps = "recorded" if has_steps else "none"
            else:
                steps = "not_recorded"
                chain.append({"event": "gap", "what": "steps", "recorded": False,
                              "why": f"recorded at level {level}; steps need level steps"})
        else:
            steps = "not_recorded"
            chain.append({"event": "gap", "what": "peer_steps", "recorded": False,
                          "why": "the peer's steps come back only through its share level, not built yet"})
        if row["waiting_on"] != "none":
            chain.append({"event": "wait", "waiting_on": row["waiting_on"], "since": row["last_change"],
                          "running_ms": int((now - ex["events"][-1]["_t"]).total_seconds() * 1000)})
        return {"row": row, "chain": chain, "steps": steps, "tokens": row["tokens"],
                "waiting_on": row["waiting_on"], "generated": _iso(now)}
    return None


def health(events: list[dict], *, now: datetime | None = None, hours: float | None = None,
           peer: str | None = None, settings: Settings | None = None) -> dict:
    """Per peer and day: traffic both ways, outcomes, how fast a peer accepts, turn time, tokens."""
    now = now or datetime.now(timezone.utc)
    s = settings or Settings()
    buckets: dict[tuple, dict] = {}
    for row, ex in _window(events, now, hours, peer):
        key = (row["peer"], row["opened"][:10])
        b = buckets.setdefault(key, {"peer": row["peer"], "day": row["opened"][:10], "out": 0, "in": 0,
                                     "completed": 0, "errors": 0, "open": 0, "_accept": [], "_turn": [],
                                     "tokens": 0, "_levels": set()})
        b["out" if row["direction"] == "out" else "in"] += 1
        b["completed"] += row["state"] == "completed"
        b["errors"] += row["state"] in ("send_failed", "failed", "refused", "unknown")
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
        return {k: plain(v) for k, v in obj.items() if k != "_t"}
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
    for name in ("list", "health"):
        q = sub.add_parser(name)
        q.add_argument("--hours", type=float, default=48)
        q.add_argument("--peer")
        q.add_argument("--json", action="store_true")
        q.add_argument("--dir", type=Path)
    sh = sub.add_parser("show")
    sh.add_argument("id")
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
        found = exchange(read_events(settings.dir), args.id, now=now, settings=settings)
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
            print(f"{r['day']}  {str(r['peer']):<14} out {r['out']:<3} in {r['in']:<3} errors {r['errors']:<3} "
                  f"open {r['open']:<3} accept {r['median_accept_ms']} ms  turn {r['median_turn_ms']} ms  "
                  f"levels {','.join(r['recorded_levels'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
