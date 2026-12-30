# SPDX-License-Identifier: MIT
"""The cockpit's page "Projects", server side: delegations.py, GET /api/delegations and what the tab is told.

Hermetic: a temp Bridge, a fake runner that still enforces the real allowlist, a fake clock, invented names.
Neither GitHub nor a session of this machine is ever read.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import itertools
import json
import os
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts"))

from lib import inbox_listen as il  # noqa: E402
from lib.bridge_cockpit import access, delegations as dg  # noqa: E402
from lib.bridge_cockpit.runner import RunResult  # noqa: E402
from test_bridge_cockpit import NOW, World, ok, private_key_dir  # noqa: E402,F401  (the autouse fixture comes along)

STAMP = itertools.count()
SID = "00000000-0000-4000-8000-00000000000{}"


def part(pid, state="open", needs=(), **more):
    if state == "done":
        more = {"checked": "Kim ran it", "result": "docs/plan.md", **more}
    return {"id": pid, "what": f"Deliver {pid}", "state": state, **({"needs": list(needs)} if needs else {}), **more}


def write_task(root: Path, slug: str, parts, title="Export for app", kind="tasks", status="doing") -> Path:
    folder = root / "work" / kind / slug
    folder.mkdir(parents=True, exist_ok=True)
    head = f"---\nstatus: {status}\nparts: {json.dumps(parts)}\n---\n" if parts is not None else f"---\nstatus: {status}\n---\n"
    (folder / "STATUS.md").write_text(f"{head}\n# {title}\n", encoding="utf-8")
    return at(folder / "STATUS.md", NOW - 3_600_000 + next(STAMP))


def at(path: Path, ms: float) -> Path:
    """The file as last written then, on the test's clock"""
    os.utime(path, ns=(int(ms * 1e6), int(ms * 1e6)))
    return path


def agent(description, since=1):
    return {"id": f"a{since}", "type": "general-purpose", "description": description, "since_ms": since, "background": False}


def session(n=1, task=None, agents=(), status="busy", tab=True, count=None):
    return {"id": f"s{n}", "sid": SID.format(n), "tab_slug": task, "name": f"session {n}", "project": "app", "cwd": "/x", "here": True,
            "status": status, "since_ms": 1, "started_ms": 1, "pid": n,
            "tab": {"ref": f"surface:{n}", "ws_ref": "workspace:1", "name": f"tab {n}", "workspace": "Export", "state": "working", "is_control": False} if tab else None,
            "agents": {"running": list(agents), "running_count": len(agents) if count is None else count, "done_recent": 0}, "workflows": []}


def question(n=1, task="export", kind="decision", state="open", **more):
    return {"id": f"20261009-091{n}-merge-the-export-aaa{n}", "state": state, "kind": kind, "task": task, "summary": "Merge the export?",
            "detail": "Recommendation: yes.", "gate": "your-yes", "urgency": "today", "created": f"2026-10-09T09:1{n}", **more}


class Bridge:
    """A world whose sessions, inbox and GitHub say what the test sets."""

    def __init__(self, world: World):
        self.world, self.app, self.root = world, world.app, world.root
        self.page = world.app.delegations
        for thread in threading.enumerate():    # the world's first pass started one: it must not read into the test
            if thread.name == "bridge-cockpit-delegations":
                thread.join(30)
        self.page.start_thread = lambda run: run()
        self.page.looked_back = True            # the first look for ended sessions tells every page, a test of its own
        self.pulls: dict = {}
        self.items: list | None = []
        self.asked: list[str] = []
        self.fresh: list[bool] = []
        self.events: list = []
        real = self.app.broadcast
        self.app.broadcast = lambda name, payload: (self.events.append((name, payload)), real(name, payload))[1]
        world.runner.handlers["inbox.list"] = lambda argv: ok(self.items) if self.items is not None else RunResult(False, 1, "", "no", 1)
        world.runner.handlers["briefing.detail"] = self.detail

    def detail(self, argv):
        ref = argv[argv.index("detail") + 1]
        self.asked.append(ref)
        self.fresh.append("--fresh" in argv)
        if ref not in self.pulls:
            return RunResult(False, 1, "", json.dumps({"ok": False, "error": "no answer"}), 1)
        return ok({"ok": True, "ref": ref, "type": "pr", "state": "open", "pr": {"checks": {"state": None, "failing": [], "running": []}}, **self.pulls[ref]})

    def sessions(self, *rows):
        self.app.sessions.last = list(rows)
        self.app.store.session_links()
        for x in rows:
            if x["tab_slug"]:
                self.app.store.link_session(x["sid"], x["tab_slug"], x["name"], x["cwd"], "tab")
        self.page.on_sessions()

    def view(self):
        return self.page.view(fresh=True)

    def card(self, slug="export"):
        return next(c for c in self.view()["cards"] if c["slug"] == slug)

    def kinds(self, slug="export"):
        return [c["kind"] for c in self.card(slug)["contradictions"]]


@pytest.fixture
def b(tmp_path):
    w = World(tmp_path)
    yield Bridge(w)
    w.close()


def by_id(card):
    return {p["id"]: p for p in card["parts"]}


# ------------------------------------------------------------ which tasks are shown

def test_a_task_with_parts_is_one_card_and_nothing_else_is(b):
    assert b.view()["cards"] == [] and b.page.state() == {"on": False, "waiting": 0, "rev": 0}
    write_task(b.root, "export", [part("plan", "done"), part("page", needs=["plan"])])
    write_task(b.root, "upkeep", [part("ci", "building")], title="Upkeep", kind="streams")
    write_task(b.root, "plain", None)
    write_task(b.root, "over", [part("x")], status="done")
    cards = b.view()["cards"]
    assert {c["slug"] for c in cards} == {"export", "upkeep", "over"}
    over = next(c for c in cards if c["slug"] == "over")
    assert over["band"] != "finished" and over["status_open"] == ["x"]           # its status says done, but a part is open
    card = b.card()
    assert (card["title"], card["done"], card["total"], card["problem"]) == ("Export for app", 1, 2, None)
    assert b.page.state()["on"] is True


def test_a_list_that_does_not_hold_is_a_card_with_the_sentence_that_says_why(b):
    write_task(b.root, "export", [{"id": "plan", "what": "x", "state": "finished"}])
    card = b.card()
    assert card["parts"] == [] and "finished" in card["problem"]
    (b.root / "work" / "tasks" / "export" / "STATUS.md").write_text("---\nheadline: a: b: c\nparts:\n  - id: a\n---\n# X\n", encoding="utf-8")
    assert "frontmatter" in b.card()["problem"]


def test_a_changed_list_is_read_again(b):
    path = write_task(b.root, "export", [part("plan")])
    assert b.card()["done"] == 0
    write_task(b.root, "export", [part("plan", "done")], title="Export, second title")
    assert b.card()["done"] == 1
    path.unlink()
    assert b.view()["cards"] == []


# ------------------------------------------------------------ one line per open part

def test_each_open_part_is_one_line_with_who_works_on_it_and_what_it_waits_for(b, tmp_path, monkeypatch):
    slots = tmp_path / "slots"
    slots.mkdir()
    monkeypatch.setenv("BRIDGE_SLOTS_DIR", str(slots))
    now = dt.datetime.now().astimezone()
    later = now + dt.timedelta(minutes=10)
    (slots / "build.acme%2Fapp.json").write_text(json.dumps({"key": "acme/app", "kind": "build", "settle_until": None,
        "holder": {"by": "other", "pid": os.getpid(), "since": now.isoformat()},
        "waiting": [{"by": "export:docs:author", "since": now.isoformat(), "until": later.isoformat(), "pid": os.getpid(), "token": "t2"},
                    {"by": "export:doc:check1", "since": now.isoformat(), "until": later.isoformat(), "pid": os.getpid(), "token": "t3"}]}), encoding="utf-8")
    (slots / "merge.acme%2Fapp.json").write_text(json.dumps({"key": "acme/app", "kind": "merge", "settle_until": None, "waiting": [],
        "holder": {"by": "export:solo:coordinator", "pid": os.getpid(), "since": now.isoformat()}}), encoding="utf-8")
    write_task(b.root, "export", [part("plan", "done"), part("api", "building"), part("page", needs=["api"]), part("copy", "decision"),
                                  part("ship", "decision", checked="Kim ran it", pr="acme/app#7"), part("docs", repo="acme/app"),
                                  part("solo", "building", repo="acme/app"), part("doc", repo="acme/app"), part("old", "dropped")])
    b.items = [question(key="delegate:export:copy:tone", summary="Which tone, plain or warm?")]
    b.pulls = {"acme/app#7": {"pr": {"checks": {"ci": "running", "required_known": True}}}}
    b.sessions(session(1, "export", [agent("api: build it")]))
    b.view()
    card = b.card()
    assert (card["lines"]["done"], card["lines"]["total"]) == (1, 8)
    lines = {x["id"]: x for x in card["lines"]["open"]}
    assert list(lines) == ["api", "page", "copy", "ship", "docs", "solo", "doc"]
    assert lines["doc"]["waits"] == {"on": "slot", "slot": "build acme/app", "holds": False}             # export:doc:check1, never export:docs
    assert lines["solo"]["waits"] == {"on": "slot", "slot": "merge acme/app", "holds": True}             # it holds the slot, it waits for nothing
    assert lines["api"]["who"] == [{"kind": "agent", "name": "api: build it"}] and lines["api"]["waits"] == {"on": None}
    assert lines["solo"]["who"] == [{"kind": "session", "name": "tab 1"}]          # at work on the project, no agent named it
    assert lines["page"]["who"] == [] and lines["page"]["waits"] == {"on": "parts", "parts": [{"id": "api", "what": "Deliver api"}]}
    assert lines["copy"]["waits"] == {"on": "you", "question": "Which tone, plain or warm?"}
    assert lines["ship"]["word"] == "ci_wait" and lines["ship"]["waits"] == {"on": "ci", "ci": "running"}
    assert lines["docs"]["waits"] == {"on": "slot", "slot": "build acme/app", "holds": False}


