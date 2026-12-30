# SPDX-License-Identifier: MIT
"""The life of a project on the cockpit's page "Projects": where its card stands (now, resting, finished), closing it
with one click, and the work recognised before it is a project (delegations.py, recognise.py).

Hermetic: a temp Bridge, a fake clock, invented names. The transcripts are written into a temp folder, read by the real
sessions scan; closing and reopening run the real scripts/task.py.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts"))

import workplace  # noqa: E402
from lib.bridge_cockpit import access, delegations as dg, recognise as rec  # noqa: E402
from lib.bridge_cockpit.actions_base import LOCAL_VERBS  # noqa: E402
from lib.bridge_cockpit.config import load_web_config  # noqa: E402
from lib.bridge_cockpit.runner import RunResult  # noqa: E402
from lib.bridge_cockpit.sessions import project_slug  # noqa: E402
from lib.bridge_cockpit.store import WORK_HIDDEN_MAX, WebStore  # noqa: E402
from test_bridge_cockpit import NOW, World, private_key_dir  # noqa: E402,F401  (the autouse fixture comes along)
from test_bridge_cockpit_delegations import SID, Bridge, agent, at, drives, listens, part, question, session  # noqa: E402

HOUR, MIN = 3_600_000, 60_000
DONE = [part("plan", "done"), part("page", "done")]


@pytest.fixture
def b(tmp_path):
    w = World(tmp_path)
    b = Bridge(w)
    b.app.tabs.poll = lambda *a, **k: b.page.on_sessions()      # a poll ends in a scan; the sessions are the test's
    yield b
    w.close()


def day(ms: float) -> str:
    return dt.datetime.fromtimestamp(ms / 1000).date().isoformat()


def put(b, slug="export", parts=None, kind="tasks", status="doing", updated=None, wrote=None, steps=()):
    """A project last written to `wrote` ms ago, with the day `updated` ms ago in its frontmatter"""
    folder = b.root / "work" / kind / slug
    folder.mkdir(parents=True, exist_ok=True)
    now = b.world.clock.now
    head = [f"status: {status}", *([f'last_updated: "{day(now - updated)}"'] if updated is not None else []), f"parts: {json.dumps(DONE if parts is None else parts)}"]
    (folder / "STATUS.md").write_text("---\n" + "\n".join(head) + "\n---\n\n# Export for app\n\n## Next Steps\n\n" + "\n".join(steps) + "\n", encoding="utf-8")
    return at(folder / "STATUS.md", now - (updated or 0 if wrote is None else wrote))


def refused(run):
    with pytest.raises(Exception) as error:
        run()
    return error.value


# ------------------------------------------------------------ where a card stands

def test_a_finished_project_is_finished_however_lately_it_moved(b):
    put(b, updated=0)
    assert b.card()["band"] == "finished"
    put(b, parts=[part("plan", "done"), part("page", "dropped")])
    assert b.card()["band"] == "finished"


@pytest.mark.parametrize("parts", [[], [{"id": "plan", "what": "x", "state": "over"}], [part("a", "dropped"), part("b", "dropped")],
                                   [part("a", "done"), part("b")]])
def test_nothing_done_a_broken_list_or_an_open_part_is_never_finished(b, parts):
    put(b, parts=parts, updated=72 * HOUR)
    assert b.card()["band"] == "resting"


def test_a_stream_never_finishes(b):
    put(b, kind="streams", updated=72 * HOUR)
    assert b.card()["band"] == "resting" and b.card()["close"] is None


def test_what_still_speaks_against_it_keeps_a_project_from_being_finished(b):
    put(b, updated=72 * HOUR)
    for state, band in (("open", "now"), ("deferred", "resting"), ("waiting", "resting")):
        b.items = [question(state=state)]
        assert b.card()["band"] == band, state
    b.items = [question(kind="fyi")]                                    # it asks nothing
    assert b.card()["band"] == "finished" and [x["id"] for x in b.card()["close"]["items"]] == [b.items[0]["id"]]
    b.items = []
    b.sessions(session(1, "export"))
    assert b.card()["band"] == "now"
    b.sessions()
    b.page.moved.clear()
    put(b, parts=[part("plan", "done", pr="acme/app#1")], updated=72 * HOUR)
    b.pulls = {"acme/app#1": {"state": "open"}}
    b.view()
    assert b.kinds() == ["still_open"] and b.card()["band"] == "resting" and b.card()["close"]["pulls"] == ["acme/app#1"]


def test_a_silent_inbox_and_sessions_not_read_yet_are_unknown_and_not_none(b):
    put(b, updated=72 * HOUR)
    b.items = None
    assert b.card()["band"] == "resting" and b.card()["close"]["items"] is None
    b.items = []
    b.page.scanned = False
    assert (b.card()["band"], b.card()["close"]) == ("now", None)       # somebody may be at work
    b.page.scanned = True
    assert b.card()["band"] == "finished"
    put(b, parts=[part("a", "decision")], updated=72 * HOUR)
    b.items = None
    assert b.card()["band"] == "now"                                    # its question may stand in there


def test_a_project_rests_after_half_an_hour_without_a_move(b):
    path = put(b, parts=[part("a")])
    at(path, NOW - 30 * MIN + 1)
    assert dg.NOW_MS == 30 * MIN and b.card()["band"] == "now"
    at(path, NOW - 30 * MIN)
    assert b.card()["band"] == "resting" and b.card()["quiet_since_ms"] == int(NOW - 30 * MIN)


def test_a_pull_that_writes_the_files_time_anew_wakes_nothing(b):
    put(b, parts=[part("a")], updated=72 * HOUR, wrote=0)
    midnight = dt.datetime.combine(dt.date.fromisoformat(day(NOW - 48 * HOUR)), dt.time()).timestamp() * 1000
    card = b.card()
    assert card["band"] == "resting" and card["quiet_since_ms"] == int(midnight) - 1      # still that day, on the page too
    put(b, parts=[part("a")], updated=0, wrote=2 * HOUR)                # the file's own time is the nearer one
    assert b.card()["quiet_since_ms"] == int(NOW - 2 * HOUR)
    put(b, parts=[part("a")], updated=-96 * HOUR, wrote=-HOUR)          # a day and a time to come
    assert b.card()["quiet_since_ms"] == int(NOW)


def test_the_time_of_its_session_counts_and_none_while_it_works(b):
    put(b, parts=[part("a")], updated=72 * HOUR)
    b.sessions(session(1, "export", status="idle"))
    b.app.sessions.moved = {SID.format(1): NOW - 5 * MIN}
    assert (b.card()["band"], b.card()["quiet_since_ms"]) == ("now", int(NOW - 5 * MIN))
    b.sessions(session(1, "export"))
    assert (b.card()["band"], b.card()["quiet_since_ms"], b.card()["close"]) == ("now", None, None)
    b.sessions()                                                        # it ended: seen at work a moment ago
    assert b.card()["quiet_since_ms"] == int(NOW)


def test_a_coordinator_on_its_way_is_work(b):
    put(b, updated=72 * HOUR)
    b.page.start_begins("export")
    assert (b.card()["band"], b.card()["close"], b.card()["quiet_since_ms"], b.card()["starting"]) == ("now", None, None, True)
    b.page.start_came("export", None)
    assert b.card()["starting"] is True                                  # it started: on its way until a session ties
    b.world.clock.now += dg.START_GRACE_S * 1000 + 1
    assert b.card()["starting"] is False
    b.app.collector.hold(["export"])
    assert (b.card()["band"], b.card()["starting"]) == ("now", True)


def test_the_card_names_its_status_and_what_can_start(b):
    put(b, parts=[part("a", "done"), part("b", needs=["a"]), part("c", needs=["b"]), part("d", "building")], status="review", updated=0)
    assert (b.card()["status"], b.card()["next"]) == ("review", ["b"])


def test_a_resting_project_that_could_go_on_offers_its_coordinator(b):
    drives(b, "launch")
    put(b, parts=[part("a")], updated=72 * HOUR)
    b.sessions()
    assert b.card()["start"] is True
    put(b, parts=[part("a", "building")], updated=72 * HOUR)
    assert b.card()["start"] is False                                   # nothing in it can start
    put(b, parts=[part("a")], updated=0)
    assert b.card()["start"] is False                                   # it moved just now
    put(b, parts=[part("a")], updated=72 * HOUR)
    b.sessions(session(1, "export", status="idle"))
    assert b.card()["band"] == "resting" and b.card()["start"] is False
    b.app.store.session_links().clear()
    b.app.store.unlink_session(SID.format(1))
    b.sessions()
    drives(b)
    assert b.card()["start"] is False


# ------------------------------------------------------------ certainly nobody

RESTS = {"idle"}
BESIDE = ("weak", "earlier", "two tasks")        # a tie that only stands in the way of a start
SESSIONS = {"busy": {"status": "busy"}, "shell": {"status": "shell"}, "unknown": {"status": "unknown"}, "agents": {"status": "idle", "agents": [agent("x")]}, "idle": {"status": "idle"}}
PROMPT, DIALOG = {"state": "waiting"}, {"state": "needs-you"}


def someone(b, tie, state):
    """Somebody on the task `export` in this way and state: a session of a tie, or a tab no session is known in"""
    b.app.infer_on, b.app.sessions.seen_state = (lambda: True), dict
    b.app.tabs.asks_now, b.app.tabs.tab_list = dict, list
    b.page.recognised.strong, b.page.recognised.through = (lambda sid: []), (lambda sid: tie != "unread")
    if tie in ("tab only", "item tab"):
        tab = {"ref": "surface:7", "name": "codex", "workspace": "W", "slug": "export" if tie == "tab only" else None, "item": None if tie == "tab only" else b.items[0]["id"],
               "state": {"idle": "waiting", "asks": "waiting", "dialog": "needs-you"}.get(state, state)}
        b.app.tabs.tab_list = lambda: [tab]
        b.app.tabs.find = lambda ref: tab
        if state == "asks":
            b.app.tabs.asks_now = lambda: {"surface:7": {"asks": True}}
        b.sessions()
        return
    x = session(1, "export" if tie == "tab" else None, **SESSIONS.get(state, {"status": "idle"}))
    x["tab"].update({"dialog": DIALOG, "asks": PROMPT}.get(state, PROMPT))
    x["tab"]["is_control"] = tie == "control"
    b.app.tabs.find = lambda ref: x["tab"]
    if state == "asks":
        b.app.tabs.asks_now = lambda: {"surface:1": {"asks": True}}
    elsewhere = ["export"] if tie in ("earlier", "two tasks") else []
    if elsewhere:                       # it stands on another task by now: by its own work, or by hand
        put(b, "other", parts=[part("a")], updated=72 * HOUR)
        b.page.recognised.strong = lambda sid: (["other"] if tie == "earlier" else []) + elsewhere
        if tie == "two tasks":
            b.app.store.link_session(x["sid"], "other", "s", "/x", "hand")
    elif tie in ("hand", "control"):
        b.app.store.link_session(x["sid"], "export", "s", "/x", "hand")
    elif tie != "tab":
        b.app.sessions.seen_state = lambda: {x["sid"]: {"task": "export", "since_ms": 1}}
        b.page.recognised.strong = lambda sid: ["export"] if tie == "strong" else []
    b.sessions(x)


@pytest.mark.parametrize("state", ["busy", "shell", "unknown", "agents", "dialog", "asks", "idle"])
@pytest.mark.parametrize("tie", ["hand", "tab", "strong", "weak", "unread", "control", "earlier", "two tasks", "tab only", "item tab"])
def test_only_where_certainly_nobody_is_there_is_started_closed_or_called_over(b, tie, state):
    drives(b, "launch")
    b.app.tabs.poll = lambda *a, **k: None
    b.items = [question(kind="fyi")]
    put(b, updated=72 * HOUR)
    finished = lambda: (b.card()["band"], bool(b.card()["close"]))      # noqa: E731
    b.sessions()
    assert finished() == ("finished", True)
    if tie in ("tab only", "item tab") and state in ("busy", "shell", "unknown", "agents"):
        state = {"busy": "working", "shell": "", "unknown": "odd", "agents": "working"}[state]
    someone(b, tie, state)
    rests = state in RESTS or tie in BESIDE         # who only looked at it takes no finished project back
    assert finished() == (("finished", True) if rests else ("now", False))
    saw = "0" * 16
    if tie in BESIDE:
        assert b.card()["there"] == []
    if not rests:
        assert refused(lambda: b.world.act("project_close", slug="export", saw=saw)).code == "point_moved"
    put(b, parts=[part("a", "decision"), part("b")], updated=72 * HOUR)
    card = b.card()
    assert card["band"] == ("resting" if rests else "now")
    assert card["start"] is False and card["go_on"] != {"how": "start"}
    assert refused(lambda: b.world.act("coordinator_start", slug="export")).code == "coordinator_there" and b.world.runner.of("workplace.launch") == []
    b.items = [question(key="delegate:export:a:merge")] + b.items
    if tie != "item tab":
        assert b.view()["questions"][0]["yes"] == {"do": "approve", "why": "works"}
    card = b.card()
    # whoever stands in the way is on the card: as its tab, or by name
    assert card["there"] or card["tab"], (tie, state)
    if tie in (*BESIDE, "control"):
        assert [(x["name"], x["tab"]["ref"]) for x in card["there"]] == [("session 1", "surface:1")] and card["tab"] is None
    assert card["tab_asks"] is (state in ("dialog", "asks") and tie not in (*BESIDE, "control"))
    b.items = b.items[1:]
    assert (b.card()["go_on"] == {"how": "tab"}) is (rests and tie not in (*BESIDE, "control"))


def test_a_tab_of_the_control_workspace_gets_no_words_where_the_relay_singles_none_out(b):
    drives(b, "launch")
    put(b, parts=[part("a")], updated=72 * HOUR)
    x = session(1, status="idle")
    x["tab"].update(state="waiting", workspace=b.app.cfg.control)
    b.app.store.link_session(x["sid"], "export", "s", "/x", "hand")
    b.app.tabs.control_ref = lambda: None
    b.sessions(x)
    assert b.app.cfg.control and (b.card()["tab"], b.card()["go_on"], [y["tab"]["ref"] for y in b.card()["there"]]) == (None, None, ["surface:1"])
    b.app.store.unlink_session(x["sid"])
    b.sessions({**x, "tab_slug": "export"})                             # started for the task, wherever its tab stands
    assert (b.card()["tab"]["ref"], b.card()["go_on"], b.card()["there"]) == ("surface:1", {"how": "tab"}, [])


@pytest.mark.parametrize("status", ["unknown", "shell", "idle"])
def test_a_session_of_its_own_without_a_tab_is_named(b, status):
    put(b, parts=[part("a")], updated=72 * HOUR)
    b.app.store.link_session(SID.format(1), "export", "s", "/x", "hand")
    b.sessions(session(1, status=status, tab=False))
    assert (b.card()["tab"], b.card()["there"]) == (None, [{"id": "s1", "sid": SID.format(1), "name": "session 1", "tab": None}])


def test_a_listener_is_somebody(b):
    put(b, updated=72 * HOUR)
    listens(b)
    assert (b.card()["band"], b.card()["close"]) == ("now", None)


def test_the_tab_of_a_card_is_the_one_that_asks(b):
    put(b, parts=[part("a")], updated=72 * HOUR)
    tabs = [{"ref": f"surface:{n}", "name": name, "workspace": "W", "slug": "export", "item": None, "state": state} for n, (name, state) in enumerate((("rests", "waiting"), ("works", "working"), ("asks", "needs-you")))]
    b.app.tabs.tab_list = lambda: tabs
    b.sessions()
    assert (b.card()["tab"]["name"], b.card()["tab_asks"], b.card()["at_work"]) == ("asks", True, True)
    tabs.pop()
    assert (b.card()["tab"]["name"], b.card()["at_work"], b.card()["go_on"]) == ("works", True, None)
    tabs.append({**tabs[0], "ref": "surface:9", "name": "control"})
    b.app.tabs.control_ref = lambda: "surface:9"
    del tabs[1]
    assert b.card()["tab"]["name"] == "rests"
    del tabs[0]
    assert (b.card()["tab"], b.card()["go_on"]) == (None, None)


def test_a_session_that_perhaps_works_leaves_an_unsplit_project_neither_alone_nor_split(b):
    drives(b, "launch")
    put(b, parts=[], updated=72 * HOUR)
    someone(b, "weak", "idle")
    assert (b.card()["unsplit"], b.card()["start"], [x["name"] for x in b.card()["there"]]) == ("maybe", False, ["session 1"])


def test_without_reading_transcripts_a_session_seen_on_a_task_works_on_it(b):
    put(b, updated=72 * HOUR)
    someone(b, "weak", "busy")
    object.__setattr__(b.app.cfg, "projects_recognise", False)
    assert (b.card()["at_work"], b.card()["band"], b.card()["there"]) == (True, "now", [])


@pytest.mark.parametrize("command, at_it", [("python3 scripts/task.py part export a building", True), ("python3 scripts/task.py parts export", False)])
def test_a_coordinator_started_by_hand_is_known_without_work_through(c, command, at_it):
    b = c.b
    drives(b, "launch")
    put(b, parts=[part("a")], updated=72 * HOUR)
    path = c.session(1, [5], prompt="Take over the project export and go on", status="busy")
    c.scan()
    # at work and tied to nothing: it may be the coordinator, so nothing is started beside it
    assert b.card()["go_on"] is None and [x["name"] for x in b.card()["unseen"]] == ["work 1"] and b.app.session_tasks() == {}
    add(path, uses("Bash", command=command))
    c.scan()
    card = b.card()
    assert (card["at_work"], card["band"], card["start"], bool(card["close"])) == ((True, "now", False, False) if at_it else (False, "resting", False, True))
    assert b.app.session_tasks() == {}
    assert [x["name"] for x in card["there"]] == ([] if at_it else ["work 1"])
    assert refused(lambda: b.world.act("coordinator_start", slug="export")).code == "coordinator_there"
    b.app.store.refuse_session(SID.format(1), "export")
    assert b.card()["go_on"] == {"how": "start"}                                    # "Not this task"
    b.app.store.unrefuse_session(SID.format(1), "export")
    add(path, *[uses("Bash", command="ls")] * rec.RECENT)
    c.scan()
    # a mention ends with time, work does not: a long run does not name its task again and again
    assert b.card()["go_on"] is None and b.card()["at_work"] is at_it            # still at work, so it may still be it


def test_a_session_is_at_the_task_it_worked_on_last_and_may_go_back_to_any_other(c):
    b = c.b
    drives(b, "launch")
    for slug in ("one", "two"):
        put(b, slug, parts=[part("a")], updated=72 * HOUR)
    note = lambda slug: uses("Bash", command=f"python3 scripts/task.py note {slug} -- x")       # noqa: E731
    path = c.session(1, [5], status="busy")
    add(path, *[note("two")] * 20, note("one"))
    names = lambda slug: ([x["name"] for x in b.card(slug)["there"]], b.card(slug)["at_work"], b.card(slug)["go_on"], [x["name"] for x in b.card(slug)["close"]["there"]] if b.card(slug)["close"] else None)      # noqa: E731
    beside, at_it = (["work 1"], False, None, ["work 1"]), ([], True, None, None)
    c.scan()
    assert (names("one"), names("two")) == (at_it, beside)
    add(path, uses("Read", file_path="work/tasks/two/STATUS.md"))       # named, and often before: it is at it again
    c.scan()
    assert (names("one"), names("two")) == (beside, at_it)
    b.world.act("session_link", session=SID.format(1), slug="one")
    assert (names("one"), names("two")) == (at_it, beside)              # a link does not undo what it did
    for slug in ("one", "two"):
        assert refused(lambda: b.world.act("coordinator_start", slug=slug)).code == "coordinator_there"


@pytest.mark.parametrize("how", ["weak", "strong", "earlier", "hand"])
def test_not_this_task_frees_the_start_and_is_taken_back(c, how):
    b, sid = c.b, SID.format(1)
    drives(b, "launch")
    put(b, parts=[part("a")], updated=72 * HOUR)
    put(b, "other", parts=[part("a")], updated=72 * HOUR)
    path = c.session(1, [5])
    if how == "hand":
        b.app.store.link_session(sid, "export", "s", "/x", "hand")
    else:
        add(path, uses("Read" if how == "weak" else "Edit", file_path="work/tasks/export/STATUS.md"))
    if how == "earlier":
        add(path, uses("Edit", file_path="work/tasks/other/STATUS.md"))
    c.scan()
    assert b.card()["go_on"] is None and [x["sid"] for x in b.card()["there"]] == [sid]
    res = b.world.act("session_unlink", session=sid, slug="export")
    assert res["session"] == {"sid": sid, "refused": "export"} and b.card()["go_on"] == {"how": "start"} and b.card()["there"] == []
    assert refused(lambda: b.world.act("session_unlink", session=sid, slug="export")).code == "stale_row"
    [undo] = res["undo"]
    assert undo["undo"]["verb"] == ("session_link" if how == "hand" else "session_unrefuse")
    assert b.world.act(undo["undo"]["verb"], **undo["undo"]["args"])["ok"]
    assert b.card()["go_on"] is None and [x["sid"] for x in b.card()["there"]] == [sid]
    if how != "hand":
        assert refused(lambda: b.world.act("session_unrefuse", session=sid, slug="export")).code == "stale_row"


def test_not_this_task_for_one_leaves_the_link_to_another(c):
    b, sid = c.b, SID.format(1)
    for slug in ("one", "two"):
        put(b, slug, parts=[part("a")], updated=72 * HOUR)
    add(c.session(1, [5]), uses("Edit", file_path="work/tasks/two/STATUS.md"))
    b.app.store.link_session(sid, "one", "s", "/x", "hand")
    c.scan()
    b.world.act("session_unlink", session=sid, slug="two")
    assert b.app.store.session_links()[sid]["task"] == "one" and b.card("two")["there"] == []
    assert refused(lambda: b.world.act("session_unlink", session=sid, slug="demo-task")).code == "stale_row"


def test_a_file_left_behind_whose_number_is_another_programs_is_no_session(c, monkeypatch):
    from lib.bridge_cockpit import sessions as sess
    c.session(1, every(90, 0), status="busy")
    began = {"ms": None}
    c.b.app.sessions.began = lambda pid: began["ms"]
    start = NOW - 300 * MIN
    for ms, there in ((None, True), (start - 5000, True), (start + 60_000, True), (start + 60_001, False)):
        began["ms"] = ms
        assert (c.scan()[0] == ["work 1"]) is there, ms
    mine = sess.process_began(os.getpid())
    if sys.platform in ("darwin", "linux"):
        assert mine is not None and 0 <= time.time() * 1000 - mine < 24 * HOUR
    for said in (None, (1, ""), (1, "odd")):
        monkeypatch.setattr(sess, "look", lambda pid: said)
        assert sess.process_began(1) is None


def test_a_missing_status_says_that_it_is_why_there_is_no_close(b):
    path = put(b, updated=72 * HOUR)
    assert b.card()["no_close"] is None
    path.write_text(path.read_text(encoding="utf-8").replace("status: doing\n", ""), encoding="utf-8")
    assert (b.card()["band"], b.card()["close"], b.card()["no_close"]) == ("finished", None, "status")


def test_nothing_starts_or_closes_until_every_live_session_was_read(c, monkeypatch):
    b = c.b
    drives(b, "launch")
    put(b, updated=72 * HOUR)
    put(b, "other", parts=[part("a", "decision")], updated=72 * HOUR)
    b.items = [question(task="other", key="delegate:other:a:merge")]
    c.session(1, every(90, 0, 1), subs=[every(90, 0, 1)])
    c.session(2, every(90, 0, 1))
    monkeypatch.setattr(rec, "READ_MAX", 9000)
    c.scan()
    assert b.view()["sources"]["read"] is False and b.card()["close"] is None and b.card("other")["go_on"] is None
    assert b.view()["questions"][0]["yes"]["do"] == "approve"
    poll, b.app.tabs.poll = b.app.tabs.poll, lambda *a, **k: None       # it would read on
    assert refused(lambda: b.world.act("coordinator_start", slug="other")).code == "coordinator_there"
    b.app.tabs.poll = poll
    for _ in range(9):
        c.scan()
        if b.view()["sources"]["read"]:
            break
    assert b.card()["close"] and b.card("other")["go_on"] == {"how": "start"} and b.view()["questions"][0]["yes"]["do"] == "start"
    sub = b.page.recognised.files[SID.format(1)][str(c.file(1, "agent-a0"))]
    assert sub.stamp is None                                            # who is at what is known before the agents were read


def test_a_session_without_a_transcript_or_with_a_locked_one_holds_nothing_up(c):
    put(c.b, updated=72 * HOUR)
    c.session(1, [5]).unlink()
    path = c.session(2, [5])
    path.chmod(0)
    c.scan()
    path.chmod(0o600)
    sources = c.b.view()["sources"]
    assert (sources["read"], sources["reading"], sources["unread"]) == (False, False, 1) and c.b.card()["close"]
    c.scan()
    assert (c.b.view()["sources"]["read"], c.b.view()["sources"]["unread"]) == (True, 0)


def test_a_transcript_is_through_only_at_its_end(c, monkeypatch):
    path = c.session(1, every(90, 0, 1))
    monkeypatch.setattr(rec, "READ_MAX", 2000)
    c.scan()
    assert c.b.page.recognised.through(SID.format(1)) is False and c.b.page.recognised.through(SID.format(9)) is False
    monkeypatch.setattr(rec, "READ_MAX", 10 ** 7)
    c.scan()
    assert c.b.page.recognised.through(SID.format(1)) is True
    path.unlink()
    c.scan()
    assert c.b.page.recognised.through(SID.format(1)) is False


def test_a_yes_looks_once_more_before_it_starts_an_agent(b):
    drives(b, "launch")
    put(b, parts=[part("a", "decision")], updated=0)
    b.items = [question(key="delegate:export:a:merge")]
    b.sessions()
    assert b.view()["questions"][0]["yes"] == {"do": "start"}
    started = []
    b.app.actions.launch = lambda *a, **k: started.append(1) or "started"
    b.app.actions.entries = lambda keys: [{"row": {"key": keys[0], "title": "x", "inbox_id": b.items[0]["id"], "task": "export", "gate": "your-yes"}, "out": {}, "tab": None}]
    b.world.runner.handlers["inbox.approve"] = lambda argv: RunResult(True, 0, "", "", 1)
    b.app.tabs.poll = lambda *a, **k: b.app.store.link_session(SID.format(1), "export", "s", "/x", "hand")      # it came since
    b.app.sessions.last = [session(1)]
    assert b.world.act("do_it", keys=[f"inbox:{b.items[0]['id']}"], yes=True, said="start")["yes_did"] == "approve" and started == []


def test_a_start_that_did_not_see_the_note_is_refused(b):
    drives(b, "launch")
    path = put(b, parts=[part("a")], updated=72 * HOUR)
    b.sessions()
    start = lambda saw: b.world.act("coordinator_start", slug="export", saw=saw)       # noqa: E731
    path.write_text(path.read_text(encoding="utf-8").replace("status:", "next: {what: Not before Friday}\nstatus:", 1), encoding="utf-8")
    for saw in ("", "Go on"):
        error = refused(lambda: start(saw))
        assert error.code == "point_moved" and "started" in error.message and b.world.runner.of("workplace.launch") == []
    assert start("Not before Friday")["ok"] and len(b.world.runner.of("workplace.launch")) == 1


# ------------------------------------------------------------ what closing would leave behind

def test_the_open_steps_are_counted_and_the_untouched_template_line_is_not(b):
    put(b, parts=[part("a", "done"), part("b"), part("c", "dropped")], updated=0,
        steps=["- [ ] First step", "- [ ] Ask Kim", "  - [ ] nested", "- [x] gone", "```", "- [ ] an example", "## Next", "```", "- [ ] last",
               "## Notes", "- [ ] somewhere else"])
    b.items = [question(1, kind="fyi"), question(2, state="deferred"), question(3, state="waiting"), question(4, state="done"), question(5, task="other")]
    close = b.card()["close"]
    assert {k: v for k, v in close.items() if k != "saw"} == {
        "steps": ["Ask Kim", "nested", "last"], "steps_more": 0, "items": [{"id": b.items[n]["id"], "summary": "Merge the export?"} for n in range(3)],
        "items_more": 0, "parts": ["b"], "pulls": [], "unread": False, "next": None, "there": []}


def test_a_long_list_is_cut_and_its_mark_covers_all_of_it(b):
    steps = [f"- [ ] {n} " + "x" * 300 for n in range(12)]
    put(b, updated=0, steps=steps)
    b.items = [question(n, kind="fyi", id=f"20261009-09{n}-item-aaaa", summary="y" * 300) for n in range(10, 21)]
    close = b.card()["close"]
    assert ([len(close[k]) for k in ("steps", "items")], close["steps_more"], close["items_more"]) == ([10, 10], 2, 1)
    assert {len(x) for x in close["steps"]} | {len(x["summary"]) for x in close["items"]} == {200}
    b.items[-1] = {**b.items[-1], "id": "20261009-0999-item-aaaa"}
    other = b.card()["close"]["saw"]
    assert other != close["saw"]
    put(b, updated=0, steps=[*steps[:-1], "- [ ] another"])
    assert b.card()["close"]["saw"] not in (other, close["saw"])


@pytest.fixture
def real(b):
    """A finished project in review; closing and reopening run the real task.py"""
    def run(argv):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "task.py"), *argv[2:]], capture_output=True, text=True, cwd=b.root)
        return RunResult(r.returncode == 0, r.returncode, r.stdout, r.stderr, 1)
    b.world.runner.handlers.update({"task.close": run, "task.reopen": run})
    put(b, status="review", updated=72 * HOUR)
    b.sessions()
    b.saw = lambda: b.card()["close"]["saw"]
    b.close = lambda saw: b.world.act("project_close", slug="export", saw=saw)
    b.closes = lambda: b.world.runner.of("task.close")
    return b


def test_a_click_closes_and_its_undo_gives_the_old_status_back(real):
    b = real
    before = (b.root / "work" / "tasks" / "export" / "STATUS.md").read_text(encoding="utf-8")
    res = b.close(b.saw())
    assert res["ok"] and b.view()["cards"] == [] and not (b.root / "work" / "tasks" / "export").exists()
    [undo] = res["undo"]
    assert undo["undo"]["verb"] == "task_reopen" and undo["undo"]["args"]["as"] == "review"
    assert b.world.act("task_reopen", **undo["undo"]["args"])["ok"]
    after = (b.root / "work" / "tasks" / "export" / "STATUS.md").read_text(encoding="utf-8")
    days = [[x.replace('"', "") for x in text.splitlines() if x.startswith("last_updated")] for text in (before, after)]
    assert "status: review" in after and days[0] == days[1]
    assert b.card()["band"] == "finished"


@pytest.mark.parametrize("status", ["doing", "backlog", "review", "blocked", "in_review", "Waiting"])
def test_the_undo_gives_back_the_very_status(real, status):
    b = real
    path = put(b, status=status, updated=72 * HOUR)
    before = path.read_text(encoding="utf-8").replace('"2', "2").replace('"\n', "\n")
    [undo] = b.close(b.saw())["undo"]
    assert b.world.act("task_reopen", **undo["undo"]["args"])["ok"]
    assert path.read_text(encoding="utf-8").replace('"2', "2").replace('"\n', "\n").split("## Notes")[0].strip() == before.strip()


def test_a_session_that_only_looked_at_it_is_named_where_something_is_open_and_never_holds_up_a_finished_one(real):
    b = real
    def looks(n):
        b.app.infer_on = lambda: True
        b.app.sessions.seen_state = lambda: {SID.format(i): {"task": "export", "since_ms": 1} for i in range(1, n + 1)}
        b.page.recognised.through, b.page.recognised.strong = (lambda sid: True), (lambda sid: [])
        b.sessions(*[session(i) for i in range(1, n + 1)])
    looks(0)
    done = b.saw()
    put(b, parts=[*DONE, part("more")], status="review", updated=72 * HOUR)
    opened = b.saw()
    looks(1)
    assert b.card()["close"]["there"] == [{"id": "s1", "name": "session 1"}]
    assert refused(lambda: b.close(opened)).code == "point_moved" and b.closes() == []
    opened = b.saw()
    b.sessions(session(1, status="idle"))
    assert b.saw() == opened                                            # whether it types right now changes nothing
    put(b, status="review", updated=72 * HOUR)
    looks(2)
    assert b.close(done)["ok"]


def test_what_cannot_be_read_is_said_or_not_closed(real):
    b = real
    path = put(b, parts=[{"id": "a", "what": "x", "state": "over"}], updated=72 * HOUR)
    assert b.card()["close"]["unread"] is True and b.card()["close"]["parts"] == []
    text = path.read_text(encoding="utf-8")
    for status in ("status: doing\nwhat: a: b: c", "", "status: 7"):
        broken = text.replace("status: doing", status)
        path.write_text(broken, encoding="utf-8")
        assert b.card()["close"] is None
        assert refused(lambda: b.close("0" * 16)).code == "point_moved" and b.closes() == []


def test_a_task_that_shares_its_name_with_a_stream_says_why_it_stays(real):
    b = real
    put(b, kind="streams", updated=72 * HOUR)
    saw = next(c for c in b.view()["cards"] if not c["stream"])["close"]["saw"]
    error = refused(lambda: b.close(saw))
    assert (error.status, error.code) == (409, "same_name") and "stream has the same name" in error.message and b.closes() == []


def test_the_note_of_what_comes_next_is_something_open(real):
    b = real
    saw, path = b.saw(), b.root / "work" / "tasks" / "export" / "STATUS.md"
    path.write_text(path.read_text(encoding="utf-8").replace("status:", "next: {what: Tell Kim}\nstatus:", 1), encoding="utf-8")
    assert b.card()["close"]["next"] == "Tell Kim" and b.card()["band"] == "finished"
    assert refused(lambda: b.close(saw)).code == "point_moved"


def test_a_double_click_closes_once(real):
    b, saw = real, real.saw()
    assert b.close(saw)["ok"]
    assert refused(lambda: b.close(saw)).code == "point_moved" and len(b.closes()) == 1


@pytest.mark.parametrize("since", ["question", "note", "step", "part", "status", "work", "inbox", "pull"])
def test_what_came_up_since_the_page_was_drawn_refuses_the_click(real, since):
    b, more = real, {"status": "review", "updated": 72 * HOUR}
    if since == "pull":
        put(b, parts=[part("a", "done", pr="acme/app#1")], **more)
        b.items = []
    saw = b.saw()
    if since in ("question", "note"):
        b.items = [question(kind="question" if since == "question" else "fyi")]
    elif since == "step":
        put(b, steps=["- [ ] Tell Kim"], **more)
    elif since == "part":
        put(b, parts=[*DONE, part("more")], **more)
    elif since == "status":
        put(b, status="doing", updated=72 * HOUR)
    elif since == "work":
        b.app.store.link_session(SID.format(1), "export", "s", "/x", "hand")
        def poll(*a, **k):                                              # only a new look at the sessions shows it
            b.app.sessions.last = [session(1)]
        b.app.tabs.poll = poll
    elif since == "inbox":
        b.items = None
    else:
        b.page.pulls = {"acme/app#1": {"at": NOW, "state": "open", "ci": None, "read": NOW}}
    error = refused(lambda: b.close(saw))
    assert (error.status, error.code) == (409, "point_moved") and b.closes() == []
    assert (b.root / "work" / "tasks" / "export" / "STATUS.md").is_file()


def test_a_stream_and_a_task_without_parts_are_not_closed_here(real):
    put(real, "upkeep", kind="streams", updated=72 * HOUR)
    for slug in ("upkeep", "demo-task", "nowhere"):
        assert refused(lambda: real.world.act("project_close", slug=slug, saw="0" * 16)).code == "point_moved"
    assert real.closes() == []


# ------------------------------------------------------------ work recognised from the transcripts

class Claude:
    """Claude Code's own folder: live sessions, each with its transcript and those of its sub-agents"""

    def __init__(self, b, base: Path):
        self.b, self.base, self.n = b, base, 0
        (base / "sessions").mkdir(parents=True)
        b.app.sessions.base, b.app.sessions.alive = base, lambda pid: True
        b.app.sessions.env_of = lambda pid: (None, None)

    def file(self, n, sub=None, cwd=None) -> Path:
        path = self.base / "projects" / project_slug(str(cwd or self.b.root)) / f"{SID.format(n)}.jsonl"
        path = path.with_suffix("") / "subagents" / f"{sub}.jsonl" if sub else path
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def write(self, path, minutes, prompt=None, quiet=0):
        """An event at each of these minutes before now, the first one the prompt; last written `quiet` minutes ago"""
        rows = [{"type": "assistant", "timestamp": stamp(NOW - m * MIN), "message": {"content": []}} for m in minutes]
        if prompt is not None:
            rows.insert(0, {"type": "user", "message": {"content": prompt}})
        with path.open("a", encoding="utf-8") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in rows))
        return at(path, NOW - quiet * MIN)

    def session(self, n=1, minutes=(), prompt="Build the yearly export", subs=(), status="idle", quiet=0, cwd=None):
        (self.base / "sessions" / f"{n}.json").write_text(json.dumps(
            {"pid": n, "sessionId": SID.format(n), "cwd": str(cwd or self.b.root), "startedAt": int(NOW - 300 * MIN), "status": status, "name": f"work {n}"}), encoding="utf-8")
        path = self.write(self.file(n, cwd=cwd), minutes, prompt, quiet)
        for i, more in enumerate(subs):
            self.write(self.file(n, f"agent-a{i}", cwd), more, "Do a part", max(quiet, 5))
        return path

    def scan(self):
        self.b.app.sessions.refresh([], self.b.world.clock.now, None)
        self.b.page.on_sessions()
        view = self.b.view()
        return [x["name"] for x in view["seen"]], [x["name"] for x in view["also"]]


