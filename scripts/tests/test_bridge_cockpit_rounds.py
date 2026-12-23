"""The cockpit's Bridges page, server side: rounds.py, its verbs, GET /api/rounds and the one poll loop.

The page asks and reads only through ``skills/a2a/scripts/a2a_round.py`` (skills/a2a/references/rounds.md).
Hermetic: a temp Bridge, a fake runner that still enforces the real allowlist, a fake clock, invented names.
No peer and no broker is ever reached.
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "scripts"))

from lib.bridge_cockpit import a2a_traffic, rounds  # noqa: E402
from lib.bridge_cockpit.actions_base import ActionError  # noqa: E402
from lib.bridge_cockpit.runner import Runner, RunnerRefused, RunResult  # noqa: E402
from test_bridge_cockpit import World, ok, private_key_dir  # noqa: E402,F401  (the autouse fixture comes along)

RID, RID2 = "r-0123456789abcdef", "r-fedcba9876543210"
PY, SCRIPT = sys.executable, "/code/skills/a2a/scripts/a2a_round.py"
DIRECTORY = {"v": 1, "at": "2026-10-09T09:00:00Z", "warnings": [], "sources": [],
             "entries": [{"key": "direct/peer-a", "id": "peer-a", "name": "Peer A", "group": "others", "can_ask": True}]}


def recipient(key="direct/peer-a", via=None, status="sent", due=None, **extra):
    return {"key": key, "name": key.split("/")[1], "via": via, "environment": None, "status": status, "state": None,
            "next_poll_at": due, "read_at": None, "answer": None, "note": None, "error": None, **extra}


def round_of(rid=RID, *recipients, closed=None):
    return {"v": 1, "id": rid, "created_at": "2026-10-09T09:00:00Z", "closed_at": closed, "context_id": "c",
            "text": "Which version do you run?", "recipients": list(recipients) or [recipient()]}


def refused(code: str, message: str = "no", exit_code: int = 2) -> RunResult:
    return RunResult(False, exit_code, json.dumps({"error": {"code": code, "message": message}}), "", 1)


class Cli:
    """a2a_round.py as the runner sees it: what list and poll print, set by the test."""

    def __init__(self, world: World):
        self.world, self.rounds, self.unread, self.due = world, [], 0, None
        self.polled = {"polled": 1, "changed": [RID], "failed": 0}
        h = world.runner.handlers
        h["a2a_round.list"] = lambda argv: ok({"rounds": self.rounds, "unread": self.unread, "next_due_at": self.due, "unreadable": []})
        h["a2a_round.directory"] = lambda argv: ok(DIRECTORY)
        h["a2a_round.ask"] = lambda argv: ok({"round": round_of(), "created": True})
        h["a2a_round.poll"] = lambda argv: ok(self.polled)
        h["a2a_round.read"] = lambda argv: ok({"round": round_of()})
        h["a2a_round.close"] = lambda argv: ok({"round": round_of()})

    def of(self, verb: str) -> list[list[str]]:
        return [c[2:] for c in self.world.runner.of(f"a2a_round.{verb}")]

    def in_s(self, seconds: float) -> str:
        at = datetime.fromtimestamp(self.world.clock() / 1000, timezone.utc) + timedelta(seconds=seconds)
        return at.isoformat(timespec="seconds").replace("+00:00", "Z")


def bridge(world: World) -> None:
    """What makes the folder a Bridge for a2a_round.py, and one peer, so that the page is on."""
    (world.root / "AGENTS.md").write_text("x", encoding="utf-8")
    (world.root / "skills").mkdir(exist_ok=True)
    (world.root / "infra" / "a2a-peers").mkdir(parents=True)
    (world.root / "infra" / "a2a-peers" / "peer-a.yaml").write_text("x: 1\n", encoding="utf-8")
    (world.root / ".bridge" / "a2a-rounds").mkdir(parents=True)


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path)
    bridge(w)
    w.cli = Cli(w)
    w.app.rounds.start_thread = lambda run: run()      # what runs beside the request runs inside it here
    w.events = []
    real = w.app.broadcast
    w.app.broadcast = lambda name, payload: (w.events.append((name, payload)), real(name, payload))[1]
    yield w
    w.close()


def get(world: World, path: str = "/api/rounds"):
    status, _, body = world.request("GET", path, headers=world.cookie)
    return status, json.loads(body)


# ------------------------------------------------------------ what the runner lets through

@pytest.mark.parametrize("rest", [
    ["directory"], ["directory", "--cached"], ["directory", "--refresh"], ["list"], ["poll", "--due"], ["poll", "--now"],
    ["poll", RID, "--due"], ["poll", RID, "--now"], ["read", RID], ["read", RID, "--to", "direct/peer-a"], ["close", RID],
    ["ask", "--id", RID, "--to", "direct/peer-a", "--", "Which version?"],
    ["ask", "--id", RID, "--to", "direct/peer-a", "team/peer-b", "--", "--now looks like a flag"],
])
def test_the_shapes_of_the_client_pass(rest):
    assert rounds.argv_ok([PY, SCRIPT, *rest], PY, SCRIPT)


@pytest.mark.parametrize("rest", [
    [], ["show"], ["list", "--x"], ["directory", "--cached", "--refresh"], ["poll"], ["poll", "--due", "--now"],
    ["poll", "r-1", "--due"], ["poll", RID], ["read"], ["read", "../x"], ["read", RID, "--to"], ["read", RID, "--to", "x"],
    ["close"], ["close", RID, RID2], ["ask", "--id", RID, "--", "text"], ["ask", "--id", RID, "--to", "--", "text"],
    ["ask", "--id", "r-1", "--to", "direct/peer-a", "--", "text"], ["ask", "--id", RID, "--to", "session", "--", "text"],
    ["ask", "--id", RID, "--to", "direct/peer-a", "text"], ["ask", "--id", RID, "--to", "direct/peer-a", "--"],
    ["ask", "--id", RID, "--to", "direct/peer-a", "--", "a", "b"], ["ask", "--id", RID, "--to", "direct/peer-a", "--dry-run", "--", "a"],
    ["ask", "--id", RID, "--to", *[f"direct/p{i}" for i in range(11)], "--", "a"],
])
def test_every_other_shape_is_refused(rest):
    assert not rounds.argv_ok([PY, SCRIPT, *rest], PY, SCRIPT)


def test_the_runner_takes_it_from_the_code_checkout_only(tmp_path):
    runner = Runner(tmp_path / "data", cmux=None, claude=None, codex=None, code=tmp_path / "code")
    runner.check([PY, str(runner.code / rounds.SCRIPT), "list"])
    with pytest.raises(RunnerRefused):
        runner.check([PY, str(tmp_path / "data" / rounds.SCRIPT), "list"])
    with pytest.raises(RunnerRefused):
        runner.check(["/bin/sh", str(runner.code / rounds.SCRIPT), "list"])


def test_the_shapes_are_the_ones_the_real_client_parses():
    """The parser of a2a_round.py takes every shape sent from here, so a renamed flag fails this test."""
    sys.path.insert(0, str(ROOT / "skills" / "a2a" / "scripts"))
    import a2a_round
    for rest in (["directory", "--cached"], ["directory", "--refresh"], ["list"], ["poll", "--due"], ["poll", RID, "--due"],
                 ["poll", RID, "--now"], ["read", RID, "--to", "direct/peer-a"], ["close", RID]):
        assert a2a_round._parser().parse_args(rest).cmd == rest[0]
    asked = a2a_round._parser().parse_args(["ask", "--id", RID, "--to", "direct/peer-a", "team/peer-b", "--", "--now what?"])
    assert (asked.id, asked.to, asked.text) == (RID, ["direct/peer-a", "team/peer-b"], "--now what?")
    assert rounds.MAX_RECIPIENTS == a2a_round.MAX_RECIPIENTS and rounds.ID_RE.pattern == a2a_round.ID_RE.pattern


# ------------------------------------------------------------ the page is on where there is somebody

@pytest.mark.parametrize("where", ["infra/a2a-peers", "infra/a2a-brokers", "infra/instances"])
def test_the_page_is_on_with_a_peer_a_broker_or_an_instance(tmp_path, where):
    assert not rounds.available(tmp_path, ())
    (tmp_path / where).mkdir(parents=True)
    (tmp_path / where / "_template.yaml").write_text("x: 1\n", encoding="utf-8")
    assert not rounds.available(tmp_path, ())
    (tmp_path / where / "one.yaml").write_text("x: 1\n", encoding="utf-8")
    assert rounds.available(tmp_path, ())


def test_the_page_is_on_with_a_source_of_the_config(tmp_path):
    assert rounds.available(tmp_path, ({"name": "team"},))


def test_the_bootstrap_says_so(world):
    assert get(world, "/api/bootstrap")[1]["config"]["bridges"] is True


def test_the_bootstrap_carries_the_data_rooms_as_they_are_now(world):
    assert get(world, "/api/bootstrap")[1]["config"]["data_rooms"] == {"rooms": [], "warnings": []}
    folder = world.app.root / "infra" / "data-rooms"
    folder.mkdir(parents=True)
    (folder / "team.yaml").write_text("name: team\nscope: org\ntitle: Team\nurl: https://pages.example.org\naudience: team\n", encoding="utf-8")
    assert [r["url"] for r in get(world, "/api/bootstrap")[1]["config"]["data_rooms"]["rooms"]] == ["https://pages.example.org"]
    # the file a desktop app reads follows with the same load
    file = json.loads((world.app.root / ".bridge" / "desktop" / "catalog.json").read_text(encoding="utf-8"))
    assert [r["id"] for r in file["data_rooms"]] == ["team"]


def test_the_traffic_tab_is_on_with_a_broker_or_a_source_too(tmp_path):
    assert not a2a_traffic.available(tmp_path)
    assert a2a_traffic.available(tmp_path, ({"name": "team"},))
    (tmp_path / "infra" / "a2a-brokers").mkdir(parents=True)
    (tmp_path / "infra" / "a2a-brokers" / "team.yaml").write_text("x: 1\n", encoding="utf-8")
    assert a2a_traffic.available(tmp_path)


# ------------------------------------------------------------ reading

def test_the_route_gives_rounds_and_directory(world):
    world.cli.rounds, world.cli.unread = [round_of()], 2
    status, data = get(world)
    assert status == 200 and data["ok"] is True
    assert [r["id"] for r in data["rounds"]] == [RID] and data["unread"] == 2
    assert data["directory"]["entries"][0]["key"] == "direct/peer-a"
    assert world.cli.of("directory")[0] == ["directory", "--cached"]


def test_the_route_is_the_owners(world):
    assert world.request("GET", "/api/rounds")[0] == 401


def test_the_answer_passes_the_scrubber(world):
    world.cli.rounds = [round_of(RID, recipient(status="answered", answer={"text": f"key {world.app.token}", "untrusted": True}))]
    assert world.app.token not in json.dumps(get(world)[1])


def test_the_directory_is_asked_again_only_when_the_page_wants_it_or_it_is_old(world):
    get(world)
    assert world.cli.of("directory") == [["directory", "--cached"], ["directory"]]
    get(world)
    assert len(world.cli.of("directory")) == 2, "a second page within a minute asks nothing"
    get(world, "/api/rounds?fresh=1")
    assert world.cli.of("directory")[2:] == [["directory", "--refresh"]]
    world.clock.advance(rounds.DIRECTORY_EVERY_S + 1)
    get(world)
    assert world.cli.of("directory")[3:] == [["directory"]]


def test_several_pages_at_once_read_the_list_once(world):
    get(world), get(world), get(world)
    assert len(world.cli.of("list")) == 1
    world.clock.advance(rounds.LIST_FRESH_S + 1)
    get(world)
    assert len(world.cli.of("list")) == 2


def test_a_slow_list_is_read_once_for_all_who_wait(world):
    """Six pages hear of one change; the client takes longer than LIST_FRESH_S."""
    running, release = threading.Event(), threading.Event()

    def slow(argv):
        running.set()
        assert release.wait(10)
        world.clock.advance(rounds.LIST_FRESH_S + 3)
        return ok({"rounds": [], "unread": 0, "next_due_at": None, "unreadable": []})
    world.runner.handlers["a2a_round.list"] = slow
    waiting = [threading.Thread(target=world.app.rounds.refresh) for _ in range(6)]
    waiting[0].start()
    assert running.wait(10)
    for t in waiting[1:]:
        t.start()
    release.set()
    for t in waiting:
        t.join(10)
    assert len(world.cli.of("list")) == 1


def test_whoever_changed_something_gets_a_list_begun_after_the_change(world):
    running, release = threading.Event(), threading.Event()

    def slow(argv):
        running.set()
        assert release.wait(10)
        return ok({"rounds": [], "unread": 0, "next_due_at": None, "unreadable": []})
    world.runner.handlers["a2a_round.list"] = slow
    first = threading.Thread(target=world.app.rounds.refresh)
    first.start()
    assert running.wait(10)
    real, arrived = world.app.rounds.reading, []

    class Seen:                                     # says that all three stand at the lock before the first list ends
        def __enter__(self):
            arrived.append(1)
            return real.__enter__()

        def __exit__(self, *a):
            return real.__exit__(*a)
    world.app.rounds.reading = Seen()
    after = [threading.Thread(target=world.app.rounds.refresh, args=(0,)) for _ in range(3)]
    for t in after:
        t.start()
    deadline = time.monotonic() + 10
    while len(arrived) < 3 and time.monotonic() < deadline:
        time.sleep(0.005)
    release.set()
    for t in [first, *after]:
        t.join(10)
    assert len(world.cli.of("list")) == 2, "the running one is too old for them, and one more serves all three"


def test_a_list_that_cannot_be_read_says_so_and_keeps_the_last_one(world):
    world.cli.rounds = [round_of()]
    get(world)
    world.runner.handlers["a2a_round.list"] = lambda argv: refused("storage", "disk", 1)
    world.clock.advance(rounds.LIST_FRESH_S + 1)
    data = get(world)[1]
    assert [r["id"] for r in data["rounds"]] == [RID] and data["error"]["code"] == "storage"


def test_without_a_bridge_root_nothing_runs(tmp_path):
    """a2a_round.py finds its Bridge from the folder it runs in: elsewhere it would write into the code checkout."""
    w = World(tmp_path)
    try:
        cli = Cli(w)
        status, data = get(w)
        assert status == 200 and data["rounds"] == [] and data["error"]["code"] == "no_bridge"
        with pytest.raises(ActionError) as said:
            w.act("round_ask", id=RID, to=["direct/peer-a"], text="x")
        assert said.value.status == 409 and not cli.of("ask") and not cli.of("list")
    finally:
        w.close()


# ------------------------------------------------------------ asking

def test_stopping_the_cockpit_leaves_a_question_on_its_way(tmp_path):
    """The client sends to four at a time: ended half way, the others would never get the question."""
    script = tmp_path / rounds.SCRIPT
    script.parent.mkdir(parents=True)
    script.write_text("import sys, time, pathlib\npathlib.Path(sys.argv[1] + '.up').touch()\nend = time.time() + 30\n"
                      "while time.time() < end and not pathlib.Path('go').exists():\n    time.sleep(0.02)\n"
                      "pathlib.Path(sys.argv[1] + '.done').touch()\nprint('{}')\n", encoding="utf-8")
    runner = Runner(tmp_path, cmux=None)
    argv = {"ask": ["ask", "--id", RID, "--to", "direct/peer-a", "--", "x"], "poll": ["poll", "--due"], "list": ["list"]}
    runs = [threading.Thread(target=runner.run, args=([PY, str(script), *rest], 60)) for rest in argv.values()]
    for t in runs:
        t.start()
    deadline = time.monotonic() + 10
    while not all((tmp_path / f"{v}.up").exists() for v in argv) and time.monotonic() < deadline:
        time.sleep(0.02)
    runner.terminate_all(grace_s=2)
    (tmp_path / "go").touch()
    for t in runs:
        t.join(10)
    assert [v for v in argv if (tmp_path / f"{v}.done").exists()] == ["ask"]


def test_a_question_goes_out_with_its_id_recipients_and_text(world):
    out = world.act("round_ask", id=RID, to=["direct/peer-a", "team/peer-b"], text="Which version?\nAnd since when?")
    assert out["ok"] is True and out["round"] == RID
    assert world.cli.of("ask") == [["ask", "--id", RID, "--to", "direct/peer-a", "team/peer-b", "--", "Which version?\nAnd since when?"]]
    assert ("rounds" in [n for n, _ in world.events])


def test_the_wording_stands_in_no_log_and_no_event(world):
    asked = {"verb": "round_ask", "args": {"id": RID, "to": ["direct/peer-a"], "text": "a very private wording"}}
    assert world.post("/api/action", asked)[0] == 200
    said = "".join(p.read_text(encoding="utf-8") for p in world.state.glob("*.log"))
    assert RID in said and "private wording" not in said
    assert "private wording" not in json.dumps([p for n, p in world.events if n in ("rounds", "note")])


@pytest.mark.parametrize("args, field", [
    ({"id": "x", "to": ["direct/peer-a"], "text": "x"}, "id"),
    ({"id": RID, "to": [], "text": "x"}, "to"),
    ({"id": RID, "to": "direct/peer-a", "text": "x"}, "to"),
    ({"id": RID, "to": ["direct/peer-a", "direct/peer-a"], "text": "x"}, "to"),
    ({"id": RID, "to": ["instance/archive"], "text": "x"}, "to"),
    ({"id": RID, "to": ["surface:1"], "text": "x"}, "to"),
    ({"id": RID, "to": [f"direct/p{i}" for i in range(11)], "text": "x"}, "to"),
    ({"id": RID, "to": ["direct/peer-a"], "text": ""}, "text"),
    ({"id": RID, "to": ["direct/peer-a"], "text": "x" * 4001}, "text"),
    ({"id": RID, "to": ["direct/peer-a"]}, "text"),
])
def test_a_question_with_a_bad_part_never_starts(world, args, field):
    with pytest.raises(ActionError) as said:
        world.act("round_ask", **args)
    assert said.value.status == 400 and said.value.field == field and not world.cli.of("ask")


def test_two_presses_while_it_runs_start_one_client(world):
    held = []
    world.app.rounds.start_thread = held.append
    first = world.act("round_ask", id=RID, to=["direct/peer-a"], text="x")
    second = world.act("round_ask", id=RID, to=["direct/peer-a"], text="x")
    assert first["ok"] and second["ok"] and len(held) == 1
    assert get(world)[1]["sending"] == [RID]
    held[0]()
    assert get(world)[1]["sending"] == [] and len(world.cli.of("ask")) == 1


def test_a_refusal_reaches_every_page_and_goes_with_the_next_try(world):
    world.runner.handlers["a2a_round.ask"] = lambda argv: refused("too_many_open", "50 rounds are open; close one first")
    world.act("round_ask", id=RID, to=["direct/peer-a"], text="x")
    assert get(world)[1]["refused"] == [{"id": RID, "code": "too_many_open", "message": "50 rounds are open; close one first",
                                             "maybe_out": False}]
    world.runner.handlers["a2a_round.ask"] = lambda argv: ok({"round": round_of(), "created": True})
    world.act("round_ask", id=RID, to=["direct/peer-a"], text="x")
    assert get(world)[1]["refused"] == []


def test_a_recipient_that_failed_is_no_refusal(world):
    world.runner.handlers["a2a_round.ask"] = lambda argv: RunResult(False, 1, json.dumps(
        {"round": round_of(RID, recipient(status="failed")), "created": True}), "", 1)
    world.act("round_ask", id=RID, to=["direct/peer-a"], text="x")
    assert get(world)[1]["refused"] == []


@pytest.mark.parametrize("code, exit_code, maybe", [("storage", 1, True), ("gone", 1, True), ("unreadable", 1, True), ("no_lock", 2, False)])
def test_an_error_that_proves_nothing_is_no_refusal(world, code, exit_code, maybe):
    """Exit 1 with an error and no round: the question may have gone out (references/rounds.md)."""
    world.runner.handlers["a2a_round.ask"] = lambda argv: refused(code, "why", exit_code)
    world.act("round_ask", id=RID, to=["direct/peer-a"], text="x")
    assert get(world)[1]["refused"] == [{"id": RID, "code": code, "message": "why", "maybe_out": maybe}]


def test_a_client_that_died_without_a_word_is_settled_from_the_list(world):
    world.runner.handlers["a2a_round.ask"] = lambda argv: RunResult(False, -1, "", "timeout", 1)
    world.act("round_ask", id=RID, to=["direct/peer-a"], text="x")
    assert get(world)[1]["refused"] == [{"id": RID, "code": "no_word", "message": "", "maybe_out": True}]
    world.cli.rounds = [round_of(RID2)]
    world.act("round_ask", id=RID2, to=["direct/peer-a"], text="x")
    assert [r["id"] for r in get(world)[1]["refused"]] == [RID], "its round is there, so it was made: nothing to refuse"


def test_asking_reading_and_closing_never_wait_for_the_write_lock(world):
    done = threading.Event()

    def verbs() -> None:
        world.act("round_ask", id=RID, to=["direct/peer-a"], text="x")
        world.act("round_poll")
        world.act("round_read", id=RID)
        world.act("round_close", ids=[RID])
        done.set()

    with world.app.actions.write_lock:
        thread = threading.Thread(target=verbs, daemon=True)
        thread.start()
        assert done.wait(10)
    thread.join(5)


# ------------------------------------------------------------ read, close, check now

def test_read_and_close_tell_every_page(world):
    world.act("round_read", id=RID, to="direct/peer-a")
    assert world.cli.of("read") == [["read", RID, "--to", "direct/peer-a"]]
    world.act("round_read", id=RID)
    world.act("round_close", ids=[RID])
    assert world.cli.of("read")[1] == ["read", RID] and world.cli.of("close") == [["close", RID]]
    revs = [p["rev"] for n, p in world.events if n == "rounds"]
    assert len(revs) >= 3 and revs == sorted(set(revs))


@pytest.mark.parametrize("verb, args", [("read", {"id": RID}), ("close", {"ids": [RID]})])
@pytest.mark.parametrize("code, exit_code", [("not_found", 2), ("gone", 1)])
def test_a_round_that_is_gone_is_said(world, verb, args, code, exit_code):
    world.runner.handlers[f"a2a_round.{verb}"] = lambda argv: refused(code, "no such round", exit_code)
    with pytest.raises(ActionError) as said:
        world.act(f"round_{verb}", **args)
    assert (said.value.status, said.value.code) == (409, "stale_row")


def test_check_now_reads_every_open_one_or_one_round(world):
    world.act("round_poll")
    world.act("round_poll", id=RID)
    assert world.cli.of("poll") == [["poll", "--now"], ["poll", RID, "--now"]]


def test_check_now_while_a_read_runs_starts_no_second_one(world):
    held = []
    world.app.rounds.start_thread = held.append
    world.act("round_poll")
    world.act("round_poll")
    assert len(held) == 1 and get(world)[1]["polling"] is True
    held[0]()
    assert get(world)[1]["polling"] is False


def many(n: int, **over) -> list[dict]:
    return [round_of(f"r-{i:016x}", recipient(**{"status": "answered", "read_at": "2026-10-09T10:00:00Z", **over})) for i in range(n)]


def test_many_finished_rounds_come_in_parts_and_the_waiting_ones_always(world):
    world.cli.rounds = [*many(100), round_of(RID), round_of(RID2, recipient(status="answered"))]
    data = get(world)[1]
    assert len(data["rounds"]) == rounds.PAGE_ROUNDS + 2 and data["more"] == 70
    assert {RID, RID2} <= {r["id"] for r in data["rounds"]}, "open, or an answer nobody read"
    last = f"r-{99:016x}"
    assert last in {r["id"] for r in get(world, f"/api/rounds?round={last}")[1]["rounds"]}
    assert get(world, "/api/rounds?n=60")[1]["more"] == 40 and get(world, "/api/rounds?n=x")[1]["more"] == 70


def test_unread_rounds_without_end_do_not_all_come_along(world):
    world.cli.rounds = [*many(300, read_at=None), round_of(RID)]
    world.cli.unread = 300
    data = get(world)[1]
    assert len(data["rounds"]) == rounds.PAGE_LIVE and data["left_out"] == 301 - rounds.PAGE_LIVE and data["unread"] == 300
    named = get(world, f"/api/rounds?round={RID}")[1]
    assert RID in {r["id"] for r in named["rounds"]} and named["left_out"] == 300 - rounds.PAGE_LIVE


def test_characters_nobody_sees_are_taken_out_of_what_others_wrote(world):
    hidden = "a\u200e\u200f\u200b\u2060\ufeff\u202eb"
    world.cli.rounds = [round_of(RID, recipient(status="answered", name=hidden, answer={"text": hidden, "truncated": False, "untrusted": True}))]
    world.runner.handlers["a2a_round.directory"] = lambda argv: ok({**DIRECTORY, "entries": [{**DIRECTORY["entries"][0], "summary": hidden}]})
    data = get(world)[1]
    part = data["rounds"][0]["recipients"][0]
    assert (part["name"], part["answer"]["text"]) == ("ab", "ab")
    assert data["directory"]["entries"][0]["summary"] == "ab"


def test_several_rounds_close_in_one_go_and_one_that_is_gone_stops_none(world):
    ids = [r["id"] for r in many(3)]
    world.runner.handlers["a2a_round.close"] = lambda argv: refused("gone", "", 1) if argv[-1] == ids[0] else ok({"round": {}})
    world.act("round_close", ids=ids)
    assert world.cli.of("close") == [["close", i] for i in ids]
    for bad in ([], ["x"], [f"r-{i:016x}" for i in range(51)], "x"):
        with pytest.raises(ActionError):
            world.act("round_close", ids=bad)


# ------------------------------------------------------------ the one poll loop

def shown(world: World, page: str | None = "@bridges", visible: bool = True):
    client = world.app.hub.add()
    if page:
        assert world.post("/api/presence", {"client": client.id, "visible": visible, "page": page})[0] == 200
    return client


def steps(world: World, seconds: int) -> None:
    for _ in range(seconds):
        world.clock.advance(1)
        world.app.rounds.step()


def test_the_loop_reads_what_is_due_once_for_all_pages(world):
    world.cli.rounds, world.cli.due = [round_of(RID, recipient(via="team"))], world.cli.in_s(10)
    shown(world), shown(world)
    steps(world, 5)
    assert not world.cli.of("poll")
    world.cli.due = None
    steps(world, 10)
    assert world.cli.of("poll") == [["poll", "--due"]]


def test_the_loop_tells_the_pages_and_goes_on_from_the_new_time(world):
    world.cli.rounds, world.cli.due = [round_of()], world.cli.in_s(-1)
    shown(world)
    steps(world, 1)
    assert len(world.cli.of("poll")) == 1 and world.events[-1][0] == "rounds"
    steps(world, rounds.POLL_GAP_S - 2)
    assert len(world.cli.of("poll")) == 1, "a time that stays in the past makes no storm"
    steps(world, 3)
    assert len(world.cli.of("poll")) == 2


def test_nothing_is_read_while_no_page_is_visible(world):
    world.cli.rounds, world.cli.due = [round_of()], world.cli.in_s(-1)
    steps(world, 3)
    shown(world, visible=False)
    steps(world, 3)
    assert not world.cli.of("poll") and not world.cli.of("list")


def test_a_brokers_answer_is_read_only_while_the_bridges_page_is_visible(world):
    """Some brokers mark an answer as seen when it is read (references/rounds.md)."""
    late = world.cli.in_s(-1)
    world.cli.rounds = [round_of(RID, recipient(via="team", due=late)),
                        round_of(RID2, recipient(due=late), recipient("team/peer-b", via="team", due=late))]
    world.cli.due = late
    client = shown(world, page="@start")
    steps(world, 3)
    assert not world.cli.of("poll")
    world.cli.rounds.append(round_of("r-00000000000000aa", recipient(due=late), recipient("team/x", via="team", status="answered"),
                                     recipient("team/y", via="team", status="in_progress", error={"class": "no_task_id", "text": ""})))
    steps(world, rounds.LIST_EVERY_AWAY_S + 2)
    assert set(map(tuple, world.cli.of("poll"))) == {("poll", "r-00000000000000aa", "--due")}
    world.post("/api/presence", {"client": client.id, "visible": True, "page": "@bridges"})
    steps(world, rounds.POLL_GAP_S + 1)
    assert world.cli.of("poll")[-1] == ["poll", "--due"]


def test_a_page_that_left_bridges_no_longer_counts(world):
    client = shown(world)
    assert world.app.hub.shows("@bridges")
    world.post("/api/presence", {"client": client.id, "visible": True, "page": "@start"})
    assert not world.app.hub.shows("@bridges")
    world.post("/api/presence", {"client": client.id, "visible": True, "page": "@bridges"})
    world.post("/api/presence", {"client": client.id, "visible": False})
    assert not world.app.hub.shows("@bridges")
    world.app.hub.remove(client)
    assert not world.app.hub.shows("@bridges")


def test_a_failed_read_waits_longer(world):
    world.cli.rounds, world.cli.due = [round_of()], world.cli.in_s(-1)
    world.runner.handlers["a2a_round.poll"] = lambda argv: RunResult(False, -1, "", "timeout", 1)
    shown(world)
    steps(world, rounds.POLL_GAP_S * 3)
    assert len(world.cli.of("poll")) == 1


def seen_as(world: World, kind: str) -> None:
    """The directory of a client that found one peer like this; what failed is due in a minute, the rest in five."""
    def answer(argv):
        entry = {**DIRECTORY["entries"][0], "state": {"kind": kind}, "routes": [{"key": "direct/peer-a", "state": {"kind": kind}}]}
        return ok({**DIRECTORY, "entries": [entry], "next_due_at": world.cli.in_s(60 if kind == "unreachable" else 300)})
    world.runner.handlers["a2a_round.directory"] = answer


def looks(world: World) -> int:
    return sum(1 for c in world.cli.of("directory") if c != ["directory", "--cached"])


def test_a_failed_look_is_repeated_while_the_page_is_shown_less_and_less_often(world):
    seen_as(world, "unreachable")
    shown(world)
    steps(world, 1)
    get(world)
    assert looks(world) == 1
    at = []
    for second in range(1, 1200):
        before = looks(world)
        steps(world, 1)
        if looks(world) > before:
            at.append(second)
    assert [b - a for a, b in zip([0, *at], at)][:5] == [60, 120, 240, 300, 300]
    assert ("rounds" in [n for n, _ in world.events])
    seen_as(world, "card")
    before = looks(world)
    steps(world, 600)
    assert looks(world) == before + 2, "it answers: every five minutes"


def test_a_page_nobody_sees_looks_at_nothing_and_looks_at_once_when_it_comes_back(world):
    seen_as(world, "unreachable")
    client = shown(world)
    get(world)
    steps(world, 200)
    count = looks(world)
    world.post("/api/presence", {"client": client.id, "visible": False})
    steps(world, 90)
    assert looks(world) == count
    world.post("/api/presence", {"client": client.id, "visible": True, "page": "@bridges"})
    steps(world, 2)
    assert looks(world) == count + 1, "a failure is not left standing until the long wait is over"


def test_a_page_closed_and_opened_again_looks_again(world):
    seen_as(world, "unreachable")
    client = shown(world)
    get(world)
    steps(world, 200)
    count = looks(world)
    world.app.hub.remove(client)
    steps(world, 70)
    shown(world)
    steps(world, 2)
    assert looks(world) == count + 1


def test_nothing_due_starts_no_client(world):
    world.runner.handlers["a2a_round.directory"] = lambda argv: ok({**DIRECTORY, "next_due_at": None})
    shown(world)
    get(world)
    steps(world, 700)
    assert looks(world) == 1


def test_a_first_look_that_breaks_is_repeated_too(world):
    world.runner.handlers["a2a_round.directory"] = lambda argv: RunResult(False, -1, "", "timeout", 1)
    shown(world)
    steps(world, 1)
    get(world)
    count = looks(world)
    assert count == 1 and get(world)[1]["directory"] is None
    seen_as(world, "card")
    steps(world, 62)
    assert looks(world) == count + 1 and get(world)[1]["directory"]["entries"]


def test_a_look_that_breaks_is_repeated_and_leaves_the_last_directory(world):
    seen_as(world, "card")
    shown(world)
    get(world)
    world.runner.handlers["a2a_round.directory"] = lambda argv: RunResult(False, -1, "", "timeout", 1)
    steps(world, 301)
    count = looks(world)
    steps(world, 57)
    assert looks(world) == count
    steps(world, 2)
    assert looks(world) == count + 1 and get(world)[1]["directory"]["entries"][0]["state"]["kind"] == "card"


def test_a_round_asked_in_a_terminal_shows_up(world):
    shown(world)
    steps(world, 2)
    world.cli.rounds, world.cli.unread = [round_of()], 1
    steps(world, rounds.LIST_EVERY_S + 1)
    assert [p["unread"] for n, p in world.events if n == "rounds"][-1] == 1


def test_the_state_carries_the_count_for_every_tab(world):
    world.cli.unread = 3
    get(world)
    state = json.loads(world.request("GET", "/api/state", headers=world.cookie)[2])["rounds"]
    assert state["on"] is True and state["unread"] == 3 and "rounds" not in state


def test_the_first_state_after_a_start_knows_the_count(world):
    world.cli.unread = 3
    shown(world, page=None)
    steps(world, 1)
    assert world.app.rounds.state()["unread"] == 3


@pytest.mark.parametrize("page", ["", "a b", "x" * 65, 1])
def test_presence_refuses_a_bad_page(world, page):
    client = world.app.hub.add()
    assert world.post("/api/presence", {"client": client.id, "visible": True, "page": page})[0] == 400


def test_the_loop_ends_with_the_app(world):
    thread = threading.Thread(target=world.app.rounds.loop, daemon=True)
    thread.start()
    world.app.rounds.shutdown()
    thread.join(5)
    assert not thread.is_alive()


# ------------------------------------------------------------ the direct link

@pytest.mark.parametrize("query, kept", [
    ("page=bridges", "page=bridges"), (f"page=bridges&round={RID}", f"page=bridges&round={RID}"),
    ("page=settings", ""), ("page=//evil.example", ""), ("page=bridges&round=../x", "page=bridges"),
])
def test_the_direct_link_survives_the_login(world, query, kept):
    from lib.bridge_cockpit.server import login_code
    code = login_code(world.app.token, world.clock())
    status, headers, _ = world.request("GET", f"/?code={urllib.parse.quote(code)}&{query}")
    assert status == 303 and headers["Location"] == "/" + (f"?{kept}" if kept else "")


def test_no_module_of_the_page_starts_a_model():
    """Peer text is never handed to a model: the module knows no question of the chat and no claude call."""
    code = Path(rounds.__file__).read_text(encoding="utf-8")
    assert not re.search(r"claude|codex|haiku|quick", code, re.IGNORECASE)
