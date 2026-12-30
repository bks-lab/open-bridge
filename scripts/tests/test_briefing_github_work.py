# SPDX-License-Identifier: MIT
"""The github-work tracker: one row per piece of GitHub work, and the steps a person starts on it.

Two sections (your issues and PRs, the boards) showed the same card twice and disagreed (an issue
`open` in one, `In Progress` in the other, live 2026-10-17), and Do it on a GitHub row gave the agent a
title and a link and nothing else. github-work merges both by id, names the board, the pull requests
that close the issue, the Bridge task that syncs it and the inbox item an agent was started on, and
offers steps whose prompt carries all of it. A step runs nothing itself: `briefing.py act` hands back
the tab to start. Recorded answers only, never a live GitHub."""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "scripts" / "tests" / "fixtures" / "briefing"
sys.dont_write_bytecode = True
if "briefing" in sys.modules:
    bf = sys.modules["briefing"]
else:
    spec = importlib.util.spec_from_file_location("briefing", ROOT / "scripts" / "briefing.py")
    assert spec is not None and spec.loader is not None
    bf = importlib.util.module_from_spec(spec)
    sys.modules["briefing"] = bf
    spec.loader.exec_module(bf)

NOW = dt.datetime(2026, 10, 4, 8, 0)

CARDS = {"items": [
    {"status": "In Progress", "assignees": ["octo"], "labels": [], "title": "Board import drops emoji states",
     "content": {"number": 12, "title": "Board import drops emoji states", "type": "Issue",
                 "repository": "example-org/tool", "updatedAt": "2026-10-03T08:00:00Z",
                 "url": "https://github.com/example-org/tool/issues/12"}},
    {"status": "Todo", "assignees": ["hubot"], "labels": [], "title": "Someone else's card",
     "content": {"number": 50, "title": "Someone else's card", "type": "Issue", "repository": "example-org/tool",
                 "updatedAt": "2026-10-02T08:00:00Z", "url": "https://github.com/example-org/tool/issues/50"}},
]}

# which pull request closes which issue: #31 closes #12
CLOSING = {("example-org/tool", 12): {"closedByPullRequestsReferences": {"nodes": [
    {"number": 31, "url": "https://github.com/example-org/tool/pull/31", "isDraft": False,
     "repository": {"nameWithOwner": "example-org/tool"}}]}},
    ("example-org/tool", 31): {"closingIssuesReferences": {"nodes": [
        {"number": 12, "repository": {"nameWithOwner": "example-org/tool"}}]}}}


def graphql(argv):
    query = argv[-1]
    data = {}
    for alias, owner, name, number in re.findall(
            r'(i\d+): repository\(owner: "([^"]+)", name: "([^"]+)"\) \{ issueOrPullRequest\(number: (\d+)\)', query):
        data[alias] = {"issueOrPullRequest": CLOSING.get((f"{owner}/{name}", int(number)), {})}
    return json.dumps({"data": data})


class FakeRun:
    def __init__(self, answers):
        self.answers = answers
        self.calls: list = []

    def __call__(self, argv, timeout=30, cwd=None):
        self.calls.append(list(argv))
        for prefix, answer in self.answers.items():
            if tuple(argv[: len(prefix)]) == prefix:
                return answer(argv) if callable(answer) else answer
        raise bf.SourceError(f"no recorded answer for {argv[:4]}")


def answers(cards=CARDS):
    issues = (FIX / "github" / "search-issues.json").read_text()
    prs = (FIX / "github" / "search-prs.json").read_text()
    review = (FIX / "github" / "review-requested.json").read_text()
    return {("gh", "api", "user"): '{"login": "octo"}',
            ("gh", "api", "graphql"): graphql,
            ("gh", "search", "issues"): issues,
            ("gh", "search", "prs"): lambda argv: review if "--review-requested" in argv else prs,
            ("gh", "project", "item-list"): json.dumps(cards)}


def bridge(tmp_path: Path, boards: bool = True) -> Path:
    root = tmp_path / "bridge"
    (root / "work" / "inbox").mkdir(parents=True)
    (root / "work" / "tasks").mkdir(parents=True)
    (root / "bridge-config.yaml").write_text(yaml.safe_dump({"integrations": {"github": {"assignee_me": "octo"}}}),
                                             encoding="utf-8")
    if boards:
        (root / "ecosystem.yaml").write_text(yaml.safe_dump({"github_projects": [
            {"org": "example-org", "number": 3, "name": "Tool board"}]}), encoding="utf-8")
        (root / "workflow" / "projects").mkdir(parents=True)
        (root / "workflow" / "projects" / "tool.yaml").write_text(yaml.safe_dump(
            {"project": {"tracker": "github", "org": "example-org", "number": 3}}), encoding="utf-8")
    return root


def task(root: Path, slug: str, bucket: str = "tasks", **fm) -> None:
    d = root / "work" / bucket / slug
    d.mkdir(parents=True)
    fm = {"slug": slug, "status": "doing", **fm}
    (d / "STATUS.md").write_text(f"---\n{yaml.safe_dump(fm)}---\n\n# {slug}\n", encoding="utf-8")


SECTION = {"kind": "tracker", "id": "work", "provider": "github-work", "query": {"owners": ["example-org"]}}


def collect(root, section=SECTION, run=None):
    run = run or FakeRun(answers())
    c = bf.Context(root, now=NOW, run=run)
    sec = bf.collect(root, {"id": "p", "sections": [dict(section)]}, c)["sections"][0]
    assert sec["status"] == "ok", sec.get("reason")
    return {i["id"]: i for i in sec["items"]}, run


# ---------------------------------------------------------------- one row per piece of work

def test_a_card_and_a_search_hit_for_the_same_issue_are_one_row_with_the_board_status(tmp_path):
    rows, _ = collect(bridge(tmp_path))
    row = rows["example-org/tool#12"]
    assert row["state"] == "in_progress" and row["raw_state"] == "In Progress"
    assert row["board"]["name"] == "Tool board" and row["board"]["config"] == "workflow/projects/tool.yaml"
    assert row["group"] == "Tool board" and row["labels"] == ["bug"]       # the label only the search knew
    assert rows["example-org/site#7"]["group"] == "example-org/site"        # not on a board: its repository
    assert "example-org/tool#50" not in rows                                # someone else's card


def test_cards_all_brings_every_open_card_of_the_boards(tmp_path):
    section = dict(SECTION, query={"owners": ["example-org"], "cards": "all"})
    rows, run = collect(bridge(tmp_path), section)
    assert rows["example-org/tool#50"]["assigned_to_me"] is False
    listed = next(c for c in run.calls if c[:3] == ["gh", "project", "item-list"])
    assert listed[-2:] == ["--query", "is:open"]


def test_a_teammates_card_from_cards_all_stands_on_the_page_but_never_in_the_work_rows(tmp_path):
    # cards: all lets the GitHub page filter by every person; Work (Due, Work through) keeps to what is yours, as
    # with cards: mine, so a teammate's card never floods it
    section = dict(SECTION, query={"owners": ["example-org"], "cards": "all"})
    root = bridge(tmp_path)
    rows, _ = collect(root, section)
    assert rows["example-org/tool#50"]["others"] is True
    assert rows["example-org/tool#12"].get("others") is not True, "assigned to you"
    assert all(r.get("others") is not True for rid, r in rows.items() if rid != "example-org/tool#50"), "the search's rows are yours"
    c = bf.Context(root, now=NOW, run=FakeRun(answers()))
    result = bf.collect(root, {"id": "p", "sections": [dict(section)]}, c)
    built = bf._view().build(result, {"id": "p", "sections": [dict(section)]})
    titles = [i["title"] for b in built["buckets"] for i in b["items"]]
    assert "Someone else's card" not in titles
    assert "Board import drops emoji states" in titles
    page = next(s for s in result["sections"] if s["id"] == "work")
    assert any(i["id"] == "example-org/tool#50" for i in page["items"]), "still a row of the page"


def test_a_pull_request_that_closes_a_listed_issue_stands_in_its_row(tmp_path):
    rows, _ = collect(bridge(tmp_path))
    assert "example-org/tool#31" not in rows
    assert rows["example-org/tool#12"]["prs"] == [{"id": "example-org/tool#31", "draft": False,
                                                   "url": "https://github.com/example-org/tool/pull/31"}]
    assert rows["example-org/tool#40"]["category"] == "qa"        # asked to review: keeps its own row


def test_without_boards_the_search_alone_answers(tmp_path):
    rows, run = collect(bridge(tmp_path, boards=False))
    assert "example-org/tool#12" in rows and "board" not in rows["example-org/tool#12"]
    assert not [c for c in run.calls if c[:3] == ["gh", "project", "item-list"]]


# ---------------------------------------------------------------- what this Bridge knows about a row

def test_a_task_that_syncs_the_issue_becomes_the_rows_task_and_a_stream_is_only_named(tmp_path):
    root = bridge(tmp_path)
    task(root, "fix-emoji", sync={"github": {"repo": "example-org/tool", "issues": [12]}})
    task(root, "site-work", bucket="streams", sync={"github": {"issues": ["https://github.com/example-org/site/issues/7"]}})
    rows, _ = collect(root)
    assert rows["example-org/tool#12"]["task"] == "fix-emoji"
    assert rows["example-org/site#7"]["linked_task"]["slug"] == "site-work"
    assert "task" not in rows["example-org/site#7"]        # a stream never closes, it is no row's task


