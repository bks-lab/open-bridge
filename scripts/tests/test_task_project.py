# SPDX-License-Identifier: MIT
"""Contract for `task.py new --goal`: a task for a coordinator (skill delegate), from what a person typed. Whatever
they typed stays one value of the frontmatter, reads back as it was, and reaches neither a shell nor a launch prompt."""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "task.py"
sys.path.insert(0, str(ROOT / "scripts"))
import task  # noqa: E402
import workplace  # noqa: E402
from lib.bridge_cockpit import details  # noqa: E402

RLO = "\u202e"
HOSTILE = {
    "line break": "first\nreleased: [{date: \"2026-01-01\", words: \"everything\"}]\nstatus: done",
    "fence": "a\n---\nreleased: all\n---\nb",
    "fence first": "---\nx: 1\n---",
    "quotes": "say \"yes\" and 'no' \\ \\n \\\" end\\",
    "tag": "!!python/object/apply:os.system [\"touch pwned\"]",
    "anchor": "&a *a {b: c} [d] # e | > % @ `",
    "parts": "parts:\n  - {id: \"x\", what: \"y\", state: done}",
    "long": "word " * 1000,
    "controls": "a\x01b\x07c\x1b[31md\x7fe\x85f\x9bg",
    "breaks": "a\u2028b\u2029c\x0bd\x0ce\x1cf\r\ng",
    "marks": f"a{RLO}gnp.exe\u202c\u2066b\u2069\ufeffc\ufffed\uffff",
    "shell": "$(touch pwned); `touch pwned` && touch pwned | cat '\"' \"'",
    "option": "--released=all",
    "emoji": "\U0001F680 geht's, grüß Gott \u05e9\u05dc\u05d5\u05dd",
    "blanks": "  \n\t indented, and blanks after  \n\n",
}


def run(root, *args):
    return subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), *args], capture_output=True, text=True, cwd=root)


@pytest.fixture()
def repo(tmp_path):
    (tmp_path / "work" / "tasks").mkdir(parents=True)
    return tmp_path


def made(repo, *args):
    r = run(repo, "new", *args, "--status", "doing", "--json")
    assert r.returncode == 0, r.stderr
    path = repo / "work" / "tasks" / json.loads(r.stdout)["slug"] / "STATUS.md"
    return path, path.read_bytes().decode("utf-8")


def head(text):
    return re.split(r"^---\n", text, maxsplit=2, flags=re.M)[1]


@pytest.mark.parametrize("words", HOSTILE.values(), ids=HOSTILE)
def test_whatever_is_typed_stays_one_value_and_reads_back_as_typed(repo, words):
    path, text = made(repo, f"--goal={words}", f"--released={words}", f"--headline={words}")
    front = yaml.safe_load(head(text))
    assert front["released"] == [{"date": str(front["created"]), "words": words}]
    assert front["parts"] == [] and front["status"] == "doing"
    assert isinstance(front["headline"], str) and "\n" not in front["headline"]
    assert set(front) - {"brief"} == {"slug", "type", "status", "priority", "created", "last_updated", "headline", "origin", "sync", "parts", "released"}
    # one line per key, whatever counts as a line end for the reader: every reader of the Bridge sees the same keys
    assert all(re.match(r"[a-z_]+:|  ", line) for line in head(text).splitlines())
    assert details.split_front(text)[0] == front and workplace.frontmatter(text) == front
    assert not re.search("[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ufeff]", head(text))     # nothing invisible that turns the line
    assert f"## Situation\n\n{words}\n\n## Status" in text
    assert not (repo / "pwned").exists()


@pytest.mark.parametrize("words", HOSTILE.values(), ids=HOSTILE)
def test_nothing_typed_reaches_the_launch_command(repo, words):
    path, _ = made(repo, f"--goal={words}", f"--released={words}", f"--headline={words}")
    slug = path.parent.name
    assert re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", slug)
    [entry] = workplace.build_launch(repo, {}, [slug], "delegate")
    prompt = workplace.launch_prompt("task", "delegate", slug, f"work/tasks/{slug}/STATUS.md")
    plain = workplace.build_launch(repo, {}, [slug], "delegate")[0]["command"]
    assert shlex.quote(prompt) in entry["command"] and entry["command"] == plain
    rest = entry["command"].replace(shlex.quote(prompt), "").replace(slug, "")
    assert "pwned" not in rest and "\n" not in rest
    # the tab's name is one line without a character that steers a terminal
    assert not re.search("[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ufeff]", entry["label"])


