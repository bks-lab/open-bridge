# SPDX-License-Identifier: MIT
"""The cockpit's page "Projects", server side: delegations.py, GET /api/delegations and what the tab is told.

Hermetic: a temp Bridge, a fake runner that still enforces the real allowlist, a fake clock, invented names.
Neither GitHub nor a session of this machine is ever read.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts"))

from lib.bridge_cockpit import access, delegations as dg  # noqa: E402
from lib.bridge_cockpit.runner import RunResult  # noqa: E402
from test_bridge_cockpit import World, ok, private_key_dir  # noqa: E402,F401  (the autouse fixture comes along)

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
    return folder / "STATUS.md"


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
        self.page.start_thread = lambda run: run()
        self.pulls: dict = {}
        self.items: list | None = []
        self.asked: list[str] = []
        self.events: list = []
        real = self.app.broadcast
        self.app.broadcast = lambda name, payload: (self.events.append((name, payload)), real(name, payload))[1]
        world.runner.handlers["inbox.list"] = lambda argv: ok(self.items) if self.items is not None else RunResult(False, 1, "", "no", 1)
        world.runner.handlers["briefing.detail"] = self.detail

    def detail(self, argv):
        ref = argv[-1]
        self.asked.append(ref)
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
    write_task(b.root, "empty", [])
    write_task(b.root, "over", [part("x")], status="done")
    cards = b.view()["cards"]
    assert {c["slug"] for c in cards} == {"export", "upkeep"}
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


def test_sessions_with_agents_and_no_task_run_without_a_project(b):
    write_task(b.root, "export", [part("jobs", "building")])
    write_task(b.root, "plain", None)
    b.sessions(session(1, "export", [agent("jobs: a")]), session(2, None, [agent("tidy up")]), session(3, None), session(4, "plain", [agent("x")]))
    view = b.view()
    assert [x["name"] for x in view["loose"]] == ["session 2"]
    assert view["loose"][0]["agents"][0]["description"] == "tidy up" and view["running"] == 2


# ------------------------------------------------------------ what contradicts itself

def test_a_decision_without_a_question_is_named_and_one_with_a_question_is_not(b):
    write_task(b.root, "export", [part("write", "decision"), part("page", "decision")])
    assert b.card()["contradictions"] == [{"kind": "no_question", "parts": ["write", "page"], "red": [], "answered": []}]
    b.items = [question(key="delegate:export:write:merge")]
    assert b.card()["contradictions"] == [{"kind": "no_question", "parts": ["page"], "red": [], "answered": []}]
    b.items = [question(key=None)]                   # which part it means is not known: nothing is claimed
    assert b.kinds() == []
    b.items = [question(state="closed"), question(2, kind="fyi"), question(3, task="other")]
    assert b.kinds() == ["no_question"]


def test_a_question_the_person_settled_is_said_to_be_answered(b):
    write_task(b.root, "export", [part("write", "decision"), part("page", "decision")])
    b.items = [question(key="delegate:export:write:merge", state="approved"), question(2, key="delegate:other:page:merge", state="done")]
    assert b.card()["contradictions"] == [{"kind": "no_question", "parts": ["write", "page"], "red": [], "answered": ["write"]}]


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


def test_nobody_at_work_is_said_only_after_a_scan(b):
    write_task(b.root, "export", [part("a", "building"), part("b", "checking"), part("c")])
    b.page.scanned = False
    assert b.kinds() == []
    b.sessions()
    assert b.card()["contradictions"] == [{"kind": "nobody", "parts": ["a", "b"]}]
    b.sessions(session(1, "export", status="idle"))
    assert b.kinds() == ["nobody"]
    for at_work in (session(1, "export"), session(1, "export", [agent("x")], status="idle"), session(1, "export", status="unknown")):
        b.sessions(at_work)
        assert b.kinds() == [], at_work["status"]


def test_a_part_that_waits_for_its_ci_is_not_stalled_and_one_with_red_ci_hangs(b):
    write_task(b.root, "export", [part("a", "checking", pr="acme/app#1"), part("b", "decision", pr="acme/app#2"), part("c", "checking", pr="acme/app#3")])
    b.pulls = {"acme/app#1": {"pr": {"checks": {"state": "pending", "failing": [], "running": ["test"]}}},
               "acme/app#2": {"pr": {"checks": {"state": "failure", "failing": ["test"], "running": []}}}}
    b.sessions()
    b.view()
    card = b.card()
    assert [p["shown"] for p in card["parts"]] == ["checking", "stuck", "checking"]
    assert [p["ci"] for p in card["parts"]] == ["running", "failing", None]
    assert card["contradictions"] == [{"kind": "no_question", "parts": ["b"], "red": ["b"], "answered": []}, {"kind": "nobody", "parts": ["c"]}]
    b.items = [question(key="delegate:export:b:merge")]
    assert by_id(b.card())["b"]["shown"] == "decision"       # it does wait for the person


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


# ------------------------------------------------------------ order, questions, the tab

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
