# SPDX-License-Identifier: MIT
"""Contract for `triage.py apply`: the last run's verdicts take effect, only under the person's policy
(`work.review.apply`, empty by default: no change at all), never on what is the person's, never on what a person
changed after the verdict, never on a tracker item (a close there is a proposal the person answers), and every
step says what it did, why and how to undo it.

Pure logic: the last run is written as .bridge/triage.json directly, no model and no network."""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
SPEC = importlib.util.spec_from_file_location("triage_apply_under_test", ROOT / "scripts" / "triage.py")
triage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(triage)
inbox_mod = triage._task()._module("inbox", ROOT / "scripts" / "inbox.py")


def task(root, slug, extra="", st="doing", title=None):
    d = root / "work" / "tasks" / slug
    d.mkdir(parents=True, exist_ok=True)
    path = d / "STATUS.md"
    path.write_text(f"---\nslug: {slug}\nstatus: {st}\npriority: P2\ncreated: 2026-09-01\nlast_updated: 2026-09-20\n"
                    f"{extra}---\n\n# {title or slug.title()}\n\n## Notes\n\n- 2026-09-01: started\n", encoding="utf-8")
    old = (dt.datetime.now() - dt.timedelta(hours=2)).timestamp()
    os.utime(path, (old, old))


def item(root, iid, summary="Nightly check green", kind="finding", gate="free", source="tester", key=None):
    d = root / "work" / "inbox" / iid
    (d / "events").mkdir(parents=True)
    (d / "item.yaml").write_text(f"schema_version: 1\ncreated: '2026-10-08T09:00'\nfrom: {source}\nkind: {kind}\n"
                                 f"summary: '{summary}'\ngate: {gate}\nurgency: later\n"
                                 + (f"key: '{key}'\n" if key else ""), encoding="utf-8")


def box(root):
    return inbox_mod.Inbox(root / "work" / "inbox", actor="tester")


@pytest.fixture()
def repo(tmp_path):
    (tmp_path / "work" / "inbox").mkdir(parents=True)
    (tmp_path / "work" / "log.md").write_text("## Wed 30.09\n\n| Timestamp | Glyph | Context | What |\n|---|---|---|---|\n",
                                              encoding="utf-8")
    return tmp_path


def policy(root, text):
    (root / "bridge-config.yaml").write_text("work:\n  review:\n    apply:\n" + text, encoding="utf-8")


def last(root, items, at=None, version=None):
    at = at or (dt.datetime.now() - dt.timedelta(seconds=5))
    path = root / ".bridge" / "triage.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, "items": {}, "last": {"at": at.isoformat(timespec="seconds"),
                                                                     "prompt_version": version or triage.PROMPT_VERSION,
                                                                     "items": items}}), encoding="utf-8")


def row(key, verdict, kind=None, reason="the evidence says so", **kw):
    kind = kind or key.split(":", 1)[0].replace("ref", "track")
    return {"key": key, "kind": kind, "title": kw.pop("title", key), "verdict": verdict, "reason": reason,
            "doer": "ai", "rule": None, **kw}


def tree(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted((root / "work").rglob("*")) if p.is_file()}


def no_run(*a, **kw):
    raise AssertionError(f"apply ran a command: {a}")


def world(repo):
    task(repo, "alpha")
    task(repo, "beta")
    task(repo, "gamma")
    item(repo, "20261008-0900-green-a1b2")
    item(repo, "20261008-0901-wait-c3d4", summary="Ask Alex about the export")
    last(repo, [row("task:alpha", "close", reason="PR merged on 08.10."),
                row("task:beta", "waiting", on="Alex", until="2026-12-01"),
                row("task:gamma", "stale", reason="no activity for 60 days"),
                row("inbox:20261008-0900-green-a1b2", "close", reason="a success report, read"),
                row("inbox:20261008-0901-wait-c3d4", "waiting", on="Alex"),
                row("ref:org/app#4", "close", ref="org/app#4", provider="github-board", reason="closed by PR 9")])


def test_with_no_policy_apply_changes_nothing(repo):
    world(repo)
    before = tree(repo)
    out = triage.apply(repo, run=no_run)
    assert out["steps"] == [] and out["proposals"] == [] and out["policy"] == {}
    assert tree(repo) == before and not (repo / ".bridge" / "triage-applied.jsonl").exists()


