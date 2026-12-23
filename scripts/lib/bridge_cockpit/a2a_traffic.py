"""The A2A traffic tab: GET /api/a2a/traffic and /api/a2a/exchange (docs/a2a-journal.md).

Both return what ``skills/a2a/scripts/a2a_journal.py list|health|show --json`` print,
so the cockpit, k2a-gui and a terminal read one query and never disagree. The library
comes from the code tree this server runs from; the journal it reads is the Bridge's
own (``a2a.journal`` in its ``bridge-config.yaml``, default ``.bridge/a2a-journal/``).
All logic lives in the library: this module only checks the filters and loads it.
Read only, owner only (not in access.py PERSON_GET).
"""
from __future__ import annotations

import importlib.util
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .rounds import has_entry

LIBRARY = Path(__file__).resolve().parents[3] / "skills" / "a2a" / "scripts" / "a2a_journal.py"
DEFAULT_HOURS = 48
MAX_HOURS = 24 * 400
# a peer id, or the host[:port] the journal names a URL target by (a2a.py journal_peer)
PEER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}(?::[0-9]{1,5})?$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
# the Log view's text search: a piece of an id, no control characters
Q_RE = re.compile(r"^[A-Za-z0-9_.:-]{0,128}$")


class TrafficError(ValueError):
    """A filter the endpoint refuses; ``field`` names it for the error payload."""

    def __init__(self, message: str, field: str) -> None:
        super().__init__(message)
        self.field = field


_lib = None


def library():
    global _lib
    if _lib is None:
        spec = importlib.util.spec_from_file_location("a2a_journal", LIBRARY)
        module = importlib.util.module_from_spec(spec)
        sys.modules.setdefault("a2a_journal", module)
        spec.loader.exec_module(module)
        _lib = module
    return _lib


def available(root: Path, sources: tuple = ()) -> bool:
    """Whether the tab has something to show: a peer or a broker declared, a source of cockpit.a2a_sources, an agent
    instance, or a journal already there."""
    try:
        if sources or has_entry(root / "infra" / "a2a-peers") or has_entry(root / "infra" / "a2a-brokers"):
            return True
        agents = root / "agents"
        if agents.is_dir() and any((d / "agent.yaml").is_file() for d in agents.iterdir() if not d.name.startswith("_")):
            return True
        return library().load_settings(root).dir.is_dir()
    except Exception:  # noqa: BLE001, a tab that cannot tell stays hidden, the page still loads
        return False


def hours_of(raw: str) -> float:
    if raw == "":
        return DEFAULT_HOURS
    try:
        hours = float(raw)
    except ValueError:
        raise TrafficError("hours must be a number", "hours") from None
    if not 0 < hours <= MAX_HOURS:
        raise TrafficError(f"hours must be above 0 and at most {MAX_HOURS}", "hours")
    return hours


def can_of(item: dict, declared) -> dict:
    """Whether the cockpit can do a need's action, and how. Never a button that only pretends:
    follow_up runs ``a2a.py get`` (verb a2a_follow_up) for an outbound task of a declared peer;
    approve and resend have no generic backend yet (the approver is the agent's own command, a resend
    needs the wording), so they are shown disabled with the reason."""
    if item["action"] == "follow_up":
        if item["direction"] != "out" or not item.get("task_id"):
            return {"ok": False, "why": "no_task_id"}
        if not item.get("peer") or not declared(item["peer"]):
            return {"ok": False, "why": "peer_not_declared"}
        return {"ok": True, "verb": "a2a_follow_up", "args": {"peer": item["peer"], "task": item["task_id"]}}
    if item["action"] == "view":
        return {"ok": True, "verb": None}
    return {"ok": False, "why": "no_backend"}


def traffic(root: Path, hours_raw: str = "", peer: str = "", declared=lambda peer: False) -> dict:
    """Overview and Health of the last ``hours``, for one peer or all; what waits on me and the tiles
    for the whole journal, whatever the window."""
    hours = hours_of(hours_raw)
    if peer and not PEER_RE.match(peer):
        raise TrafficError("not a peer id", "peer")
    lib = library()
    settings = lib.load_settings(root)
    now = datetime.now(timezone.utc)
    everything = lib.read_events(settings.dir)
    events = lib.read_events(settings.dir, since=now - timedelta(hours=hours))
    content = lib.read_content(settings.dir)
    over = lib.overview(events, now=now, hours=hours, peer=peer or None, settings=settings, content=content)
    # the peer filter lists every peer of the window, whichever one is picked
    every = lib.health(events, now=now, hours=hours, settings=settings)
    health = lib.health(events, now=now, hours=hours, peer=peer or None, settings=settings)
    cards = lib.health_cards(events, now=now, hours=hours, peer=peer or None, settings=settings)
    needs = [{**item, "can": can_of(item, declared)} for item in lib.needs(everything, now=now, settings=settings)]
    return {"overview": lib.plain(over), "health": lib.plain(health), "health_cards": lib.plain(cards),
            "needs": lib.plain(needs), "kpis": lib.plain(lib.kpis(everything, now=now, settings=settings)),
            "peers": sorted(every["peers"]), "warnings": list(settings.warnings)}


def exchange(root: Path, ident: str, direction: str = "") -> dict | None:
    if not ID_RE.match(ident or ""):
        raise TrafficError("not a task or message id", "id")
    if direction not in ("", "in", "out"):
        raise TrafficError("direction must be in or out", "direction")
    lib = library()
    settings = lib.load_settings(root)
    found = lib.exchange(lib.read_events(settings.dir), ident, settings=settings, direction=direction or None,
                         content=lib.read_content(settings.dir))
    return lib.plain(found) if found else None


def log(root: Path, hours_raw: str = "", peer: str = "", direction: str = "", event: str = "", q: str = "",
        events: str = "") -> dict:
    """The Log view: every event newest first, filtered (``a2a_journal.py log --json``)."""
    hours = hours_of(hours_raw)
    lib = library()
    if peer and not PEER_RE.match(peer):
        raise TrafficError("not a peer id", "peer")
    if direction not in ("", "in", "out"):
        raise TrafficError("direction must be in or out", "direction")
    if event and event not in lib.EVENTS:
        raise TrafficError("not an event of the journal", "event")
    types = [x for x in events.split(",") if x] if events else []
    if len(types) > len(lib.EVENTS) or any(x not in lib.EVENTS for x in types):
        raise TrafficError("events: a comma list of event types of the journal", "events")
    if not Q_RE.match(q):
        raise TrafficError("search for a piece of an id: letters, digits, . _ : -", "q")
    settings = lib.load_settings(root)
    now = datetime.now(timezone.utc)
    seen = lib.read_events(settings.dir, since=now - timedelta(hours=hours))
    return lib.plain(lib.log(seen, now=now, hours=hours, peer=peer or None, direction=direction or None,
                             event=event or None, q=q or None, settings=settings, types=types))
