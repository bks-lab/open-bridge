"""ask_model runs the installed claude CLI before whatever `claude` the PATH finds first.

Inside a terminal of some host apps the PATH starts with the host's wrapper named `claude`, which can fail for
nested calls. The cockpit already prefers ~/.local/bin/claude (quick.resolve_claude); triage and task review
follow the same rule.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("task_ask_model_under_test", ROOT / "scripts" / "task.py")
task = importlib.util.module_from_spec(SPEC)
sys.dont_write_bytecode = True
SPEC.loader.exec_module(task)

COMMAND = "claude -p --model {model} --output-format json"


def script(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\necho x\n", encoding="utf-8")
    path.chmod(0o755)
    return path


@pytest.fixture()
def env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    wrapper = script(tmp_path / "wrapper" / "claude")
    wrapper.write_text("#!/bin/sh\necho 'claude: command not found' >&2\nexit 127\n", encoding="utf-8")
    monkeypatch.setenv("PATH", f"{wrapper.parent}:/usr/bin:/bin")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    return home, wrapper


def ask(command=COMMAND):
    seen = []

    def run(argv, input=None, timeout=None):
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout="[]", stderr="")

    task.ask_model(command, "m1", "prompt", run, 5)
    return seen[0]


def test_the_installed_cli_wins_over_a_wrapper_first_on_the_path(env):
    home, wrapper = env
    installed = script(home / ".local" / "bin" / "claude")
    argv = ask()
    assert argv[0] == str(installed)
    assert argv[1:4] == ["-p", "--model", "m1"]


def test_an_explicit_path_in_the_command_is_respected(env, tmp_path):
    home, _ = env
    script(home / ".local" / "bin" / "claude")
    mine = script(tmp_path / "mine" / "claude")
    assert ask(f"{mine} -p")[0] == str(mine)


def test_another_program_stays_untouched(env):
    home, _ = env
    script(home / ".local" / "bin" / "claude")
    assert ask("codex exec -m {model}")[0] == "codex"


def test_without_an_installed_cli_the_path_is_used(env):
    _, wrapper = env
    assert ask()[0] == str(wrapper)


def test_nothing_found_keeps_the_bare_name(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    assert ask()[0] == "claude"
