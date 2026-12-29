# SPDX-License-Identifier: MIT
"""scripts/daily-block.py: what comes into the block, what each answer does at the source, and the way back."""
import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("daily_block", ROOT / "scripts/daily-block.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
T = dt.date(2026, 12, 22)      # a Tuesday


def block(root, today=T, lang="en", **own):
    return m.Block(root, today, {"language": {"conversation": lang}, "briefing": {"daily_block": own}})


def task(root, slug, extra="", status="doing"):
    d = root / "work/tasks" / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "STATUS.md").write_text(f"---\nslug: {slug}\nstatus: {status}\nheadline: Topic {slug}\n{extra}---\n\n# x\n", encoding="utf-8")
    return f"task:{slug}"


def item(root, i, *events, **k):
    d = root / "work/inbox" / i
    (d / "events").mkdir(parents=True)
    fields = {"schema_version": 1, "created": "2026-12-20T10:00", "from": "test", "kind": "question", "summary": f"Point {i}",
              "urgency": "today", "gate": "only-you", **k}
    (d / "item.yaml").write_text(json.dumps(fields), encoding="utf-8")
    for n, (verb, more) in enumerate(events):
        (d / "events" / f"20261221T10000{n}Z-00-web-{verb}.yaml").write_text(
            json.dumps({"verb": verb, "by": "web", "at": f"2026-12-21T10:00:0{n}", **more}), encoding="utf-8")
    return f"inbox:{i}"


def found(pid, why="was to rest until 6 Dec", area="Work", **k):
    return {"id": pid, "why": [why], "topic": "", "area": area, "refs": set(), "title": pid, **k}


def lay(b, rows):
    st = b.build(b.load(), rows)
    b.save(st)
    return st


@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(m.Block, "run", lambda self, *a: seen.append(a) or "")
    return seen


# ------------------------------------------------------------ what a point says about itself

BRIEF = {"goal": "The report is there again every morning.", "acceptance": ["It came today."], "name": "Morning report stopped",
         "stand": "The report has not come since Sunday.", "ask": ["Start the job again", "Check the report of tomorrow"],
         "verdict": "current", "to": "me", "by": "m-1", "at": "2026-12-21", "basis": "0" * 16, "edited": False}


def said(root, pid, lang="en"):
    """The point as the cockpit gets it: its row and its facts by label."""
    b = block(root, lang=lang)
    lay(b, [found(pid)])
    row = next(r for r in b.rows() if r["id"] == pid)
    return row, {f["label"]: f["text"] for f in row["facts"]}


def test_an_inbox_point_is_told_by_its_brief(tmp_path):
    raw = "job.sh ended with 3, see logs/morning/report.log on host-a"
    row, facts = said(tmp_path, item(tmp_path, "20261220-1000-a", ("describe", {"brief": BRIEF}), summary=raw, detail="rc=3"))
    assert row["title"] == "Morning report stopped", "a title with a path in it is no title"
    assert row["why"] == "Was to rest until 6 Dec. The report has not come since Sunday.", "said without a click"
    assert facts["What to do"] == "• Start the job again\n• Check the report of tomorrow"
    assert (facts["Goal"], facts["As filed"], facts["More"]) == (BRIEF["goal"], raw, "rc=3"), "nothing that was filed is lost"
    row, facts = said(tmp_path, item(tmp_path, "20261220-1001-b", ("describe", {"brief": BRIEF}), summary="Call the printer"))
    assert row["title"] == "Call the printer" and "As filed" not in facts, "a title that reads well stays"


def test_a_point_without_a_brief_or_with_a_broken_one_still_shows_what_was_filed(tmp_path):
    for n, events in enumerate(((), (("describe", {"brief": {"ask": "no list"}}),))):
        row, facts = said(tmp_path, item(tmp_path, f"20261220-100{n}-x", *events, summary="Logs in a/b/c", detail="line 1\nline 2"))
        assert (row["title"], row["why"]) == ("Logs in a/b/c", "Was to rest until 6 Dec")
        assert facts == {"More": "line 1\nline 2", "Filed": "2026-12-20"}


