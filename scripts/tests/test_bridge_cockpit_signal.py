# SPDX-License-Identifier: MIT
"""A project's signal on the row of its workspace in the terminal (terminal_signal.py, issue #824).

The page "Projects" knows each project's parts, what waits for the person and which tabs belong to it; the cockpit
writes a progress and one short status onto each workspace that holds such a tab, through `workplace.py
workspace-signal`, only when that changed, and clears it when the project ends, its tab leaves, or the switch goes off.

Hermetic: a temp Bridge, a fake runner that records every workplace call, a fake clock, invented names.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts"))

from lib.bridge_cockpit import design, features as ft, terminal_signal as ts  # noqa: E402
from lib.bridge_cockpit.runner import RunResult  # noqa: E402
from test_bridge_cockpit import World, ok, private_key_dir  # noqa: E402,F401  (the autouse fixture comes along)
from test_bridge_cockpit_delegations import SID, Bridge, part, question, session, write_task  # noqa: E402

CAPS = ["tabs", "sessions", "open", "launch", "send", "rename", "workspaces", "signal"]
DARK = design.palette({})["dark"]          # no DESIGN.md in the temp Bridge: the neutral defaults


class Signals:
    """The workplace calls of the cockpit: what the driver serves, and every workspace-signal it asked for"""

    def __init__(self, b: Bridge, caps=CAPS, answer=None):
        self.b, self.calls = b, []
        self.answer = answer or (lambda argv: ok("shown"))
        b.world.runner.handlers["workplace.caps"] = lambda argv: ok({"caps": list(caps)})
        b.world.runner.handlers["workplace.workspace-signal"] = self.record
        b.app._caps = None
        b.app.terminal_signal.start_thread = lambda run: run()

    def record(self, argv):
        self.calls.append(argv[argv.index("workspace-signal") + 1:])
        return self.answer(argv)

    def take(self) -> list:
        out, self.calls = self.calls, []
        return out


@pytest.fixture
def b(tmp_path):
    w = World(tmp_path)
    yield Bridge(w)
    w.close()


def in_ws(row: dict, ws_ref: str, ref: str | None = None) -> dict:
    row["tab"] = {**row["tab"], "ws_ref": ws_ref, **({"ref": ref} if ref else {})}
    return row


def setting(value: float, label: str, status: str | None = None, tone: str | None = None) -> list:
    return [f"--progress={value:g}", f"--label={label}", *([f"--status={status}", f"--color={DARK[tone]}"] if status else [])]


# ------------------------------------------------------------ what is written, and when

def test_a_change_writes_one_signal_and_no_change_writes_none(b):
    s = Signals(b)
    write_task(b.root, "export", [part("plan", "done"), part("api", "building"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    assert s.take() == [["workspace:1", *setting(0.333, "1 of 3")]]
    b.view()
    b.sessions(session(1, "export"))
    assert s.take() == []                       # nothing moved: nothing written
    write_task(b.root, "export", [part("plan", "done"), part("api", "done"), part("page")])
    b.view()
    assert s.take() == [["workspace:1", *setting(0.667, "2 of 3")]]


def test_what_waits_for_the_person_is_said_and_coloured_from_the_design(b):
    s = Signals(b)
    write_task(b.root, "export", [part("plan", "done"), part("merge", "decision")])
    b.items = [question(key="delegate:export:merge:yes")]
    b.sessions(session(1, "export"))
    b.view()
    assert s.take()[-1] == ["workspace:1", *setting(0.5, "1 of 2", "waits for you: 1", "warning")]


def test_a_stuck_part_is_said_when_nothing_waits(b):
    s = Signals(b)
    write_task(b.root, "export", [part("plan", "done"), part("api", "building", pr="acme/app#1")])
    b.pulls = {"acme/app#1": {"pr": {"checks": {"state": "failure", "failing": ["test"], "running": [], "ci": "failing"}}}}
    b.sessions(session(1, "export"))
    b.view()
    b.view()
    assert s.take()[-1] == ["workspace:1", *setting(0.5, "1 of 2", "stuck: 1", "danger")]


def test_two_projects_in_one_workspace_give_one_signal_and_what_waits_wins(b):
    s = Signals(b)
    write_task(b.root, "export", [part("plan", "done"), part("api", "building", pr="acme/app#1"), part("page")])
    write_task(b.root, "upkeep", [part("ci", "done"), part("ask", "decision")], title="Upkeep")
    b.pulls = {"acme/app#1": {"pr": {"checks": {"state": "failure", "failing": ["test"], "running": [], "ci": "failing"}}}}
    b.items = [question(task="upkeep", key="delegate:upkeep:ask:yes")]
    b.sessions(session(1, "export"), in_ws(session(2, "upkeep"), "workspace:1"))
    b.view()
    b.view()
    calls = s.take()
    assert {c[0] for c in calls} == {"workspace:1"}
    assert calls[-1] == ["workspace:1", *setting(0.4, "2 of 5 in 2 projects", "waits for you: 1", "warning")]


def test_each_workspace_gets_the_signal_of_its_own_projects(b):
    s = Signals(b)
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    write_task(b.root, "upkeep", [part("ci"), part("docs")], title="Upkeep")
    b.sessions(session(1, "export"), in_ws(session(2, "upkeep"), "workspace:2"))
    b.view()
    assert sorted(s.take()) == [["workspace:1", *setting(0.5, "1 of 2")], ["workspace:2", *setting(0, "0 of 2")]]


# ------------------------------------------------------------ when it goes again

def test_it_is_cleared_when_the_project_ends(b):
    s = Signals(b)
    path = write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    s.take()
    path.write_text(path.read_text().replace("status: doing", "status: done"))
    b.view()
    assert s.take() == [["workspace:1", "--clear"]]
    b.view()
    assert s.take() == []


def test_it_is_cleared_when_the_tab_leaves_the_workspace(b):
    s = Signals(b)
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    s.take()
    b.sessions(in_ws(session(1, "export"), "workspace:2"))
    b.view()
    calls = s.take()
    assert ["workspace:1", "--clear"] in calls and ["workspace:2", *setting(0.5, "1 of 2")] in calls and len(calls) == 2
    b.sessions()
    b.view()
    assert s.take() == [["workspace:2", "--clear"]]


def test_a_finished_project_shows_nothing(b):
    s = Signals(b)
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    row = session(1, "export", status="idle")
    row["tab"]["state"] = "waiting"
    b.app.sessions.moved = {SID.format(1): b.world.clock.now}         # it moved just now, so it does not stand still
    b.sessions(row)
    b.view()
    assert s.take() == [["workspace:1", *setting(0.5, "1 of 2")]]
    write_task(b.root, "export", [part("plan", "done"), part("page", "done")])
    assert b.card()["band"] == "finished"
    assert s.take() == [["workspace:1", "--clear"]]


def test_a_workspace_that_is_gone_counts_as_cleared(b):
    s = Signals(b)
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    s.take()
    s.answer = lambda argv: RunResult(False, 2, "", "no open workspace with the ref 'workspace:1'", 1)
    b.sessions()
    b.view()
    assert s.take() == [["workspace:1", "--clear"]]
    b.view()
    assert s.take() == [] and b.app.terminal_signal.shown == {}


def test_a_failed_write_is_tried_again_only_after_a_while(b):
    s = Signals(b, answer=lambda argv: RunResult(False, 1, "ERROR cmux is not running", "", 1))
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    b.view()
    assert len(s.take()) == 1
    b.world.clock.now += ts.RETRY_S * 1000 + 1
    s.answer = lambda argv: ok("shown")
    b.view()
    assert len(s.take()) == 1
    b.view()
    assert s.take() == []


def test_what_stood_there_before_a_restart_is_cleared_after_it(b, tmp_path):
    s = Signals(b)
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    s.take()
    fresh = ts.TerminalSignal(b.app)            # a new server reads what the last one left standing
    fresh.start_thread = lambda run: run()
    assert fresh.shown == b.app.terminal_signal.shown
    b.app.terminal_signal = fresh
    b.sessions()
    b.view()
    assert s.take() == [["workspace:1", "--clear"]]


# ------------------------------------------------------------ a driver that cannot, and the switch

def test_a_driver_that_cannot_show_it_is_never_asked(b):
    s = Signals(b, caps=["tabs", "sessions", "open", "launch", "send", "rename"])
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    assert s.take() == [] and b.world.runner.of("workplace.workspace-signal") == []


def test_the_switch_off_clears_at_once_and_writes_nothing_after(b):
    s = Signals(b)
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    s.take()
    assert b.app.features.save({"terminal_signal": False}) == {"config": False, "stores": ["signal"]}
    assert s.take() == [["workspace:1", "--clear"]]
    write_task(b.root, "export", [part("plan", "done"), part("page", "done"), part("more")])
    b.view()
    assert s.take() == []
    b.app.features.save({"terminal_signal": True})
    assert s.take() == [["workspace:1", *setting(0.667, "2 of 3")]]


def test_the_switch_is_a_helper_of_the_features_area_and_on_by_default(b):
    f = ft.BY_ID["terminal_signal"]
    assert (f.group, f.kind, f.store, f.on, f.ai) == ("helpers", "switch", "signal", True, False)
    item = next(i for i in b.app.features.state()["items"] if i["id"] == "terminal_signal")
    assert (item["value"], item["config"], item["overridden"]) == (True, True, False)


def test_the_config_can_switch_it_off(tmp_path):
    w = World(tmp_path, config="cockpit:\n  enabled: true\n  language: en\n  projects:\n    signal: false\n")
    try:
        b = Bridge(w)
        s = Signals(b)
        assert b.app.terminal_signal.settings()["enabled"] is False
        write_task(b.root, "export", [part("plan", "done"), part("page")])
        b.sessions(session(1, "export"))
        b.view()
        assert s.take() == []
        assert not [x for x in b.app.cfg.config_warnings if "signal" in x]
    finally:
        w.close()


def test_the_words_follow_the_cockpit_language(tmp_path):
    w = World(tmp_path, config="cockpit:\n  enabled: true\n  language: de\n")
    try:
        b = Bridge(w)
        s = Signals(b)
        write_task(b.root, "export", [part("plan", "done"), part("merge", "decision")])
        b.items = [question(key="delegate:export:merge:yes")]
        b.sessions(session(1, "export"))
        b.view()
        assert s.take()[-1] == ["workspace:1", "--progress=0.5", "--label=1 von 2", "--status=wartet auf dich: 1", f"--color={DARK['warning']}"]
    finally:
        w.close()


def test_the_wanted_signal_is_pure_and_honest():
    cards = [{"key": "tasks/a", "band": "now", "done": 1, "total": 4, "asks": 0, "tab_asks": True, "parts": []},
             {"key": "tasks/b", "band": "resting", "done": 3, "total": 4, "asks": 0, "tab_asks": False,
              "parts": [{"state": "building", "shown": "stuck"}]},
             {"key": "tasks/c", "band": "finished", "done": 2, "total": 2, "asks": 0, "tab_asks": False, "parts": []}]
    spaces = {"tasks/a": ["workspace:1"], "tasks/b": ["workspace:1", "workspace:2"], "tasks/c": ["workspace:3"]}
    got = ts.wanted(cards, spaces, True, ts.WORDS["en"])
    assert got == {"workspace:1": (0.5, "4 of 8 in 2 projects", "waits for you: 1", "warning"),
                   "workspace:2": (0.75, "3 of 4", "stuck: 1", "danger")}
    unsplit = [{"key": "tasks/u", "band": "now", "done": 0, "total": 0, "asks": 2, "tab_asks": False, "parts": []}]
    assert ts.wanted(unsplit, {"tasks/u": ["workspace:9"]}, True, ts.WORDS["en"]) == {"workspace:9": (None, None, "waits for you: 2", "warning")}
    quiet = [{"key": "tasks/u", "band": "now", "done": 0, "total": 0, "asks": 0, "tab_asks": False, "parts": []}]
    assert ts.wanted(quiet, {"tasks/u": ["workspace:9"]}, True, ts.WORDS["en"]) == {}
    # an inbox that did not answer: the decisions of the list stand for its questions
    blind = [{"key": "tasks/a", "band": "now", "done": 0, "total": 2, "asks": 0, "tab_asks": False,
              "parts": [{"state": "decision", "shown": "decision"}, {"state": "open", "shown": "open"}]}]
    assert ts.wanted(blind, {"tasks/a": ["workspace:1"]}, False, ts.WORDS["en"])["workspace:1"][2] == "waits for you: 1"


def test_while_a_signal_stands_the_tabs_are_watched_without_a_page(b):
    """No page open: the tabs are polled only while something stands in the terminal, so a tab that leaves is seen"""
    from lib.bridge_cockpit.tabs import HIDDEN_TABS_S
    s = Signals(b)
    b.app.client_count = b.app.connected_count = lambda: 0
    assert b.app.tabs.interval() == float("inf")
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    assert s.take() and b.app.tabs.interval() == HIDDEN_TABS_S
    b.app.features.save({"terminal_signal": False})
    assert b.app.tabs.interval() == float("inf")


def test_nothing_is_written_before_the_sessions_and_the_inbox_were_read_once(b):
    s = Signals(b)
    write_task(b.root, "export", [part("plan", "done"), part("merge", "decision")])
    row = session(1, "export")
    b.app.sessions.last = [row]
    b.app.store.link_session(row["sid"], "export", row["name"], row["cwd"], "tab")
    b.page.items, b.page.read = None, 0
    b.page.update()
    assert s.take() == []                       # not scanned yet
    b.page.scanned = True
    b.page.update()
    assert s.take() == []                       # the inbox never read: its questions are not known, a guess would flicker
    b.page.update(inbox=True)
    assert s.take() == [["workspace:1", *setting(0.5, "1 of 2")]]      # a decision without a question asks nobody


def test_switched_off_with_a_failed_clear_it_is_cleared_later_and_watched_until_then(b):
    from lib.bridge_cockpit.tabs import HIDDEN_TABS_S
    s = Signals(b)
    b.app.client_count = b.app.connected_count = lambda: 0
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    s.take()
    s.answer = lambda argv: RunResult(False, 1, "ERROR cmux is not running", "", 1)
    b.app.features.save({"terminal_signal": False})
    assert s.take() == [["workspace:1", "--clear"]] and b.app.terminal_signal.shown
    assert b.app.tabs.interval() == HIDDEN_TABS_S         # what still stands keeps the tabs watched
    s.answer = lambda argv: ok("shown")
    b.world.clock.now += ts.RETRY_S * 1000 + 1
    b.sessions(session(1, "export"))                       # the next poll ends in a build
    assert s.take() == [["workspace:1", "--clear"]]
    assert b.app.terminal_signal.shown == {} and b.app.tabs.interval() == float("inf")


def test_a_driver_that_cannot_show_it_costs_no_poll_and_drops_a_leftover(b):
    s = Signals(b, caps=["tabs", "sessions", "open", "launch", "send", "rename"])
    b.app.client_count = b.app.connected_count = lambda: 0
    sig = b.app.terminal_signal
    sig.shown = {"workspace:4": [0.5, "1 of 2", None, None]}       # left by a cockpit under another driver
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    assert s.take() == [] and sig.shown == {} and json.loads(sig.shown_path.read_text()) == {}
    assert b.app.tabs.interval() == float("inf")


def test_a_failed_caps_read_is_no_answer_and_keeps_what_stands(b):
    s = Signals(b)
    sig = b.app.terminal_signal
    b.world.runner.handlers["workplace.caps"] = lambda argv: RunResult(False, 3, "", "driver hiccup", 1)
    sig.shown = {"workspace:2": [0.25, "1 of 4", None, None]}
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    assert s.take() == [] and sig.can is None and sig.shown == {"workspace:2": [0.25, "1 of 4", None, None]}
    b.world.runner.handlers["workplace.caps"] = lambda argv: ok({"caps": CAPS})
    b.app._caps = None
    b.world.clock.now += ts.RETRY_S * 1000 + 1
    b.view()
    assert sorted(s.take()) == [["workspace:1", *setting(0.5, "1 of 2")], ["workspace:2", "--clear"]]
    assert sig.can is True and sig.shown == {"workspace:1": [0.5, "1 of 2", None, None]}


def test_a_driver_without_signal_is_known_at_the_first_build_even_when_nothing_differs(b):
    Signals(b, caps=["tabs", "sessions", "open", "launch", "send", "rename"])
    b.app.client_count = b.app.connected_count = lambda: 0
    sig = b.app.terminal_signal
    sig.shown = {"workspace:1": [0.5, "1 of 2", None, None]}          # just what the cockpit wants there
    write_task(b.root, "export", [part("plan", "done"), part("page")])
    b.sessions(session(1, "export"))
    b.view()
    assert sig.can is False and sig.shown == {} and b.app.tabs.interval() == float("inf")