def stamp(ms: float) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def every(start, end, step=5):
    """Minutes before now, from `start` down to `end`"""
    return list(range(start, end - 1, -step))


@pytest.fixture
def c(b, tmp_path):
    return Claude(b, tmp_path / "claude")


def test_an_hour_alone_or_twenty_minutes_with_two_agents_is_work(c):
    c.session(1, every(60, 0))
    c.session(2, every(59, 4))
    c.session(3, every(20, 0), subs=[[10], [5]])
    c.session(4, every(20, 5), subs=[[10], [5]])
    c.session(5, every(55, 0), subs=[[10]])
    assert c.scan()[0] == ["work 1", "work 3"]
    [one, three] = c.b.view()["seen"]
    assert (one["active_min"], three["active_min"], one["goal"], one["task"], one["tab"], one["workspace"]) == (60, 20, "Build the yearly export", None, None, None)
    assert set(one) == {"id", "sid", "name", "workspace", "project", "tab", "agents", "running", "more_agents", "active_min", "started_ms",
                        "quiet_since_ms", "band", "task", "goal", "tab_asks"}
    assert one["started_ms"] == int(NOW - 300 * MIN) and c.b.page.state()["on"] is True


def test_only_gaps_up_to_ten_minutes_count_and_what_overlaps_counts_once(c):
    c.session(1, [100, 90, 79, 70], subs=[[95, 85], [79, 69]])
    c.scan()
    known = c.b.page.recognised.of(SID.format(1))
    assert known == {"agents": 2, "active_ms": 31 * MIN, "goal": "Build the yearly export", "big": True, "title": None, "headless": False}    # 100 to 69, the eleven bridged by an agent
    c.session(2, [100, 90, 79, 70])
    c.scan()
    assert c.b.page.recognised.of(SID.format(2))["active_ms"] == 19 * MIN


