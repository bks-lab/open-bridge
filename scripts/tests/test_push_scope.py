"""The pre-push guard asks the scope router, so its net is as wide as the tiers.

`USER_PATHS` in scripts/hooks/pre-push is a list of known private places. What it
does not name used to pass: `rules/user/`, `docs/user/`, an org skill, a personal
theme. scripts/lib/push_scope.py asks `classify_file()` about every file the
pushed commits add or change, read as the commit holds it, not as the working
tree does.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "scripts" / "hooks" / "pre-push"
PUBLIC = "https://github.com/bks-lab/open-bridge.git"
ZERO = "0" * 40


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def commit(root: Path, files: dict[str, str | None], message: str = "change") -> str:
    for name, text in files.items():
        path = root / name
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", message)
    return git(root, "rev-parse", "HEAD")


@pytest.fixture
def clone(tmp_path):
    root = tmp_path / "clone"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "t@example.org")
    git(root, "config", "user.name", "t")
    base = commit(root, {"docs/x.md": "# core\n"}, "base")
    git(root, "remote", "add", "pub", PUBLIC)
    git(root, "update-ref", "refs/remotes/pub/main", base)
    git(root, "checkout", "-q", "-b", "feature/x")
    return root


def push(root: Path, hook: Path = HOOK, remote: str = "pub", url: str = PUBLIC, **env: str):
    line = f"refs/heads/feature/x {git(root, 'rev-parse', 'HEAD')} refs/heads/feature/x {ZERO}\n"
    return subprocess.run(["sh", str(hook), remote, url], cwd=root, input=line,
                          capture_output=True, text=True, env={**os.environ, **env})


SKILL = "---\nname: x\ndescription: x\nmetadata:\n  scope: {}\n---\n"


@pytest.mark.parametrize("files", [
    {"rules/user/mine.md": "x\n"},
    {"rules/org/ours.md": "x\n"},
    {"docs/user/plan.md": "x\n"},
    {"docs/plan.md": "---\nscope: user\n---\nx\n"},
    {"protocols/standing-orders/user/mine.md": "x\n"},
    {"work/reports/2026/r.md": "x\n"},
    {"bridge-config.yaml.bak": "x\n"},
    {"scripts/mine.py": "x\n"},
    {"skills/ours/SKILL.md": SKILL.format("org"), "skills/ours/references/a.md": "x\n"},
    {"themes/mine.yaml": "meta:\n  scope: personal\n"},
], ids=lambda f: next(iter(f)))
def test_a_file_of_another_tier_is_blocked_and_named(clone, files):
    commit(clone, files)
    done = push(clone)
    assert done.returncode == 1, done.stderr
    assert next(iter(files)) in done.stderr


@pytest.mark.parametrize("files", [
    {"docs/new.md": "x\n"},
    {"rules/new.md": "---\nscope: core\n---\n"},
    {"skills/shared/SKILL.md": SKILL.format("core"), "skills/shared/references/a.md": "x\n"},
    {"infra/remotes/_template.yaml": "x: 1\n"},
    {".gitignore": "x\n", "work/templates/day.md": "x\n", "work/_learning/README.md": "x\n"},
], ids=lambda f: next(iter(f)))
def test_core_work_still_flows(clone, files):
    commit(clone, files)
    done = push(clone)
    assert done.returncode == 0, done.stderr


def test_the_commit_decides_not_the_working_tree(clone):
    commit(clone, {"docs/plan.md": "---\nscope: user\n---\nx\n"})
    (clone / "docs/plan.md").write_text("# looks core now, uncommitted\n", encoding="utf-8")
    assert push(clone).returncode == 1


def test_added_and_deleted_again_is_still_in_the_history(clone):
    commit(clone, {"rules/user/mine.md": "x\n"})
    commit(clone, {"rules/user/mine.md": None})
    assert push(clone).returncode == 1


def test_deleting_a_file_publishes_nothing(clone):
    git(clone, "checkout", "-q", "main")
    base = commit(clone, {"skills/old/SKILL.md": SKILL.format("core"), "scripts/gone.py": "x\n"})
    git(clone, "update-ref", "refs/remotes/pub/main", base)
    git(clone, "checkout", "-q", "-B", "feature/x")
    commit(clone, {"skills/old/SKILL.md": None, "scripts/gone.py": None})
    done = push(clone)
    assert done.returncode == 0, done.stderr


def test_what_a_public_remote_already_has_is_not_judged_again(clone):
    """A fresh fork has no tracking refs, so its commit set is the whole history."""
    base = commit(clone, {"scripts/retired.py": "x\n"})
    git(clone, "update-ref", "refs/remotes/pub/main", base)
    git(clone, "remote", "add", "fork", "https://github.com/obfixture-nobody/fork.git")
    commit(clone, {"docs/x.md": "# more\n"})
    done = push(clone, remote="fork", url="https://github.com/obfixture-nobody/fork.git")
    assert done.returncode == 0, done.stderr


def test_a_non_ascii_name_is_judged(clone):
    commit(clone, {"rules/user/Prüfung.md": "x\n"})
    assert push(clone).returncode == 1


def test_a_router_that_cannot_run_blocks(clone, tmp_path):
    """A net that cannot see is not a net: no router, no push."""
    broken = tmp_path / "broken" / "scripts"
    (broken / "hooks").mkdir(parents=True)
    (broken / "lib").mkdir()
    (broken / "hooks" / "pre-push").write_bytes(HOOK.read_bytes())
    for name in ("remote-class.sh", "bridge-python.sh", "push_scope.py"):
        source = REPO / "scripts" / "lib" / name
        if source.exists():
            (broken / "lib" / name).write_bytes(source.read_bytes())
    commit(clone, {"docs/new.md": "x\n"})
    done = push(clone, hook=broken / "hooks" / "pre-push")
    assert done.returncode == 1
    assert "scope router" in done.stderr


def test_tree_mode_lists_what_is_not_core():
    done = subprocess.run(["python3", str(REPO / "scripts/lib/push_scope.py"), "--tree"], cwd=REPO,
                          input="docs/structure.md\nrules/user/mine.md\nwork/templates/day.md\n",
                          capture_output=True, text=True, check=True)
    assert done.stdout == "rules/user/mine.md\n"