def test_a_filed_text_keeps_its_lines_and_loses_its_marks(tmp_path):
    long = "# Night run\n\n\n- build:   red\n  - deploy: skipped\n" + "x" * 900
    _, facts = said(tmp_path, item(tmp_path, "20261220-1000-a", detail=long))
    assert facts["More"].startswith("Night run\n- build: red\n- deploy: skipped\nxxx") and len(facts["More"]) <= 600


def test_what_the_briefing_filed_explains_itself(tmp_path):
    """The round trip: a command row with `facts`, filed by the briefing, read back by the block."""
    import briefing
    import inbox
    own = [{"label": "What happened", "text": "The nightly copy did not run."}, {"label": "What it means", "text": "Since Sunday\nnothing is saved: two days."},
           {"label": "Advice", "text": "You do it."}]
    row = {"id": "backup/nightly", "title": "The backup is two days old", "raw_state": "red", "state": "blocked", "facts": own}
    box = inbox.Inbox(tmp_path / "work/inbox", actor="t")
    profile = {"id": "morning", "sections": [{"kind": "command", "id": "sys", "to_inbox": [{"when": {"state": "blocked"}, "urgency": "now"}]}]}
    assert briefing.file_to_inbox(box, profile, {"sections": [{"id": "sys", "title": "Probes", "status": "ok", "items": [row]}]}) == (1, 0)
    (it,) = box.open_items()
    box.describe(it.id, BRIEF)
    got = block(tmp_path).rows()[0]
    assert (got["title"], got["why"]) == ("The backup is two days old", "Urgent, waits for you. The nightly copy did not run.")
    assert [(f["label"], f["text"]) for f in got["facts"]][:2] == [("What it means", "Since Sunday nothing is saved: two days."), ("Advice", "You do it.")]
    assert "What to do" not in {f["label"] for f in got["facts"]}, "said once, in the words of the source"


def test_labelled_lines_of_another_filer_do_not_replace_the_brief(tmp_path):
    row, facts = said(tmp_path, item(tmp_path, "20261220-1000-a", ("describe", {"brief": BRIEF}), detail="Run: 6aeb\nStep: letter", key="other:1"))
    assert "Run" not in facts and facts["More"] == "Run: 6aeb\nStep: letter" and "What to do" in facts


def test_a_task_says_where_it_stands(tmp_path):
    row, _ = said(tmp_path, task(tmp_path, "a", "brief: {goal: A goal, stand: The draft is with the printer.}\n"))
    assert row["why"] == "Was to rest until 6 Dec. The draft is with the printer."


@pytest.mark.parametrize("lang", ["en", "de"])
def test_every_answer_says_what_it_does(tmp_path, lang):
    b = block(tmp_path, lang=lang)
    pid = task(tmp_path, "a", "blocked_by: Ben\n")
    lay(b, [found(pid), found(item(tmp_path, "20261220-1000-a", closer="reporter"))])
    a, finding = (({s["id"]: s["does"] for s in r["actions"]}) for r in b.rows())
    assert set(a) == {*m.STEPS, "text"} and all(a.values()) and not any("{" in x for x in a.values())
    assert b.date(b.later()) in a["later"] and "Ben" in a["waiting"]
    assert finding["done"] != a["done"], "a finding its reporter closes comes back while its cause is there"
    answer = item(tmp_path, "20261220-1001-b", actions=["approve", "reject"])
    assert {s["id"]: bool(s["does"]) for s in b.steps({"id": answer}, None)} == {"approve": True, "reject": True}


def test_the_order_to_the_bridge_says_what_the_point_is_about(tmp_path, calls):
    pid = item(tmp_path, "20261220-1000-a", ("describe", {"brief": BRIEF}))
    lay(block(tmp_path), [found(pid)])
    prompt = block(tmp_path).act(pid, "bridge")["launch"]["prompt"]
    assert "The report has not come since Sunday." in prompt and "Start the job again" in prompt


