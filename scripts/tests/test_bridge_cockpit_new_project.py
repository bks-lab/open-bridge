# SPDX-License-Identifier: MIT
"""The cockpit's form "New project" (the verb project_new, actions_work.py) and the card of a project nobody split yet.

Hermetic: a temp Bridge, a fake driver; the task itself is written by the real scripts/task.py.
"""
from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts"))

from lib.bridge_cockpit import access, delegations as dg  # noqa: E402
from lib.bridge_cockpit.runner import RunResult  # noqa: E402
from lib.bridge_cockpit.store import WebStore  # noqa: E402
from test_bridge_cockpit import World, fail, ok, private_key_dir  # noqa: E402,F401  (the autouse fixture comes along)
from test_bridge_cockpit_delegations import SID, Bridge, agent, drives, listens, part, session, write_task  # noqa: E402

FORM = "form-0000-0001"
CONFIG = ("cockpit:\n  enabled: true\n  language: en\nworkplace:\n  workspaces:\n    - {name: Demo, match: [demo-*]}\n"
          "    - {name: Ops, match: [ops-*]}\n")


@pytest.fixture
def b(tmp_path):
    w = World(tmp_path, CONFIG)
    b = Bridge(w)
    b.app.tabs.poll = lambda *a, **k: None
    b.launched, b.wrote = [], []

    def new(argv):
        b.wrote.append(argv)
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "task.py"), *argv[2:]], capture_output=True, text=True, cwd=b.root)
        return RunResult(r.returncode == 0, r.returncode, r.stdout, r.stderr, 1)

    def launch(argv):
        b.launched.append(argv)
        item = argv[argv.index("--items") + 1]
        return ok({"report": ["started"], "items": [{"item": item, "label": item, "ref": "surface:9"}]})
    w.runner.handlers.update({"task.new": new, "workplace.launch": launch})
    b.new_task, b.launch_ok = new, launch
    b.make = lambda goal="Ship the export", form=FORM, **more: w.act("project_new", form=form, goal=goal, **more)
    b.tasks = lambda: sorted(p.parent.name for p in (b.root / "work" / "tasks").glob("*/STATUS.md") if p.parent.name != "demo-task")
    drives(b, "launch")
    yield b
    w.close()


def front(b, slug):
    return yaml.safe_load((b.root / "work" / "tasks" / slug / "STATUS.md").read_text(encoding="utf-8").split("---\n", 2)[1])


def refused(run):
    with pytest.raises(Exception) as error:
        run()
    return error.value


# ------------------------------------------------------------ what is written, what is started

def test_the_task_holds_what_was_typed_and_the_coordinator_starts_like_the_button_starts_it(b):
    goal, words = "Ship the export\n\n---\nparts: [x]", " merge into dev\nwhen CI is green "
    res = b.make(goal, released=words, name="Nightly export", area="ops")
    assert res["ok"] and res["project"] == {"slug": "nightly-export"}
    head = front(b, "nightly-export")
    assert head["released"] == [{"date": head["created"], "words": words}] and head["parts"] == []
    assert (head["headline"], head["area"], head["status"]) == ("Nightly export", "Ops", "doing")
    assert f"## Situation\n\n{goal}\n" in (b.root / "work/tasks/nightly-export/STATUS.md").read_text(encoding="utf-8")
    [argv] = b.launched
    (b.root / "work/tasks/other").mkdir()
    write_task(b.root, "other", [])
    assert b.world.act("coordinator_start", slug="other")["ok"]
    assert [a.replace("other", "nightly-export") for a in b.launched[1]] == argv         # the same start, word for word
    assert not any("merge" in a or "parts" in a for a in argv)


def test_an_empty_field_writes_nothing_and_the_name_comes_from_the_goal(b):
    assert b.make()["project"]["slug"] == "ship-the-export"
    head = front(b, "ship-the-export")
    assert "released" not in head and "area" not in head and head["brief"]["goal"] == "Ship the export"


