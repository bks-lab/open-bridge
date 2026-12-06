# SPDX-License-Identifier: MIT
"""view.rest: an inbox point is named once and comes back only on a reason.

A morning briefing listed 23 inbox points under Do, most of them seen dozens of times, while the person's
assigned GitHub work stood nowhere. With `view.rest` a point is said once, on the day it first appears ("New,
for your information"), and from the next day it rests: out of the printed buckets, counted in one line, still
on the cockpit's cards. It wakes when something gives a reason: a due date near (or just past), the point
changed, a day it was put off to has come, urgency now, a calendar collision, or a `keep` rule. A resting point
nobody touched for `tidy_days` is offered for tidying in one line (briefing.py tidy).
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


bf = sys.modules.get("briefing") or _load("briefing", ROOT / "scripts" / "briefing.py")
bv = sys.modules.get("briefing_view") or _load("briefing_view", ROOT / "scripts" / "lib" / "briefing_view.py")
inbox = sys.modules.get("inbox") or _load("inbox", ROOT / "scripts" / "inbox.py")

NOW = dt.datetime(2026, 12, 7, 8, 0)          # a Monday
TODAY = NOW.date().isoformat()
YESTERDAY = (NOW.date() - dt.timedelta(days=1)).isoformat()


def day(offset: int) -> str:
    return (NOW.date() + dt.timedelta(days=offset)).isoformat()


def sec(sid, kind, items, status="ok"):
    return {"id": sid, "kind": kind, "title": sid, "status": status, "items": items, "all": items, "total": len(items)}


def result(*sections, seen="none", previous_at="2026-12-06T08:00", **extra):
    out = {"profile": "morning", "title": "Morning", "collected_at": NOW.isoformat(timespec="minutes"),
           "sections": list(sections), **extra}
    if previous_at:
        out["previous_at"] = previous_at
    if seen != "none":
        out["seen"] = seen
    return out


def profile(rest=None, style="triage", sections=None, **view):
    v = {"style": style, **view}
    if rest is not None:
        v["rest"] = rest
    return {"schema_version": 1, "scope": "user", "id": "morning", "for": "alice",
            "sections": sections or [{"kind": "inbox"}, {"kind": "tasks"}, {"kind": "advise"}, {"kind": "tracker", "id": "gh"}],
            "view": v}


def item(iid, title, created=None, **kw):
    created = created or f"{day(-30)}T09:00"
    return {"id": iid, "title": title, "state": "open", "urgency": "today", "kind": "decision", "gate": "only-you",
            "due": None, "task": None, "changed_at": created, "touched_at": kw.pop("touched_at", created),
            "from": "debrief", "new": False, "changed": False, **kw}


def iid(n: int) -> str:
    return f"20261101-0900-point-{n:02d}-abcd"


def seen_of(*ids, first=None, woke=None):
    return {"items": {i: {"first": first or day(-10), "woke": woke} for i in ids}}


def printed(view) -> dict:
    """{title: bucket id} of every printed row"""
    return {r["title"]: b["id"] for b in view["buckets"] for r in b["items"]}


def tend_kinds(view) -> dict:
    return {t["kind"]: t for t in view.get("tend") or []}


# ---------------------------------------------------------------- opt-in

def test_without_view_rest_nothing_changes():
    old = item(iid(1), "Old point")
    v = bv.build(result(sec("inbox", "inbox", [old]), seen=seen_of(iid(1))), profile())
    assert printed(v) == {"Old point": "do"}
    assert "announce" not in [b["id"] for b in v["buckets"]]
    assert v.get("seen") is None and not v.get("rest")


# ---------------------------------------------------------------- name it once, then rest

def test_a_point_first_seen_today_is_announced_then_rests_from_the_next_day():
    new = item(iid(1), "Fresh point", created=f"{TODAY}T07:00", new=True)
    v = bv.build(result(sec("inbox", "inbox", [new]), seen={"items": {}}), profile(rest={}))
    assert printed(v) == {"Fresh point": "announce"}
    ids = [b["id"] for b in v["buckets"]]
    assert ids[0] == "announce" or ids[ids.index("announce") - 1] == "do"
    assert v["seen"]["items"][iid(1)]["first"] == TODAY
    # a second run the same day says it again
    again = bv.build(result(sec("inbox", "inbox", [dict(new, new=False)]), seen=v["seen"]), profile(rest={}))
    assert printed(again) == {"Fresh point": "announce"}
    # the next day it rests
    tomorrow = {"items": {iid(1): {"first": YESTERDAY, "woke": None}}}
    later = bv.build(result(sec("inbox", "inbox", [dict(new, new=False)]), seen=tomorrow), profile(rest={}))
    assert printed(later) == {}
    assert [a["inbox_id"] for a in later["rest"]["asleep"]] == [iid(1)]
    assert tend_kinds(later)["asleep"]["n"] == 1


def test_the_announce_block_stands_after_do_and_is_numbered_like_every_row():
    due = item(iid(1), "Due today", due=TODAY)
    new = item(iid(2), "Fresh point", created=f"{TODAY}T07:00", new=True)
    gh = {"id": "acme/app#5", "title": "Review the release", "state": "review", "category": "qa"}
    v = bv.build(result(sec("inbox", "inbox", [due, new]), sec("gh", "tracker", [gh]),
                        seen=seen_of(iid(1)), number_book={}),
                 profile(rest={}))
    ids = [b["id"] for b in v["buckets"]]
    assert ids.index("announce") == ids.index("do") + 1
    nrs = {r["title"]: r["nr"] for b in v["buckets"] for r in b["items"]}
    assert sorted(nrs.values()) == list(range(1, len(nrs) + 1))
    # the day's number book keeps the announce row's number on the next build
    again = bv.build(result(sec("inbox", "inbox", [due, dict(new, new=False)]), sec("gh", "tracker", [gh]),
                            seen=v["seen"], number_book=v["number_book"]), profile(rest={}))
    assert {r["title"]: r["nr"] for b in again["buckets"] for r in b["items"]} == nrs


def test_the_first_run_rests_every_point_at_once_instead_of_announcing_a_flood():
    pts = [item(iid(n), f"Point {n}", new=True) for n in range(1, 6)]
    v = bv.build(result(sec("inbox", "inbox", pts), previous_at=None), profile(rest={}))
    assert printed(v) == {}
    assert all(e["first"] == YESTERDAY for e in v["seen"]["items"].values())
    assert tend_kinds(v)["rest_begins"]["n"] == 5


# ---------------------------------------------------------------- what wakes a point

def test_a_due_date_wakes_a_point_within_the_window_only():
    rows = [item(iid(1), "Due today", due=TODAY), item(iid(2), "Due tomorrow", due=day(1)),
            item(iid(3), "Two days over", due=day(-2)), item(iid(4), "Long over", due=day(-20)),
            item(iid(5), "Due next month", due=day(30))]
    v = bv.build(result(sec("inbox", "inbox", rows), seen=seen_of(*[r["id"] for r in rows])), profile(rest={}))
    assert set(printed(v)) == {"Due today", "Due tomorrow", "Two days over"}
    narrow = bv.build(result(sec("inbox", "inbox", rows), seen=seen_of(*[r["id"] for r in rows])),
                      profile(rest={"overdue_days": 1}))
    assert set(printed(narrow)) == {"Due today", "Due tomorrow"}


def test_urgency_now_wakes_a_point():
    v = bv.build(result(sec("inbox", "inbox", [item(iid(1), "Burning", urgency="now")]), seen=seen_of(iid(1))),
                 profile(rest={}))
    assert printed(v) == {"Burning": "do"}


def test_a_changed_point_wakes_and_stays_awake_for_the_rest_of_the_day():
    moved = item(iid(1), "Moved point", changed=True)
    v = bv.build(result(sec("inbox", "inbox", [moved]), seen=seen_of(iid(1))), profile(rest={}))
    assert printed(v) == {"Moved point": "do"}
    assert v["seen"]["items"][iid(1)]["woke"] == TODAY
    later_today = bv.build(result(sec("inbox", "inbox", [dict(moved, changed=False)]), seen=v["seen"]), profile(rest={}))
    assert printed(later_today) == {"Moved point": "do"}
    next_day = {"items": {iid(1): {"first": day(-10), "woke": YESTERDAY}}}
    after = bv.build(result(sec("inbox", "inbox", [dict(moved, changed=False)]), seen=next_day), profile(rest={}))
    assert printed(after) == {}


def test_a_point_that_comes_back_into_the_list_counts_as_changed():
    back = item(iid(1), "Back again", new=True)
    v = bv.build(result(sec("inbox", "inbox", [back]), seen=seen_of(iid(1))), profile(rest={}))
    assert printed(v) == {"Back again": "do"}


def test_a_point_put_off_to_today_wakes_on_that_day():
    deferred = item(iid(1), "Put off", state="deferred", until=f"{TODAY}T08:00")
    v = bv.build(result(sec("inbox", "inbox", [deferred]), seen=seen_of(iid(1))), profile(rest={}))
    assert set(printed(v)) == {"Put off"}
    # put off to a day long past, it rests again
    stale = dict(deferred, until=f"{day(-20)}T08:00")
    assert printed(bv.build(result(sec("inbox", "inbox", [stale]), seen=seen_of(iid(1))), profile(rest={}))) == {}


def test_a_keep_rule_keeps_a_point_awake():
    ask = item(iid(1), "A colleague asks", **{"from": "agent-approval/bob"})
    other = item(iid(2), "Something else")
    rest = {"keep": [{"when": {"from": "agent-approval/bob"}}]}
    v = bv.build(result(sec("inbox", "inbox", [ask, other]), seen=seen_of(iid(1), iid(2))), profile(rest=rest))
    assert printed(v) == {"A colleague asks": "do"}


def test_the_wake_list_says_which_reasons_count():
    due = item(iid(1), "Due today", due=TODAY)
    v = bv.build(result(sec("inbox", "inbox", [due]), seen=seen_of(iid(1))), profile(rest={"wake": ["now"]}))
    assert printed(v) == {}


def test_a_calendar_collision_wakes_its_point():
    pt = item(iid(1), "Call the client", due=f"{day(9)}T10:00")
    collision = {"id": f"advise:collision:{iid(1)}", "title": "collides", "check": "collision", "inbox": iid(1),
                 "urgency": "today", "events": [{"title": "Board meeting", "start": "10:00", "end": "11:00"}]}
    v = bv.build(result(sec("inbox", "inbox", [pt]), sec("advise", "advise", [collision]), seen=seen_of(iid(1))),
                 profile(rest={}))
    assert printed(v) == {"Call the client": "do"}


# ---------------------------------------------------------------- what never rests

def test_trackers_tasks_waiting_and_delegate_rows_never_rest():
    gh = {"id": "acme/app#5", "title": "Review the release", "state": "review", "category": "qa"}
    task = {"id": "launch", "title": "Launch", "state": "doing", "next": {"what": "Ship it", "who": "me", "due": TODAY},
            "blocked_by": None, "changed_at": day(-40), "url": "work/tasks/launch/STATUS.md"}
    report = item(iid(1), "A report the Bridge looks at", kind="finding", gate="your-yes", urgency="later")
    waiting = item(iid(2), "Waits on Bob", state="waiting", waits_for=True)
    v = bv.build(result(sec("inbox", "inbox", [report, waiting]), sec("gh", "tracker", [gh]),
                        sec("tasks", "tasks", [task]), seen=seen_of(iid(1), iid(2))),
                 profile(rest={}))
    got = printed(v)
    assert got["Review the release"] == "do" and got["Launch"] == "do"
    assert got["A report the Bridge looks at"] == "delegate"
    assert any("Waits on Bob" in t for t in got) and not v["rest"]["asleep"]


def test_an_item_filed_from_a_tracker_row_is_that_row_and_never_rests():
    gh = {"id": "acme/app#5", "title": "Review the release", "state": "review", "category": "qa"}
    filed = item(iid(1), "Review the release", key="briefing:morning:gh:acme/app#5", urgency="today")
    v = bv.build(result(sec("inbox", "inbox", [filed]), sec("gh", "tracker", [gh]), seen=seen_of(iid(1))),
                 profile(rest={}))
    assert printed(v) == {"Review the release": "do"} and not v["rest"]["asleep"]


def test_a_resting_inbox_line_does_not_swallow_its_task_s_next_step():
    pt = item(iid(1), "Old question about launch", task="launch")
    task = {"id": "launch", "title": "Launch", "state": "doing", "next": {"what": "Ship it", "who": "me", "due": TODAY},
            "blocked_by": None, "changed_at": day(-40), "url": "work/tasks/launch/STATUS.md"}
    v = bv.build(result(sec("inbox", "inbox", [pt]), sec("tasks", "tasks", [task]), seen=seen_of(iid(1))),
                 profile(rest={}))
    assert printed(v) == {"Launch": "do"}


# ---------------------------------------------------------------- the cockpit's pass

def test_the_cockpit_pass_marks_instead_of_removing_and_saves_nothing():
    old = item(iid(1), "Old point")
    new = item(iid(2), "Fresh point", created=f"{TODAY}T07:00", new=True)
    v = bv.build(result(sec("inbox", "inbox", [old, new]), seen=seen_of(iid(1)), number_book={}),
                 {**profile(rest={}), "_whole": True})
    rows = {r["title"]: r for b in v["buckets"] for r in b["items"]}
    assert rows["Old point"].get("asleep") is True and rows["Fresh point"].get("announce") is True
    assert "announce" not in [b["id"] for b in v["buckets"]]
    assert v.get("seen") is None
    # its numbers are the printed briefing's
    flat = bv.build(result(sec("inbox", "inbox", [old, new]), seen=seen_of(iid(1)), number_book={}), profile(rest={}))
    assert rows["Fresh point"].get("nr") == {r["title"]: r["nr"] for b in flat["buckets"] for r in b["items"]}["Fresh point"]


# ---------------------------------------------------------------- tidy and the record

def test_a_point_untouched_past_tidy_days_is_offered_for_tidying():
    stale = item(iid(1), "Stale", created=f"{day(-30)}T09:00", touched_at=f"{day(-20)}T09:00")
    fresh = item(iid(2), "Quiet but recent", created=f"{day(-30)}T09:00", touched_at=f"{day(-3)}T09:00")
    v = bv.build(result(sec("inbox", "inbox", [stale, fresh]), seen=seen_of(iid(1), iid(2))), profile(rest={}))
    asleep = {a["inbox_id"]: a for a in v["rest"]["asleep"]}
    assert asleep[iid(1)]["tidy"] is True and asleep[iid(1)]["idle_days"] == 20 and asleep[iid(1)]["age_days"] == 30
    assert asleep[iid(2)]["tidy"] is False
    t = tend_kinds(v)
    assert t["tidy"]["n"] == 1 and t["asleep"]["n"] == 2 and t["asleep"]["days"] == 30
    assert tend_kinds(bv.build(result(sec("inbox", "inbox", [stale, fresh]), seen=seen_of(iid(1), iid(2))),
                               profile(rest={"tidy_days": 2})))["tidy"]["n"] == 2


def test_the_record_keeps_only_open_points_and_keeps_all_when_the_inbox_failed():
    v = bv.build(result(sec("inbox", "inbox", [item(iid(1), "Open")]), seen=seen_of(iid(1), iid(9))), profile(rest={}))
    assert set(v["seen"]["items"]) == {iid(1)}
    failed = bv.build(result(sec("inbox", "inbox", [], status="error"), seen=seen_of(iid(1), iid(9))), profile(rest={}))
    assert set(failed["seen"]["items"]) == {iid(1), iid(9)}


def test_a_free_day_holds_a_new_point_back_for_the_next_working_day():
    sunday = dt.datetime(2026, 12, 6, 9, 0)
    new = item(iid(1), "Fresh on sunday", created="2026-12-06T08:00", new=True)
    r = result(sec("inbox", "inbox", [new]), seen={"items": {}})
    r["collected_at"] = sunday.isoformat(timespec="minutes")
    v = bv.build(r, profile(rest={}, off_days={"days": ["sat", "sun"]}))
    assert printed(v) == {}
    assert iid(1) not in v["seen"]["items"]


# ---------------------------------------------------------------- drawing

def test_every_bucket_style_prints_the_announce_block_and_the_rest_line():
    old = item(iid(1), "Old point")
    new = item(iid(2), "Fresh point", created=f"{TODAY}T07:00", new=True)
    for style in ("triage", "calm", "report"):
        v = bv.build(result(sec("inbox", "inbox", [old, new]), seen=seen_of(iid(1))), profile(rest={}, style=style))
        text = bv.draw(v)
        assert v["labels"]["announce_title"] in text, style
        assert "Fresh point" in text and "Old point" not in text, style
        assert v["labels"]["asleep_line"].format(n=1, days=30) in text, style


def test_german_words_exist_for_every_new_label():
    for key in ("announce_title", "asleep_line", "tidy_line", "rest_begins"):
        assert key in bv.LABELS and key in bv.LABELS_DE
    assert bv.LABELS_DE["announce_title"] == "Neu, zur Kenntnis"


# ---------------------------------------------------------------- validation

def test_view_rest_is_validated():
    good = {"wake": ["due", "now"], "overdue_days": 0, "tidy_days": 7, "keep": [{"when": {"from": "x"}}], "lift": 1,
            "announce_max": 5}
    assert bv.problems({"style": "triage", "rest": good}, None) == []
    assert bv.problems({"rest": {}}, None) == []
    for bad in ({"wake": ["sometimes"]}, {"overdue_days": -1}, {"tidy_days": 0}, {"keep": [{"x": 1}]},
                {"lift": "two"}, {"nonsense": 1}, {"keep": {"when": {}}}, "yes"):
        assert bv.problems({"rest": bad}, None), bad


def test_the_schema_takes_view_rest_and_the_new_labels():
    import pytest
    jsonschema = pytest.importorskip("jsonschema")
    schema = yaml.safe_load((ROOT / "workflow" / "briefings" / "_schema.yaml").read_text(encoding="utf-8"))
    inbox_only = [{"kind": "inbox"}]
    data = profile(rest={"wake": ["due"], "overdue_days": 3, "tidy_days": 14, "keep": [{"when": {"from": "x"}}],
                         "lift": 2, "announce_max": 8}, sections=inbox_only,
                   labels={"announce_title": "New", "asleep_line": "{n} resting ({days} days)"})
    jsonschema.validate(data, schema)
    assert bf.profile_problems(data, "morning") == []
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(profile(rest={"wake": ["sometimes"]}, sections=inbox_only), schema)


# ---------------------------------------------------------------- briefing.py: the record and tidy

def test_the_seen_record_is_saved_and_read_like_the_number_book(tmp_path):
    bf.save_seen_record(tmp_path, "morning", {"items": {iid(1): {"first": TODAY, "woke": None}}})
    assert bf.seen_record(tmp_path, "morning")["items"][iid(1)]["first"] == TODAY
    assert bf.seen_record(tmp_path, "nobody") is None
    # a profile that extends another reads the base's record while it has none of its own
    assert bf.seen_record(tmp_path, "cockpit", extends="morning")["items"][iid(1)]["first"] == TODAY
    assert bf.seen_record(tmp_path, "../evil") is None


def test_sec_inbox_says_when_a_point_was_last_touched(tmp_path):
    box = inbox.Inbox(tmp_path / "work" / "inbox", actor="test", clock=lambda: dt.datetime(2026, 11, 1, 9, 0))
    new_id = box.add(source="debrief", kind="decision", summary="A point", urgency="later", gate="only-you")
    box2 = inbox.Inbox(tmp_path / "work" / "inbox", actor="test", clock=lambda: dt.datetime(2026, 11, 20, 9, 0))
    box2.event(new_id, "note", text="looked at it")
    ctx = bf.Context(tmp_path, cfg={})
    rows = bf.sec_inbox({"kind": "inbox"}, ctx)
    got = next(r for r in rows if r["id"] == new_id)
    assert got["touched_at"].startswith("2026-11-20") and got["changed_at"].startswith("2026-11-01")


def _tidy_root(tmp_path):
    (tmp_path / "workflow" / "briefings").mkdir(parents=True)
    (tmp_path / "workflow" / "briefings" / "morning.yaml").write_text(yaml.safe_dump({
        "schema_version": 1, "scope": "user", "id": "morning", "default": True,
        "sections": [{"kind": "inbox"}], "view": {"style": "triage", "rest": {"tidy_days": 14}}}), encoding="utf-8")
    long_ago = dt.datetime.now() - dt.timedelta(days=40)
    box = inbox.Inbox(tmp_path / "work" / "inbox", actor="test", clock=lambda: long_ago)
    old = box.add(source="debrief", kind="decision", summary="Forgotten point", urgency="later", gate="only-you")
    box_now = inbox.Inbox(tmp_path / "work" / "inbox", actor="test")
    recent = box_now.add(source="debrief", kind="decision", summary="Recent point", urgency="later", gate="only-you")
    return old, recent


def test_tidy_lists_resting_points_untouched_past_tidy_days_and_drops_them_on_request(tmp_path, capsys):
    old, recent = _tidy_root(tmp_path)
    assert bf.main(["--root", str(tmp_path), "tidy", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [x["inbox_id"] for x in listed] == [old]
    assert listed[0]["idle_days"] >= 39
    assert bf.main(["--root", str(tmp_path), "tidy", "--drop"]) == 0
    capsys.readouterr()
    box = inbox.Inbox(tmp_path / "work" / "inbox", actor="test")
    assert {i.id for i in box.open_items()} == {recent}
    dropped = box.get(old)
    assert dropped.state == "dropped" and dropped.events[-1].data.get("reason") == "outdated"
    # tidy never saves the morning's record, snapshot or numbers
    assert not (tmp_path / ".bridge" / "briefings" / "morning.seen.json").exists()
    assert not (tmp_path / ".bridge" / "briefings" / "morning.last.json").exists()


def test_render_saves_the_record_and_no_save_leaves_it(tmp_path, capsys):
    _tidy_root(tmp_path)
    assert bf.main(["--root", str(tmp_path), "render", "--no-save"]) == 0
    assert not (tmp_path / ".bridge" / "briefings" / "morning.seen.json").exists()
    assert bf.main(["--root", str(tmp_path), "render"]) == 0
    out = capsys.readouterr().out
    record = json.loads((tmp_path / ".bridge" / "briefings" / "morning.seen.json").read_text(encoding="utf-8"))
    assert len(record["items"]) == 2
    assert "rest" not in json.loads((tmp_path / ".bridge" / "briefings" / "morning.last.json").read_text(encoding="utf-8"))
    assert "seen" not in json.loads((tmp_path / ".bridge" / "briefings" / "morning.last.json").read_text(encoding="utf-8"))
    assert out


def test_collect_json_carries_the_resting_list_for_an_agent(tmp_path, capsys):
    old, recent = _tidy_root(tmp_path)
    assert bf.main(["--root", str(tmp_path), "collect", "--json", "--no-save"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert {a["inbox_id"] for a in data["view"]["rest"]["asleep"]} == {old, recent}
    assert data["view"]["rest"]["lift"] == 2
    assert "seen" not in data and "seen" not in data["view"]
