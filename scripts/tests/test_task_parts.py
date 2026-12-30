# SPDX-License-Identifier: MIT
"""Contract for `task.py part` and `task.py parts`: the parts of a task that several agents build, in the `parts:`
block of its STATUS.md. A part is done only with something to show and a check by somebody else, none starts before
what it needs, and what GitHub says beats what the file says."""
from __future__ import annotations

import json
import re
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
    (repo / "work" / "tasks" / "alpha" / "deliverables").mkdir()
    (repo / "work" / "tasks" / "alpha" / "deliverables" / "a.md").write_text("x")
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


# ---------------------------------------------------------------- what the first independent check broke

HAND = "parts:\n  - id: a\n    what: first\n    state: open\n"


def write(repo, block, body=STATUS):
    (repo / "work" / "tasks" / "alpha" / "STATUS.md").write_text(body.replace("related:", block + "related:"), encoding="utf-8")


def test_an_unreadable_frontmatter_never_reads_as_no_parts(repo):
    write(repo, HAND + "origin: mail from Kim: please\n")
    assert "cannot be read" in refused(repo, "part", "alpha", "c", "--what", "third")
    r = run(repo, "parts", "alpha")
    assert r.returncode == 1 and "cannot be read" in r.stderr


@pytest.mark.parametrize("name", ["1", "2026-12-24", "no", "null", "1e3"])
def test_an_id_stays_text_whatever_yaml_would_make_of_it(repo, name):
    ok(repo, "part", "alpha", name, "--what", "first")
    ok(repo, "part", "alpha", "b", "--what", "second", "--needs", name)
    ok(repo, "part", "alpha", name, "--state", "building")
    assert [p["id"] for p in front(repo)["parts"]] == [name, "b"]
    write(repo, HAND.replace("id: a", f"id: {name}"))
    r = run(repo, "parts", "alpha")
    assert r.returncode in (0, 1) and "Traceback" not in r.stderr


@pytest.mark.parametrize("block", [
    "parts:\n  - {id: a, what: first, state: open}\n# between\n  - {id: b, what: second, state: open}\n",
    "parts:\n  - {id: a, what: first, state: open}   # Kim asked for it\n",
    "parts:\n  -\n    id: a\n    what: first\n    state: open\n  # inside\n",
    "parts: [\n  {id: a, what: first, state: open}\n]\n"])
def test_a_list_written_in_a_shape_it_cannot_keep_is_refused_not_mangled(repo, block):
    write(repo, block)
    refused(repo, "part", "alpha", "a", "--state", "building")


def test_a_dash_alone_on_its_line_is_kept(repo):
    write(repo, "parts:\n-\n  id: a\n  what: first\n  state: open\n-\n  id: b\n  what: second\n  state: open\n")
    ok(repo, "part", "alpha", "a", "--state", "building")
    assert [p["state"] for p in front(repo)["parts"]] == ["building", "open"] and front(repo)["related"] == ["a.md"]


def test_done_and_checked_wait_for_what_they_need_too(repo):
    ok(repo, "part", "alpha", "a", "--what", "first")
    ok(repo, "part", "alpha", "b", "--what", "second", "--needs", "a")
    done = ("--checked", "ran it", "--pr", "acme/app#7")
    assert "needs a" in refused(repo, "part", "alpha", "b", "--state", "done", *done)
    assert "needs a" in refused(repo, "part", "alpha", "b", "--state", "decision", *done)
    ok(repo, "part", "alpha", "b", "--state", "decision")   # a question may come up before the work does


def test_blank_words_and_a_missing_file_are_no_proof(repo):
    ok(repo, "part", "alpha", "a", "--what", "first")
    assert "--checked" in refused(repo, "part", "alpha", "a", "--state", "done", "--checked", " ", "--pr", "acme/app#7")
    assert "no file" in refused(repo, "part", "alpha", "a", "--state", "done", "--checked", "read it", "--result", "x.md")
    (repo / "work" / "tasks" / "alpha" / "x.md").write_text("x")
    ok(repo, "part", "alpha", "a", "--state", "done", "--checked", "read it", "--result", "x.md")