def test_the_agents_own_transcripts_are_no_sub_agents(c):
    c.session(1, every(20, 0), subs=[[10]])
    c.write(c.file(1, "agent-acompact-0a1b"), [5])
    assert c.scan()[0] == []


@pytest.mark.parametrize("prompt, routine", [
    ("<command-message>briefing</command-message>\n<command-name>/briefing</command-name>", True), ("/briefing work", True),
    ("/briefings", False), ("Tell me about /briefing", False), ("/delegate build it", False)])
def test_a_routine_is_no_work_however_long_it_runs(c, prompt, routine):
    c.session(1, every(120, 0), prompt, status="busy")
    assert c.scan() == (([], ["work 1"]) if routine else (["work 1"], []))


def test_the_list_of_routines_is_the_configs(tmp_path):
    routine = lambda value: load_web_config(tmp_path, {"cockpit": {"projects": value}})       # noqa: E731
    assert load_web_config(tmp_path, {}).projects_routine == ("briefing", "debrief", "doc-system", "archive", "checkup", "inbox", "calendar")
    assert routine({"routine": ["/standup", "standup", "x y"]}).projects_routine == ("standup",)
    assert routine({"routine": []}).projects_routine == ()
    assert [len(routine(v).config_warnings) for v in ({"routine": ["ok"]}, {"routine": ["x y"]}, {"routine": "a"}, {"other": 1}, 7, {"recognise": "no"}, {"recognise": False})] == [0, 1, 1, 1, 1, 1, 0]
    assert [routine(v).projects_recognise for v in ({}, 7, {"recognise": "no"}, {"recognise": False}, {"routine": 7, "recognise": False})] == [True, True, True, False, False]
    first = [(None, rec.prompt_of({"type": "user", "message": {"content": "/standup"}}))]
    assert rec.Recogniser(("standup",)).is_routine(first) and not rec.Recogniser().is_routine(first)


