# SPDX-License-Identifier: MIT
"""Contract for scripts/slot.py: one build slot and one merge order per repository, machine-wide.

The properties that matter, in the order they bit before this file existed:

* one holder at a time, also when two processes ask in the same instant;
* every wait has an upper limit: `--wait` ends in exit 3 with a line that names
  the holder, since when, and the caller's own place in the line;
* a holder whose process is gone, or who holds past the maximum, is passed over
  by the next caller, with one line saying so; nobody frees it by hand;
* the merge kind keeps first come, first served and a settle pause after a merge;
* waiting callers are in the line while they wait and leave it when they stop.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "slot.py"

KEY = "example-org/widget"


def _load(name="slot"):
    spec = importlib.util.spec_from_file_location(name, SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def env(tmp_path):
    e = dict(os.environ)
    e["BRIDGE_SLOTS_DIR"] = str(tmp_path / "slots")
    e["BRIDGE_SLOTS_POLL"] = "0.05"
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    return e


def run(env, *args, timeout=30):
    return subprocess.run([sys.executable, str(SCRIPT), *args], env=env, capture_output=True,
                          text=True, timeout=timeout)


def start(env, *args):
    return subprocess.Popen([sys.executable, str(SCRIPT), *args], env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)


def status(env, key=None):
    r = run(env, "status", *([key] if key else []), "--json")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def slot_of(env, key=KEY, kind="build"):
    for s in status(env, key)["slots"]:
        if s["kind"] == kind:
            return s
    return None


def wait_until(pred, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.05)
    return False


def sleeper():
    """A process that stands in for an agent session, so a test can end it."""
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])


# ---------------------------------------------------------------- take and free

def test_take_grants_a_free_slot_and_status_prints_the_settled_shape(env):
    r = run(env, "take", KEY, "--kind", "build", "--by", "agent-a", "--pid", str(os.getpid()))
    assert r.returncode == 0, r.stderr
    doc = status(env)
    assert set(doc) == {"slots"}
    [s] = doc["slots"]
    assert set(s) == {"key", "kind", "holder", "waiting", "settle_until"}
    assert s["key"] == KEY and s["kind"] == "build"
    assert set(s["holder"]) == {"by", "pid", "since"}
    assert s["holder"]["by"] == "agent-a" and s["holder"]["pid"] == os.getpid()
    since = dt.datetime.fromisoformat(s["holder"]["since"])
    assert since.utcoffset() is not None
    assert s["waiting"] == [] and s["settle_until"] is None


def test_pid_defaults_to_the_parent_of_the_caller(env):
    r = run(env, "take", KEY, "--kind", "build", "--by", "agent-a")
    assert r.returncode == 0, r.stderr
    assert slot_of(env)["holder"]["pid"] == os.getpid()   # this test process started the script


@pytest.mark.skipif(os.name == "nt", reason="no POSIX shell")
def test_pid_default_skips_the_shell_and_takes_the_agent_behind_it(env):
    # an agent's shell tool starts one shell per call and it ends with the call; the slot must
    # belong to the agent that started the shell. `; true` keeps sh from exec-ing python directly.
    cmd = f"{sys.executable} {SCRIPT} take {KEY} --kind build --by agent-a; true"
    r = subprocess.run(["/bin/sh", "-c", cmd], env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert slot_of(env)["holder"]["pid"] == os.getpid()


def test_second_caller_without_wait_gets_exit_3_naming_holder_since_and_place(env):
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a").returncode == 0
    r = run(env, "take", KEY, "--kind", "build", "--by", "agent-b")
    assert r.returncode == 3
    since = slot_of(env)["holder"]["since"]
    line = r.stdout.strip()
    assert len(line.splitlines()) == 1
    assert "agent-a" in line and since in line and "place 1" in line
    assert slot_of(env)["waiting"] == []            # an answer at once never stands in the line


def test_free_by_the_holder_frees_and_the_next_caller_gets_it(env):
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a").returncode == 0
    assert run(env, "free", KEY, "--kind", "build", "--by", "agent-a").returncode == 0
    assert status(env)["slots"] == []
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-b").returncode == 0


def test_free_by_somebody_else_changes_nothing(env):
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a").returncode == 0
    r = run(env, "free", KEY, "--kind", "build", "--by", "agent-b")
    assert r.returncode == 1
    assert "agent-a" in r.stdout + r.stderr
    assert slot_of(env)["holder"]["by"] == "agent-a"


def test_free_of_a_free_slot_is_not_an_error(env):
    assert run(env, "free", KEY, "--kind", "build", "--by", "agent-a").returncode == 0


def test_build_and_merge_are_separate_slots_and_keys_are_separate(env):
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a").returncode == 0
    assert run(env, "take", KEY, "--kind", "merge", "--by", "agent-b").returncode == 0
    assert run(env, "take", "example-org/other", "--kind", "build", "--by", "agent-c").returncode == 0
    assert run(env, "take", "machine:buildbox", "--kind", "build", "--by", "agent-d").returncode == 0
    assert len(status(env)["slots"]) == 4
    assert [s["key"] for s in status(env, "machine:buildbox")["slots"]] == ["machine:buildbox"]


# ---------------------------------------------------------------- waiting

def test_wait_limit_ends_in_exit_3_and_the_waiter_is_in_the_line_while_it_waits(env):
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a").returncode == 0
    t0 = time.monotonic()
    p = start(env, "take", KEY, "--kind", "build", "--by", "agent-b", "--wait", "0.03")
    assert wait_until(lambda: [w["by"] for w in slot_of(env)["waiting"]] == ["agent-b"])
    assert set(slot_of(env)["waiting"][0]) == {"by", "since"}
    out, _ = p.communicate(timeout=20)
    assert p.returncode == 3
    assert time.monotonic() - t0 >= 1.5
    assert "agent-a" in out and "place 1" in out
    assert slot_of(env)["waiting"] == []            # gave up, left the line


def test_waiter_gets_the_slot_when_it_is_freed_within_the_wait(env):
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a").returncode == 0
    p = start(env, "take", KEY, "--kind", "build", "--by", "agent-b", "--wait", "1")
    assert wait_until(lambda: slot_of(env)["waiting"])
    assert run(env, "free", KEY, "--kind", "build", "--by", "agent-a").returncode == 0
    p.communicate(timeout=20)
    assert p.returncode == 0
    s = slot_of(env)
    assert s["holder"]["by"] == "agent-b" and s["waiting"] == []


def test_a_killed_waiter_leaves_the_line(env):
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a").returncode == 0
    p = start(env, "take", KEY, "--kind", "build", "--by", "agent-b", "--wait", "5")
    assert wait_until(lambda: slot_of(env)["waiting"])
    p.kill()
    p.wait()
    assert wait_until(lambda: slot_of(env)["waiting"] == [])


def test_a_terminated_waiter_takes_itself_out_of_the_line(env):
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a").returncode == 0
    p = start(env, "take", KEY, "--kind", "build", "--by", "agent-b", "--wait", "5")
    assert wait_until(lambda: slot_of(env)["waiting"])
    p.terminate()
    p.wait(timeout=10)
    assert p.returncode == 1
    path = Path(env["BRIDGE_SLOTS_DIR"])
    states = [json.loads(f.read_text()) for f in path.glob("*.json")]
    assert all(st["waiting"] == [] for st in states)


# ---------------------------------------------------------------- dead and forgotten holders

def test_a_holder_whose_process_is_gone_is_passed_over_with_one_line(env):
    s = sleeper()
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a", "--pid", str(s.pid)).returncode == 0
    s.kill()
    s.wait()
    r = run(env, "take", KEY, "--kind", "build", "--by", "agent-b")
    assert r.returncode == 0, r.stdout + r.stderr
    notes = [ln for ln in r.stderr.splitlines() if "passed over" in ln]
    assert len(notes) == 1 and "agent-a" in notes[0] and str(s.pid) in notes[0]
    assert slot_of(env)["holder"]["by"] == "agent-b"


def test_a_holder_past_the_maximum_hold_is_passed_over(env):
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a", "--hold", "0.01").returncode == 0
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-b").returncode == 3
    time.sleep(0.8)
    r = run(env, "take", KEY, "--kind", "build", "--by", "agent-b")
    assert r.returncode == 0, r.stdout + r.stderr
    notes = [ln for ln in r.stderr.splitlines() if "passed over" in ln]
    assert len(notes) == 1 and "agent-a" in notes[0] and "maximum" in notes[0]


def test_default_maximum_hold_is_60_for_build_and_30_for_merge():
    slot = _load()
    assert slot.DEFAULT_HOLD == {"build": 60, "merge": 30}


def test_a_waiter_gets_a_slot_whose_holder_dies_while_it_waits(env):
    s = sleeper()
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a", "--pid", str(s.pid)).returncode == 0
    p = start(env, "take", KEY, "--kind", "build", "--by", "agent-b", "--wait", "1")
    assert wait_until(lambda: slot_of(env)["waiting"])
    s.kill()
    s.wait()
    _, err = p.communicate(timeout=20)
    assert p.returncode == 0
    assert "passed over" in err


# ---------------------------------------------------------------- merge order and settle

def test_merge_keeps_first_come_first_served(env):
    assert run(env, "take", KEY, "--kind", "merge", "--by", "agent-a").returncode == 0
    b = start(env, "take", KEY, "--kind", "merge", "--by", "agent-b", "--wait", "1")
    assert wait_until(lambda: [w["by"] for w in slot_of(env, kind="merge")["waiting"]] == ["agent-b"])
    c = start(env, "take", KEY, "--kind", "merge", "--by", "agent-c", "--wait", "1")
    assert wait_until(lambda: [w["by"] for w in slot_of(env, kind="merge")["waiting"]] == ["agent-b", "agent-c"])
    late = run(env, "take", KEY, "--kind", "merge", "--by", "agent-d")
    assert late.returncode == 3 and "place 3" in late.stdout
    assert run(env, "free", KEY, "--kind", "merge", "--by", "agent-a").returncode == 0
    b.communicate(timeout=20)
    assert b.returncode == 0
    time.sleep(0.3)
    s = slot_of(env, kind="merge")
    assert s["holder"]["by"] == "agent-b" and [w["by"] for w in s["waiting"]] == ["agent-c"]
    assert run(env, "free", KEY, "--kind", "merge", "--by", "agent-b").returncode == 0
    c.communicate(timeout=20)
    assert c.returncode == 0
    assert slot_of(env, kind="merge")["holder"]["by"] == "agent-c"


def test_settle_pause_holds_the_next_merge_until_it_is_over(env):
    assert run(env, "take", KEY, "--kind", "merge", "--by", "agent-a").returncode == 0
    t0 = time.monotonic()
    assert run(env, "free", KEY, "--kind", "merge", "--by", "agent-a", "--settle", "0.03").returncode == 0
    s = slot_of(env, kind="merge")
    assert s["holder"] is None and s["settle_until"] is not None
    assert dt.datetime.fromisoformat(s["settle_until"]).utcoffset() is not None
    r = run(env, "take", KEY, "--kind", "merge", "--by", "agent-b")
    assert r.returncode == 3 and "settl" in r.stdout and s["settle_until"] in r.stdout
    r = run(env, "take", KEY, "--kind", "merge", "--by", "agent-b", "--wait", "1")
    assert r.returncode == 0, r.stdout + r.stderr
    assert time.monotonic() - t0 >= 1.7
    assert slot_of(env, kind="merge")["settle_until"] is None


# ---------------------------------------------------------------- races

def test_two_processes_racing_for_one_free_slot_get_exactly_one_grant(env):
    for i in range(5):
        key = f"example-org/race-{i}"
        procs = [start(env, "take", key, "--kind", "build", "--by", f"agent-{n}") for n in "ab"]
        codes = sorted(p.wait(timeout=20) for p in procs)
        for p in procs:
            p.communicate()
        assert codes == [0, 3], codes


def test_holders_never_overlap_when_several_wait_for_one_slot(env, tmp_path):
    log = tmp_path / "holds.log"
    worker = f"""