def test_a_line_says_the_same_as_task_py_parts(b):
    import task
    write_task(b.root, "export", [part("plan", "done"), part("page", needs=["plan"]), part("copy", "decision")])
    b.items = [question(key="delegate:export:copy:tone", summary="Which tone?")]
    said = task.parts_state(b.root, "export", inbox=lambda: b.items)["lines"]
    shown = b.card()["lines"]
    assert [{k: v for k, v in x.items() if k != "who"} for x in shown["open"]] == [{k: v for k, v in x.items() if k != "who"} for x in said["open"]]
    assert (shown["done"], shown["total"]) == (said["done"], said["total"])


def test_a_done_status_with_an_open_part_stays_in_the_main_list_and_says_so(b):
    write_task(b.root, "over", [part("plan", "done"), part("page")], status="done")
    card = b.card("over")
    assert card["band"] != "finished" and card["status_open"] == ["page"]
    write_task(b.root, "over", [part("plan", "done")], status="done")
    assert b.card("over")["band"] == "finished" and b.card("over")["status_open"] == []


def test_a_line_says_what_the_bar_and_the_tile_say(b):
    write_task(b.root, "export", [part("red", "decision", pr="acme/app#1"), part("asked", "decision", pr="acme/app#2", checked="Kim ran it")])
    b.items = [question(key="delegate:export:asked:merge", summary="Merge it?")]
    b.pulls = {"acme/app#1": {"pr": {"checks": {"ci": "failing", "required_known": True}}}, "acme/app#2": {"pr": {"checks": {"ci": "running", "required_known": True}}}}
    b.view()
    card = b.card()
    shown = {p["id"]: p["shown"] for p in card["parts"]}
    lines = {x["id"]: x for x in card["lines"]["open"]}
    assert shown == {"red": "stuck", "asked": "decision"} and {i: x["word"] for i, x in lines.items()} == shown
    assert lines["red"]["waits"] == {"on": "ci", "ci": "failing"} and lines["asked"]["waits"] == {"on": "you", "question": "Merge it?"}
    assert [q["summary"] for q in b.view()["questions"]] == ["Merge it?"]


def test_a_session_whose_state_is_unknown_makes_who_not_known(b):
    write_task(b.root, "export", [part("api", "building"), part("page")])
    b.sessions(session(1, "export", status="unknown"))
    assert [x["who"] for x in b.card()["lines"]["open"]] == [None, None]
    b.sessions(session(1, "export", status="idle"))
    assert [x["who"] for x in b.card()["lines"]["open"]] == [[], []]


def test_a_malformed_slot_file_never_breaks_the_page(b, tmp_path, monkeypatch):
    monkeypatch.setenv("BRIDGE_SLOTS_DIR", str(tmp_path / "slots"))
    (tmp_path / "slots").mkdir()
    (tmp_path / "slots" / "build.acme%2Fapp.json").write_text('{"holder": {"by": 1}, "waiting": "x"}')
    write_task(b.root, "export", [part("docs", repo="acme/app")])
    assert b.card()["lines"]["open"][0]["waits"] == {"on": None}


def test_an_answered_decision_waits_no_more_for_the_person(waits):
    b = waits
    b.items = [told(b, ask(), ("approve", 1))]
    line = b.card()["lines"]["open"][0]
    assert (line["word"], line["waits"]) == ("answered", {"on": None})


# ------------------------------------------------------------ the parts and their order

def test_the_flow_follows_needs_and_draws_no_line_twice(b):
    write_task(b.root, "export", [part("plan", "done"), part("api", needs=["plan"]), part("page", needs=["plan", "api"]), part("alone")])
    card = b.card()
    parts = by_id(card)
    assert {i: p["column"] for i, p in parts.items()} == {"plan": 0, "api": 1, "page": 2, "alone": 0}
    assert card["edges"] == [["plan", "api"], ["api", "page"]]
    assert parts["plan"]["after"] == ["api", "page"] and parts["page"]["waits_for"] == ["api"] and parts["api"]["waits_for"] == []


# ------------------------------------------------------------ agents

def test_an_agent_stands_on_a_part_only_by_the_id_in_its_description(b):
    write_task(b.root, "export", [part("jobs", "building"), part("jobs-page", "checking")])
    b.sessions(session(1, "export", [agent("jobs: build the notice", 1), agent("JOBS-PAGE: look at it", 2), agent("look at jobs", 3),
                                     agent("other: x", 4), agent(None, 5), agent("jobs and more: x", 6)]))
    card = b.card()
    assert [a["description"] for a in by_id(card)["jobs"]["agents"]] == ["jobs: build the notice"]
    assert [a["description"] for a in by_id(card)["jobs-page"]["agents"]] == ["JOBS-PAGE: look at it"]
    assert [a["description"] for a in card["agents"]] == ["look at jobs", "other: x", None, "jobs and more: x"]
    assert card["running"] == 6 and card["tab"]["ref"] == "surface:1" and card["tab"]["workspace"] == "Export"


def test_more_agents_than_the_scan_lists_are_counted(b):
    write_task(b.root, "export", [part("jobs", "building")])
    b.sessions(session(1, "export", [agent("jobs: a")], count=15))
    card = b.card()
    assert (card["running"], card["more_agents"]) == (15, 14)


def test_every_agent_on_the_page_is_counted(b):
    write_task(b.root, "export", [part("jobs", "building")])
    write_task(b.root, "plain", None)
    b.sessions(session(1, "export", [agent("jobs: a")]), session(2, None, [agent("tidy up")]), session(3, None, status="idle"), session(4, "plain", [agent("x")]))
    assert b.view()["running"] == 3 and "loose" not in b.view()


# ------------------------------------------------------------ what contradicts itself

def test_a_decision_without_a_question_is_named_and_one_with_a_question_is_not(b):
    write_task(b.root, "export", [part("write", "decision"), part("page", "decision")])
    assert b.card()["contradictions"] == [{"kind": "no_question", "parts": ["write", "page"], "red": []}]
    b.items = [question(key="delegate:export:write:merge")]
    assert b.card()["contradictions"] == [{"kind": "no_question", "parts": ["page"], "red": []}]
    b.items = [question(key=None)]                   # which part it means is not known: nothing is claimed
    assert b.kinds() == []
    b.items = [question(state="closed"), question(2, kind="fyi"), question(3, task="other")]
    assert b.kinds() == ["no_question"]


def test_a_question_put_off_or_waiting_exists(b):
    write_task(b.root, "export", [part("write", "decision"), part("page", "decision"), part("ship", "decision")])
    b.items = [question(key="delegate:export:write:merge", state="deferred", deferred_until="2026-10-20"),
               question(2, key="delegate:export:page:merge", state="waiting")]
    card = b.card()
    assert card["contradictions"] == [{"kind": "no_question", "parts": ["ship"], "red": []}]
    assert [p["held"] for p in card["parts"]] == [{"state": "deferred", "until": "2026-10-20"}, {"state": "waiting", "until": None}, None]
    assert b.view()["questions"] == []
    b.items = [question(key=None, state="deferred", deferred_until="2026-10-20")]      # whichever part it means
    assert b.kinds() == []


def told(b, item, *events):
    """The item as the inbox lists it after these events, each (verb, hours ago) or (verb, hours ago, what it says)"""
    folder = b.root / "work" / "inbox" / item["id"]
    (folder / "events").mkdir(parents=True, exist_ok=True)
    (folder / "item.yaml").write_text("schema_version: 1\nkind: decision\nsummary: Merge the export?\n", encoding="utf-8")
    state = item["state"]
    for n, (verb, ago_h, *more) in enumerate(events):
        when = dt.datetime.fromtimestamp(b.world.clock.now / 1000 - ago_h * 3600, dt.timezone.utc).isoformat(timespec="seconds")
        event = {"verb": verb, "by": "web", "at": when, **(more[0] if more else {})}
        (folder / "events" / f"{n}-{verb}.yaml").write_text(json.dumps(event), encoding="utf-8")
        state = {"approve": "approved", "close": "done", "drop": "dropped", "executed": "done"}.get(verb, state)
    return {**item, "state": state}