def test_the_same_branch_is_the_same_whatever_its_repository_is_written_like(repo):
    ok(repo, "part", "alpha", "a", "--what", "first", "--repo", "Acme/App", "--branch", "feat/x", "--state", "building")
    b = ("part", "alpha", "b", "--what", "second", "--branch", "feat/x", "--state", "building")
    assert "feat/x" in refused(repo, *b, "--repo", "acme/app")
    assert "--repo" in refused(repo, *b)
    ok(repo, *b, "--repo", "shoplist")      # a repository without a GitHub name has one too


def test_what_landed_without_a_pull_request_is_said_in_words(repo):
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "decision", "--checked", "ran it")
    assert "no file" in refused(repo, "part", "alpha", "a", "--state", "done", "--result", "..")
    assert "no file" in refused(repo, "part", "alpha", "a", "--state", "done", "--result", "deliverables/gone.html")
    ok(repo, "part", "alpha", "a", "--state", "done", "--result", "merged to main 179245b")


def test_a_part_goes_back_while_another_builds_on_it_and_the_list_says_so(repo):
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "decision", "--checked", "ran it")
    ok(repo, "part", "alpha", "b", "--what", "second", "--needs", "a", "--state", "building")
    out = ok(repo, "part", "alpha", "a", "--state", "building")
    assert "b builds on a, which is not checked" in out
    ok(repo, "part", "alpha", "b", "--branch", "feat/b")
    assert "needs a" in refused(repo, "part", "alpha", "b", "--state", "checking")
    assert "b builds on a" in ok(repo, "parts", "alpha")


def test_going_back_ends_the_old_check(repo):
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "decision", "--checked", "first check")
    ok(repo, "part", "alpha", "b", "--what", "second", "--needs", "a", "--state", "building")
    ok(repo, "part", "alpha", "a", "--state", "building")
    assert "checked" not in front(repo)["parts"][0]
    assert "--checked" in refused(repo, "part", "alpha", "a", "--state", "done", "--result", "merged")
    assert json.loads(ok(repo, "parts", "alpha", "--json"))["shaky"] == ["b builds on a, which is not checked"]


def test_a_check_alone_waits_for_what_the_part_needs_too(repo):
    ok(repo, "part", "alpha", "a", "--what", "first")
    ok(repo, "part", "alpha", "b", "--what", "second", "--needs", "a", "--state", "decision")
    assert "needs a" in refused(repo, "part", "alpha", "b", "--checked", "ran it")


@pytest.mark.parametrize("where", ["release/2.0", "merged-as-v1.2", "https://example.org/page.html"])
def test_a_branch_a_version_and_an_address_are_no_missing_file(repo, where):
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "done", "--checked", "ran it", "--result", where)


def test_a_hash_inside_a_text_is_no_comment(repo):
    ok(repo, "part", "alpha", "a", "--what", 'Fix # in "names"')
    ok(repo, "part", "alpha", "a", "--state", "building")
    write(repo, "parts:\n  - id: a\n    what: |-\n      issue #7 and # more\n    state: open\n")
    ok(repo, "part", "alpha", "a", "--state", "building")
    assert front(repo)["parts"][0]["what"] == "issue #7 and # more"


@pytest.mark.parametrize("value", ["0", "''", "false"])
def test_something_that_is_no_list_is_not_no_parts(repo, value):
    write(repo, f"parts: {value}\n")
    assert run(repo, "parts", "alpha").returncode == 1
    refused(repo, "part", "alpha", "a", "--what", "first")


@pytest.mark.parametrize("bad", ["a\x7fb", "a\u2028b", "a\u0085b", "a\x00b".replace("\x00", "\x1b")])
def test_invisible_characters_are_refused(repo, bad):
    assert "invisible" in refused(repo, "part", "alpha", "a", "--what", bad)


@pytest.mark.skipif(sys.platform == "win32", reason="no advisory lock there")
def test_writers_at_the_same_time_lose_nothing(repo):
    jobs = [subprocess.Popen([sys.executable, str(SCRIPT), "--root", str(repo), "part", "alpha", f"p{i}", "--what", "x"],
                             stdout=subprocess.DEVNULL) for i in range(6)]
    assert [j.wait() for j in jobs] == [0] * 6
    assert {p["id"] for p in front(repo)["parts"]} == {f"p{i}" for i in range(6)}