import subprocess, sys, time
by = sys.argv[1]
cmd = [sys.executable, {str(SCRIPT)!r}]
r = subprocess.run(cmd + ["take", {KEY!r}, "--kind", "build", "--by", by, "--wait", "1"])
if r.returncode != 0:
    sys.exit(r.returncode)
with open({str(log)!r}, "a") as f:
    f.write(f"{{time.time()}} start {{by}}\\n")
time.sleep(0.2)
with open({str(log)!r}, "a") as f:
    f.write(f"{{time.time()}} end {{by}}\\n")
subprocess.run(cmd + ["free", {KEY!r}, "--kind", "build", "--by", by], check=True)
"""
    procs = [subprocess.Popen([sys.executable, "-c", worker, f"agent-{n}"], env=env) for n in range(4)]
    assert [p.wait(timeout=60) for p in procs] == [0, 0, 0, 0]
    events = [ln.split() for ln in log.read_text().splitlines()]
    events.sort(key=lambda e: float(e[0]))
    inside = 0
    for _, what, _ in events:
        inside += 1 if what == "start" else -1
        assert inside in (0, 1)
    assert len(events) == 8


# ---------------------------------------------------------------- usage and readable status

@pytest.mark.parametrize("args", [
    ["take", "not-a-key", "--kind", "build", "--by", "a"],
    ["take", "machine:", "--kind", "build", "--by", "a"],
    ["take", KEY, "--kind", "deploy", "--by", "a"],
    ["take", KEY, "--kind", "build"],
    ["take", KEY, "--kind", "build", "--by", "a", "--wait", "-1"],
    ["take", KEY, "--kind", "build", "--by", "a", "--hold", "0"],
    ["free", KEY, "--kind", "build", "--by", "a", "--settle", "-2"],
    ["status", "../escape"],
    [],
])
def test_wrong_usage_is_exit_2(env, args):
    assert run(env, *args).returncode == 2


def test_status_without_json_prints_one_readable_line_per_slot(env):
    assert run(env, "take", KEY, "--kind", "build", "--by", "agent-a").returncode == 0
    assert run(env, "take", KEY, "--kind", "merge", "--by", "agent-b").returncode == 0
    assert run(env, "free", KEY, "--kind", "merge", "--by", "agent-b", "--settle", "5").returncode == 0
    r = run(env, "status")
    assert r.returncode == 0
    lines = r.stdout.strip().splitlines()
    assert len(lines) == 2
    assert any("build" in ln and "agent-a" in ln for ln in lines)
    assert any("merge" in ln and "settl" in ln for ln in lines)


def test_status_of_a_free_key_says_so(env):
    r = run(env, "status", KEY)
    assert r.returncode == 0 and "free" in r.stdout
    assert status(env, KEY) == {"slots": []}


# ---------------------------------------------------------------- where state lives, portability

def test_state_dir_follows_override_then_xdg_then_home(tmp_path, monkeypatch):
    slot = _load()
    monkeypatch.setenv("BRIDGE_SLOTS_DIR", str(tmp_path / "x"))
    assert slot.state_dir() == tmp_path / "x"
    monkeypatch.delenv("BRIDGE_SLOTS_DIR")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg"))
    assert slot.state_dir() == tmp_path / "xdg" / "open-bridge" / "slots"
    monkeypatch.delenv("XDG_STATE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert slot.state_dir() == tmp_path / "home" / ".local" / "state" / "open-bridge" / "slots"


def test_import_does_not_crash_without_fcntl(monkeypatch):
    monkeypatch.setitem(sys.modules, "fcntl", None)
    slot = _load("slot_nofcntl")
    assert slot.fcntl is None
