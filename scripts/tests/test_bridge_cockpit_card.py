# SPDX-License-Identifier: MIT
"""One card for every item (scripts/lib/bridge_cockpit/card.py, docs/bridge-cockpit-dev.md "One card for every item").

Every kind of entry the cockpit shows (a task, a stream, a closed task, an inbox item, a GitHub issue or pull
request, a calendar event, a check, a command or info row, a tab that asks) reaches the page as a `card` of one
shape: exactly the keys of card_fields.CARD_FIELDS, every one of them optional. These tests hold each adapter to
the mapping, the derived `written` and `gaps`, the link to a closed task, the closes_when probe in words and the
card the detail readers attach.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.bridge_cockpit import card as cd  # noqa: E402
from lib.bridge_cockpit import details, model  # noqa: E402
from lib.bridge_cockpit.card_fields import CARD_FIELDS, NEXT_FIELDS, STATE_FIELDS  # noqa: E402
from lib.bridge_cockpit.text import T  # noqa: E402

BRIEF = {"goal": "Invoices reach the customer without a manual resend",
         "story": {"as": "an accountant", "want": "every invoice delivered once", "so_that": "nobody chases a resend"},
         "acceptance": ["No invoice is delivered twice"], "by": "claude-haiku-5-5", "at": "2026-10-25",
         "edited": False}
TASK = {"slug": "invoices", "title": "Invoice delivery", "kind": "tasks", "status": "doing", "priority": "P1",
        "area": "Billing", "updated": "2026-10-20", "next": "Ask the customer for the rejected ids",
        "next_who": "me", "next_due": "2026-10-28", "headline": "Invoices bounce at the customer gateway",
        "brief": None, "progress": {"done": 1, "total": 3}, "placeholder": False, "blocked_by": None}
ORIGIN = {"category": "work", "word_key": "task", "detail": None, "raw": None, "ref": None, "via_cockpit": False}


def row(**extra) -> dict:
    base = {"key": "task:invoices", "bucket": "do", "title": "Invoice delivery", "task": "invoices", "inbox_id": None,
            "priority": "P1", "area": "Billing", "due": None, "status": "doing",
            "next": {"what": "Ask the customer for the rejected ids", "from": "status", "since": "2026-10-20", "key": None},
            "origin": ORIGIN, "work_kind": "task", "link": None, "gate": None, "inbox_kind": None, "inbox_state": None}
    base.update(extra)
    return base


def ctx(**extra) -> cd.Ctx:
    base = {"tasks": {"invoices": dict(TASK)}, "work": {"invoices": "task"}}
    base.update(extra)
    return cd.Ctx(**base)


def assert_shape(card: dict) -> None:
    assert tuple(card) == CARD_FIELDS
    if card["next"] is not None:
        assert tuple(card["next"]) == NEXT_FIELDS
    if card["state"] is not None:
        assert tuple(card["state"]) == STATE_FIELDS


# ---------------------------------------------------------------- tasks and streams

def test_a_task_row_maps_title_next_state_and_the_headline_as_summary():
    c = cd.card_of(row(), ctx())
    assert_shape(c)
    assert c["kind"] == "task" and c["subkind"] is None
    assert c["title"] == "Invoice delivery"
    assert c["summary"] == "Invoices bounce at the customer gateway"
    assert c["next"] == {"what": "Ask the customer for the rejected ids", "who": "me", "due": "2026-10-28",
                         "from": "status", "since": "2026-10-20", "check": None}
    assert c["state"] == {"word": "doing", "blocked_by": None, "since": None}
    assert (c["owner"], c["priority"], c["area"], c["updated"], c["due"]) == ("me", "P1", "Billing", "2026-10-20", "2026-10-28")
    assert c["progress"] == {"done": 1, "total": 3}
    assert c["source"] == ORIGIN
    assert c["links"] == [{"kind": "task", "key": "invoices", "label": "Invoice delivery", "closed": False}]
    assert c["written"] == "status"
    assert c["gaps"] == ["no_goal"]


def test_a_brief_gives_goal_story_acceptance_and_the_story_is_the_summary():
    c = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "brief": BRIEF}}))
    assert c["goal"] == BRIEF["goal"]
    assert c["story"] == BRIEF["story"]
    assert c["acceptance"] == BRIEF["acceptance"]
    assert c["summary"] == "As an accountant, I want every invoice delivered once, so that nobody chases a resend."
    assert c["written"] == "ai" and c["gaps"] == []


def test_the_story_sentence_follows_the_language():
    tx = T("de")["card"]
    c = cd.card_of(row(), ctx(tx=tx, tasks={"invoices": {**TASK, "brief": BRIEF}}))
    assert c["summary"].startswith("Als an accountant möchte ich every invoice delivered once, damit ")


def test_written_is_human_once_edited_and_status_for_a_brief_without_a_model():
    edited = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "brief": {**BRIEF, "edited": True}}}))
    assert edited["written"] == "human"
    by_hand = {k: v for k, v in BRIEF.items() if k not in ("by", "edited")}
    assert cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "brief": by_hand}}))["written"] == "status"


def test_a_brief_the_gate_refuses_is_not_shown():
    bad = {**BRIEF, "goal": "x" * 141}
    c = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "brief": bad}}))
    assert c["goal"] is None and "no_goal" in c["gaps"] and c["written"] == "status"


def test_a_proposal_of_the_describe_hook_fills_a_task_without_a_brief_and_reads_as_ai():
    c = cd.card_of(row(), ctx(describe={"task:invoices": {"brief": BRIEF}}))
    assert c["goal"] == BRIEF["goal"] and c["written"] == "ai"
    stored = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "brief": {**BRIEF, "goal": "Stored goal", "edited": True}}},
                                   describe={"task:invoices": {"brief": BRIEF}}))
    assert stored["goal"] == "Stored goal"


def test_the_headline_is_clipped_to_140_and_the_triage_gist_stands_in_without_one():
    long = "word " * 60
    c = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "headline": long}}))
    assert len(c["summary"]) <= 140 and c["summary"].endswith("…")
    gist = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "headline": None}},
                                 triage={"task:invoices": {"gist": "Bounced invoices", "doer": "ai"}}))
    assert gist["summary"] == "Bounced invoices" and gist["written"] == "ai"
    bare = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "headline": None}}))
    assert bare["summary"] is None and bare["written"] == "title"


def test_the_owner_falls_back_to_the_triage_doer():
    facts = {**TASK, "next_who": None}
    for doer, owner in (("ai", "bridge"), ("you", "me"), ("either", "bridge_then_me"), ("nobody", None)):
        c = cd.card_of(row(), ctx(tasks={"invoices": facts}, triage={"task:invoices": {"doer": doer}}))
        assert c["owner"] == owner, doer


def test_no_next_and_the_template_placeholder_are_gaps():
    none = cd.card_of(row(next=None), ctx(tasks={"invoices": {**TASK, "next": None}}))
    assert none["next"] is None and "no_next" in none["gaps"]
    first = cd.card_of(row(next={"what": "First step", "from": "status", "since": None, "key": None}), ctx())
    assert "placeholder_next" in first["gaps"]
    body = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "placeholder": True}}))
    assert "placeholder_next" in body["gaps"]


def test_a_task_row_without_a_next_of_its_own_reads_the_task_list():
    c = cd.card_of(row(next=None, status=None), ctx())
    assert c["next"]["what"] == TASK["next"] and c["next"]["from"] == "status"
    assert c["state"]["word"] == "doing"


def test_a_next_from_the_inbox_keeps_its_source_and_no_status_who():
    nxt = {"what": "Approve the resend", "from": "inbox", "since": "2026-10-21T09:00", "key": "inbox:x"}
    c = cd.card_of(row(next=nxt), ctx())
    assert c["next"] == {"what": "Approve the resend", "who": None, "due": None, "from": "inbox",
                         "since": "2026-10-21T09:00", "check": None}


def test_a_blocked_task_says_so_in_its_state():
    c = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "blocked_by": "customer gateway down"}}))
    assert c["state"]["blocked_by"] == "customer gateway down"


def test_a_stream_has_no_goal_gap_for_acceptance_and_kind_stream():
    c = cd.card_of(row(work_kind="stream"), ctx(tasks={"invoices": {**TASK, "kind": "streams"}},
                                                work={"invoices": "stream"}))
    assert c["kind"] == "stream"


def test_a_closed_task_has_a_closed_link_and_no_gaps():
    c = cd.card_of(row(work_kind="done_task", status="done", next=None),
                   ctx(tasks={}, work={"invoices": "done_task"}))
    assert c["kind"] == "done_task"
    assert c["links"][0]["closed"] is True
    assert c["gaps"] == []


# ---------------------------------------------------------------- inbox

INBOX_FACTS = {"detail": "The customer gateway rejected 14 invoices last night; a resend needs your yes.",
               "kind": "decision", "gate": "your-yes", "due": "2026-10-27", "created": "2026-10-24T08:00",
               "task": None, "closes_when": None, "closer": None, "brief": None, "updated": "2026-10-24T09:00",
               "area": "Billing"}


def inbox_row(**extra) -> dict:
    base = {"key": "inbox:20261024-0800-resend", "bucket": "do", "title": "Resend 14 invoices",
            "inbox_id": "20261024-0800-resend", "task": None, "gate": "your-yes", "inbox_kind": "decision",
            "inbox_state": "open", "due": "2026-10-27", "priority": None, "area": "Billing", "created": "2026-10-24T08:00",
            "origin": {"category": "bot"}, "work_kind": None, "link": None, "next": None, "status": None}
    base.update(extra)
    return base


def inbox_ctx(facts=None, **extra) -> cd.Ctx:
    got = {**INBOX_FACTS, **(facts or {})}
    return ctx(inbox=lambda item_id: got if item_id == "20261024-0800-resend" else None, **extra)


def test_an_inbox_row_maps_subkind_owner_next_and_its_detail_as_summary():
    c = cd.card_of(inbox_row(), inbox_ctx())
    assert_shape(c)
    assert (c["kind"], c["subkind"]) == ("inbox", "decision")
    assert c["title"] == "Resend 14 invoices"
    assert c["summary"] == "The customer gateway rejected 14 invoices last night; a resend needs your yes."
    assert c["owner"] == "bridge_then_me"
    assert c["next"]["what"] == "decide" and c["next"]["who"] == "me" and c["next"]["from"] == "item"
    assert c["state"] == {"word": "open", "blocked_by": None, "since": "2026-10-24T08:00"}
    assert c["due"] == "2026-10-27" and c["updated"] == "2026-10-24T09:00"
    assert c["links"] == [{"kind": "inbox", "key": "20261024-0800-resend", "label": "Resend 14 invoices"}]
    assert c["written"] == "item" and c["gaps"] == ["no_goal"]


def test_the_gate_names_the_owner():
    for gate, owner in (("only-you", "me"), ("your-yes", "bridge_then_me"), ("free", "bridge"), (None, None)):
        assert cd.card_of(inbox_row(gate=gate), inbox_ctx({"gate": gate}))["owner"] == owner


def test_the_latest_describe_brief_of_an_item_fills_goal_and_story():
    c = cd.card_of(inbox_row(), inbox_ctx({"brief": BRIEF}))
    assert c["goal"] == BRIEF["goal"] and c["written"] == "ai" and "no_goal" not in c["gaps"]


def test_an_item_that_closes_by_itself_says_when_in_its_next():
    probe = {"gh_pr": "example/repo#12", "state": "merged"}
    c = cd.card_of(inbox_row(gate="free"), inbox_ctx({"gate": "free", "kind": "finding", "closes_when": probe}))
    assert c["next"]["what"] == "closes by itself when pull request example/repo#12 is merged"
    assert c["next"]["from"] == "probe" and c["next"]["who"] == "bridge"


def test_an_item_on_a_closed_task_links_it_closed_and_has_the_gap():
    c = cd.card_of(inbox_row(task="old-task"), inbox_ctx({"task": "old-task"}, work={"old-task": "done_task"}))
    task_link = [x for x in c["links"] if x["kind"] == "task"]
    assert task_link == [{"kind": "task", "key": "old-task", "label": "old-task", "closed": True}]
    assert "task_closed" in c["gaps"]


def test_an_item_whose_detail_barely_adds_to_its_title_has_no_content():
    c = cd.card_of(inbox_row(title="example/repo#7 is assigned to you"),
                   inbox_ctx({"detail": "example/repo#7 is assigned to you, no Bridge task"}))
    assert "no_content" in c["gaps"]
    assert c["summary"] is None and c["written"] == "title"


def test_an_inbox_row_without_facts_still_has_a_card():
    c = cd.card_of(inbox_row(), ctx())
    assert_shape(c)
    assert c["kind"] == "inbox" and c["title"] == "Resend 14 invoices"
    assert c["gaps"] == ["no_goal"] and c["next"]["what"] == "decide" and c["due"] == "2026-10-27"


def test_the_triage_gist_stands_in_for_an_item_without_detail():
    c = cd.card_of(inbox_row(), inbox_ctx({"detail": None}, triage={"inbox:20261024-0800-resend": {"gist": "A resend"}}))
    assert c["summary"] == "A resend" and c["written"] == "ai"


# ---------------------------------------------------------------- probe text

@pytest.mark.parametrize("spec,en,de", [
    ({"gh_pr": "a/b#1"}, "pull request a/b#1 is merged", "Pull Request a/b#1 ist gemergt"),
    ({"gh_issue": "a/b#2"}, "issue a/b#2 is closed", "Issue a/b#2 ist geschlossen"),
    ({"task_status": "demo"}, "task demo reaches done", "Aufgabe demo steht auf done"),
    ({"path_exists": "out/x.pdf"}, "out/x.pdf exists", "out/x.pdf existiert"),
    ({"after": "2026-10-30T09:00"}, "after 30.10.2026 09:00", "nach dem 30.10.2026 09:00"),
    ({"unseen_for": {"hours": 24}}, "its reporter has not seen it for 24 hours",
     "der Melder hat es 24 Stunden nicht mehr gesehen"),
    ({"command": ["make", "check"]}, "the command make check succeeds", "der Befehl make check gelingt"),
    ({"all": [{"gh_pr": "a/b#1"}, {"nope": 1}]}, "pull request a/b#1 is merged and a check the page cannot describe",
     "Pull Request a/b#1 ist gemergt und eine Prüfung, die die Seite nicht beschreiben kann"),
    ({"any": [{"path_exists": "a"}, {"path_exists": "b"}]}, "a exists or b exists", "a existiert oder b existiert"),
])
def test_probe_text_says_a_closes_when_in_words(spec, en, de):
    assert cd.probe_text(spec, T("en")["card"]) == en
    assert cd.probe_text(spec, T("de")["card"]) == de


def test_probe_text_is_none_without_a_probe():
    for spec in (None, [], "x", 3):
        assert cd.probe_text(spec) is None


# ---------------------------------------------------------------- page items

def info(**extra) -> dict:
    base = {"key": "item:x", "title": "Row", "detail": "", "when": "", "tone": None, "link": None, "task": None,
            "priority": None, "state": None, "lines": [], "gh": None, "cal": None, "due_at": None, "inbox": None,
            "at": None, "who": None, "flags": None, "origin": {"category": "other"}, "work_kind": None}
    base.update(extra)
    return base


GH = {"title": "Fix the gateway retry", "repo": "example/repo", "number": 12, "type": "pr", "state": "open",
      "status": "In Review", "priority": "P1", "labels": ["bug"], "people": ["alice"], "prs": [], "task": "invoices",
      "stream": False, "changed": "2026-10-24T10:00", "quiet": None, "note": None}


def test_a_github_pull_request_maps_its_facts():
    c = cd.card_of(info(title="Fix the gateway retry", gh=GH, flags=["ask_review"],
                        link={"kind": "web", "href": "https://github.com/example/repo/pull/12"}), ctx())
    assert_shape(c)
    assert (c["kind"], c["subkind"]) == ("github", "pr")
    assert c["title"] == "Fix the gateway retry"
    assert c["state"]["word"] == "In Review" and c["priority"] == "P1" and c["updated"] == "2026-10-24T10:00"
    assert c["owner"] == "alice"
    assert c["summary"] == "bug"
    assert c["next"]["what"] == "review it" and c["next"]["who"] == "me"
    assert {"kind": "web", "href": "https://github.com/example/repo/pull/12", "label": "example/repo#12"} in c["links"]
    assert {"kind": "task", "key": "invoices", "label": "Invoice delivery", "closed": False} in c["links"]
    assert c["gaps"] == [] and c["goal"] is None


def test_a_github_issue_and_draft_keep_their_subkind_and_quiet_days():
    issue = cd.card_of(info(gh={**GH, "type": "issue", "status": None, "quiet": 9, "note": "Waiting on ops"}), ctx())
    assert issue["subkind"] == "issue" and issue["state"]["word"] == "open" and issue["summary"] == "Waiting on ops"
    assert issue["state"]["since"] == "2026-10-24T10:00"
    assert cd.card_of(info(gh={**GH, "type": "draft"}), ctx())["subkind"] == "draft"


def test_a_calendar_event_maps_where_people_and_its_state():
    cal = {"start": "2026-10-26T10:00", "end": "2026-10-26T11:00", "day": "2026-10-26", "minutes": 60,
           "all_day": False, "calendar": "Work", "info": False, "where": "Room 2", "online": False,
           "people": ["Alice", "Bob"], "past": False, "running": True, "overlaps": []}
    c = cd.card_of(info(title="Weekly", cal=cal), ctx())
    assert_shape(c)
    assert c["kind"] == "event" and c["title"] == "Weekly"
    assert c["summary"] == "Room 2 · Alice, Bob"
    assert c["due"] == "2026-10-26T10:00" and c["state"]["word"] == "running"
    past = cd.card_of(info(cal={**cal, "running": False, "past": True}), ctx())
    assert past["state"]["word"] == "past"


def test_a_check_and_a_command_row():
    check = cd.card_of(info(title="Backup", detail="last run 3 days ago", tone="bad",
                            link={"kind": "file", "path": "infra/backups/x.yaml"}), ctx(section_kind="command"))
    assert_shape(check)
    assert check["kind"] == "check" and check["state"]["word"] == "bad" and check["summary"] == "last run 3 days ago"
    assert check["links"] == [{"kind": "file", "path": "infra/backups/x.yaml", "label": "Backup"}]
    assert check["gaps"] == [] and check["written"] == "item"
    plain = cd.card_of(info(title="Disk", detail="41 GB free"), ctx(section_kind="command"))
    assert (plain["kind"], plain["subkind"]) == ("info", "command")
    other = cd.card_of(info(title="Commit"), ctx(section_kind="commits"))
    assert (other["kind"], other["subkind"], other["written"]) == ("info", "commits", "title")


def test_a_page_item_that_is_a_task_or_an_inbox_item_gets_their_card():
    task = cd.card_of(info(title="Invoice delivery", task="invoices", work_kind="task"), ctx())
    assert task["kind"] == "task" and task["next"]["what"] == TASK["next"]
    item = cd.card_of(info(title="Resend 14 invoices", inbox="20261024-0800-resend"), inbox_ctx())
    assert item["kind"] == "inbox" and item["subkind"] == "decision"


def test_a_tab_that_asks():
    tab = {"ref": "surface:4", "name": "Invoices tab", "state": "needs-you", "workspace": "Billing", "slug": "invoices",
           "ask": {"text": "Proceed with the resend?", "options": [{"n": 1, "label": "Yes"}, {"n": 2, "label": "No"}]}}
    c = cd.card_of(tab, ctx())
    assert_shape(c)
    assert c["kind"] == "ask" and c["title"] == "Invoices tab" and c["summary"] == "Proceed with the resend?"
    assert c["next"]["what"] == "Yes / No" and c["owner"] == "me" and c["state"]["word"] == "needs-you"
    assert c["area"] == "Billing"
    assert {"kind": "task", "key": "invoices", "label": "Invoice delivery", "closed": False} in c["links"]


def test_card_of_never_raises_and_keeps_its_keys_on_junk():
    for raw in (None, {}, {"bucket": "do", "key": 3}, {"front": "x", "slug": None}, {"ask": {}, "ref": 1}, [], "x"):
        assert tuple(cd.card_of(raw)) == CARD_FIELDS


# ---------------------------------------------------------------- the checklist helpers

def test_progress_and_placeholder_count_the_body_outside_code_fences():
    text = "---\nstatus: doing\n---\n# T\n\n- [x] one\n- [ ] First step\n```\n- [ ] example\n```\n"
    assert cd.progress(text) == {"done": 1, "total": 2}
    assert cd.placeholder_steps(text) is True
    assert cd.placeholder_steps("# T\n\n- [ ] First action\n- [ ] Second action\n") is True
    assert cd.placeholder_steps("# T\n\n- [ ] Ship it\n- [x] First step\n") is False
    assert cd.progress("# no list\n") is None


# ---------------------------------------------------------------- the detail readers attach the card

def bridge(tmp_path: Path) -> Path:
    root = tmp_path / "bridge"
    task = root / "work" / "tasks" / "invoices"
    task.mkdir(parents=True)
    (task / "STATUS.md").write_text(
        "---\nstatus: doing\npriority: P1\nlast_updated: 2026-10-20\nheadline: Invoices bounce\n"
        "next: {what: Ask the customer, who: me, due: 2026-10-28}\n"
        "brief:\n  goal: Invoices reach the customer\n  by: claude-haiku-5-5\n  edited: false\n---\n\n"
        "# Invoice delivery\n\n## Next Steps\n\n- [x] Read the log\n- [ ] Ask the customer\n", encoding="utf-8")
    done = root / "work" / "done" / "2026-10" / "old-task"
    done.mkdir(parents=True)
    (done / "STATUS.md").write_text("---\nstatus: done\n---\n\n# Old task\n\n## Notes\n\nIt shipped.\n", encoding="utf-8")
    item = root / "work" / "inbox" / "20261024-0800-resend"
    (item / "events").mkdir(parents=True)
    (item / "item.yaml").write_text(
        "schema_version: 1\ncreated: '2026-10-24T08:00'\nfrom: briefing/demo\nkind: question\nsummary: Resend?\n"
        "detail: The gateway rejected 14 invoices last night and the customer asks whether we resend them today.\n"
        "gate: only-you\ntask: old-task\n", encoding="utf-8")
    (item / "events" / "20261024T090000Z-01-x-describe.yaml").write_text(
        "verb: describe\nby: claude-haiku-5-5\nat: '2026-10-24T09:00'\nbrief:\n  goal: The customer knows what we resend\n",
        encoding="utf-8")
    (item / "events" / "20261024T080000Z-00-x-describe.yaml").write_text(
        "verb: describe\nby: claude-haiku-5-5\nat: '2026-10-24T08:30'\nbrief:\n  goal: An older goal\n", encoding="utf-8")
    return root


def test_task_detail_attaches_a_card_read_from_its_status_md(tmp_path):
    root = bridge(tmp_path)
    d = details.task_detail(root, "invoices", [])
    c = d["card"]
    assert_shape(c)
    assert c["kind"] == "task" and c["title"] == "Invoice delivery"
    assert c["goal"] == "Invoices reach the customer" and c["written"] == "ai"
    assert c["next"] == {"what": "Ask the customer", "who": "me", "due": "2026-10-28", "from": "status",
                         "since": "2026-10-20", "check": None}
    assert c["progress"] == {"done": 1, "total": 2}
    assert d["front"]["next"] == "Ask the customer"          # the old fields stay as they were


# ---------------------------------------------------------------- the parts of a task (lib/parts.py)

PARTS = """parts:
  - {id: format, state: done, what: "The export knows the new fields", pr: "acme/app#7", checked: "ran the export"}
  - {id: page, state: open, what: "The page shows them", needs: ["format"]}
  - {id: old, state: dropped, what: "The old page keeps working"}