def test_live_names_a_pull_request_the_list_does_not_know_and_what_it_did_not_ask():
    parts = [{"id": "a", "what": "x", "state": "building", "repo": "acme/app", "branch": "feat/a"},
             {"id": "b", "what": "x", "state": "building", "branch": "feat/b"},
             {"id": "c", "what": "x", "state": "building", "repo": "acme/app", "branch": "feat/c"},
             {"id": "d", "what": "x", "state": "building", "repo": "acme/app", "branch": "feat/d"},
             {"id": "e", "what": "x", "state": "building", "pr": "acme/app#5"}, {"id": "f", "what": "x", "state": "open"}]
    said = P.live_notes(parts, {"acme/app#5": {"kind": "issue", "state": "OPEN"}},
                        {"a": [{"number": 8, "state": "MERGED"}], "c": [], "d": None})
    assert [n.split(":")[0] for n in said] == ["a", "b", "d", "e"]
    assert "acme/app#8 is merged" in said[0] and "not asked" in said[1] and "unknown" in said[2] and "issue" in said[3]


# ---------------------------------------------------------------- what the check of the page found

@pytest.mark.parametrize("key", ["what", "repo", "branch", "pr", "result", "checked"])
@pytest.mark.parametrize("value", [False, 0, 0.0, [], {}, True, 7])
def test_a_field_that_is_there_is_text_also_when_it_is_empty_or_no(key, value):
    said = P.problems([{"id": "a", "state": "open", "what": "One", key: value}])
    assert any(s.startswith(f"a: {key}") or s.startswith("a: say what") for s in said), said


@pytest.mark.parametrize("value", [False, 0, "", {}, [False], [None], [{"b": "c"}]])
def test_needs_is_a_list_of_ids_also_when_it_is_empty_or_no(value):
    assert P.problems([{"id": "a", "state": "open", "what": "One", "needs": value}]) == ["a: needs is a list of ids"]


def test_an_empty_field_says_nothing():
    parts = [{"id": "a", "state": "open", "what": "One", **dict.fromkeys(["needs", "repo", "branch", "pr", "result", "checked"])}]
    assert P.problems(parts) == [] and P.overview(parts)["can_start"] == ["a"] and P.shaky(parts) == []
    assert P.block(parts) == 'parts:\n  - {id: "a", what: "One", state: open}\n' and "One" in P.render(parts)


@pytest.mark.parametrize("name", ["../..", "acme/..", "./app", "acme/...", ".."])
def test_a_name_of_dots_is_no_repository(name):
    part = {"id": "a", "state": "open", "what": "One"}
    assert P.problems([{**part, "repo": name}]) and P.problems([{**part, "pr": f"{name}#1"}])
    assert not P.problems([{**part, "repo": "acme/.github", "pr": "acme/.github#1"}, {**part, "id": "b", "repo": "shop.list"}])


def test_half_a_character_is_refused():
    assert "invisible" in P.problems([{"id": "a", "state": "open", "what": "x\ud800"}])[0]


def test_the_schema_refuses_dots_as_a_name_too():
    item = yaml.safe_load((ROOT / "work" / "templates" / "_schema.status.yaml").read_text(encoding="utf-8"))["properties"]["parts"]["items"]
    for key, tail in (("repo", ""), ("pr", "#1")):
        rx = re.compile(item["properties"][key]["pattern"])
        assert rx.search("acme/.github" + tail) and not rx.search("acme/.." + tail) and not rx.search("../.." + tail)


# ---------------------------------------------------------------- a checked part whose CI still runs waits for the CI

RUNS = {"PENDING": [{"name": "tests", "status": "IN_PROGRESS"}], "SUCCESS": [{"name": "tests", "status": "COMPLETED", "conclusion": "SUCCESS"}],
        "FAILURE": [{"name": "tests", "status": "COMPLETED", "conclusion": "FAILURE"}],
        "RERUN": [{"name": "tests", "status": "COMPLETED", "conclusion": "CANCELLED", "completedAt": "2026-12-30T10:00:00Z"},
                  {"name": "tests", "status": "IN_PROGRESS", "startedAt": "2026-12-30T10:05:00Z"}]}


def rollup(word):
    """A pull request as resolve_refs reads it, with its check runs (None: no checks at all)"""
    return {"__typename": "PullRequest", "state": "OPEN", "merged": False, "closedAt": None, "title": "x", "baseRef": {"branchProtectionRule": None},
            "commits": {"nodes": [{"commit": {"statusCheckRollup": {"state": word, "contexts": {"nodes": RUNS[word]}} if word else None}}]}}