# ------------------------------------------------------------ what is stale

def test_a_bare_number_needs_a_known_repository(tmp_path):
    b = block(tmp_path, repos={"acme": ["portal", "app-"]})
    assert b.refs("Merge app-web#67 and #9") == {"acme/app-web#67"}
    assert b.refs("PR #198", "acme/portal") == {"acme/portal#198"}
    assert b.refs("https://github.com/other/thing/issues/713") == {"other/thing#713"}
    assert b.refs("point #3, unknown#4") == set()


def test_a_passed_date_is_stale_a_resting_task_is_not(tmp_path):
    task(tmp_path, "old", 'next: {what: "Test", due: 2026-12-09}\n')
    task(tmp_path, "rests", 'quiet_until: 2027-01-11\nnext: {what: "wait", check: 2026-12-01}\n')
    task(tmp_path, "fresh", 'next: {what: "soon", due: 2026-12-21}\n')
    task(tmp_path, "closed", 'next: {what: "x", due: 2026-12-01}\n', status="done")
    b = block(tmp_path)
    got = b.with_evidence(list(b.stale_tasks()), {})
    assert [(r["id"], r["why"]) for r in got] == [("task:old", ["the date of its next step was 9 Dec"])]


def test_every_named_number_must_be_closed(tmp_path):
    b = block(tmp_path)
    row = lambda: {"id": "inbox:x", "why": [], "refs": {"a/b#1", "a/b#2"}}  # noqa: E731
    got = b.with_evidence([row()], {"a/b#1": True, "a/b#2": True})
    assert got[0]["why"] == ["everything it names is closed: b#1, b#2"] and b.suggestion(got[0], None) == "done"
    assert b.suggestion({**got[0], "id": "task:x"}, None) is None, "a task can be more than its pull request"
    assert not b.with_evidence([row()], {"a/b#1": True, "a/b#2": False})
    assert not b.with_evidence([row()], {"a/b#1": True}), "one number unreadable: no evidence"


def test_an_inbox_item_deferred_to_later_rests(tmp_path):
    b, base = block(tmp_path), {"id": "i", "summary": "s", "due": "2026-12-01"}
    stale = lambda **k: b.with_evidence(list(b.stale_inbox([{**base, **k}])), {})  # noqa: E731
    assert stale() and not stale(deferred_until="2027-01-11") and not stale(deferred_until="2026-12-22") and not stale(kind="idea")


def test_groups_cap_a_topic_and_collect_the_small_ones(tmp_path):
    row = lambda t: {"topic": t, "area": None}  # noqa: E731
    got = block(tmp_path, topics=["portal", "app"]).groups([row("2026-12-01-portal-x")] * 10 + [row("app-y")] * 2)
    assert [(n, len(r)) for n, r in got] == [("portal", 8), ("portal", 2), ("Other", 2)]


# ------------------------------------------------------------ the block

def test_left_out_points_come_first_and_lose_the_suggestion_after_three_days(tmp_path):
    rows = [found(task(tmp_path, f"t{i}")) for i in range(12)]
    st = lay(block(tmp_path), rows)
    assert len(st["points"]) == 8 and st["rest"] == 4
    st["points"] = st["points"][5:]
    block(tmp_path).save(st)
    stayed = [p["id"] for p in st["points"]]
    for n in range(1, 4):
        st = lay(block(tmp_path, T + dt.timedelta(days=n)), rows)
    assert [p["id"] for p in st["points"]][:3] == stayed and len(st["points"]) <= 8
    first = block(tmp_path, T + dt.timedelta(days=3)).rows()[0]
    assert first["suggest"] is None and "Left out 3 times" in first["why"]
    assert first["title"] == f"Topic {stayed[0][5:]}" and first["record"] == stayed[0]


