"""Shared test setup for the runtime suite."""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _tasks_in_memory(monkeypatch):
    """Apps built from a checked-in instance (``_template``) must not write a task
    database into the repo. A test that needs the durable store builds its own
    ``SqliteTaskStore`` under ``tmp_path``."""
    monkeypatch.setenv("AGENT_TASK_STORE", "memory")


@pytest.fixture(autouse=True)
def _journal_in_tmp(monkeypatch, tmp_path):
    """The A2A journal (``_runtime/journal.py``) writes under the Bridge's ``.bridge/``
    by default; every test writes into its own tmp folder instead, at level states."""
    monkeypatch.setenv("A2A_JOURNAL_DIR", str(tmp_path / "a2a-journal-default"))
    monkeypatch.delenv("A2A_JOURNAL_LEVEL", raising=False)