def test_the_newest_active_inbox_item_filed_for_a_row_names_it(tmp_path):
    root = bridge(tmp_path)
    box = bf._inbox().Inbox(root / "work" / "inbox", actor="test")
    new = box.add(source="cockpit", kind="decision", summary="go", key="tracker:implement:example-org/site#7")
    done = box.add(source="cockpit", kind="decision", summary="done", key="briefing:p:mine:example-org/tool#12")
    box.close(done)
    box.add(source="cockpit", kind="decision", summary="other", key="tracker:analyze:example-org/site#77")
    rows, _ = collect(root)
    assert rows["example-org/site#7"]["inbox"] == new
    assert "inbox" not in rows["example-org/tool#12"]          # a closed item stands for nothing


# ---------------------------------------------------------------- assigned to you, tracked by no task

def test_an_issue_assigned_to_you_that_no_task_syncs_is_untasked(tmp_path):
    root = bridge(tmp_path)
    task(root, "fix-emoji", sync={"github": {"repo": "example-org/tool", "issues": [12]}})
    rows, _ = collect(root)
    assert rows["example-org/site#7"]["untasked"] is True          # yours, on no board, no task
    assert rows["example-org/tool#12"]["untasked"] is False        # a task syncs it
    assert rows["example-org/tool#40"]["untasked"] is False        # a pull request asking your review
    assert all(isinstance(r.get("untasked"), bool) for r in rows.values())
    assert ids(rows["example-org/site#7"]) == ["analyze", "implement", "adopt"]


def test_a_stream_tracks_the_issue_and_a_done_task_does_not(tmp_path):
    root = bridge(tmp_path)
    task(root, "site-work", bucket="streams", sync={"github": {"issues": ["example-org/site#7"]}})
    task(root, "old-emoji", status="done", sync={"github": {"repo": "example-org/tool", "issues": [12]}})
    rows, _ = collect(root)
    assert rows["example-org/site#7"]["untasked"] is False
    tool = rows["example-org/tool#12"]
    assert tool["untasked"] is True                 # the task is done, the issue is still open and yours
    assert "task" not in tool and "adopt" in ids(tool)


def test_a_live_task_wins_over_a_done_one_that_names_the_same_issue(tmp_path):
    root = bridge(tmp_path)
    task(root, "a-old", status="done", sync={"github": {"repo": "example-org/tool", "issues": [12]}})
    task(root, "b-live", sync={"github": {"repo": "example-org/tool", "issues": [12]}})
    rows, _ = collect(root)
    tool = rows["example-org/tool#12"]
    assert tool["linked_task"]["slug"] == "b-live" and tool["task"] == "b-live"
    assert tool["untasked"] is False and "adopt" not in ids(tool)


def test_a_board_card_assigned_to_you_is_yours_without_assignee_me(tmp_path):
    root = bridge(tmp_path)
    (root / "bridge-config.yaml").write_text("{}\n", encoding="utf-8")
    cards = {"items": [*CARDS["items"], {
        "status": "Todo", "assignees": ["octo"], "labels": [], "title": "Only on the board",
        "content": {"number": 60, "title": "Only on the board", "type": "Issue", "repository": "example-other/x",
                    "updatedAt": "2026-10-02T08:00:00Z", "url": "https://github.com/example-other/x/issues/60"}}]}
    run = FakeRun(answers(cards))
    rows, _ = collect(root, run=run)
    card = rows["example-other/x#60"]                 # beyond query.owners: only the board knows it
    assert card["assigned_to_me"] is True and card["untasked"] is True
    assert "example-org/tool#50" not in rows          # someone else's card stays out
    assert sum(1 for c in run.calls if c[:3] == ["gh", "api", "user"]) == 1     # the login asked once


def broken_scan(monkeypatch):
    ts = bf._load_module("tracker_sync", bf.ROOT / "scripts" / "tracker-sync.py")

    def broken(root):
        raise RuntimeError("STATUS.md unreadable")
    monkeypatch.setattr(ts, "scan_status_tasks", broken)


def test_untasked_is_left_unknown_when_the_tasks_cannot_be_read(tmp_path, monkeypatch):
    broken_scan(monkeypatch)
    rows, _ = collect(bridge(tmp_path))
    assert not any("untasked" in r for r in rows.values())      # unknown is not "no task": no rule fires
    assert all(r.get("unknown") == ["untasked"] for r in rows.values())


def test_an_item_a_rule_on_untasked_filed_stays_open_while_the_tasks_cannot_be_read(tmp_path, monkeypatch):
    root = bridge(tmp_path)
    profile = {"id": "p", "sections": [dict(SECTION, to_inbox=[{"when": {"untasked": True}}])]}
    box = bf._inbox().Inbox(root / "work" / "inbox", actor="test")
    filed, _ = bf.file_to_inbox(box, profile, bf.collect(root, profile, bf.Context(root, now=NOW, run=FakeRun(answers()))))
    assert filed == 2
    broken_scan(monkeypatch)
    result = bf.collect(root, profile, bf.Context(root, now=NOW, run=FakeRun(answers())))
    filed, closed = bf.file_to_inbox(box, profile, result)
    assert (filed, closed) == (0, 0) and len(box.open_items()) == 2       # kept, not closed and filed again
    view = bf._view()
    page = view._page_section(result["sections"][0], {"id": "work"}, NOW, view.labels_for("en"))
    assert "untasked" not in {m["id"] for m in page["metrics"]}           # no confident 0 for an unknown


def test_a_radar_item_filed_for_the_issue_attaches_to_its_row_and_adds_none(tmp_path):
    root = bridge(tmp_path)
    box = bf._inbox().Inbox(root / "work" / "inbox", actor="test")
    radar = box.add(source="issue-radar", kind="finding", summary="no task",
                    key="issue-radar:untasked:example-org/site#7")
    plain, _ = collect(bridge(tmp_path / "plain"))
    rows, _ = collect(root)
    assert rows["example-org/site#7"]["inbox"] == radar
    assert sorted(rows) == sorted(plain)                          # attached, never a row of its own
    assert rows["example-org/site#7"]["untasked"] is True         # an inbox item is no task


def test_a_rule_on_untasked_files_only_those_rows(tmp_path):
    root = bridge(tmp_path)
    task(root, "fix-emoji", sync={"github": {"repo": "example-org/tool", "issues": [12]}})
    profile = {"id": "p", "sections": [dict(SECTION, to_inbox=[{"when": {"untasked": True}}])]}
    c = bf.Context(root, now=NOW, run=FakeRun(answers()))
    box = bf._inbox().Inbox(root / "work" / "inbox", actor="test")
    filed, _ = bf.file_to_inbox(box, profile, bf.collect(root, profile, c))
    assert filed == 1 and [i.key for i in box.items()] == ["briefing:p:work:example-org/site#7"]


def test_the_text_says_how_many_of_your_issues_no_task_tracks(tmp_path):
    root = bridge(tmp_path)
    c = bf.Context(root, now=NOW, run=FakeRun(answers()))
    result = bf.collect(root, {"id": "p", "sections": [dict(SECTION)]}, c)
    assert "  2 assigned issues without a task" in bf.render(result).splitlines()
    built = bf._view().build(result, {"id": "p", "sections": [dict(SECTION)]})
    assert "Work: assigned to you without a task: 2" in built["hygiene"]
    task(root, "fix-emoji", sync={"github": {"repo": "example-org/tool", "issues": [12]}})
    result = bf.collect(root, {"id": "p", "sections": [dict(SECTION)]}, bf.Context(root, now=NOW, run=FakeRun(answers())))
    assert "  1 assigned issue without a task" in bf.render(result).splitlines()
    built = bf._view().build(result, {"id": "p", "sections": [dict(SECTION)]})
    assert "Work: assigned to you without a task: 1" in built["hygiene"]


# ---------------------------------------------------------------- steps

def ids(row):
    return [a["id"] for a in row.get("actions") or []]


def test_built_in_steps_follow_what_the_row_is(tmp_path):
    root = bridge(tmp_path)
    task(root, "fix-emoji", sync={"github": {"repo": "example-org/tool", "issues": [12]}})
    rows, _ = collect(root)
    assert ids(rows["example-org/tool#12"]) == ["analyze", "review", "sync"]          # has a PR and a task
    assert ids(rows["example-org/site#7"]) == ["analyze", "implement", "adopt"]       # no board, no task
    assert ids(rows["example-org/tool#40"]) == ["analyze", "review"]                  # a PR to review


def test_a_sections_own_step_stands_beside_or_in_for_the_built_in_ones(tmp_path):
    section = dict(SECTION, row_steps=[
        {"id": "implement", "label": "Run the pipeline", "types": ["issue"], "prompt": "/pipeline {id} on {board}"},
        {"id": "triage", "label": "Triage", "boards": ["tool"], "prompt": "triage {id}"}])
    rows, _ = collect(bridge(tmp_path), section)
    site = {a["id"]: a["label"] for a in rows["example-org/site#7"]["actions"]}
    assert site["implement"] == "Run the pipeline" and "triage" not in site       # site#7 is on no board
    assert "triage" in ids(rows["example-org/tool#12"])
    off = dict(SECTION, default_steps=False)
    rows, _ = collect(bridge(tmp_path / "b"), off)
    assert not any(r.get("actions") for r in rows.values())


