# SPDX-License-Identifier: MIT
"""Subprocess runner of the cockpit: one program allowlist, timeouts, a clean env.

Every script call of the server goes through `Runner.run`. Before a process starts,
`check` refuses any argv that is not one of the Bridge scripts of SCRIPT_PATHS (run
with this interpreter) or one of the exact shapes below it lets through: an A2A ask, a round of the Bridges page, a quick
question, codex read-only, the Haiku judge, organize, describe, the themes of Work through, the summary of
a point's activity and the instruction line, Prio's read-in with Haiku, the files tab's question to its records, the two git logs the activity reads, and ps for one
pid. No call adds to the
clean env. The cmux CLI is
never called directly; tabs go through workplace.py and its terminal driver. Tests inject a
fake runner that overrides `_spawn` and so still passes through the same check.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import activity
from . import agents
from . import checkin
from . import describe
from . import instruct
from . import issue_check
from . import prio
from . import organize
from . import rounds
from . import themes
from ..model_route import haiku_argv_ok
from ..work_find import HISTORY_ANSWER_SCHEMA, HISTORY_TERMS_SCHEMA, history_argv_ok
from ..work_find import ask_argv_ok as files_argv_ok
from .quick import argv_ok, resolve_claude
from ..ai_services import codex_argv_ok, person_codex_argv_ok, resolve, select, CLAUDE_MODELS

CMUX_APP = "/Applications/cmux.app/Contents/Resources/bin/cmux"
SCRIPT_PATHS = ("scripts/briefing.py", "scripts/workspace.py", "scripts/inbox.py", "scripts/workplace.py", "scripts/task.py",
                "scripts/bridge-resources.py", "scripts/triage.py", "scripts/work-find.py", "scripts/work-sync.py",
                "skills/cmux/scripts/cmux_layout.py", "skills/github-projects-manager/scripts/issue_transition.py")


ACTING = threading.local()      # who a verb runs for on this thread (access.py), unset for the owner


@contextmanager
def acting(person: str | None):
    """Scripts started inside this block write `person` as who did it"""
    ACTING.person = person
    try:
        yield
    finally:
        ACTING.person = None


def acting_as() -> str | None:
    return getattr(ACTING, "person", None)


class RunnerRefused(Exception):
    """The argv names a program outside the allowlist."""


@dataclass
class RunResult:
    ok: bool
    code: int
    out: str
    err: str
    took_ms: int


def resolve_cmux(env: dict | None = None) -> str | None:
    env = os.environ if env is None else env
    bundled = env.get("CMUX_BUNDLED_CLI_PATH")
    if bundled and os.path.isfile(bundled) and os.access(bundled, os.X_OK):
        return bundled
    found = shutil.which("cmux", path=env.get("PATH"))
    if found:
        return found
    if os.path.isfile(CMUX_APP) and os.access(CMUX_APP, os.X_OK):
        return CMUX_APP
    return None


class Runner:
    def __init__(self, root: Path | str, cmux: str | None = "auto", claude: str | None = "auto", codex: str | None = "auto",
                 code: Path | str | None = None, git: str | None = "auto"):
        self.root = Path(root).resolve()
        # where the helper scripts come from: the checkout this cockpit runs from, which is the Bridge itself
        # unless a cockpit from another checkout (a branch beside it) is pointed at the live data with --root
        self.code = Path(code).resolve() if code else self.root
        self.python = sys.executable
        self.cmux = resolve_cmux() if cmux == "auto" else cmux
        self.claude = resolve_claude() if claude == "auto" else claude
        self.person_claude: str | None = self.claude   # a person's question; a served cockpit sets it alone (server.py)
        self.person_codex: str | None = None           # the same with cockpit.served.ask.codex
        self.codex = resolve("codex") if codex == "auto" else codex
        # the activity of a point reads two git logs of a task's folder (activity.py); without git it reads file times
        self.git = shutil.which("git") if git == "auto" else git
        self.scripts = frozenset(str(self.code / p) for p in SCRIPT_PATHS)
        # the sources of A2A peers, let through in agents.argv_ok's shapes; set by the app: (absolute script, args),
        # args empty for cockpit.a2a_sources and ("--broker", name) for a broker of infra/a2a-brokers/
        self.a2a_sources: frozenset = frozenset()
        self._live: dict[int, tuple[subprocess.Popen, bool]] = {}    # pid: (process, ends with the cockpit)
        self._live_lock = threading.Lock()

    def script(self, rel: str) -> str:
        return str(self.code / rel)

    def source_script(self, rel: str) -> str:
        """A script of cockpit.a2a_sources: a skill of this Bridge, so under root, not the code checkout."""
        return str(self.root / rel)

    def source_entry(self, source: dict) -> tuple:
        """One source as the runner lets it through: its absolute script and the arguments it always gets."""
        return (self.source_script(source["script"]), tuple(source.get("args", ())))

    def check(self, argv: list[str]) -> None:
        if not isinstance(argv, list) or len(argv) < 2 or not all(isinstance(a, str) for a in argv):
            raise RunnerRefused("argv must be a list of at least two strings")
        if any("\x00" in a for a in argv):
            raise RunnerRefused("NUL in argv")
        if argv[0] == self.python and argv[1] in self.scripts:
            return
        # a quick question: claude -p with a known model and the three read tools only (quick.py)
        # a message to an A2A agent: a2a.py ask or get in exactly their shapes, a source script also
        # peers and card (agents.py)
        if agents.argv_ok(argv, self.python, self.script(agents.SCRIPT), self.a2a_sources):
            return
        # the Bridges page: a2a_round.py in exactly its shapes (rounds.py)
        if rounds.argv_ok(argv, self.python, self.script(rounds.SCRIPT)):
            return
        if self.claude and argv[0] == self.claude:
            chat_model = select(self.root, "briefing-chat", provider="claude").model
            if argv_ok(argv, self.claude, {*CLAUDE_MODELS.values(), chat_model}):
                return
        if codex_argv_ok(argv, self.codex):
            return
        # the judge of how complex an item is: Haiku without tools, settings or session (model_route.py)
        if haiku_argv_ok(argv, self.claude):
            return
        # organize with AI: one call with the snapshot of this Bridge's workspaces, no tools (organize.py)
        if organize.argv_ok(argv, self.claude):
            return
        # describe: one call with one item as data and a fixed answer schema, no tools (describe.py)
        if describe.argv_ok(argv, self.claude):
            return
        # Check with AI on an issue card: one call with the issue as data, a fixed schema, no tools (issue_check.py)
        if issue_check.argv_ok(argv, self.claude):
            return
        # the look before a check-in: one call with what the Bridge holds of the point, a fixed schema (checkin.py)
        if checkin.argv_ok(argv, self.claude):
            return
        # the themes of the Work through page: one call with the open points as data, a fixed schema (themes.py)
        if themes.argv_ok(argv, self.claude):
            return
        # the summary of a point's activity and the instruction line: one call each with data and a fixed schema
        if activity.summary_argv_ok(argv, self.claude) or instruct.argv_ok(argv, self.claude):
            return
        # Prio's read-in with Haiku: one call with the points as data and a fixed schema (prio.py)
        if prio.argv_ok(argv, self.claude):
            return
        # the files tab's question to its records: one call with the records as data and a fixed schema (work_find.py)
        if files_argv_ok(argv, self.claude, CLAUDE_MODELS.values()):
            return
        # the history's question: the terms of the question, then the answer from its entries, one schema each
        if any(history_argv_ok(argv, self.claude, CLAUDE_MODELS.values(), schema)
               for schema in (HISTORY_TERMS_SCHEMA, HISTORY_ANSWER_SCHEMA)):
            return
        # what git knows of a task's documents and status changes: two exact log shapes (activity.py)
        if activity.git_argv_ok(argv, self.git, str(self.root)):
            return
        # the Sessions page reads one variable of a Claude process's environment (sessions.py)
        if len(argv) == 6 and argv[:5] == ["/bin/ps", "eww", "-o", "command=", "-p"] and argv[5].isdigit():
            return
        raise RunnerRefused(f"program not allowed: {os.path.basename(argv[0])} {os.path.basename(argv[1])}")

    def env(self) -> dict:
        env = dict(os.environ)
        env.pop("BRIDGE_TAB_SLUG", None)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        person = acting_as()
        env["BRIDGE_ACTOR"] = person or "web"
        if person:
            env["BRIDGE_PERSON"] = person     # task.py names them on its log row
        else:
            env.pop("BRIDGE_PERSON", None)
        return env

    def run(self, argv: list[str], timeout_s: float, on_line: Callable[[str], None] | None = None) -> RunResult:
        """With `on_line`, every line of stdout goes to it as it comes (a streamed answer); `out` still
        holds all of it at the end."""
        self.check(argv)
        if on_line is not None:
            return self._spawn_lines(list(argv), timeout_s, on_line)
        return self._spawn(list(argv), timeout_s)

    def _track(self, proc: subprocess.Popen, argv: list[str]) -> None:
        # meant to outlive the cockpit: an agent tab a launch opened, and a question on its way (it goes to four at a
        # time, so ended half way the others would never get it); everything else is its own work
        stays = len(argv) > 2 and (argv[1], argv[2]) in ((self.script("scripts/workplace.py"), "launch"), (self.script(rounds.SCRIPT), "ask"))
        with self._live_lock:
            self._live[proc.pid] = (proc, not stays)

    def _untrack(self, proc: subprocess.Popen) -> None:
        with self._live_lock:
            self._live.pop(proc.pid, None)

    def running(self) -> list[subprocess.Popen]:
        with self._live_lock:
            return [proc for proc, _ in self._live.values()]

    def terminate_all(self, grace_s: float = 2) -> None:
        """End what the cockpit started and still waits for (a quick answer, a triage, a review) when it
        stops: SIGTERM to each process group, SIGKILL to what still runs after `grace_s`. A launch is left
        alone, the tab it opens is the point of it, and so is a round's `ask` (rounds.py): it sends to the end."""
        with self._live_lock:
            ours = [proc for proc, ends in self._live.values() if ends]
        for proc in ours:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except OSError:
                pass
        deadline = time.monotonic() + grace_s
        for proc in ours:
            try:
                proc.wait(max(0.0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    proc.kill()

    def run_person(self, argv: list[str], timeout_s: float, cwd: Path, key: str | None = None,
                   config_dir: Path | None = None) -> RunResult:
        """A person's question (person_ask.py), in their folder. With a key on that key and on nothing else: a
        configuration folder of its own holds no login, and every other way to sign in is taken out. Without one on
        the login of the user this service runs as."""
        if not self.person_claude or not argv_ok(argv, self.person_claude, set(CLAUDE_MODELS.values())):
            raise RunnerRefused("not a person's question")
        env = self.env()
        if key is None:
            env.pop("ANTHROPIC_API_KEY", None)
            return self._spawn_lines(list(argv), timeout_s, lambda line: None, cwd=cwd, env=env)
        for name in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK",
                     "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY"):
            env.pop(name, None)
        env.update(ANTHROPIC_API_KEY=key, CLAUDE_CONFIG_DIR=str(config_dir))
        return self._spawn_lines(list(argv), timeout_s, lambda line: None, cwd=cwd, env=env)

    def run_person_codex(self, argv: list[str], timeout_s: float, cwd: Path, home: Path) -> RunResult:
        """A person's question on Codex, in their folder and on the login in their own Codex home. It gets a clean
        environment: nothing of the service's reaches the run, and what it reads is held by the wall of person_codex_argv"""
        if not self.person_codex or not person_codex_argv_ok(argv, self.person_codex):
            raise RunnerRefused("not a person's question")
        env = {"PATH": f"{Path(self.person_codex).parent}:/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(home),
               "CODEX_HOME": str(home), "LANG": "en_US.UTF-8"}
        return self._spawn_lines(list(argv), timeout_s, lambda line: None, cwd=cwd, env=env)

    def _spawn_lines(self, argv: list[str], timeout_s: float, on_line: Callable[[str], None],
                     cwd: Path | None = None, env: dict | None = None) -> RunResult:
        start = time.monotonic()
        try:
            proc = subprocess.Popen(argv, cwd=str(cwd or self.root), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, env=env or self.env(), start_new_session=True, shell=False)
        except OSError as error:
            return RunResult(False, -1, "", str(error), int((time.monotonic() - start) * 1000))
        self._track(proc, argv)
        expired = threading.Event()

        def kill() -> None:
            expired.set()
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                proc.kill()

        timer = threading.Timer(timeout_s, kill)
        timer.daemon = True
        timer.start()
        err_parts: list[bytes] = []
        reader = threading.Thread(target=lambda: err_parts.append(proc.stderr.read()), daemon=True)
        reader.start()
        out_lines: list[str] = []
        try:
            for raw in proc.stdout:
                line = raw.decode("utf-8", errors="replace")
                out_lines.append(line)
                try:
                    on_line(line.rstrip("\n"))
                except Exception:  # noqa: BLE001 - a listener never breaks the read
                    pass
            proc.wait()
        finally:
            timer.cancel()
            reader.join(timeout=2)
            self._untrack(proc)
        took = int((time.monotonic() - start) * 1000)
        if expired.is_set():
            return RunResult(False, -1, "".join(out_lines), "timeout", took)
        text_err = b"".join(err_parts).decode("utf-8", errors="replace")
        return RunResult(proc.returncode == 0, proc.returncode, "".join(out_lines), text_err, took)

    def _spawn(self, argv: list[str], timeout_s: float) -> RunResult:
        start = time.monotonic()
        try:
            proc = subprocess.Popen(argv, cwd=str(self.root), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, env=self.env(), start_new_session=True,
                                    shell=False)
        except OSError as error:
            return RunResult(False, -1, "", str(error), int((time.monotonic() - start) * 1000))
        self._track(proc, argv)
        try:
            out, err = proc.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                proc.kill()
            proc.communicate()
            return RunResult(False, -1, "", "timeout", int((time.monotonic() - start) * 1000))
        finally:
            self._untrack(proc)
        took = int((time.monotonic() - start) * 1000)
        text_out = out.decode("utf-8", errors="replace")
        text_err = err.decode("utf-8", errors="replace")
        return RunResult(proc.returncode == 0, proc.returncode, text_out, text_err, took)