class Asked:
    """`gh api graphql` as task.py runs it, answering every pull request with these checks; None: GitHub is silent"""

    def __init__(self, word):
        self.word, self.calls = word, []

    def __call__(self, argv, timeout=None):
        self.calls.append(argv)
        self.timeout = timeout
        if self.word is False:
            return subprocess.CompletedProcess(argv, 1, "", "no network")
        query = next(a for a in argv if a.startswith("query="))
        nums = re.findall(r"n(\d+): issueOrPullRequest", query)
        return subprocess.CompletedProcess(argv, 0, json.dumps({"data": {"r0": {f"n{n}": rollup(self.word) for n in nums}}}), "")


def test_overview_counts_a_checked_part_with_running_ci_as_waiting_for_the_ci():
    parts = [{"id": "a", "what": "x", "state": "decision", "checked": "Kim ran it", "pr": "acme/app#7"},
             {"id": "b", "what": "x", "state": "decision", "pr": "acme/app#8"},
             {"id": "c", "what": "x", "state": "decision", "checked": "read it", "pr": "acme/app#9"}]
    ci = {"acme/app#7": "running", "acme/app#8": "running", "acme/app#9": "passed"}
    out = P.overview(parts, ci)
    assert (out["waits_for_you"], out["ci_running"]) == (["b", "c"], ["a"])      # b is not checked yet: it waits for you
    assert P.overview(parts)["waits_for_you"] == ["a", "b", "c"]                   # nothing known of the CI: as before
    assert P.STATES == ("open", "building", "checking", "decision", "done", "dropped")   # derived, no new state
    said = P.render(parts, [], ci)
    assert "waits for you: b, c" in said and "checked, CI running: a" in said


@pytest.mark.parametrize("word, waits, running", [("PENDING", [], ["a"]), ("SUCCESS", ["a"], []), ("FAILURE", ["a"], []), (None, ["a"], []),
                                                 ("RERUN", [], ["a"])])
def test_parts_asks_github_for_the_ci_of_a_checked_part_also_without_live(repo, word, waits, running):
    import task
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "decision", "--checked", "Kim ran it", "--pr", "acme/app#7")
    ok(repo, "part", "alpha", "b", "--what", "second")
    ask = Asked(word)
    out = task.parts_state(repo, "alpha", run=ask)
    assert len(ask.calls) == 1 and (out["waits_for_you"], out["ci_running"]) == (waits, running)
    assert "statusCheckRollup" in next(a for a in ask.calls[0] if a.startswith("query="))


def test_a_silent_github_leaves_it_waiting_for_you_and_says_so(repo):
    import task
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "decision", "--checked", "Kim ran it", "--pr", "acme/app#7")
    ask = Asked(False)
    out = task.parts_state(repo, "alpha", run=ask)
    assert out["waits_for_you"] == ["a"] and out["ci_running"] == [] and out["live"] == ["a: CI unknown, GitHub did not answer about acme/app#7 within 8 s"]
    assert ask.timeout == 8                                                       # a hanging gh holds it up for seconds, not 40
    task.parts_state(repo, "alpha", live=True, run=ask)
    assert ask.timeout == 40                                                      # --live waits as long as it always did


def test_task_py_and_the_cockpit_read_ci_with_one_function():
    import task
    from lib import pull_ci
    assert task.pull_ci_of is pull_ci.ci_of and pull_ci.CONTEXTS in task.CI_FIELDS and pull_ci.REQUIRED in task.CI_FIELDS
    briefing = (ROOT / "scripts" / "briefing.py").read_text(encoding="utf-8")
    assert "_CI.ci_of(" in briefing and "_CI.CONTEXTS" in briefing


def test_nothing_is_asked_where_no_checked_part_waits(repo):
    import task
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "decision", "--pr", "acme/app#7")
    ask = Asked("PENDING")
    assert task.parts_state(repo, "alpha", run=ask)["waits_for_you"] == ["a"] and ask.calls == []


# ------------------------------------------------------------ the open parts, one line each (cockpit page Projects too)