def reads(b, *items):
    b.items = list(items)
    card = b.card()
    return card["parts"][0]["answer"], card["parts"][0]["shown"], [c["kind"] for c in card["contradictions"]]


def ask(n=1, part="write"):
    return question(n, key=f"delegate:export:{part}:q{n}")


GIVEN, NONE, SILENT = ("answered", "answered", []), (None, "decision", ["no_question"]), (None, "decision", [])


@pytest.fixture
def waits(b):
    write_task(b.root, "export", [part("write", "decision")])
    return b


def test_an_answer_the_coordinator_has_not_taken_up_is_no_contradiction(waits):
    b = waits
    assert reads(b, told(b, ask(), ("approve", 30))) == ("approved", "answered", [])
    assert b.page.state()["waiting"] == 0 and b.card()["asks"] == 0
    assert reads(b, told(b, ask(2), ("drop", 23))) == GIVEN and reads(b, told(b, ask(3), ("close", 23))) == GIVEN
    assert reads(b, told(b, ask(4), ("approve", 23), ("executed", 22, {"by": "homebox"}))) == GIVEN
    assert reads(b, told(b, ask(5), ("drop", 25))) == NONE
    assert reads(b, ask(6), told(b, ask(7), ("approve", 1))) == SILENT        # an open question goes first


def test_only_what_proves_a_person_is_an_answer(waits):
    b = waits
    for n, by in enumerate(("claude/delegate", "claude-delegate", "homebox", "check", "mute", "admission")):
        assert reads(b, told(b, ask(n), ("close", 1, {"by": by}))) == NONE, by
        assert reads(b, told(b, ask(n), ("drop", 1, {"by": by}))) == NONE, by
    assert reads(b, told(b, ask(7), ("drop", 1, {"by": "sam", "via": "signal"}))) == GIVEN
    yes = told(b, ask(8), ("approve", 1, {"by": "homebox"}))        # a yes of nobody known: nothing is said
    assert reads(b, yes) == SILENT
    assert reads(b, told(b, ask(8), ("approve", 25, {"by": "homebox"}))) == NONE
    # the coordinator took the yes up and closed it, then asks nothing
    assert reads(b, told(b, ask(9), ("approve", 2), ("close", 1, {"by": "claude/delegate"}))) == NONE


def test_only_the_newest_question_of_a_part_counts(waits):
    b = waits
    old, new = told(b, ask(1), ("drop", 1)), told(b, ask(2), ("close", 2, {"by": "claude/delegate"}))
    assert reads(b, old, new) == NONE and reads(b, new, old) == NONE
    new = told(b, ask(3), ("drop", 3))
    assert reads(b, new, told(b, ask(2), ("close", 1, {"by": "homebox"}))) == GIVEN


def test_a_question_asked_again_after_its_answer_still_waits(waits):
    b = waits
    numbers = itertools.count(4)
    again = lambda *events: (reads(b, told(b, ask(next(numbers)), *events)), b.card()["contradictions"][0].get("answer"))      # noqa: E731
    seen = ("seen", 0, {"by": "homebox"})
    want = (None, "decision", ["asked_again"])
    assert again(("drop", 30, {"text": "dropped in the cockpit: No: too early"}), seen) == (want, {"how": "drop", "text": "No: too early"})
    assert again(("drop", 1, {"text": "im Cockpit verworfen"}), seen) == (want, {"how": "drop", "text": ""})
    assert again(("approve", 1), seen) == (want, {"how": "approve", "text": ""})
    assert reads(b, told(b, ask(2), ("seen", 2), ("drop", 1))) == GIVEN       # repeated before the answer
    assert reads(b, told(b, ask(3), ("drop", 1, {"by": "homebox"}), seen)) == NONE


def test_the_inbox_itself_keeps_a_question_that_is_asked_again(waits):
    import inbox
    box = inbox.Inbox(waits.root / "work" / "inbox", actor="web")
    new = lambda: box.add(source="claude/delegate", kind="decision", summary="Merge?", task="export", key="delegate:export:write:merge")      # noqa: E731
    iid = new()
    box.event(iid, "drop", text="dropped in the cockpit: No")
    assert new() == iid
    waits.world.clock.now = dt.datetime.now().timestamp() * 1000
    assert reads(waits, box.get(iid).as_dict()) == (None, "decision", ["asked_again"])


def test_an_answer_that_names_no_part_says_nothing_for_a_day_only(waits):
    b = waits
    for n, verb in enumerate(("approve", "drop", "close")):
        assert reads(b, told(b, question(n, key=None), (verb, 23))) == SILENT, verb
        assert reads(b, told(b, question(n + 4, key=None), (verb, 25))) == NONE, verb


def test_an_inbox_that_did_not_answer_is_no_contradiction(b):
    write_task(b.root, "export", [part("write", "decision")])
    b.items = None
    assert b.kinds() == [] and b.view()["sources"]["inbox"] is False
    assert b.page.state()["waiting"] == 1            # the list alone says so


def test_github_against_the_list(b):
    write_task(b.root, "export", [part("a", "done", pr="acme/app#1"), part("b", "checking", pr="acme/app#2"), part("c", "building", pr="acme/app#3"),
                                  part("d", "done", pr="acme/app#4"), part("e", "done", pr="acme/app#5")])
    b.pulls = {"acme/app#1": {"state": "open"}, "acme/app#2": {"state": "merged"}, "acme/app#3": {"state": "closed"}, "acme/app#4": {"state": "merged"}}
    b.sessions(session(1, "export"))
    b.view()
    said = {c["kind"]: c["parts"] for c in b.card()["contradictions"]}
    assert said == {"still_open": ["a"], "merged": ["b"], "closed": ["c"]}
    assert by_id(b.card())["e"]["github"] is None and by_id(b.card())["a"]["url"] == "https://github.com/acme/app/pull/1"


def test_nobody_at_work_is_said_only_when_it_is_certain(b):
    write_task(b.root, "export", [part("a", "building"), part("b", "checking"), part("c")])
    write_task(b.root, "plain", None)
    b.page.scanned = False
    assert b.kinds() == []
    b.sessions()
    assert b.card()["contradictions"] == [{"kind": "nobody", "parts": ["a", "b"]}]
    b.sessions(session(1, "export", status="idle"), session(2, "plain"))
    assert b.kinds() == ["nobody"]
    b.sessions(session(1, None, status="idle"))
    assert b.kinds() == ["nobody"]
    for kind in ({"status": "busy"}, {"status": "shell"}, {"status": "unknown"}, {"status": "idle", "agents": [agent("x")]}):
        for task in ("export", None):                       # a session of the task, then one that belongs to none
            b.page.moved.clear()
            b.sessions(session(3 if task else 4, task, **kind))
            assert b.kinds() == [], (kind, task)


def test_a_task_with_a_session_of_its_own_asks_no_other_one(b):
    write_task(b.root, "export", [part("a", "building")])
    b.sessions(session(1, "export", status="idle"), session(2, None))
    assert b.kinds() == ["nobody"]                          # its own rests: whoever else works does not work here
    b.sessions(session(2, None))
    assert b.kinds() == []                                  # without one of its own it could be this one
    control = session(3, None)
    control["tab"]["is_control"] = True
    b.app.sessions.moved = {SID.format(3): b.world.clock.now}
    b.sessions(control)
    assert b.kinds() == ["nobody"]


def test_an_agent_that_is_silent_for_a_while_is_not_gone(b):
    path = write_task(b.root, "export", [part("a", "building")])
    b.sessions(session(1, "export", [agent("a: x")], status="idle"))
    b.sessions(session(1, "export", status="idle"))         # no agent wrote for two minutes
    assert b.kinds() == []
    b.world.clock.now += dg.QUIET_S * 1000
    assert b.kinds() == ["nobody"]
    b.app.sessions.moved = {SID.format(1): b.world.clock.now - 60_000}
    assert b.kinds() == []
    b.app.sessions.moved = {}
    at(path, b.world.clock.now - 60_000)
    assert b.kinds() == []


def test_a_part_that_waits_for_its_ci_is_not_stalled_and_one_with_red_ci_hangs(b):
    write_task(b.root, "export", [part("a", "checking", pr="acme/app#1"), part("b", "decision", pr="acme/app#2"), part("c", "checking", pr="acme/app#3")])
    b.pulls = {"acme/app#1": checks(run("test", None, "IN_PROGRESS"), rollup="PENDING"), "acme/app#2": checks(run("test", "FAILURE"), rollup="FAILURE")}
    b.sessions()
    b.view()
    card = b.card()
    assert [p["shown"] for p in card["parts"]] == ["checking", "stuck", "checking"]
    assert [p["ci"] for p in card["parts"]] == ["running", "failing", None]
    assert card["contradictions"] == [{"kind": "no_question", "parts": ["b"], "red": ["b"]}, {"kind": "nobody", "parts": ["c"]}]
    b.items = [question(key="delegate:export:b:merge")]
    assert by_id(b.card())["b"]["shown"] == "decision"       # it does wait for the person
    for rows in ([question(key=None)], [question(key="delegate:export:b:merge", state="deferred", deferred_until="2026-10-20")], None):
        b.items = rows
        b.app.inbox_cache = (0.0, None)
        assert (by_id(b.card())["b"]["shown"], by_id(b.card())["b"]["ci"]) == ("decision", "failing")


