"""The card's agent version follows the release, unless agent.yaml pins one.

resolve_version() order: an explicit ``version:`` in agent.yaml wins (a repo
whose release tool stamps it, such as semantic-release, keeps working); else
the nearest release tag ``v<semver>`` reachable from the agent's checkout;
else ``0.0.0+g<short sha>`` so the card still names the exact code; else
``0.0.0``. Nobody has to bump a number by hand.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from _runtime.config import resolve_version


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True,
        env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
             "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
             "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"},
    ).stdout.strip()


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    (tmp_path / "agents" / "demo").mkdir(parents=True)
    (tmp_path / "agents" / "demo" / "agent.yaml").write_text("name: demo\n", "utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def test_explicit_version_wins(repo: Path) -> None:
    _git(repo, "tag", "v0.9.0")
    assert resolve_version("2.3.4", repo / "agents" / "demo") == "2.3.4"


def test_release_tag_when_no_version(repo: Path) -> None:
    _git(repo, "tag", "v0.247.0")
    (repo / "x").write_text("x", "utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "after the release")
    assert resolve_version(None, repo / "agents" / "demo") == "0.247.0"


def test_non_release_tags_are_ignored(repo: Path) -> None:
    _git(repo, "tag", "v0.1.0")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "more")
    _git(repo, "tag", "nightly")
    assert resolve_version("", repo / "agents" / "demo") == "0.1.0"


def test_short_sha_without_tags(repo: Path) -> None:
    sha = _git(repo, "rev-parse", "--short", "HEAD")
    assert resolve_version(None, repo / "agents" / "demo") == f"0.0.0+g{sha}"


def test_no_git_falls_back(tmp_path: Path) -> None:
    assert resolve_version(None, tmp_path) == "0.0.0"


def test_numeric_yaml_version_is_kept_as_text() -> None:
    assert resolve_version(1.1, Path("/nonexistent")) == "1.1"