def test_each_open_part_is_one_line_with_its_state_who_and_what_it_waits_for():
    parts = [{"id": "plan", "what": "Plan", "state": "done", "checked": "Kim read it", "result": "plan.md"},
             {"id": "api", "what": "Build the API", "state": "building", "branch": "feat/api"},
             {"id": "page", "what": "Draw the page", "state": "open", "needs": ["api"]},
             {"id": "copy", "what": "Write the copy", "state": "decision"},
             {"id": "ship", "what": "Ship it", "state": "decision", "checked": "Kim ran it", "pr": "acme/app#7"},
             {"id": "old", "what": "Old idea", "state": "dropped"},
             {"id": "docs", "what": "Docs", "state": "open"}]
    out = P.open_lines(parts, ci={"acme/app#7": "running"}, asks={"copy": "Which tone, plain or warm?"},
                       who={"api": [{"kind": "agent", "name": "api: build it"}]}, slots={"docs": {"slot": "build acme/app", "holds": False}})
    assert (out["done"], out["total"]) == (1, 6)
    lines = {x["id"]: x for x in out["open"]}
    assert list(lines) == ["api", "page", "copy", "ship", "docs"]                  # done and dropped are not listed
    assert lines["api"]["word"] == "building" and lines["api"]["who"] == [{"kind": "agent", "name": "api: build it"}]
    assert lines["api"]["waits"] == {"on": None}
    assert lines["page"]["who"] == [] and lines["page"]["waits"] == {"on": "parts", "parts": [{"id": "api", "what": "Build the API"}]}
    assert lines["copy"]["waits"] == {"on": "you", "question": "Which tone, plain or warm?"}
    assert lines["ship"]["word"] == "ci_wait" and lines["ship"]["state"] == "decision" and lines["ship"]["waits"] == {"on": "ci", "ci": "running"}
    assert lines["docs"]["waits"] == {"on": "slot", "slot": "build acme/app", "holds": False}
    held = P.open_lines([{"id": "api", "what": "x", "state": "building"}], slots={"api": {"slot": "build acme/app", "holds": True}})["open"][0]
    assert held["waits"] == {"on": "slot", "slot": "build acme/app", "holds": True}
    assert "holds the slot: build acme/app" in P.line_words(held) and "waits for a slot" not in P.line_words(held)
    assert P.open_lines(parts)["open"][0]["who"] is None                           # nobody asked who works: not known, not nobody


def test_a_red_ci_of_a_part_at_work_is_what_it_waits_for_and_a_decision_without_a_question_waits_for_you():
    parts = [{"id": "a", "what": "x", "state": "building", "pr": "acme/app#1"}, {"id": "b", "what": "y", "state": "decision"}]
    lines = {x["id"]: x for x in P.open_lines(parts, ci={"acme/app#1": "failing"})["open"]}
    assert lines["a"]["waits"] == {"on": "ci", "ci": "failing"} and lines["b"]["waits"] == {"on": "you", "question": None}


def test_a_question_names_its_part_in_its_key():
    assert P.question_part({"key": "delegate:alpha:api:merge", "task": "alpha"}) == "api"
    assert P.question_part({"key": "delegate:alpha:api", "task": "alpha"}) == "api"
    assert P.question_part({"key": "delegate:beta:api:merge", "task": "alpha"}) is None
    assert P.question_part({"key": "web:x", "task": "alpha"}) is None


def test_parts_prints_one_line_per_open_part_with_the_question_from_the_inbox(repo):
    import task
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "building")
    ok(repo, "part", "alpha", "b", "--what", "second", "--needs", "a")
    ok(repo, "part", "alpha", "c", "--what", "third", "--state", "decision")
    asked = [{"id": "20261201-0900-tone-aaaa", "state": "open", "kind": "decision", "task": "alpha", "key": "delegate:alpha:c:tone", "summary": "Which tone?"},
             {"id": "20261201-0901-other-bbbb", "state": "open", "kind": "decision", "task": "beta", "key": "delegate:beta:c:x", "summary": "Not this one"}]
    out = task.parts_state(repo, "alpha", inbox=lambda: asked)
    lines = {x["id"]: x for x in out["lines"]["open"]}
    assert lines["c"]["waits"] == {"on": "you", "question": "Which tone?"}
    assert lines["b"]["waits"] == {"on": "parts", "parts": [{"id": "a", "what": "first"}]}
    said = P.render(out["parts"], out["live"], out["ci"], out["lines"])
    assert "0 of 3 done" in said
    assert re.search(r"building\s+a\s+first", said) and re.search(r"open\s+b\s+second.*waits for a \(first\)", said)
    assert re.search(r"decision\s+c\s+third.*waits for you: Which tone\?", said)
    said = ok(repo, "parts", "alpha")          # the real inbox of this Bridge: empty, so the decision waits for you without a question
    assert re.search(r"decision\s+c\s+third.*waits for you", said)


