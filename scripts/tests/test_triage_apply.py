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


def item(root, iid, summary="Nightly check green", kind="finding", gate="free", source="tester", key=None, action=None):
    d = root / "work" / "inbox" / iid
    (d / "events").mkdir(parents=True)
    (d / "item.yaml").write_text(f"schema_version: 1\ncreated: '2026-10-08T09:00'\nfrom: {source}\nkind: {kind}\n"
                                 f"summary: '{summary}'\ngate: {gate}\nurgency: later\n"
                                 + (f"key: '{key}'\n" if key else "")
                                 + (f"action: {json.dumps({'argv': action})}\n" if action else ""), encoding="utf-8")


def box(root, today=None):
    """The inbox as the test reads it; `today` pins its clock, so a deferral is read against the day `apply` ran on."""
    clock = {"clock": lambda: dt.datetime.combine(today, dt.time(9, 0))} if today else {}
    return inbox_mod.Inbox(root / "work" / "inbox", actor="tester", **clock)


@pytest.fixture()
def repo(tmp_path):
    (tmp_path / "work" / "inbox").mkdir(parents=True)
    (tmp_path / "work" / "log.md").write_text("## Wed 30.09\n\n| Timestamp | Glyph | Context | What |\n|---|---|---|---|\n",
                                              encoding="utf-8")
    return tmp_path


def policy(root, text):
    (root / "bridge-config.yaml").write_text("work:\n  review:\n    apply:\n" + text, encoding="utf-8")


def last(root, items, at=None, version=None):
    """The last run as triage.py keeps it; a task row records the digest of its STATUS.md as it is now"""
    at = at or (dt.datetime.now() - dt.timedelta(seconds=5))
    for x in items:
        path = root / "work" / "tasks" / x["key"].split(":", 1)[1] / "STATUS.md"
        if x["key"].startswith("task:") and "digest" not in x and path.is_file():
            x["digest"] = triage.task_digest(path.read_text(encoding="utf-8"))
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
    then = box(repo, dt.date(2026, 11, 29))   # a deferral until 2026-12-06 reads as deferred only before that day
    green, wait = then.get("20261008-0900-green-a1b2"), then.get("20261008-0901-wait-c3d4")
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
    item(repo, "20261008-0902-mine-e5f6", gate="only-you")
    item(repo, "20261008-0903-ruled-a7b8")
    item(repo, "20261008-0904-prop-c9d0", source="triage", kind="decision", key="triage:propose-close:org/app#5")
    item(repo, "20261008-0905-merge-e1f2", summary="PR 70 is green", kind="decision", action=["gh", "pr", "merge", "70"])
    item(repo, "20261008-0906-send-a3b4", summary="Reply to Alex", kind="finding",
         action=["python3", "skills/mail-draft/send.py", "--to", "alex@example.com"])
    item(repo, "20261008-0907-draft-c5d6", summary="Offer for Kim", kind="draft")
    last(repo, [row("inbox:20261008-0902-mine-e5f6", "close"),
                row("inbox:20261008-0903-ruled-a7b8", "close", rule="asked"),
                row("inbox:20261008-0904-prop-c9d0", "close"),
                row("inbox:20261008-0905-merge-e1f2", "close"),
                row("inbox:20261008-0906-send-a3b4", "close"),
                row("inbox:20261008-0907-draft-c5d6", "close")])
    policy(repo, "      inbox: [close, waiting]\n      task: [close, waiting, stale]\n")
    before = tree(repo)
    out = triage.apply(repo, run=no_run)
    assert tree(repo) == before and not any(s["done"] for s in out["steps"])
    reasons = {s["key"]: s["skipped"] for s in out["steps"]}
    assert set(reasons) == {"inbox:20261008-0902-mine-e5f6", "inbox:20261008-0903-ruled-a7b8",
                            "inbox:20261008-0904-prop-c9d0", "inbox:20261008-0905-merge-e1f2",
                            "inbox:20261008-0906-send-a3b4", "inbox:20261008-0907-draft-c5d6"}
    assert all(reasons.values())


def test_wording_alone_never_makes_an_item_untouchable(repo):
    """"deploy" in a title is a word, not an act: the outbound rule took the AI's doer, never the person's close"""
    task(repo, "deploy-log", title="Read the deploy log and find why the build fails")
    item(repo, "20261008-0908-words-e7f8", summary="Send-out of the newsletter went fine, 40 mails posted")
    last(repo, [row("task:deploy-log", "close", title="Read the deploy log and find why the build fails", rule="outbound"),
                row("inbox:20261008-0908-words-e7f8", "close", rule="outbound")])
    policy(repo, "      inbox: [close]\n      task: [close]\n")
    out = triage.apply(repo, run=no_run)
    assert {s["key"] for s in out["steps"] if s["done"]} == {"task:deploy-log", "inbox:20261008-0908-words-e7f8"}
    assert not (repo / "work" / "tasks" / "deploy-log").exists()
    assert box(repo).get("20261008-0908-words-e7f8").state == "done"