def test_a_done_row_offers_nothing(tmp_path):
    words = bf._view().labels_for("en")
    assert bf.tracker_steps({"provider": "github-work"}, {"id": "o/r#1", "state": "done"}, words) == []


def test_the_view_hands_the_steps_and_the_inbox_item_to_a_dashboard(tmp_path):
    view = bf._view()
    item = {"id": "o/r#1", "title": "Fix it", "state": "in_progress", "raw_state": "In Progress", "type": "issue",
            "project": "Board", "inbox": "20261004-0800-fix-it-ab12", "prs": [{"id": "o/r#2", "draft": True}],
            "actions": [{"id": "analyze", "label": "Analyse"}]}
    row = view._page_row("tracker", item, {"id": "work", "view": "board"}, NOW, view.labels_for("en"))
    assert row["actions"] == [{"id": "analyze", "label": "Analyse"}] and row["row_id"] == "o/r#1"
    assert row["inbox"] == "20261004-0800-fix-it-ab12" and row["actionable"] is False
    assert "PR #2 (draft)" in row["detail"] and "Board" not in row["detail"]      # the board is the lane head


# ---------------------------------------------------------------- act: the tab a step starts

def act_bridge(tmp_path):
    root = bridge(tmp_path)
    (root / "workflow" / "briefings").mkdir(parents=True)
    (root / "workflow" / "briefings" / "p.yaml").write_text(yaml.safe_dump(
        {"schema_version": 1, "scope": "user", "id": "p", "title": "P",
         "sections": [dict(SECTION, cache_minutes=5)]}), encoding="utf-8")
    return root