# ------------------------------------------------------------ GitHub is asked within a limit

def test_github_is_asked_for_twelve_at_most_and_the_rest_next_time(b):
    write_task(b.root, "export", [part(f"p{i}", "checking", pr=f"acme/app#{i}") for i in range(1, 21)])
    b.pulls = {f"acme/app#{i}": {} for i in range(1, 21)}
    b.view()
    assert len(b.asked) == dg.ASK_MAX == 12
    b.view()
    assert len(b.asked) == 12                         # not at once again
    b.world.clock.now += dg.ASK_GAP_S * 1000
    b.view()
    assert len(b.asked) == 20 and len(set(b.asked)) == 20
    b.world.clock.now += dg.ASK_GAP_S * 1000
    b.view()
    assert len(b.asked) == 20                         # all of them are fresh
    b.world.clock.now += dg.PULL_FRESH_S * 1000
    b.view()
    assert len(b.asked) == 32


def test_the_answer_never_waits_for_github(b):
    write_task(b.root, "export", [part("a", "checking", pr="acme/app#1")])
    later = []
    b.page.start_thread = later.append
    assert by_id(b.card())["a"]["github"] is None and b.asked == [] and b.view()["sources"]["asking"] is True
    b.pulls = {"acme/app#1": {"state": "merged"}}
    b.events.clear()
    for run in later:
        run()
    assert b.asked == ["acme/app#1"]
    assert [n for n, _ in b.events] == ["delegations"]
    assert by_id(b.card())["a"]["github"] == "merged" and b.view()["sources"]["asking"] is False


def test_a_merged_one_is_not_asked_again_and_a_silent_github_is_left_alone(b):
    write_task(b.root, "export", [part(f"p{i}", "checking", pr=f"acme/app#{i}") for i in range(1, 9)])
    b.view()
    assert len(b.asked) == dg.GIVE_UP == 3
    b.pulls = {f"acme/app#{i}": {"state": "merged"} for i in range(1, 9)}
    b.world.clock.now += dg.PULL_FRESH_S * 1000
    b.view()
    n = len(b.asked)
    b.world.clock.now += dg.PULL_FRESH_S * 5000
    b.view()
    assert len(b.asked) == n == 3 + 8


def test_done_but_open_needs_an_answer_read_after_the_list_was_written(b):
    path = write_task(b.root, "export", [part("a", "checking", pr="acme/app#1"), part("b", "checking", pr="acme/app#2")])
    b.view()
    b.pulls = {"acme/app#1": {"state": "open"}, "acme/app#2": {"state": "open"}}
    b.world.clock.now += dg.PULL_FRESH_S * 1000
    b.view()
    b.asked.clear(), b.fresh.clear()
    b.world.clock.now += dg.ASK_GAP_S * 1000 / 2
    write_task(b.root, "export", [part("a", "done", pr="acme/app#1"), part("b", "checking", pr="acme/app#2")])
    at(path, b.world.clock.now)
    assert b.kinds() == [] and by_id(b.card())["a"]["github"] is None and by_id(b.card())["b"]["github"] == "open"
    assert b.asked == []                                  # the gap holds
    b.world.clock.now += dg.ASK_GAP_S * 1000
    b.view()
    assert (b.asked, b.fresh) == (["acme/app#1"], [True])  # only this one, past the ten minutes of briefing.py
    assert b.kinds() == ["still_open"]


def test_an_answer_briefing_kept_from_before_is_asked_again_at_once(b):
    import datetime as dt
    write_task(b.root, "export", [part(f"p{i}", "done", pr=f"acme/app#{i}") for i in range(1, 9)])
    kept = dt.datetime.fromtimestamp((NOW - 7_200_000) / 1000).astimezone().isoformat(timespec="seconds")
    b.pulls = {f"acme/app#{i}": {"state": "open", "fetched_at": kept} for i in range(1, 9)}
    b.view()
    assert len(b.asked) == dg.ASK_MAX and b.fresh == [False, True] * 6
    assert b.kinds() == []                                # what it still says is from before


def test_the_end_of_a_round_is_told_without_news(b):
    write_task(b.root, "export", [part("a", "checking", pr="acme/app#1")])
    later = []
    b.page.start_thread = later.append
    b.view()
    b.events.clear()
    later[0]()                                            # GitHub did not answer
    assert [n for n, _ in b.events] == ["delegations"] and b.view()["sources"]["asking"] is False


def test_a_failing_inbox_is_left_alone_and_never_read_on_the_poll(b):
    write_task(b.root, "export", [part("a", "building")])
    b.items, later = None, []
    b.page.start_thread, b.page.look_back = later.append, lambda: None
    count = lambda: len(b.world.runner.of("inbox.list"))  # noqa: E731
    before = count()
    b.page.on_sessions()
    assert count() == before and len(later) == 1          # on a thread of its own
    later.pop()()
    assert count() == before + 1
    b.page.on_sessions()
    b.page.view()
    assert count() == before + 1 and later == []
    b.world.clock.now += dg.INBOX_GAP_S * 1000
    b.page.on_sessions()
    assert len(later) == 1


# ------------------------------------------------------------ what a yes does

def drives(b, *caps):
    b.app.driver_caps = lambda fresh=False: list(caps)


def test_what_the_yes_does_is_worked_out_for_every_question(b):
    write_task(b.root, "export", [part("write", "decision")])
    b.items = [question(key="delegate:export:write:merge")]
    drives(b, "launch")
    yes = lambda: b.view()["questions"][0]["yes"]         # noqa: E731
    assert yes() == {"do": "start"}
    drives(b)
    assert yes() == {"do": "approve", "why": "no_driver"}
    drives(b, "launch")
    b.sessions(session(1, "export", status="idle"))       # a tab of it is open
    assert yes() == {"do": "approve", "why": "works"}
    b.sessions(session(5, None))
    assert yes() == {"do": "start"}
    b.app.store.link_session(SID.format(5), "export", "s", "/x", "hand")
    assert yes() == {"do": "approve", "why": "works"}     # linked by hand
    b.app.store.session_links().clear()
    b.sessions(session(6, None))
    b.app.infer_on, b.app.sessions.seen_state = (lambda: True), (lambda: {SID.format(6): {"task": "export", "since_ms": 1}})
    b.app.open_slugs = lambda: {"export"}
    assert yes() == {"do": "approve", "why": "works"}     # seen on it, also where it may only have read there
    b.items = [question(action={"argv": ["python3", "scripts/merge.py", "--pr", "7"]})]
    assert {k: yes()[k] for k in ("do", "command")} == {"do": "run", "command": "python3 scripts/merge.py --pr 7"}
    for other in ({"kind": "question"}, {"gate": "only-you"}):
        b.items = [question(**other)]
        assert yes() is None


@pytest.fixture
def asked(b):
    """One open question whose yes is sent as the page sends it, with what the inbox and the driver were told"""
    write_task(b.root, "export", [part("write", "decision")])
    b.items = [question(key="delegate:export:write:merge")]
    iid = b.items[0]["id"]
    folder = b.root / "work" / "inbox" / iid
    (folder / "events").mkdir(parents=True)
    (folder / "item.yaml").write_text("schema_version: 1\nkind: decision\nsummary: Merge the export?\ngate: your-yes\nurgency: today\ntask: export\n", encoding="utf-8")

    def approve(argv):
        b.items = [{**i, "state": "approved"} for i in b.items]
        return ok("")
    b.world.runner.handlers["inbox.approve"] = approve
    b.starts = []
    b.app.actions.launch = lambda ctx, rows, *a, **k: b.starts.append([r["key"] for r in rows]) or "started"
    b.yes = lambda said, **more: b.world.act("do_it", keys=[f"inbox:{iid}"], yes=True, was="open", said=said, **more)
    b.no = lambda **more: b.world.act("settle", keys=[f"inbox:{iid}"], outcome="not_doing", was="open", **more)
    drives(b, "launch")
    b.view()
    return b


def test_a_yes_starts_an_agent_only_where_the_page_said_so_and_it_still_holds(asked):
    res = asked.yes("start")
    assert res["ok"] and res["yes_did"] == "start" and len(asked.starts) == 1


def test_a_second_click_starts_nothing(asked):
    asked.yes("start")
    with pytest.raises(Exception) as refused:
        asked.yes("start")
    assert refused.value.code == "point_moved"
    assert len(asked.starts) == 1 and len(asked.world.runner.of("inbox.approve")) == 1


