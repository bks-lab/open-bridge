# SPDX-License-Identifier: MIT
"""Settings, On this machine, Terminal: which terminal driver steers the agent tabs on this computer.

The cockpit asks scripts/workplace.py which drivers this Bridge has (`drivers --json`: the skills that announce one,
the configured driver, this machine's choice, the one in effect) and changes only this machine's choice through it
(`driver --set NAME`, `driver --clear`). bridge-config.yaml is never written; the next read of the tabs runs the new
driver, so no restart is needed."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bridge_cockpit import World, fail, ok, private_key_dir  # noqa: E402,F401  (the autouse fixture comes along)
from lib.bridge_cockpit import access as ac  # noqa: E402
from lib.bridge_cockpit.actions import ActionError  # noqa: E402


def drivers(chosen=None, effective="cmux"):
    return {"drivers": [{"name": "cmux", "skill": "cmux", "script": "skills/cmux/scripts/cmux_driver.py"},
                        {"name": "wezterm", "skill": "wezterm", "script": "skills/wezterm/scripts/wezterm_driver.py"}],
            "configured": "cmux", "chosen": chosen, "effective": effective, "warnings": []}


@pytest.fixture
def cockpit(tmp_path):
    w = World(tmp_path, prepare=False)
    w.chosen = None

    def read(argv):
        return ok(drivers(w.chosen, w.chosen or "cmux"))

    def change(argv):
        w.chosen = None if "--clear" in argv else argv[argv.index("--set") + 1]
        return ok(drivers(w.chosen, w.chosen or "cmux"))

    w.runner.handlers["workplace.drivers"] = read
    w.runner.handlers["workplace.driver"] = change
    yield w
    w.close()


def test_the_state_names_the_drivers_and_the_one_in_effect(cockpit):
    state = cockpit.app.state_payload()["terminal"]
    assert [d["name"] for d in state["drivers"]] == ["cmux", "wezterm"]
    assert (state["configured"], state["chosen"], state["effective"]) == ("cmux", None, "cmux")
    assert state["error"] is None


def test_a_choice_goes_through_workplace_and_acts_without_a_restart(cockpit):
    before = (cockpit.root / "bridge-config.yaml").read_text(encoding="utf-8")
    cockpit.runner.calls.clear()
    res = cockpit.act("terminal_choose", driver="wezterm")
    assert res["terminal"]["chosen"] == "wezterm" and res["terminal"]["effective"] == "wezterm"
    sets = cockpit.runner.of("workplace.driver")
    assert len(sets) == 1 and sets[0][sets[0].index("--set") + 1] == "wezterm"
    assert cockpit.runner.of("workplace.caps"), "the caps of the new driver are read at once"
    assert (cockpit.root / "bridge-config.yaml").read_text(encoding="utf-8") == before
    assert cockpit.app.state_payload()["terminal"]["effective"] == "wezterm"


def test_none_and_back_to_the_config(cockpit):
    assert cockpit.act("terminal_choose", driver="none")["terminal"]["chosen"] == "none"
    res = cockpit.act("terminal_choose", driver="config")
    assert "--clear" in cockpit.runner.of("workplace.driver")[-1]
    assert res["terminal"]["chosen"] is None and res["terminal"]["effective"] == "cmux"


def test_a_driver_this_bridge_does_not_have_is_refused(cockpit):
    cockpit.runner.calls.clear()
    for name in ("tmux", "../x", "Cmux"):
        with pytest.raises(ActionError):
            cockpit.act("terminal_choose", driver=name)
    assert cockpit.runner.of("workplace.driver") == []


def test_an_unreadable_answer_is_an_error_not_an_empty_list(cockpit):
    cockpit.runner.handlers["workplace.drivers"] = lambda argv: fail("workplace.driver names 'gone'")
    state = cockpit.app.terminal_state(fresh=True)
    assert state["drivers"] == [] and state["effective"] is None and "gone" in state["error"]


def test_the_choice_is_the_owners_alone():
    assert "terminal_choose" in ac.OWNER_VERBS and "terminal" in ac.OWNER_EVENTS and "terminal" in ac.STATE_NEUTRAL