def test_what_is_due_stands_in_front_also_during_the_day(tmp_path, calls):
    old = task(tmp_path, "old")
    lay(block(tmp_path), [found(old)])
    task(tmp_path, "today", "next: {what: x, who: me, check: 2026-12-22}\n")
    task(tmp_path, "rests", "next: {what: x, check: 2026-12-22}\nquiet_until: 2027-01-11\n")
    task(tmp_path, "twice", "next: {what: x, check: 2026-12-23}\n")
    item(tmp_path, "1a", due="2026-12-23", task="twice")
    item(tmp_path, "1b", ("close", {}), ("reopen", {}), urgency="now")
    item(tmp_path, "1c", due="2027-01-08")
    item(tmp_path, "1d", kind="idea", due="2026-12-22")
    item(tmp_path, "1e", ("defer", {"until": "2099-12-29"}), due="2026-12-22")
    item(tmp_path, "1f", gate="free", due="2026-12-22")
    item(tmp_path, "1g", ("close", {}), due="2026-12-22")
    rows = block(tmp_path).rows()
    assert [r["id"] for r in rows] == ["inbox:1b", "task:today", "inbox:1a", old]
    assert [r["why"] for r in rows[:3]] == ["Urgent, waits for you", "Due today", "Due tomorrow"]
    assert not any(r["suggest"] for r in rows[:3]) and rows[3]["suggest"] == "later"
    block(tmp_path).act("task:today", "later")
    assert "task:today" not in [r["id"] for r in block(tmp_path).rows()], "a booked point does not come back the same day"


def test_an_unreadable_inbox_leaves_the_block_standing(tmp_path, monkeypatch):
    a = task(tmp_path, "a")
    lay(block(tmp_path), [found(a)])
    monkeypatch.setattr(m.Block, "inbox_items", lambda self: (_ for _ in ()).throw(OSError("gone")))
    assert [r["id"] for r in block(tmp_path).rows()] == [a]


def test_closed_elsewhere_leaves_the_block_and_an_empty_one_offers_the_next(tmp_path):
    a, i = task(tmp_path, "a"), item(tmp_path, "1a")
    st = lay(block(tmp_path), [found(a), found(i)])
    assert block(tmp_path).head()[0]["title"] == "Go through today: 2 points, 0 more after them"
    (tmp_path / "work/tasks/a/STATUS.md").unlink()
    (tmp_path / "work/inbox/1a/events/20261222T100000Z-00-web-close.yaml").write_text("{verb: close, by: web, at: '2026-12-22T10:00:00'}")
    assert block(tmp_path).rows() == [] and block(tmp_path).head() == []
    block(tmp_path).save({**st, "rest": 4})
    assert block(tmp_path).rows()[0]["id"] == "next"


def test_language_and_a_bad_setting(tmp_path):
    a = task(tmp_path, "a", "next: {what: x, check: 2026-12-22}\n")
    b = block(tmp_path, lang="de-DE", size="many", due=-1)
    lay(b, [])
    row = b.rows()[0]
    assert (row["id"], row["why"], row["actions"][0]["label"]) == (a, "Heute fällig", "Erledigt")
    assert b.set["size"] == 8 and b.set["due"] == 5 and b.date(T) == "22.12."
    assert set(m.TEXT["de"]) == set(m.TEXT["en"])


# ------------------------------------------------------------ booking

def test_later_is_a_monday_after_the_holidays(tmp_path):
    assert block(tmp_path).later() == dt.date(2027, 1, 11)
    assert block(tmp_path, dt.date(2026, 12, 21)).later() == dt.date(2027, 1, 4)


def test_a_booked_point_rests_and_can_be_taken_back(tmp_path, calls):
    a = task(tmp_path, "a", "blocked_by: Ana\nblocked_since: 2026-11-20\nquiet_until: 2026-12-06\n")
    b = task(tmp_path, "b")
    lay(block(tmp_path), [found(a), found(b)])
    got = block(tmp_path).act(a, "later")
    assert calls[-1] == ("scripts/task.py", "wait", "a", "--until", "2027-01-11", "--on", "Ana")
    assert [p["id"] for p in block(tmp_path).load()["points"]] == [b]
    assert block(tmp_path).build(block(tmp_path).load(), [found(a), found(b)])["points"][0]["id"] == b
    block(tmp_path).act(a, got["undo"])
    assert calls[-1] == ("scripts/gen-board.py",)
    assert [p["id"] for p in block(tmp_path).load()["points"]] == [a, b]
    with pytest.raises(m.BlockError):
        block(tmp_path).act(a, got["undo"])
    block(tmp_path).act(b, "outdated")
    assert calls[-1][:3] == ("scripts/task.py", "close", "b") and "--declined" in calls[-1]


