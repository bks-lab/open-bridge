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
from test_bridge_cockpit_delegations import SID, Bridge, at, drives, part, question, session  # noqa: E402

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
    assert b.card()["band"] == "finished" and b.card()["close"]["items"] == 1
    b.items = []
    b.sessions(session(1, "export"))
    assert b.card()["band"] == "now"
    b.sessions()
    b.page.moved.clear()
    put(b, parts=[part("plan", "done", pr="acme/app#1")], updated=72 * HOUR)
    b.pulls = {"acme/app#1": {"state": "open"}}
    b.view()
    assert b.kinds() == ["still_open"] and b.card()["band"] == "resting" and b.card()["close"]["pulls"] == 1


def test_a_silent_inbox_and_sessions_not_read_yet_are_unknown_and_not_none(b):
    put(b, updated=72 * HOUR)
    b.items = None
    assert b.card()["band"] == "resting" and b.card()["close"]["items"] is None
    b.items = []
    b.page.scanned = False
    assert b.card()["band"] == "resting"
    b.page.scanned = True
    assert b.card()["band"] == "finished"
    put(b, parts=[part("a", "decision")], updated=72 * HOUR)
    b.items = None
    assert b.card()["band"] == "now"                                    # its question may stand in there


def test_a_project_rests_after_a_day_without_a_move(b):
    path = put(b, parts=[part("a")])
    at(path, NOW - dg.REST_MS + 1)
    assert dg.REST_MS == 24 * HOUR and b.card()["band"] == "now"
    at(path, NOW - dg.REST_MS)
    assert b.card()["band"] == "resting" and b.card()["quiet_since_ms"] == int(NOW - dg.REST_MS)


def test_a_pull_that_writes_the_files_time_anew_wakes_nothing(b):
    put(b, parts=[part("a")], updated=72 * HOUR, wrote=0)
    midnight = dt.datetime.combine(dt.date.fromisoformat(day(NOW - 48 * HOUR)), dt.time()).timestamp() * 1000
    card = b.card()
    assert card["band"] == "resting" and card["quiet_since_ms"] == int(midnight)
    put(b, parts=[part("a")], updated=0, wrote=2 * HOUR)                # the file's own time is the nearer one
    assert b.card()["quiet_since_ms"] == int(NOW - 2 * HOUR)
    put(b, parts=[part("a")], updated=-96 * HOUR, wrote=-HOUR)          # a day and a time to come
    assert b.card()["quiet_since_ms"] == int(NOW)


def test_the_time_of_its_session_counts_and_none_while_it_works(b):
    put(b, parts=[part("a")], updated=72 * HOUR)
    b.sessions(session(1, "export", status="idle"))
    b.app.sessions.moved = {SID.format(1): NOW - 5 * HOUR}
    assert (b.card()["band"], b.card()["quiet_since_ms"]) == ("now", int(NOW - 5 * HOUR))
    b.sessions(session(1, "export"))
    assert (b.card()["band"], b.card()["quiet_since_ms"], b.card()["close"]) == ("now", None, None)
    b.sessions()                                                        # it ended: seen at work a moment ago
    assert b.card()["quiet_since_ms"] == int(NOW)


def test_a_coordinator_on_its_way_is_work(b):
    put(b, updated=72 * HOUR)
    b.page.start_begins("export")
    assert (b.card()["band"], b.card()["close"], b.card()["quiet_since_ms"]) == ("now", None, None)
    b.page.start_came("export", None)
    b.app.collector.hold(["export"])
    assert b.card()["band"] == "now"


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
    assert b.card()["start"] is False                                   # it moved today
    put(b, parts=[part("a")], updated=72 * HOUR)
    b.sessions(session(1, "export", status="idle"))
    assert b.card()["band"] == "resting" and b.card()["start"] is False
    b.app.store.session_links().clear()
    b.app.store.unlink_session(SID.format(1))
    b.sessions()
    drives(b)
    assert b.card()["start"] is False


# ------------------------------------------------------------ what closing would leave behind

def test_the_open_steps_are_counted_and_the_untouched_template_line_is_not(b):
    put(b, parts=[part("a", "done"), part("b"), part("c", "dropped")], updated=0,
        steps=["- [ ] First step", "- [ ] Ask Kim", "  - [ ] nested", "- [x] gone", "```", "- [ ] an example", "## Next", "```", "- [ ] last",
               "## Notes", "- [ ] somewhere else"])
    b.items = [question(1, kind="fyi"), question(2, state="deferred"), question(3, state="waiting"), question(4, state="done"), question(5, task="other")]
    close = b.card()["close"]
    assert {k: v for k, v in close.items() if k != "saw"} == {"steps": 3, "items": 3, "parts": 1, "pulls": 0}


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
        b.app.sessions.last = [session(1)]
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

    def session(self, n=1, minutes=(), prompt="Build the export", subs=(), status="idle", quiet=0, cwd=None):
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
    assert (one["active_min"], three["active_min"], one["goal"], one["task"], one["tab"], one["workspace"]) == (60, 20, "Build the export", None, None, None)
    assert set(one) == {"id", "sid", "name", "workspace", "project", "tab", "agents", "running", "more_agents", "active_min", "started_ms",
                        "quiet_since_ms", "band", "task", "goal"}
    assert one["started_ms"] == int(NOW - 300 * MIN) and c.b.page.state()["on"] is True


