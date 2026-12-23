"""Hermetic tests for skills/a2a/scripts/a2a_round.py: one question to several Bridges.

No real peer: a fake client stands in, either as a function or as a script in a temporary
Bridge; the one test with the real a2a.py talks to a server on loopback inside this process.

Run: bash skills/a2a/run-tests.sh
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import threading
import uuid
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import yaml

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

import a2a  # noqa: E402
import a2a_directory as ad  # noqa: E402
import a2a_journal as aj  # noqa: E402
import a2a_round as ar  # noqa: E402

CLIENT = "skills/fake-relay/scripts/relay.py"
RID = "r-0123456789abcdef"
RID2 = "r-fedcba9876543210"
A, B, C = "relay/peer-a", "relay/peer-b", "relay/peer-c"


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t

    def skip(self, **kw):
        self.t += timedelta(**kw)


def task(state, text="", task_id="t-1", context_id="ctx-peer", code=None):
    line = {"state": state, "task_id": task_id, "context_id": context_id, "text": text, "untrusted": True}
    return ad.Run(json.dumps(line) + "\n", "", code if code is not None else (0 if state == "completed" else 1))


class Client:
    """Stands in for run_client. `answers[verb]` is a Run, an exception, a function, or a dict per peer."""

    def __init__(self, **answers):
        self.answers = answers
        self.sent, self.read, self.argv = [], [], []
        self.guard = threading.Lock()

    def __call__(self, argv, timeout, cwd):
        verb = "ask" if "ask" in argv else "get" if "get" in argv else "other"
        if verb == "other":
            return ad.Run(json.dumps({"peers": [{"id": f"peer-{x}"} for x in "abcdefghijkl"]}), "", 0)
        peer = argv[argv.index("--") - 1] if verb == "ask" else argv[-2]
        with self.guard:
            self.argv.append((list(argv), timeout))
            (self.sent if verb == "ask" else self.read).append(peer)
        answer = self.answers.get(verb)
        if isinstance(answer, dict):
            answer = answer.get(peer)
        if callable(answer):
            answer = answer(argv)
        if isinstance(answer, BaseException):
            raise answer
        return answer if answer is not None else task("submitted")


@pytest.fixture
def root(tmp_path):
    (tmp_path / "AGENTS.md").write_text("x")
    for rel, text in ((CLIENT, "# replaced where a real process is needed\n"),
                      ("infra/a2a-brokers/relay.yaml", yaml.safe_dump(
                          {"name": "relay", "scope": "user", "url": "https://relay.example.com", "client": CLIENT})),
                      ("infra/a2a-brokers/other.yaml", yaml.safe_dump(
                          {"name": "other", "scope": "user", "url": "https://other.example.com", "client": CLIENT,
                           "environment": "test"}))):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
    return tmp_path


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture(autouse=True)
def synced(monkeypatch):
    """The disk is not asked to flush in these tests (it is slow); what would be flushed is counted."""
    done = []
    monkeypatch.setattr(os, "fsync", done.append)
    return done


def rounds(root, clock, client=None):
    return ar.Rounds(root, now=clock, run=client or Client())


def path_of(root, rid=RID):
    return root / ".bridge" / "a2a-rounds" / f"{rid}.json"


def rec(result, key=A):
    r = result.get("round", result)
    return next(x for x in r["recipients"] if x["key"] == key)


# ------------------------------------------------------------------ asking

def test_a_round_asks_each_recipient_once_in_one_new_context(root, clock):
    client = Client()
    out = rounds(root, clock, client).ask(RID, [A, B, "other/peer-a"], "Which version?")
    assert out["created"] is True and sorted(client.sent) == ["peer-a", "peer-a", "peer-b"]
    r = out["round"]
    assert (r["v"], r["id"], r["text"], r["closed_at"]) == (1, RID, "Which version?", None)
    assert uuid.UUID(r["context_id"]).version == 4
    argv, timeout = next(a for a in client.argv if "other" in a[0])
    assert argv[1:] == [str(root / CLIENT), "--broker", "other", "ask", "--json", "--wait", "0", "--context",
                        r["context_id"], "peer-a", "--", "Which version?"]
    assert timeout == ar.SEND_TIMEOUT_S
    one = rec(r, "other/peer-a")
    assert (one["via"], one["environment"], one["name"], one["status"]) == ("other", "test", "peer-a", "sent")
    assert one["task_id"] == "t-1" and one["context_id"] == "ctx-peer" and one["sent_at"] and one["next_poll_at"]


@pytest.mark.parametrize("state,status", [
    ("submitted", "sent"), ("working", "in_progress"), ("input_required", "needs_you"), ("input-required", "needs_you"),
    ("auth_required", "needs_you"), ("completed", "answered"), ("rejected", "declined"), ("canceled", "canceled"),
    ("failed", "failed"), ("something-new", "sent")])
def test_the_status_follows_the_state_only(root, clock, state, status):
    out = rounds(root, clock, Client(ask=task(state, "Declined! Waiting for the owner. completed"))).ask(RID, [A], "q")
    r = rec(out)
    assert r["status"] == status
    assert (r["answer"] is not None) == (status == "answered") and (r["note"] is not None) == (status != "answered")
    assert (r["answer"] or r["note"])["untrusted"] is True
    assert bool(r["ended_at"]) == (status in ar.ENDED) and bool(r["in_progress_at"]) == (status == "in_progress")


def test_a_client_that_exits_1_while_still_working_is_no_failure(root, clock):
    ro = rounds(root, clock, Client(ask=task("working", "Waiting for the owner", code=1), get=task("working", code=1)))
    assert ar.exit_code_of(ro.ask(RID, [A], "q")["round"]) == 0
    clock.skip(seconds=20)
    out = ro.poll()
    assert out["polled"] == 1 and out["failed"] == 0 and rec(ro.show(RID))["status"] == "in_progress"


def test_the_same_id_twice_sends_once(root, clock):
    client = Client()
    first = rounds(root, clock, client).ask(RID, [A, B], "q")
    second = rounds(root, clock, client).ask(RID, [B, A], "q")
    assert (first["created"], second["created"]) == (True, False)
    assert second["round"] == first["round"] and len(client.sent) == 2


def test_the_same_id_with_another_question_is_refused(root, clock):
    client = Client()
    rounds(root, clock, client).ask(RID, [A], "q")
    for keys, text in (([A], "another"), ([B], "q")):
        with pytest.raises(ar.Refused) as e:
            rounds(root, clock, client).ask(RID, keys, text)
        assert e.value.code == "id_taken"
    assert client.sent == ["peer-a"]


def test_two_calls_at_once_with_one_id_send_once(root, clock):
    client = Client()
    rounds(root, clock, client).ask(RID2, [A], "warm the directory")
    client.sent.clear()
    gate = threading.Barrier(4)
    made = []

    def go():
        ro = rounds(root, clock, client)
        gate.wait(5)
        made.append(ro.ask(RID, [A, B], "q")["created"])

    ts = [threading.Thread(target=go) for _ in range(4)]
    [t.start() for t in ts]
    [t.join(20) for t in ts]
    assert sorted(made) == [False, False, False, True] and sorted(client.sent) == ["peer-a", "peer-b"]


def test_the_file_says_sending_before_the_client_starts(root, clock):
    seen = []

    def look(argv):
        seen.append(rec(json.loads(path_of(root).read_text("utf-8")))["status"])
        return task("submitted")

    rounds(root, clock, Client(ask=look)).ask(RID, [A], "q")
    assert seen == ["sending"]


def test_sending_is_flushed_to_the_disk_before_the_client_starts(root, clock, synced):
    seen = []
    ro = rounds(root, clock, Client(ask=lambda argv: seen.append(len(synced)) or task("submitted")))
    ro.directory.build()
    synced.clear()
    ro.ask(RID, [A], "q")
    assert seen == [3]          # the new file, its id, then `sending`


def test_a_dry_run_writes_and_sends_nothing(root, clock):
    client = Client()
    out = rounds(root, clock, client).ask(RID, [A], "q", dry_run=True)
    assert out["created"] is False and out["dry_run"] is True and rec(out)["status"] == "queued"
    assert client.sent == [] and not path_of(root).exists()


# ----------------------------------------------------------------- refusals

@pytest.mark.parametrize("rid,keys,text,code", [
    ("r-1", [A], "q", "bad_id"), ("../../etc/x", [A], "q", "bad_id"), (RID + "\n", [A], "q", "bad_id"),
    (RID, [], "q", "no_recipient"), (RID, [A, A], "q", "same_recipient"),
    (RID, [f"relay/peer-{x}" for x in "abcdefghijk"], "q", "too_many"),
    (RID, [A], "  \n", "no_text"), (RID, [A], "x" * 4001, "too_long"), (RID, [A], "a\x00b", "bad_text"),
    (RID, [A], "a\ud800b", "bad_text"),
    (RID, ["relay/nobody"], "q", "unknown_recipient"), (RID, ["nowhere/peer-a"], "q", "unknown_recipient"),
    (RID, [A, "relay/nobody"], "q", "unknown_recipient"),
    # an agent session on this machine has no route, however its id is written
    (RID, ["session/0f1e2d3c"], "q", "unknown_recipient"), (RID, ["tab:3"], "q", "unknown_recipient"),
    (RID, ["local/session-a"], "q", "unknown_recipient"), (RID, ["--json"], "q", "unknown_recipient"),
])
def test_a_refusal_sends_nothing_and_leaves_no_file(root, clock, rid, keys, text, code):
    client = Client()
    with pytest.raises(ar.Refused) as e:
        rounds(root, clock, client).ask(rid, keys, text)
    assert e.value.code == code and client.sent == []
    assert not list((root / ".bridge").glob("a2a-rounds/r-*"))


def test_the_limits_hold_at_their_edge(root, clock):
    client = Client()
    rounds(root, clock, client).ask(RID, [f"relay/peer-{x}" for x in "abcdefghij"], "x" * 4000)
    assert len(client.sent) == 10


def test_two_routes_of_one_bridge_are_one_recipient(root, clock):
    p = root / "infra/instances/studio.yaml"
    p.parent.mkdir(parents=True)
    p.write_text(yaml.safe_dump({"name": "studio", "relationship": "sibling", "a2a": [A, "other/peer-a"]}))
    client = Client()
    with pytest.raises(ar.Refused) as e:
        rounds(root, clock, client).ask(RID, [A, "other/peer-a"], "q")
    assert e.value.code == "same_recipient" and client.sent == []
    assert rec(rounds(root, clock, client).ask(RID, [A], "q"))["name"] == "studio"


@pytest.mark.parametrize("named, other", [("direct/peer-a", "relay"), ("relay/peer-a", "a2a.py")])
def test_the_named_route_is_used_whatever_the_directory_would_take(root, clock, named, other):
    """The dialog showed a route; the directory may prefer another one by the time the question leaves."""
    path = root / "infra/a2a-peers/peer-a.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump({"name": "peer-a", "scope": "user", "card_url": "https://a.example.com/", "also": [A]}), "utf-8")
    rs = rounds(root, clock, client := Client())
    dead = {"url": "https://a.example.com/", "at": None, "checked_at": ar.iso(clock()), "error": "timeout"}
    good = {"url": None, "at": ar.iso(clock()), "checked_at": ar.iso(clock()), "error": None}
    (root / ".bridge").mkdir()
    (root / ".bridge/a2a-directory.json").write_text(json.dumps({"v": 1, "sources": {}, "cards": {
        "direct/peer-a": dead if named.startswith("direct") else good, A: good if named.startswith("direct") else dead}}))
    out = rs.ask(RID, [named], "q")
    entry = next(e for e in rs.directory.build("cached")["entries"] if e["id"] == "peer-a" and len(e["routes"]) == 2)
    assert entry["route"] != named, "the directory would take the other one now"
    assert [r["key"] for r in out["round"]["recipients"]] == [named]
    assert len(client.argv) == 1 and other not in " ".join(client.argv[0][0][:4])
    assert out["round"]["recipients"][0]["via"] == (None if named.startswith("direct") else "relay")


def test_the_same_id_over_another_route_never_sends_a_second_time(root, clock):
    path = root / "infra/a2a-peers/peer-a.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump({"name": "peer-a", "scope": "user", "card_url": "https://a.example.com/", "also": [A]}), "utf-8")
    client = Client()
    rs = rounds(root, clock, client)
    rs.ask(RID, ["direct/peer-a"], "q")
    with pytest.raises(ar.Refused) as said:
        rs.ask(RID, [A], "q")
    assert said.value.code == "id_taken" and len(client.sent) == 1


def test_an_instance_without_an_address_is_refused(root, clock):
    p = root / "infra/instances/studio.yaml"
    p.parent.mkdir(parents=True)
    p.write_text(yaml.safe_dump({"name": "studio", "relationship": "sibling"}))
    with pytest.raises(ar.Refused) as e:
        rounds(root, clock).ask(RID, ["instance/studio"], "q")
    assert e.value.code == "no_address"


def test_ended_rounds_do_not_block_the_next_one(root, clock, monkeypatch):
    monkeypatch.setattr(ar, "MAX_OPEN", 2)
    ro = rounds(root, clock, Client(ask=task("completed", "x")))
    for i in range(4):
        assert ro.ask(f"r-{i:016x}", [A], "q")["created"]


def test_fifty_open_rounds_are_enough(root, clock, monkeypatch):
    monkeypatch.setattr(ar, "MAX_OPEN", 2)
    ro = rounds(root, clock)
    ro.ask("r-" + "0" * 16, [A], "q")
    ro.ask("r-" + "1" * 16, [A], "q")
    with pytest.raises(ar.Refused) as e:
        ro.ask(RID, [A], "q")
    assert e.value.code == "too_many_open"
    ro.close("r-" + "0" * 16)
    assert ro.ask(RID, [A], "q")["created"]


# ------------------------------------------------------ crash and unknown outcome

class Crash(BaseException):
    """The process dies: nothing after this point runs."""


def test_a_crash_between_write_and_send_never_sends_again(root, clock):
    with pytest.raises(Crash):
        rounds(root, clock, Client(ask=Crash())).ask(RID, [A], "q")
    later = Client()
    ro = rounds(root, clock, later)
    assert rec(ro.ask(RID, [A], "q"))["status"] == "sending"
    clock.skip(seconds=ar.SETTLE_AFTER_S - 1)
    assert rec(ro.show(RID))["status"] == "sending"
    clock.skip(seconds=2)
    out = ro.show(RID)
    assert rec(out)["status"] == "unclear" and rec(out)["ended_at"] and ar.exit_code_of(out["round"]) == 1
    ro.poll()
    ro.poll(now=True)
    assert later.sent == [] and later.read == []


def journal_events(root, *events, peer="peer-a"):
    j = aj.open_journal(root, environ={})
    ctx = json.loads(path_of(root).read_text("utf-8"))["context_id"]
    for name, fields in events:
        if name == "prepared" or fields.get("stage") == "card":
            fields = {"context_id": ctx, **fields}
        j.record(name, direction="out", peer=peer, prune=False, **fields)


@pytest.mark.parametrize("events,status", [
    ([], "unclear"),
    ([("prepared", {"message_id": "m1"})], "unclear"),
    ([("prepared", {"message_id": "m1"}), ("accepted", {"message_id": "m1", "task_id": "t-9", "state": "working"})], "in_progress"),
    ([("prepared", {"message_id": "m1"}), ("accepted", {"message_id": "m1", "task_id": "t-9", "state": "completed"})], "sent"),
    ([("prepared", {"message_id": "m1"}), ("send_failed", {"message_id": "m1", "error": "connection_refused"})], "failed"),
    ([("prepared", {"message_id": "m1"}), ("send_failed", {"message_id": "m1", "error": "http_404"})], "failed"),
    # the bytes may have left before the line broke
    ([("prepared", {"message_id": "m1"}), ("send_failed", {"message_id": "m1", "error": "timeout"})], "unclear"),
    ([("prepared", {"message_id": "m1"}), ("send_failed", {"message_id": "m1", "error": "ssl_eof"})], "unclear"),
    ([("prepared", {"message_id": "m1"}), ("send_failed", {"message_id": "m1", "error": "http_504"})], "unclear"),
    ([("prepared", {"message_id": "m1"}), ("send_failed", {"message_id": "m1", "error": "http_303"})], "unclear"),
    ([("prepared", {"message_id": "m1"}), ("send_failed", {"message_id": "m1", "error": "http_408"})], "unclear"),
    ([("prepared", {"message_id": "m1"}), ("send_failed", {"message_id": "m1", "error": "rpc_-32603"})], "unclear"),
    ([("prepared", {"message_id": "m1"}), ("send_failed", {"message_id": "m1", "error": "rpc_-32000"})], "unclear"),
    ([("prepared", {"message_id": "m1"}), ("send_failed", {"message_id": "m1", "error": "rpc_None"})], "unclear"),
    *[([("prepared", {"message_id": "m1"}), ("send_failed", {"message_id": "m1", "error": f"rpc_{c}"})], "failed")
      for c in (-32600, -32601, -32602, -32700)],
    ([("send_failed", {"ref": "card-1", "stage": "card", "error": "timeout"})], "failed"),
    # shed as busy, asked again by the client, and that second message has no outcome
    ([("prepared", {"message_id": "m1"}), ("accepted", {"message_id": "m1", "task_id": "t-8", "state": "failed"}),
      ("prepared", {"message_id": "m2"})], "unclear"),
])
def test_the_journal_settles_a_send_that_was_cut(root, clock, events, status):
    with pytest.raises(Crash):
        rounds(root, clock, Client(ask=Crash())).ask(RID, [A], "q")
    journal_events(root, *events)
    clock.skip(seconds=ar.SETTLE_AFTER_S + 1)
    client = Client(get=task("completed", "done", task_id="t-9"))
    ro = rounds(root, clock, client)
    assert rec(ro.show(RID))["status"] == status
    ro.poll()
    assert client.sent == [] and client.read == (["peer-a"] if status in ("sent", "in_progress") else [])
    if client.read:
        assert rec(ro.show(RID))["status"] == "answered" and client.argv[0][0][-1] == "t-9"


def test_another_peers_journal_lines_settle_nothing(root, clock):
    with pytest.raises(Crash):
        rounds(root, clock, Client(ask=Crash())).ask(RID, [A], "q")
    journal_events(root, ("prepared", {"message_id": "m1"}), ("accepted", {"message_id": "m1", "task_id": "t-9"}), peer="peer-b")
    clock.skip(seconds=ar.SETTLE_AFTER_S + 1)
    assert rec(rounds(root, clock).show(RID))["status"] == "unclear"


def test_one_id_on_two_ways_is_never_settled_by_guessing(root, clock):
    """The journal names the peer, not the broker, so its line could belong to either."""
    with pytest.raises(Crash):
        rounds(root, clock, Client(ask=Crash())).ask(RID, [A, "other/peer-a"], "q")
    journal_events(root, ("prepared", {"message_id": "m1"}), ("accepted", {"message_id": "m1", "task_id": "t-9"}))
    clock.skip(seconds=ar.SETTLE_AFTER_S + ar.QUEUE_MAX_S)
    out = rounds(root, clock).show(RID)
    assert "t-9" not in json.dumps(out) and {r["status"] for r in out["round"]["recipients"]} <= {"unclear", "failed"}


def test_a_recipient_the_crash_left_in_the_queue_is_not_sent_later(root, clock):
    with pytest.raises(Crash):
        rounds(root, clock, Client(ask=Crash())).ask(RID, [f"relay/peer-{x}" for x in "abcdefgh"], "q")
    waiting = [r["key"] for r in json.loads(path_of(root).read_text("utf-8"))["recipients"] if r["status"] == "queued"]
    assert waiting
    clock.skip(seconds=ar.QUEUE_MAX_S + 1)
    client = Client()
    r = rec(rounds(root, clock, client).show(RID), waiting[0])
    assert (r["status"], r["error"]["class"], r["sent_at"], client.sent) == ("failed", "not_sent", None, [])


@pytest.mark.parametrize("answer,status,klass", [
    (ad.NotStarted("OSError"), "failed", "not_started"),
    (ad.Run("", "", -9, True), "unclear", "timeout"),
    (ad.Run("", "Traceback\nrelay: broke\n", 1), "unclear", "client"),
    (ad.Run("no json here", "", 0), "unclear", "client"),
    (ad.Run('{"peers": []}', "", 0), "unclear", "client"),
    (RuntimeError("bug"), "unclear", "client"),
])
def test_an_unknown_outcome_is_unclear_never_failed(root, clock, answer, status, klass):
    r = rec(rounds(root, clock, Client(ask=answer)).ask(RID, [A], "q"))
    assert (r["status"], r["error"]["class"]) == (status, klass)


def test_a_late_journal_line_replaces_unclear(root, clock):
    with pytest.raises(Crash):
        rounds(root, clock, Client(ask=Crash())).ask(RID, [A], "q")
    journal_events(root, ("prepared", {"message_id": "m1"}))
    clock.skip(seconds=ar.SETTLE_AFTER_S)
    ro = rounds(root, clock, Client(get=task("completed", "here", task_id="t-9")))
    first = rec(ro.show(RID))
    assert first["status"] == "unclear"
    ro.read(RID)
    clock.skip(minutes=1)
    assert rec(ro.show(RID))["read_at"] and rec(ro.show(RID))["ended_at"] == first["ended_at"]     # nothing new, nothing moves
    journal_events(root, ("accepted", {"message_id": "m1", "task_id": "t-9", "state": "working"}))
    clock.skip(hours=1)
    assert ro.poll()["changed"] == [RID]
    assert rec(ro.show(RID))["answer"]["text"] == "here"


def test_a_send_is_not_settled_while_the_client_may_still_ask_a_busy_peer_again():
    longest = a2a.CARD_TIMEOUT_S + (a2a.BUSY_RETRIES + 1) * a2a.SEND_TIMEOUT_S + a2a.BUSY_RETRIES * a2a.BUSY_MAX_WAIT_S
    assert ar.SETTLE_AFTER_S > longest


@pytest.mark.parametrize("breaks,code", [("unlink", "gone"), ("cut", "unreadable")])
def test_a_round_file_lost_while_sending_is_no_refusal_and_never_sends_again(root, clock, monkeypatch, capsys, breaks, code):
    def lose(argv):
        path_of(root).unlink() if breaks == "unlink" else path_of(root).write_text("{")
        return task("submitted")

    client = Client(ask=lose)
    monkeypatch.setattr(ar.a2a, "repo_root", lambda: root)
    make = ar.Rounds
    monkeypatch.setattr(ar, "Rounds", lambda r: make(r, now=clock, run=client))
    for args in (["ask", "--id", RID, "--to", A, "--", "q"], ["ask", "--id", RID, "--to", A, "--", "q"], ["show", RID],
                 ["poll", RID]):
        assert ar.main(args) == 1, args
        assert json.loads(capsys.readouterr().out)["error"]["code"] == code, args
    assert client.sent == ["peer-a"]


def test_a_round_that_vanished_with_its_folder_is_not_sent_again(root, clock):
    client = Client()
    rounds(root, clock, client).ask(RID, [A], "q")
    folder = path_of(root).parent
    for f in list(folder.iterdir()):
        f.unlink()
    folder.rmdir()
    with pytest.raises(ar.Lost) as e:
        rounds(root, clock, client).ask(RID, [A], "q")
    assert e.value.code == "gone" and client.sent == ["peer-a"]


@pytest.mark.parametrize("step", ["_create", "_remember"])
def test_a_round_that_could_not_be_written_leaves_nothing_behind(root, clock, monkeypatch, step):
    client = Client()
    with monkeypatch.context() as m:
        def full(fd):
            raise OSError(28, "No space left on device")
        m.setattr(os, "fsync", full)
        if step == "_remember":
            real = ar.Rounds._create

            def create(self, round_):
                m.setattr(os, "fsync", lambda fd: None)
                real(self, round_)
                m.setattr(os, "fsync", full)
            m.setattr(ar.Rounds, "_create", create)
        ro = rounds(root, clock, client)
        ro.directory.build = lambda *a, **k: {"entries": [{"key": A, "name": "peer-a", "can_ask": True, "routes": [
            {"key": A, "via": "relay", "environment": "prod"}]}]}
        with pytest.raises(OSError):
            ro.ask(RID, [A], "q")
    assert client.sent == [] and not path_of(root).exists()
    assert rounds(root, clock, client).ask(RID, [A], "q")["created"] is True


def test_without_fcntl_the_threads_still_wait_for_each_other(root, clock, monkeypatch):
    held = threading.Lock()

    class Msvcrt:
        LK_NBLCK, LK_UNLCK = 1, 2

        @staticmethod
        def locking(fd, mode, size):
            if mode == 2:
                held.release()
            elif not held.acquire(blocking=False):
                raise OSError(13, "locked")

    monkeypatch.setattr(ad, "fcntl", None)
    monkeypatch.setattr(ad, "msvcrt", Msvcrt)
    keys = [f"relay/peer-{x}" for x in "abcdefgh"]
    for i in range(5):
        out = rounds(root, clock).ask(f"r-{i:016x}", keys, "q")
        assert {r["status"] for r in out["round"]["recipients"]} == {"sent"}
    monkeypatch.setattr(ad, "msvcrt", None)
    client = Client()
    with pytest.raises(ar.Refused) as e:
        rounds(root, clock, client).ask(RID, keys, "q")
    assert e.value.code == "no_lock" and client.sent == []


def test_a_late_result_replaces_unclear(root, clock):
    client = Client()

    def slow(argv):
        clock.skip(seconds=ar.SETTLE_AFTER_S + 5)
        assert rec(rounds(root, clock).show(RID))["status"] == "unclear"
        return task("completed", "here")

    client.answers["ask"] = slow
    r = rec(rounds(root, clock, client).ask(RID, [A], "q"))
    assert r["status"] == "answered" and r["error"] is None


# ------------------------------------------------------------------ polling

def test_the_waiting_time_grows_and_ends(root, clock):
    ro = rounds(root, clock, Client(get=task("working")))
    ro.ask(RID, [A], "q")
    gaps, total = [], 0.0
    for _ in range(400):
        r = rec(ro.show(RID))
        if r["next_poll_at"] is None:
            break
        gap = (aj.parse_ts(r["next_poll_at"]) - clock()).total_seconds()
        gaps.append(gap)
        total += gap
        clock.skip(seconds=gap)
        ro.poll()
    assert gaps[:7] == [15, 30, 60, 120, 240, 480, 600] and 1800 in gaps and gaps[-1] == 7200
    assert rec(ro.show(RID))["status"] == "stopped" and total >= 14 * 86400


def test_look_now_still_reads_a_stopped_round(root, clock):
    client = Client(get=task("completed", "late but here"))
    ro = rounds(root, clock, client)
    ro.ask(RID, [A], "q")
    clock.skip(days=15)
    assert ro.poll()["polled"] == 0 and rec(ro.show(RID))["status"] == "stopped"
    assert ro.poll(RID, now=True) == {"polled": 1, "changed": [RID], "failed": 0}
    assert rec(ro.show(RID))["answer"]["text"] == "late but here"


def test_due_reads_only_what_is_due_and_never_an_ended_one(root, clock):
    client = Client(ask={"peer-a": task("completed", "x"), "peer-b": task("working")}, get=task("working"))
    ro = rounds(root, clock, client)
    ro.ask(RID, [A, B], "q")
    assert ro.poll() == {"polled": 0, "changed": [], "failed": 0}
    clock.skip(seconds=15)
    assert ro.poll()["polled"] == 1 and client.read == ["peer-b"]
    argv, timeout = client.argv[-1]
    assert argv[-4:] == ["get", "--json", "peer-b", "t-1"] and timeout == ar.READ_TIMEOUT_S


def test_an_ended_recipient_never_goes_back(root, clock):
    ro = rounds(root, clock)
    ro.ask(RID, [A], "q")

    def overtaken(argv):
        other = rounds(root, clock, Client(get=task("completed", "done")))
        clock.skip(seconds=30)
        other.poll()
        return task("working")

    clock.skip(seconds=15)
    ro.run = ro.directory.run = Client(get=overtaken)
    ro.poll()
    assert rec(ro.show(RID))["status"] == "answered"


def test_a_failed_read_keeps_the_status_and_says_why(root, clock):
    ro = rounds(root, clock, Client(ask=task("working"), get=ad.Run("", "relay: not reachable\n", 2)))
    ro.ask(RID, [A], "q")
    clock.skip(seconds=15)
    out = ro.poll()
    r = rec(ro.show(RID))
    assert out == {"polled": 1, "changed": [RID], "failed": 1}
    assert r["status"] == "in_progress" and r["error"]["text"] == "relay: not reachable" and r["next_poll_at"]
    ro.run = Client(get=task("working"))
    clock.skip(seconds=30)
    ro.poll()
    assert rec(ro.show(RID))["error"] is None


def test_a_broken_broker_file_stops_reading_not_the_round(root, clock):
    ro = rounds(root, clock)
    ro.ask(RID, [A], "q")
    (root / "infra/a2a-brokers/relay.yaml").write_text("name: [broken\n")
    clock.skip(seconds=15)
    assert ro.poll()["failed"] == 1
    r = rec(ro.show(RID))
    assert r["status"] == "sent" and r["error"]["class"] == "no_route"
    with pytest.raises(ar.Refused):
        ro.ask(RID2, [A], "q")


def test_two_pollers_at_once_read_once(root, clock):
    client = Client(get=task("working"))
    rounds(root, clock, client).ask(RID, [A, B], "q")
    clock.skip(seconds=15)
    for now in (False, True):
        client.read.clear()
        gate, counts = threading.Barrier(4), []

        def go(now=now, gate=gate, counts=counts):
            ro = rounds(root, clock, client)
            gate.wait(5)
            counts.append(ro.poll(now=now)["polled"])

        ts = [threading.Thread(target=go) for _ in range(4)]
        [t.start() for t in ts]
        [t.join(20) for t in ts]
        assert sum(counts) == 2 and sorted(client.read) == ["peer-a", "peer-b"], f"now={now}"
        clock.skip(seconds=10)


def test_one_call_reads_a_bounded_number(root, clock, monkeypatch):
    monkeypatch.setattr(ar, "MAX_READS", 3)
    client = Client(get=task("working"))
    ro = rounds(root, clock, client)
    ro.ask(RID, [f"relay/peer-{x}" for x in "abcde"], "q")
    clock.skip(seconds=15)
    assert [ro.poll()["polled"] for _ in range(3)] == [3, 2, 0]
    assert len(set(client.read)) == 5


# ------------------------------------------------- what the other side says is data

def test_foreign_text_is_cut_cleaned_and_labelled(root, clock):
    long = "\x1b[2J" + "a" * 25000 + "\ud800"
    ro = rounds(root, clock, Client(ask={"peer-a": task("completed", long), "peer-b": task("working", long)}))
    out = ro.ask(RID, [A, B], "q")
    answer, note = rec(out, A)["answer"], rec(out, B)["note"]
    assert len(answer["text"]) == 20000 and answer["truncated"] is True and "\x1b" not in answer["text"]
    assert len(note["text"]) == 500 and note["untrusted"] is True


@pytest.mark.parametrize("bad", ["--json", "", None, 7, "a b", "x" * 200, "t\n", "../x", "urn/task+1="])
def test_an_id_that_could_be_an_option_is_never_passed_on(root, clock, bad):
    client = Client(ask={"peer-a": task("working", task_id=bad, context_id=bad), "peer-b": task("odd", task_id=bad)})
    ro = rounds(root, clock, client)
    out = ro.ask(RID, [A, B], "q")
    r = rec(out)
    assert (r["status"], r["error"]["class"], r["task_id"], r["context_id"]) == ("in_progress", "no_task_id", None, None)
    assert r["next_poll_at"] is None and rec(out, B)["status"] == "unclear"
    clock.skip(hours=1)
    ro.poll(now=True)
    assert client.read == []


def test_an_odd_state_is_not_repeated(root, clock):
    r = rec(rounds(root, clock, Client(ask=task("<b>" + "x" * 900))).ask(RID, [A], "q"))
    assert r["status"] == "sent" and r["state"] == "unknown"


def test_text_that_turns_the_reading_direction_is_cleaned(root, clock):
    r = rec(rounds(root, clock, Client(ask=task("completed", "a\u202eb\u2066c"))).ask(RID, [A], "q"))
    assert r["answer"]["text"] == "abc"


# ------------------------------------------------------ list, read, close, retention

def test_unread_is_shared_through_the_file(root, clock):
    ro = rounds(root, clock, Client(ask={"peer-a": task("completed", "x"), "peer-b": task("rejected", "no"),
                                         "peer-c": task("working")}, get=task("completed", "y")))
    ro.ask(RID, [A, B, C], "q")
    other = rounds(root, clock)
    assert other.list()["unread"] == 2
    assert rec(ro.read(RID, A), A)["read_at"] and other.list()["unread"] == 1
    out = ro.read(RID)
    assert other.list()["unread"] == 0 and rec(out, C)["read_at"] is None
    clock.skip(seconds=15)
    ro.poll()
    assert other.list()["unread"] == 1
    with pytest.raises(ar.Refused) as e:
        ro.read(RID, "relay/peer-l")
    assert e.value.code == "unknown_recipient"


def test_a_read_question_back_stays_read_until_something_changes(root, clock):
    client = Client(ask=task("input_required", "Which one?"), get=task("input_required", "Which one?"))
    ro = rounds(root, clock, client)
    ro.ask(RID, [A], "q")
    assert ro.list()["unread"] == 1
    ro.read(RID)
    clock.skip(seconds=15)
    ro.poll()
    assert client.read and ro.list()["unread"] == 0
    for state, unread in (("working", 0), ("input_required", 1)):       # a second question back is news
        client.answers["get"] = task(state)
        clock.skip(seconds=60)
        ro.poll()
        assert ro.list()["unread"] == unread
    ro.read(RID)
    client.answers["get"] = task("completed", "x")
    clock.skip(seconds=120)
    ro.poll()
    assert ro.list()["unread"] == 1


def test_list_is_newest_first_and_names_the_next_due_time(root, clock):
    ro = rounds(root, clock)
    ro.ask(RID, [A], "old")
    clock.skip(minutes=1)
    ro.ask(RID2, [B], "new")
    path_of(root, "r-" + "a" * 16).write_text("{broken")
    out = ro.list()
    assert [r["id"] for r in out["rounds"]] == [RID2, RID] and out["unreadable"] == ["r-" + "a" * 16]
    assert out["next_due_at"] == rec(out["rounds"][1])["next_poll_at"]
    ro.close(RID)
    assert ro.list()["next_due_at"] == rec(out["rounds"][0], B)["next_poll_at"]


def test_a_cut_send_wakes_the_loop_by_itself(root, clock):
    with pytest.raises(Crash):
        rounds(root, clock, Client(ask=Crash())).ask(RID, [A], "q")
    ro = rounds(root, clock)
    due = aj.parse_ts(ro.list()["next_due_at"])
    assert (due - clock()).total_seconds() == ar.SETTLE_AFTER_S
    clock.t = due
    assert ro.poll() == {"polled": 0, "changed": [RID], "failed": 1}


def test_a_closed_round_is_not_read_and_goes_after_90_days(root, clock):
    client = Client()
    ro = rounds(root, clock, client)
    ro.ask(RID, [A], "q")
    ro.ask(RID2, [A], "stays open")
    closed = ro.close(RID)["round"]
    assert closed["closed_at"] and ro.close(RID)["round"]["closed_at"] == closed["closed_at"]
    clock.skip(minutes=1)
    ro.poll(RID)
    ro.poll(RID, now=True)
    clock.skip(days=89)
    ro.poll(RID)
    assert client.read == [] and path_of(root).exists()
    clock.skip(days=2)
    ro.poll()
    assert not path_of(root).exists() and path_of(root, RID2).exists()
    sent = len(client.sent)
    with pytest.raises(ar.Lost):
        ro.ask(RID, [A], "q")              # cleaned up is not forgotten
    assert len(client.sent) == sent


def test_closing_keeps_what_was_not_sent_yet_from_going_out(root, clock):
    client = Client()

    def close_it(argv):
        rounds(root, clock).close(RID)
        return task("working")

    client.answers["ask"] = {f"peer-{x}": close_it for x in "abcdefgh"}
    out = ar.Rounds(root, now=clock, run=client, workers=1).ask(RID, [f"relay/peer-{x}" for x in "abcdefgh"], "q")
    assert client.sent == ["peer-a"]
    assert [r["status"] for r in out["round"]["recipients"]] == ["in_progress"] + ["failed"] * 7


def test_an_interrupt_stops_the_queue_and_keeps_reading_what_went_out(root, clock):
    client = Client(ask={"peer-a": task("working"), "peer-b": KeyboardInterrupt()})
    keys = [f"relay/peer-{x}" for x in "abcd"]
    with pytest.raises(KeyboardInterrupt):
        ar.Rounds(root, now=clock, run=client, workers=1).ask(RID, keys, "q")
    out = rounds(root, clock).show(RID)["round"]
    assert client.sent == ["peer-a", "peer-b"] and out["closed_at"] is None
    assert [r["status"] for r in out["recipients"]] == ["in_progress", "sending", "failed", "failed"]
    assert out["recipients"][0]["next_poll_at"]


def test_the_folder_and_its_files_are_private(root, clock):
    folder = root / ".bridge" / "a2a-rounds"
    folder.mkdir(parents=True, mode=0o755)
    old = os.umask(0)
    try:
        rounds(root, clock).ask(RID, [A], "q")
    finally:
        os.umask(old)
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    files = list(folder.iterdir())
    assert path_of(root) in files and {stat.S_IMODE(f.stat().st_mode) for f in files} == {0o600}


def test_a_changed_file_cannot_name_a_program_or_leave_the_folder(root, clock):
    ro = rounds(root, clock)
    ro.ask(RID, [A], "q")
    data = json.loads(path_of(root).read_text("utf-8"))
    for change in ({"id": RID2}, {"v": 2}, {"recipients": "x"}, {"recipients": [{"key": "../../x", "status": "sent"}]},
                   {"recipients": [{**data["recipients"][0], "next_poll_at": 7}]},
                   {"recipients": [{**data["recipients"][0], "note": "x"}]},
                   {"recipients": [{**data["recipients"][0], "answer": {"text": 7}}]}):
        path_of(root).write_text(json.dumps({**data, **change}))
        assert ro.list()["unreadable"] == [RID]
        for look in (ro.show, ro.close, lambda rid: ro.ask(rid, [A], "q")):
            with pytest.raises(ar.Lost) as e:
                look(RID)
            assert e.value.code == "unreadable"


# --------------------------------------------------------- the command, real processes

FAKE = '''
import json, os, signal, sys
from pathlib import Path
root = Path.cwd()
args = sys.argv[3:]
if args[0] == "peers":
    print(json.dumps({"peers": [{"id": "peer-a"}, {"id": "peer-b"}, {"id": "peer-c"}]}))
    sys.exit(0)
with open(root / "calls.log", "a") as fh:
    fh.write(args[0] + "\\n")
if args[0] == "ask" and (root / "kill-the-caller").exists():
    os.kill(os.getppid(), signal.SIGKILL)
    sys.exit(0)
print(json.dumps({"state": "working", "task_id": "t-1", "context_id": "c-1", "text": "held"}))
sys.exit(1)
'''


def cli(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("A2A_")}
    return subprocess.Popen(["bash", str(SKILL / "a2a.sh"), "round", *args], cwd=root, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def out_of(p):
    out, err = p.communicate(timeout=60)
    return p.returncode, (json.loads(out) if out.strip() else None), err


def calls(root, verb):
    log = root / "calls.log"
    return log.read_text().split().count(verb) if log.exists() else 0


@pytest.fixture
def real(root):
    (root / CLIENT).write_text(FAKE, "utf-8")
    (root / "infra/a2a-brokers/other.yaml").unlink()
    return root


def test_a_killed_process_never_sends_twice(real):
    (real / "kill-the-caller").write_text("")
    code, _, _ = out_of(cli(real, "ask", "--id", RID, "--to", A, "--json", "--", "q"))
    assert code == -9 and calls(real, "ask") == 1
    (real / "kill-the-caller").unlink()
    code, out, _ = out_of(cli(real, "ask", "--id", RID, "--to", A, "--json", "--", "q"))
    assert code == 0 and out["created"] is False and rec(out)["status"] == "sending" and calls(real, "ask") == 1


def test_two_processes_poll_and_ask_once(real):
    results = [out_of(p) for p in [cli(real, "ask", "--id", RID, "--to", A, B, "--json", "--", "--q", ) for _ in range(3)]]
    assert sorted(r[1]["created"] for r in results) == [False, False, True] and calls(real, "ask") == 2
    data = json.loads(path_of(real).read_text("utf-8"))
    assert data["text"] == "--q" and {r["status"] for r in data["recipients"]} == {"in_progress"}
    for r in data["recipients"]:
        r["next_poll_at"] = data["created_at"]
    path_of(real).write_text(json.dumps(data))
    results = [out_of(p) for p in [cli(real, "poll", "--due", "--json") for _ in range(4)]]
    assert sum(r[1]["polled"] for r in results) == 2 and calls(real, "get") == 2 and {r[0] for r in results} == {0}


def test_the_command_line_answers_in_json(real):
    code, out, _ = out_of(cli(real, "directory", "--cached", "--json"))
    assert code == 0 and out["entries"] == []
    code, out, _ = out_of(cli(real, "directory", "--json"))
    assert code == 0 and [e["key"] for e in out["entries"]] == [A, B, C]
    ps = {name: cli(real, *args) for name, args in {
        "no verb": [], "bad flag": ["list", "--nope"], "both": ["poll", "--due", "--now"], "gone": ["show", RID],
        "no text": ["ask", "--id", RID, "--to", A], "dry": ["ask", "--id", RID, "--to", A, "--dry-run", "--", "q"],
        "session": ["ask", "--id", RID, "--to", "session/x", "--", "q"], "list": ["list", "--json"]}.items()}
    got = {name: out_of(p) for name, p in ps.items()}
    for name in ("no verb", "bad flag", "both", "no text"):
        assert got[name][0] == 2 and got[name][1]["error"]["code"] == "usage", name
    assert got["gone"][0] == 2 and got["gone"][1]["error"]["code"] == "not_found"
    assert got["session"][0] == 2 and got["session"][1]["error"]["code"] == "unknown_recipient"
    assert got["dry"][0] == 0 and got["dry"][1]["dry_run"] is True
    assert got["list"][1] == {"rounds": [], "unread": 0, "next_due_at": None, "unreadable": []}
    assert calls(real, "ask") == 0


def test_a_disk_that_takes_no_file_is_no_silent_refusal(real):
    (real / ".bridge").mkdir()
    (real / ".bridge" / "a2a-rounds").write_text("a file where the folder belongs")
    code, out, _ = out_of(cli(real, "ask", "--id", RID, "--to", A, "--", "q"))
    assert code == 1 and out["error"]["code"] == "storage" and calls(real, "ask") == 0


def test_a_terminal_without_utf8_still_gets_the_json(real):
    (real / CLIENT).write_text(FAKE.replace('"held"', '"a \\u2192 b"').replace("json.dumps({\"state\"", "json.dumps(ensure_ascii=False, obj={\"state\""))
    env = {**os.environ, "PYTHONIOENCODING": "ascii"}
    p = subprocess.run(["bash", str(SKILL / "a2a.sh"), "round", "ask", "--id", RID, "--to", A, "--", "q"], cwd=real, env=env,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    assert rec(json.loads(p.stdout))["note"]["text"] == "a \u2192 b"


def test_the_command_exits_1_for_an_unclear_recipient(real):
    (real / CLIENT).write_text(FAKE.replace('print(json.dumps({"state"', 'sys.exit("broke")\nprint(json.dumps({"state"'))
    code, out, _ = out_of(cli(real, "ask", "--id", RID, "--to", A, "--", "q"))
    assert code == 1 and rec(out)["status"] == "unclear" and rec(out)["error"]["text"] == "broke"


# ------------------------------------------------------- the real a2a.py on loopback

class Agent(BaseHTTPRequestHandler):
    state, seen = "TASK_STATE_WORKING", []

    def log_message(self, *a):
        pass

    def reply(self, body):
        raw = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.reply({"name": "agent", "skills": [{"id": "qa"}], "supportedInterfaces": [
            {"url": f"http://127.0.0.1:{self.server.server_port}/", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).seen.append(body)
        self.reply({"jsonrpc": "2.0", "id": body["id"], "result": {"task": {
            "id": "task-7", "contextId": "agent-ctx", "status": {"state": type(self).state},
            "artifacts": [{"parts": [{"text": "All fine."}]}] if "COMPLETED" in type(self).state else []}}})


def test_the_real_client_sends_reads_and_leaves_its_trace(root, clock, monkeypatch):
    monkeypatch.delenv("A2A_JOURNAL_DIR", raising=False)
    monkeypatch.delenv("A2A_JOURNAL_LEVEL", raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    server = HTTPServer(("127.0.0.1", 0), Agent)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Agent.state, Agent.seen = "TASK_STATE_WORKING", []
    peers = root / "infra/a2a-peers"
    peers.mkdir(parents=True)
    url = f"http://127.0.0.1:{server.server_port}/.well-known/agent-card.json"
    (peers / "near.yaml").write_text(yaml.safe_dump({"name": "near", "scope": "user", "card_url": url}))

    def run(argv, timeout, cwd):
        return ad.run_client(argv, timeout, cwd) if "a2a.py" in argv[1] else ad.Run('{"peers": []}', "", 0)

    ro = ar.Rounds(root, now=clock, run=run)
    try:
        out = ro.ask(RID, ["direct/near"], "--how is it?")
        r = rec(out, "direct/near")
        assert (r["status"], r["task_id"], r["context_id"], r["via"]) == ("in_progress", "task-7", "agent-ctx", None)
        message = Agent.seen[0]["params"]["message"]
        assert message["parts"] == [{"text": "--how is it?"}] and message["contextId"] == out["round"]["context_id"]
        Agent.state = "TASK_STATE_COMPLETED"
        clock.skip(seconds=15)
        assert ro.poll()["changed"] == [RID]
        assert rec(ro.show(RID), "direct/near")["answer"]["text"] == "All fine."
        assert len(Agent.seen) == 2
    finally:
        server.shutdown()
        server.server_close()
    # nobody listens any more: the journal proves that the second question never left
    r = rec(ro.ask(RID2, ["direct/near"], "still there?"), "direct/near")
    assert r["status"] == "failed" and r["error"]["class"] == "connection_refused"


def test_a_post_does_not_follow_a_redirect_to_a_dead_place(root, clock, monkeypatch):
    monkeypatch.delenv("A2A_JOURNAL_DIR", raising=False)
    monkeypatch.delenv("A2A_JOURNAL_LEVEL", raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    got = []

    class Moved(Agent):
        def do_POST(self):
            got.append(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(303)
            self.send_header("Location", "http://127.0.0.1:1/result")
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = HTTPServer(("127.0.0.1", 0), Moved)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    peers = root / "infra/a2a-peers"
    peers.mkdir(parents=True)
    url = f"http://127.0.0.1:{server.server_port}/.well-known/agent-card.json"
    (peers / "near.yaml").write_text(yaml.safe_dump({"name": "near", "card_url": url}))
    (peers / "broken.yaml").write_text("name: another\n")          # takes out only itself, in a2a.py too

    def run(argv, timeout, cwd):
        return ad.run_client(argv, timeout, cwd) if "a2a.py" in argv[1] else ad.Run('{"peers": []}', "", 0)

    try:
        r = rec(ar.Rounds(root, now=clock, run=run).ask(RID, ["direct/near"], "q"), "direct/near")
    finally:
        server.shutdown()
        server.server_close()
    assert len(got) == 1 and r["status"] == "unclear" and "303" in r["error"]["text"]


def test_the_limit_of_the_question_is_the_runtimes_own():
    text = (REPO / "agents/_runtime/executor.py").read_text("utf-8")
    assert f"{ar.TEXT_MAX}" in text
