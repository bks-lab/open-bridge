"""Every shell entry point finds a Python that runs, not just one named python3.

On Windows `python3` can be the Microsoft Store alias: it prints a hint and
exits 9009 instead of running anything, while `python` or the `py -3` launcher
work (open-bridge#259, #755). `bin/setup.ps1` probes for that since #758. The
shell entry points share one resolver, `scripts/lib/bridge-python.sh`, which
sets two variables:

  PY_ANY  the first Python 3 that runs at all (enough for user-data.py and
          bridge-attach.py, which need only the standard library)
  PY      the first one that can also import yaml (every other script)

Each test puts a fake Store alias first on PATH and asserts the entry point
gets past it. A fake that is never consulted would make these tests pass for
nothing, so every test also checks that the alias really answers to python3.

Run: python3 -m pytest scripts/tests/test_python_resolution.py -q
"""
from __future__ import annotations

import ast
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "scripts" / "lib" / "bridge-python.sh"
HOOK = ROOT / "scripts" / "hooks" / "pre-commit"
ALIAS_MARK = "STORE-ALIAS-RAN"
REAL = os.path.realpath(sys.executable)
YAML_PY = ""  # an interpreter that imports yaml whatever HOME is, made by _yaml_python

pytestmark = pytest.mark.skipif(os.name == "nt", reason="POSIX shell entry points")


def _script(path: Path, body: str) -> Path:
    path.write_text("#!/bin/sh\n" + body, encoding="utf-8")
    path.chmod(0o755)
    return path


def _store_alias(d: Path) -> None:
    _script(d / "python3", f'echo "{ALIAS_MARK}" >&2\nexit 9009\n')


@pytest.fixture(scope="module", autouse=True)
def _yaml_python(tmp_path_factory):
    """The entry points run with a HOME of their own, so a PyYAML in the user's site-packages (pip --user) or in
    the environment the tests run in would be out of reach of REAL. This venv names its folder instead."""
    global YAML_PY
    yaml = pytest.importorskip("yaml")
    venv = tmp_path_factory.mktemp("yaml") / "venv"
    subprocess.run([REAL, "-m", "venv", "--without-pip", str(venv)], check=True)
    [site] = venv.glob("lib/python*/site-packages")
    (site / "yaml.pth").write_text(f"{Path(yaml.__file__).resolve().parents[1]}\n", encoding="utf-8")
    YAML_PY = str(venv / "bin" / "python")


def _python(d: Path, name: str = "python", target: str | None = None) -> None:
    _script(d / name, f'exec "{target or YAML_PY}" "$@"\n')


def _launcher(d: Path) -> None:
    _script(d / "py", f'[ "$1" = "-3" ] && shift\nexec "{YAML_PY}" "$@"\n')


def _tools(d: Path, names=("git", "sed", "grep", "date", "tr", "wc", "dirname",
                           "cat", "head", "ln", "mkdir", "rm", "chmod", "uname",
                           "env", "bash", "readlink", "pwd", "sh")) -> None:
    for name in names:
        found = shutil.which(name)
        if found and not (d / name).exists():
            (d / name).symlink_to(found)


def _env(bin_dir: Path, home: Path) -> dict:
    return {"PATH": str(bin_dir), "HOME": str(home), "LC_ALL": "C"}


def _resolve(bin_dir: Path, home: Path) -> tuple[str, str]:
    out = subprocess.run(
        ["/bin/sh", "-c", '. "$0" || :; printf "%s\\n%s\\n" "$PY_ANY" "$PY"', str(LIB)],
        env=_env(bin_dir, home), capture_output=True, text=True, check=True)
    any_, yaml_ = (out.stdout.split("\n") + ["", ""])[:2]
    return any_, yaml_


def _alias_answers(bin_dir: Path, home: Path) -> bool:
    out = subprocess.run(["/bin/sh", "-c", "python3 -c 'pass'"], env=_env(bin_dir, home),
                         capture_output=True, text=True)
    # 9009 on Windows; a POSIX shell keeps only the low byte of it.
    return out.returncode == 9009 % 256 and ALIAS_MARK in out.stderr


@pytest.fixture()
def bin_dir(tmp_path):
    d = tmp_path / "bin"
    d.mkdir()
    _store_alias(d)
    return d


# ── the resolver ─────────────────────────────────────────────────────────────

def test_resolver_skips_the_store_alias_for_python(bin_dir, tmp_path):
    _python(bin_dir)
    assert _alias_answers(bin_dir, tmp_path)
    assert _resolve(bin_dir, tmp_path) == ("python", "python")


def test_resolver_asks_the_launcher_for_its_interpreter(bin_dir, tmp_path):
    _launcher(bin_dir)
    assert _alias_answers(bin_dir, tmp_path)
    any_, yaml_ = _resolve(bin_dir, tmp_path)
    # One path a caller can quote, not the two words `py -3`.
    assert os.path.realpath(any_) == REAL
    assert os.path.realpath(yaml_) == REAL


def test_resolver_keeps_a_python_without_yaml_apart(tmp_path):
    venv = tmp_path / "venv"
    subprocess.run([REAL, "-m", "venv", "--without-pip", str(venv)], check=True)
    no_yaml = venv / "bin" / "python3"
    assert subprocess.run([str(no_yaml), "-c", "import yaml"],
                          capture_output=True).returncode != 0
    d = tmp_path / "bin"
    d.mkdir()
    _python(d, "python3", str(no_yaml))
    _python(d)
    assert _resolve(d, tmp_path) == ("python3", "python")


# ── the pre-commit hook ──────────────────────────────────────────────────────