def test_the_config_reaches_the_page(tmp_path):
    w = World(tmp_path, "cockpit:\n  enabled: true\n  projects:\n    routine: [standup]\n")
    assert w.app.delegations.recognised.routine == {"standup"}
    w.close()


def test_every_start_of_an_inbox_tab_is_a_routine_and_a_task_tab_is_none():
    first = lambda kind, mode, note: [(None, rec.prompt_of({"type": "user", "message": {"content": workplace.launch_prompt(      # noqa: E731
        kind, mode, "20261009-0911-merge-the-export-aaa1" if kind == "inbox" else "export", "work/tasks/export/STATUS.md", start_note=note)}}))]
    for note in (False, True):
        for mode in ("go", "report", "context"):
            assert rec.Recogniser().is_routine(first("inbox", mode, note)), (mode, note)
            assert not rec.Recogniser().is_routine(first("task", mode, note)), (mode, note)
            assert mode == "context" or rec.goal_of(first("task", mode, note)) == "", (mode, note)       # a program wrote it
    assert rec.goal_of(first("task", "delegate", False)) == ""


def test_a_prompt_is_what_the_person_wrote(c):
    prompt = lambda content, **more: rec.prompt_of({"type": "user", "message": {"content": content}, **more})     # noqa: E731
    assert prompt([{"type": "text", "text": "Hi <system-reminder>not hers</system-reminder>"}, {"type": "image"}])[0] == "Hi"
    assert len(prompt("word " * 400)[0]) <= 600
    for content, more in (("<command-name>/clear</command-name>", {}), ("x", {"isMeta": True}), ("x", {"isSidechain": True}), ([{"type": "tool_result"}], {}), (7, {})):
        assert prompt(content, **more) is None, content
    assert prompt("x", origin={"kind": "human"}) and prompt("x", origin=None) and prompt("x", origin={})
    for kind in ("task-notification", "schedule"):
        assert prompt("<task-notification>The agent built the export</task-notification>", origin={"kind": kind}) is None