def test_a_policy_with_junk_values_is_read_as_no_policy(repo):
    world(repo)
    policy(repo, "      inbox: [delete, close_all]\n      task: send\n      tracker: [merge]\n")
    before = tree(repo)
    assert triage.apply(repo, run=no_run)["policy"] == {} and tree(repo) == before


def test_inbox_close_and_waiting_take_effect_with_a_note_and_an_undo(repo):
    world(repo)
    policy(repo, "      inbox: [close, waiting]\n")
    out = triage.apply(repo, run=no_run, today=dt.date(2026, 11, 29))
    done = {s["key"]: s for s in out["steps"] if s["done"]}
    green, wait = box(repo).get("20261008-0900-green-a1b2"), box(repo).get("20261008-0901-wait-c3d4")
    assert green.state == "done" and "a success report, read" in green.events[-1].data["text"]
    assert wait.state == "deferred" and wait.deferral["on"] == "Alex" and wait.deferral["until"] == "2026-12-06"
    assert done["inbox:20261008-0900-green-a1b2"]["undo"].endswith("inbox.py reopen 20261008-0900-green-a1b2")
    assert done["inbox:20261008-0901-wait-c3d4"]["why"]
    # tasks are not in the policy: untouched
    assert (repo / "work" / "tasks" / "alpha" / "STATUS.md").is_file()
    log = [json.loads(x) for x in (repo / ".bridge" / "triage-applied.jsonl").read_text().splitlines()]
    assert {x["key"] for x in log} == set(done) and all(x["what"] and x["why"] and x["undo"] for x in log)


def test_task_close_waiting_and_stale_take_effect(repo):
    world(repo)
    policy(repo, "      task: [close, waiting, stale]\n")
    out = triage.apply(repo, run=no_run, today=dt.date(2026, 11, 29))
    assert not (repo / "work" / "tasks" / "alpha").exists() and list((repo / "work" / "done").glob("*/alpha/STATUS.md"))
    beta = (repo / "work" / "tasks" / "beta" / "STATUS.md").read_text()
    assert 'blocked_by: "Alex"' in beta and "quiet_until: 2026-12-01" in beta
    gamma = (repo / "work" / "tasks" / "gamma" / "STATUS.md").read_text()
    assert "status: backlog" in gamma and "Parked: no activity for 60 days" in gamma
    undo = {s["key"]: s["undo"] for s in out["steps"] if s["done"]}
    assert undo["task:alpha"].endswith("task.py reopen alpha --as doing")
    assert undo["task:beta"].endswith("task.py wait beta --clear")
    assert "task.py status gamma doing --back --last-updated 2026-09-20" in undo["task:gamma"]
    # inbox items are not in the policy: untouched
    assert box(repo).get("20261008-0900-green-a1b2").state == "open"


def test_a_dry_run_lists_the_steps_and_writes_nothing(repo):
    world(repo)
    policy(repo, "      inbox: [close, waiting]\n      task: [close, waiting, stale]\n      tracker: [close]\n")
    before = tree(repo)
    out = triage.apply(repo, dry_run=True, run=no_run)
    assert len([s for s in out["steps"] if not s.get("skipped")]) == 5 and len(out["proposals"]) == 1
    assert tree(repo) == before and not (repo / ".bridge" / "triage-applied.jsonl").exists()


def test_apply_never_writes_a_tracker_item_it_files_a_proposal_the_person_answers(repo):
    world(repo)
    policy(repo, "      tracker: [close]\n")
    out = triage.apply(repo, run=no_run)
    (prop,) = out["proposals"]
    filed = [i for i in box(repo).open_items() if i.key == "triage:propose-close:org/app#4"]
    assert len(filed) == 1 and filed[0].gate == "your-yes" and filed[0].kind == "decision"
    assert "closed by PR 9" in (filed[0].detail or "") and filed[0].summary.startswith("Close with evidence")
    argv = filed[0].action["argv"]          # on the person's yes: the board's review column, never a direct close
    assert "issue_transition.py" in argv[1] and argv[argv.index("--root") + 2:argv.index("--root") + 4] == ["review", "org/app#4"]
    assert prop["undo"].endswith(f"inbox.py drop {filed[0].id}")
    # a second apply files no second proposal
    triage.apply(repo, run=no_run)
    assert len([i for i in box(repo).open_items() if i.key == "triage:propose-close:org/app#4"]) == 1