def test_parts_says_a_checked_part_whose_ci_runs_waits_for_the_ci_and_not_for_you(repo):
    import task
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "decision", "--checked", "Kim ran it", "--pr", "acme/app#7")
    ok(repo, "part", "alpha", "b", "--what", "second", "--state", "decision")
    out = task.parts_state(repo, "alpha", run=Asked("PENDING"), inbox=lambda: [])
    said = P.render(out["parts"], out["live"], out["ci"], out["lines"])
    line_a = next(x for x in said.splitlines() if " a  first" in x)
    assert "waits for you" not in line_a and "decision" not in line_a and "checked, CI running" in line_a, said
    assert "waits for you: b" in said and "waits for you: a" not in said and "checked, CI running: a" in said
    assert out["waits_for_you"] == ["b"] and out["ci_running"] == ["a"]


def test_a_line_takes_the_state_the_card_draws_red_ci_and_an_open_question_included():
    dec = lambda pid, **more: {"id": pid, "what": pid, "state": "decision", **more}      # noqa: E731
    parts = [dec("red", pr="acme/app#1"), dec("asked", pr="acme/app#2", checked="Kim ran it"), dec("asked-red", pr="acme/app#3"),
             dec("ci", pr="acme/app#4", checked="Kim ran it")]
    ci = {"acme/app#1": "failing", "acme/app#2": "running", "acme/app#3": "failing", "acme/app#4": "running"}
    lines = {x["id"]: x for x in P.open_lines(parts, ci, asks={"asked": "Merge it?", "asked-red": "Ship anyway?"})["open"]}
    assert (lines["red"]["word"], lines["red"]["waits"]) == ("stuck", {"on": "ci", "ci": "failing"})
    assert (lines["asked"]["word"], lines["asked"]["waits"]) == ("decision", {"on": "you", "question": "Merge it?"})       # the question wins over the CI
    assert (lines["asked-red"]["word"], lines["asked-red"]["waits"]) == ("decision", {"on": "ci", "ci": "failing", "question": "Ship anyway?"})
    assert (lines["ci"]["word"], lines["ci"]["waits"]) == ("ci_wait", {"on": "ci", "ci": "running"})
    assert "its red CI to be fixed" in P.line_words(lines["red"]) and "decision" not in P.line_words(lines["red"])
    assert P.word_of(parts[0], "failing", asked=False, unasked=True) == "stuck"


def test_a_pull_request_whose_ci_was_not_read_says_so_and_never_waits_for_nothing():
    parts = [{"id": "a", "what": "x", "state": "building", "pr": "acme/app#1"}, {"id": "b", "what": "y", "state": "building"}]
    lines = {x["id"]: x for x in P.open_lines(parts, unread={"acme/app#1"})["open"]}
    assert lines["a"]["waits"] == {"on": "ci", "ci": None} and lines["b"]["waits"] == {"on": None}
    assert "CI not read (--live)" in P.line_words(lines["a"])


def test_the_questions_of_one_part_are_ordered_once_for_both_readers():
    items = [{"id": "3", "urgency": "today", "created": "2026-10-09T09:00"}, {"id": "2", "urgency": "now", "created": "2026-10-09T10:00"},
             {"id": "1", "urgency": "today", "created": "2026-10-08T09:00"}]
    assert [i["id"] for i in sorted(items, key=P.ask_order)] == ["2", "1", "3"]
    import task
    from lib.bridge_cockpit import delegations
    assert "pt.ask_order" in Path(delegations.__file__).read_text() and "ask_order" in Path(task.__file__).read_text()