def test_a_sub_agents_report_is_neither_the_goal_nor_a_routine(c):
    path = c.session(1, prompt=None)
    machine = {"origin": {"kind": "task-notification"}}
    add(path, {"type": "user", "message": {"content": "/briefing of the agent that built it"}, **machine}, {"type": "user", "message": {"content": "The agent built the whole export"}, **machine},
        {"type": "user", "message": {"content": "Build the yearly export"}, "origin": {"kind": "human"}})
    c.write(path, every(90, 0))
    assert c.scan()[0] == ["work 1"] and c.b.view()["seen"][0]["goal"] == "Build the yearly export"


def test_work_leaves_when_it_is_quiet_for_long_or_its_session_ends(c):
    path = c.session(1, every(90, 0))
    band = lambda quiet: (at(path, NOW - quiet), c.scan(), [(x["band"], x["quiet_since_ms"]) for x in c.b.view()["seen"]])[2]      # noqa: E731
    assert (dg.NOW_MS, dg.GONE_MS) == (30 * MIN, 12 * HOUR)
    assert band(30 * MIN - 1000) == [("now", int(NOW - 30 * MIN + 1000))]
    assert band(30 * MIN) == [("resting", int(NOW - 30 * MIN))]
    assert band(12 * HOUR) == [("resting", int(NOW - 12 * HOUR))]
    assert band(12 * HOUR + 1000) == []
    c.session(1, status="busy", prompt=None)
    at(path, NOW - 13 * HOUR)
    c.scan()
    assert [(x["band"], x["quiet_since_ms"]) for x in c.b.view()["seen"]] == [("now", None)]
    (c.base / "sessions" / "1.json").unlink()
    assert c.scan() == ([], []) and c.b.page.recognised.files == {}


def test_what_was_work_once_stays_work(c):
    path = c.session(1, every(90, 0))
    assert c.scan()[0] == ["work 1"]
    path.unlink()
    c.session(1, [5], prompt="Something else")
    assert c.scan()[0] == ["work 1"] and c.b.view()["seen"][0]["active_min"] == 0


def test_a_session_of_another_bridge_shows_nowhere(c, tmp_path):
    other = tmp_path / "other"
    (other / "work" / "tasks").mkdir(parents=True)
    c.session(1, every(90, 0), cwd=other, status="busy")
    c.session(2, every(90, 0), "/briefing", cwd=other, status="busy")
    assert c.scan() == ([], []) and c.b.page.recognised.files == {}


def test_a_card_the_control_tab_and_a_task_without_parts(c):
    b = c.b
    put(b, parts=[part("a")], updated=0)
    for n in (1, 2, 3):
        c.session(n, every(90, 0), status="busy")
    b.app.store.link_session(SID.format(1), "export", "s", "/x", "hand")
    b.app.store.link_session(SID.format(2), "demo-task", "s", "/x", "hand")
    c.scan()
    control = next(x for x in b.app.sessions.last if x["sid"] == SID.format(3))
    control["tab"] = {"ref": "surface:3", "name": "Control", "workspace": "Control", "state": "working", "is_control": True}
    b.page.on_sessions()
    view = b.view()
    assert [(x["name"], x["task"]) for x in view["seen"]] == [("work 2", {"slug": "demo-task", "title": "Demo task", "stream": False})]
    assert view["also"] == [] and [x["at_work"] for x in view["cards"]] == [True]
    b.page.recognised.files = {}
    b.page.on_sessions()
    assert set(b.page.recognised.files) == {SID.format(1), SID.format(2)}       # not the control tab's


def test_what_is_small_stands_in_also_only_while_it_works(c):
    c.session(1, [5], status="busy")
    c.session(2, [5])
    c.session(3, [5], subs=[[1]], quiet=60)
    at(c.file(3, "agent-a0"), NOW)
    assert c.scan() == ([], ["work 1", "work 3"])
    assert set(c.b.view()["also"][0]) == {"id", "sid", "name", "workspace", "tab"} and c.b.page.state()["on"] is False


def test_not_a_project_holds_for_that_session_and_is_taken_back(c):
    b, sid = c.b, SID.format(1)
    c.session(1, every(90, 0), status="busy")
    c.scan()
    res = b.world.act("work_hide", session=sid)
    assert res["ok"] and c.scan() == ([], ["work 1"]) and WebStore(b.world.state, b.world.clock).work_hidden() == {sid: int(NOW)}
    c.session(1, prompt=None)
    assert c.scan() == ([], [])
    [undo] = res["undo"]
    assert undo["undo"] == {"verb": "work_unhide", "args": {"session": sid}}
    assert b.world.act("work_unhide", session=sid)["ok"] and c.scan() == (["work 1"], [])
    assert refused(lambda: b.world.act("work_unhide", session=sid)).code == "stale_row"
    assert refused(lambda: b.world.act("work_hide", session=SID.format(9))).code == "stale_row"


def test_the_hidden_ones_are_bounded(tmp_path):
    tick = [0]
    store = WebStore(tmp_path, lambda: tick[0])
    for n in range(WORK_HIDDEN_MAX + 2):
        tick[0] = n
        store.hide_work(f"s{n}")
    assert len(store.work_hidden()) == WORK_HIDDEN_MAX and "s0" not in store.work_hidden() and f"s{WORK_HIDDEN_MAX + 1}" in store.work_hidden()