def test_only_gaps_up_to_ten_minutes_count_and_what_overlaps_counts_once(c):
    c.session(1, [100, 90, 79, 70], subs=[[95, 85], [79, 69]])
    c.scan()
    known = c.b.page.recognised.of(SID.format(1))
    assert known == {"agents": 2, "active_ms": 31 * MIN, "goal": "Build the export", "big": True}    # 100 to 69, the eleven bridged by an agent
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
    assert [len(routine(v).config_warnings) for v in ({"routine": ["ok"]}, {"routine": ["x y"]}, {"routine": "a"}, {"other": 1}, 7)] == [0, 1, 1, 1, 1]
    first = rec.prompt_of({"type": "user", "message": {"content": "/standup"}})
    assert rec.Recogniser(("standup",)).is_routine(first) and not rec.Recogniser().is_routine(first)


def test_the_config_reaches_the_page(tmp_path):
    w = World(tmp_path, "cockpit:\n  enabled: true\n  projects:\n    routine: [standup]\n")
    assert w.app.delegations.recognised.routine == {"standup"}
    w.close()


def test_every_start_of_an_inbox_tab_is_a_routine_and_a_task_tab_is_none():
    first = lambda kind, mode, note: rec.prompt_of({"type": "user", "message": {"content": workplace.launch_prompt(      # noqa: E731
        kind, mode, "20261009-0911-merge-the-export-aaa1" if kind == "inbox" else "export", "work/tasks/export/STATUS.md", start_note=note)}})
    for note in (False, True):
        for mode in ("go", "report", "context"):
            assert rec.Recogniser().is_routine(first("inbox", mode, note)), (mode, note)
            assert not rec.Recogniser().is_routine(first("task", mode, note)), (mode, note)


def test_the_goal_is_what_the_person_wrote_first(c):
    prompt = lambda content, **more: rec.prompt_of({"type": "user", "message": {"content": content}, **more})     # noqa: E731
    assert prompt("<command-message>delegate</command-message><command-name>/delegate</command-name><command-args>build the export</command-args>")[0] == "/delegate build the export"
    assert prompt([{"type": "text", "text": "Hi <system-reminder>not hers</system-reminder>"}, {"type": "image"}])[0] == "Hi"
    assert len(prompt("word " * 400)[0]) <= 600
    for content, more in (("<command-name>/clear</command-name>", {}), ("x", {"isMeta": True}), ("x", {"isSidechain": True}), ([{"type": "tool_result"}], {}), (7, {})):
        assert prompt(content, **more) is None, content


def test_work_leaves_when_it_is_quiet_for_long_or_its_session_ends(c):
    path = c.session(1, every(90, 0))
    band = lambda quiet: (at(path, NOW - quiet), c.scan(), [(x["band"], x["quiet_since_ms"]) for x in c.b.view()["seen"]])[2]      # noqa: E731
    assert (dg.SEEN_NOW_MS, dg.SEEN_GONE_MS) == (30 * MIN, 12 * HOUR)
    assert band(30 * MIN - 1000) == [("now", int(NOW - 30 * MIN + 1000))]
    assert band(30 * MIN) == [("resting", int(NOW - 30 * MIN))]
    assert band(12 * HOUR) == [("resting", int(NOW - 12 * HOUR))]
    assert band(12 * HOUR + 1000) == []
    c.session(1, status="busy", prompt=None)
    at(path, NOW - 13 * HOUR)
    c.scan()
    assert [(x["band"], x["quiet_since_ms"]) for x in c.b.view()["seen"]] == [("now", None)]
    (c.base / "sessions" / "1.json").unlink()
    assert c.scan() == ([], []) and c.b.page.recognised.found == {}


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
    other = whole.replace(b"Build the export", b"Paint the export").replace(stamp(NOW - 60 * MIN).encode(), stamp(NOW - 57 * MIN).encode()) + whole
    path.write_bytes(other)                                             # longer than before, in the same file
    at(path, NOW)
    assert reads(path, file)[1] == len(other) and file.first[0] == "Paint the export"
    path.with_name("new").write_bytes(other)
    os.replace(path.with_name("new"), path)
    assert reads(path, file)[1] == len(other)                           # another file in its place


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