def test_a_yes_that_only_approves_never_starts_even_when_nobody_works_any_more(asked):
    res = asked.yes("approve")
    assert res["yes_did"] == "approve" and asked.starts == [] and "next pass" not in res["note"]


def test_a_yes_that_would_start_does_not_when_somebody_works_meanwhile(asked):
    asked.sessions(session(5, None, status="idle"))
    asked.app.store.link_session(SID.format(5), "export", "s", "/x", "hand")
    assert asked.yes("start")["yes_did"] == "approve" and asked.starts == []


def test_a_command_the_page_did_not_show_is_not_approved(asked):
    asked.items = [{**asked.items[0], "action": {"argv": ["python3", "x.py"]}}]
    with pytest.raises(Exception) as refused:
        asked.yes("approve")
    assert refused.value.code == "command_moved" and asked.world.runner.of("inbox.approve") == []


def test_a_yes_to_a_command_carries_the_one_that_was_shown(asked):
    shown = lambda: asked.view()["questions"][0]["yes"]        # noqa: E731
    asked.items = [{**asked.items[0], "action": {"argv": ["python3", "x.py"]}}]
    saw = shown()["saw"]
    asked.items = [{**asked.items[0], "action": {"argv": ["python3", "y.py"]}}]
    for stale in ({"saw": saw}, {}):
        with pytest.raises(Exception) as refused:
            asked.yes("run", **stale)
        assert refused.value.code == "command_moved" and asked.world.runner.of("inbox.approve") == []
    assert shown()["command"] == "python3 y.py"
    assert asked.yes("run", saw=shown()["saw"])["yes_did"] == "run" and asked.starts == []


def test_a_start_that_fails_is_an_answer_with_its_reason_and_its_undo(asked):
    del asked.app.actions.launch                               # the real one, with a driver that cannot
    asked.world.runner.handlers["workplace.launch"] = lambda argv: RunResult(False, 1, "", "ERROR the terminal does not answer", 1)
    res = asked.yes("start")
    assert res["ok"] is False and res["yes_did"] == "failed" and res["yes_failed"] == "the terminal does not answer"
    assert [u["undo"]["verb"] for u in res["undo"]] == ["inbox_reopen"]


def test_while_the_agent_starts_the_others_know_the_answer_and_cannot_overrun_it(asked):
    seen = []

    def launch(ctx, rows, *a, **k):
        with ctx.unlocked():                                   # as the real one runs the driver
            asked.starts.append(1)
            seen.append((asked.page.state()["waiting"], [e for e in asked.events if e[0] == "delegations"][-1][1]["waiting"]))
            for more in ({"text": "No"}, {}):
                with pytest.raises(Exception) as refused:
                    asked.no(unanswered=True, **more)
                assert refused.value.code == "point_moved"
        return "started"
    asked.app.actions.launch = launch
    assert asked.yes("start")["ok"] and seen == [(0, 0)]
    assert asked.world.runner.of("inbox.drop") == []


def test_only_the_page_that_asks_for_it_is_refused_on_an_approved_item(asked):
    asked.items = [{**asked.items[0], "state": "approved"}]
    asked.world.runner.handlers["inbox.drop"] = lambda argv: ok("")
    assert asked.no()["ok"]                                    # every other caller ends an approved item as before
    asked.items = [{**asked.items[0], "state": "open"}]
    asked.view()
    asked.items = None
    with pytest.raises(Exception) as refused:
        asked.no(unanswered=True)
    assert refused.value.code == "inbox_silent"


def test_said_needs_the_yes(asked):
    with pytest.raises(Exception) as refused:
        asked.world.act("do_it", keys=[f"inbox:{asked.items[0]['id']}"], said="approve")
    assert refused.value.code == "not_applicable" and asked.starts == []


# ------------------------------------------------------------ whether the coordinator hears of an answer

def listens(b, task="export", source=dg.COORDINATOR, pid=None):
    """The files a running `inbox.py listen` keeps, as if this very process were one"""
    il._write(il.path_of(b.root, task, source, "json"), {"pid": pid or os.getpid(), "started": il.look(pid or os.getpid())[1]})


def reported(b, iid, *events):
    il._write(il.path_of(b.root, "export", dg.COORDINATOR, "told"), {"told": {iid: list(events)}})


@pytest.fixture
def delegated(asked):
    """The same question, filed by a coordinator"""
    asked.items = [{**asked.items[0], "from": dg.COORDINATOR}]
    item = asked.root / "work" / "inbox" / asked.items[0]["id"] / "item.yaml"
    item.write_text(item.read_text(encoding="utf-8") + f"from: {dg.COORDINATOR}\n", encoding="utf-8")
    return asked


def the_yes(b):
    return b.view()["questions"][0]["yes"]


def test_with_a_listener_the_yes_only_approves_and_says_that_the_coordinator_is_told(delegated):
    b = delegated
    assert the_yes(b) == {"do": "start"}
    listens(b)
    assert the_yes(b) == {"do": "approve", "why": "listens"}
    b.sessions(session(1, "export", status="idle"))                 # its session is known as well
    assert the_yes(b) == {"do": "approve", "why": "listens"}
    il.path_of(b.root, "export", dg.COORDINATOR, "json").unlink()
    assert the_yes(b) == {"do": "approve", "why": "works"}


def test_a_page_that_promised_an_agent_starts_none_beside_a_listener_that_came_since(delegated):
    delegated.view()
    listens(delegated)
    assert delegated.yes("start")["yes_did"] == "approve" and delegated.starts == []


def test_a_yes_of_any_page_starts_no_agent_beside_the_listener(delegated):
    b = delegated
    key = f"inbox:{b.items[0]['id']}"
    row = {"key": key, "title": "Merge the export?", "inbox_id": b.items[0]["id"], "task": "export", "gate": "your-yes", "has_action": False, "inbox_state": "open"}
    b.app.actions.entries = lambda keys: [{"row": dict(row), "out": {}, "tab": None}]
    listens(b)
    assert b.world.act("do_it", keys=[key], yes=True)["ok"] and b.starts == [] and len(b.world.runner.of("inbox.approve")) == 1
    row["inbox_state"] = "approved"                                 # Do it on what was approved earlier: as ever
    assert b.world.act("do_it", keys=[key], yes=True)["ok"] and b.starts == [[key]]
    row["inbox_state"] = "open"
    il.path_of(b.root, "export", dg.COORDINATOR, "json").unlink()
    assert b.world.act("do_it", keys=[key], yes=True)["ok"] and b.starts == [[key], [key]]


def test_only_the_listener_of_the_one_who_asked_counts(asked):
    listens(asked)                                                  # the question is of somebody else
    assert the_yes(asked) == {"do": "start"}
    assert asked.yes("start")["yes_did"] == "start" and len(asked.starts) == 1


def test_a_yes_with_a_command_of_its_own_stays_what_it_is(delegated):
    delegated.items = [{**delegated.items[0], "action": {"argv": ["python3", "x.py"]}}]
    listens(delegated)
    assert the_yes(delegated)["do"] == "run"


def test_an_answer_is_told_only_when_the_listener_reported_this_very_one(b):
    write_task(b.root, "export", [part("write", "decision")])
    item = {**ask(), "from": dg.COORDINATOR}
    answers = lambda: [(x["id"], x["told"]) for x in b.view()["answers"]]       # noqa: E731
    b.items = [item]
    assert answers() == []
    b.items = [told(b, item, ("approve", 0))]
    listens(b)
    assert answers() == [(item["id"], False)]                       # somebody listens, but has not reported it
    reported(b, item["id"], "an-older-event.yaml")
    assert answers() == [(item["id"], False)]
    reported(b, item["id"], "0-approve.yaml")
    assert answers() == [(item["id"], True)]
    b.items = [told(b, item, ("approve", 1), ("close", 0, {"by": "homebox"}))]          # taken up and closed
    assert answers() == []
    b.items = [told(b, {**ask(2), "from": "homebox/radar"}, ("approve", 0))]            # nobody's coordinator asked it
    assert answers() == []


def test_an_answer_taken_back_says_whether_the_coordinator_heard_of_that(delegated):
    b = delegated
    item = b.items[0]
    back = lambda: b.view()["questions"][0]["back"]                 # noqa: E731
    assert back() is None
    b.items = [{**told(b, item, ("approve", 1), ("reopen", 0)), "state": "open"}]
    folder = b.root / "work" / "inbox" / item["id"] / "item.yaml"
    folder.write_text(folder.read_text(encoding="utf-8") + f"from: {dg.COORDINATOR}\ntask: export\n", encoding="utf-8")
    assert back() == "waits"
    reported(b, item["id"], "0-approve.yaml")
    assert back() == "waits"
    reported(b, item["id"], "0-approve.yaml", "1-reopen.yaml")
    assert back() == "told"
    reported(b, item["id"])
    b.items = [{**told(b, item, ("approve", 0.001), ("reopen", 0)), "state": "open"}]
    assert back() is None                                           # within the pause: nobody ever heard of it