def _git(root: Path, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def test_hook_checks_do_not_run_the_store_alias(bin_dir, tmp_path):
    """A check run through python3 would fail on the alias and print a warning
    about a problem that does not exist."""
    _python(bin_dir)
    _tools(bin_dir)
    assert _alias_answers(bin_dir, tmp_path)
    root = tmp_path / "repo"
    (root / "scripts" / "hooks").mkdir(parents=True)
    (root / "scripts" / "lib").mkdir()
    shutil.copy2(HOOK, root / "scripts" / "hooks" / "pre-commit")
    shutil.copy2(LIB, root / "scripts" / "lib" / "bridge-python.sh")
    # A stand-in for one always-on check: passes whenever a real Python runs it.
    (root / "scripts" / "measure-context.py").write_text("raise SystemExit(0)\n")
    (root / "work").mkdir()
    (root / "work" / "log.md").write_text("# log\n")
    (root / "skills").mkdir()
    (root / "skills" / "note.md").write_text("x\n")
    _git(root, "init", "-q", "-b", "user/test")
    _git(root, "add", "-A")
    out = subprocess.run(["/bin/sh", "scripts/hooks/pre-commit"], cwd=root,
                         env=_env(bin_dir, tmp_path), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert ALIAS_MARK not in out.stderr, out.stderr
    assert "BUDGET" not in out.stderr, out.stderr


def test_hook_runs_no_script_through_a_bare_python3():
    """Every check the hook runs goes through the resolved interpreter. The
    hints it prints may name python3 for a reader; a command may not."""
    bad = []
    for n, line in enumerate(HOOK.read_text(encoding="utf-8").splitlines(), 1):
        code = line.split("#", 1)[0] if not line.lstrip().startswith("#") else ""
        code = code.replace('\\"', "")
        # drop quoted strings: messages, not commands
        stripped, quote = [], None
        for ch in code:
            if quote:
                quote = None if ch == quote else quote
            elif ch in "\"'":
                quote = ch
            else:
                stripped.append(ch)
        bare = "".join(stripped)
        # a bare python3 outside a message, or a script started through its own
        # shebang (which names python3 too)
        if re.search(r"(^|[^\w./-])python3\s", bare) or re.search(r"(^|&&|\|\||;|\{)\s*scripts/\S+\.py", code):
            bad.append(f"{n}: {line.strip()}")
    assert not bad, "\n".join(bad)


# ── bin/bridge-attach and bin/setup ──────────────────────────────────────────

def test_bridge_attach_does_not_exec_the_store_alias(bin_dir, tmp_path):
    _python(bin_dir)
    _tools(bin_dir)
    assert _alias_answers(bin_dir, tmp_path)
    out = subprocess.run([str(ROOT / "bin" / "bridge-attach"), "plan", "claude"],
                         cwd=tmp_path, env=_env(bin_dir, tmp_path),
                         capture_output=True, text=True, timeout=60)
    assert ALIAS_MARK not in out.stderr, out.stderr
    assert out.returncode != 9009 % 256


def test_setup_finds_python_past_the_store_alias(bin_dir, tmp_path):
    _python(bin_dir)
    _tools(bin_dir)
    assert _alias_answers(bin_dir, tmp_path)
    repo = tmp_path / "repo"
    (repo / "bin").mkdir(parents=True)
    (repo / "skills" / "bridge-onboard").mkdir(parents=True)
    (repo / "scripts" / "hooks").mkdir(parents=True)
    (repo / "scripts" / "lib").mkdir()
    shutil.copy2(ROOT / "bin" / "setup", repo / "bin" / "setup")
    shutil.copy2(LIB, repo / "scripts" / "lib" / "bridge-python.sh")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    out = subprocess.run([str(repo / "bin" / "setup")], cwd=repo,
                         env=_env(bin_dir, tmp_path), capture_output=True,
                         text=True, timeout=60)
    assert "OK  PyYAML importable" in out.stdout, out.stdout + out.stderr
    assert ALIAS_MARK not in out.stdout + out.stderr


# ------------------------------------------------------------------ the Python 3.9 floor
# macOS ships 3.9 as `python3`, and docs/install.md points there. A `X | None`
# annotation is evaluated when the module loads, so without `from __future__ import
# annotations` one such line stops the whole script. CI also starts the entry points
# under a real 3.9 (job `python-floor`).

def _sources() -> list[str]:
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "scripts/*.py", "skills/*.py"],
                         check=True, capture_output=True, text=True).stdout.split("\n")
    return [p for p in out if p and "/tests/" not in p and (ROOT / p).is_file()]


def _evaluated_unions(source: str) -> list[int]:
    tree = ast.parse(source)
    if any(isinstance(n, ast.ImportFrom) and n.module == "__future__"
           and any(a.name == "annotations" for a in n.names) for n in tree.body):
        return []
    lines = []
    for node in ast.walk(tree):
        found = []
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = node.args
            args = [*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg]
            found = [x.annotation for x in args if x is not None and x.annotation] + [node.returns]
        elif isinstance(node, ast.AnnAssign):
            found = [node.annotation]
        for annotation in filter(None, found):
            if any(isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr) for n in ast.walk(annotation)):
                lines.append(annotation.lineno)
    return lines


def test_no_union_annotation_is_evaluated_at_load():
    bad = {p: lines for p in _sources()
           if (lines := _evaluated_unions((ROOT / p).read_text(encoding="utf-8")))}
    assert bad == {}, f"add `from __future__ import annotations`: {bad}"


def test_the_check_sees_a_union_and_accepts_the_import():
    line = "def f(x: int | None): ...\n"
    assert _evaluated_unions(line) == [1]
    assert _evaluated_unions("from __future__ import annotations\n" + line) == []