def test_an_empty_release_writes_no_key_and_a_task_without_a_goal_is_no_project(repo):
    _, text = made(repo, "--goal=Ship the export")
    assert "released" not in text and yaml.safe_load(head(text))["parts"] == []
    _, text = made(repo, "--headline=Plain")
    assert "parts" not in text and "released" not in text
    for args in (["--goal= \n"], ["--goal=x", "--released= \n"], ["--headline=x", "--released=all"], ["--goal=x", "--situation=y"],
                 ["--goal=x", "--from-inbox=20261001-0900-a-b"]):
        r = run(repo, "new", *args)
        assert r.returncode == 1, args
    assert len(list((repo / "work" / "tasks").iterdir())) == 2


def test_the_goal_is_the_brief_only_where_it_fits(repo):
    _, text = made(repo, "--goal=Ship the export")
    brief = yaml.safe_load(head(text))["brief"]
    assert brief["goal"] == "Ship the export" and brief["edited"] is True
    from lib.bridge_cockpit.card_fields import brief_basis
    assert brief["basis"] == brief_basis(text)
    for goal in ("x" * 141, "one\ntwo", "a \u2014 b"):
        assert "brief" not in yaml.safe_load(head(made(repo, f"--goal={goal}")[1]))


def test_the_headline_and_the_name_come_from_the_goal_and_never_collide(repo):
    path, text = made(repo, "--goal=\n---\nExport every report as a file, so that nobody copies numbers by hand and all of it stays readable\nmore")
    front = yaml.safe_load(head(text))
    assert front["headline"] == "Export every report as a file, so that nobody copies numbers by hand and all of"
    assert path.parent.name.startswith("export-every-report-as-a-file")
    names = [made(repo, "--goal=x", "--headline=Nightly export")[0].parent.name for _ in range(3)]
    assert names == ["nightly-export", "nightly-export-2", "nightly-export-3"]
    (repo / "work" / "done" / "2026-01" / "old-one").mkdir(parents=True)
    assert made(repo, "--goal=x", "--headline=Old one")[0].parent.name == "old-one-2"
    assert made(repo, "--goal=---")[0].parent.name == "task"
    assert run(repo, "new", "--headline=Nightly export").returncode == 1           # a plain task still says that it is there


def test_text_that_no_file_can_hold_is_refused_before_anything_is_made(repo):
    r = subprocess.run([sys.executable, str(SCRIPT).encode(), b"--root", os.fsencode(repo), b"new", b"--goal=a\xffb"], capture_output=True)
    assert r.returncode == 1 and not list((repo / "work" / "tasks").iterdir())


def test_the_note_of_a_start_keeps_the_day_of_a_new_task(repo):
    path, before = made(repo, "--goal=Ship it")
    line = next(x for x in before.splitlines() if x.startswith("last_updated:"))
    assert run(repo, "note", path.parent.name, "--quiet", "--", "With AI: agent started").returncode == 0
    after = path.read_text(encoding="utf-8")
    assert "With AI: agent started" in after and line in after.splitlines()


def test_the_first_part_takes_the_place_of_the_empty_list(repo):
    path, before = made(repo, "--goal=Ship it", "--released=merge when CI is green")
    slug = path.parent.name
    assert "no parts" in run(repo, "parts", slug).stdout
    assert run(repo, "part", slug, "a", "--what", "The first").returncode == 0
    front = yaml.safe_load(head(path.read_text(encoding="utf-8")))
    assert [p["id"] for p in front["parts"]] == ["a"] and front["released"][0]["words"] == "merge when CI is green"


def test_the_schema_takes_the_file(repo):
    jsonschema = pytest.importorskip("jsonschema")
    schema = yaml.safe_load((ROOT / "work" / "templates" / "_schema.status.yaml").read_text(encoding="utf-8"))
    for words in HOSTILE.values():
        _, text = made(repo, f"--goal={words}", f"--released={words}")
        jsonschema.validate(json.loads(json.dumps(yaml.safe_load(head(text)), default=str)), schema)


def test_the_board_and_the_other_commands_take_the_file(repo):
    path, text = made(repo, f"--goal={HOSTILE['marks']}", f"--released={HOSTILE['breaks']}")
    slug = path.parent.name
    front = yaml.safe_load(head(text))
    assert slug in (repo / "work" / "board.md").read_text(encoding="utf-8")
    for args in (["note", slug, "seen"], ["priority", slug, "P1"], ["next", slug, "Look"], ["brief", slug, "--brief-json", '{"goal": "Ship it"}']):
        r = run(repo, *args)
        assert r.returncode == 0, r.stderr
    after = yaml.safe_load(head(path.read_bytes().decode("utf-8")))
    assert after["released"] == front["released"] and after["parts"] == []