def test_the_listener_and_the_page_name_an_answer_alike(b):
    """The real inbox, the real listener's cursor, the real reading of the page"""
    import inbox
    write_task(b.root, "export", [part("write", "decision")])
    box = inbox.Inbox(b.root / "work" / "inbox", actor="web")
    iid = box.add(source=dg.COORDINATOR, kind="decision", summary="Merge?", task="export", key="delegate:export:write:merge")
    box.approve(iid)
    b.world.clock.now = dt.datetime.now().timestamp() * 1000
    b.items = [box.get(iid).as_dict()]
    assert [x["told"] for x in b.view()["answers"]] == [False]
    late = lambda: dt.datetime.now().timestamp() + 60               # noqa: E731
    assert il.listen(box, "export", dg.COORDINATOR, status=lambda: "doing", say=lambda _: None, clock=late) == 0
    assert [x["told"] for x in b.view()["answers"]] == [True]


# ------------------------------------------------------------ a coordinator started on a click

@pytest.fixture
def alone(delegated):
    """A coordinator's question and nobody there; launch is the real one, with a driver that notes what it starts"""
    b = delegated
    del b.app.actions.launch
    b.launched = []
    b.app.tabs.poll = lambda *a, **k: None

    def launch(argv):
        b.launched.append(argv)
        return ok({"report": ["started"], "items": [{"item": "export", "label": "export", "ref": "surface:9"}]})
    b.world.runner.handlers["workplace.launch"] = launch
    b.start = lambda: b.world.act("coordinator_start", slug="export")
    b.offered = lambda: b.card()["start"]
    return b


def test_a_start_is_offered_only_where_nobody_is_there_and_somebody_should_hear(alone):
    b = alone
    assert b.offered() is True and b.launched == []                 # offered, never done by itself
    drives(b)
    assert b.offered() is False
    drives(b, "launch")
    listens(b)
    assert b.offered() is False
    il.path_of(b.root, "export", dg.COORDINATOR, "json").unlink()
    b.sessions(session(1, "export", status="idle"))
    assert b.offered() is False
    b.app.store.unlink_session(SID.format(1))                      # never its coordinator: an ended one offers Resume
    b.sessions()
    iid = b.items[0]["id"]
    b.items = [told(b, b.items[0], ("approve", 0))]
    assert b.offered() is True                                      # an answer nobody heard
    reported(b, iid, "0-approve.yaml")
    assert b.offered() is False
    b.items = [question(2)]                                         # not a coordinator's question
    assert b.offered() is False


def test_a_click_starts_one_coordinator_and_a_double_click_too(alone):
    b = alone
    assert b.start()["ok"]
    [argv] = b.launched
    assert argv[argv.index("--mode") + 1] == "delegate" and argv[argv.index("--items") + 1] == "export"
    with pytest.raises(Exception) as refused:
        b.start()
    assert refused.value.code == "coordinator_there" and len(b.launched) == 1 and b.offered() is False


def test_two_clicks_at_once_start_one(alone):
    b, refused = alone, []
    first = b.world.runner.handlers["workplace.launch"]

    def slow(argv):
        with pytest.raises(Exception) as second:
            b.start()
        refused.append(second.value.code)
        return first(argv)
    b.world.runner.handlers["workplace.launch"] = slow
    b.start()
    assert len(b.launched) == 1 and refused == ["coordinator_there"]


def test_none_is_started_beside_a_listener_a_tab_or_for_a_task_that_is_none(alone):
    b = alone
    listens(b)
    with pytest.raises(Exception) as refused:
        b.start()
    assert refused.value.code == "coordinator_there"
    il.path_of(b.root, "export", dg.COORDINATOR, "json").unlink()
    b.app.tabs.tab_list = lambda: [{"ref": "surface:3", "slug": None, "item": b.items[0]["id"], "state": "waiting"}]
    with pytest.raises(Exception) as refused:
        b.start()
    assert refused.value.code == "coordinator_there"
    with pytest.raises(Exception):
        b.world.act("coordinator_start", slug="nowhere")
    assert b.launched == []


# ------------------------------------------------------------ order, questions, the tab

def test_a_task_and_a_stream_of_one_name_are_two_cards(b):
    write_task(b.root, "export", [part("write", "decision")])
    write_task(b.root, "export", [part("ci", "decision")], title="Upkeep", kind="streams")
    b.items = [question(key="delegate:export:ci:merge")]
    cards = {c["key"]: c for c in b.view()["cards"]}
    assert set(cards) == {"tasks/export", "streams/export"}
    assert (cards["streams/export"]["asks"], cards["tasks/export"]["asks"]) == (1, 0)
    assert b.view()["questions"][0]["title"] == "Upkeep"
    assert [c["contradictions"] for c in cards.values()] == [[], []]      # whose question is missing is not known


def test_the_cards_stand_in_the_order_of_what_they_want(b):
    write_task(b.root, "a-rest", [part("x")])
    write_task(b.root, "b-work", [part("x", "building")])
    write_task(b.root, "c-odd", [part("x", "decision")])
    write_task(b.root, "d-asks", [part("x", "decision")])
    b.items = [question(task="d-asks")]
    b.sessions(session(1, "b-work"))
    assert [c["slug"] for c in b.view()["cards"]] == ["d-asks", "c-odd", "b-work", "a-rest"]


def test_the_tab_counts_the_open_questions_of_these_tasks(b):
    write_task(b.root, "export", [part("write", "decision")])
    b.items = [question(2, key="delegate:export:write:merge"), question(1, kind="question", urgency="now"), question(3, task="other"), question(4, state="approved")]
    view = b.view()
    assert [(q["kind"], q["part"], q["title"]) for q in view["questions"]] == [("question", None, "Export for app"), ("decision", "write", "Export for app")]
    assert view["questions"][0]["key"] == f"inbox:{b.items[1]['id']}" and view["questions"][0]["detail"] == "Recommendation: yes."
    assert b.page.state()["waiting"] == 2


def test_the_first_state_after_a_start_knows_the_tab(b):
    write_task(b.root, "export", [part("write", "building")])
    fresh = dg.Delegations(b.app)
    assert fresh.state()["on"] is True
    assert b.world.runner.of("briefing.detail") == []       # and asks nobody for it


def test_a_change_is_told_once(b):
    write_task(b.root, "export", [part("write", "building")])
    b.sessions(session(1, "export"))
    b.events.clear()
    b.page.on_sessions()
    assert b.events == []
    b.items = [question()]
    b.page.on_model()
    assert [(n, p["waiting"]) for n, p in b.events if n == "delegations"] == [("delegations", 1)]


def test_a_collect_pass_and_the_tab_poll_tell_the_page(b):
    write_task(b.root, "export", [part("write", "building")])
    b.items = [question()]
    b.app.collector.request("delta")
    b.app.collector.drain()
    assert b.page.state()["waiting"] == 1
    b.page.scanned = False
    b.app.on_tabs([])
    assert b.page.scanned is True and b.page.state()["on"] is True


# ------------------------------------------------------------ the route, and who does not get it

def test_the_route_answers_and_a_person_gets_nothing(b):
    write_task(b.root, "export", [part("write", "building")])
    status, _, body = b.world.request("GET", "/api/delegations", headers=b.world.cookie)
    data = json.loads(body)
    assert status == 200 and data["ok"] and data["cards"][0]["slug"] == "export"
    assert b.world.request("GET", "/api/delegations")[0] == 401
    assert "/api/delegations" in access.OWNER_GET and "/api/delegations" not in access.PERSON_GET
    assert "delegations" in access.OWNER_EVENTS and "delegations" not in access.PERSON_EVENTS
    assert access.STATE_NEUTRAL["delegations"] == {"on": False, "waiting": 0, "rev": 0} and "@delegations" not in access.PERSON_PAGES
    assert b.app.state_payload()["delegations"]["on"] is True


# ------------------------------------------------------------ the watch: what a pull request says, CI, still, ended

def briefing():
    """scripts/briefing.py, which reads a pull request's detail for this page"""
    import importlib.util
    if "briefing" not in sys.modules:
        spec = importlib.util.spec_from_file_location("briefing", ROOT / "scripts" / "briefing.py")
        sys.modules["briefing"] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules["briefing"])
    return sys.modules["briefing"]


def run(name, conclusion=None, status="COMPLETED", at="2026-12-30T10:00:00Z"):
    return {"name": name, "conclusion": conclusion, "status": status, "startedAt": at, "completedAt": at if status == "COMPLETED" else None}


def checks(*nodes, rollup=None, required=None, mergeable=None, behind=None):
    """What briefing.py detail says of a pull request with these check runs, read by the real detail_of"""
    node = {"__typename": "PullRequest", "number": 1, "state": "OPEN", "mergeable": mergeable,
            "baseRef": {"branchProtectionRule": {"requiredStatusCheckContexts": required} if required is not None else None},
            "commits": {"nodes": [{"commit": {"statusCheckRollup": {"state": rollup, "contexts": {"totalCount": len(nodes), "nodes": list(nodes)}}
                                              if nodes or rollup else None}}]}}
    pr = briefing().detail_of(node, "acme/app#1")["pr"]
    return {"pr": {**pr, **({"behind": behind} if behind is not None else {})}}