def test_inbox_steps_reach_the_inbox(tmp_path, calls):
    ids = [item(tmp_path, i, ("defer", {"until": "2026-12-01", "waits_on": "Ana"})) for i in ("1a", "1b", "1c")]
    lay(block(tmp_path), [found(i) for i in ids])
    assert block(tmp_path).rows()[0]["suggest"] == "waiting"
    assert block(tmp_path).act(ids[0], "waiting")["did"] == "with Ana, from 11 Jan"
    assert calls[-1] == ("scripts/inbox.py", "defer", "1a", "--until", "2027-01-11", "--on", "Ana", "--check")
    block(tmp_path).act(ids[1], "outdated")
    assert calls[-1][:5] == ("scripts/inbox.py", "drop", "1b", "--reason", "outdated")
    got = block(tmp_path).act(ids[2], "done")
    assert calls[-1][:3] == ("scripts/inbox.py", "close", "1c")
    block(tmp_path).act(ids[2], got["undo"])
    assert calls[-1][:3] == ("scripts/inbox.py", "reopen", "1c")


def held(root, i, until="2099-01-01T00:00:00+01:00", *events, **k):
    return item(root, i, *events, kind="draft", actions=["approve", "reject"], expires_at=until, **k)


def test_an_answer_that_waits_for_a_yes_or_no_offers_only_those(tmp_path, calls):
    ids = [held(tmp_path, i, "2099-01-01T00:00:00+01:00", ("defer", {"until": "2026-12-01"})) for i in ("1a", "1b")]
    lay(block(tmp_path), [found(i) for i in ids])
    row = block(tmp_path).rows()[0]
    # nothing is picked beforehand: "book all" must never send an answer nobody looked at
    assert [a["id"] for a in row["actions"]] == ["approve", "reject"] and row["suggest"] is None
    assert [a["label"] for a in block(tmp_path, lang="de").rows()[0]["actions"]] == ["Freigeben", "Ablehnen"]
    for step in ("done", "later", "text"):
        with pytest.raises(m.BlockError):
            block(tmp_path).act(ids[0], step, "it is done")
    assert calls == []
    got = block(tmp_path).act(ids[0], "approve")
    assert calls[-1][:3] == ("scripts/inbox.py", "approve", "1a")
    assert got["did"] == "approved" and "undo" not in got        # the answer may be on its way: no way back
    got = block(tmp_path).act(ids[1], "reject")
    assert calls[-1][:3] == ("scripts/inbox.py", "reject", "1b") and "undo" not in got
    assert block(tmp_path).load()["points"] == []


def test_an_answer_is_due_before_it_expires_and_an_expired_one_is_an_ordinary_point(tmp_path):
    soon = held(tmp_path, "1a", "2099-12-23T09:00:00+01:00")
    held(tmp_path, "1b", "2099-12-30T09:00:00+01:00")
    assert block(tmp_path, dt.date(2099, 12, 22)).due() == [(soon, "expires tomorrow")]
    old = held(tmp_path, "1c", "2020-01-01T00:00:00+01:00")
    lay(block(tmp_path), [found(old)])
    row = next(r for r in block(tmp_path).rows() if r["id"] == old)
    assert "done" in [a["id"] for a in row["actions"]]