def test_a_tracker_without_a_write_path_gets_a_proposal_that_stays_a_note(repo):
    last(repo, [row("ref:ACME-7", "close", ref="ACME-7", provider="jira", reason="Done in Jira")])
    policy(repo, "      tracker: [close]\n")
    triage.apply(repo, run=no_run)
    (filed,) = box(repo).open_items()
    assert filed.action is None and filed.closer == "person" and "Done in Jira" in filed.detail


def test_apply_never_touches_what_is_the_persons(repo):
    task(repo, "send-offer", title="Send the offer to the customer")
    item(repo, "20261008-0902-mine-e5f6", gate="only-you")
    item(repo, "20261008-0903-ruled-a7b8")
    item(repo, "20261008-0904-prop-c9d0", source="triage", kind="decision", key="triage:propose-close:org/app#5")
    last(repo, [row("task:send-offer", "close", title="Send the offer to the customer"),
                row("inbox:20261008-0902-mine-e5f6", "close"),
                row("inbox:20261008-0903-ruled-a7b8", "close", rule="asked"),
                row("inbox:20261008-0904-prop-c9d0", "close")])
    policy(repo, "      inbox: [close, waiting]\n      task: [close, waiting, stale]\n")
    before = tree(repo)
    out = triage.apply(repo, run=no_run)
    assert tree(repo) == before and not any(s["done"] for s in out["steps"])
    reasons = {s["key"]: s["skipped"] for s in out["steps"]}
    assert set(reasons) == {"task:send-offer", "inbox:20261008-0902-mine-e5f6", "inbox:20261008-0903-ruled-a7b8",
                            "inbox:20261008-0904-prop-c9d0"}
    assert all(reasons.values())


def test_apply_skips_what_a_person_changed_after_the_verdict(repo):
    world(repo)
    policy(repo, "      inbox: [close, waiting]\n      task: [close, waiting, stale]\n")
    b = box(repo)
    b.event("20261008-0900-green-a1b2", "defer", until="2026-12-24")
    b.reopen("20261008-0900-green-a1b2")                     # deferred and taken back: open, but touched
    path = repo / "work" / "tasks" / "alpha" / "STATUS.md"
    path.write_text(path.read_text() + "- 2026-11-29: Kim: still needs the docs\n")   # edited after the verdict
    out = triage.apply(repo, run=no_run)
    skipped = {s["key"]: s["skipped"] for s in out["steps"] if s.get("skipped")}
    assert "inbox:20261008-0900-green-a1b2" in skipped and "task:alpha" in skipped
    assert b.get("20261008-0900-green-a1b2").state == "open" and path.is_file()
    assert {s["key"] for s in out["steps"] if s["done"]} == {"task:beta", "task:gamma", "inbox:20261008-0901-wait-c3d4"}


def test_no_last_run_is_nothing_to_apply(repo):
    policy(repo, "      inbox: [close]\n")
    out = triage.apply(repo, run=no_run)
    assert out["steps"] == [] and out["at"] is None


def test_the_cli_prints_json(repo, capsys):
    world(repo)
    assert triage.main(["--root", str(repo), "apply", "--dry-run", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["steps"] == [] and out["policy"] == {}


def test_a_run_from_before_apply_existed_is_not_applied(repo):
    """an older run carries no `rule` per item: what a hard rule gave the person cannot be told apart"""
    world(repo)
    last(repo, [row("inbox:20261008-0900-green-a1b2", "close")], version=4)
    policy(repo, "      inbox: [close]\n")
    out = triage.apply(repo, run=no_run)
    assert out["steps"] == [] and "again" in out["refused"]
    assert box(repo).get("20261008-0900-green-a1b2").state == "open"


def test_a_row_with_no_tracker_behind_it_gets_no_proposal(repo):
    last(repo, [row("ref:2026-10/acme-sdet", "close", ref="2026-10/acme-sdet", provider=None)])
    policy(repo, "      tracker: [close]\n")
    out = triage.apply(repo, run=no_run)
    assert out["proposals"] == [] and box(repo).open_items() == []
    assert out["steps"][0]["skipped"]