GREEN = (run("tests", "SUCCESS"), run("lint", "SKIPPED"))
RUNNING = (run("tests", "SUCCESS"), run("e2e", None, "IN_PROGRESS"))


def test_each_open_pull_request_says_in_plain_words_where_it_stands(b):
    write_task(b.root, "export", [part(x, "checking", pr=f"acme/app#{i}") for i, x in enumerate("abcdefghij", 1)])
    b.pulls = {"acme/app#1": checks(mergeable="CONFLICTING"),
               "acme/app#2": checks({"context": "deploy/preview", "state": "EXPECTED"}, rollup="EXPECTED", mergeable="MERGEABLE"),
               "acme/app#3": checks(run("build", "FAILURE"), run("build", "CANCELLED", at="2026-12-30T10:05:00Z"), rollup="FAILURE"),
               "acme/app#4": checks(run("build", "CANCELLED"), run("build", "FAILURE", at="2026-12-30T10:05:00Z"), rollup="FAILURE"),
               "acme/app#5": checks(run("tests", "FAILURE"), run("e2e", None, "IN_PROGRESS"), rollup="PENDING"),
               "acme/app#6": checks(*RUNNING, rollup="PENDING", behind=57),
               "acme/app#7": checks(run("tests", "CANCELLED"), run("tests", "SUCCESS", at="2026-12-30T11:00:00Z"), rollup="SUCCESS", required=["tests"], behind=0),
               "acme/app#8": checks(run("tests", "SUCCESS"), rollup="SUCCESS", required=["tests", "e2e"]),
               "acme/app#9": checks(*GREEN, rollup="SUCCESS")}               # the required checks could not be read
    b.sessions(session(1, "export"))
    b.view()
    got = {p["id"]: (p["ci"], p["conflict"], p["behind"], p["required_unknown"]) for p in b.card()["parts"]}
    assert got == {"a": ("not_started", True, None, False), "b": ("not_started", False, None, False), "c": ("cancelled", None, None, False),
                   "d": ("failing", None, None, False), "e": ("failing", None, None, False), "f": ("running", None, 57, False),
                   "g": ("passed", None, 0, False), "h": ("not_started", None, None, False), "i": ("passed", None, None, True),
                   "j": (None, None, None, False)}


def test_an_answer_kept_from_before_without_the_word_is_unknown_never_green():
    assert dg.ci_of({"state": "success", "total": 3, "passed": 3, "failing": [], "running": []}) == (None, None)
    assert dg.ci_of({"ci": "passed", "required_known": False}) == ("passed", False) and dg.ci_of(None) == (None, None)


def test_a_checked_part_whose_ci_runs_waits_for_the_ci_and_not_for_the_person(b):
    write_task(b.root, "export", [part("a", "decision", checked="Kim ran it", pr="acme/app#1"), part("b", "decision", checked="Kim ran it", pr="acme/app#2")])
    b.pulls = {"acme/app#1": checks(*RUNNING, rollup="PENDING"), "acme/app#2": checks(*GREEN, rollup="SUCCESS")}
    b.sessions(session(1, "export"))
    b.view()
    card = b.card()
    assert [p["shown"] for p in card["parts"]] == ["ci_wait", "decision"]
    assert card["contradictions"] == [{"kind": "no_question", "parts": ["b"], "red": []}]       # a needs no question yet
    b.items = None                                      # an inbox that did not answer: the list alone counts
    b.app.inbox_cache = (0.0, None)
    b.view()
    assert b.page.state()["waiting"] == 1
    b.pulls["acme/app#1"] = checks(*GREEN, rollup="SUCCESS")
    b.page.pulls.clear()
    b.view()
    assert by_id(b.card())["a"]["shown"] == "decision" and b.page.state()["waiting"] == 2


def stands(b, minutes):
    b.world.clock.now += minutes * 60_000
    return b.card()["still"]


def test_a_project_where_nothing_moved_for_a_while_stands_still_and_says_what_it_waits_for(b):
    path = write_task(b.root, "export", [part("plan", "done"), part("api", "checking", pr="acme/app#1")])
    at(path, b.world.clock.now)
    b.pulls = {"acme/app#1": checks(*RUNNING, rollup="PENDING")}
    b.app.sessions.moved = {SID.format(1): b.world.clock.now}
    b.sessions(session(1, "export", status="idle"))
    b.view()
    assert b.card()["still"] is None
    since = b.world.clock.now
    assert stands(b, 24) is None
    assert stands(b, 2) == {"since_ms": since, "waits": {"kind": "ci", "parts": ["api"]}}
    b.app.sessions.moved = {SID.format(1): b.world.clock.now}       # its session wrote again
    assert b.card()["still"] is None
    b.app.cfg = dataclasses.replace(b.app.cfg, projects_still_min=60)
    assert stands(b, 30) is None and stands(b, 31)["since_ms"] == b.world.clock.now - 61 * 60_000
    b.items = [question(key="delegate:export:api:merge")]            # it waits for the person: no word about standing still
    b.app.inbox_cache = (0.0, None)
    assert b.card()["still"] is None


def test_a_task_in_review_with_all_parts_done_waits_for_acceptance_and_never_stands_still(b):
    parts = [part("plan", "done", pr="acme/app#1"), part("page", "dropped")]     # an open pull request keeps it out of "finished"
    b.pulls = {"acme/app#1": checks(*GREEN, rollup="SUCCESS")}
    b.sessions(session(1, "export", status="idle"))
    for status, all_done, waits in (("review", True, True), ("doing", True, False), ("review", False, False)):
        write_task(b.root, "export", parts if all_done else [*parts, part("api", "building")], status=status)
        b.view()
        b.world.clock.now += 3 * 3_600_000
        card = b.card()
        assert (card["still"] is None) is waits, (status, all_done, card["still"])
        assert card["accept"] is waits, (status, all_done)


def test_a_part_that_changes_or_a_pull_request_that_moves_is_movement(b):
    write_task(b.root, "export", [part("api", "building", pr="acme/app#1")])
    b.pulls = {"acme/app#1": checks(mergeable="CONFLICTING")}
    b.sessions(session(1, "export", status="idle"))
    b.world.clock.now += 3 * 3_600_000
    assert b.card()["still"]["waits"] == {"kind": "conflict", "parts": ["api"]}
    write_task(b.root, "export", [part("api", "checking", pr="acme/app#1")])
    assert b.card()["still"] is None                                 # its part moved
    b.world.clock.now += 3 * 3_600_000
    assert b.card()["still"] is not None
    b.pulls = {"acme/app#1": checks(run("tests", None, "IN_PROGRESS"), rollup="PENDING", mergeable="MERGEABLE")}
    b.page.pulls = {k: {**v, "at": 0} for k, v in b.page.pulls.items()}     # due again
    b.page.asked_ms = None
    assert b.card()["still"] is None                                 # its pull request moved


def test_the_time_to_stand_still_is_a_setting(tmp_path):
    from lib.bridge_cockpit.config import load_web_config
    cfg = lambda value: load_web_config(tmp_path, {"cockpit": {"projects": value}})       # noqa: E731
    assert load_web_config(tmp_path, {}).projects_still_min == 25
    assert cfg({"still_minutes": 90}).projects_still_min == 90 and not cfg({"still_minutes": 90}).config_warnings
    for bad in (0, -5, "soon", True, 1.5, 99999):
        assert cfg({"still_minutes": bad}).projects_still_min == 25 and len(cfg({"still_minutes": bad}).config_warnings) == 1, bad


def test_a_coordinator_that_ended_with_parts_open_is_named_and_resumed_only_on_a_click(b):
    write_task(b.root, "export", [part("plan", "done"), part("api", "building"), part("page", needs=["api"])])
    drives(b, "launch")
    launched = []
    b.app.tabs.poll = lambda *a, **k: None
    b.world.runner.handlers["workplace.launch"] = lambda argv: launched.append(argv) or ok({"report": ["started"], "items": [{"item": "export", "label": "export", "ref": "surface:9"}]})
    b.sessions(session(1, "export", status="idle"))
    assert b.card()["gone"] is None and b.card()["start"] is False
    alive = b.world.clock.now
    b.world.clock.now += 60_000
    b.sessions()                                                     # its process ended, and its agents with it
    card = b.card()
    assert card["gone"] == {"since_ms": alive, "name": "session 1"}
    assert card["start"] is True and card["still"] is None and launched == []      # offered, never started by itself
    b.world.act("coordinator_start", slug="export")
    [argv] = launched
    assert argv[argv.index("--mode") + 1] == "delegate" and argv[argv.index("--items") + 1] == "export"


def test_a_listener_whose_process_ended_is_a_coordinator_that_ended(b):
    import subprocess
    write_task(b.root, "export", [part("api", "building")])
    b.sessions()
    assert b.card()["gone"] is None                                  # nobody was ever there: no word of an end
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    il._write(il.path_of(b.root, "export", dg.COORDINATOR, "json"), {"pid": dead.pid, "started": "gone"})
    assert b.card()["gone"]["name"] is None
    write_task(b.root, "export", [part("api", "done")])
    assert b.card()["gone"] is None                                  # nothing is open any more


