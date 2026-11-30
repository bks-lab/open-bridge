# SPDX-License-Identifier: MIT
"""Contract for the terminal choice of scripts/workplace.py: which driver steers the tabs.

A driver skill announces itself with `metadata.workplace_driver` in its SKILL.md (the driver script, relative to the
skill folder), so `workplace.driver` can name it and the cockpit can offer every driver this Bridge has. The choice
made on one machine (`workplace.py driver --set NAME`, the cockpit's settings) is kept in `.bridge/workplace.json` and
wins over the config there, since the terminal is a matter of the machine. `browser` opens a page in a browser tab of
the terminal, for a driver that serves it.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("workplace_drivers_under_test", ROOT / "scripts" / "workplace.py")
assert spec is not None and spec.loader is not None
wp = importlib.util.module_from_spec(spec)
sys.modules["workplace_drivers_under_test"] = wp
sys.dont_write_bytecode = True
spec.loader.exec_module(wp)

# a driver that answers from its request: caps from FAKE_CAPS, every other verb echoed back with one env variable
FAKE_DRIVER = textwrap.dedent("""\
    import json, os, sys
    req = json.loads(sys.stdin.read())
    if req["verb"] == "caps":
        print(json.dumps({"caps": os.environ.get("FAKE_CAPS", "tabs").split(",")}))
    elif req["verb"] == "browser" and req.get("url", "").endswith("/fail"):
        print(json.dumps({"report": ["ERROR no browser here"]}))
    else:
        print(json.dumps({"report": [json.dumps({"req": req, "env": os.environ.get("FAKE_ENV")})]}))
    """)


def skill(root: Path, name: str, meta: str, script: str | None = "scripts/driver.py") -> None:
    folder = root / "skills" / name
    (folder / "scripts").mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: x\nmetadata:\n  scope: core\n{meta}---\n\n# {name}\n")
    if script:
        (folder / script).parent.mkdir(parents=True, exist_ok=True)
        (folder / script).write_text(FAKE_DRIVER)


def bridge(tmp_path: Path, driver: object = None, drivers: dict | None = None) -> Path:
    workplace: dict = {}
    if driver is not None:
        workplace["driver"] = driver
    if drivers is not None:
        workplace["drivers"] = drivers
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "bridge-config.yaml").write_text(json.dumps({"workplace": workplace}))
    skill(tmp_path, "alpha", "  workplace_driver: scripts/driver.py\n")
    skill(tmp_path, "beta", "  workplace_driver: scripts/driver.py\n")
    skill(tmp_path, "plain", "")                                        # no driver
    skill(tmp_path, "broken", "  workplace_driver: scripts/missing.py\n", script=None)
    skill(tmp_path, "escape", "  workplace_driver: ../alpha/scripts/driver.py\n")
    return tmp_path


# ---------------------------------------------------------------- which drivers this Bridge has

def test_discover_finds_the_skills_that_announce_a_driver(tmp_path):
    root = bridge(tmp_path)
    found = wp.discover_drivers(root)
    assert sorted(found) == ["alpha", "beta"]           # no key, a missing script, a path outside the skill: none
    assert found["alpha"]["script"] == root / "skills" / "alpha" / "scripts" / "driver.py"
    assert found["alpha"]["skill"] == "alpha"


def test_this_repo_announces_cmux_and_tmux():
    found = wp.discover_drivers(ROOT)
    assert {"cmux", "tmux"} <= set(found)
    assert found["cmux"]["script"].name == "cmux_driver.py" and found["cmux"]["script"].is_file()
    assert found["tmux"]["script"].name == "tmux_driver.py" and found["tmux"]["script"].is_file()


# ---------------------------------------------------------------- which one runs

def test_a_command_in_the_config_stays_as_it_is(tmp_path):
    root = bridge(tmp_path, driver={"command": ["python3", "x.py"]})
    assert wp.effective_spec(root, wp.load_cfg(root)) == {"command": ["python3", "x.py"]}


def test_a_name_in_the_config_runs_that_skills_driver_with_its_env(tmp_path):
    root = bridge(tmp_path, driver="alpha", drivers={"alpha": {"env": {"FAKE_ENV": "from-config"}}})
    got = wp.effective_spec(root, wp.load_cfg(root))
    assert got["name"] == "alpha" and got["env"] == {"FAKE_ENV": "from-config"}
    assert got["command"] == [sys.executable, str(root / "skills" / "alpha" / "scripts" / "driver.py")]


def test_a_name_without_a_driver_skill_is_an_error(tmp_path):
    root = bridge(tmp_path, driver="gamma")
    with pytest.raises(ValueError, match="gamma"):
        wp.effective_spec(root, wp.load_cfg(root))


def test_the_choice_of_this_machine_wins_over_the_config(tmp_path):
    root = bridge(tmp_path, driver={"command": ["python3", "x.py"]}, drivers={"beta": {"env": {"FAKE_ENV": "b"}}})
    wp.write_choice(root, "beta")
    got = wp.effective_spec(root, wp.load_cfg(root))
    assert got["name"] == "beta" and got["env"] == {"FAKE_ENV": "b"}
    wp.write_choice(root, "none")
    assert wp.effective_spec(root, wp.load_cfg(root)) == "none"
    wp.write_choice(root, None)
    assert not (root / ".bridge" / "workplace.json").exists()
    assert wp.effective_spec(root, wp.load_cfg(root)) == {"command": ["python3", "x.py"]}


def test_a_choice_whose_driver_is_gone_falls_back_to_the_config(tmp_path):
    root = bridge(tmp_path, driver="alpha")
    (root / ".bridge").mkdir()
    (root / ".bridge" / "workplace.json").write_text(json.dumps({"driver": "gone"}))
    assert wp.effective_spec(root, wp.load_cfg(root))["name"] == "alpha"
    state = wp.drivers_state(root, wp.load_cfg(root))
    assert state["chosen"] == "gone" and state["effective"] == "alpha"
    assert any("gone" in w for w in state["warnings"])


def test_a_driver_runs_with_its_env(tmp_path):
    root = bridge(tmp_path, driver="alpha", drivers={"alpha": {"env": {"FAKE_ENV": "seen"}}})
    driver = wp.driver_from(wp.effective_spec(root, wp.load_cfg(root)))
    answer = json.loads(driver.send("surface:1", "hi")[0])
    assert answer["env"] == "seen" and answer["req"]["verb"] == "send"


# ---------------------------------------------------------------- the CLI

def run(root: Path, *args: str, capsys) -> tuple[int, str]:
    code = wp.main(["--root", str(root), *args])
    return code, capsys.readouterr().out


def test_drivers_lists_what_is_there_configured_chosen_and_in_effect(tmp_path, capsys):
    root = bridge(tmp_path, driver={"command": ["python3", "x.py"]})
    code, out = run(root, "drivers", "--json", capsys=capsys)
    state = json.loads(out)
    assert code == 0
    assert [d["name"] for d in state["drivers"]] == ["alpha", "beta"]
    assert state["configured"] == "custom" and state["chosen"] is None and state["effective"] == "custom"


def test_driver_set_and_clear(tmp_path, capsys):
    root = bridge(tmp_path, driver="alpha")
    code, out = run(root, "driver", "--set", "beta", "--json", capsys=capsys)
    assert code == 0 and json.loads(out)["effective"] == "beta"
    assert json.loads((root / ".bridge" / "workplace.json").read_text()) == {"driver": "beta"}
    code, out = run(root, "driver", "--set", "none", "--json", capsys=capsys)
    assert code == 0 and json.loads(out)["effective"] == "none"
    code, out = run(root, "driver", "--clear", "--json", capsys=capsys)
    assert code == 0 and json.loads(out)["effective"] == "alpha" and json.loads(out)["chosen"] is None


def test_driver_set_refuses_a_name_this_bridge_has_no_driver_for(tmp_path, capsys):
    root = bridge(tmp_path, driver="alpha")
    assert wp.main(["--root", str(root), "driver", "--set", "gamma"]) == 2
    assert "gamma" in capsys.readouterr().err
    assert not (root / ".bridge" / "workplace.json").exists()


def test_browser_needs_a_driver_that_serves_it(tmp_path, capsys, monkeypatch):
    root = bridge(tmp_path, driver="alpha")
    monkeypatch.setenv("FAKE_CAPS", "tabs,send")
    assert wp.main(["--root", str(root), "browser", "--url", "http://x.localhost:1/a"]) == 2
    assert "browser" in capsys.readouterr().err


def test_browser_hands_the_page_to_the_driver(tmp_path, capsys, monkeypatch):
    root = bridge(tmp_path, driver="alpha")
    monkeypatch.setenv("FAKE_CAPS", "tabs,browser")
    code, out = run(root, "browser", "--url", "http://x.localhost:1/a", "--title=Cockpit", capsys=capsys)
    assert code == 0
    req = json.loads(out.strip().splitlines()[-1])["req"]
    assert req == {"verb": "browser", "url": "http://x.localhost:1/a", "title": "Cockpit", "focus": False}


def test_browser_refused_by_the_terminal_is_exit_1(tmp_path, capsys, monkeypatch):
    root = bridge(tmp_path, driver="alpha")
    monkeypatch.setenv("FAKE_CAPS", "tabs,browser")
    assert wp.main(["--root", str(root), "browser", "--url", "http://x.localhost:1/fail"]) == 1
    assert "ERROR" in capsys.readouterr().out


# ---------------------------------------------------------------- review round: one driver for every caller, honest state

def test_current_driver_follows_the_choice_and_keeps_the_env(tmp_path):
    root = bridge(tmp_path, driver="none", drivers={"beta": {"env": {"FAKE_ENV": "b"}}})
    wp.write_choice(root, "beta")
    driver = wp.current_driver(root, wp.load_cfg(root))
    assert isinstance(driver, wp.CommandDriver) and driver.env == {"FAKE_ENV": "b"}


def test_a_malformed_drivers_block_is_a_value_error(tmp_path):
    for drivers in ({"alpha": "work"}, ["alpha"], {"alpha": {"env": "X=1"}}):
        root = bridge(tmp_path / str(abs(hash(str(drivers)))), driver="alpha", drivers=drivers)
        with pytest.raises(ValueError):
            wp.effective_spec(root, wp.load_cfg(root))


def test_drivers_state_warns_when_the_driver_in_effect_cannot_be_built(tmp_path):
    root = bridge(tmp_path, driver="alpha", drivers={"alpha": {"env": "X=1"}})
    state = wp.drivers_state(root, wp.load_cfg(root))
    assert state["effective"] == "alpha" and any("env" in w for w in state["warnings"])
    bad = bridge(tmp_path / "b", driver={"command": "x"})
    assert wp.drivers_state(bad, wp.load_cfg(bad))["warnings"]


def test_a_name_is_resolved_from_its_own_skill_only(tmp_path):
    root = bridge(tmp_path, driver="alpha")
    assert wp.skill_driver(root, "alpha") == root / "skills" / "alpha" / "scripts" / "driver.py"
    for name in ("plain", "broken", "escape", "../alpha", "gone", ""):
        assert wp.skill_driver(root, name) is None


def test_tasks_need_no_driver_even_when_the_named_one_is_gone(tmp_path, capsys):
    root = bridge(tmp_path, driver="gamma")
    assert wp.main(["--root", str(root), "tasks", "--json"]) == 0
    assert wp.main(["--root", str(root), "status"]) == 1