"""


def with_parts(tmp_path, block: str) -> dict | None:
    root = bridge(tmp_path)
    path = root / "work" / "tasks" / "invoices" / "STATUS.md"
    path.write_text(path.read_text(encoding="utf-8").replace("---\n", "---\n" + block, 1), encoding="utf-8")
    d = details.task_detail(root, "invoices", [])
    json.dumps(d)                       # what the server sends: a date or a set in it would end the request
    return d["parts"]


def test_a_task_without_parts_says_none(tmp_path):
    assert details.task_detail(bridge(tmp_path / "a"), "invoices", [])["parts"] is None
    assert with_parts(tmp_path / "b", "parts:\n") is None
    assert with_parts(tmp_path / "c", "parts: []\n") is None


def test_the_parts_go_out_as_they_stand_with_what_can_start(tmp_path):
    out = with_parts(tmp_path, PARTS)
    assert [(p["id"], p["state"]) for p in out["list"]] == [("format", "done"), ("page", "open"), ("old", "dropped")]
    assert out["list"][1] == {"id": "page", "state": "open", "what": "The page shows them", "needs": ["format"]}
    # the address of its pull request comes from here: a served page file holds none
    assert out["list"][0]["url"] == "https://github.com/acme/app/pull/7"
    assert {k: v for k, v in out.items() if k != "list"} == {"done": 1, "total": 2, "can_start": ["page"], "waits_for_you": [],
                                                             "ci_running": [], "problem": None}


@pytest.mark.parametrize("block,says", [
    ("parts: soon\n", "not a list"),
    ("parts: 0\n", "not a list"),
    ("parts: {a: b}\n", "not a list"),
    ("parts:\n  - just a line\n", "not a list"),
    ("parts:\n  - {id: a, state: nearly, what: x}\n  - {id: B, state: open, what: y}\n", "a: state 'nearly' is none of"),
    ("parts:\n  - {id: a, state: open, what: x, needs: [{b: c}]}\n", "a: needs is a list"),
    ("parts:\n  - {id: a, state: building, what: x, branch: [b]}\n", "a: branch is a line of text"),
    ("parts:\n  - &p {id: a, state: open, what: x, needs: [*p]}\n", "a: needs is a list"),
    ("parts:\n  - {id: a, state: open, what: Page: it shows, needs: []}\n", "cannot be read"),
    ("parts:\n  - {id: a, state: open, what: \"half\n", "cannot be read"),
    ("parts:\n  - {id: a, state: done, what: x, result: r.md, checked: 2026-02-30}\n", "cannot be read"),
    ("parts:\n  - {id: a, state: open, what: x, pr: no}\n", "a: pr is a line of text"),
    ("parts:\n  - {id: a, state: open, what: x, pr: 0}\n", "a: pr is a line of text"),
    ("parts:\n  - {id: a, state: open, what: x, pr: []}\n", "a: pr is a line of text"),
    ("parts:\n  - {id: a, state: open, what: x, pr: {}}\n", "a: pr is a line of text"),
    ("parts:\n  - {id: a, state: done, what: x, result: merged, checked: no}\n", "a: checked is a line of text"),
    ("parts:\n  - {id: a, state: open, what: x, pr: '../..#1'}\n", "is not owner/repo#number"),
    ("parts:\n  - {id: 1, state: open, what: x}\n", "in quotes"),
    ("parts:\n  - {id: a, state: open, what: !!bool maybe}\n", "cannot be read"),
    ("parts:\n  - {id: a, state: open, what: !!timestamp foo}\n", "cannot be read"),
    ("parts:\n  - {id: a, state: open, what: !!int ''}\n", "cannot be read"),
    ('parts:\n  - {id: a, state: open, what: "half \\ud800"}\n', "invisible character"),
    ('"parts":\n  - {id: a, state: open, what: Page: x}\n', "cannot be read"),
    ("parts:\n" + "  - " + "[" * 3000 + "\n", "cannot be read"),
], ids=["text", "zero", "mapping", "lines", "state", "needs", "branch", "circle", "colon", "quote", "day", "pr-no", "pr-0", "pr-list",
        "pr-map", "checked-no", "dots", "number", "bool-tag", "time-tag", "int-tag", "surrogate", "quoted-key", "deep"])
def test_a_list_written_by_hand_that_does_not_hold_is_a_sentence_and_nothing_breaks(tmp_path, block, says):
    out = with_parts(tmp_path, block)
    assert says in out["problem"] and "\n" not in out["problem"] and len(out["problem"]) <= 300
    assert out["list"] == [] and (out["done"], out["total"], out["can_start"], out["waits_for_you"]) == (0, 0, [], [])


@pytest.mark.parametrize("text,sent", [
    ("---\nstatus: doing\nparts:\n  - {id: a, state: open, what: x}\n\n# Never closed\n", False),
    ("\ufeff---\nparts:\n  - {id: a, state: open, what: x}\n---\n\n# With a mark in front\n", True),
    ("---\nheadline: \"\\ud800\"\npriority: .nan\n---\n\n# No parts meant\n", None),
])
def test_a_file_that_is_half_a_status_md_still_opens(tmp_path, text, sent):
    root = bridge(tmp_path)
    path = root / "work" / "tasks" / "invoices" / "STATUS.md"
    path.write_text(text, encoding="utf-8")
    d = details.task_detail(root, "invoices", [])
    json.dumps(d, ensure_ascii=False, allow_nan=False).encode("utf-8")
    assert d["parts"] is None if sent is None else (d["parts"]["problem"] is None) is sent


@pytest.mark.parametrize("value", ["!!bool maybe", "!!timestamp foo", "2026-02-30", "[" * 3000])
def test_no_reader_of_a_status_md_falls_over_what_yaml_raises(tmp_path, value):
    import briefing
    from lib.bridge_cockpit import graph, history, launch
    text = f"---\nstatus: doing\nmodel: {value}\n---\n\n# X\n"
    root = bridge(tmp_path)
    (root / "work" / "tasks" / "invoices" / "STATUS.md").write_text(text, encoding="utf-8")
    assert briefing._frontmatter(text) == {} and graph._front(text) is None
    assert history._closed_item(root, "task:invoices")["title"] == "invoices"
    assert launch.LaunchModel.own_pick(SimpleNamespace(app=SimpleNamespace(root=root)), {"task": "invoices"}, {}) is None


def test_a_file_that_is_no_utf8_still_opens(tmp_path):
    root = bridge(tmp_path)
    (root / "work" / "tasks" / "invoices" / "STATUS.md").write_bytes("---\nheadline: Bestätigt\n---\n\n# X\n".encode("latin-1"))
    assert details.task_detail(root, "invoices", [])["ok"]


def test_what_asks_the_person_survives_the_cut_of_the_inbox(tmp_path):
    item = lambda n, **over: {"id": f"20261024-{n:04d}-item", "task": "invoices", "state": "open", "kind": "finding", "summary": f"n{n}", **over}  # noqa: E731
    listing = [item(n) for n in range(22)] + [item(30, kind="decision"), item(31, kind="question"), item(32, kind="decision", state="waiting")]
    got = [i["summary"] for i in details.task_detail(bridge(tmp_path), "invoices", listing)["inbox"]]
    assert len(got) == 20 and got[-2:] == ["n30", "n31"] and "n32" not in got
    many = [item(n, kind="decision") for n in range(25)]
    assert len(details.task_detail(bridge(tmp_path / "b"), "invoices", many)["inbox"]) == 25


def test_a_closed_task_detail_reads_as_done(tmp_path):
    c = details.task_detail(bridge(tmp_path), "old-task", [])["card"]
    assert c["kind"] == "done_task" and c["state"]["word"] == "done" and c["links"][0]["closed"] is True
    assert c["gaps"] == []


def test_inbox_detail_attaches_a_card_with_the_latest_describe_brief(tmp_path):
    root = bridge(tmp_path)
    d = details.inbox_detail(root, "20261024-0800-resend", [{"id": "20261024-0800-resend", "state": "open"}])
    c = d["card"]
    assert_shape(c)
    assert (c["kind"], c["subkind"], c["owner"]) == ("inbox", "question", "me")
    assert c["goal"] == "The customer knows what we resend"
    assert c["next"]["what"] == "answer"
    assert "task_closed" in c["gaps"]
    assert d["item"]["summary"] == "Resend?"


def test_inbox_facts_reads_an_item_once_until_it_changes(tmp_path):
    root = bridge(tmp_path)
    first = details.inbox_facts(root, "20261024-0800-resend")
    assert first["brief"]["goal"] == "The customer knows what we resend" and first["kind"] == "question"
    assert details.inbox_facts(root, "20261024-0800-resend") is first
    assert details.inbox_facts(root, "../etc") is None and details.inbox_facts(root, "20261024-0800-none") is None


def test_workplace_lists_the_placeholder_and_the_model_passes_it_on(tmp_path):
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("workplace_for_card", root / "scripts" / "workplace.py")
    wp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wp)
    for slug, steps in (("fresh", "- [ ] First step\n"), ("real", "- [ ] Ship it\n")):
        folder = tmp_path / "work" / "tasks" / slug
        folder.mkdir(parents=True)
        (folder / "STATUS.md").write_text(f"---\nstatus: doing\n---\n\n# {slug}\n\n{steps}", encoding="utf-8")
    tasks = {t["slug"]: t for t in wp.collect_tasks(tmp_path)}
    assert tasks["fresh"]["placeholder"] is True and tasks["real"]["placeholder"] is False
    assert tasks["fresh"]["progress"] == {"done": 0, "total": 1}
    rows = wp.task_rows(tmp_path, {}, wp.dt.date(2026, 10, 25))
    parsed = {t["slug"]: t for t in model.parse_tasks(json.dumps(rows))}
    assert parsed["fresh"]["placeholder"] is True and parsed["real"]["placeholder"] is False


# ---------------------------------------------------------------- review fixes

def test_the_card_leaves_the_facts_it_is_handed_as_they_were():
    # ctx.inbox hands out the dict details.inbox_facts keeps in its cache; a card must not write into it
    shared = {**INBOX_FACTS, "due": None, "created": None}
    before = dict(shared)
    c = cd.card_of(inbox_row(), ctx(inbox=lambda item_id: shared))
    assert c["due"] == "2026-10-27"
    assert shared == before


def test_a_card_built_from_inbox_facts_leaves_the_cache_alone(tmp_path):
    root = bridge(tmp_path)
    facts = details.inbox_facts(root, "20261024-0800-resend")
    before = dict(facts)
    cd.card_of(inbox_row(due="2026-11-01"), ctx(inbox=lambda item_id: details.inbox_facts(root, item_id)))
    assert details.inbox_facts(root, "20261024-0800-resend") == before


def test_inbox_facts_sees_an_event_rewritten_in_place(tmp_path):
    import os
    root = bridge(tmp_path)
    item = root / "work" / "inbox" / "20261024-0800-resend"
    events = item / "events"
    assert details.inbox_facts(root, "20261024-0800-resend")["brief"]["goal"] == "The customer knows what we resend"
    folder_times = (events.stat().st_atime_ns, events.stat().st_mtime_ns)
    newest = events / "20261024T090000Z-01-x-describe.yaml"
    newest.write_text("verb: describe\nby: claude-haiku-5-5\nat: '2026-10-24T09:00'\nbrief:\n  goal: A corrected goal\n",
                      encoding="utf-8")
    os.utime(newest, ns=(folder_times[0], folder_times[1] + 5_000_000_000))
    os.utime(events, ns=folder_times)                  # the folder itself did not change
    assert details.inbox_facts(root, "20261024-0800-resend")["brief"]["goal"] == "A corrected goal"


def test_a_task_owner_is_one_of_the_owner_words_and_a_person_stays_in_next():
    c = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "next_who": "Michael"}}))
    assert c["owner"] is None and c["next"]["who"] == "Michael"
    c = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "next_who": "Michael"}},
                              triage={"task:invoices": {"doer": "ai"}}))
    assert c["owner"] == "bridge"
    assert cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "next_who": "bridge"}}))["owner"] == "bridge"
    assert cd.card_of(row(), ctx())["owner"] == "me"


def test_an_inbox_state_counts_from_its_last_state_change():
    c = cd.card_of(inbox_row(inbox_state="approved"), inbox_ctx({"state_at": "2026-10-24T10:30"}))
    assert c["state"]["since"] == "2026-10-24T10:30" and c["next"]["since"] == "2026-10-24T10:30"
    c = cd.card_of(inbox_row(), inbox_ctx({"state_at": None}))
    assert c["state"]["since"] == "2026-10-24T08:00"           # never changed: the time it was filed


def test_inbox_facts_names_the_last_state_change_not_the_last_event(tmp_path):
    root = bridge(tmp_path)
    events = root / "work" / "inbox" / "20261024-0800-resend" / "events"
    (events / "20261024T100000Z-02-x-defer.yaml").write_text(
        "verb: defer\nby: michael\nat: '2026-10-24T10:00'\nuntil: '2026-10-30'\n", encoding="utf-8")
    (events / "20261024T110000Z-03-x-note.yaml").write_text(
        "verb: note\nby: michael\nat: '2026-10-24T11:00'\ntext: later\n", encoding="utf-8")
    facts = details.inbox_facts(root, "20261024-0800-resend")
    assert facts["state_at"] == "2026-10-24T10:00" and facts["updated"] == "2026-10-24T11:00"
    d = details.inbox_detail(root, "20261024-0800-resend", [])
    assert d["card"]["state"]["since"] == "2026-10-24T10:00"


PROBE_SPECS = [
    {"gh_pr": "a/b#1"}, {"gh_pr": "a/b#1", "state": "green"}, {"gh_pr": "a/b#1", "state": "closed"},
    {"gh_pr": "a/b#1", "state": ""}, {"gh_issue": "a/b#2"}, {"gh_issue": "a/b#2", "state": "merged"},
    {"gh_issue": "a/b#2", "state": "open"}, {"task_status": "demo"}, {"task_status": "demo", "status": ""},
    {"path_exists": "out/x.pdf"}, {"after": "2026-10-30T09:00"}, {"after": "soon"},
    {"unseen_for": {"hours": 24}}, {"unseen_for": {"hours": None}}, {"unseen_for": 3},
    {"command": ["make", "check"]}, {"command": "make check"}, {"mystery": 1},
    {"all": [{"gh_pr": "a/b#1"}, {"after": "2026-10-30"}]}, {"any": [{"path_exists": "x"}, "junk"]},
]


def test_probe_text_reads_every_probe_as_logic_js_does(tmp_path):
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    web = Path(__file__).resolve().parents[1] / "web"
    script = tmp_path / "probe.mjs"
    script.write_text(
        f"import {{ probeText }} from {json.dumps((web / 'logic.js').as_uri())}\n"
        f"import {{ TABLES }} from {json.dumps((web / 'text.js').as_uri())}\n"
        f"const specs = {json.dumps(PROBE_SPECS)}\n"
        "const out = {}\n"
        "for (const lang of ['en', 'de']) out[lang] = specs.map(s => probeText(s, TABLES[lang]))\n"
        "console.log(JSON.stringify(out))\n", encoding="utf-8")
    result = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    js = json.loads(result.stdout)
    for lang in ("en", "de"):
        assert [cd.probe_text(s, T(lang)["card"]) for s in PROBE_SPECS] == js[lang], lang


# ---------------------------------------------------------------- the describe view (describe.py state_for)

VIEW = {"written": "human", "stale": True, "running": False, "last_error": None, "warnings": [],
        "by": "claude-haiku-5-5", "at": "2026-10-25",
        "model_mismatch": False, "proposal": {"id": "d0123456789", "brief": {**BRIEF, "goal": "A proposed goal"},
                                              "by": "claude-haiku-5-5", "at_ms": 1}}


def test_the_describe_view_says_who_wrote_a_stored_brief():
    """describe.json knows a brief a person changed by hand (its hash), which the brief itself cannot say"""
    c = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "brief": BRIEF}}, describe={"task:invoices": VIEW}))
    assert c["goal"] == BRIEF["goal"] and c["written"] == "human"
    ai = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "brief": BRIEF}}, describe={"task:invoices": {**VIEW, "written": "ai"}}))
    assert ai["written"] == "ai"


def test_a_proposal_in_the_view_never_replaces_the_stored_brief_and_fills_one_that_is_missing():
    stored = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "brief": BRIEF}}, describe={"task:invoices": VIEW}))
    assert stored["goal"] == BRIEF["goal"]
    missing = cd.card_of(row(), ctx(describe={"task:invoices": {**VIEW, "written": None}}))
    assert missing["goal"] == "A proposed goal" and missing["written"] == "ai"


def test_describe_state_is_the_view_of_a_task_or_inbox_key_slimmed_for_the_page():
    c = ctx(describe={"task:invoices": VIEW})
    got = cd.describe_state("task:invoices", c)
    assert got == {"written": "human", "stale": True, "stale_why": None, "running": False, "last_error": None, "warnings": [],
                   "model_mismatch": False, "proposal": VIEW["proposal"], "by": "claude-haiku-5-5", "at": "2026-10-25"}
    assert cd.describe_state("task:other", c) is None and cd.describe_state("ref:x", c) is None
    assert cd.describe_state(None, c) is None


# ---------------------------------------------------------------- references in the brief (brief_refs.py)

def test_the_references_of_a_brief_become_links_and_an_unresolved_one_a_gap():
    from lib.bridge_cockpit import brief_refs as br
    brief = {**BRIEF, "goal": "Every gap of epic #95 is closed", "acceptance": ["Bericht §6 is answered", "Nothing else"]}
    texts = [brief["goal"], *brief["acceptance"]]
    refs = br.resolutions(texts, br.reachable("Epic #95", {"sync": {"github": {"repo": "acme/app"}}}))
    tasks = {"invoices": {**TASK, "brief": brief}}
    c = cd.card_of(row(), ctx(tasks=tasks, describe={"task:invoices": {"written": "ai", "refs": refs}}))
    assert_shape(c)
    assert c["brief_refs"]["goal"] == [{"text": "Every gap of epic "},
                                       {"text": "acme/app#95", "ref": {"kind": "web", "href": "https://github.com/acme/app/issues/95"}},
                                       {"text": " is closed"}]
    assert c["brief_refs"]["acceptance"][0] == [{"text": "Bericht "}, {"text": "§6", "unresolved": True}, {"text": " is answered"}]
    assert c["brief_refs"]["acceptance"][1] is None
    assert "unresolved_ref" in c["gaps"]
    # without a describe view nothing says what the text points at: plain text, no gap
    plain = cd.card_of(row(), ctx(tasks=tasks))
    assert plain["brief_refs"] is None and "unresolved_ref" not in plain["gaps"]


# ---------------------------------------------------------------- a useful card: still holds, the asks, of whom

def test_a_question_to_someone_else_reads_as_asking_them_with_its_asks_on_the_card():
    brief = {**BRIEF, "verdict": "current", "to": "Sam", "ask": ["May open-bridge name you?", "Is the deadline fixed?"]}
    c = cd.card_of(inbox_row(gate="only-you"), inbox_ctx({"kind": "question", "gate": "only-you", "brief": brief}))
    assert_shape(c)
    assert c["to"] == "Sam" and c["ask"] == brief["ask"]
    assert c["next"]["what"] == "ask Sam" and c["next"]["who"] == "me"
    assert c["verdict"] == {"word": "current", "why": None}


def test_a_question_to_me_stays_a_question_to_answer():
    brief = {**BRIEF, "to": "me", "ask": ["Keep the raise or object?"]}
    c = cd.card_of(inbox_row(gate="only-you"), inbox_ctx({"kind": "question", "gate": "only-you", "brief": brief}))
    assert c["next"]["what"] == "answer" and c["to"] == "me"


def test_an_obsolete_brief_or_a_closed_task_makes_the_card_obsolete_with_a_reason():
    brief = {**BRIEF, "verdict": "obsolete", "verdict_why": "The meeting was this morning."}
    c = cd.card_of(inbox_row(), inbox_ctx({"brief": brief}))
    assert c["verdict"] == {"word": "obsolete", "why": "The meeting was this morning."}
    c = cd.card_of(inbox_row(task="old-task"), inbox_ctx({"task": "old-task"}, work={"old-task": "done_task"}))
    assert c["verdict"] == {"word": "obsolete", "why": "its task is closed"}


def test_an_inbox_card_takes_the_priority_of_its_task_when_its_row_has_none():
    c = cd.card_of(inbox_row(task="invoices", priority=None), inbox_ctx({"task": "invoices"}))
    assert c["priority"] == "P1"


def test_a_card_without_a_verdict_says_none():
    c = cd.card_of(inbox_row(), inbox_ctx())
    assert c["verdict"] is None and c["ask"] is None and c["to"] is None


def test_a_task_the_ai_found_done_says_so_with_why_a_stream_or_a_closed_task_never():
    brief = {**BRIEF, "verdict": "done", "verdict_why": "The log says it was merged."}
    tasks = {"invoices": {**TASK, "brief": brief}}
    c = cd.card_of(row(), ctx(tasks=tasks))
    assert c["verdict"] == {"word": "done", "why": "The log says it was merged."}
    stream = cd.card_of(row(work_kind="stream"), ctx(tasks=tasks, work={"invoices": "stream"}))
    assert stream["verdict"] is None, "a stream runs on, it is never done"
    closed = cd.card_of(row(work_kind="done_task", status="done"), ctx(tasks=tasks, work={"invoices": "done_task"}))
    assert closed["verdict"] is None
    current = cd.card_of(row(), ctx(tasks={"invoices": {**TASK, "brief": {**BRIEF, "verdict": "current"}}}))
    assert current["verdict"] is None, "a task card names only done: current is what every task is"


def test_an_inbox_card_the_ai_found_done_says_so_with_why():
    c = cd.card_of(inbox_row(), inbox_ctx({"brief": {**BRIEF, "verdict": "done", "verdict_why": "Merged on 10.11."}}))
    assert c["verdict"] == {"word": "done", "why": "Merged on 10.11."}


def test_who_takes_the_step_is_the_tasks_also_where_its_step_comes_from_an_inbox_item():
    # round 1 of the four answers: With … > Bridge wrote next.who bridge, but the step of the card came from the
    # task's open inbox item, so the card said "you", the point stayed in Plan and the owner could not be set back
    item_next = {"what": "Decide with Noa: keep or cancel", "from": "inbox", "since": "2026-10-20", "key": "inbox:x"}
    c = cd.card_of(row(next=item_next), ctx(tasks={"invoices": {**TASK, "next_who": "bridge"}}))
    assert c["next"]["who"] == "bridge" and c["next"]["what"] == "Decide with Noa: keep or cancel"