def test_a_touch_or_a_checkout_that_changes_no_content_does_not_block(repo):
    world(repo)
    policy(repo, "      task: [close]\n")
    path = repo / "work" / "tasks" / "alpha" / "STATUS.md"
    later = (dt.datetime.now() + dt.timedelta(minutes=5)).timestamp()
    os.utime(path, (later, later))                           # same bytes, a new mtime
    out = triage.apply(repo, run=no_run)
    assert [s["key"] for s in out["steps"] if s["done"]] == ["task:alpha"]


def test_the_describe_pass_writing_a_brief_is_no_change_of_the_persons(repo):
    world(repo)
    policy(repo, "      task: [close]\n")
    triage._task().write_brief(repo, "alpha", {"goal": "Ship the importer", "by": "claude-haiku-5-5",
                                                "at": "2026-11-29"})
    assert "brief:" in (repo / "work" / "tasks" / "alpha" / "STATUS.md").read_text()
    out = triage.apply(repo, run=no_run)
    assert [s["key"] for s in out["steps"] if s["done"]] == ["task:alpha"]


def test_a_task_row_without_a_digest_is_skipped(repo):
    task(repo, "alpha")
    last(repo, [row("task:alpha", "close", digest=None)])
    policy(repo, "      task: [close]\n")
    out = triage.apply(repo, run=no_run)
    assert out["steps"][0]["skipped"] and (repo / "work" / "tasks" / "alpha").is_dir()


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


def test_apply_refuses_the_items_whose_model_call_failed(repo):
    world(repo)
    last(repo, [row("task:alpha", "close", failed=True), row("inbox:20261008-0900-green-a1b2", "close", failed=True),
                row("task:gamma", "stale", reason="no activity for 60 days")])
    policy(repo, "      inbox: [close]\n      task: [close, stale]\n")
    out = triage.apply(repo, run=no_run)
    skipped = {s["key"]: s["skipped"] for s in out["steps"] if s.get("skipped")}
    assert set(skipped) == {"task:alpha", "inbox:20261008-0900-green-a1b2"} and all("failed" in v for v in skipped.values())
    assert [s["key"] for s in out["steps"] if s["done"]] == ["task:gamma"]


def test_apply_never_turns_a_wait_on_the_person_into_task_wait(repo):
    task(repo, "push")
    last(repo, [row("task:push", "waiting", on="Kim", reason="waits on Kim: approval for the push")])
    (repo / "bridge-config.yaml").write_text("cockpit:\n  person_name: Kim Example\nwork:\n  review:\n    apply:\n"
                                             "      task: [waiting]\n", encoding="utf-8")
    out = triage.apply(repo, run=no_run)
    assert out["steps"][0]["skipped"] and "blocked_by" not in (repo / "work" / "tasks" / "push" / "STATUS.md").read_text()


def test_apply_skips_an_item_left_without_an_answer(repo):
    world(repo)
    last(repo, [row("task:alpha", "close", unanswered=True)])
    policy(repo, "      task: [close]\n")
    assert triage.apply(repo, run=no_run)["steps"][0]["skipped"]


def test_a_look_again_day_that_is_today_or_past_becomes_the_default_week(repo):
    task(repo, "old")
    task(repo, "now")
    item(repo, "20261008-0902-past-e5f6", summary="Ask Kim about the export")
    last(repo, [row("task:old", "waiting", on="Alex", until="2026-11-18", reason="Alex answers"),
                row("task:now", "waiting", on="Alex", until="2026-11-29"),
                row("inbox:20261008-0902-past-e5f6", "waiting", on="Kim", until="2026-11-17")])
    policy(repo, "      inbox: [waiting]\n      task: [waiting]\n")
    out = triage.apply(repo, run=no_run, today=dt.date(2026, 11, 29))
    steps = {s["key"]: s for s in out["steps"] if s["done"]}
    assert steps["task:old"]["what"] == "task wait old until 2026-12-06 on Alex"
    assert steps["task:now"]["what"] == "task wait now until 2026-12-06 on Alex"
    assert "2026-11-18" in steps["task:old"]["why"] and "Alex answers" in steps["task:old"]["why"]
    assert "quiet_until: 2026-12-06" in (repo / "work" / "tasks" / "old" / "STATUS.md").read_text()
    assert box(repo).get("20261008-0902-past-e5f6").deferral["until"] == "2026-12-06"
    assert "2026-11-17" in steps["inbox:20261008-0902-past-e5f6"]["why"]