def test_the_verbs_are_the_owners_and_what_was_asked_is_never_logged(c):
    verbs = {"project_close", "work_hide", "work_unhide"}
    assert verbs <= access.OWNER_VERBS and not verbs & set(access.PERSON_VERBS) and {"work_hide", "work_unhide"} <= LOCAL_VERBS
    b = c.b
    c.session(1, every(90, 0), "Build the secret-goal")
    c.scan()
    b.world.act("work_hide", session=SID.format(1))
    b.world.act("work_unhide", session=SID.format(1))
    assert b.view()["seen"][0]["goal"] == "Build the secret-goal"
    assert all("secret-goal" not in p.read_text(encoding="utf-8", errors="replace") for p in b.world.state.rglob("*") if p.is_file())
    assert "secret-goal" not in json.dumps(b.app.state_payload()) + json.dumps(b.events)
    assert refused(lambda: b.app.actions.execute("work_hide", {"session": SID.format(1)}, viewer="kim")).status == 403


def test_a_growing_transcript_does_not_tell_every_page_every_time(c):
    path = at(c.session(1, every(90, 0)), NOW - 30_000)
    c.scan()
    c.b.events.clear()
    at(path, NOW - 20_000)
    c.scan()
    assert c.b.events == []


@pytest.mark.parametrize("prompts, goal", [
    (["test"], ""), (["test", "go on", "Build the yearly export"], "Build the yearly export"), (["/delegate build the yearly export of all"], "build the yearly export of all"),
    (["<command-message>delegate</command-message><command-name>/delegate</command-name><command-args>build the yearly export</command-args>"], "build the yearly export"),
    (["/delegate it", "Build the yearly export"], "Build the yearly export"), (["Hello", "/briefing the whole work of this week"], ""),
    (["<bash-input>ls -la /some/long/folder</bash-input>", "<pasted_content id=\"1\">a text of some length</pasted_content>"], ""),
    (["[Pasted text #1 +20 lines]", "https://example.org/a/long/address", "~/a/long/path/to/some/file.md", "```\nTraceback, line 4\n```"], ""),
    (["see https://example.org/a and build it"], "see https://example.org/a and build it"),
    (["ok"] * 10 + ["Build the yearly export"], "")])
def test_the_goal_is_the_first_prompt_that_says_something(c, prompts, goal):
    path = c.session(1, prompt=None)
    path.write_text("".join(json.dumps({"type": "user", "message": {"content": p}}) + "\n" for p in prompts), encoding="utf-8")
    c.write(path, every(90, 0))
    c.scan()
    assert c.b.view()["seen"][0]["goal"] == goal


@pytest.mark.parametrize("entrypoints, person", [(["sdk-cli"], False), (["sdk-py"], False), (["sdk-ts"], False), (["cli"], True), (["claude-desktop"], True), (["something-new"], True), ([], True), ([7], True),
                                                 (["sdk-cli", "cli"], True), (["cli", "sdk-cli"], True)])
def test_a_run_of_a_program_is_nobodys_work(c, entrypoints, person):
    rows = [{"type": "system", "entrypoint": x} for x in entrypoints]
    add(c.session(1, every(90, 0), status="busy"), *rows)
    add(c.session(2, [5], status="busy"), *rows)
    add(gone(c, 3, every(200, 60), quiet=60), *rows)
    at(c.file(3), NOW - 60 * MIN)
    assert c.scan() == ((["work 1"], ["work 2"]) if person else ([], []))
    assert len(ended(c)) == person


OPENED: list = []


def _heard(event, args):
    if event == "open" and str(args[0]).endswith(".jsonl") and OPENED:
        OPENED.append(args[0])


def test_the_switch_leaves_every_transcript_closed(tmp_path):
    b = Bridge(World(tmp_path, "cockpit:\n  enabled: true\n  projects:\n    recognise: false\n"))
    c = Claude(b, tmp_path / "claude")
    c.session(1, every(90, 0), status="busy")
    c.session(2, every(90, 0))
    gone(c, 3, every(200, 60), quiet=60)
    sys.addaudithook(_heard)
    try:
        for on in (False, True):
            object.__setattr__(b.app.cfg, "projects_recognise", on)
            OPENED[:] = ["listening"]
            found = c.scan()
            assert found == (([], ["work 1"]) if not on else (["work 1", "work 2"], [])) and len(b.view()["ended"]) == on
            assert (len(OPENED) > 1) is on
    finally:
        OPENED.clear()
        b.world.close()


# ------------------------------------------------------------ a tab that asks

def with_tab(b, n=1, task=None, state="waiting", status="idle", ask=None, idle=False):
    x = session(n, task, status=status)
    x["tab"]["state"] = state
    b.app.tabs.asks_now = lambda: {f"surface:{n}": ask} if ask else {}
    b.app.tabs.find = lambda ref: {"ref": ref, "state": state, "idle": idle}
    return x


def test_a_coordinator_at_a_dialog_for_a_day_still_stands_with_what_runs(b):
    put(b, updated=72 * HOUR)
    b.app.sessions.moved = {SID.format(1): NOW - 24 * HOUR}
    b.sessions(with_tab(b, task="export", state="needs-you"))
    card = b.card()
    assert (card["tab_asks"], card["band"], card["close"], card["at_work"], card["go_on"]) == (True, "now", None, False, None)
    assert b.page.state()["waiting"] == 1 and b.view()["questions"] == []
    b.items = [question()]
    b.view()
    assert b.page.state()["waiting"] == 1                               # its question is counted already
    b.items = [question(2, task="other")]
    b.view()
    assert b.page.state()["waiting"] == 1


def test_a_typed_question_asks_and_an_idle_prompt_does_not(b):
    put(b, parts=[part("a")], updated=72 * HOUR)
    for ask, idle, want in (({"asks": True}, False, True), ({"yes_no": True}, False, True), ({"options": [1]}, False, True), ({"draft": True}, False, False),
                            ({"text": "Done."}, False, False), (None, False, False), ({"asks": True}, True, False)):
        b.sessions(with_tab(b, task="export", ask=ask, idle=idle))
        assert (b.card()["tab_asks"], b.card()["band"]) == (want, "now" if want else "resting"), (ask, idle)
    b.sessions(with_tab(b, task="export", state="working", ask={"asks": True}))
    assert b.card()["tab_asks"] is False


def test_recognised_work_that_asks_never_leaves_while_its_session_lives(c):
    path = c.session(1, every(90, 0))
    at(path, NOW - 40 * HOUR)
    c.scan()
    c.b.app.sessions.last[0]["tab"] = with_tab(c.b, state="needs-you")["tab"]
    view = c.b.view()
    assert [(x["tab_asks"], x["band"]) for x in view["seen"]] == [(True, "now")] and view["ended"] == [] and c.b.page.state()["waiting"] == 1


# ------------------------------------------------------------ going on

def test_how_a_project_goes_on(b):
    drives(b, "launch")
    b.sessions()
    put(b, parts=[part("a", "building")], updated=72 * HOUR)
    assert (b.card()["go_on"], b.card()["start"]) == ({"how": "start"}, False)      # nobody is on what is being built
    put(b, updated=72 * HOUR)
    assert b.card()["go_on"] is None                                    # it is finished
    put(b, parts=[part("a")], updated=72 * HOUR)
    drives(b)
    assert b.card()["go_on"] is None
    drives(b, "launch")
    one, two = session(1, "export", status="idle"), with_tab(b, 2, "export")
    b.sessions(one, two)
    assert b.card()["go_on"] == {"how": "tab"} and b.card()["tab"]["ref"] == "surface:2"
    b.sessions(one)                                                     # its tab does not wait
    assert b.card()["go_on"] is None
    b.sessions(session(1, "export"), two)
    assert b.card()["go_on"] is None                                    # somebody is at work
    b.sessions(with_tab(b, 2, "export", ask={"asks": True}))
    assert b.card()["go_on"] is None


def test_the_step_a_task_names_itself(b):
    path = put(b, parts=[part("a")], updated=0)
    assert b.card()["next_said"] is None
    text = path.read_text(encoding="utf-8")
    for line in ("next: {what: Ask   Kim}", "next: Ask Kim"):
        path.write_text(text.replace("status:", f"{line}\nstatus:", 1), encoding="utf-8")
        assert b.card()["next_said"] == "Ask Kim"
        at(path, NOW - 40 * HOUR)
        assert (b.card()["band"], b.card()["next_said"]) == ("resting", "Ask Kim")


# ------------------------------------------------------------ which session stands on a card

def uses(tool, minute=5, **given):
    return {"type": "assistant", "timestamp": stamp(NOW - minute * MIN), "message": {"content": [{"type": "tool_use", "name": tool, "input": given}]}}


def add(path, *rows):
    with path.open("a", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(r) + "\n" for r in rows))


def seen_on(b, slug, *ns):
    b.app.infer_on = lambda: True
    b.app.sessions.seen_state = lambda: {SID.format(n): {"task": slug, "since_ms": 1} for n in ns}


def test_five_sessions_that_only_read_a_status_are_not_on_its_card(c):
    b = c.b
    put(b, updated=72 * HOUR)
    for n in range(1, 6):
        add(c.session(n, every(90, 0) if n == 1 else [5], status="busy"), uses("Read", file_path=f"{b.root}/work/tasks/export/STATUS.md"),
            uses("Bash", command="python3 scripts/task.py parts export"))
    seen_on(b, "export", *range(1, 6))
    assert c.scan() == (["work 1"], ["work 2", "work 3", "work 4", "work 5"])
    assert (b.card()["at_work"], b.card()["band"], b.card()["there"], b.card()["close"]["there"]) == (False, "finished", [], [])
    put(b, parts=[part("a")], updated=72 * HOUR)
    assert b.card()["band"] == "resting" and [x["name"] for x in b.card()["there"]] == [x["name"] for x in b.card()["close"]["there"]] == [f"work {n}" for n in range(1, 6)]
    assert b.view()["seen"][0]["task"] == {"slug": "export", "title": "Export for app", "stream": False}
    assert b.app.session_tasks()[SID.format(2)]["task"] == "export"     # the other pages see it as before


