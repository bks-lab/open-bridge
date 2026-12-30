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


def run(name, conclusion=None, status="COMPLETED", at="2026-12-30T10:00:00Z", done=None, workflow="ci", app="github-actions"):
    return {"name": name, "conclusion": conclusion, "status": status, "startedAt": at, "completedAt": (done or at) if status == "COMPLETED" else None,
            "checkSuite": {"app": {"slug": app}, "workflowRun": {"workflow": {"name": workflow}} if workflow else None}}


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


@pytest.mark.parametrize("contexts, rollup, word", [
    # the same check name in two workflows is two checks: the red one stays red
    ([run("build", "FAILURE", at="2026-12-30T10:05:00Z", workflow="lint"), run("build", "SUCCESS", at="2026-12-30T10:07:00Z", workflow="ci")], "FAILURE", "failing"),
    # the same name from two apps without a workflow is two checks as well
    ([run("scan", "FAILURE", workflow=None, app="scanner"), run("scan", "SUCCESS", at="2026-12-30T10:07:00Z", workflow=None, app="other")], "FAILURE", "failing"),
    # within one workflow the run that started last wins: a re-run started at 10:01 still runs beside one done at 10:05
    ([run("build", "SUCCESS", at="2026-12-30T10:00:00Z", done="2026-12-30T10:05:00Z"), run("build", None, "IN_PROGRESS", at="2026-12-30T10:01:00Z")], "PENDING", "running"),
    # and a re-run that started later and passed beats the red one before it, by start, not by completion
    ([run("build", "FAILURE", at="2026-12-30T10:00:00Z", done="2026-12-30T10:30:00Z"), run("build", "SUCCESS", at="2026-12-30T10:10:00Z", done="2026-12-30T10:20:00Z")], "SUCCESS", "passed"),
    # the rollup of the commit is never overruled toward green
    ([run("build", "SUCCESS")], "FAILURE", "failing"),
    ([run("build", "SUCCESS")], "ERROR", "failing"),
    ([run("build", "SUCCESS"), run("e2e", None, "IN_PROGRESS")], "FAILURE", "running"),
])
def test_checks_are_grouped_by_workflow_and_name_and_the_latest_start_wins(contexts, rollup, word):
    assert pull_ci.ci_of(contexts, rollup, None)["ci"] == word


def test_the_query_asks_for_the_workflow_and_app_of_each_check():
    assert "checkSuite" in pull_ci.CONTEXTS and "workflowRun" in pull_ci.CONTEXTS and "app { slug }" in pull_ci.CONTEXTS


def test_a_node_with_neither_name_nor_time_still_counts_once():
    assert pull_ci.ci_of([{"conclusion": "SUCCESS", "status": "COMPLETED"}, "junk", None], "SUCCESS", None)["ci"] == "passed"


def test_the_query_parts_are_the_ones_both_ask():
    assert "startedAt" in pull_ci.CONTEXTS and "completedAt" in pull_ci.CONTEXTS and "createdAt" in pull_ci.CONTEXTS
    assert "requiredStatusCheckContexts" in pull_ci.REQUIRED