def test_what_does_not_fit_is_refused_before_anything_is_written(b):
    for args in ({"goal": ""}, {"goal": " \n "}, {"goal": "a\x00b"}, {"goal": "a\x1b[2J"}, {"goal": "a\ud800"}, {"goal": "x" * 8001}, {"goal": 7},
                 {"released": " "}, {"released": "a\x07"}, {"name": "a\nb"}, {"name": "x" * 81}, {"area": "Nowhere"}, {"form": "x"},
                 {"form": "../../x-y-z"}, {"session": "nobody"}):
        error = refused(lambda: b.make(**args))
        assert error.status == 400 and error.code == "invalid_argument", args
    assert b.make("x" * 8000)["ok"]
    assert len(b.wrote) == 1


# ------------------------------------------------------------ one form, one project

def test_a_second_click_and_a_late_one_make_one_task_and_one_start(b):
    first = b.make()
    for _ in range(2):
        again = b.make()
        assert again["ok"] and again["project"] == {**first["project"], "again": True}
    b.app.store = WebStore(b.world.state, b.app.clock)                         # and after a restart of the server
    assert b.make()["project"]["again"] is True
    assert b.tasks() == ["ship-the-export"] and len(b.wrote) == len(b.launched) == 1
    assert b.make(form="form-0000-0002")["project"]["slug"] == "ship-the-export-2"       # another form is another project


def test_two_pages_at_once_make_one_task_and_one_start(b):
    gate, answers = threading.Event(), []

    def slow(argv):
        gate.wait(60)
        return b.launch_ok(argv)
    b.world.runner.handlers["workplace.launch"] = slow
    pages = [threading.Thread(target=lambda: answers.append(b.make())) for _ in range(2)]
    for p in pages:
        p.start()
    until = time.monotonic() + 30
    while not answers and time.monotonic() < until:
        time.sleep(0.02)
    assert len(answers) == 1 and answers[0]["project"]["again"] is True       # the second hears of it while the first starts
    gate.set()
    for p in pages:
        p.join(60)
    assert len(answers) == 2 and len(b.wrote) == len(b.launched) == 1 and len(b.tasks()) == 1


def test_a_form_changed_after_it_made_its_project_says_so_and_makes_no_second(b):
    b.make()
    error = refused(lambda: b.make("Ship the export and the import"))
    assert (error.status, error.code) == (409, "project_made") and "ship-the-export" in error.message
    assert len(b.tasks()) == 1


def test_a_write_that_failed_can_be_tried_again_and_one_that_only_answered_late_counts(b):
    b.world.runner.handlers["task.new"] = lambda argv: fail("no room")
    res = b.make()
    assert not res["ok"] and "project" not in res and "no room" in res["note"] and b.launched == []

    def late(argv):
        b.new_task(argv)
        return RunResult(False, -9, "", "timeout", 1)
    b.world.runner.handlers["task.new"] = late
    res = b.make("Ship the export, all of it")                                # changed meanwhile: it made nothing yet
    assert res["project"] == {"slug": "ship-the-export-all-of-it"} and len(b.launched) == 1
    assert b.make("Ship the export, all of it")["project"]["again"] is True and len(b.tasks()) == 1


# ------------------------------------------------------------ no driver, a failed start

def test_without_a_driver_that_launches_nothing_is_created(b):
    drives(b, "send")
    error = refused(b.make)
    assert (error.status, error.code) == (503, "driver_cannot") and b.wrote == [] and b.tasks() == []


def test_a_failed_start_keeps_the_task_and_its_card_says_why_until_a_start_worked(b):
    b.world.runner.handlers["workplace.launch"] = lambda argv: fail("ERROR no window to open it in")
    res = b.make()
    assert res["project"]["slug"] == "ship-the-export" and not res["ok"]
    card = b.card("ship-the-export")
    assert (card["unsplit"], card["start"], card["failed"]) == ("nobody", True, "no window to open it in")
    b.world.runner.handlers["workplace.launch"] = b.launch_ok
    assert b.world.act("coordinator_start", slug="ship-the-export")["ok"]
    card = b.card("ship-the-export")
    assert (card["unsplit"], card["start"], card["failed"]) == ("splitting", False, None)
    b.world.clock.advance(60)                     # it answered "started": on its way for a while, no second start
    assert b.card("ship-the-export")["failed"] is None and b.card("ship-the-export")["start"] is False
    b.world.clock.advance(dg.START_GRACE_S)       # nothing came of it
    assert b.card("ship-the-export")["start"] is True