def test_parts_reads_slots_through_slot_py_and_ci_it_did_not_read_says_so(repo, monkeypatch):
    import task
    slots = repo / "slots"
    slots.mkdir()
    monkeypatch.setenv("BRIDGE_SLOTS_DIR", str(slots))
    import datetime as dt, os
    at = dt.datetime.now().astimezone()
    (slots / "build.acme%2Fapp.json").write_text(json.dumps({"key": "acme/app", "kind": "build", "settle_until": None, "holder": None,
        "waiting": [{"by": "alpha:b:author", "token": "t", "pid": os.getpid(), "since": at.isoformat(), "until": (at + dt.timedelta(minutes=5)).isoformat()}]}))
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "building", "--pr", "acme/app#1")
    ok(repo, "part", "alpha", "b", "--what", "second", "--repo", "acme/app")
    out = task.parts_state(repo, "alpha", inbox=lambda: [])
    lines = {x["id"]: x for x in out["lines"]["open"]}
    assert lines["a"]["waits"] == {"on": "ci", "ci": None} and lines["b"]["waits"] == {"on": "slot", "slot": "build acme/app", "holds": False}
    assert "CI not read (--live)" in P.render(out["parts"], out["live"], out["ci"], out["lines"])


def test_every_part_with_an_open_question_names_it_in_its_line_whatever_its_state_and_ci():
    parts = [{"id": "b", "what": "x", "state": "building", "pr": "acme/app#1"}, {"id": "o", "what": "y", "state": "open", "needs": ["b"]},
             {"id": "d", "what": "z", "state": "decision", "pr": "acme/app#2"}, {"id": "c", "what": "w", "state": "checking"}]
    asks = {"b": "Which library?", "o": "Start now?", "d": "Ship anyway?", "c": "Is this enough?"}
    lines = {x["id"]: x for x in P.open_lines(parts, {"acme/app#1": "failing", "acme/app#2": "failing"}, asks)["open"]}
    assert lines["b"]["word"] == "stuck" and lines["b"]["waits"] == {"on": "ci", "ci": "failing", "question": "Which library?"}
    assert lines["d"]["word"] == "decision" and lines["d"]["waits"] == {"on": "ci", "ci": "failing", "question": "Ship anyway?"}
    assert lines["o"]["waits"] == {"on": "parts", "parts": [{"id": "b", "what": "x"}], "question": "Start now?"}
    assert lines["c"]["waits"] == {"on": "you", "question": "Is this enough?"}
    assert "waits for its red CI to be fixed, and you: Which library?" in P.line_words(lines["b"])
    assert "waits for b (x), and you: Start now?" in P.line_words(lines["o"]) and "waits for you: Is this enough?" in P.line_words(lines["c"])


def test_a_question_is_added_to_what_a_part_waits_for_and_never_replaces_it():
    parts = [{"id": "a", "what": "x", "state": "building"}, {"id": "b", "what": "y", "state": "open", "needs": ["a"]},
             {"id": "c", "what": "z", "state": "open", "repo": "acme/app"}, {"id": "d", "what": "w", "state": "building", "pr": "acme/app#1"}]
    asks = {"b": "Start now?", "c": "Which slot?", "d": "Ship anyway?"}
    lines = {x["id"]: x for x in P.open_lines(parts, {"acme/app#1": "failing"}, asks, slots={"c": {"slot": "build acme/app", "holds": False}})["open"]}
    assert lines["b"]["waits"] == {"on": "parts", "parts": [{"id": "a", "what": "x"}], "question": "Start now?"}
    assert lines["c"]["waits"] == {"on": "slot", "slot": "build acme/app", "holds": False, "question": "Which slot?"}
    assert lines["d"]["waits"] == {"on": "ci", "ci": "failing", "question": "Ship anyway?"}
    assert "waits for a (x), and you: Start now?" in P.line_words(lines["b"])
    assert "waits for a slot: build acme/app, and you: Which slot?" in P.line_words(lines["c"])
    assert "waits for its red CI to be fixed, and you: Ship anyway?" in P.line_words(lines["d"])


@pytest.mark.parametrize("live", [False, True])
def test_parts_reads_the_inbox_for_parts_that_are_not_decisions(repo, live):
    import task
    ok(repo, "part", "alpha", "a", "--what", "first", "--state", "building")
    asked = [{"id": "20261201-0900-lib-aaaa", "state": "open", "kind": "question", "task": "alpha", "key": "delegate:alpha:a:lib", "summary": "Which library?"}]
    out = task.parts_state(repo, "alpha", live=live, run=Asked("PENDING"), inbox=lambda: asked)
    assert out["lines"]["open"][0]["waits"] == {"on": "you", "question": "Which library?"}
    assert "waits for you: Which library?" in P.render(out["parts"], out["live"], out["ci"], out["lines"])
