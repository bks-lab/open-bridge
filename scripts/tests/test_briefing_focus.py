# SPDX-License-Identifier: MIT
"""Focus first, the rest in collections, GitHub in one block.

A morning briefing printed 38 rows; five were the reader's own actions with a date. Asked for "only the relevant
ones", the agent gave those five and the person found it much better, and asked for the rest as categories to tick
off at once. Three things follow, each tested here:

1. An inbox report about a task whose next step is someone else's waits on that person: it is no row of Do. (A
   weekly filed "Bob sends the contract on Friday, the resolution is missing" as only-you, today; the task said
   `next.who: bob`, and the person said "nothing for me to do, Bob does it".)
2. `view.collections`: rows matching a collection leave their bucket and stand as one line with a letter, a count
   and the numbers they keep. "A veraltet" answers every row of A, "A veraltet außer 14" all but one.
3. `view.github`: what is assigned to you on GitHub, counted by status (a board card's status wins over the bare
   issue), the issues on no board, your open pull requests, and one item to start with, with the reason.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


bv = sys.modules.get("briefing_view") or _load("briefing_view", ROOT / "scripts" / "lib" / "briefing_view.py")
ans = sys.modules.get("answers") or _load("answers", ROOT / "scripts" / "lib" / "answers.py")

NOW = dt.datetime(2026, 12, 18, 8, 30)          # a Friday
TODAY = NOW.date()


def day(offset: int) -> str:
    return (TODAY + dt.timedelta(days=offset)).isoformat()


def sec(sid, kind, items, status="ok", **extra):
    return {"id": sid, "kind": kind, "title": sid, "status": status, "items": items, "all": items,
            "total": len(items), **extra}


def result(*sections):
    return {"profile": "morning", "title": "Morning", "collected_at": NOW.isoformat(timespec="minutes"),
            "previous_at": "2026-12-17T08:00", "sections": list(sections)}


def profile(style="calm", sections=None, **view):
    return {"schema_version": 1, "scope": "user", "id": "morning", "for": "alice",
            "sections": sections or [{"kind": "inbox"}, {"kind": "tasks"}, {"kind": "command", "id": "apps"},
                                     {"kind": "tracker", "id": "gh", "provider": "github"},
                                     {"kind": "tracker", "id": "boards", "provider": "github-board"}],
            "view": {"style": style, "max_items": 50, **view}}


def item(iid, title, **kw):
    return {"id": iid, "title": title, "state": "open", "urgency": "today", "kind": "decision", "gate": "only-you",
            "due": None, "task": None, "changed_at": f"{day(-2)}T09:00", "from": "debrief", "new": False,
            "changed": False, **kw}


def task(slug, title, who=None, what="next step", **kw):
    nxt = {"what": what, **({"who": who} if who else {})}
    return {"id": slug, "title": title, "status": "doing", "next": nxt, "changed_at": f"{day(-3)}T09:00", **kw}


def iid(n: int) -> str:
    return f"20261217-0900-point-{n:02d}-abcd"


def rows_by_title(view) -> dict:
    return {r["title"]: b["id"] for b in view["buckets"] for r in b["items"]}


# ---------------------------------------------------------------- 1. whose step it is

def test_a_report_about_a_task_someone_else_has_waits_on_them():
    vsop = item(iid(1), "VSOP: Bob sends the contract on Friday, the resolution is missing", kind="finding",
                task="vsop", due=day(0))
    v = bv.build(result(sec("inbox", "inbox", [vsop]),
                        sec("tasks", "tasks", [task("vsop", "VSOP contract", who="bob", what="Bob sends it")])),
                 profile(style="triage"))
    got = {r["title"]: r for b in v["buckets"] for r in b["items"]}
    row = got[vsop["title"]]
    assert row["bucket"] == "waiting"
    assert row.get("who") == "bob"


def test_a_question_about_a_task_someone_else_has_stays_yours():
    # a decision only you make about their step ("approve Bob's draft") is still yours
    ask = item(iid(2), "Approve Bob's contract draft", kind="decision", task="vsop")
    v = bv.build(result(sec("inbox", "inbox", [ask]),
                        sec("tasks", "tasks", [task("vsop", "VSOP contract", who="bob")])),
                 profile(style="triage"))
    assert rows_by_title(v)[ask["title"]] == "do"


def test_a_report_about_your_own_task_stays_in_do():
    mine = item(iid(3), "The resolution is missing", kind="finding", task="own", due=day(0))
    v = bv.build(result(sec("inbox", "inbox", [mine]), sec("tasks", "tasks", [task("own", "Own task")])),
                 profile(style="triage"))
    assert rows_by_title(v)[mine["title"]] == "do"


# ---------------------------------------------------------------- 2. collections

APPS = [{"id": f"app-{n}", "title": f"Company {n}: send or withdraw, draft for {n + 6} days", "state": "open",
         "task": None} for n in range(1, 5)]


def collections_cfg():
    return [{"title": "Application drafts", "match": {"section": "apps"}, "propose": "obsolete"},
            {"title": "Waiting on others", "match": {"bucket": "waiting"}, "propose": "later"}]


def built_with_collections():
    send = item(iid(4), "Send the reply to Ann", due=day(0))
    wait = item(iid(5), "Ptak gets in touch", state="deferred", until=day(3), waiting_on="Ptak", check=True)
    sections = [sec("inbox", "inbox", [send, wait]), sec("apps", "command", APPS)]
    prof = profile(collections=collections_cfg(), sections=[{"kind": "inbox"}, {"kind": "command", "id": "apps", "bucket": "do"}])
    return bv.build(result(*sections), prof), send


def test_rows_of_a_collection_leave_their_bucket_and_keep_their_numbers():
    v, send = built_with_collections()
    printed = rows_by_title(v)
    assert send["title"] in printed
    assert not any(t.startswith("Company") for t in printed)
    coll = v["collections"]
    assert [c["letter"] for c in coll] == ["A", "B"]
    a = coll[0]
    assert a["title"] == "Application drafts" and a["n"] == 4 and a["propose"] == "obsolete"
    assert len(a["numbers"]) == 4 and all(isinstance(n, int) for n in a["numbers"])
    numbers = [r["nr"] for b in v["buckets"] for r in b["items"]]
    assert not set(numbers) & set(a["numbers"]), "a collected row keeps a number no printed row has"
    assert coll[1]["n"] == 1


def test_an_empty_collection_is_left_out():
    prof = profile(collections=[{"title": "Nothing", "match": {"section": "nowhere"}}])
    v = bv.build(result(sec("inbox", "inbox", [item(iid(6), "One point")])), prof)
    assert v["collections"] == []


def test_calm_prints_a_collection_as_one_line_with_letter_count_and_proposal():
    v, _ = built_with_collections()
    text = bv.draw_calm(v)
    assert "Company 1" not in text
    line = next(ln for ln in text.splitlines() if "Application drafts" in ln)
    assert line.lstrip("* ").startswith("A")
    assert "4" in line and "obsolete" in line.lower()


def test_the_headline_still_counts_who_waits_when_a_collection_holds_them():
    v, _ = built_with_collections()
    assert "1 waiting on others" in bv.draw_calm(v)


def test_without_collections_nothing_changes():
    send = item(iid(7), "Send the reply")
    v = bv.build(result(sec("inbox", "inbox", [send]), sec("apps", "command", APPS)),
                 profile(sections=[{"kind": "inbox"}, {"kind": "command", "id": "apps", "bucket": "do"}]))
    assert v.get("collections") == []
    assert sum(1 for t in rows_by_title(v) if t.startswith("Company")) == 4


def test_a_collection_with_an_unknown_key_or_answer_is_a_problem():
    bad = bv.problems({"style": "calm", "collections": [{"title": "X", "match": {"colour": "red"}}]}, [])
    assert any("collections" in p for p in bad)
    bad = bv.problems({"style": "calm", "collections": [{"title": "X", "match": {"bucket": "do"}, "propose": "maybe"}]}, [])
    assert any("propose" in p for p in bad)
    assert not bv.problems({"style": "calm", "collections": collections_cfg()}, [])


# ---------------------------------------------------------------- answers for a whole collection

GROUPS = {"A": [9, 10, 11, 12], "B": [20, 21]}


def answered(text):
    return {a["nr"]: a for a in ans.parse(text, TODAY, groups=GROUPS)}


def test_a_letter_answers_every_row_of_its_collection():
    got = answered("A veraltet")
    assert sorted(got) == [9, 10, 11, 12]
    assert {a["answer"] for a in got.values()} == {"obsolete"}
    assert {a.get("group") for a in got.values()} == {"A"}


def test_except_leaves_rows_of_the_collection_out():
    got = answered("A veraltet außer 10 und 12")
    assert sorted(got) == [9, 11]
    assert sorted(answered("A obsolete except 10, 12")) == [9, 11]


def test_collections_and_rows_in_one_line_and_a_row_wins_over_its_collection():
    got = answered("A veraltet, B später montag, 3 mach, 11 erledigt")
    assert got[3]["answer"] == "do"
    assert got[11]["answer"] == "done"
    assert got[9]["answer"] == "obsolete"
    assert got[20]["answer"] == "later" and got[20]["choice"] == "monday"


def test_a_letter_without_a_collection_or_without_groups_answers_nothing():
    assert ans.parse("C veraltet", TODAY, groups=GROUPS) == []
    assert ans.parse("A veraltet", TODAY) == []


def test_the_answer_letter_after_a_number_still_means_the_answer():
    got = answered("3a, 4b")
    assert got[3]["answer"] == "do" and got[4]["answer"] == "later"


# ---------------------------------------------------------------- 3. GitHub in one block

def gh(n, state, typ="issue", mine=True, by_me=False, changed=-5, **kw):
    return {"id": f"org/repo#{n}", "title": f"Issue {n}", "state": state, "type": typ, "assigned_to_me": mine,
            "by_me": by_me, "url": f"https://github.com/org/repo/issues/{n}",
            "changed_at": f"{day(changed)}T09:00:00Z", "priority": None, "category": "open", **kw}


def board(n, state, name="Infra", **kw):
    return gh(n, state, board={"name": name, "slug": name.lower(), "number": 2}, category="qa" if state == "review" else "open", **kw)


def github_view():
    issues = [gh(1, "ready"), gh(2, "ready"), gh(3, "ready"), gh(4, "ready"),
              gh(50, "in_progress", typ="pr", mine=False, by_me=True),
              gh(51, "review", typ="pr", mine=True, by_me=False, changed=-1)]
    cards = [board(1, "review", changed=-9), board(2, "in_progress"), board(3, "new", name="Ops")]
    prof = profile(github={"sections": ["gh", "boards"]})
    return bv.build(result(sec("gh", "tracker", issues), sec("boards", "tracker", cards)), prof)


def test_github_counts_what_is_assigned_to_you_by_status_and_the_board_wins():
    g = github_view()["github"]
    assert g["assigned"] == 4
    assert g["states"]["review"] == 1 and g["states"]["in_progress"] == 1 and g["states"]["new"] == 1
    assert g["unboarded"] == 1
    assert g["own_prs"] == 1
    assert g["review_requested"] == 1
    assert {b["name"]: b["n"] for b in g["boards"]} == {"Infra": 2, "Ops": 1}


def test_github_start_is_a_review_someone_asked_you_for_first():
    g = github_view()["github"]
    assert g["start"]["id"] == "org/repo#51"
    assert g["start"]["reason"] == "review_requested"


def test_github_start_without_a_review_request_is_the_oldest_card_waiting_for_your_acceptance():
    cards = [board(1, "review", changed=-9), board(2, "review", changed=-2), board(3, "in_progress")]
    v = bv.build(result(sec("gh", "tracker", []), sec("boards", "tracker", cards)), profile(github={"sections": ["gh", "boards"]}))
    assert v["github"]["start"]["id"] == "org/repo#1"
    assert v["github"]["start"]["reason"] == "review"
    assert v["github"]["start"]["days"] == 9


def test_github_block_is_drawn_in_calm():
    text = bv.draw_calm(github_view())
    assert "GitHub" in text
    assert "org/repo/issues/51" in text


def test_without_view_github_there_is_no_block():
    v = bv.build(result(sec("gh", "tracker", [gh(1, "ready")])), profile())
    assert v.get("github") is None