# ------------------------------------------------------------ what a checker found in a sandbox

def launcher(b):
    drives(b, "launch")
    b.launched = []
    b.app.tabs.poll = lambda *a, **k: None
    b.world.runner.handlers["workplace.launch"] = lambda argv: b.launched.append(argv) or ok({"report": ["started"], "items": [{"item": "export", "label": "export", "ref": "surface:9"}]})


def later(b, n, state="busy", minutes=2):
    """A session tied to nothing that started a while after now: after a coordinator last seen now"""
    b.world.clock.now += minutes * 60_000
    x = session(n, None, status=state)
    x["started_ms"] = x["began_ms"] = int(b.world.clock.now)
    return x


@pytest.mark.parametrize("state", ["busy", "unknown", "shell"])
def test_an_untied_session_that_started_after_the_coordinator_ended_may_be_it(b, state):
    write_task(b.root, "export", [part("plan", "done"), part("api", "building")])
    launcher(b)
    b.sessions(session(1, "export", status="idle"))
    b.card()
    plain = later(b, 2, state)                             # a plain tab, nothing read of it yet: a /clear, or a coordinator not tied yet
    b.sessions(plain)
    card = b.card()
    assert card["gone"] is None and card["start"] is False and card["go_on"] is None
    assert card["unseen"] == [{"id": "s2", "sid": SID.format(2), "name": "session 2", "tab": {"ref": "surface:2", "name": "tab 2", "workspace": "Export", "state": "working"}}]
    assert card["anyway"] == dg.anyway_of(card["unseen"])
    with pytest.raises(Exception) as refused:              # no confirmation: refused, naming who may be it
        b.world.act("coordinator_start", slug="export")
    assert refused.value.code == "coordinator_unseen" and "session 2" in str(refused.value) and b.launched == []
    with pytest.raises(Exception) as refused:              # a confirmation of other names than these is none
        b.world.act("coordinator_start", slug="export", anyway="0" * 16)
    assert refused.value.code == "coordinator_unseen" and b.launched == []
    b.world.act("coordinator_start", slug="export", anyway=card["anyway"])    # Start anyway, confirmed
    assert len(b.launched) == 1


def test_a_session_that_rests_or_started_before_the_coordinator_was_last_seen_is_no_candidate(b):
    write_task(b.root, "export", [part("plan", "done"), part("api", "building")])
    launcher(b)
    early = session(2, None, status="busy")                # there already while the coordinator was, by its own first entry
    early["began_ms"] = 1
    b.sessions(session(1, "export", status="idle"), early)
    b.card()
    b.world.clock.now += 60_000
    b.sessions(early)
    card = b.card()
    assert card["gone"]["name"] == "session 1" and card["unseen"] is None and card["start"] is True
    b.sessions(early, later(b, 3, "idle"))                 # it rests: it could not be at work as a coordinator
    assert b.card()["unseen"] is None and b.card()["start"] is True


def test_a_live_session_in_the_process_of_the_coordinator_is_the_coordinator_after_a_clear(b):
    write_task(b.root, "export", [part("plan", "done"), part("api", "building")])
    launcher(b)
    b.sessions(session(1, "export", status="idle"))
    b.card()
    b.world.clock.now += 60_000
    cleared = session(5, None, status="busy")              # a /clear: a new id in the same process, which started long ago
    cleared["pid"] = 1
    b.sessions(cleared)
    card = b.card()
    assert card["gone"] is None and card["start"] is False and card["go_on"] is None and card["unseen"] is None
    with pytest.raises(Exception) as refused:
        b.world.act("coordinator_start", slug="export")
    assert refused.value.code == "coordinator_there" and b.launched == []


def test_a_busy_session_in_the_coordinators_process_moves_the_project_so_it_never_stands_still(b):
    write_task(b.root, "export", [part("plan", "done"), part("api", "building")])
    launcher(b)
    b.sessions(session(1, "export", status="idle"))
    b.card()
    cleared = session(5, None, status="busy")
    cleared["pid"] = 1
    b.sessions(cleared)
    b.world.clock.now += 3 * 3_600_000                     # long after anything was seen to move
    assert b.card()["still"] is None and b.card()["gone"] is None


@pytest.mark.parametrize("state", ["idle", "busy"])
def test_the_same_pid_with_another_process_start_is_a_new_process_not_the_coordinator(b, state):
    write_task(b.root, "export", [part("plan", "done"), part("api", "building")])
    launcher(b)
    b.sessions(session(1, "export", status="idle"))
    b.card()
    reused = later(b, 5, state)                            # the system gave the pid to an unrelated process later on
    reused["pid"] = 1
    b.sessions(reused)
    card = b.card()
    if state == "idle":                                    # resting, and not the coordinator: it ended, Resume
        assert card["gone"]["name"] == "session 1" and card["start"] is True and card["unseen"] is None
    else:                                                  # at work: a candidate like any other session
        assert [x["name"] for x in card["unseen"]] == ["session 5"] and card["start"] is False and card["anyway"]


def test_a_session_whose_own_start_cannot_be_told_stays_a_candidate(b):
    write_task(b.root, "export", [part("plan", "done"), part("api", "building")])
    launcher(b)
    b.sessions(session(1, "export", status="idle"))
    b.card()
    b.world.clock.now += 60_000
    b.sessions(session(2, None, status="busy"))            # another process, its process start long before, its own unknown
    card = b.card()
    assert [x["name"] for x in card["unseen"]] == ["session 2"] and card["gone"] is None and card["start"] is False and card["anyway"]


def test_a_project_that_never_had_a_coordinator_is_never_blocked_by_a_busy_session_elsewhere(b):
    write_task(b.root, "export", [part("plan", "done"), part("api", "building")])
    launcher(b)
    b.sessions(later(b, 2))
    card = b.card()
    assert card["gone"] is None and card["unseen"] is None and card["anyway"] is None
    b.world.act("coordinator_start", slug="export")
    assert len(b.launched) == 1


def test_not_this_task_on_a_candidate_marks_it_no_coordinator_of_this_project(b):
    write_task(b.root, "export", [part("plan", "done"), part("api", "building")])
    launcher(b)
    b.sessions(session(1, "export", status="idle"))
    b.card()
    b.sessions(later(b, 2))
    assert [x["name"] for x in b.card()["unseen"]] == ["session 2"]
    b.world.act("session_unlink", session=SID.format(2), slug="export")
    assert b.app.store.session_refused()[SID.format(2)].keys() == {"export"}
    card = b.card()
    assert card["unseen"] is None and card["gone"]["name"] == "session 1" and card["start"] is True


def test_the_control_tab_and_a_run_of_a_program_are_no_candidates(b):
    write_task(b.root, "export", [part("api", "building")])
    launcher(b)
    b.sessions(session(1, "export", status="idle"))
    b.card()
    control = later(b, 3)
    control["tab"]["is_control"] = True
    b.sessions(control)
    assert b.card()["gone"] is not None and b.card()["unseen"] is None


def test_a_start_the_page_made_counts_as_starting_until_a_session_ties_or_the_grace_is_over(b):
    write_task(b.root, "export", [part("plan", "done"), part("api", "building")])
    launcher(b)
    b.sessions(session(1, "export", status="idle"))
    b.sessions()
    assert b.card()["start"] is True
    b.world.act("coordinator_start", slug="export")
    assert len(b.launched) == 1
    card = b.card()                                        # the tab is not there yet
    assert card["starting"] is True and card["start"] is False and card["gone"] is None
    with pytest.raises(Exception):
        b.world.act("coordinator_start", slug="export")
    assert len(b.launched) == 1
    b.world.clock.now += dg.START_GRACE_S * 1000 + 1      # nothing came of it
    assert b.card()["start"] is True and b.card()["gone"] is not None
    b.world.act("coordinator_start", slug="export")
    b.sessions(session(4, "export", status="busy"))        # now a session ties: the grace ends there
    assert "export" not in b.page.started


def test_a_project_with_a_part_that_waits_for_the_person_never_stands_still(b):
    write_task(b.root, "export", [part("api", "decision", checked="Kim ran it", pr="acme/app#1"), part("page", "building")])
    b.pulls = {"acme/app#1": checks(*GREEN, rollup="SUCCESS")}       # green, and no question in the inbox
    b.sessions(session(1, "export", status="idle"))
    b.world.clock.now += 3 * 3_600_000
    card = b.card()
    assert card["still"] is None and card["waits_you"] == ["api"]
    b.pulls = {"acme/app#1": checks(*RUNNING, rollup="PENDING")}     # while its CI runs it waits for the CI, not for you
    b.page.pulls.clear()
    b.page.asked_ms = None
    card = b.card()
    assert card["waits_you"] == [] and card["still"]["waits"] == {"kind": "ci", "parts": ["api"]}