def test_an_answer_about_to_expire_comes_in_whatever_the_limit(tmp_path):
    day = dt.date(2099, 12, 22)
    late = [task(tmp_path, f"t{n}", "next: {what: x, who: me, check: 2099-12-21}\n") for n in range(3)]
    ends = [held(tmp_path, i, "2099-12-23T09:00:00+01:00") for i in ("1a", "1b")]
    ids = [r["id"] for r in block(tmp_path, day, due=2).rows()]
    assert ids == [*late[:2], *ends], "two places for what is due, and both answers beside them"
    ends.append(held(tmp_path, "1c", "2099-12-22T18:00:00+01:00"))
    ids = [r["id"] for r in block(tmp_path, day, due=2).rows()]
    assert set(ids) == {*late[:2], *ends} and len(ids) == 5, "one that comes in later, the block already full"
    (tmp_path / "work/tasks/t0/STATUS.md").write_text("---\nslug: t0\nstatus: done\n---\n", encoding="utf-8")
    block(tmp_path, day, due=2).act(late[1], "mine")
    assert late[2] in [r["id"] for r in block(tmp_path, day, due=2).rows()], "the answers take no place of the others"


def test_an_answer_given_on_the_phone_leaves_the_block(tmp_path):
    pid = held(tmp_path, "1a", urgency="now")
    lay(block(tmp_path), [found(pid)])
    assert [r["id"] for r in block(tmp_path).rows()] == [pid]
    (tmp_path / "work/inbox/1a/events/20261222T100000Z-00-ada-approve.yaml").write_text(
        json.dumps({"verb": "approve", "by": "ada", "at": "2026-12-22T10:00:00"}), encoding="utf-8")
    assert pid not in [r["id"] for r in block(tmp_path).rows()]
    assert block(tmp_path).due() == []


def test_when_the_source_fails_the_point_stays(tmp_path, monkeypatch):
    a = task(tmp_path, "a")
    lay(block(tmp_path), [found(a)])
    monkeypatch.setattr(m.Block, "run", lambda *x: (_ for _ in ()).throw(m.BlockError("no")))
    with pytest.raises(m.BlockError):
        block(tmp_path).act(a, "done")
    assert [p["id"] for p in block(tmp_path).load()["points"]] == [a]


def test_a_closed_task_comes_back_with_its_whole_head(tmp_path, monkeypatch):
    a = task(tmp_path, "a", "blocked_by: Ana\nquiet_until: 2026-12-06\n")
    here, there = tmp_path / "work/tasks/a/STATUS.md", tmp_path / "work/done/2026-12/a/STATUS.md"
    before = here.read_text(encoding="utf-8")

    def run(self, *argv):       # like task.py: closing and reopening lose blocked_by
        if argv[1:2] == ("close",):
            there.parent.mkdir(parents=True)
            here.rename(there)
            there.write_text("---\nstatus: done\n---\n", encoding="utf-8")
        elif argv[1:2] == ("reopen",):
            here.write_text(there.read_text(encoding="utf-8").replace("done", "doing"), encoding="utf-8")
            there.unlink()
            there.parent.rmdir()
        return ""
    monkeypatch.setattr(m.Block, "run", run)
    lay(block(tmp_path), [found(a)])
    got = block(tmp_path).act(a, "done")
    block(tmp_path).act(a, got["undo"])
    assert here.read_text(encoding="utf-8") == before
    got = block(tmp_path).act(a, "done")
    there.write_text("---\nstatus: done\nnew: by hand\n---\n", encoding="utf-8")
    block(tmp_path).act(a, got["undo"])
    assert "new: by hand" in here.read_text(encoding="utf-8"), "somebody else's change stays"


def test_a_slow_machine_closed_counts_as_booked(tmp_path, monkeypatch):
    a = task(tmp_path, "a")
    lay(block(tmp_path), [found(a)])

    def run(self, *argv):
        there = tmp_path / "work/done/2026-12/a"
        there.parent.mkdir(parents=True)
        (tmp_path / "work/tasks/a").rename(there)
        raise m.subprocess.TimeoutExpired(argv, 50)
    monkeypatch.setattr(m.Block, "run", run)
    got = block(tmp_path).act(a, "outdated")
    assert got["ok"] and got["undo"] and block(tmp_path).load()["points"] == []


