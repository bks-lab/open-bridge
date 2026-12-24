# SPDX-License-Identifier: MIT
"""Contract for `task.py part` and `task.py parts`: the parts of a task that several agents build, in the `parts:`
block of its STATUS.md. A part is done only with something to show and a check by somebody else, none starts before
what it needs, and what GitHub says beats what the file says."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "task.py"
sys.path.insert(0, str(ROOT / "scripts"))
from lib import parts as P  # noqa: E402

STATUS = ("# yaml-language-server: $schema=../../templates/_schema.status.yaml\n---\nslug: alpha   # keep me\nstatus: doing\n"
          "last_updated: 2026-09-01\nrelated:\n  - a.md\n---\n\n# Alpha\n\n- [ ] one\n")


def run(root, *args, env=None):
    return subprocess.run([sys.executable, str(SCRIPT), "--root", str(root), *args], capture_output=True, text=True, env=env)


@pytest.fixture()
def repo(tmp_path):
    d = tmp_path / "work" / "tasks" / "alpha"
    d.mkdir(parents=True)
    (d / "STATUS.md").write_text(STATUS, encoding="utf-8")
    return tmp_path


def text(repo):
    return (repo / "work" / "tasks" / "alpha" / "STATUS.md").read_text(encoding="utf-8")


def front(repo):
    return yaml.safe_load(text(repo).split("---\n", 2)[1])


def ok(repo, *args):
    r = run(repo, *args)
    assert r.returncode == 0, r.stderr
    return r.stdout


def refused(repo, *args):
    before = text(repo)
    r = run(repo, *args)
    assert r.returncode == 1 and text(repo) == before, r.stdout
    return r.stderr


def test_a_part_is_added_and_changed_as_one_line_and_the_rest_of_the_file_stays(repo):
    ok(repo, "part", "alpha", "fold", "--what", 'Block "folds": on an asking point')
    ok(repo, "part", "alpha", "docs", "--what", "Guide says so", "--needs", "fold")
    ok(repo, "part", "alpha", "fold", "--state", "building", "--repo", "acme/app", "--branch", "feat/fold")
    assert front(repo)["parts"] == [
        {"id": "fold", "what": 'Block "folds": on an asking point', "state": "building", "repo": "acme/app", "branch": "feat/fold"},
        {"id": "docs", "what": "Guide says so", "state": "open", "needs": ["fold"]}]
    new = text(repo)
    assert "slug: alpha   # keep me\n" in new and new.endswith("# Alpha\n\n- [ ] one\n") and "related:\n  - a.md\n" in new
    assert sum(ln.startswith("  - {id: ") for ln in new.splitlines()) == 2


def test_a_new_part_says_what_it_delivers(repo):
    assert "--what" in refused(repo, "part", "alpha", "fold", "--state", "building")
    assert "say what changes" in refused(repo, "part", "alpha", "fold")
    assert "id" in refused(repo, "part", "alpha", "Not A Slug", "--what", "x")


def test_nothing_starts_before_what_it_needs(repo):
    ok(repo, "part", "alpha", "a", "--what", "first")
    ok(repo, "part", "alpha", "b", "--what", "second", "--needs", "a")
    assert "needs a" in refused(repo, "part", "alpha", "b", "--state", "building")
    ok(repo, "part", "alpha", "a", "--state", "decision")
    assert "needs a" in refused(repo, "part", "alpha", "b", "--state", "building"), "an unchecked part is no ground to build on"
    ok(repo, "part", "alpha", "a", "--checked", "second agent ran the suite")
    ok(repo, "part", "alpha", "b", "--state", "building")


def test_needs_name_parts_that_exist_and_make_no_circle(repo):
    ok(repo, "part", "alpha", "a", "--what", "first")
    assert "ghost" in refused(repo, "part", "alpha", "a", "--needs", "ghost")
    ok(repo, "part", "alpha", "b", "--what", "second", "--needs", "a")
    assert "circle" in refused(repo, "part", "alpha", "a", "--needs", "b")
    assert "circle" in refused(repo, "part", "alpha", "a", "--needs", "a")
    assert "b: needs a" in refused(repo, "part", "alpha", "a", "--remove")
    ok(repo, "part", "alpha", "b", "--needs", "")
    ok(repo, "part", "alpha", "a", "--remove")
    assert [p["id"] for p in front(repo)["parts"]] == ["b"]
    ok(repo, "part", "alpha", "b", "--remove")
    assert "parts" not in front(repo)


def test_done_takes_something_to_show_and_a_check(repo):
    ok(repo, "part", "alpha", "a", "--what", "first")
    assert "--checked" in refused(repo, "part", "alpha", "a", "--state", "done", "--pr", "acme/app#7")
    assert "--pr or --result" in refused(repo, "part", "alpha", "a", "--state", "done", "--checked", "ran it")
    ok(repo, "part", "alpha", "a", "--state", "done", "--pr", "acme/app#7", "--checked", "ran it")
    assert "owner/repo#number" in refused(repo, "part", "alpha", "a", "--pr", "#7")


def test_two_parts_never_build_on_the_same_branch(repo):
    ok(repo, "part", "alpha", "a", "--what", "first", "--repo", "acme/app", "--branch", "feat/x", "--state", "building")
    err = refused(repo, "part", "alpha", "b", "--what", "second", "--repo", "acme/app", "--branch", "feat/x", "--state", "building")
    assert "feat/x" in err
    ok(repo, "part", "alpha", "b", "--what", "second", "--repo", "acme/site", "--branch", "feat/x", "--state", "building")


def test_the_list_says_what_can_start_and_what_waits_for_the_person(repo):
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "done", "--result", "deliverables/a.md", "--checked", "read it")
    ok(repo, "part", "alpha", "b", "--what", "second", "--needs", "a")
    ok(repo, "part", "alpha", "c", "--what", "third", "--needs", "b")
    ok(repo, "part", "alpha", "d", "--what", "fourth", "--state", "decision")
    out = json.loads(ok(repo, "parts", "alpha", "--json"))
    assert (out["done"], out["total"], out["can_start"], out["waits_for_you"]) == (1, 4, ["b"], ["d"])
    said = ok(repo, "parts", "alpha")
    assert "1 of 4 done" in said and "can start: b" in said and "waits for you: d" in said


def test_a_task_without_parts_says_so(repo):
    assert "no parts" in ok(repo, "parts", "alpha")


def test_a_block_written_by_hand_is_checked_when_it_is_read(repo):
    p = repo / "work" / "tasks" / "alpha" / "STATUS.md"
    p.write_text(STATUS.replace("related:", "parts:\n  - id: a\n    what: first\n    state: finished\n  - id: a\n    what: again\n    state: open\nrelated:"))
    r = run(repo, "parts", "alpha")
    assert r.returncode == 1 and "finished" in r.stderr and "twice" in r.stderr
    p.write_text(STATUS.replace("related:", "parts:\n  - id: a\n    what: first\n    state: open\nrelated:"))
    ok(repo, "part", "alpha", "a", "--state", "building")
    assert front(repo)["parts"] == [{"id": "a", "what": "first", "state": "building"}] and front(repo)["related"] == ["a.md"]


def test_github_beats_the_file(repo):
    parts = [{"id": "a", "what": "x", "state": "decision", "pr": "acme/app#7"}, {"id": "b", "what": "x", "state": "done", "pr": "acme/app#8"},
             {"id": "c", "what": "x", "state": "checking", "pr": "acme/app#9"}, {"id": "d", "what": "x", "state": "building", "pr": "acme/app#10"},
             {"id": "e", "what": "x", "state": "done", "pr": "acme/app#11"}]
    states = {"acme/app#7": {"state": "MERGED", "merged": True}, "acme/app#8": {"state": "OPEN", "merged": False},
              "acme/app#9": {"state": "CLOSED", "merged": False}, "acme/app#10": {"state": "unknown"}, "acme/app#11": {"state": "MERGED", "merged": True}}
    said = P.live_notes(parts, states)
    assert [n.split(":")[0] for n in said] == ["a", "b", "c", "d"]
    assert "merged" in said[0] and "open" in said[1] and "closed" in said[2] and "unknown" in said[3]


def test_the_schema_knows_the_same_fields_and_states():
    schema = yaml.safe_load((ROOT / "work" / "templates" / "_schema.status.yaml").read_text(encoding="utf-8"))
    item = schema["properties"]["parts"]["items"]
    assert item["additionalProperties"] is False
    assert tuple(item["properties"]) == P.FIELDS and tuple(item["properties"]["state"]["enum"]) == P.STATES
