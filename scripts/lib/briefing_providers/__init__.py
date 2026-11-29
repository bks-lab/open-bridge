# SPDX-License-Identifier: MIT
"""Tracker adapters for scripts/briefing.py, one module per provider.

Contract of a module: `collect(section, ctx) -> list[dict]`, items in the
normalized schema of trackers/README.md (id, title, state, raw_state, type,
assignee, assigned_to_me, url, changed_at, project, tracker, labels, priority,
category). `ctx.run(argv, timeout=)` runs a CLI and returns stdout,
`ctx.http(method, url, headers, body)` returns parsed JSON, `ctx.secret(ref)`
returns the value behind a reference URI, `ctx.account(section)` reads the
section's `account_ref` file. Each raises `SourceError` (from briefing) on
failure; the engine turns it into an error line, never an abort.

Optional second entry point: `lookup(refs, section, ctx) -> {ref: {state, done, merged, text}}`, the state
and the start of the text of items the provider owns, given their row ids. Read only, one batched call where the
system allows it, within the context's time limit. The triage (scripts/triage.py) reads tracker evidence
through `evidence()` below, which turns any failure (no CLI, no login, no account, a time limit) into no
evidence, never an error. An adapter that cannot fetch an item returns {} and says why in its docstring.

Every adapter is tested against recorded answers in
scripts/tests/fixtures/briefing/<provider>/. The prose playbooks in
trackers/*.md stay the documentation of each system.
"""
from __future__ import annotations

import importlib

MODULES = {
    "github": "github",
    "github-board": "github_board",
    "github-work": "github_work",
    "gitlab": "gitlab",
    "ado": "ado",
    "jira": "jira",
    "linear": "linear",
}


def get(name):
    if name not in MODULES:
        raise KeyError(f"unknown tracker provider {name!r}; known: {', '.join(MODULES)}")
    return importlib.import_module(f"{__name__}.{MODULES[name]}")


def source_error(message: str) -> Exception:
    """The engine's SourceError, without a circular import at module load."""
    import sys
    engine = sys.modules.get("briefing")
    cls = getattr(engine, "SourceError", RuntimeError)
    return cls(message)


def load_json(text: str, what: str):
    import json
    try:
        return json.loads(text)
    except ValueError:
        raise source_error(f"{what}: output is not JSON") from None


TEXT_MAX = 500          # characters of an item's text the evidence carries


def clip(text, n: int = TEXT_MAX) -> str | None:
    """An item's text as one plain line, cut to n characters; None when there is none."""
    line = " ".join(str(text or "").split())
    if not line:
        return None
    return line if len(line) <= n else line[: n - 1] + "…"


def found(state, done: bool, text=None, merged=None) -> dict:
    """One entry of a lookup answer, the same shape for every provider."""
    return {"state": str(state) if state is not None else "unknown", "done": bool(done),
            "merged": merged if isinstance(merged, bool) else None, "text": clip(text)}


def evidence(provider: str, refs: list, section: dict, ctx) -> dict:
    """{ref: {state, done, merged, text}} for the refs `provider` owns, through its adapter's `lookup`. An unknown
    provider, an adapter without lookup, no refs, or any failure on the way is {}: evidence is a bonus, and a
    missing CLI or credential must never stop the run that asked."""
    refs = [str(r) for r in dict.fromkeys(refs or []) if r]
    if not refs or provider not in MODULES:
        return {}
    try:
        got = get(provider).lookup(refs, dict(section or {}), ctx)
    except Exception:  # noqa: BLE001 - no evidence rather than a failed caller
        return {}
    wanted = set(refs)
    return {k: v for k, v in (got or {}).items() if k in wanted and isinstance(v, dict)} if isinstance(got, dict) else {}