def test_you_do_it_hands_back_an_order(tmp_path, calls):
    a = task(tmp_path, "a", "next: {what: ask Ana}\n")
    lay(block(tmp_path), [found(a)])
    got = block(tmp_path).act(a, "bridge")
    assert "ask Ana" in got["launch"]["prompt"] and "work/tasks/a/STATUS.md" in got["launch"]["prompt"]
    assert not calls and set(got["launch"]) == {"summary", "prompt", "key"}


def test_what_lies_with_someone_else_is_offered_and_booked_so(tmp_path, calls):
    a = task(tmp_path, "a", 'blocked_by: "Ana Weber (answer on the offer)"\n')
    b = task(tmp_path, "b", "next: {what: send it, who: ben}\n")
    c = task(tmp_path, "c", 'blocked_by: "Talk with Ana about x"\nnext: {what: y, who: me}\n')
    lay(block(tmp_path), [found(a), found(b), found(c)])
    rows = {r["id"]: r for r in block(tmp_path).rows()}
    who = {k: next((s["label"] for s in r["actions"] if s["id"] == "waiting"), None) for k, r in rows.items()}
    assert who == {a: "With Ana Weber", b: "With Ben", c: None}
    assert [rows[k]["suggest"] for k in (a, b, c)] == ["waiting", "waiting", "later"]
    block(tmp_path).act(b, "waiting")
    assert calls[-1][:3] == ("scripts/task.py", "wait", "b") and calls[-1][-2:] == ("--on", "Ben")
    with pytest.raises(m.BlockError):
        block(tmp_path).act(c, "waiting")


# ------------------------------------------------------------ own words

def reads(monkeypatch, **answer):
    class R:
        returncode, stdout, stderr = 0, json.dumps({"structured_output": answer}), ""
    monkeypatch.setattr(m.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: R)


def test_own_words_are_read_and_stand_in_the_record(tmp_path, calls, monkeypatch):
    a, b, c = (task(tmp_path, x, "blocked_by: Ben\n") for x in "abc")
    lay(block(tmp_path), [found(a), found(b), found(c)])
    assert block(tmp_path).rows()[0]["actions"][-1] == {"id": "text", "label": "Something else …", "text": True,
                                                        "does": "Say in your own words what should happen."}
    reads(monkeypatch, step="waiting", who="Ana", until="2027-01-15")
    assert block(tmp_path).act(a, "text", "Ana has it, mid January")["did"] == "with Ana, from 15 Jan"
    assert calls[-2] == ("scripts/task.py", "wait", "a", "--until", "2027-01-15", "--on", "Ana")
    assert calls[-1][1:3] == ("note", "a") and "Ana has it, mid January" in calls[-1][3]
    assert block(tmp_path).load()["resting"][a] == "2027-01-15"
    reads(monkeypatch, step="bridge")
    assert "What was asked: write Ben a mail" in block(tmp_path).act(b, "text", "write Ben a mail")["launch"]["prompt"]
    with pytest.raises(m.BlockError):
        block(tmp_path).act(c, "text", "  ")


@pytest.mark.parametrize("answer", [{}, {"step": "delete all"}, {"step": "waiting"}])
def test_an_unclear_sentence_goes_to_the_bridge(tmp_path, monkeypatch, answer):
    reads(monkeypatch, **answer)
    assert block(tmp_path).read_words("x", "y")[0] == "bridge"


def test_an_impossible_day_does_not_count_and_the_reading_can_be_off(tmp_path, monkeypatch):
    for until in ("2026-12-01", "2030-01-01", "mid January", "2027-02-31"):
        reads(monkeypatch, step="later", until=until)
        assert block(tmp_path).read_words("x", "y") == ("later", None, None)
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: pytest.fail("no model call"))
    assert block(tmp_path, read_words=False).read_words("x", "y")[0] == "bridge"