def test_the_other_pages_have_the_card_before_the_start_is_over(b):
    seen = []

    def launch(argv):
        seen.append(b.page.built["cards"])
        return b.launch_ok(argv)
    b.world.runner.handlers["workplace.launch"] = launch
    b.make()
    assert [(c["slug"], c["unsplit"]) for c in seen[0]] == [("ship-the-export", "splitting")]


# ------------------------------------------------------------ a project not split yet

def test_an_empty_list_is_a_project_not_split_yet(b):
    write_task(b.root, "export", [])
    card = b.card()
    assert (card["unsplit"], card["start"], card["total"], card["parts"], card["contradictions"], card["problem"]) == ("nobody", True, 0, [], [], None)
    assert b.page.state()["on"] is True
    drives(b)
    assert (b.card()["unsplit"], b.card()["start"]) == ("nobody", False)
    drives(b, "launch")
    listens(b)
    assert (b.card()["unsplit"], b.card()["start"]) == ("splitting", False)
    write_task(b.root, "export", [part("a")])
    assert b.card()["unsplit"] is None and b.card()["start"] is False


def test_a_task_of_which_nobody_said_that_it_is_a_project_has_no_card(b):
    write_task(b.root, "plain", None)
    write_task(b.root, "over", [], status="done")
    assert b.view()["cards"] == [] and b.page.state()["on"] is False


# ------------------------------------------------------------ a session made a project

def test_a_session_becomes_a_project_without_a_coordinator_and_without_a_word_into_its_tab(b):
    drives(b)                                                                  # nothing is launched, so no driver is needed
    b.sessions(session(1, agents=[agent("Look for a library")]))
    assert [x["sid"] for x in b.view()["also"]] == [SID.format(1)]            # also where no project is there yet
    before = len(b.world.runner.calls)
    res = b.make(name="session 1", session=SID.format(1))
    assert res["ok"] and res["project"] == {"slug": "session-1"}
    assert b.app.store.session_links()[SID.format(1)]["how"] == "hand"
    assert {b.world.runner.key(c) for c in b.world.runner.calls[before:]} <= {"task.new", "inbox.list", "briefing.collect", "workplace.tasks"}
    card = b.card("session-1")
    assert (card["unsplit"], card["start"]) == ("unaware", False) and b.view()["also"] == []
    assert b.make(name="session 1", session=SID.format(1))["project"]["again"] is True and b.launched == []
    b.sessions(session(1, status="idle"), session(2, "session-1"))             # a coordinator's own tab
    assert b.card("session-1")["unsplit"] == "splitting"


def test_only_a_live_session_without_a_task_can_become_one(b):
    b.sessions(session(1, "demo-task"), session(2))
    assert refused(lambda: b.make(session=SID.format(1))).status == 409
    assert refused(lambda: b.make(session=SID.format(7))).status == 409
    assert b.wrote == []
    assert b.make(session=SID.format(2))["ok"]
    assert refused(lambda: b.make("Another", form="form-0000-0002", session=SID.format(2))).status == 409      # another page, too late
    assert len(b.tasks()) == 1


# ------------------------------------------------------------ whose it is

def test_only_the_owner_starts_a_project(b):
    assert "project_new" in access.OWNER_VERBS and "project_new" not in access.PERSON_VERBS
    error = refused(lambda: b.app.actions.execute("project_new", {"form": FORM, "goal": "x"}, viewer="kim"))
    assert (error.status, error.code) == (403, "not_yours") and b.wrote == []


def test_no_text_that_was_typed_reaches_the_audit_log(b):
    b.make("Ship the secret-goal", released="secret-words", name="Plain")
    log = (b.world.state / "audit.log").read_text(encoding="utf-8")
    assert "project_new plain" in log and "secret" not in log
