"""The owner's current work, read from the coordination store for a peer's turn.

A connector that speaks the work-coordination extension keeps what the owner's sessions
reported (who works on which issue) in a SQLite file. With ``work_claims:`` in
``agent.yaml`` the runtime reads that file on EVERY request and appends the owner's own
claims to the system prompt of a released peer's turn, so "what are they working on
right now" is answered from live data::

    work_claims:
      db: "path/to/<store>-coord.sqlite"   # ~ ok, relative to the instance dir;
                                           # AGENT_WORK_CLAIMS_DB overrides it
      owner: "my-bridge"                   # only claims of exactly this bridge
      peers: ["colleague-bridge"]          # exact peer ids that may hear them
      issues: ["my-org/*"]                 # repositories (owner/repo) that may be named
      active_window_s: 1800                # older than this without a beat = paused

Needs ``access:`` (one scope per peer). Nothing is written and nothing lands in a peer's
folder. Only the columns owner, issue, since, last and detached are selected: hosts,
file names and session ids are never loaded. A peer or repository that is not listed
gets nothing, and a store that cannot be read adds nothing (unknown is not "idle").

The file is opened read-only. It runs in WAL mode, so a reader on a read-only mount
needs the ``-wal`` and ``-shm`` files beside it: mount the folder, not the single file.
"""
from __future__ import annotations

import logging
import os
import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime
from fnmatch import fnmatchcase
from pathlib import Path

logger = logging.getLogger(__name__)

DB_ENV = "AGENT_WORK_CLAIMS_DB"
MAX_CLAIMS = 20
# The store takes any string as an issue; only this shape reaches a prompt.
_ISSUE_RE = re.compile(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#\d{1,7}")

_HEADER = (
    "\n\n---\n\n# Current work of the owner\n\n"
    "Read just now from what the owner's own work sessions reported. The owner releases "
    "it to this asker, so it counts as part of your knowledge base, next to the files, "
    "and it replaces whatever earlier turns said about current work. Use it when asked "
    "what the owner is working on, and name the time it was read (\"as of\", in the "
    "language of your answer). It names issues only: do not guess what an issue is about. "
    "\"paused\" means no recent sign of life.\n"
)


@dataclass(frozen=True)
class WorkClaimsConfig:
    db: Path | None = None
    owner: str = ""
    peers: tuple[str, ...] = ()
    issues: tuple[str, ...] = ()
    active_window_s: float = 1800.0

    @property
    def enabled(self) -> bool:
        return self.db is not None


def parse_work_claims(instance: str, spec, *, inst_dir: Path, has_access: bool) -> WorkClaimsConfig:
    """Resolve the ``work_claims:`` block; raise on anything that would not hold."""
    if not spec:
        return WorkClaimsConfig()
    where = f"agent '{instance}': work_claims"
    if not isinstance(spec, dict):
        raise ValueError(f"{where} must be a mapping")
    if not has_access:
        raise ValueError(f"{where} needs an access: block, claims go to one peer's turn only")
    raw = str(os.getenv(DB_ENV) or spec.get("db") or "").strip()
    if not raw:
        raise ValueError(f"{where}.db must name the coordination SQLite file")
    owner = spec.get("owner")
    if not isinstance(owner, str) or not owner.strip():
        raise ValueError(f"{where}.owner must name the own bridge")
    lists = {}
    for key in ("peers", "issues"):
        value = spec.get(key) or []
        if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
            raise ValueError(f"{where}.{key} must be a list of strings")
        lists[key] = tuple(value)
    window = float(spec.get("active_window_s", 1800))
    if window <= 0:
        raise ValueError(f"{where}.active_window_s must be positive")
    path = Path(os.path.expanduser(raw))
    return WorkClaimsConfig(
        db=path if path.is_absolute() else Path(inst_dir) / path, owner=owner.strip(),
        peers=lists["peers"], issues=lists["issues"], active_window_s=window,
    )


def _local(ts: float, fmt: str = "%Y-%m-%d %H:%M") -> str:
    return datetime.fromtimestamp(ts).strftime(fmt)


def _rows(cfg: WorkClaimsConfig) -> list[tuple]:
    db = sqlite3.connect(Path(cfg.db).resolve().as_uri() + "?mode=ro", uri=True, timeout=1.0)
    try:
        return db.execute(
            "SELECT issue, since, last, detached FROM sessions WHERE owner = ?", (cfg.owner,)
        ).fetchall()
    finally:
        db.close()


def claims_block(cfg: WorkClaimsConfig, peer: str | None, *, now: float | None = None) -> str:
    """The prompt block for ``peer``, or "" when it gets none. Never raises.

    A claim is one issue with at least one session that has not detached; ``since`` and
    ``last`` span all its sessions, as the connector reports them."""
    if not cfg.enabled or not peer or peer not in cfg.peers:
        return ""
    now = time.time() if now is None else now
    patterns = [p.lower() for p in cfg.issues]
    try:
        claims: dict[str, list] = {}  # issue -> [since, last, live, active]
        for issue, since, last, detached in _rows(cfg):
            match = _ISSUE_RE.fullmatch(str(issue))
            if not match or not any(fnmatchcase(match.group(1).lower(), p) for p in patterns):
                continue
            c = claims.setdefault(issue, [since, last, False, False])
            c[0], c[1] = min(c[0], since), max(c[1], last)
            if not detached:
                c[2] = True
                c[3] = c[3] or now - last < cfg.active_window_s
        live = sorted(((i, c) for i, c in claims.items() if c[2]), key=lambda x: x[1][1], reverse=True)
        lines = [
            f"- {issue}: {'active' if c[3] else 'paused'}, since {_local(c[0])}, "
            f"last sign of life {_local(c[1])}"
            for issue, c in live[:MAX_CLAIMS]
        ]
        stamp = _local(now, "%H:%M")
    except (sqlite3.Error, OSError, ValueError, TypeError, OverflowError) as exc:
        logger.warning("work_claims: store not readable, no claims this turn: %s", exc)
        return ""
    body = "\n".join(lines) or "No current work on a released repository is reported."
    return f"{_HEADER}\nAs of {stamp}:\n{body}\n"