def test_a_step_comes_back_as_a_tab_to_start_from_the_rows_the_page_showed(tmp_path, capsys, monkeypatch):
    root = act_bridge(tmp_path)
    run = FakeRun(answers())
    c = bf.Context(root, now=dt.datetime.now(), run=run)
    profile = bf.load_profile(root, "p") if hasattr(bf, "load_profile") else yaml.safe_load(
        (root / "workflow" / "briefings" / "p.yaml").read_text())
    bf.collect(root, profile, c)                                  # the page's pass keeps the answer
    monkeypatch.setattr(bf, "_default_run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("asked GitHub")))
    code = bf.main(["--root", str(root), "act", "p", "work", "example-org/site#7", "implement"])
    out = capsys.readouterr().out
    assert code == 0, out
    launch = json.loads(out)["launch"]
    assert launch["key"] == "tracker:implement:example-org/site#7"
    assert "https://github.com/example-org/site/issues/7" in launch["prompt"]
    assert "feature branch" in launch["prompt"] and "Never" in launch["prompt"] and "merge" in launch["prompt"]


def test_a_step_the_row_does_not_offer_is_refused(tmp_path, capsys):
    root = act_bridge(tmp_path)
    c = bf.Context(root, now=dt.datetime.now(), run=FakeRun(answers()))
    bf.collect(root, yaml.safe_load((root / "workflow" / "briefings" / "p.yaml").read_text()), c)
    for row, action in (("example-org/tool#40", "implement"), ("example-org/gone#1", "analyze"),
                        ("not a row", "analyze"), ("example-org/site#7", "rm -rf")):
        code = bf.main(["--root", str(root), "act", "p", "work", row, action])
        assert code == 2, (row, action)
    capsys.readouterr()


def test_the_prompt_carries_the_board_config_and_a_step_prompt_its_placeholders():
    words = bf._view().labels_for("de")
    item = {"id": "o/r#5", "title": "Fix", "url": "https://github.com/o/r/issues/5", "type": "issue",
            "state": "in_progress", "raw_state": "In Progress",
            "board": {"name": "Tools", "slug": "tools", "number": 3, "org": "o", "config": "workflow/projects/tools.yaml"},
            "linked_task": {"slug": "fix", "path": "work/tasks/fix/STATUS.md"}}
    text = bf.tracker_prompt({"id": "sync", "prompt": None}, item, words)
    assert "workflow/projects/tools.yaml" in text and "work/tasks/fix/STATUS.md" in text and "tracker-sync" in text
    own = bf.tracker_prompt({"id": "x", "prompt": "/pipeline {id} {board_slug} {nope}"}, item, words)
    assert own == "/pipeline o/r#5 tools {nope}"


# ---------------------------------------------------------------- validation

def test_row_steps_are_checked():
    good = {"kind": "tracker", "provider": "github-work", "query": {"owners": ["o"], "others_prs": 7},
            "row_steps": [{"id": "triage", "label": "Triage", "prompt": "x", "types": ["pr"]}]}
    assert bf._section_types(good) == []
    bad = dict(good, row_steps=[{"id": "Bad", "label": "", "prompt": "", "types": ["epic"], "colour": 1}],
               default_steps="yes")
    problems = " ".join(bf._section_types(bad))
    for word in ("unknown key", "id must", "label must", "prompt must", "types must", "default_steps must"):
        assert word in problems
    assert "belong to a tracker" in " ".join(bf._section_types({"kind": "command", "argv": ["x"], "row_steps": []}))


# ---------------------------------------------------------------- the shared GitHub budget

LIMITED = "gh: GraphQL: API rate limit already exceeded for user ID 1."


def limited_run(reset_in_min=20, hits=None):
    """GitHub that is out of budget: every call fails, rate_limit names the reset (it costs nothing)."""
    import time as _time
    reset = int(_time.time()) + reset_in_min * 60

    def run(argv, timeout=30, cwd=None):
        if hits is not None:
            hits.append(list(argv))
        if argv[:3] == ["gh", "api", "rate_limit"]:
            return json.dumps({"resources": {"graphql": {"remaining": 0, "reset": reset},
                                             "core": {"remaining": 4000, "reset": reset + 999}}})
        raise bf.SourceError(LIMITED)
    return run


def profile_with_cache():
    return {"id": "p", "sections": [dict(SECTION, cache_minutes=5)]}


def test_a_spent_budget_stops_every_github_section_until_the_reset(tmp_path):
    root = bridge(tmp_path)
    hits: list = []
    c = bf.Context(root, now=dt.datetime.now(), run=limited_run(hits=hits))
    sec = bf.collect(root, profile_with_cache(), c)["sections"][0]
    assert sec["status"] == "error" and "rate limit" in sec["reason"]      # nothing kept yet to show
    asked = [h for h in hits if h[:3] != ["gh", "api", "rate_limit"]]
    assert len(asked) <= 3            # the first answer stops the rest: no retries, no further boards or searches
    until = bf.github_blocked(root, dt.datetime.now())
    assert until is not None and 19 <= (until - dt.datetime.now()).total_seconds() / 60 <= 22
    hits.clear()
    other = {"id": "q", "sections": [{"kind": "tracker", "id": "mine", "provider": "github", "query": {}}]}
    c.fresh = True                                    # even a reload asks nothing while the budget is spent
    sec = bf.collect(root, other, c)["sections"][0]
    assert sec["status"] == "error" and "not asked until" in sec["reason"]
    assert hits == []


def test_the_block_never_outlives_an_hour_and_a_bit(tmp_path):
    root = bridge(tmp_path)
    c = bf.Context(root, now=dt.datetime.now(), run=limited_run(reset_in_min=600))
    until = bf.block_github(root, c, LIMITED)
    assert (until - c.now).total_seconds() / 60 <= bf.LIMIT_CAP_MIN
    unreadable = bf.Context(root, now=dt.datetime.now(), run=lambda *a, **k: (_ for _ in ()).throw(bf.SourceError("x")))
    until = bf.block_github(root, unreadable, LIMITED)
    assert 15 <= (until - unreadable.now).total_seconds() / 60 <= 17       # no answer: a quarter of an hour


def test_a_section_that_cannot_answer_shows_its_last_rows_and_closes_nothing(tmp_path):
    root = bridge(tmp_path)
    now = dt.datetime.now()
    good = bf.Context(root, now=now - dt.timedelta(minutes=30), run=FakeRun(answers()))
    kept = bf.collect(root, profile_with_cache(), good)["sections"][0]
    assert kept["status"] == "ok" and kept["total"]
    c = bf.Context(root, now=now, run=limited_run())
    result = bf.collect(root, profile_with_cache(), c)
    sec = result["sections"][0]
    assert sec["status"] == "ok" and sec["total"] == kept["total"]
    assert sec["stale"]["until"] and "rate limit" in sec["stale"]["reason"]
    assert "stale, as of" in bf.render(bf._public(result))
    view = bf._view()
    page = view._page_section(sec, {"id": "work"}, now, view.labels_for("de"))
    assert "Kontingent" in page["stale"] and sec["stale"]["until"] in page["stale"]


def test_a_failure_older_than_twelve_hours_is_an_error_again(tmp_path):
    root = bridge(tmp_path)
    now = dt.datetime.now()
    bf.collect(root, profile_with_cache(), bf.Context(root, now=now - dt.timedelta(hours=13), run=FakeRun(answers())))
    sec = bf.collect(root, profile_with_cache(), bf.Context(root, now=now, run=limited_run()))["sections"][0]
    assert sec["status"] == "error"


def test_the_board_view_and_the_stale_note_reach_the_page():
    model = sys.modules.get("bridge_cockpit.model")
    if model is None:
        sys.path.insert(0, str(ROOT / "scripts" / "lib"))
        from bridge_cockpit import model   # noqa: E402
    pages = model.parse_pages({"pages": [{"id": "github", "title": "GitHub", "sections": [
        {"id": "work", "kind": "tracker", "title": "GitHub", "status": "ok", "items": [], "view": "board",
         "stale": "GitHub limit reached"}]}]})
    sec = pages[0]["sections"][0]
    assert sec["view"] == "board" and sec["stale"] == "GitHub limit reached"


# ---------------------------------------------------------------- the person's boards, the figures

def two_boards(root):
    (root / "ecosystem.yaml").write_text(yaml.safe_dump({"github_projects": [
        {"org": "example-org", "number": 3, "name": "Tool board"}, {"org": "example-org", "number": 4, "name": "Site board"}]}),
        encoding="utf-8")


def test_a_board_switched_off_is_not_asked_and_one_on_all_shows_every_card(tmp_path):
    root = bridge(tmp_path)
    two_boards(root)
    gw = bf._providers().get("github-work")
    gw.save_board_mode(root, "site-board", "off")
    gw.save_board_mode(root, "tool", "all")          # tool.yaml names board 3: its slug is the file's
    rows, run = collect(root)
    listed = [c for c in run.calls if c[:3] == ["gh", "project", "item-list"]]
    assert [c[3] for c in listed] == ["3"]                          # board 4 is off: never asked
    assert "example-org/tool#50" in rows                            # all: someone else's card too
    sec = bf.collect(root, {"id": "p", "sections": [dict(SECTION)]}, bf.Context(root, now=NOW, run=FakeRun(answers())))
    summary = {b["slug"]: b for b in sec["sections"][0]["summary"]}
    assert summary["tool"]["mode"] == "all" and summary["site-board"] == {**summary["site-board"], "mode": "off", "open": None}


def test_a_board_left_out_of_the_query_starts_switched_off(tmp_path):
    root = bridge(tmp_path)
    two_boards(root)
    rows, run = collect(root, dict(SECTION, query={"owners": ["example-org"], "boards": ["tool"]}))
    assert [c[3] for c in run.calls if c[:3] == ["gh", "project", "item-list"]] == ["3"]


def test_the_persons_default_starts_every_board_not_chosen_yet(tmp_path):
    """Boards a person never switched follow the person's default for new boards, over the profile; a board
    switched once keeps its choice, and taking the default back hands the rest to the profile again."""
    root = bridge(tmp_path)
    two_boards(root)
    gw = bf._providers().get("github-work")
    gw.save_board_default(root, "off")
    gw.save_board_mode(root, "tool", "mine")
    assert gw.board_default(root) == "off" and gw.board_modes(root) == {"tool": "mine"}
    rows, run = collect(root)
    assert [c[3] for c in run.calls if c[:3] == ["gh", "project", "item-list"]] == ["3"]   # board 4: off by default
    sec = bf.collect(root, {"id": "p", "sections": [dict(SECTION)]}, bf.Context(root, now=NOW, run=FakeRun(answers())))
    summary = {b["slug"]: b for b in sec["sections"][0]["summary"]}
    assert summary["site-board"]["mode"] == "off" and summary["tool"]["mode"] == "mine"
    assert {b["default"] for b in summary.values()} == {"off"}
    gw.save_board_default(root, None)
    assert gw.board_default(root) is None and gw.board_modes(root) == {"tool": "mine"}
    rows, run = collect(root)
    # Boards are fetched in parallel (ThreadPoolExecutor), so the call order is not fixed.
    assert sorted(c[3] for c in run.calls if c[:3] == ["gh", "project", "item-list"]) == ["3", "4"]
    import pytest
    with pytest.raises(ValueError):
        gw.save_board_default(root, "everything")


def test_a_bad_switch_is_refused_and_a_broken_file_is_no_choice(tmp_path):
    root = bridge(tmp_path)
    gw = bf._providers().get("github-work")
    import pytest
    for slug, mode in (("../x", "all"), ("tool", "everything")):
        with pytest.raises(ValueError):
            gw.save_board_mode(root, slug, mode)
    (root / gw.BOARDS_FILE).parent.mkdir(parents=True, exist_ok=True)
    (root / gw.BOARDS_FILE).write_text("{not json")
    assert gw.board_modes(root) == {}


def test_the_figures_count_what_the_rows_are_and_what_you_finished(tmp_path):
    def done(argv):
        return json.dumps([{"number": n} for n in range(3 if "--closed" in argv else 2)])
    run = FakeRun({**answers(), ("gh", "search", "issues", "--assignee", "@me", "--closed"): done,
                   ("gh", "search", "prs", "--author", "@me", "--merged"): done})
    run.answers = dict(sorted(run.answers.items(), key=lambda kv: -len(kv[0])))   # the longer prefix first
    root = bridge(tmp_path)
    c = bf.Context(root, now=NOW, run=run)
    result = bf.collect(root, {"id": "p", "sections": [dict(SECTION)]}, c)
    sec = result["sections"][0]
    assert sec["metrics"] == {"days": 7, "closed": 3, "landed": 2}
    view = bf._view()
    page = view._page_section(sec, {"id": "work"}, NOW, view.labels_for("en"))
    figures = {m["id"]: m for m in page["metrics"]}
    assert figures["open"]["n"] == len(sec["items"]) and figures["ask_review"]["n"] == 1
    assert figures["closed"] == {"id": "closed", "n": 3, "days": 7} and figures["landed"]["n"] == 2
    assert figures["blocked"]["n"] == 1                               # site#7 carries the label blocked
    row = next(r for r in page["items"] if r["row_id"] == "example-org/tool#40")
    assert "ask_review" in row["flags"]
    # your own PR that only the search knows (no board card): raw_state says it, and its age counts
    mine = {**sec["items"][0], "id": "o/r#9", "type": "pr", "raw_state": "your PR, open 4 days", "note": None}
    assert "my_pr" in view.github_flags(mine, NOW)
    assert next(m for m in view.github_metrics([mine], {}, NOW) if m["id"] == "my_pr") == {"id": "my_pr", "n": 1, "days": 4}
    assert page["boards"][0]["name"] == "Tool board" and page["boards"][0]["mode"] == "mine"
    assert figures["untasked"]["n"] == 2                              # tool#12 and site#7: no task names them
    site = next(r for r in page["items"] if r["row_id"] == "example-org/site#7")
    assert "untasked" in site["flags"] and site["gh"]["untasked"] is True
    assert "untasked" not in view.github_flags({**mine, "untasked": False}, NOW)


def test_a_quick_pass_shows_what_the_slow_sources_last_said_at_once(tmp_path):
    root = bridge(tmp_path)
    now = dt.datetime.now()
    bf.collect(root, profile_with_cache(), bf.Context(root, now=now - dt.timedelta(minutes=20), run=FakeRun(answers())))
    quiet = FakeRun({})
    sec = bf.collect(root, profile_with_cache(), bf.Context(root, now=now, run=quiet), skip=("tracker",))["sections"][0]
    assert sec["status"] == "ok" and sec["total"] and sec["stale"]["refreshing"] is True
    assert quiet.calls == []                                          # nothing asked
    view = bf._view()
    assert view._page_section(sec, {"id": "work"}, now, view.labels_for("de"))["stale"] == "letzter Stand, wird gerade aktualisiert"
    fresh_root = bridge(tmp_path / "fresh")                           # nothing kept: left out, as before
    sec = bf.collect(fresh_root, profile_with_cache(), bf.Context(fresh_root, now=now, run=quiet), skip=("tracker",))["sections"][0]
    assert sec["status"] == "skipped"


# ---------------------------------------------------------------- the detail of one row

ISSUE_NODE = {"__typename": "Issue", "number": 7, "title": "Write the onboarding page", "url": "https://github.com/o/r/issues/7",
              "state": "OPEN", "body": "## Goal\n\nOne page.", "createdAt": "2026-10-01T08:00:00Z", "updatedAt": "2026-10-03T08:00:00Z",
              "author": {"login": "octo"}, "assignees": {"nodes": [{"login": "octo"}]},
              "labels": {"nodes": [{"name": "docs", "color": "0e8a16"}]}, "milestone": None,
              "comments": {"totalCount": 9, "nodes": [{"author": {"login": "hubot"}, "body": "x" * 5000, "createdAt": "2026-10-02T08:00:00Z"}]},
              "projectItems": {"nodes": [{"project": {"title": "Site board", "number": 4}, "fieldValueByName": {"name": "Todo"}}]},
              "closedByPullRequestsReferences": {"nodes": [{"number": 8, "title": "Add page", "url": "u", "state": "OPEN", "isDraft": True}]}}
PR_NODE = {"__typename": "PullRequest", "number": 8, "title": "Add page", "state": "OPEN", "isDraft": False,
           "headRefName": "docs/page", "baseRefName": "main", "additions": 10, "deletions": 2, "changedFiles": 1,
           "reviewDecision": "CHANGES_REQUESTED", "reviewRequests": {"nodes": [{"requestedReviewer": {"login": "hubot"}}]},
           "latestReviews": {"nodes": [{"author": {"login": "hubot"}, "state": "CHANGES_REQUESTED"}]},
           "commits": {"nodes": [{"commit": {"statusCheckRollup": {"state": "FAILURE", "contexts": {"totalCount": 3, "nodes": [
               {"name": "tests", "conclusion": "FAILURE", "status": "COMPLETED"}, {"name": "lint", "conclusion": "SUCCESS"},
               {"name": "e2e", "status": "IN_PROGRESS"}]}}}}]},
           "closingIssuesReferences": {"nodes": [{"number": 7, "title": "Write the onboarding page", "url": "u", "state": "OPEN"}]}}


def test_an_opened_issue_says_what_it_is_who_is_on_it_and_where_it_stands():
    d = bf.detail_of(ISSUE_NODE, "o/r#7")
    assert d["type"] == "issue" and d["state"] == "open" and d["assignees"] == ["octo"]
    assert d["boards"] == [{"title": "Site board", "number": 4, "status": "Todo"}]
    assert d["prs"][0]["draft"] is True and d["comments"]["total"] == 9
    assert len(d["comments"]["items"][0]["body"]) == bf.COMMENT_MAX


def test_an_opened_pull_request_names_its_review_and_its_red_checks():
    d = bf.detail_of(PR_NODE, "o/r#8")
    assert d["type"] == "pr" and d["pr"]["review"] == "changes_requested" and d["pr"]["requested"] == ["hubot"]
    assert d["pr"]["checks"] == {"state": "failure", "total": 3, "failing": ["tests"], "running": ["e2e"], "cancelled": [], "passed": 1,
                                 "required_missing": None, "ci": "failing", "required_known": False}
    assert d["closes"][0]["number"] == 7


def checks(*nodes, state="SUCCESS", required=None):
    rule = {"branchProtectionRule": {"requiredStatusCheckContexts": required}} if required is not None else {"branchProtectionRule": None}
    return {**PR_NODE, "baseRef": rule, "commits": {"nodes": [{"commit": {"statusCheckRollup": {"state": state, "contexts": {"totalCount": len(nodes), "nodes": list(nodes)}}}}]}}


def test_a_cancelled_check_is_named_apart_and_a_missing_required_one_is_named():
    d = bf.detail_of(checks({"name": "tests", "conclusion": "CANCELLED", "status": "COMPLETED"}, {"name": "lint", "conclusion": "SKIPPED"},
                            {"context": "deploy/preview", "state": "PENDING"}, state="PENDING", required=["tests", "e2e"]), "o/r#8")
    c = d["pr"]["checks"]
    assert (c["cancelled"], c["passed"], c["running"], c["required_missing"]) == (["tests"], 1, ["deploy/preview"], ["e2e"])
    assert "tests" in c["failing"]                         # still not green for whoever reads only `failing`
    assert (c["ci"], c["required_known"]) == ("running", True)   # the one meaning, lib/pull_ci.py


def test_the_detail_asks_what_task_py_asks_and_reads_it_the_same_way():
    from lib import pull_ci
    assert pull_ci.CONTEXTS in bf.DETAIL_QUERY and pull_ci.REQUIRED in bf.DETAIL_QUERY
    rerun = checks({"name": "tests", "conclusion": "CANCELLED", "status": "COMPLETED", "startedAt": "2026-12-30T10:00:00Z", "completedAt": "2026-12-30T10:00:00Z"},
                   {"name": "tests", "conclusion": "SUCCESS", "status": "COMPLETED", "startedAt": "2026-12-30T11:00:00Z", "completedAt": "2026-12-30T11:00:00Z"})
    assert bf.detail_of(rerun, "o/r#8")["pr"]["checks"]["ci"] == "passed"     # the old cancelled run beside a green re-run


def test_an_open_pull_request_of_the_same_repository_says_how_far_it_is_behind(tmp_path):
    root = bridge(tmp_path)
    node = {**PR_NODE, "isCrossRepository": False}
    asked = []

    def graphql(argv):
        asked.append(argv)
        if any(a.startswith("query=") and "compare" in a for a in argv):
            assert "base=refs/heads/main" in argv and "head=refs/heads/docs/page" in argv
            return json.dumps({"data": {"repository": {"ref": {"compare": {"behindBy": 57}}}}})
        return json.dumps({"data": {"repository": {"issueOrPullRequest": node}}})
    code, d = bf.github_detail(root, "o/r#8", ctx=bf.Context(root, now=dt.datetime.now(), run=FakeRun({("gh", "api", "graphql"): graphql})))
    assert code == 0 and d["pr"]["behind"] == 57 and len(asked) == 2
    node = {**PR_NODE, "isCrossRepository": True}           # a fork: not asked, not known
    asked.clear()
    code, d = bf.github_detail(root, "o/r#8", fresh=True, ctx=bf.Context(root, now=dt.datetime.now(), run=FakeRun({("gh", "api", "graphql"): graphql})))
    assert d["pr"]["behind"] is None and len(asked) == 1
    node = {**PR_NODE, "isCrossRepository": False}

    def silent(argv):
        if any("compare" in a for a in argv):
            raise bf.SourceError("no answer")
        return json.dumps({"data": {"repository": {"issueOrPullRequest": node}}})
    code, d = bf.github_detail(root, "o/r#8", fresh=True, ctx=bf.Context(root, now=dt.datetime.now(), run=FakeRun({("gh", "api", "graphql"): silent})))
    assert code == 0 and d["pr"]["behind"] is None and d["title"] == "Add page"


def test_a_detail_is_kept_ten_minutes_and_shown_old_when_github_is_blocked(tmp_path):
    root = bridge(tmp_path)
    answer = json.dumps({"data": {"repository": {"issueOrPullRequest": ISSUE_NODE}}})
    run = FakeRun({("gh", "api", "graphql"): answer})
    now = dt.datetime.now()
    code, d = bf.github_detail(root, "o/r#7", ctx=bf.Context(root, now=now, run=run))
    assert code == 0 and d["title"] == "Write the onboarding page" and len(run.calls) == 1
    code, d = bf.github_detail(root, "o/r#7", ctx=bf.Context(root, now=now + dt.timedelta(minutes=5), run=run))
    assert len(run.calls) == 1                                        # kept
    later = bf.Context(root, now=now + dt.timedelta(minutes=30), run=limited_run())
    code, d = bf.github_detail(root, "o/r#7", ctx=later)
    assert code == 0 and "rate limit" in d["stale"]                  # the last kept detail, said to be old
    assert bf.github_detail(root, "not a ref")[0] == 2


def test_someone_elses_card_offers_a_reminder_the_click_releases_the_comment(tmp_path):
    section = dict(SECTION, query={"owners": ["example-org"], "cards": "all"})
    rows, _ = collect(bridge(tmp_path), section)
    other = rows["example-org/tool#50"]
    assert "remind" in ids(other) and "remind" not in ids(rows["example-org/tool#12"])
    words = bf._view().labels_for("de")
    text = bf.tracker_prompt({"id": "remind", "prompt": None}, other, words)
    # the click on Remind is the yes for exactly one GitHub comment; a mail or chat stays a draft
    assert "@hubot" in text and "Der Klick auf Erinnern gibt" in text and "gh issue comment" in text
    assert "Mail oder Chat nur als Entwurf" in text and "inbox.py note" in text
    en = bf.tracker_prompt({"id": "remind", "prompt": None}, other, bf._view().labels_for("en"))
    assert "The click on Remind releases" in en and "a mail or chat only as a draft" in en
    view = bf._view()
    assert view._page_row("tracker", other, {"id": "work"}, NOW, view.labels_for("de"))["who"] == "hubot"


def test_a_cards_priority_reaches_the_dashboard_row():
    """The board's priority (board.priority_field) travels with the row's facts to the cockpit, checked again there."""
    if str(ROOT / "scripts" / "lib") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts" / "lib"))
    import briefing_view as bv   # noqa: E402
    from bridge_cockpit import model   # noqa: E402
    card = {"id": "example-org/tool#12", "title": "Ship it", "state": "ready", "raw_state": "Ready", "priority": "P1"}
    facts = bv.github_facts(card, NOW)
    assert facts["priority"] == "P1"
    assert bv.github_facts({**card, "priority": None}, NOW)["priority"] is None
    assert model.parse_gh(facts)["priority"] == "P1"
    assert model.parse_gh({**facts, "priority": 3})["priority"] is None


# ---------------------------------------------------------------- draft cards (#407)
# A project item without a backing issue or pull request: no number, no URL. It was dropped before the
# briefing while the board's count still had it, so the count and the rows disagreed.

DRAFT = {"id": "PVTI_d1", "status": "Todo", "assignees": ["octo"], "labels": [], "title": "Private finding",
         "content": {"type": "DraftIssue", "title": "Private finding", "body": "SECRET-DRAFT-BODY",
                     "updatedAt": "2026-10-03T09:00:00Z"}}
DRAFT_ID = "draft:tool:PVTI_d1"


def board_rows(root, query=None, run=None):
    run = run or FakeRun(answers({"items": [*CARDS["items"], DRAFT]}))
    section = {"kind": "tracker", "id": "boards", "provider": "github-board", "summary": True, "query": query or {}}
    sec = bf.collect(root, {"id": "p", "sections": [section]}, bf.Context(root, now=NOW, run=run))["sections"][0]
    assert sec["status"] == "ok", sec.get("reason")
    return sec


def test_a_draft_card_is_one_row_of_type_draft_without_number_or_link(tmp_path):
    sec = board_rows(bridge(tmp_path))
    rows = {i["id"]: i for i in sec["items"]}
    draft = rows[DRAFT_ID]
    assert draft["type"] == "draft" and draft["title"] == "Private finding"
    assert draft["raw_state"] == "Todo" and draft["state"] == "ready"
    assert draft.get("url") is None and "number" not in draft and draft["board"]["slug"] == "tool"
    assert draft["assigned_to_me"] is True and draft["changed_at"] == "2026-10-03T09:00:00Z"
    # every card shown: the board's count and the visible rows agree
    assert sec["summary"][0]["open"] == len(sec["items"]) == 3


def test_a_draft_cards_body_reaches_no_row_and_no_cache_file(tmp_path):
    root = bridge(tmp_path)
    run = FakeRun(answers({"items": [*CARDS["items"], DRAFT]}))
    profile = {"id": "p", "sections": [{"kind": "tracker", "id": "boards", "provider": "github-board",
                                        "cache_minutes": 5, "query": {}}]}
    result = bf.collect(root, profile, bf.Context(root, now=NOW, run=run))
    assert DRAFT_ID in {i["id"] for i in result["sections"][0]["items"]}
    assert "SECRET-DRAFT-BODY" not in json.dumps(result, default=str)
    written = [p for p in root.rglob("*") if p.is_file()]
    assert any(".bridge" in p.parts for p in written)          # the section's answer was kept
    assert not [p for p in written if "SECRET-DRAFT-BODY" in p.read_text(encoding="utf-8", errors="ignore")]
    ts = bf._load_module("tracker_sync", bf.ROOT / "scripts" / "tracker-sync.py")
    assert ts.normalize_gh_item(DRAFT, {"slug": "tool"}, "octo") is None     # tracker-sync's snapshots keep none


def test_a_draft_offers_analyse_and_make_it_a_task_only(tmp_path):
    rows, _ = collect(bridge(tmp_path), run=FakeRun(answers({"items": [*CARDS["items"], DRAFT]})))
    assert rows[DRAFT_ID]["type"] == "draft"                   # github-work keeps the kind
    assert ids(rows[DRAFT_ID]) == ["analyze", "adopt"]
    words = bf._view().labels_for("en")
    other = {"id": DRAFT_ID, "type": "draft", "state": "in_progress", "assignee": "hubot",
             "board": {"slug": "tool", "name": "Tool board"}}
    section = {"provider": "github-work"}
    assert [x["id"] for x in bf.tracker_steps(section, other, words)] == ["analyze", "adopt"]
    # a section's own step reaches a draft only when it names drafts: its prompt may need an issue URL
    own = dict(section, row_steps=[{"id": "triage", "label": "Triage", "prompt": "triage {url}"},
                                   {"id": "issue_only", "label": "Issue", "types": ["issue"]},
                                   {"id": "file", "label": "File it", "types": ["draft"], "prompt": "file {id}"}])
    assert [x["id"] for x in bf.tracker_steps(own, other, words)] == ["file", "analyze", "adopt"]


def test_a_drafts_step_comes_back_as_a_tab_without_an_issue_link(tmp_path, capsys, monkeypatch):
    root = act_bridge(tmp_path)
    c = bf.Context(root, now=dt.datetime.now(), run=FakeRun(answers({"items": [*CARDS["items"], DRAFT]})))
    bf.collect(root, yaml.safe_load((root / "workflow" / "briefings" / "p.yaml").read_text()), c)
    monkeypatch.setattr(bf, "_default_run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("asked GitHub")))
    code = bf.main(["--root", str(root), "act", "p", "work", DRAFT_ID, "analyze"])
    out = capsys.readouterr().out
    assert code == 0, out
    launch = json.loads(out)["launch"]
    assert launch["key"] == f"tracker:analyze:{DRAFT_ID}"
    assert "draft card" in launch["prompt"] and "PVTI_d1" in launch["prompt"]
    assert "gh issue view" not in launch["prompt"] and "Link:" not in launch["prompt"]
    for action in ("implement", "review", "remind", "sync"):
        assert bf.main(["--root", str(root), "act", "p", "work", DRAFT_ID, action]) == 2, action
    capsys.readouterr()
    adopt = bf.tracker_prompt({"id": "adopt", "prompt": None}, {"id": DRAFT_ID, "type": "draft", "title": "T"},
                              bf._view().labels_for("de"))
    assert "Entwurfskarte" in adopt and "Issue-Nummer" not in adopt


def test_the_view_marks_a_draft_and_gives_it_no_link():
    if str(ROOT / "scripts" / "lib") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts" / "lib"))
    import briefing_view as bv   # noqa: E402
    from bridge_cockpit import model   # noqa: E402
    item = {"id": DRAFT_ID, "title": "Private finding", "type": "draft", "state": "ready", "raw_state": "Todo",
            "url": None, "actions": [{"id": "analyze", "label": "Analyse"}, {"id": "adopt", "label": "Make it a task"}]}
    row = bv._page_row("tracker", item, {"id": "work", "view": "board"}, NOW, bv.labels_for("en"))
    assert row["row_id"] == DRAFT_ID and "link" not in row
    assert row["gh"]["type"] == "draft" and row["gh"]["number"] is None and row["gh"]["repo"] is None
    assert model.parse_gh(row["gh"])["type"] == "draft"


# ---------------------------------------------------------------- what the GitHub page filters by and shows (round 6c)
# The page filters by board, person, repository, kind and board column, and a row names its board and column, who is
# on it and who opened it, its labels and, for a pull request, draft, review and checks. Every field is optional: a
# board listed the old way (item-list) or an older cache simply leaves it out.

def _view_and_model():
    if str(ROOT / "scripts" / "lib") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts" / "lib"))
    import briefing_view as bv   # noqa: E402
    from bridge_cockpit import model   # noqa: E402
    return bv, model


def test_the_search_asks_who_opened_a_row_and_marks_the_ones_you_opened(tmp_path):
    a = answers()
    hits = json.loads((FIX / "github" / "search-issues.json").read_text())
    hits[0]["author"], hits[1]["author"] = {"login": "hubot"}, {"login": "octo"}
    a[("gh", "search", "issues")] = json.dumps(hits)
    rows, run = collect(bridge(tmp_path), run=FakeRun(a))
    assert rows["example-org/site#7"]["author"] == "octo" and rows["example-org/site#7"]["by_me"] is True
    # a board card the search also found takes the author from the search
    assert rows["example-org/tool#12"]["author"] == "hubot" and rows["example-org/tool#12"]["by_me"] is False
    asked = [c for c in run.calls if c[:3] == ["gh", "search", "issues"] and "title" in c[-1]]
    assert asked and all("author" in c[-1].split(",") for c in asked)
    others = [c for c in run.calls if c[:3] == ["gh", "search", "prs"] and "--updated" in c]
    assert all(c[-1].split(",").count("author") == 1 for c in others), "author asked once, not twice"


def lean_board(node_content: dict):
    """A graphql answer that serves the lean board query with one card, and the links query with CLOSING"""
    def answer(argv):
        if any(a.startswith("query=") and "projectV2" in a for a in argv):
            return json.dumps({"data": {"repositoryOwner": {"projectV2": {"items": {
                "pageInfo": {"hasNextPage": False, "endCursor": None},
                "nodes": [{"id": "PVTI_1", "fieldValueByName": {"name": "In Progress"}, "content": node_content}]}}}}})
        return graphql(argv)
    return answer


def test_a_board_card_names_who_opened_it_through_the_lean_query(tmp_path):
    a = answers()
    a[("gh", "api", "graphql")] = lean_board({
        "__typename": "Issue", "number": 60, "title": "Card only", "url": "https://github.com/example-org/tool/issues/60",
        "updatedAt": "2026-10-03T08:00:00Z", "repository": {"nameWithOwner": "example-org/tool"},
        "author": {"login": "hubot"}, "assignees": {"nodes": [{"login": "octo"}]}, "labels": {"nodes": []}})
    rows, run = collect(bridge(tmp_path), run=FakeRun(a))
    row = rows["example-org/tool#60"]
    assert row["author"] == "hubot" and row["by_me"] is False and row["board"]["name"] == "Tool board"
    lean = next(x for c in run.calls for x in c if x.startswith("query=") and "projectV2" in x)
    assert "author { login }" in lean


def test_a_board_card_says_when_it_was_opened_through_the_lean_query_and_carries_it_to_the_page(tmp_path):
    # the page's "Oldest first" order: when the issue was opened, beside when it last changed
    bv, model = _view_and_model()
    a = answers()
    a[("gh", "api", "graphql")] = lean_board({
        "__typename": "Issue", "number": 60, "title": "Card only", "url": "https://github.com/example-org/tool/issues/60",
        "createdAt": "2026-03-01T08:00:00Z", "updatedAt": "2026-10-03T08:00:00Z",
        "repository": {"nameWithOwner": "example-org/tool"},
        "author": {"login": "hubot"}, "assignees": {"nodes": [{"login": "octo"}]}, "labels": {"nodes": []}})
    rows, run = collect(bridge(tmp_path), run=FakeRun(a))
    row = rows["example-org/tool#60"]
    assert row["created_at"] == "2026-03-01T08:00:00Z" and row["changed_at"] == "2026-10-03T08:00:00Z"
    lean = next(x for c in run.calls for x in c if x.startswith("query=") and "projectV2" in x)
    for kind in ("Issue", "PullRequest", "DraftIssue"):
        part = lean.split(f"... on {kind} {{", 1)[1].split("}", 1)[0]
        assert "createdAt" in part, kind
    facts = bv.github_facts(row, NOW)
    # in local time, as `changed` is
    local = dt.datetime(2026, 3, 1, 8, 0, tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
    assert facts["created"] == local.isoformat(timespec="minutes")
    assert model.parse_gh(facts)["created"] == facts["created"]
    assert bv.github_facts({"id": "example-org/site#7", "title": "Page"}, NOW)["created"] is None
    assert model.parse_gh({**facts, "created": 5})["created"] is None


def test_the_search_asks_when_a_row_was_opened_and_fills_a_card_that_does_not_say(tmp_path):
    a = answers()
    hits = json.loads((FIX / "github" / "search-issues.json").read_text())
    for hit in hits:
        hit["createdAt"] = "2026-02-01T08:00:00Z"
    a[("gh", "search", "issues")] = json.dumps(hits)
    rows, run = collect(bridge(tmp_path), run=FakeRun(a))
    assert rows["example-org/site#7"]["created_at"] == "2026-02-01T08:00:00Z", "a row the search alone found"
    assert rows["example-org/tool#12"]["created_at"] == "2026-02-01T08:00:00Z", "a card listed without the date"
    # every search that brings rows (the count of what you finished asks only numbers)
    searched = [c for c in run.calls if c[:2] == ["gh", "search"] and "title" in c[-1].split(",")]
    assert searched and all(c[-1].split(",").count("createdAt") == 1 for c in searched), "asked once, not twice"


def test_a_pull_request_row_says_whether_it_is_a_draft_its_review_and_its_checks(tmp_path):
    a = answers()
    state = {"isDraft": True, "reviewDecision": "CHANGES_REQUESTED",
             "commits": {"nodes": [{"commit": {"statusCheckRollup": {"state": "FAILURE"}}}]}}

    def answer(argv):
        out = json.loads(graphql(argv))
        for alias, number in re.findall(r'(i\d+): repository\(owner: "[^"]+", name: "[^"]+"\) \{ issueOrPullRequest\(number: (\d+)\)', argv[-1]):
            if number == "40":
                out["data"][alias]["issueOrPullRequest"] = state
        return json.dumps(out)
    a[("gh", "api", "graphql")] = answer
    rows, run = collect(bridge(tmp_path), run=FakeRun(a))
    assert rows["example-org/tool#40"]["pr_status"] == {"draft": True, "review": "changes_requested", "checks": "failure"}
    assert "pr_status" not in rows["example-org/site#7"], "an issue has none"
    links = next(c[-1] for c in run.calls if c[:3] == ["gh", "api", "graphql"] and "closingIssuesReferences" in c[-1])
    assert "reviewDecision" in links and "statusCheckRollup { state }" in links


def test_the_facts_carry_board_column_people_author_labels_and_pr_state_to_the_page():
    bv, model = _view_and_model()
    row = {"id": "example-org/tool#40", "title": "Bump", "type": "pr", "state": "review", "raw_state": "🔍 In Review",
           "assignees": [f"dev{i}" for i in range(6)], "author": "octo", "by_me": True,
           "labels": [f"l{i}" for i in range(7)], "board": {"name": "Tool board", "slug": "tool"}, "also_on": ["Theme board"],
           "pr_status": {"draft": False, "review": "approved", "checks": "success"}, "untasked": True}
    f = bv.github_facts(row, NOW)
    assert f["board"] == "Tool board" and f["also_on"] == ["Theme board"] and f["status"] == "In Review"
    assert f["people"] == row["assignees"] and f["author"] == "octo" and f["by_me"] is True
    assert f["labels"] == row["labels"], "every label: the page shows three and counts the rest"
    assert f["pr"] == {"draft": False, "review": "approved", "checks": "success"}
    page = model.parse_gh(f)
    for key in ("board", "also_on", "people", "author", "by_me", "labels", "pr", "untasked"):
        assert page[key] == f[key], key
    # a row the search alone found: no board, an issue has no pull request state
    plain = bv.github_facts({"id": "example-org/site#7", "title": "Page", "type": "issue", "state": "ready", "raw_state": "open"}, NOW)
    assert plain["board"] is None and plain["also_on"] == [] and plain["pr"] is None and plain["author"] is None
    # the page checks again: a word it does not know is no state
    odd = model.parse_gh({**f, "pr": {"draft": "yes", "review": "<b>", "checks": 3}, "author": 5, "board": ["x"]})
    assert odd["pr"] == {"draft": False, "review": None, "checks": None} and odd["author"] is None and odd["board"] is None
    assert model.parse_gh({**f, "pr": None})["pr"] is None


def test_past_the_link_limit_your_rows_and_pull_requests_are_asked_first(tmp_path):
    # the links call covers LINK_LIMIT rows: a teammate's card never pushes your pull request out of it
    gw = bf._providers().get("github-work")
    rows = [{"id": f"example-org/tool#{n}", "type": "issue", "others": True} for n in range(1, gw.LINK_LIMIT + 6)]
    rows.append({"id": "example-org/tool#900", "type": "pr", "others": False})
    asked = []

    class Ctx:
        timeout = 5

        def run(self, argv, timeout=5):
            asked.extend(int(n) for n in re.findall(r"issueOrPullRequest\(number: (\d+)\)", argv[-1]))
            return json.dumps({"data": {}})

    gw._links(rows, Ctx())
    assert 900 in asked and len(asked) == gw.LINK_LIMIT


# ---------------------------------------------------------------- every open issue of a repository (repo_issues)

DOCS_ISSUES = [
    {"number": 3, "title": "Someone else's docs issue", "url": "https://github.com/example-org/docs/issues/3",
     "state": "OPEN", "createdAt": "2026-09-01T08:00:00Z", "updatedAt": "2026-10-01T08:00:00Z", "labels": [],
     "assignees": [{"login": "hubot"}], "author": {"login": "hubot"}},
    {"number": 4, "title": "Nobody's docs issue", "url": "https://github.com/example-org/docs/issues/4",
     "state": "OPEN", "createdAt": "2026-09-02T08:00:00Z", "updatedAt": "2026-10-02T08:00:00Z",
     "labels": [{"name": "blocked"}], "assignees": [], "author": {"login": "octo"}},
]


def repo_answers(by_repo=None, fail=()):
    """`gh issue list -R <repo>`: the recorded issues of each repository, none for one not named; `fail` cannot be read."""
    by_repo = {"example-org/docs": DOCS_ISSUES, **(by_repo or {})}

    def listing(argv):
        repo = argv[argv.index("-R") + 1]
        if repo in fail:
            raise bf.SourceError(f"could not resolve to a Repository with the name '{repo}'")
        mine = "--assignee" in argv
        return json.dumps([i for i in by_repo.get(repo, [])
                           if not mine or any(a.get("login") == "octo" for a in i.get("assignees") or [])])
    return {**answers(), ("gh", "issue", "list"): listing}


def repo_section(repos=("example-org/docs",), **query):
    return dict(SECTION, query={"owners": ["example-org"], "repo_issues": list(repos), **query})


def listed_repos(run):
    return [c for c in run.calls if c[:3] == ["gh", "issue", "list"]]


def summary_of(root, section, run=None):
    c = bf.Context(root, now=NOW, run=run or FakeRun(repo_answers()))
    sec = bf.collect(root, {"id": "p", "sections": [dict(section)]}, c)["sections"][0]
    return {b["slug"]: b for b in sec["summary"]}


def test_a_repository_on_all_brings_every_open_issue_under_its_name(tmp_path):
    """No board holds them: every open issue of the repository stands under its name, a teammate's one on the page only."""
    root = bridge(tmp_path, boards=False)
    rows, run = collect(root, repo_section(cards="all"), FakeRun(repo_answers()))
    (call,) = listed_repos(run)
    assert call[call.index("-R") + 1] == "example-org/docs" and "--assignee" not in call
    assert call[call.index("--state") + 1] == "open"
    other, nobody = rows["example-org/docs#3"], rows["example-org/docs#4"]
    assert other["group"] == "example-org/docs" and other["others"] is True and other["assigned_to_me"] is False
    assert nobody["others"] is False and nobody["by_me"] is True, "opened by you: yours, also unassigned"
    assert nobody["state"] == "blocked" and nobody["raw_state"] == "open" and nobody["created_at"] == "2026-09-02T08:00:00Z"
    entry = summary_of(root, repo_section(cards="all"))["repo-example-org--docs"]
    assert entry["kind"] == "repo" and entry["name"] == "example-org/docs" and entry["org"] == "example-org"
    assert entry["mode"] == "all" and entry["open"] == 2 and entry["number"] is None
    assert entry["counts"] == {"ready": 1, "blocked": 1} and entry["capped"] is None


def test_a_repository_switches_like_a_board_off_asks_nothing_and_mine_asks_for_yours(tmp_path):
    root = bridge(tmp_path, boards=False)
    gw = bf._providers().get("github-work")
    gw.save_board_mode(root, "repo-example-org--docs", "off")
    rows, run = collect(root, repo_section(cards="all"), FakeRun(repo_answers()))
    assert listed_repos(run) == [] and "example-org/docs#3" not in rows
    assert summary_of(root, repo_section(cards="all"))["repo-example-org--docs"]["mode"] == "off"
    gw.save_board_mode(root, "repo-example-org--docs", "mine")
    rows, run = collect(root, repo_section(cards="all"), FakeRun(repo_answers()))
    (call,) = listed_repos(run)
    assert call[call.index("--assignee") + 1] == "@me"
    assert "example-org/docs#3" not in rows


def test_a_repository_starts_as_the_boards_do(tmp_path):
    """Without a choice: the person's default for new boards, else the profile (cards: all, or yours)."""
    root = bridge(tmp_path, boards=False)
    assert summary_of(root, repo_section())["repo-example-org--docs"]["mode"] == "mine"
    assert summary_of(root, repo_section(cards="all"))["repo-example-org--docs"]["mode"] == "all"
    bf._providers().get("github-work").save_board_default(root, "off")
    assert summary_of(root, repo_section(cards="all"))["repo-example-org--docs"]["mode"] == "off"


def test_an_issue_on_a_board_stays_under_the_board_the_rest_of_the_repository_under_its_name(tmp_path):
    root = bridge(tmp_path)
    tool = [{"number": 12, "title": "Board import drops emoji states", "url": "https://github.com/example-org/tool/issues/12",
             "state": "OPEN", "updatedAt": "2026-10-03T08:00:00Z", "labels": [], "assignees": [{"login": "octo"}]},
            {"number": 60, "title": "Not on any board", "url": "https://github.com/example-org/tool/issues/60",
             "state": "OPEN", "updatedAt": "2026-10-03T08:00:00Z", "labels": [], "assignees": [{"login": "hubot"}]}]
    rows, _ = collect(root, repo_section(("example-org/tool",), cards="all"), FakeRun(repo_answers({"example-org/tool": tool})))
    assert rows["example-org/tool#12"]["group"] == "Tool board" and rows["example-org/tool#12"]["raw_state"] == "In Progress"
    assert rows["example-org/tool#60"]["group"] == "example-org/tool" and rows["example-org/tool#60"]["others"] is True


def test_a_repository_that_cannot_be_read_costs_its_rows_only(tmp_path):
    root = bridge(tmp_path, boards=False)
    section = repo_section(("example-org/docs", "example-org/gone"), cards="all")
    run = FakeRun(repo_answers(fail=("example-org/gone",)))
    rows, _ = collect(root, section, run)
    assert "example-org/docs#3" in rows and "example-org/site#7" in rows, "the other repository and the search stay"
    gone = summary_of(root, section, FakeRun(repo_answers(fail=("example-org/gone",))))["repo-example-org--gone"]
    assert gone["open"] is None and gone["mode"] == "all"


def test_a_repository_cut_at_its_limit_says_so(tmp_path):
    root = bridge(tmp_path, boards=False)
    section = repo_section(cards="all", repo_limit=2)
    rows, run = collect(root, section, FakeRun(repo_answers()))
    (call,) = listed_repos(run)
    assert call[call.index("--limit") + 1] == "2"
    assert summary_of(root, section)["repo-example-org--docs"]["capped"] == 2


def test_a_teammates_repository_issue_never_reaches_the_work_rows(tmp_path):
    root = bridge(tmp_path, boards=False)
    section = repo_section(cards="all")
    c = bf.Context(root, now=NOW, run=FakeRun(repo_answers()))
    result = bf.collect(root, {"id": "p", "sections": [dict(section)]}, c)
    built = bf._view().build(result, {"id": "p", "sections": [dict(section)]})
    titles = [i["title"] for b in built["buckets"] for i in b["items"]]
    assert "Someone else's docs issue" not in titles
    page = next(s for s in result["sections"] if s["id"] == "work")
    assert any(i["id"] == "example-org/docs#3" for i in page["items"])


def test_repo_issues_are_checked():
    ok = {"kind": "tracker", "provider": "github-work", "query": {"repo_issues": ["o/r", "o/r.js"], "repo_limit": 50}}
    assert bf._section_types(ok) == []
    for bad in ({"repo_issues": "o/r"}, {"repo_issues": ["just-a-name"]}, {"repo_issues": ["o/r/x"]}, {"repo_limit": 0}):
        problems = " ".join(bf._section_types(dict(ok, query=bad)))
        assert "repo_" in problems, bad


def test_the_page_knows_a_repository_from_a_board():
    bv = bf._view()
    out = bv.boards_of([{"name": "example-org/docs", "slug": "repo-example-org--docs", "kind": "repo", "org": "example-org",
                         "number": None, "open": 2, "counts": {"ready": 2}, "mode": "all"},
                        {"name": "Tool board", "slug": "tool", "org": "example-org", "number": 3, "mode": "mine"}])
    assert out[0]["kind"] == "repo" and "kind" not in out[1]
    model = sys.modules.get("bridge_cockpit.model")
    if model is None:
        sys.path.insert(0, str(ROOT / "scripts" / "lib"))
        from bridge_cockpit import model   # noqa: E402
    parsed = model.parse_boards(out + [{"name": "x", "kind": "<b>"}])
    assert parsed[0]["kind"] == "repo" and parsed[1]["kind"] == "board" and parsed[2]["kind"] == "board"


def test_repositories_are_asked_one_after_another_beside_the_boards(tmp_path):
    """The boards already ask four at once; four repositories on top tripped GitHub's secondary rate limit live."""
    import threading
    import time as _time
    root = bridge(tmp_path, boards=False)
    state = {"now": 0, "most": 0}
    lock = threading.Lock()
    base = repo_answers()

    def slow(argv):
        with lock:
            state["now"] += 1
            state["most"] = max(state["most"], state["now"])
        _time.sleep(0.02)
        with lock:
            state["now"] -= 1
        return base[("gh", "issue", "list")](argv)
    repos = [f"example-org/r{n}" for n in range(5)]
    rows, run = collect(root, repo_section(repos, cards="all"), FakeRun({**base, ("gh", "issue", "list"): slow}))
    assert len(listed_repos(run)) == 5 and state["most"] == 1


# ---------------------------------------------------------------- repo_issues: the review's findings (2026-12-01)

def two_repos_result(root):
    section = repo_section(("example-org/docs", "example-org/site"), cards="all")
    c = bf.Context(root, now=NOW, run=FakeRun(repo_answers({"example-org/site": [dict(DOCS_ISSUES[0], number=9,
                   url="https://github.com/example-org/site/issues/9")]})))
    return bf.collect(root, {"id": "p", "sections": [dict(section)]}, c), section


def test_two_repositories_of_one_owner_both_reach_the_overview_without_a_number(tmp_path):
    root = bridge(tmp_path, boards=False)
    result, section = two_repos_result(root)
    built = bf._view().build(result, {"id": "p", "sections": [dict(section)]})
    assert [b["name"] for b in built["boards"]] == ["example-org/docs", "example-org/site"]
    text = bf.render(result) + bf.render_view(result, {"id": "p", "sections": [dict(section)]})
    assert "#None" not in text and "example-org/site" in text


def test_a_repository_on_mine_says_its_count_is_yours(tmp_path):
    """Mine lists your issues only: the head must not call that the repository's open issues."""
    root = bridge(tmp_path, boards=False)
    entry = summary_of(root, repo_section())["repo-example-org--docs"]
    assert entry["mode"] == "mine" and entry["open"] == 0 and entry.get("mine_only") is True
    assert summary_of(root, repo_section(cards="all"))["repo-example-org--docs"].get("mine_only") is not True


def test_a_rate_limit_on_a_repository_fails_the_section_instead_of_caching_half(tmp_path, monkeypatch):
    monkeypatch.setattr(bf, "GH_RETRY_WAITS", ())          # no waiting for a burst to clear in a test
    root = bridge(tmp_path, boards=False)
    base = repo_answers()

    def limited(argv):
        raise bf.SourceError("gh: HTTP 403: You have exceeded a secondary rate limit.")
    c = bf.Context(root, now=NOW, run=FakeRun({**base, ("gh", "issue", "list"): limited}))
    sec = bf.collect(root, {"id": "p", "sections": [repo_section(cards="all")]}, c)["sections"][0]
    assert sec["status"] != "ok"


def test_your_pull_request_is_never_folded_into_a_teammates_issue(tmp_path):
    gw = bf._providers().get("github-work")
    rows = [{"id": "o/r#1", "type": "issue", "others": True},
            {"id": "o/r#2", "type": "pr", "others": False, "closes": ["o/r#1"]},
            {"id": "o/r#3", "type": "issue", "others": False},
            {"id": "o/r#4", "type": "pr", "others": False, "closes": ["o/r#3"]}]
    assert [r["id"] for r in gw.fold(rows)] == ["o/r#1", "o/r#2", "o/r#3"]


def test_a_repository_typed_in_another_case_is_one_row_with_the_search(tmp_path):
    """The id comes from GitHub's own spelling (the issue's url), as the search's does: one row, not two."""
    root = bridge(tmp_path, boards=False)
    site = [{"number": 7, "title": "Write the onboarding page", "url": "https://github.com/example-org/site/issues/7",
             "state": "OPEN", "updatedAt": "2026-09-20T10:00:00Z", "labels": [], "assignees": [{"login": "octo"}]}]
    rows, _ = collect(root, repo_section(("Example-Org/Site", "example-org/site"), cards="all"),
                      FakeRun(repo_answers({"Example-Org/Site": site, "example-org/site": site})))
    assert [r for r in rows if r.lower() == "example-org/site#7"] == ["example-org/site#7"]
    gw = bf._providers().get("github-work")
    assert gw.repos_of({"repo_issues": ["Example-Org/Site", "example-org/site"]}) == ["Example-Org/Site"]


def test_repositories_whose_names_differ_only_in_separators_keep_their_own_switch():
    gw = bf._providers().get("github-work")
    slugs = {gw.repo_slug(r) for r in ("a/b-c", "a-b/c", "x/y.js", "x/y-js")}
    assert len(slugs) == 4 and all(gw.SLUG_RE.match(s) for s in slugs)