# ------------------------------------------------------------ a source of one's own

SOURCE = '''
import json, pathlib, sys
box = pathlib.Path("jobs.json"); rows = json.loads(box.read_text())
if sys.argv[1] == "rows":
    print(json.dumps(rows))
elif sys.argv[3].startswith("restore:"):
    box.write_text(sys.argv[3][8:])
else:
    box.write_text("[]"); pathlib.Path("seen").write_text(" ".join(sys.argv[2:]))
    print(json.dumps({"undo": json.dumps(rows)}))
'''


def test_a_source_brings_rows_and_books_them_itself(tmp_path):
    (tmp_path / "src.py").write_text(SOURCE)
    rows = [{"id": "jobs:1", "title": "Application Acme", "why": "9 days without an answer", "suggest": "done",
             "labels": {"done": "No answer"}, "facts": [{"label": "Sent", "text": "13 Dec"}]},
            {"id": "other:1", "title": "not its own", "why": "x"}, {"id": "jobs:2", "title": "no reason"}]
    (tmp_path / "jobs.json").write_text(json.dumps(rows))
    b = block(tmp_path, sources=[{"id": "jobs", "argv": [sys.executable, "src.py"]}, {"id": "task", "argv": ["x"]}, {"id": "bad"}])
    assert list(b.sources) == ["jobs"]
    got = b.rows()
    assert [(r["id"], r["suggest"], r["actions"][0]["label"], r["facts"][0]["text"]) for r in got] == [("jobs:1", "done", "No answer", "13 Dec")]
    res = b.act("jobs:1", "done")
    assert (tmp_path / "seen").read_text() == "jobs:1 done 2027-01-11 " and b.rows() == []
    b.act("jobs:1", res["undo"])
    assert json.loads((tmp_path / "jobs.json").read_text()) == rows and [r["id"] for r in b.rows()] == ["jobs:1"]


def test_a_failing_source_costs_only_its_own_rows(tmp_path, capsys):
    task(tmp_path, "old", "next: {what: x, due: 2026-12-01}\n")
    b = block(tmp_path, sources=[{"id": "jobs", "argv": [sys.executable, "-c", "raise SystemExit('broken')"]}])
    assert [r["id"] for r in b.rows()] == ["task:old"] and "source jobs: broken" in capsys.readouterr().err


# ------------------------------------------------------------ the command line, with the real task.py and inbox.py

def test_command_line_end_to_end(tmp_path, capsys):
    import shutil
    for part in ("scripts", "work/_template"):
        if (ROOT / part).is_dir():
            shutil.copytree(ROOT / part, tmp_path / part, ignore=shutil.ignore_patterns("tests", "web", "__pycache__"))
    task(tmp_path, "old", "priority: P2\nnext: {what: call, due: 2020-01-01}\n")
    item(tmp_path, "20200101-1000-old-1a2b", due="2020-01-01")
    root = ["--root", str(tmp_path)]
    assert m.main([*root, "rows"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert {r["id"] for r in rows} == {"task:old", "inbox:20200101-1000-old-1a2b"}
    assert m.main([*root, "suggest", "1", "done", "seen in the mailbox"]) == 0
    assert "Seen in the mailbox" in capsys.readouterr().out
    for pid, gone in (("inbox:20200101-1000-old-1a2b", None), ("task:old", tmp_path / "work/tasks/old/STATUS.md")):
        before = gone.read_text(encoding="utf-8") if gone else None
        assert m.main([*root, "act", pid, "done"]) == 0, capsys.readouterr().err
        undo = json.loads(capsys.readouterr().out)["undo"]
        assert pid not in [r["id"] for r in m.Block(tmp_path).rows()]
        assert m.main([*root, "act", pid, undo]) == 0, capsys.readouterr().err
        capsys.readouterr()
        assert pid in [r["id"] for r in m.Block(tmp_path).rows()]
        if gone:
            assert gone.read_text(encoding="utf-8") == before
    assert m.main([*root, "act", "task:none", "done"]) == 1
