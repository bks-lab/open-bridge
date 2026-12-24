# SPDX-License-Identifier: MIT
"""Contract for scripts/lib/briefing_view.py: how a briefing is shown, chosen per profile.

The sections of a profile say where the data comes from. The `view:` block says how
the reader sees it. `style: sources` (the default) prints one block per section, the
briefing as it always was. `triage` sorts every row by who is on the move and when (do,
plan, delegate, waiting), shows a thing once even when two sources carry it, and puts
housekeeping last. `brevity` is the bottom line plus the top three with why they
matter. `plan` lays the day's work into the free gaps of the calendar.

All of it is computed here, deterministically, so the shape does not depend on which
agent renders it or what that agent remembered.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import re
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
bv = _load("briefing_view", ROOT / "scripts" / "lib" / "briefing_view.py")
inbox = sys.modules.get("inbox") or _load("inbox", ROOT / "scripts" / "inbox.py")

NOW = dt.datetime(2026, 10, 5, 7, 45)
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def sec(sid, kind, items, status="ok", title=None, **extra):
    return {"id": sid, "kind": kind, "title": title or sid, "status": status, "items": items, "all": items,
            "total": len(items), **extra}


def result(*sections, previous_at=None):
    out = {"profile": "morning", "title": "Morning", "collected_at": NOW.isoformat(timespec="minutes"),
           "sections": list(sections)}
    if previous_at:
        out["previous_at"] = previous_at
    return out


def profile(view=None, mutes=None, sections=None, **extra):
    p = {"schema_version": 1, "scope": "user", "id": "morning", "for": "alice",
         "sections": sections or [{"kind": "inbox"}, {"kind": "advise"}, {"kind": "tasks"},
                                  {"kind": "tracker", "id": "gh", "provider": "github"},
                                  {"kind": "tracker", "id": "board", "provider": "github-board"},
                                  {"kind": "calendar"}, {"kind": "activity"}, {"kind": "workplace"}]}
    if view is not None:
        p["view"] = view
    if mutes is not None:
        p["mutes"] = mutes
    return {**p, **extra}


def inbox_item(iid, title, urgency="today", kind="decision", gate="your-yes", due=None, **kw):
    return {"id": iid, "title": title, "state": kw.pop("state", "open"), "urgency": urgency, "kind": kind,
            "gate": gate, "due": due, "task": kw.pop("task", None), **kw}


def task_item(slug, title=None, nxt=None, blocked_by=None, changed_at="2026-10-04", state="doing"):
    return {"id": slug, "title": title or slug, "state": state, "next": nxt, "blocked_by": blocked_by,
            "changed_at": changed_at, "url": f"work/tasks/{slug}/STATUS.md"}


def buckets(view):
    return {b["id"]: [i["title"] for i in b["items"]] for b in view["buckets"]}


def sample():
    return result(
        sec("inbox", "inbox", [inbox_item("i1", "Post the launch note", gate="only-you", due="2026-10-06T15:00"),
                               inbox_item("i2", "Reschedule the sparring", urgency="later", kind="question")]),
        sec("advise", "advise", [
            {"id": "advise:quiet:keys", "title": "keys untouched for 7 days (park?)", "check": "quiet",
             "urgency": "later", "task": "keys"},
            {"id": "advise:wip:cap", "title": "9 tasks active, cap 8: close or park one", "check": "wip",
             "urgency": "later"}]),
        sec("tasks", "tasks", [
            task_item("typesafe", "CV matching", nxt={"what": "Draft the TypeSafe request", "who": "bridge"}),
            task_item("timesheet", "Time tracking", nxt={"what": "Sketch the data model", "who": "me"}),
            task_item("austria", "Austria onboarding", blocked_by="test run at the customer",
                      changed_at="2026-09-18"),
            task_item("a2a", "Bridge to bridge", nxt={"what": "Free up the mini", "who": "ada"},
                      changed_at="2026-10-01"),
            task_item("keys", "Keychain backup", nxt={"what": "Restore test", "who": "me"}),
            task_item("bare", "Task without next step")]),
        sec("gh", "tracker", [{"id": "acme/infra#17", "title": "Time tracking requirements", "state": "new",
                               "category": "open", "url": "https://github.com/acme/infra/issues/17"}]),
        sec("board", "tracker", [{"id": "acme/infra#17", "title": "Time tracking requirements", "state": "new",
                                  "category": "open", "url": "https://github.com/acme/infra/issues/17"}]),
        sec("calendar", "calendar", [{"id": "c1", "title": "Football training", "start": "2026-10-05T16:30",
                                      "end": "2026-10-05T18:00"},
                                     {"id": "c2", "title": "Mini review", "start": "2026-10-06T16:00",
                                      "end": "2026-10-06T17:00"}]),
        sec("activity", "activity", [{"id": "x", "title": "rebuilt the daemon", "changed_at": "2026-10-04T22:59",
                                      "project": "orbit", "new": True}]),
        sec("workplace", "workplace", [{"id": "a2a", "title": "Bridge to bridge", "state": "resume"},
                                       {"id": "typesafe", "title": "CV matching", "state": "new"}]),
    )


# ---------------------------------------------------------------- the choice

def test_without_a_view_block_the_briefing_is_the_one_it_always_was():
    r = result(sec("tasks", "tasks", [task_item("alpha")]))
    assert bv.style_of(profile()) == "sources"
    assert bf.render_view(r, profile()) == bf.render(bf._public(r))


def test_style_comes_from_the_profile_and_a_flag_overrides_it_once():
    p = profile(view={"style": "triage"})
    assert bv.style_of(p) == "triage"
    assert bv.style_of(p, "brevity") == "brevity"


def test_the_view_block_is_validated():
    assert bv.problems({"style": "triage", "max_items": 10, "buckets": [{"id": "do", "title": "Do"}]}, []) == []
    bad = bv.problems({"style": "fancy", "max_items": 0, "colour": "x", "buckets": [{"id": "later"}],
                       "plan": {"workday": {"start": "8"}}}, [{"section": "advise"}])
    text = " | ".join(bad)
    for needle in ("style", "max_items", "colour", "later", "workday", "mutes"):
        assert needle in text, needle


def test_profile_validation_knows_view_mutes_and_section_bucket(tmp_path):
    data = profile(view={"style": "triage"}, mutes=[{"section": "advise", "when": {"check": "quiet"}}])
    data["sections"][1]["bucket"] = "drop"
    assert bf.profile_problems(data, "morning") == []
    data["sections"][1]["bucket"] = "someday"
    assert any("bucket" in p for p in bf.profile_problems(data, "morning"))


# ---------------------------------------------------------------- triage: one place per thing

def test_triage_sorts_every_row_by_what_to_do_with_it():
    view = bv.build(sample(), profile(view={"style": "triage"}))
    b = buckets(view)
    assert "Post the launch note" in b["do"]                    # only you, due tomorrow
    assert "Reschedule the sparring" in b["plan"]               # yours, no date
    assert "Time tracking" in b["plan"]  # next step who: me, the row named by its task (its step apart)
    assert "CV matching" in b["delegate"]        # next step who: bridge
    assert "Austria onboarding" in b["waiting"]                 # blocked_by
    assert "Bridge to bridge" in b["waiting"]  # next step at another person
    assert "drop" not in b                                      # no bucket "park or drop" any more
    assert "Keychain backup" in b["plan"]                       # a quiet task stays in its own bucket, resting
    rest = next(r for x in view["buckets"] for r in x["items"] if r["title"] == "Keychain backup")
    assert rest["resting"] is True and not any("untouched" in t for x in b.values() for t in x)


def test_a_thing_two_sources_carry_is_shown_once_with_both_sources():
    view = bv.build(sample(), profile(view={"style": "triage"}))
    rows = [i for b in view["buckets"] for i in b["items"] if i["title"] == "Time tracking requirements"]
    assert len(rows) == 1
    assert rows[0]["sources"] == ["gh", "board"]


def test_housekeeping_goes_last_and_names_tasks_without_a_next_step():
    view = bv.build(sample(), profile(view={"style": "triage"}))
    text = " | ".join(view["hygiene"])
    assert "9 tasks active" in text
    assert "bare" in text                                        # no next step: said, not hidden
    out = ANSI.sub("", bv.draw(view))
    assert out.index("Waiting") < out.index("9 tasks active")


def test_housekeeping_also_comes_as_facts_one_per_line_so_a_page_can_say_what_to_do():
    # the cockpit writes its own sentence per kind (views/detail.js), the terminal keeps the label text
    r = sample()
    r["sections"][3] = sec("gh", "tracker", [], status="error", reason="API rate limit")
    view = bv.build(r, profile(view={"style": "triage", "buckets": [{"id": "do"}, {"id": "plan"}]},
                               mutes=[{"section": "advise", "when": {"check": "quiet"}}]))
    tend = view["tend"]
    assert [x["text"] for x in tend] == view["hygiene"]
    kinds = {x["kind"]: x for x in tend}
    assert kinds["error"]["title"] and kinds["error"]["reason"] == "API rate limit"
    assert kinds["no_next"]["n"] == len(kinds["no_next"]["names"]) and "bare" in kinds["no_next"]["names"]
    assert kinds["muted"]["n"] == 1
    assert kinds["hidden"]["n"] >= 1 and kinds["hidden"]["names"]
    assert {x["kind"] for x in tend} <= {"error", "untasked", "repos_skipped", "note", "owed", "no_next", "muted", "hidden"}


def test_waiting_shows_how_long_and_nudges_after_the_threshold():
    view = bv.build(sample(), profile(view={"style": "triage",
                                            "buckets": [{"id": "waiting", "nudge_after_days": 7}]}))
    row = next(i for b in view["buckets"] for i in b["items"] if i["title"] == "Austria onboarding")
    assert any("17" in w for w in row["why"])
    assert row.get("nudge") is True


def test_a_failed_section_is_a_housekeeping_line_not_a_hole():
    r = sample()
    r["sections"][3] = sec("gh", "tracker", [], status="error", reason="API rate limit")
    view = bv.build(r, profile(view={"style": "triage"}))
    assert any("API rate limit" in h for h in view["hygiene"])


def test_mutes_hide_matching_rows_and_say_how_many():
    view = bv.build(sample(), profile(view={"style": "triage"},
                                      mutes=[{"section": "advise", "when": {"check": "quiet"}}]))
    assert not any("keys" in t for t in buckets(view).get("drop", []))
    assert "Keychain backup" in buckets(view)["plan"]   # the task itself is back in its bucket
    assert any("1 muted" in h for h in view["hygiene"])


def test_a_section_can_force_its_bucket():
    p = profile(view={"style": "triage"})
    p["sections"][3]["bucket"] = "delegate"
    assert "Time tracking requirements" in buckets(bv.build(sample(), p))["delegate"]


def test_a_bucket_left_out_of_the_list_is_hidden_and_counted():
    view = bv.build(sample(), profile(view={"style": "triage", "buckets": [{"id": "do"}, {"id": "plan"}]}))
    assert [b["id"] for b in view["buckets"]] == ["do", "plan"]
    assert any("hidden" in h for h in view["hygiene"])


def test_bucket_titles_order_and_labels_come_from_the_profile():
    view = bv.build(sample(), profile(view={
        "style": "triage", "labels": {"end": "Das war's für heute."},
        "buckets": [{"id": "delegate", "title": "Mache ich"}, {"id": "do", "title": "Tun (du, heute)"},
                    {"id": "plan"}, {"id": "waiting"}, {"id": "drop"}]}))
    out = ANSI.sub("", bv.draw(view))
    assert out.index("Mache ich") < out.index("Tun (du, heute)")
    assert out.rstrip().endswith("Das war's für heute.")


# ---------------------------------------------------------------- the top and the frame

def test_headline_says_what_is_yours_how_long_you_are_free_and_the_next_hard_date():
    view = bv.build(sample(), profile(view={"style": "triage"}))
    h = view["headline"]
    assert "16:30" in h                                           # free until the training
    assert "Post the launch note" in h or "06.10" in h            # the next hard date


def test_the_headline_counts_only_what_asks_you():
    # an idea or a finding due today still stands in Do, but "for you today" counts the asks and the work
    r = result(sec("inbox", "inbox", [
        inbox_item("i1", "Merge the release", kind="decision"),
        inbox_item("i2", "A dark mode one day", kind="idea", gate="only-you"),
        inbox_item("i3", "Disk at 91 %", kind="finding"),
        inbox_item("i4", "Which date suits?", kind="question", gate="only-you")]))
    view = bv.build(r, profile(view={"style": "triage"}))
    assert len(buckets(view)["do"]) == 4
    assert view["headline"].startswith("2 asks for you today · 2 reports")
    assert {i["title"]: i["art"] for i in view["buckets"][0]["items"]}["A dark mode one day"] == "idea"


def test_since_last_names_what_changed_since_the_previous_run():
    r = sample()
    r["previous_at"] = "2026-10-05T07:18"
    r["sections"][0]["items"][0]["new"] = True
    view = bv.build(r, profile(view={"style": "triage", "since_last": True}))
    assert "07:18" in view["since"] and "1 new" in view["since"]


def test_activity_is_not_a_bucket_and_tabs_are_one_line():
    view = bv.build(sample(), profile(view={"style": "triage"}))
    assert not any(i["title"] == "rebuilt the daemon" for b in view["buckets"] for i in b["items"])
    assert "2" in view["workplace"]


def test_max_items_caps_the_whole_briefing_and_it_ends():
    view = bv.build(sample(), profile(view={"style": "triage", "max_items": 3}))
    shown = sum(len(b["items"]) for b in view["buckets"])
    assert shown == 3 and view["more"] > 0
    out = ANSI.sub("", bv.draw(view))
    assert f"+{view['more']}" in out and "That's all for today." in out


def test_answer_keys_number_rows_across_buckets_and_name_the_four_answers_once():
    view = bv.build(sample(), profile(view={"style": "triage", "answer_keys": True}))
    out = ANSI.sub("", bv.draw(view))
    numbers = [int(n) for n in re.findall(r"^\s+(\d+)\s", out, flags=re.M)]
    assert numbers == list(range(1, len(numbers) + 1)) and numbers
    assert out.count("do · later · done · obsolete") == 1


def test_long_rows_wrap_at_a_word_and_are_never_cut():
    r = result(sec("inbox", "inbox", [inbox_item(
        "i1", "Unsubscribe the radar mail once the inbox carries the findings (wrapper: --email gone) "
              "and confirm it on the next morning run")]))
    out = ANSI.sub("", bv.draw(bv.build(r, profile(view={"style": "triage", "width": 60}))))
    assert all(len(line) <= 60 for line in out.splitlines())
    assert "--email gone" in out.replace("\n", " ").replace("  ", " ") or "--email" in out


def test_color_only_with_meaning_and_never_when_off():
    view = bv.build(sample(), profile(view={"style": "triage"}))
    assert not ANSI.search(bv.draw(view, color=False))
    assert ANSI.search(bv.draw(view, color=True))
    off = bv.build(sample(), profile(view={"style": "triage", "color": "none"}))
    assert not ANSI.search(bv.draw(off, color=True))


# ---------------------------------------------------------------- the other two styles

def test_brevity_is_the_bottom_line_plus_three_with_why():
    view = bv.build(sample(), profile(view={"style": "brevity"}))
    assert len(view["top"]) == 3
    assert view["top"][0]["title"] == "Post the launch note"
    assert all(t["why"] for t in view["top"])
    out = ANSI.sub("", bv.draw(view))
    assert view["headline"] in out and "+" in out


def test_plan_lays_your_work_into_the_free_gaps_and_ends_the_day():
    view = bv.build(sample(), profile(view={"style": "plan", "plan": {"workday": {"start": "08:00", "end": "17:00"},
                                                                   "default_minutes": 30}}))
    slots = view["plan"]["slots"]
    starts = [s["start"] for s in slots]
    assert starts == sorted(starts) and starts[0] >= "08:00"
    assert any(s["title"] == "Football training" and s["start"] == "16:30" for s in slots)
    mine = [s for s in slots if s.get("kind") == "work"]
    assert mine and all(s["end"] <= "16:30" or s["start"] >= "18:00" for s in mine)
    assert view["plan"]["parallel"]                               # what the bridge does meanwhile
    assert view["plan"]["shutdown"] == "17:00"


# ---------------------------------------------------------------- through the engine

def test_tasks_carry_their_next_step_from_the_frontmatter(tmp_path):
    root = tmp_path / "b"
    d = root / "work" / "tasks" / "alpha"
    d.mkdir(parents=True)
    (root / "work" / "inbox").mkdir(parents=True)
    fm = {"slug": "alpha", "status": "doing", "last_updated": "2026-10-04",
          "next": {"what": "Write the draft", "who": "bridge", "due": "2026-10-06"}}
    (d / "STATUS.md").write_text(f"---\n{yaml.safe_dump(fm)}---\n\n# Alpha\n", encoding="utf-8")
    c = bf.Context(root, now=NOW, cfg={})
    r = bf.collect(root, {"id": "p", "sections": [{"kind": "tasks"}]}, c)
    assert r["sections"][0]["items"][0]["next"]["who"] == "bridge"


def test_a_deferred_item_coming_back_within_the_lookahead_is_shown(tmp_path):
    root = tmp_path / "b"
    (root / "work" / "inbox").mkdir(parents=True)
    box = inbox.Inbox(root / "work" / "inbox", actor="test", clock=lambda: NOW)
    soon = box.add(source="t", kind="decision", summary="Post the launch note", gate="only-you",
                   due="2026-10-06T15:00")
    box.event(soon, "defer", until="2026-10-06")
    late = box.add(source="t", kind="decision", summary="Far away", gate="only-you")
    box.event(late, "defer", until="2026-10-20")
    p = profile(view={"style": "triage", "lookahead_days": 1}, sections=[{"kind": "inbox"}])
    r = bf.collect(root, p, bf.Context(root, now=NOW, cfg={}))
    titles = [i["title"] for i in r["sections"][0]["items"]]
    assert "Post the launch note" in titles and "Far away" not in titles
    # a view with buckets keeps it out of sight all the same until its day, counted as later (round 1 of the four
    # answers); the view names it as away, so the cockpit leaves it out too
    built = bv.build(r, p)
    assert all(i["title"] != "Post the launch note" for b in built["buckets"] for i in b["items"])
    assert [a["until"] for a in built["away"]] == ["2026-10-06"]
    # Without a view asking for it the inbox section stays what it was: open items only.
    plain = bf.collect(root, {"id": "p", "sections": [{"kind": "inbox"}]}, bf.Context(root, now=NOW, cfg={}))
    assert plain["sections"][0]["items"] == []


def test_cli_render_takes_a_style_once_and_collect_json_carries_the_view(tmp_path, capsys):
    root = tmp_path / "b"
    (root / "work" / "inbox").mkdir(parents=True)
    (root / "work" / "tasks").mkdir(parents=True)
    (root / "bridge-config.yaml").write_text("{}\n", encoding="utf-8")
    path = root / "workflow" / "briefings" / "morning.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump(profile(view={"style": "triage"}, sections=[{"kind": "tasks"}])),
                    encoding="utf-8")
    assert bf.main(["--root", str(root), "render", "--style", "sources", "--no-save"]) == 0
    assert "── tasks" in capsys.readouterr().out.lower()
    assert bf.main(["--root", str(root), "collect", "--json", "--no-save"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["view"]["style"] == "triage"


def test_waiting_counts_from_blocked_since_and_shortens_the_reason_at_a_word():
    t = task_item("austria", "Austria onboarding", changed_at="2026-10-04",
                  blocked_by="test run at the customer, the team waits for the result of the second sandbox round")
    t["blocked_since"] = "2026-09-18"
    view = bv.build(result(sec("tasks", "tasks", [t])), profile(view={"style": "triage"}))
    row = view["buckets"][0]["items"][0]
    assert any("17" in w for w in row["why"])
    reason = next(w for w in row["why"] if w.startswith("test run"))
    assert reason.endswith("…") and reason[:-1].rstrip() in t["blocked_by"]
    assert t["blocked_by"].split()[len(reason[:-1].split()) - 1] == reason[:-1].split()[-1]


def test_a_task_that_runs_on_says_when_to_look_again_and_asks_only_from_that_day():
    t = task_item("austria", "Austria onboarding", changed_at="2026-09-01", blocked_by="Antwort vom Kunden")
    t["blocked_since"], t["quiet_until"] = "2026-09-18", "2099-01-05"
    # round 2 of the four answers: put off to a day it is out of sight until then, counted as later
    v = bv.build(result(sec("tasks", "tasks", [t])), profile(view={"style": "triage"}))
    assert not v["buckets"] and v["away"] == [{"key": "task:austria", "until": "2099-01-05"}]
    t["quiet_until"] = "2020-01-05"                                   # the day has come: it asks again
    row = bv.build(result(sec("tasks", "tasks", [t])), profile(view={"style": "triage"}))["buckets"][0]["items"][0]
    assert row.get("nudge") is True


def test_the_headline_shortens_a_long_title_at_a_word():
    r = result(sec("inbox", "inbox", [inbox_item("i1", "Post the launch note and the first comment right after "
                                                       "it, drafts cleaned", due="2026-10-06T15:00")]))
    h = bv.build(r, profile(view={"style": "triage"}))["headline"]
    assert "…" in h and "drafts cleaned" not in h



# ---------------------------------------------------------------- findings of the independent review

def test_rows_with_local_ids_from_different_sections_never_merge():
    r = result(sec("backups", "command", [{"id": "1", "title": "A"}, {"id": "2", "title": "B"}]),
               sec("deploys", "command", [{"id": "1", "title": "C"}, {"id": "2", "title": "D"}]))
    titles = sorted(i["title"] for b in bv.build(r, profile(view={"style": "triage"}))["buckets"] for i in b["items"])
    assert titles == ["A", "B", "C", "D"]


def test_a_tracker_row_filed_to_the_inbox_is_one_row():
    r = result(
        sec("inbox", "inbox", [inbox_item("i9", "Board: o/r#5 Fix login (blocked)", urgency="now",
                                          key="briefing:morning:board:o/r#5")]),
        sec("board", "tracker", [{"id": "o/r#5", "title": "Fix login", "state": "blocked", "category": "open"}]))
    rows = [i for b in bv.build(r, profile(view={"style": "triage"}))["buckets"] for i in b["items"]]
    assert len(rows) == 1 and rows[0]["bucket"] == "do"


def test_a_merged_row_takes_the_more_urgent_bucket():
    r = result(sec("board", "tracker", [{"id": "o/r#5", "title": "X", "state": "in_progress", "category": "open"}]),
               sec("gh", "tracker", [{"id": "o/r#5", "title": "X", "state": "review", "category": "qa"}]))
    assert buckets(bv.build(r, profile(view={"style": "triage"}))) == {"do": ["X"]}


def test_a_label_with_an_unknown_placeholder_is_refused_and_never_crashes():
    assert any("anzahl" in p for p in bv.problems({"labels": {"yours_today": "{anzahl} für dich"}}, None))
    assert any("end" in p for p in bv.problems({"labels": {"end": "Fertig :-}"}}, None))
    view = bv.build(sample(), profile(view={"style": "triage", "labels": {"yours_today": "{anzahl} für dich"}}))
    assert "for you today" in view["headline"]           # falls back to the default wording


def test_brevity_still_says_what_failed_and_what_was_muted():
    r = sample()
    r["sections"][3] = sec("gh", "tracker", [], status="error", reason="API rate limit")
    view = bv.build(r, profile(view={"style": "brevity"}, mutes=[{"section": "advise", "when": {"check": "quiet"}}]))
    out = ANSI.sub("", bv.draw(view))
    assert "API rate limit" in out and "1 muted" in out


def test_plan_shows_every_row_and_no_false_more():
    view = bv.build(sample(), profile(view={"style": "plan", "max_items": 2}))
    out = ANSI.sub("", bv.draw(view))
    assert "Keychain backup" in out and "keys untouched" not in out
    assert view["more"] == 0 and "+" not in out


def test_plan_fills_an_earlier_gap_with_a_row_that_fits():
    r = result(sec("inbox", "inbox", [inbox_item("a", "A"), inbox_item("b", "B"), inbox_item("c", "C")]),
               sec("calendar", "calendar", [{"id": "e", "title": "Meeting", "start": "2026-10-05T09:00",
                                             "end": "2026-10-05T10:00"}]))
    p = profile(view={"style": "plan", "plan": {"workday": {"start": "08:00", "end": "11:00"}, "default_minutes": 60}})
    r["sections"][0]["items"][0]["estimate_min"] = 90
    view = bv.build(r, p)
    work = {s["title"]: s["start"] for s in view["plan"]["slots"] if s["kind"] == "work"}
    assert work.get("B") == "08:00" or work.get("C") == "08:00"


def test_an_event_running_since_yesterday_makes_you_busy_now():
    r = result(sec("calendar", "calendar", [{"id": "e", "title": "Night shift", "start": "2026-10-04T22:00",
                                             "end": "2026-10-05T10:00"}]),
               sec("inbox", "inbox", [inbox_item("a", "A")]))
    view = bv.build(r, profile(view={"style": "plan", "plan": {"workday": {"start": "08:00", "end": "18:00"}}}))
    assert "Night shift" in view["headline"] and "10:00" in view["headline"]
    first = next(s for s in view["plan"]["slots"] if s["kind"] == "work")
    assert first["start"] >= "10:00"


def test_advice_without_a_row_to_carry_it_is_shown():
    r = result(sec("advise", "advise", [{"id": "advise:due:z", "title": "due 06.10: Z", "check": "due",
                                         "urgency": "today", "task": None}]))
    rows = [i["title"] for b in bv.build(r, profile(view={"style": "triage"}))["buckets"] for i in b["items"]]
    assert rows == ["due 06.10: Z"]


def test_an_advise_section_left_out_does_not_hide_the_quiet_task():
    p = profile(view={"style": "triage"})
    p["sections"][1]["bucket"] = "none"
    assert "Keychain backup" in buckets(bv.build(sample(), p))["plan"]


def test_plan_uses_the_profiles_waiting_title():
    view = bv.build(sample(), profile(view={"style": "plan", "buckets": [
        {"id": "do"}, {"id": "plan"}, {"id": "delegate"}, {"id": "waiting", "title": "Wartet"}, {"id": "drop"}]}))
    out = ANSI.sub("", bv.draw(view))
    assert "Wartet:" in out and "Waiting on others" not in out


def test_build_survives_values_validation_would_refuse():
    view = bv.build(sample(), profile(view={"style": "triage", "lookahead_days": "2", "width": -5,
                                            "buckets": [{"id": "waiting", "nudge_after_days": "7"}]}))
    assert bv.draw(view)


def test_events_sort_by_time_not_by_spelling():
    r = result(sec("calendar", "calendar", [{"id": "x", "title": "Late", "start": "2026-10-05 14:00"},
                                            {"id": "y", "title": "Early", "start": "2026-10-05T09:00"}]))
    assert "09:00" in bv.build(r, profile(view={"style": "triage"}))["headline"]


def test_validation_matches_the_schema_on_nulls_order_and_notes(tmp_path):
    data = profile(view=None)
    data["view"] = None
    assert any("view" in p for p in bf.profile_problems(data, "morning"))
    assert any("workday" in p for p in bv.problems({"plan": {"workday": {"start": "18:00", "end": "08:00"}}}, None))
    assert any("note" in p for p in bv.problems(None, [{"section": "advise", "when": {"check": "x"}, "note": 3}]))


def test_a_view_reads_every_row_of_a_section_and_max_items_cuts_the_print():
    # round 1 of the four answers: a section's `max:` cut what the printed briefing sorted, the cockpit read every
    # row, so the two disagreed on buckets, totals and numbers. A view sorts every row; max_items cuts the print
    rows = [{"id": f"o/r#{n}", "title": f"T{n}", "state": "new", "category": "open"} for n in range(10)]
    s = sec("gh", "tracker", rows[:3], all_rows=None)
    s["all"] = rows
    view = bv.build(result(s), profile(view={"style": "triage", "max_items": 4}))
    assert sum(len(b["items"]) for b in view["buckets"]) == 4 and view["more"] == 6
    assert sum(b["total"] for b in view["buckets"]) == 10


def test_page_rest_and_page_skip_pass_the_json_schema():
    """view.page_skip (sections kept off every page) is a key briefing_view accepts, so the schema takes it too"""
    import pytest
    jsonschema = pytest.importorskip("jsonschema")
    schema = yaml.safe_load((ROOT / "workflow" / "briefings" / "_schema.yaml").read_text(encoding="utf-8"))
    data = profile(view={"style": "triage", "page_rest": "show", "page_skip": ["res-workers", "faelligkeiten"]})
    jsonschema.validate(data, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(profile(view={"style": "triage", "page_skip": "faelligkeiten"}), schema)


def test_a_full_view_profile_passes_the_json_schema_too():
    import pytest
    jsonschema = pytest.importorskip("jsonschema")
    schema = yaml.safe_load((ROOT / "workflow" / "briefings" / "_schema.yaml").read_text(encoding="utf-8"))
    data = profile(view={"style": "triage", "headline": True, "since_last": True, "lookahead_days": 1,
                         "max_items": 12, "answer_keys": True, "hygiene": "bottom", "color": "auto", "width": 100,
                         "labels": {"end": "Das war's für heute.", "yours_today": "{n} für dich heute"},
                         "buckets": [{"id": "do", "title": "Tun", "options": ["ja"]},
                                     {"id": "waiting", "nudge_after_days": 7}],
                         "plan": {"workday": {"start": "08:00", "end": "17:00"}, "default_minutes": 30}},
                   mutes=[{"section": "advise", "when": {"check": "quiet"}, "note": "never"}])
    data["sections"][1]["bucket"] = "none"
    jsonschema.validate(data, schema)
    assert bf.profile_problems(data, "morning") == []
    bad = dict(data, view={"labels": {"nonsense": "x"}})
    try:
        jsonschema.validate(bad, schema)
        raise AssertionError("schema accepted an unknown label")
    except jsonschema.ValidationError:
        pass
    assert bf.profile_problems(bad, "morning")



# ---------------------------------------------------------------- visual aids

def test_the_day_line_shows_the_workday_with_busy_time_and_now():
    view = bv.build(sample(), profile(view={"style": "triage", "plan": {"workday": {"start": "08:00",
                                                                                    "end": "18:00"}}}))
    line = view["dayline"]
    assert line.startswith("08:00 ") and line.endswith(" 18:00")
    bar = line[6:-6]
    assert "█" in bar and "·" in bar
    # 16:30 of 08:00-18:00 is 85 % of the bar: the training starts there.
    assert abs(bar.index("█") / len(bar) - 0.85) < 0.05
    out = ANSI.sub("", bv.draw(view))
    assert line in out


def test_the_day_line_marks_now_inside_the_day_and_can_be_turned_off():
    r = sample()
    r["collected_at"] = "2026-10-05T13:00"
    view = bv.build(r, profile(view={"style": "triage"}))
    bar = view["dayline"][6:-6]
    assert abs(bar.index("▲") / len(bar) - 0.5) < 0.05
    off = bv.build(sample(), profile(view={"style": "triage", "dayline": False}))
    assert off["dayline"] is None
    assert bv.problems({"dayline": "yes"}, None)


def test_bucket_headers_say_how_many_rows_they_hold():
    view = bv.build(sample(), profile(view={"style": "triage", "max_items": 2}))
    out = ANSI.sub("", bv.draw(view))
    plan = next(b for b in view["buckets"] if b["id"] == "plan") if any(
        b["id"] == "plan" for b in view["buckets"]) else None
    do = view["buckets"][0]
    assert f"── {do['title']} · {do['total']} ──" in out
    assert plan is None or plan["total"] >= len(plan["items"])


def test_issue_ids_become_clickable_links_only_with_colour():
    r = result(sec("gh", "tracker", [{"id": "acme/infra#17", "title": "Time tracking", "state": "review",
                                      "category": "qa", "url": "https://github.com/acme/infra/issues/17"}]))
    view = bv.build(r, profile(view={"style": "triage"}))
    linked = bv.draw(view, color=True)
    assert "\x1b]8;;https://github.com/acme/infra/issues/17\x1b\\acme/infra#17\x1b]8;;\x1b\\" in linked
    assert "\x1b]8" not in bv.draw(view, color=False)


def test_without_a_previous_run_nothing_is_marked_new():
    r = sample()
    r["sections"][0]["items"][0]["new"] = True
    p = profile(view={"style": "triage", "labels": {"new": "FRESH"}})
    assert "FRESH" not in bv.draw(bv.build(r, p))
    r["previous_at"] = "2026-10-05T07:18"
    assert "FRESH" in bv.draw(bv.build(r, p))


# ---------------------------------------------------------------- agenda, clashes, all clear
# A briefing that only says "free until 16:00" hides what is at 16:00, and a clash
# tomorrow evening was invisible because nothing compared the events with each other.
# A source that is green must be able to SAY so: silence reads the same as "never ran".

def _cal(*events):
    return sec("calendar", "calendar", [{"id": f"e{n}", "title": t, "start": s, "end": e}
                                        for n, (t, s, e) in enumerate(events)])


def test_agenda_lists_events_from_now_through_the_lookahead():
    r = result(_cal(("Standup", "2026-10-05T07:00", "2026-10-05T07:15"),
                    ("Review", "2026-10-05T16:00", "2026-10-05T16:45"),
                    ("Weekly", "2026-10-06T18:00", "2026-10-06T18:45"),
                    ("Far away", "2026-10-09T10:00", "2026-10-09T11:00")))
    v = bv.build(r, profile(view={"style": "triage", "lookahead_days": 1}))
    assert [a["title"] for a in v["agenda"]] == ["Review", "Weekly"]
    assert v["agenda"][0]["when"] == "today 16:00-16:45"
    assert v["agenda"][1]["when"] == "tomorrow 18:00-18:45"
    text = bv.draw(v)
    assert "── Calendar ──" in text and "today 16:00-16:45  Review" in text


def test_running_event_stays_in_the_agenda():
    r = result(_cal(("Call", "2026-10-05T07:30", "2026-10-05T08:30")))
    v = bv.build(r, profile(view={"style": "triage"}))
    assert [a["title"] for a in v["agenda"]] == ["Call"]


def test_overlapping_events_become_a_do_row_and_are_marked_in_the_agenda():
    r = result(_cal(("Weekly", "2026-10-06T18:00", "2026-10-06T18:45"),
                    ("School play", "2026-10-06T18:05", "2026-10-06T19:05")))
    v = bv.build(r, profile(view={"style": "triage", "lookahead_days": 1}))
    marks = {a["title"]: a.get("clash") for a in v["agenda"]}
    assert marks == {"Weekly": "School play", "School play": "Weekly"}
    do = next(b for b in v["buckets"] if b["id"] == "do")
    assert any("Weekly" in i["title"] and "School play" in i["title"] for i in do["items"])
    assert "overlaps School play" in bv.draw(v)


def test_back_to_back_events_do_not_clash():
    r = result(_cal(("A", "2026-10-05T10:00", "2026-10-05T11:00"),
                    ("B", "2026-10-05T11:00", "2026-10-05T12:00")))
    v = bv.build(r, profile(view={"style": "triage"}))
    assert not any(a.get("clash") for a in v["agenda"])


def test_agenda_can_be_switched_off_and_relabelled():
    r = result(_cal(("Review", "2026-10-05T16:00", "2026-10-05T16:45")))
    off = bv.build(r, profile(view={"style": "triage", "agenda": False}))
    assert off["agenda"] == [] and "Calendar" not in bv.draw(off)
    de = bv.build(r, profile(view={"style": "triage", "labels": {"agenda_title": "Termine"}}))
    assert "── Termine ──" in bv.draw(de)


def test_report_ok_section_says_all_clear_when_empty():
    sections = [{"kind": "inbox"}, {"kind": "command", "id": "systems", "title": "Systems", "argv": ["x"],
                                    "report_ok": True}]
    r = result(sec("inbox", "inbox", []), sec("systems", "command", [], title="Systems"))
    v = bv.build(r, profile(view={"style": "triage"}, sections=sections))
    assert v["clear"] == ["Systems: all clear"]
    assert "Systems: all clear" in bv.draw(v)


def test_report_ok_section_with_findings_is_not_all_clear():
    sections = [{"kind": "command", "id": "systems", "title": "Systems", "argv": ["x"], "report_ok": True}]
    item = {"id": "disk", "title": "Disk 99% full", "state": "in_progress", "raw_state": "warn"}
    r = result(sec("systems", "command", [item], title="Systems"))
    v = bv.build(r, profile(view={"style": "triage"}, sections=sections))
    assert v["clear"] == []
    assert any(i["title"] == "Disk 99% full" for b in v["buckets"] for i in b["items"])


def test_report_ok_never_claims_clear_for_a_failed_or_skipped_section():
    sections = [{"kind": "command", "id": "systems", "title": "Systems", "argv": ["x"], "report_ok": True}]
    for status in ("error", "skipped"):
        r = result(sec("systems", "command", [], status=status, title="Systems", reason="boom"))
        assert bv.build(r, profile(view={"style": "triage"}, sections=sections))["clear"] == []


def test_a_calendar_that_cannot_run_shows_in_the_status_rows():
    # 18.10.: a calendar without icalBuddy was skipped and the view left calendars out of the status rows, so the
    # appointments were simply missing with no word why
    r = result(sec("calendar", "calendar", [], status="skipped", title="Appointments",
                   reason="no calendar tool on this machine (icalBuddy not installed)"))
    rows = bv.build(r, profile())["status"]
    assert rows == [{"title": "Appointments", "status": "skipped",
                     "reason": "no calendar tool on this machine (icalBuddy not installed)", "health": False}]


def test_a_calendar_left_out_of_a_quick_pass_stays_quiet():
    r = result(sec("calendar", "calendar", [], status="skipped", title="Appointments", reason="left out", left_out=True))
    assert bv.build(r, profile())["status"] == []
    # a tracker left out says so, so the page can say it comes with the full pass
    r = result(sec("mine", "tracker", [], status="skipped", title="Mine", reason="left out", left_out=True))
    assert bv.build(r, profile())["status"][0]["left_out"] is True


def test_profile_accepts_report_ok_and_agenda():
    p = profile(view={"style": "triage", "agenda": True},
                sections=[{"kind": "command", "id": "s", "argv": ["x"], "report_ok": True}])
    assert bf.profile_problems(p, "morning") == []
    bad = profile(view={"agenda": "yes"}, sections=[{"kind": "command", "id": "s", "argv": ["x"], "report_ok": 1}])
    msgs = bf.profile_problems(bad, "morning")
    assert any("report_ok" in m for m in msgs) and any("agenda" in m for m in msgs)



def test_plan_style_makes_no_clash_work_slot():
    r = result(_cal(("A", "2026-10-05T10:00", "2026-10-05T11:00"), ("B", "2026-10-05T10:30", "2026-10-05T11:30")))
    v = bv.build(r, profile(view={"style": "plan"}))
    assert not any("overlap" in s["title"] for s in v["plan"]["slots"] if s["kind"] == "work")


def test_the_same_event_from_two_calendars_is_no_clash():
    r = result(_cal(("A", "2026-10-05T10:00", "2026-10-05T11:00"), ("A", "2026-10-05T10:00", "2026-10-05T11:00")))
    v = bv.build(r, profile(view={"style": "triage"}))
    assert len(v["agenda"]) == 1 and not v["agenda"][0].get("clash")


def test_three_overlapping_events_are_one_row_naming_all():
    r = result(_cal(("A", "2026-10-05T10:00", "2026-10-05T11:00"), ("B", "2026-10-05T10:30", "2026-10-05T11:30"),
                    ("C", "2026-10-05T10:45", "2026-10-05T12:00")))
    v = bv.build(r, profile(view={"style": "triage"}))
    do = next(b for b in v["buckets"] if b["id"] == "do")["items"]
    clash = [i for i in do if "overlap" in i["title"]]
    assert len(clash) == 1 and all(t in clash[0]["title"] for t in "ABC")
    assert {a["title"]: a["clash"] for a in v["agenda"]}["C"] == "A, B"


def test_an_event_past_midnight_names_its_end_day():
    r = result(_cal(("Night", "2026-10-05T23:30", "2026-10-06T00:30")))
    v = bv.build(r, profile(view={"style": "triage"}))
    assert v["agenda"][0]["when"] == "today 23:30-tomorrow 00:30"


def test_a_filed_row_shows_the_sources_current_title_not_the_filed_one():
    # The inbox keeps the summary from the day it was filed; the source says it better today.
    sections = [{"kind": "inbox"}, {"kind": "command", "id": "systems", "argv": ["x"]}]
    filed = inbox_item("i1", "Disk over 90%", key="briefing:morning:systems:disk")
    fresh = {"id": "disk", "title": "Disk over 90% (measured 99)", "state": "in_progress"}
    r = result(sec("inbox", "inbox", [filed]), sec("systems", "command", [fresh]))
    v = bv.build(r, profile(view={"style": "triage"}, sections=sections))
    titles = [i["title"] for b in v["buckets"] for i in b["items"]]
    assert titles == ["Disk over 90% (measured 99)"]


# ---------------------------------------------------------------- overview: file
# An agent copies the view into the chat by hand, and a long overview block is where a
# copy went wrong (a line invented, five dropped). `overview: file` keeps Boards and
# Activity out of the printed text; the engine writes them to a file and names it.

def _with_overview(view):
    sections = [{"kind": "commits", "id": "commits"}]
    rows = [{"id": "repo-a", "branch": "main", "spark": "▁▃█", "total": 4, "counts": [1, 1, 2]}]
    r = result(sec("commits", "commits", rows))
    return bv.build(r, profile(view=view, sections=sections))


def test_overview_inline_by_default():
    text = bv.draw(_with_overview({"style": "triage"}))
    assert "repo-a" in text


def test_overview_file_leaves_it_out_of_the_text_and_draws_it_separately():
    v = _with_overview({"style": "triage", "overview": "file"})
    text = bv.draw(v)
    assert "repo-a" not in text
    assert "repo-a" in bv.draw_overview(v)


def test_overview_value_is_validated():
    assert any("overview" in m for m in bv.problems({"overview": "elsewhere"}, None))


# ---------------------------------------------------------------- style: report
# A person asked for the briefing to read like a report: levels, tables, and what to
# act on at the bottom, instead of a wall of text. Markdown, since chats render it.

def _report(view=None, sections=None, *secs):
    v = {"style": "report", **(view or {})}
    return bv.build(result(*secs), profile(view=v, sections=sections))


def _rsec(sid, title, items, **kw):
    return sec(sid, "command", items, title=title, **kw)


def _ritem(n, title, state="ready", **kw):
    return {"id": f"x{n}", "title": title, "state": state, **kw}


HEALTH = [{"kind": "inbox"},
          {"kind": "command", "id": "systems", "title": "Systems", "argv": ["x"], "report_ok": True},
          {"kind": "command", "id": "pipeline", "title": "Pipeline", "argv": ["x"], "report_ok": True},
          {"kind": "command", "id": "upstream", "title": "Upstream", "argv": ["x"], "report_ok": True},
          {"kind": "command", "id": "work", "title": "Work", "argv": ["x"]}, {"kind": "calendar"}]


def test_report_states_the_situation_in_one_line_by_exception():
    # A whole table to say "8 open" was the complaint: only what deviates is named.
    text = bv.draw(_report(None, HEALTH,
                           sec("inbox", "inbox", [inbox_item("i1", "Answer the client")]),
                           _rsec("systems", "Systems", [_ritem(1, "Disk 99% full", "in_progress")]),
                           _rsec("pipeline", "Pipeline", [], status="error", reason="timeout"),
                           _rsec("upstream", "Upstream", []),
                           _rsec("work", "Work", [_ritem(2, "Write the spec")])))
    lage = next(l for l in text.splitlines() if l.startswith("**Status:**"))
    assert "✗ Pipeline (timeout)" in lage and "⚠ Systems (1 → 2)" in lage and "✓ Upstream" in lage   # 2: its row
    assert "Work" not in lage and "Inbox" not in lage        # inputs, not health: their rows speak
    assert "| Area |" not in text


def test_report_leads_with_the_first_three_in_bold_then_lists():
    items = [inbox_item(f"i{n}", f"Thing {n}", urgency="now" if n < 3 else "today") for n in range(1, 6)]
    text = bv.draw(_report(None, [{"kind": "inbox"}], sec("inbox", "inbox", items)))
    first = text.index("### First")
    assert text.index("1. **Thing", first) < text.index("3. **Thing", first)
    assert "4. Thing" in text and "**Thing 4" not in text


def test_report_caps_each_bucket_and_counts_the_rest():
    items = [_ritem(n, f"Plan item {n}") for n in range(8)]
    text = bv.draw(_report({"report": {"top": 1, "per_bucket": 5}}, [{"kind": "command", "id": "w", "argv": ["x"]}],
                           _rsec("w", "Work", items)))
    assert sum(1 for l in text.splitlines() if "Plan item" in l) == 6     # one first, five in the bucket
    assert "+2 more" in text


def test_report_calendar_is_a_table_only_when_there_is_more_than_one_event():
    one = bv.draw(_report(None, [{"kind": "calendar"}], _cal(("Review", "2026-10-05T16:00", "2026-10-05T16:45"))))
    assert "**Calendar:** today 16:00-16:45 Review" in one and "| When |" not in one
    two = bv.draw(_report(None, [{"kind": "calendar"}], _cal(("A | x", "2026-10-05T16:00", "2026-10-05T16:45"),
                                                            ("B", "2026-10-06T09:00", "2026-10-06T10:00"))))
    assert "| When | What | Note |" in two and "A \\| x" in two


def test_report_draws_boards_and_activity_as_tables_unless_in_a_file():
    sections = [{"kind": "commits", "id": "commits"}]
    rows = [{"id": "repo-a", "branch": "main", "spark": "▁▃█", "total": 4, "counts": [1, 1, 2]}]
    inline = bv.draw(_report(None, sections, sec("commits", "commits", rows)))
    assert "| repo-a | main | ▁▃█ | 4 |" in inline
    filed = bv.draw(_report({"overview": "file"}, sections, sec("commits", "commits", rows)))
    assert "repo-a" not in filed


def test_report_is_a_valid_style_and_its_labels_relabel():
    assert bf.profile_problems(profile(view={"style": "report", "report": {"top": 3, "per_bucket": 5}}),
                               "morning") == []
    assert any("report" in m for m in bf.profile_problems(profile(view={"report": {"top": 0}}), "morning"))
    v = _report({"labels": {"lage": "Lage", "first_title": "Zuerst"}}, HEALTH,
                _rsec("systems", "Systems", [_ritem(1, "Disk", "in_progress")]))
    text = bv.draw(v)
    assert "**Lage:**" in text and "### Zuerst" in text


def test_report_why_has_no_internal_ids_and_links_issue_refs():
    sections = [{"kind": "command", "id": "up", "argv": ["x"]},
                {"kind": "tracker", "id": "gh", "provider": "github"}]
    up = {"id": "upstream:acme", "title": "Overlay acme: sync due", "state": "ready", "raw_state": "drift"}
    pr = {"id": "acme/app#7", "title": "Fix it", "state": "ready", "raw_state": "your PR, open 8 days",
          "url": "https://github.com/acme/app/pull/7"}
    text = bv.draw(_report(None, sections, sec("up", "command", [up]), sec("gh", "tracker", [pr])))
    assert "upstream:acme" not in text
    assert "**Overlay acme: sync due**" in text and "drift" not in text    # a one-word category is no fact
    assert "**Fix it**  \n   [acme/app#7](https://github.com/acme/app/pull/7) · your PR, open 8 days" in text


def test_report_bucket_shows_a_mix_of_sources_not_the_first_one_only():
    sections = [{"kind": "command", "id": "a", "argv": ["x"]}, {"kind": "command", "id": "b", "argv": ["x"]}]
    a = [_ritem(n, f"A{n}") for n in range(6)]
    b = [_ritem(n, f"B{n}") for n in range(2)]
    text = bv.draw(_report({"report": {"top": 1, "per_bucket": 4}}, sections, _rsec("a", "A", a), _rsec("b", "B", b)))
    bucket = text[text.index("### Plan"):]
    assert "B0" in bucket and "B1" in bucket


def test_report_shortens_a_very_long_title():
    long = "word " * 60
    text = bv.draw(_report(None, [{"kind": "command", "id": "a", "argv": ["x"]}], _rsec("a", "A", [_ritem(1, long)])))
    line = next(l for l in text.splitlines() if l.startswith("1. "))
    assert len(line) < 160 and "…" in line


def test_report_calendar_marks_a_clash_without_repeating_the_do_row():
    text = bv.draw(_report(None, [{"kind": "calendar"}],
                           _cal(("Weekly", "2026-10-06T18:00", "2026-10-06T18:45"),
                                ("School play", "2026-10-06T18:05", "2026-10-06T19:05"))))
    table = [l for l in text.splitlines() if l.startswith("| tomorrow")]
    assert all(l.endswith("| ⚠ |") for l in table)
    assert sum(1 for l in text.splitlines() if "overlap" in l) == 1     # the do row says it, once


# ---------------------------------------------------------------- info events
# An event from an info calendar (a family calendar) is what someone else does:
# the reader may or may not be affected. An overlap with it stays visible in the
# agenda, marked as parallel, and never becomes a do row.

def _cal_info(*events):
    return sec("calendar", "calendar", [{"id": f"e{n}", "title": t, "start": s, "end": e, "info": info}
                                        for n, (t, s, e, info) in enumerate(events)])


def test_overlap_with_an_info_event_is_a_hint_not_a_do_row():
    r = result(_cal_info(("Weekly", "2026-10-06T18:00", "2026-10-06T18:45", False),
                         ("School play", "2026-10-06T18:05", "2026-10-06T19:05", True)))
    v = bv.build(r, profile(view={"style": "triage", "lookahead_days": 1}))
    agenda = {a["title"]: a for a in v["agenda"]}
    assert not any(a.get("clash") for a in v["agenda"])
    assert agenda["Weekly"]["parallel"] == "School play" and agenda["School play"]["parallel"] == "Weekly"
    assert agenda["School play"]["info"] is True and not agenda["Weekly"].get("info")
    do = next((b for b in v["buckets"] if b["id"] == "do"), {"items": []})["items"]
    assert not any("overlap" in i["title"] for i in do)
    text = bv.draw(v)
    assert "alongside School play" in text and "School play [info]" in text
    assert "overlaps" not in text


def test_two_real_events_still_clash_and_the_info_one_is_named_apart():
    r = result(_cal_info(("A", "2026-10-05T10:00", "2026-10-05T11:00", False),
                         ("B", "2026-10-05T10:30", "2026-10-05T11:30", False),
                         ("Kid pickup", "2026-10-05T10:45", "2026-10-05T11:15", True)))
    v = bv.build(r, profile(view={"style": "triage"}))
    do = next(b for b in v["buckets"] if b["id"] == "do")["items"]
    clash = [i for i in do if "overlap" in i["title"]]
    assert len(clash) == 1 and "A" in clash[0]["title"] and "Kid pickup" not in clash[0]["title"]
    agenda = {a["title"]: a for a in v["agenda"]}
    assert agenda["A"]["clash"] == "B" and agenda["A"]["parallel"] == "Kid pickup"
    assert not agenda["Kid pickup"].get("clash") and agenda["Kid pickup"]["parallel"] == "A, B"


def test_info_events_do_not_make_the_reader_busy():
    r = result(_cal_info(("School play", "2026-10-05T07:30", "2026-10-05T09:00", True),
                         ("Review", "2026-10-05T16:00", "2026-10-05T16:45", False)))
    v = bv.build(r, profile(view={"style": "triage"}))
    assert "School play" not in v["headline"] and "free until 16:00" in v["headline"]
    assert [a["title"] for a in v["agenda"]] == ["School play", "Review"]


def test_info_event_from_two_calendars_counts_as_real_if_one_copy_is_real():
    r = result(_cal_info(("A", "2026-10-05T10:00", "2026-10-05T11:00", True),
                         ("A", "2026-10-05T10:00", "2026-10-05T11:00", False),
                         ("B", "2026-10-05T10:30", "2026-10-05T11:30", False)))
    v = bv.build(r, profile(view={"style": "triage"}))
    assert len(v["agenda"]) == 2 and not v["agenda"][0].get("info")
    assert v["agenda"][0]["clash"] == "B"


def test_an_overlap_with_a_calendar_that_is_not_an_own_one_raises_no_clash_row(tmp_path):
    # through the engine: the family calendar is not in own_calendars, so its event is info, so no do row
    root = tmp_path / "b"
    (root / "work" / "inbox").mkdir(parents=True)
    out = ("Work:@@calendar@@\n2026-10-06 at 18:00 - 18:45\tWeekly\n"
           "Family:@@calendar@@\n2026-10-06 at 18:05 - 19:05\tSchool play\n")
    cal = {"kind": "calendar", "provider": "icalbuddy", "days": 2}
    p = profile(view={"style": "triage", "lookahead_days": 1}, sections=[{**cal, "own_calendars": ["Work"]}])
    r = bf.collect(root, p, bf.Context(root, now=NOW, cfg={}, run=lambda argv, timeout=30, cwd=None: out))
    v = bv.build(r, p)
    do = next((b for b in v["buckets"] if b["id"] == "do"), {"items": []})["items"]
    assert not any("overlap" in i["title"] for i in do) and not any(a.get("clash") for a in v["agenda"])
    agenda = {a["title"]: a for a in v["agenda"]}
    assert agenda["School play"]["info"] is True and not agenda["Weekly"].get("info")
    assert agenda["Weekly"]["parallel"] == "School play"
    # without the allow list the same two events are two own meetings: one clash row
    plain = profile(view={"style": "triage", "lookahead_days": 1}, sections=[cal])
    r = bf.collect(root, plain, bf.Context(root, now=NOW, cfg={}, run=lambda argv, timeout=30, cwd=None: out))
    do = next(b for b in bv.build(r, plain)["buckets"] if b["id"] == "do")["items"]
    assert sum(1 for i in do if "overlap" in i["title"]) == 1


def test_report_table_marks_the_parallel_info_event():
    r = result(_cal_info(("Weekly", "2026-10-06T18:00", "2026-10-06T18:45", False),
                         ("School play", "2026-10-06T18:05", "2026-10-06T19:05", True)))
    text = bv.draw(bv.build(r, profile(view={"style": "report", "lookahead_days": 1})))
    assert "alongside School play" in text and "School play [info]" in text and "⚠" not in text


def test_parallel_and_info_labels_can_be_relabelled():
    p = profile(view={"style": "triage", "lookahead_days": 1,
                      "labels": {"parallel": "parallel zu {title}", "info_tag": "Info"}})
    assert bv.problems(p["view"], None) == []
    r = result(_cal_info(("Weekly", "2026-10-06T18:00", "2026-10-06T18:45", False),
                         ("School play", "2026-10-06T18:05", "2026-10-06T19:05", True)))
    text = bv.draw(bv.build(r, p))
    assert "parallel zu School play" in text and "School play [Info]" in text


def test_an_inbox_row_carries_its_id_and_gate_so_a_ui_can_act_on_it():
    r = result(sec("inbox", "inbox", [inbox_item("i7", "Renew the secret", urgency="today", gate="only-you")]))
    rows = [i for b in bv.build(r, profile(view={"style": "triage"}))["buckets"] for i in b["items"]]
    assert rows[0]["inbox_id"] == "i7" and rows[0]["gate"] == "only-you"


def test_an_inbox_row_says_whether_a_yes_runs_an_action():
    r = result(sec("inbox", "inbox", [inbox_item("i7", "Restart it", has_action=True),
                                      inbox_item("i8", "Look at this", has_action=False)]))
    rows = {i["inbox_id"]: i for b in bv.build(r, profile(view={"style": "triage"}))["buckets"] for i in b["items"]}
    assert rows["i7"]["has_action"] is True and rows["i8"]["has_action"] is False


def test_an_inbox_row_says_whether_it_already_has_its_yes():
    r = result(sec("inbox", "inbox", [inbox_item("i7", "Restart it", state="approved"),
                                      inbox_item("i8", "Look at this")]))
    rows = {i["inbox_id"]: i for b in bv.build(r, profile(view={"style": "triage"}))["buckets"] for i in b["items"]}
    assert rows["i7"]["inbox_state"] == "approved" and rows["i8"]["inbox_state"] == "open"


def test_a_tracker_row_merged_with_its_inbox_item_keeps_the_inbox_id():
    r = result(
        sec("board", "tracker", [{"id": "o/r#5", "title": "Fix login", "state": "blocked", "category": "open"}]),
        sec("inbox", "inbox", [inbox_item("i9", "Board: o/r#5 Fix login (blocked)", urgency="now",
                                          key="briefing:morning:board:o/r#5")]))
    rows = [i for b in bv.build(r, profile(view={"style": "triage"}))["buckets"] for i in b["items"]]
    assert len(rows) == 1 and rows[0]["inbox_id"] == "i9"


def test_inbox_rows_carry_urgency_and_task_rows_carry_priority():
    nxt = {"what": "Ship it", "who": "me", "due": "2026-10-06"}
    ti = task_item("alpha", nxt=nxt)
    ti["priority"] = "P1"
    r = result(sec("inbox", "inbox", [inbox_item("i7", "Renew", urgency="now")]), sec("tasks", "tasks", [ti]))
    rows = [i for b in bv.build(r, profile(view={"style": "triage"}))["buckets"] for i in b["items"]]
    by = {x["title"]: x for x in rows}
    assert by["Renew"]["urgency"] == "now"
    assert by["alpha"]["priority"] == "P1"


def test_an_inbox_row_carries_its_key_so_a_dashboard_sees_which_tab_filed_it():
    item = inbox_item("i9", "Result of the tab")
    item["key"] = "tab-alpha-result"
    r = result(sec("inbox", "inbox", [item]))
    rows = {i["inbox_id"]: i for b in bv.build(r, profile(view={"style": "triage"}))["buckets"] for i in b["items"]}
    assert rows["i9"]["inbox_key"] == "tab-alpha-result"


def test_an_inbox_row_carries_the_area_it_was_given():
    placed, plain = inbox_item("i1", "The sink drips"), inbox_item("i2", "Something else")
    placed["area"] = "Home"
    r = result(sec("inbox", "inbox", [placed, plain]))
    rows = {i["inbox_id"]: i for b in bv.build(r, profile(view={"style": "triage"}))["buckets"] for i in b["items"]}
    assert rows["i1"]["area"] == "Home" and rows["i2"]["area"] is None


def test_a_shortened_title_gives_way_to_the_full_one_of_the_same_thing():
    # one source names a thing by its short tab label ("A2A: Anfragen an den…"), another by its full title:
    # the row keeps the full one, whichever source came first
    issue = {"id": "acme/infra#17", "state": "new", "category": "open", "url": "https://github.com/acme/infra/issues/17"}
    r = result(sec("gh", "tracker", [{**issue, "title": "Time tracking…"}]),
               sec("board", "tracker", [{**issue, "title": "Time tracking requirements"}]))
    view = bv.build(r, profile(view={"style": "triage"}))
    titles = [i["title"] for b in view["buckets"] for i in b["items"] if "Time tracking" in i["title"]]
    assert titles == ["Time tracking requirements"]


def test_a_calendar_page_row_names_its_calendar_place_people_link_and_steps():
    item = {"id": "2026-10-05T18:00 Weekly", "title": "Weekly", "start": "2026-10-05T18:00", "end": "2026-10-05T18:45",
            "calendar": "Team", "location": "Room 2", "attendees": ["Ann Example", "Bob Example"],
            "url": "https://teams.microsoft.com/l/meetup-join/x", "actions": [{"id": "prepare", "label": "Prepare"}]}
    en = bv.labels_for("en")
    row = bv._page_row("calendar", item, {}, NOW, en)
    assert row["detail"] == "until 18:45 · Team"
    assert row["tags"] == {en["tag_calendar"]: "Team"}           # a filter by calendar on the dates page
    assert row["lines"] == [{"kind": "where", "text": "Room 2"}, {"kind": "people", "text": "Ann Example, Bob Example"}]
    assert row["url"] == "https://teams.microsoft.com/l/meetup-join/x"
    assert row["actions"] == [{"id": "prepare", "label": "Prepare"}] and row["row_id"] == item["id"]
    de = bv._page_row("calendar", item, {}, NOW, bv.labels_for("de"))
    assert de["tags"] == {"Kalender": "Team"}


def test_the_date_in_the_greeting_says_coming_up_not_next():
    # review C11: "next" in the greeting named the first date while the list under it led with another row;
    # one screen had two different "next". The list keeps "Next up", the date says what it is
    assert bv.LABELS["next_date"].startswith("coming up:")
    assert bv.LABELS_DE["next_date"].startswith("demnächst:")


def test_a_long_tag_value_is_cut_at_a_word_with_an_ellipsis_never_mid_word():
    tags = bv.tags_of({"Setup": "Proxmox on SSD 2 (lab), Windows on SSD 1; RTX 4090 passed through to the guest", "Short": "ok"})
    assert tags["Short"] == "ok"
    assert len(tags["Setup"]) <= 60 and tags["Setup"].endswith("…")
    assert tags["Setup"] == "Proxmox on SSD 2 (lab), Windows on SSD 1; RTX 4090 passed…"
    assert bv.tags_of({"One": "x" * 80})["One"] == "x" * 59 + "…"


# ---------------------------------------------------------------- one matter, one line

def _rows_of(view):
    return [i for b in view["buckets"] for i in b["items"]]


def test_a_tracker_row_of_a_task_with_an_inbox_line_becomes_part_of_that_line():
    # 29.10.: one task stood four times (its inbox item, the issue its STATUS.md syncs, a deadline, its next step)
    r = result(
        sec("inbox", "inbox", [inbox_item("i1", "Give feedback on the product review", urgency="today", task="review")]),
        sec("gh", "tracker", [{"id": "contoso/portal#70", "title": "Product review", "state": "new", "category": "open",
                               "url": "https://github.com/contoso/portal/issues/70", "task": "review"}]),
        sec("deadlines", "command", [{"id": "1", "title": "Review due Friday", "about_task": "review",
                                      "due": "2026-10-09"}]))
    rows = _rows_of(bv.build(r, profile(view={"style": "triage"})))
    assert [x["title"] for x in rows] == ["Give feedback on the product review"]
    assert rows[0]["sources"] == ["inbox", "gh", "deadlines"]
    assert rows[0]["url"] == "https://github.com/contoso/portal/issues/70"      # a fact the inbox line lacked
    assert "contoso/portal#70" in rows[0]["why"]


def test_a_tracker_row_of_a_task_without_an_inbox_line_stands_alone():
    r = result(
        sec("inbox", "inbox", [inbox_item("i1", "Something else", task="other")]),
        sec("gh", "tracker", [{"id": "contoso/portal#70", "title": "Product review", "state": "new", "category": "open",
                               "task": "review"}]))
    assert sorted(x["title"] for x in _rows_of(bv.build(r, profile(view={"style": "triage"})))) == \
        ["Product review", "Something else"]


def test_two_inbox_items_of_one_task_stay_two_lines():
    r = result(sec("inbox", "inbox", [inbox_item("i1", "Approve the draft", task="review"),
                                      inbox_item("i2", "Pick a date", task="review", kind="question")]))
    assert len(_rows_of(bv.build(r, profile(view={"style": "triage"})))) == 2


def test_a_task_next_step_folds_into_an_inbox_line_at_least_as_urgent_as_it():
    r = result(
        sec("inbox", "inbox", [inbox_item("i1", "Give feedback on the product review", urgency="today", task="review")]),
        sec("tasks", "tasks", [task_item("review", "Product review", nxt={"what": "Wait for the vendor", "who": "ada"})]))
    rows = _rows_of(bv.build(r, profile(view={"style": "triage"})))
    assert [x["title"] for x in rows] == ["Give feedback on the product review"]
    assert any("Wait for the vendor" in w for w in rows[0]["why"])
    assert rows[0]["sources"] == ["inbox", "tasks"]


def test_a_task_next_step_more_urgent_than_its_inbox_line_keeps_its_own_row():
    r = result(
        sec("inbox", "inbox", [inbox_item("i1", "Some day: a better name", urgency="later", task="review")]),
        sec("tasks", "tasks", [task_item("review", "Product review",
                                         nxt={"what": "Send the review", "who": "me", "due": "2026-10-05"})]))
    rows = {x["title"]: x["bucket"] for x in _rows_of(bv.build(r, profile(view={"style": "triage"})))}
    assert rows == {"Product review": "do", "Some day: a better name": "plan"}


def test_an_inbox_line_in_a_hidden_bucket_folds_nothing_into_it():
    r = result(
        sec("inbox", "inbox", [inbox_item("i1", "Some day", urgency="later", task="review")]),
        sec("gh", "tracker", [{"id": "contoso/portal#70", "title": "Product review", "state": "review", "category": "qa",
                               "task": "review"}]))
    view = bv.build(r, profile(view={"style": "triage", "buckets": [{"id": "do"}]}))
    assert [x["title"] for x in _rows_of(view)] == ["Product review"]


def test_an_ask_about_an_inbox_line_joins_that_line():
    # 29.10.: "ask about this row" filed a second item about the same thing, its title the whole prompt
    r = result(sec("inbox", "inbox", [
        inbox_item("20261029-0700-quota-ab12", "Quota raised: switch over", kind="result", task="model-switch"),
        inbox_item("20261029-0800-check-cd34", "Check: Quota raised: switch over", task="model-switch",
                   key="ask:20261029-0700-quota-ab12")]))
    rows = _rows_of(bv.build(r, profile(view={"style": "triage"})))
    assert [x["title"] for x in rows] == ["Quota raised: switch over"]
    assert rows[0]["inbox_id"] == "20261029-0700-quota-ab12"
    assert rows[0]["also_inbox"] == ["20261029-0800-check-cd34"]


def test_a_line_that_took_in_asks_says_how_many_in_its_why():
    # an ask folded into a line is no line of its own: the line says it carries it, in the person's language
    asks = [inbox_item(f"20261029-08{n}0-check-cd3{n}", f"Check {n}: Product review", task="review",
                       key="ask:20261029-0700-review-ab12") for n in (1, 2)]
    line = inbox_item("20261029-0700-review-ab12", "Product review", kind="result", task="review")
    one = _rows_of(bv.build(result(sec("inbox", "inbox", [line, asks[0]])), profile(view={"style": "triage"})))
    assert "+1 question" in one[0]["why"]
    two = _rows_of(bv.build(result(sec("inbox", "inbox", [line, *asks])), profile(view={"style": "triage"})))
    assert "+2 questions" in two[0]["why"] and "+1 question" not in two[0]["why"]
    de = _rows_of(bv.build(result(sec("inbox", "inbox", [line, asks[0]])),
                           profile(view={"style": "triage"}, _language="de")))
    assert "+1 Frage" in de[0]["why"]
    alone = _rows_of(bv.build(result(sec("inbox", "inbox", [line])), profile(view={"style": "triage"})))
    assert not any(w.startswith("+") for w in alone[0]["why"])


def test_an_ask_about_a_tracker_row_joins_that_row():
    r = result(
        sec("inbox", "inbox", [inbox_item("i7", "Check: Product review", key="ask:contoso/portal#70")]),
        sec("gh", "tracker", [{"id": "contoso/portal#70", "title": "Product review", "state": "new", "category": "open"}]))
    rows = _rows_of(bv.build(r, profile(view={"style": "triage"})))
    assert [x["title"] for x in rows] == ["Product review"] and rows[0]["inbox_id"] == "i7"


# ---------------------------------------------------------------- an item that waits for a condition

def test_an_item_waiting_for_a_condition_stands_in_waiting_and_says_so():
    r = result(sec("inbox", "inbox", [inbox_item("i1", "Quota raised: switch over", kind="result", urgency="now",
                                                 state="waiting", waits_for=True)]))
    view = bv.build(r, profile(view={"style": "triage"}))
    assert buckets(view) == {"waiting": ["Waiting for: Quota raised: switch over"]}
    de = bv.build(r, profile(view={"style": "triage"}, _language="de"))
    assert buckets(de) == {"waiting": ["Wartet auf: Quota raised: switch over"]}


# ---------------------------------------------------------------- the headline says what it counts

def test_the_headline_names_its_count_as_asks_and_counts_the_rest_of_do_apart():
    r = result(sec("inbox", "inbox", [
        inbox_item("i1", "Merge the release", kind="decision"),
        inbox_item("i3", "Disk at 91 %", kind="finding"),
        inbox_item("i4", "Build failed", kind="result")]))
    view = bv.build(r, profile(view={"style": "triage"}))
    assert view["headline"].startswith("1 ask for you today · 2 reports")
    de = bv.build(r, profile(view={"style": "triage"}, _language="de"))
    assert de["headline"].startswith("1 Frage an dich heute · 2 Meldungen")
    only = bv.build(result(sec("inbox", "inbox", [inbox_item("i1", "Merge it")])), profile(view={"style": "triage"}))
    assert only["headline"].startswith("1 ask for you today · ") and "report" not in only["headline"]
    one = bv.build(result(sec("inbox", "inbox", [inbox_item("i1", "Merge it", kind="decision"),
                                                 inbox_item("i2", "Merge that", kind="decision"),
                                                 inbox_item("i3", "Disk at 91 %", kind="finding")])),
                   profile(view={"style": "triage"}, _language="de"))
    assert one["headline"].startswith("2 Fragen an dich heute · 1 Meldung ")


def test_a_blocked_task_folds_into_its_inbox_line_with_why_it_waits():
    r = result(
        sec("inbox", "inbox", [inbox_item("i1", "Answer the vendor", urgency="today", task="review")]),
        sec("tasks", "tasks", [task_item("review", "Product review", blocked_by="vendor test run")]))
    rows = _rows_of(bv.build(r, profile(view={"style": "triage"})))
    assert [x["title"] for x in rows] == ["Answer the vendor"]
    assert "vendor test run" in rows[0]["why"] and not any(w.startswith("next:") for w in rows[0]["why"])


# ---------------------------------------------------------------- a report a person can read (07.11.2026)
# The morning report of 07.11. was read back and failed: a bucket head counted the rows
# already shown under First, dated decisions sat behind "+38 more", the status line warned
# about rows nobody could see, "new" stood on every row, steps broke off mid-clause, the
# board inventory filled Plan, and on a Saturday it proposed a working day.

def _numbered(text):
    return {int(m[1]): m[2] for m in re.finditer(r"^(\d+)\. (.*)$", text, re.M)}


def test_a_bucket_head_counts_only_the_rows_not_already_first():
    items = [inbox_item(f"i{n}", f"Thing {n}") for n in range(5)]
    text = bv.draw(_report({"report": {"top": 3, "per_bucket": 5}}, [{"kind": "inbox"}], sec("inbox", "inbox", items)))
    assert "### Do (you, today) · 2" in text


def test_a_dated_row_is_never_hidden_behind_undated_ones():
    sections = [{"kind": "inbox"}, {"kind": "tasks"}]
    # round robin between sources gave the inbox three of five lines; its fourth and fifth were the deadlines
    tasks = [task_item(f"t{n}", f"Task {n}", nxt={"what": f"step {n}"}) for n in range(6)]
    dated = [inbox_item(f"d{n}", f"Deadline {n}", urgency="later", due=f"2026-10-{20 + n}") for n in range(4)]
    text = bv.draw(_report({"report": {"top": 1, "per_bucket": 4}}, sections,
                           sec("inbox", "inbox", [inbox_item("i0", "Now", urgency="now")] + dated),
                           sec("tasks", "tasks", tasks)))
    assert all(f"Deadline {n}" in text for n in range(4))


def test_the_status_line_points_at_the_rows_it_warns_about():
    many = [_ritem(n, f"Plan item {n}") for n in range(9)]
    text = bv.draw(_report({"report": {"top": 1, "per_bucket": 2}}, HEALTH,
                           sec("inbox", "inbox", [inbox_item("i1", "Answer the client")]),
                           _rsec("work", "Work", many),
                           _rsec("upstream", "Upstream", [_ritem(99, "Overlay acme: sync due")])))
    rows = _numbered(text)
    n = next(k for k, v in rows.items() if "Overlay acme" in v)
    lage = next(l for l in text.splitlines() if l.startswith("**Status:**"))
    assert f"⚠ Upstream (1 → {n})" in lage


def test_new_is_said_once_when_most_rows_are_new():
    items = [inbox_item(f"i{n}", f"Thing {n}", new=True) for n in range(4)]
    text = bv.draw(bv.build(result(sec("inbox", "inbox", items), previous_at="2026-10-01T08:00"),
                            profile(view={"style": "report"}, sections=[{"kind": "inbox"}])))
    assert not any(l.rstrip(")").endswith("new") for l in _numbered(text).values())
    assert "since 01.10 08:00: 4 new" in text


def test_a_long_step_is_cut_at_a_clause_not_in_its_middle():
    step = "Watch the fix for a week in trial (until 13.11.), then Alice decides whether it stays or goes back"
    assert bv._short(step, 80) == "Watch the fix for a week in trial (until 13.11.)…"


def test_a_collapsed_section_is_counted_not_listed():
    sections = [{"kind": "inbox"}, {"kind": "tracker", "id": "gh", "provider": "github", "title": "GitHub"}]
    cards = [{"id": f"acme/app#{n}", "title": f"Card {n}", "state": "ready"} for n in range(7)]
    text = bv.draw(_report({"report": {"collapse": ["gh"]}}, sections,
                           sec("inbox", "inbox", [inbox_item("i1", "Answer the client")]),
                           sec("gh", "tracker", cards, title="GitHub")))
    assert "Card " not in text and "GitHub 7" in text
    assert bf.profile_problems(profile(view={"style": "report", "report": {"collapse": ["gh"]}}), "morning") == []
    assert any("collapse" in m for m in bf.profile_problems(profile(view={"report": {"collapse": "gh"}}), "morning"))


def test_an_off_day_shows_what_is_due_and_counts_the_rest():
    # NOW is a Monday; a profile that keeps Mondays free sees only the dated and the urgent.
    sections = [{"kind": "inbox"}, {"kind": "tasks"}, {"kind": "workplace"}]
    tasks = [task_item(f"t{n}", f"Task {n}", nxt={"what": f"step {n}"}) for n in range(4)]
    tabs = [{"id": "t0", "title": "t0", "state": "new"}]
    v = {"off_days": {"days": ["mon"]}}
    text = bv.draw(_report(v, sections,
                           sec("inbox", "inbox", [inbox_item("i1", "Due soon", urgency="later", due="2026-10-20")]),
                           sec("tasks", "tasks", tasks), sec("workplace", "workplace", tabs)))
    assert "Due soon" in text and "Task 1" not in text
    assert "Off today: 4 more wait for the next working day" in text
    assert "Tabs:" not in text
    assert bf.profile_problems(profile(view={"style": "report", "off_days": {"days": ["sat", "sun"]}}), "morning") == []
    assert any("off_days" in m for m in bf.profile_problems(profile(view={"off_days": {"days": ["someday"]}}), "morning"))


def test_a_finding_that_can_wait_is_the_bridges_to_look_at_first():
    later = inbox_item("i1", "Two jobs missing from the nightly report", urgency="later", kind="finding")
    today = inbox_item("i2", "Your child wrote something you should know", urgency="today", kind="finding")
    v = bv.build(result(sec("inbox", "inbox", [later, today])), profile(view={"style": "triage"}, sections=[{"kind": "inbox"}]))
    where = {r["title"]: b["id"] for b in v["buckets"] for r in b["items"]}
    assert where["Two jobs missing from the nightly report"] == "delegate"
    assert where["Your child wrote something you should know"] == "do"


def test_the_workplace_line_adds_up():
    tabs = [{"id": "a", "title": "a", "state": "new"}, {"id": "b", "title": "b", "state": "resume"},
            {"id": "c", "title": "c", "state": "open"}]
    v = bv.build(result(sec("workplace", "workplace", tabs)), profile(view={"style": "triage"}, sections=[{"kind": "workplace"}]))
    assert v["workplace"] == "Tabs: 3 proposed (1 new, 1 to resume, 1 already open). Open them?"


def test_a_report_only_you_can_act_on_stays_yours():
    # 07.11.2026: a payment to check and file (gate only-you) went to "I'll do".
    item = inbox_item("i1", "Check the incoming payment, file the receipt", urgency="later", kind="finding",
                      gate="only-you", due="2026-12-03")
    v = bv.build(result(sec("inbox", "inbox", [item])), profile(view={"style": "triage"}, sections=[{"kind": "inbox"}]))
    # round 3 of the four answers: an only-you gate is Do (you, today), a report as an ask
    assert [b["id"] for b in v["buckets"] if b["items"]] == ["do"]


def test_report_puts_a_rows_facts_on_a_line_of_their_own():
    # a title followed by a parenthesis of six facts read as one long sentence (07.11.)
    item = inbox_item("i1", "Answer the client", due="2026-10-05")
    text = bv.draw(_report(None, [{"kind": "inbox"}], sec("inbox", "inbox", [item])))
    lines = text.splitlines()
    i = next(n for n, l in enumerate(lines) if l.startswith("1. "))
    assert lines[i] == "1. **Answer the client**  "
    assert lines[i + 1].startswith("   ") and "due today" in lines[i + 1]


def test_a_row_names_one_date_not_three():
    item = inbox_item("i1", "Chase the vendor", urgency="later", due="2026-10-06", state="deferred",
                      until="2026-10-06", waiting_on="Vendor", check=True)
    v = _report(None, [{"kind": "inbox"}], sec("inbox", "inbox", [item]))
    why = next(r["why"] for b in v["buckets"] for r in b["items"])
    text = bv._why({**next(r for b in v["buckets"] for r in b["items"]), "why": why + ["look again 07.10"]},
                   v["labels"])
    assert "due tomorrow" in text and "back on" not in text and "look again" not in text


def test_a_row_in_do_does_not_say_only_you_again():
    item = inbox_item("i1", "Sign the contract", gate="only-you")
    text = bv.draw(_report({"report": {"top": 0 + 1}}, [{"kind": "inbox"}],
                           sec("inbox", "inbox", [inbox_item("i0", "First"), item])))
    row = next(l for n, l in enumerate(text.splitlines()) if "Sign the contract" in l)
    following = text.splitlines()[text.splitlines().index(row) + 1] if row.endswith("  ") else ""
    assert "only you" not in row and "only you" not in following


def test_a_one_word_category_is_no_fact_line():
    # "Warnung", "Bewerbung" stood alone under a row: a producer's category, nothing to read (07.11.)
    sections = [{"kind": "command", "id": "apps", "argv": ["x"]}]
    rows = [_ritem(1, "Chase the agency, 26 days without an answer", raw_state="application"),
            _ritem(2, "Overlay acme: sync due", raw_state="2 commits behind")]
    text = bv.draw(_report(None, sections, _rsec("apps", "Apps", rows)))
    assert "application" not in text and "2 commits behind" in text


# ---------------------------------------------------------------- style: calm (07.11.2026)
# The report still read as restless: bold, italics, brackets, dots, marks and answer letters on
# every line. `calm` is the same rows with almost no typography: a date line, Today, Next days
# (the date in front), Waiting on others in one line, what the Bridge offers, one count of the
# rest, and titles that open their task or issue.

def _calm(secs, sections, view=None, **kw):
    return bv.draw(bv.build(result(*secs, **kw), profile(view={"style": "calm", **(view or {})}, sections=sections)))


CALM_SECTIONS = [{"kind": "inbox"}, {"kind": "tasks"}, {"kind": "tracker", "id": "gh", "provider": "github"}]


def test_calm_is_a_valid_style():
    assert bf.profile_problems(profile(view={"style": "calm"}), "morning") == []


def test_calm_reads_as_a_few_plain_lines():
    text = _calm([sec("inbox", "inbox", [inbox_item("i1", "Sign the contract", gate="only-you"),
                                         inbox_item("i2", "Object to the raise", urgency="later", due="2026-10-30")]),
                  sec("tasks", "tasks", [task_item("t1", "Portal relaunch", nxt={"what": "write the brief", "who": "Bob"})])],
                 CALM_SECTIONS)
    lines = text.splitlines()
    assert lines[0] == "**Monday, 5 October**"
    assert "1 for you today, 1 waiting on others." in text
    # round 2 of the four answers: the buckets' own titles, as every style says them
    assert "**Do (you, today)**" in text and "**Plan**" in text and "**Waiting on others**" in text
    assert "1. Sign the contract" in text
    assert "2. Until 30.10: Object to the raise" in text
    for noise in ("·", "*(", "only you", "(a yes", "…)", "### "):
        assert noise not in text, noise
    assert not any(l.startswith("*") and not l.startswith("**") for l in lines)    # no italics


def test_calm_numbers_each_waiting_row_with_its_name_and_date():
    # 21.11.2026: every visible row has a number, waiting too, so "2 nudge" names it as the cockpit's card does
    deferred = inbox_item("i3", "Answer from the agency", urgency="later", state="deferred", until="2026-10-12",
                          waiting_on="Agency", check=True)
    text = _calm([sec("inbox", "inbox", [deferred]),
                  sec("tasks", "tasks", [task_item("t1", "Portal relaunch", nxt={"what": "review", "who": "Bob"})])],
                 CALM_SECTIONS)
    block = text[text.index("**Waiting on others**"):].splitlines()[1:3]
    assert block == ["1. Agency (Answer from the agency) until 12.10", "2. Bob (Portal relaunch)"]


def test_calm_titles_open_their_task_or_issue():
    card = {"id": "acme/app#7", "title": "Fix the login", "state": "review", "url": "https://github.com/acme/app/pull/7"}
    text = _calm([sec("tasks", "tasks", [task_item("t1", "Portal relaunch", nxt={"what": "Ship the portal", "due": "2026-10-05"})]),
                  sec("gh", "tracker", [card])], CALM_SECTIONS)
    assert "[Ship the portal](work/tasks/t1/STATUS.md)" in text
    assert "[Fix the login](https://github.com/acme/app/pull/7)" in text


def test_calm_counts_the_rest_once_and_says_how_to_answer():
    cards = [{"id": f"acme/app#{n}", "title": f"Card {n}", "state": "ready"} for n in range(9)]
    text = _calm([sec("inbox", "inbox", [inbox_item("i1", "Sign the contract")]), sec("gh", "tracker", cards)],
                 CALM_SECTIONS, view={"report": {"per_bucket": 3}})
    assert sum(1 for l in text.splitlines() if "Card " in l) == 3
    assert "6 more in the cockpit." in text
    assert text.rstrip().endswith("Answer with a number and a word, e.g. “1 do” or “1 later monday”.")


def test_calm_on_a_free_day_says_so():
    text = _calm([sec("inbox", "inbox", [inbox_item("i1", "Sign the contract")])], CALM_SECTIONS,
                 view={"off_days": {"days": ["mon"]}})
    assert "A free day. 1 for you today" in text


def test_calm_names_a_task_by_its_next_step():
    # "Romy: prepare the contest" said what the task is; today's line is the step: "mark sheet A"
    text = _calm([sec("tasks", "tasks", [task_item("t1", "Contest: prepare", nxt={"what": "Mark sheet A", "due": "2026-10-05"})])],
                 CALM_SECTIONS)
    assert "1. [Mark sheet A](work/tasks/t1/STATUS.md)" in text


def test_a_github_work_section_weighs_only_what_waits_on_you():
    rows = [{"tone": None, "flags": ["mine"]}, {"tone": None, "flags": ["ask_review"]}, {"tone": "warn", "flags": ["my_pr"]},
            {"tone": None, "flags": []}, {"tone": "warn"}, {"tone": "dim", "flags": ["mine"]}]
    assert sum(bv.weighs(r, "github-work") for r in rows) == 3
    assert sum(bv.weighs(r, "github") for r in rows) == 5
