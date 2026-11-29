"""The A2A journal, inbound side (docs/a2a-journal.md).

One implementation serves both directions: ``skills/a2a/scripts/a2a_journal.py`` in
the same repo. The runtime loads it by path, so the agents/ project needs no install
step and no second copy that could drift. Without the file (an agents/ folder copied
out alone) every write is a no-op and the agent runs as before.

Every event names the agent instance and the direction ``in``. The settings come from
the Bridge's ``bridge-config.yaml`` (``a2a.journal``), the same block the outbound side
reads, with ``A2A_JOURNAL_DIR`` and ``A2A_JOURNAL_LEVEL`` as overrides. A write that
fails is said once on stderr and never reaches the caller: the journal must not change
an answer.
"""
from __future__ import annotations

import importlib.util
import logging
import sys
from pathlib import Path

from .config import PROJECT_ROOT

logger = logging.getLogger(__name__)

LIBRARY = PROJECT_ROOT / "skills" / "a2a" / "scripts" / "a2a_journal.py"
_loaded: dict[str, object] = {}


def _library():
    """The journal module, loaded once from ``LIBRARY``; None when it is not there."""
    key = str(LIBRARY)
    if key in _loaded:
        return _loaded[key]
    module = None
    if Path(LIBRARY).is_file():
        try:
            spec = importlib.util.spec_from_file_location("a2a_journal", LIBRARY)
            module = importlib.util.module_from_spec(spec)
            sys.modules.setdefault("a2a_journal", module)
            spec.loader.exec_module(module)
        except Exception:  # noqa: BLE001 — a broken library leaves the agent running
            logger.exception("journal: library at %s did not load", LIBRARY)
            module = None
    _loaded[key] = module
    return module


class NullJournal:
    """Writes nothing. What the runtime holds when the library is missing."""

    settings = None

    def record(self, event: str, **_fields):
        return None


class AgentJournal:
    """The library's Journal with the agent's name and direction ``in`` filled in."""

    def __init__(self, journal, instance: str) -> None:
        self._journal = journal
        self.instance = instance
        self.settings = journal.settings

    def record(self, event: str, *, direction: str = "in", peer: str | None = None, **fields):
        try:
            return self._journal.record(event, direction=direction, peer=peer, agent=self.instance, **fields)
        except Exception:  # noqa: BLE001 — the journal never breaks an answer
            return None


def open_journal(instance: str, root: Path | None = None):
    """The journal for agent ``instance`` of the Bridge at ``root`` (default: this repo)."""
    lib = _library()
    if lib is None:
        return NullJournal()
    try:
        settings = lib.load_settings(Path(root or PROJECT_ROOT))
        for warning in settings.warnings:
            logger.warning("journal: %s", warning)
        return AgentJournal(lib.Journal(settings), instance)
    except Exception:  # noqa: BLE001
        logger.exception("journal: not opened; the agent runs without it")
        return NullJournal()


def trace_id_from_headers(headers) -> str | None:
    """The trace id of a W3C ``traceparent`` header, or None when absent or malformed."""
    lib = _library()
    if lib is None or not headers:
        return None
    try:
        value = headers.get("traceparent") if hasattr(headers, "get") else None
        return lib.trace_id_of(value)
    except Exception:  # noqa: BLE001
        return None


def trace_id_of_context(context) -> str | None:
    """The trace id the caller sent, read from the headers the A2A SDK keeps on the call context."""
    call = getattr(context, "call_context", None)
    state = getattr(call, "state", None) or {}
    return trace_id_from_headers(state.get("headers") if isinstance(state, dict) else None)
