# SPDX-License-Identifier: MIT
"""One meaning of a pull request's CI for the cockpit and task.py (lib/pull_ci.py): the latest run of each check counts,
red beats running, a cancelled run is no result, and green says whether the required checks could be read."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from lib import pull_ci  # noqa: E402


def run(name, conclusion=None, status="COMPLETED", at="2026-12-30T10:00:00Z"):
    return {"name": name, "conclusion": conclusion, "status": status, "startedAt": at, "completedAt": at if status == "COMPLETED" else None}


def status(context, state, at="2026-12-30T10:00:00Z"):
    return {"context": context, "state": state, "createdAt": at}


@pytest.mark.parametrize("contexts, rollup, required, word, known", [
    ([status("deploy/preview", "EXPECTED")], "EXPECTED", None, "not_started", False),                    # never reported
    ([run("build", "CANCELLED"), run("build", "FAILURE", at="2026-12-30T10:05:00Z")], "FAILURE", None, "failing", False),
    ([run("build", "FAILURE"), run("build", "CANCELLED", at="2026-12-30T10:05:00Z")], "FAILURE", None, "cancelled", False),
    ([run("tests", "CANCELLED"), run("tests", "SUCCESS", at="2026-12-30T11:00:00Z")], "SUCCESS", [], "passed", True),  # a green re-run
    ([run("tests", "FAILURE"), run("e2e", None, "IN_PROGRESS")], "PENDING", None, "failing", False),   # red even while others run
    ([run("tests", "SUCCESS"), run("e2e", None, "QUEUED")], "PENDING", None, "running", False),
    ([status("ci/legacy", "PENDING")], "PENDING", None, "running", False),
    ([run("tests", "TIMED_OUT")], "FAILURE", None, "failing", False),
    ([run("tests", "ACTION_REQUIRED")], "FAILURE", None, "failing", False),
    ([status("ci/legacy", "ERROR")], "ERROR", None, "failing", False),
    ([run("tests", "SUCCESS"), run("lint", "SKIPPED"), run("x", "NEUTRAL")], "SUCCESS", None, "passed", False),  # required not readable
    ([run("tests", "SUCCESS")], "SUCCESS", ["tests", "e2e"], "not_started", True),                      # a required one never ran
    ([run("tests", "SUCCESS")], "SUCCESS", ["tests"], "passed", True),
    ([], None, None, "not_started", False),
    ([run("tests", "CANCELLED")], "FAILURE", [], "cancelled", True),
])
def test_one_meaning_of_ci(contexts, rollup, required, word, known):
    assert pull_ci.ci_of(contexts, rollup, required) == {"ci": word, "required_known": known}


def test_a_node_with_neither_name_nor_time_still_counts_once():
    assert pull_ci.ci_of([{"conclusion": "SUCCESS", "status": "COMPLETED"}, "junk", None], "SUCCESS", None)["ci"] == "passed"


def test_the_query_parts_are_the_ones_both_ask():
    assert "startedAt" in pull_ci.CONTEXTS and "completedAt" in pull_ci.CONTEXTS and "createdAt" in pull_ci.CONTEXTS
    assert "requiredStatusCheckContexts" in pull_ci.REQUIRED