@pytest.mark.parametrize("rows, on", [
    ([uses("Bash", command="python3 scripts/task.py note export -- done")], True),
    ([uses("Bash", command="python3 scripts/task.py note other -- see task:export")], False),
    ([uses("Edit", file_path="work/tasks/export/STATUS.md", old_string="a")], True),
    ([uses("Edit", file_path="/elsewhere/bridge/work/tasks/export/STATUS.md")] * 3, False),
    ([uses("Bash", command="cat x >> work/tasks/export/notes.md")], True), ([uses("Bash", command="sed -i '' s/a/b/ work/tasks/export/STATUS.md")], True),
    ([uses("Bash", command="cat work/tasks/export/STATUS.md > /dev/null")] * 2, False), ([uses("Bash", command="cat work/tasks/export/STATUS.md")] * 3, True),
    ([{"type": "user", "message": {"content": [{"type": "tool_result", "content": "task:export"}]}}] * 4, False)])
def test_who_wrote_to_a_task_or_named_it_three_times_works_on_it(c, rows, on):
    put(c.b, parts=[part("a")], updated=72 * HOUR)
    add(c.session(1, [5], status="busy"), *rows)
    seen_on(c.b, "export", 1)
    c.scan()
    assert c.b.card()["at_work"] is on and [x["name"] for x in c.b.view()["also"]] == ([] if on else ["work 1"])


# ------------------------------------------------------------ after the close, after the end

def close_task(b, slug, ago, closed=None):
    """The project as task.py close leaves it, that many ms ago"""
    folder = b.root / "work" / "done" / "2026-10" / slug
    folder.parent.mkdir(parents=True, exist_ok=True)
    (b.root / "work" / "tasks" / slug).rename(folder)
    (folder / "STATUS.md").write_text(f"---\nstatus: done\nclosed: {closed or day(NOW)}\n---\n\n# X\n", encoding="utf-8")
    at(folder / "STATUS.md", NOW - ago)


@pytest.mark.parametrize("how", ["hand", "seen"])
def test_the_session_of_a_project_closed_ten_minutes_ago_is_no_new_work(c, how):
    b = c.b
    put(b, updated=0)
    path = c.session(1, every(180, 0), subs=[every(100, 90), every(100, 90)], status="busy")
    if how == "hand":
        b.app.store.link_session(SID.format(1), "export", "s", "/x", "hand")
    else:
        add(path, uses("Edit", file_path="work/tasks/export/STATUS.md"))
        seen_on(b, "export", 1)
    assert c.scan() == ([], [])
    close_task(b, "export", 10 * MIN)
    b.app.sessions.seen_state = dict
    assert c.scan() == ([], ["work 1"])
    at(b.root / "work" / "done" / "2026-10" / "export" / "STATUS.md", NOW - 70 * MIN)
    b.page.closed.clear()
    assert c.scan() == (["work 1"], [])                                 # an hour of it came after the close
    [x] = b.view()["seen"]
    assert (x["active_min"], x["goal"]) == (70, "")                     # the old goal was the old project's


def test_the_agents_of_a_closed_project_do_not_count_for_what_comes_after(c):
    put(c.b, updated=0)
    c.b.app.store.link_session(SID.format(1), "export", "s", "/x", "hand")
    c.session(1, every(180, 0), subs=[every(100, 90), every(100, 90)])
    close_task(c.b, "export", 30 * MIN)
    assert c.scan()[0] == []                                            # half an hour, and both agents are older
    c.write(c.file(1, "agent-a8"), [20]), c.write(c.file(1, "agent-a9"), [10])
    assert c.scan()[0] == ["work 1"]


def test_a_pull_does_not_move_the_day_of_a_close(c):
    put(c.b, updated=0)
    c.b.app.store.link_session(SID.format(1), "export", "s", "/x", "hand")
    close_task(c.b, "export", 0, closed=day(NOW - 48 * HOUR))
    assert c.b.page.since(SID.format(1)) == dg.end_of_day(day(NOW - 48 * HOUR))


def gone(c, n, *args, **kw):
    path = c.session(n, *args, **kw)
    (c.base / "sessions" / f"{n}.json").unlink()
    first = path.read_text(encoding="utf-8")
    path.write_text(json.dumps({"type": "system", "cwd": str(kw.get("cwd") or c.b.root)}) + "\n" + first, encoding="utf-8")
    return at(path, NOW - kw.get("quiet", 0) * MIN)


def ended(c):
    c.b.page.look_ms = None         # as if a minute had passed since the last look
    return [x["name"] for x in c.b.view()["ended"]]


def test_a_session_that_ended_on_a_question_an_hour_ago_is_kept_in_sight(c):
    path = gone(c, 1, every(200, 60), quiet=60)
    add(path, {"type": "ai-title", "aiTitle": "Export, yearly"}, {"type": "assistant", "timestamp": stamp(NOW - 60 * MIN), "message": {"content": [{"type": "text", "text": "Shall I go on?"}]}})
    at(path, NOW - 60 * MIN)
    c.scan()
    c.b.page.look_ms = None
    assert c.b.view()["ended"] == [{"id": SID.format(1)[:8], "sid": SID.format(1), "name": "Export, yearly", "ended_ms": int(NOW - 60 * MIN), "task": None,
                                    "goal": "Build the yearly export"}]
    assert c.b.view()["seen"] == [] and c.b.view()["also"] == []
    add(path, {"type": "custom-title", "customTitle": "Mine"}, {"type": "ai-title", "aiTitle": "Not this"})
    assert ended(c) == ["Mine"]


def test_after_a_reboot_the_bigger_work_of_three_days_is_there_and_nothing_else(c, tmp_path):
    other = tmp_path / "other"
    (other / "work" / "tasks").mkdir(parents=True)
    gone(c, 1, every(200, 60), quiet=60)
    gone(c, 2, every(80, 60), quiet=60)                                 # small
    gone(c, 3, every(200, 60), "/briefing", quiet=60)
    gone(c, 4, every(200, 60), quiet=3 * 24 * 60 + 1)
    gone(c, 5, every(200, 60), quiet=3 * 24 * 60)
    gone(c, 6, every(200, 60), quiet=60, cwd=other)
    clash = gone(c, 7, every(200, 60), quiet=60)                        # a folder of the same name in there, another Bridge's
    clash.write_text(clash.read_text(encoding="utf-8").replace(json.dumps(str(c.b.root)), json.dumps(str(other))), encoding="utf-8")
    c.scan()
    ended(c)
    assert [x["sid"] for x in c.b.view()["ended"]] == [SID.format(1), SID.format(5)]
    assert SID.format(4) not in c.b.page.past                           # what is too old is not even read
    assert c.b.page.state()["on"] is False


def test_what_a_project_holds_or_held_is_not_offered_again(c):
    b = c.b
    put(b, "open-one", parts=[part("a")], updated=0)
    put(b, "over-one", updated=0)
    close_task(b, "over-one", 30 * MIN)
    for n, slug in ((1, "open-one"), (2, "over-one"), (3, "demo-task")):
        gone(c, n, every(200, 60), quiet=60)
        b.app.store.link_session(SID.format(n), slug, f"work {n}", "/x", "hand")
    for n, slug in ((4, "open-one"), (5, "over-one"), (6, "demo-task")):
        add(gone(c, n, every(200, 60), quiet=60), uses("Edit", 60, file_path=f"work/tasks/{slug}/STATUS.md"))
    c.scan()
    ended(c)
    assert {x["sid"]: x["task"]["slug"] for x in b.view()["ended"]} == {SID.format(3): "demo-task", SID.format(6): "demo-task"}


def test_a_live_session_quiet_for_long_has_ended_too_and_twenty_are_shown(c):
    at(c.session(1, every(90, 0)), NOW - 13 * HOUR)
    c.scan()
    assert [(x["name"], x["ended_ms"]) for x in c.b.view()["ended"]] == [("work 1", int(NOW - 13 * HOUR))]
    c.b.world.act("work_hide", session=SID.format(1))
    assert c.b.view()["ended"] == []
    c.b.page.past = {f"s{n}": {"moved": NOW - n, "cwd": "/x"} for n in range(30)}
    c.b.page.before.of = lambda sid, since=0: {"big": True, "goal": "", "title": sid, "headless": False}
    assert [x["name"] for x in c.b.view()["ended"]] == [f"s{n}" for n in range(dg.ENDED_MAX)] and dg.ENDED_MAX == 20


def test_ended_sessions_are_looked_for_only_when_a_page_asks_and_a_minute_apart(c):
    b, looks = c.b, []
    b.page.find_past = lambda now: looks.append(now) or {}
    b.page.look_ms = None
    b.page.on_sessions()
    assert looks == []
    b.view(), b.view()
    assert len(looks) == 1
    b.world.clock.now += dg.LOOK_GAP_MS
    b.view()
    assert len(looks) == 2


def test_the_page_says_while_ended_work_is_read_for_the_first_time(c):
    b, later = c.b, []
    b.page.looked_back, b.page.look_ms, b.page.start_thread = False, None, later.append
    assert b.view()["sources"]["ended"] is False
    b.events.clear()
    later.pop()()
    assert b.view()["sources"]["ended"] is True and [n for n, _ in b.events] == ["delegations"]       # also without any found
    b.world.clock.now += dg.LOOK_GAP_MS
    assert b.view()["sources"]["ended"] is True and len(later) == 1
    object.__setattr__(b.app.cfg, "projects_recognise", False)
    assert dg.Delegations(b.app).looked_back is True


