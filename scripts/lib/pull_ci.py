# SPDX-License-Identifier: MIT
"""What the CI of a pull request says: one meaning for the cockpit (briefing.py detail) and task.py, so they cannot
disagree. Both ask GitHub with the same parts of a query (CONTEXTS, REQUIRED) and read the answer with `ci_of`.

- **The latest run of each check counts**: runs are grouped by their workflow (or, without one, their app) and their
  name, never by the name alone, so a red `build` of one workflow is not hidden by a green `build` of another. Within a
  group the run that STARTED last wins, since a re-run always starts later: a cancelled run beside a green re-run is
  green, and a group whose last started run still runs is running, whatever finished beside it.
- **Red beats running**: any latest run that failed, errored, timed out or asks for an action is red, also while others run.
- Else anything that runs is `running`; else a required check that never reported (a context in EXPECTED, or a name the
  branch protection requires that is not there) is `not_started`; else a latest cancelled run is `cancelled`, no result;
  else no check at all is `not_started`; else it is green (`passed`).
- **The commit's rollup is never overruled toward green**: where GitHub's rollup says FAILURE or ERROR and the checks
  read green, the answer is red.
- `required_known`: whether the required checks could be read. Without that (branchProtectionRule is null without admin
  rights, and rulesets are not read) green says "required checks unknown"; it still counts as the CI having spoken.
"""
from __future__ import annotations

from typing import Any

RED = {"FAILURE", "ERROR", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE"}
RUNNING = {"IN_PROGRESS", "QUEUED", "PENDING", "WAITING", "REQUESTED"}
CONTEXTS = ("contexts(first: 100) { totalCount nodes { ... on CheckRun { name conclusion status startedAt completedAt "
            "checkSuite { app { slug } workflowRun { workflow { name } } } } "
            "... on StatusContext { context state createdAt } } }")
REQUIRED = "baseRef { branchProtectionRule { requiredStatusCheckContexts } }"


def _name(node: dict) -> str:
    return str(node.get("name") or node.get("context") or "")


def _group(node: dict) -> tuple[str, str]:
    """(workflow or app, check name): a status context has neither, it is its own kind"""
    if "context" in node and "name" not in node:
        return ("status", _name(node))
    suite = node.get("checkSuite") if isinstance(node.get("checkSuite"), dict) else {}
    run = suite.get("workflowRun") if isinstance(suite.get("workflowRun"), dict) else {}
    flow = run.get("workflow") if isinstance(run.get("workflow"), dict) else {}
    app = suite.get("app") if isinstance(suite.get("app"), dict) else {}
    return (str(flow.get("name") or app.get("slug") or ""), _name(node))


def _started(node: dict) -> str:
    return str(node.get("startedAt") or node.get("createdAt") or "")


def latest(contexts: Any) -> list[dict]:
    """The run of each (workflow or app, name) that started last, in the order of the groups' first appearance; of two
    that started at the same time, the later in the list"""
    newest: dict[tuple, dict] = {}
    for node in contexts if isinstance(contexts, list) else []:
        if not isinstance(node, dict):
            continue
        key = _group(node)
        if key not in newest or _started(node) >= _started(newest[key]):
            newest[key] = node
    return list(newest.values())


def ci_of(contexts: Any, rollup: str | None, required: Any) -> dict:
    """{ci, required_known}: `ci` one of failing, running, not_started, cancelled, passed. `contexts`: the nodes of the
    last commit's statusCheckRollup; `rollup`: its state; `required`: the names the branch protection requires, None
    where they cannot be read"""
    runs = latest(contexts)
    known = isinstance(required, list)
    result = lambda n: str(n.get("conclusion") or n.get("state") or "").upper()   # noqa: E731
    word = None
    if any(result(n) in RED for n in runs):
        word = "failing"
    elif any(str(n.get("status") or "").upper() in RUNNING or (not n.get("status") and result(n) == "PENDING") for n in runs):
        word = "running"
    elif any(result(n) == "EXPECTED" for n in runs) or (known and any(r not in {_name(n) for n in runs} for r in required if isinstance(r, str))):
        word = "not_started"
    elif any(result(n) == "CANCELLED" for n in runs):
        word = "cancelled"
    elif not runs:
        word = "not_started"
    else:
        word = "passed"
    if word == "passed" and str(rollup or "").upper() in ("FAILURE", "ERROR"):
        word = "failing"            # GitHub's own reading of the commit is red: never read it greener
    return {"ci": word, "required_known": known}