def test_an_ended_session_can_be_hidden_or_kept_as_a_project(c):
    b = c.b
    drives(b, "launch")
    gone(c, 1, every(200, 60), quiet=60), gone(c, 2, every(200, 60), quiet=60)
    c.scan()
    assert len(ended(c)) == 2
    b.world.act("work_hide", session=SID.format(1))
    assert [x["sid"] for x in b.view()["ended"]] == [SID.format(2)]
    b.world.runner.handlers["task.new"] = lambda argv: (put(b, "build-it", parts=[], updated=0), RunResult(True, 0, "{}", "", 1))[1]
    b.app.delegations.start_thread = lambda run: run()
    res = b.world.act("project_new", form="form-0000-0001", goal="Build it", session=SID.format(2))
    assert res["ok"] and b.app.store.session_links()[SID.format(2)]["how"] == "hand" and b.world.runner.of("workplace.launch") == []
    slug = res["project"]["slug"]
    assert b.card(slug)["go_on"] == {"how": "start"} and b.view()["ended"] == []
    assert refused(lambda: b.world.act("project_new", form="form-0000-0002", goal="Another", session=SID.format(2))).status == 409


@pytest.mark.parametrize("tie, code", [("seen", None), ("hand", "stale_row"), ("tab", "stale_row"), ("closed", None), ("card", "stale_row"), ("weak", None)])
def test_which_session_can_become_a_project(c, tie, code):
    b, sid = c.b, SID.format(1)
    path = c.session(1, every(90, 0))
    put(b, parts=[part("a")], updated=0)
    if tie in ("hand", "tab"):
        b.app.store.link_session(sid, "demo-task", "s", "/x", tie)
    elif tie == "closed":
        b.app.store.link_session(sid, "over-one", "s", "/x", "hand")
    elif tie == "seen":
        add(path, uses("Edit", file_path="work/tasks/demo-task/STATUS.md"))
        seen_on(b, "demo-task", 1)
    else:
        add(path, uses("Edit" if tie == "card" else "Read", file_path="work/tasks/export/STATUS.md"))
        seen_on(b, "export", 1)
    c.scan()
    b.world.runner.handlers["task.new"] = lambda argv: (put(b, "build-it", parts=[], updated=0), RunResult(True, 0, "{}", "", 1))[1]
    make = lambda: b.world.act("project_new", form="form-0000-0001", goal="Build it", session=sid)       # noqa: E731
    if code:
        assert refused(make).code == code
    else:
        assert make()["ok"] and b.app.store.session_links()[sid]["task"] == "build-it"


# ------------------------------------------------------------ what the page does not cover

def test_beyond_counts_what_is_not_on_the_page(b):
    put(b, updated=0)
    for slug, kind, status in (("later", "tasks", "backlog"), ("care", "streams", "doing"), ("over", "tasks", "done")):
        folder = b.root / "work" / kind / slug
        folder.mkdir(parents=True)
        (folder / "STATUS.md").write_text(f"---\nstatus: {status}\n---\n\n# X\n", encoding="utf-8")
    b.items = [question(), question(2, task="other"), question(3, kind="draft", task=None), question(4, kind="fyi"), question(5, state="deferred"), question(6, task="other", state="approved")]
    b.app.bridges.state = lambda: [{"name": "Kim's Bridge", "path": "/x"}]
    assert b.view()["beyond"] == {"tasks": 3, "tasks_doing": 2, "inbox": 2, "closed": 0, "bridges": ["Kim's Bridge"]}      # demo-task is the third
    b.items = None
    assert b.view()["beyond"]["inbox"] is None


def test_questions_a_closed_project_left_behind_are_counted_apart(b):
    put(b, "gone", updated=0)
    put(b, "there", updated=0, status="done")
    ask = lambda n, task, **more: question(n, task=task, **{"from": dg.COORDINATOR, **more})      # noqa: E731
    b.items = [ask(1, "gone"), ask(2, "gone", kind="question"), ask(3, "gone", kind="draft"), ask(4, "gone", **{"from": "homebox"}), ask(5, "gone", state="done"), ask(6, "nowhere"), ask(7, None),
               ask(8, "demo-task")]
    assert b.view()["beyond"]["closed"] == 0
    close_task(b, "gone", 0)
    assert (b.view()["beyond"]["closed"], b.view()["beyond"]["inbox"]) == (2, 7)
    b.items = [ask(1, "there")]
    assert b.view()["beyond"]["closed"] == 1                            # done, and still in its folder
    b.items = None
    assert b.view()["beyond"]["closed"] is None


def test_the_names_of_the_other_bridges_are_read_only_when_a_page_asks(b):
    asked = []
    b.app.bridges.state = lambda: asked.append(1) or []
    b.page.on_sessions()
    b.page.state()
    b.page.update(tell=True)
    assert asked == [] and b.view()["beyond"]["bridges"] == [] and asked == [1]


def test_beyond_is_there_without_any_project(b):
    b.items = [question()]
    assert b.view()["beyond"] == {"tasks": 1, "tasks_doing": 1, "inbox": 1, "closed": 0, "bridges": []} and b.page.state() == {"on": False, "waiting": 0, "rev": 0}
    b.items = None
    assert b.view()["beyond"]["inbox"] is None


# ------------------------------------------------------------ reading on

def reads(path, file=None, room=rec.READ_MAX):
    file = file or rec.Transcript()
    return file, file.read(path, room, True)


def test_a_file_is_read_on_and_a_broken_or_unfinished_line_costs_nothing(c):
    path = c.session(1, [60, 55])
    file, took = reads(path)
    assert took == path.stat().st_size and reads(path, file)[1] == 0
    more = b'{"type": "assistant", "timestamp": broken\n[1, 2]\n\xff\xfe\n' + json.dumps({"type": "x", "timestamp": stamp(NOW - 50 * MIN)}).encode()
    with path.open("ab") as fh:
        fh.write(more)
    assert reads(path, file)[1] == len(more[:more.rindex(b"\n") + 1]) and file.spans == [[NOW - 60 * MIN, NOW - 55 * MIN]]
    with path.open("ab") as fh:
        fh.write(b"\n")
    assert 0 < reads(path, file)[1] < 100 and file.spans == [[NOW - 60 * MIN, NOW - 50 * MIN]]


def test_a_truncated_or_rewritten_file_is_read_anew(c):
    path = c.session(1, [60, 55, 50])
    file, _ = reads(path)
    whole = path.read_bytes()
    path.write_bytes(b"".join(whole.splitlines(True)[:2]))
    reads(path, file)
    assert file.spans == [[NOW - 60 * MIN, NOW - 60 * MIN]]
    start = path.read_bytes().replace(b"Build", b"Paint")               # the same length, another start
    path.write_bytes(start)
    at(path, NOW - 1)
    assert reads(path, file)[1] == len(start) and file.prompts[0][1][0] == "Paint the yearly export"
    other = whole.replace(b"Build the yearly export", b"Paint the yearly export").replace(stamp(NOW - 60 * MIN).encode(), stamp(NOW - 57 * MIN).encode()) + whole
    path.write_bytes(other)                                             # longer than before, in the same file
    at(path, NOW)
    assert reads(path, file)[1] == len(other) and file.prompts[0][1][0] == "Paint the yearly export"
    path.with_name("new").write_bytes(other)
    os.replace(path.with_name("new"), path)
    assert reads(path, file)[1] == len(other)                           # another file in its place


def test_a_long_file_cut_at_its_end_is_read_anew(c):
    path = c.session(1, every(100, 5))
    file, _ = reads(path)
    path.write_bytes(b"".join(path.read_bytes().splitlines(True)[:11]))     # its start is the same
    reads(path, file)
    assert file.spans == [[NOW - 100 * MIN, NOW - 55 * MIN]]


def test_one_scan_reads_no_more_than_its_share_and_the_next_goes_on(c, monkeypatch):
    c.session(1, every(90, 0, 1))
    monkeypatch.setattr(rec, "READ_MAX", 2000)
    seen = [c.scan()[0] for _ in range(8)]
    assert seen[0] == [] and seen[-1] == ["work 1"]


def test_a_long_transcript_is_read_once(tmp_path):
    path = tmp_path / "long.jsonl"
    row = json.dumps({"type": "user", "timestamp": stamp(NOW), "message": {"content": [{"type": "tool_result", "content": "x" * 4000}]}}) + "\n"
    path.write_text(row * 2000, encoding="utf-8")
    file, took = reads(path)
    assert took == path.stat().st_size
    with path.open("a", encoding="utf-8") as fh:
        fh.write(row)
    began = time.perf_counter()
    assert reads(path, file)[1] == len(row) and time.perf_counter() - began < 0.5


def test_a_long_line_gives_its_time_without_being_parsed(tmp_path, monkeypatch):
    path, parsed = tmp_path / "long.jsonl", []
    line = lambda m, **more: json.dumps({"type": "user", "timestamp": stamp(NOW - m * MIN), **more}, separators=(",", ":")) + "\n"      # noqa: E731
    picture = {"message": {"content": [{"type": "tool_result", "content": 'say "timestamp":"x" ' * 5000}]}}
    twice = {"message": {"content": [{"type": "tool_result", "content": "x" * rec.LONG}]}, "toolUseResult": {"timestamp": "2001-01-01T00:00:00Z"}}
    pasted = {"message": {"content": [{"type": "text", "text": "Build the yearly export"}, {"type": "image", "data": "x" * rec.LONG}]}}
    path.write_text(line(9, **pasted) + line(6, **picture) + line(3, **twice), encoding="utf-8")
    real = rec.json.loads
    monkeypatch.setattr(rec.json, "loads", lambda raw: parsed.append(len(raw)) or real(raw))
    file, _ = reads(path)
    assert file.spans == [[NOW - 9 * MIN, NOW - 3 * MIN]] and file.prompts[0][1][0] == "Build the yearly export"
    assert len(parsed) == 2                                             # not the picture


def test_a_look_back_leaves_out_the_agents_of_a_session_that_is_big_alone(c):
    gone(c, 1, every(200, 60), subs=[[100]], quiet=60), gone(c, 2, every(90, 65), subs=[every(90, 60), [70]], quiet=60)
    c.scan()
    assert {x["sid"] for x in (ended(c), c.b.view()["ended"])[1]} == {SID.format(1), SID.format(2)}
    at_ = lambda n: [f.at > 0 for f in c.b.page.before.files[SID.format(n)].values()]     # noqa: E731
    assert (at_(1), at_(2)) == ([True, False], [True, True, True])
