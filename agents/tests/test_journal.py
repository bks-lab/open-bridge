"""The A2A journal, inbound side: what the runtime writes about the traffic it serves.

The library is skills/a2a/scripts/a2a_journal.py (one implementation for both
directions); the runtime loads it from the repo and writes ``received``, ``refused``
with a reason, ``turn_started`` and ``turn_finished`` (level steps), the approval
events and every state change. No wording at any level below ``content``, and a
journal that cannot write never changes an answer.

Hermetic: a fake runner, the journal folder under tmp_path (conftest).
"""
from __future__ import annotations

import asyncio
import dataclasses
import json
import time

import pytest
from a2a.utils import DEFAULT_RPC_URL
from starlette.testclient import TestClient

import _runtime.server as server_module
from _runtime import journal as runtime_journal
from _runtime.approval import ApprovalConfig, Decision
from _runtime.policy import ACTION
from _runtime.auth import AuthConfig, Peer
from _runtime.config import load_agent_config
from _runtime.runner import usage_of
from _runtime.server import build_app

V1 = {"A2A-Version": "1.0"}
TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
TRACEPARENT = f"00-{TRACE}-00f067aa0ba902b7-01"
QUESTION = "What is the plan for the demo?"
ANSWER = "The plan is unchanged."
TOKEN = "a" * 40


class _FakeRunner:
    def __init__(self, **_kwargs):
        pass

    async def __call__(self, prompt, *, context_id=None, resume_session_id=None):
        return ANSWER

    async def stream(self, prompt, *, context_id=None, resume_session_id=None):
        yield {"kind": "step", "tool": "Read", "label": "Reading notes"}
        yield {"kind": "usage", "input_tokens": 3000, "output_tokens": 1100, "tokens": 4100}
        yield {"kind": "answer", "text": ANSWER}


class _FakeApprover:
    decision = Decision("approve")

    def __init__(self, cfg, **_kwargs):
        pass

    async def __call__(self, request):
        await asyncio.sleep(0)
        return _FakeApprover.decision


def _events(folder):
    return [json.loads(x) for f in sorted(folder.glob("events-*.jsonl")) for x in f.read_text().splitlines()]


def _send(client, text=QUESTION, headers=None):
    params = {"message": {"role": "ROLE_USER", "messageId": "m-in-1", "parts": [{"text": text}]},
              "configuration": {"returnImmediately": True}}
    r = client.post(DEFAULT_RPC_URL, json={"jsonrpc": "2.0", "id": "1", "method": "SendMessage", "params": params},
                    headers={**V1, **(headers or {})})
    return r


def _final(client, task_id, headers=None, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        r = client.post(DEFAULT_RPC_URL, json={"jsonrpc": "2.0", "id": "2", "method": "GetTask",
                                               "params": {"id": task_id}}, headers={**V1, **(headers or {})})
        task = r.json()["result"]
        if task["status"]["state"] not in ("TASK_STATE_SUBMITTED", "TASK_STATE_WORKING"):
            return task
        time.sleep(0.05)
    return task


def _until(folder, event, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if any(e["event"] == event for e in _events(folder)):
            return
        time.sleep(0.02)


@pytest.fixture
def jdir(tmp_path, monkeypatch):
    folder = tmp_path / "journal"
    monkeypatch.setenv("A2A_JOURNAL_DIR", str(folder))
    monkeypatch.setattr(server_module, "SubprocessClaudeRunner", _FakeRunner)
    monkeypatch.setattr(server_module, "CommandApprover", _FakeApprover)
    _FakeApprover.decision = Decision("approve")
    return folder


def _client(cfg):
    return TestClient(build_app(cfg))


def _cfg(**changes):
    return dataclasses.replace(load_agent_config("_template", environment="test"), **changes)


def test_a_question_is_journaled_by_its_ids_without_wording(jdir, monkeypatch):
    monkeypatch.setenv("A2A_JOURNAL_LEVEL", "states")
    with _client(_cfg()) as c:
        task = _send(c, headers={"traceparent": TRACEPARENT}).json()["result"]["task"]
        assert _final(c, task["id"])["status"]["state"] == "TASK_STATE_COMPLETED"
        _until(jdir, "state")
    events = _events(jdir)
    received = [e for e in events if e["event"] == "received"]
    assert len(received) == 1
    r = received[0]
    assert r["direction"] == "in" and r["task_id"] == task["id"] and r["context_id"] == task["contextId"]
    assert r["message_id"] == "m-in-1" and r["trace_id"] == TRACE and r["agent"] == "_template"
    assert r["kind"] == "question" and r["level"] == "states"
    states = [e["state"] for e in events if e["event"] == "state"]
    assert states[-1] == "completed" and "working" in states
    # level states: no steps, and no wording at all
    assert not [e for e in events if e["event"].startswith("turn_")]
    dump = json.dumps(events)
    assert QUESTION not in dump and ANSWER not in dump


def test_at_level_steps_a_turn_has_duration_model_and_tokens(jdir, monkeypatch):
    monkeypatch.setenv("A2A_JOURNAL_LEVEL", "steps")
    with _client(_cfg()) as c:
        task = _send(c).json()["result"]["task"]
        _final(c, task["id"])
        _until(jdir, "turn_finished")
    turns = {e["event"]: e for e in _events(jdir) if e["event"].startswith("turn_")}
    done = turns["turn_finished"]
    assert set(turns) == {"turn_started", "turn_finished"}
    assert done["outcome"] == "ok" and isinstance(done["duration_ms"], int)
    assert done["model"] and done["tokens"] == 4100 and done["level"] == "steps"


def test_without_a_traceparent_the_trace_id_is_absent_not_invented(jdir):
    with _client(_cfg()) as c:
        task = _send(c).json()["result"]["task"]
        _final(c, task["id"])
    assert all(e["trace_id"] is None for e in _events(jdir))


class _SlowRunner(_FakeRunner):
    async def stream(self, prompt, *, context_id=None, resume_session_id=None):
        await asyncio.sleep(0.4)
        yield {"kind": "answer", "text": ANSWER}


def test_a_shed_turn_is_refused_with_the_reason_busy(jdir, monkeypatch):
    monkeypatch.setattr(server_module, "SubprocessClaudeRunner", _SlowRunner)
    with _client(_cfg(max_concurrency=1)) as c:
        first = _send(c).json()["result"]["task"]
        second = _send(c).json()["result"]["task"]
        _final(c, second["id"])
        _final(c, first["id"])
    refused = [e for e in _events(jdir) if e["event"] == "refused"]
    assert [(e["task_id"], e["cause"]) for e in refused] == [(second["id"], "busy")]


def test_an_empty_message_is_refused_with_the_reason_empty(jdir):
    with _client(_cfg()) as c:
        task = _send(c, text="  ").json()["result"]["task"]
        _final(c, task["id"])
    assert [e["cause"] for e in _events(jdir) if e["event"] == "refused"] == ["empty"]


def test_a_call_without_a_token_is_refused_with_the_reason_auth(jdir):
    cfg = _cfg(trust="peer", auth=AuthConfig(mode="bearer", peers=(Peer(id="peer-b", token=TOKEN),)))
    with _client(cfg) as c:
        assert _send(c).status_code == 401
        assert _send(c, headers={"Authorization": "Bearer " + "b" * 40}).status_code == 401
        ok = _send(c, headers={"Authorization": f"Bearer {TOKEN}"})
        assert ok.status_code == 200
        _final(c, ok.json()["result"]["task"]["id"], headers={"Authorization": f"Bearer {TOKEN}"})
    events = _events(jdir)
    refused = [e for e in events if e["event"] == "refused"]
    # two refusals from one source within a minute fold into one line (review finding 3)
    assert [e["cause"] for e in refused] == ["auth"] and all(e["peer"] is None for e in refused)
    assert refused[0]["ref"].startswith("auth-") and refused[0]["count"] == 1
    assert [e["peer"] for e in events if e["event"] == "received"] == ["peer-b"]


def test_an_approval_is_requested_and_decided_in_the_journal(jdir):
    cfg = _cfg(approval=ApprovalConfig(command=("fake",), timeout_sec=60))
    _FakeApprover.decision = Decision("reject")
    with _client(cfg) as c:
        task = _send(c).json()["result"]["task"]
        assert _final(c, task["id"])["status"]["state"] == "TASK_STATE_REJECTED"
        _until(jdir, "approval_decided")
    events = _events(jdir)
    names = [e["event"] for e in events]
    assert names.index("approval_requested") < names.index("approval_decided")
    decided = next(e for e in events if e["event"] == "approval_decided")
    assert decided["verdict"] == "reject" and decided["auto"] is False
    assert [e["state"] for e in events if e["event"] == "state"][-1] == "rejected"
    assert ANSWER not in json.dumps(events)


def test_a_journal_that_cannot_write_never_changes_the_answer(tmp_path, monkeypatch):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("x")
    monkeypatch.setenv("A2A_JOURNAL_DIR", str(blocker))
    monkeypatch.setattr(server_module, "SubprocessClaudeRunner", _FakeRunner)
    with _client(_cfg()) as c:
        task = _send(c).json()["result"]["task"]
        final = _final(c, task["id"])
    assert final["status"]["state"] == "TASK_STATE_COMPLETED"
    assert ANSWER in json.dumps(final)


def test_without_the_library_the_runtime_runs_with_a_null_journal(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime_journal, "LIBRARY", tmp_path / "missing.py")
    j = runtime_journal.open_journal("x")
    assert j.record("received", direction="in", peer=None) is None


def test_usage_comes_from_the_result_event_when_the_backend_reports_it():
    assert usage_of({"type": "result", "usage": {"input_tokens": 10, "output_tokens": 5,
                                                 "cache_read_input_tokens": 100}}) == {
        "kind": "usage", "input_tokens": 110, "output_tokens": 5, "tokens": 115}
    assert usage_of({"type": "result"}) is None
    assert usage_of({"type": "result", "usage": "garbage"}) is None



# ------------------------------------------------------------ review fixes (PR 719)

def test_r3_a_flood_of_unauthenticated_calls_writes_one_line(jdir):
    cfg = _cfg(trust="peer", auth=AuthConfig(mode="bearer", peers=(Peer(id="peer-b", token=TOKEN),)))
    with _client(cfg) as c:
        for _ in range(25):
            assert _send(c).status_code == 401
    assert len([e for e in _events(jdir) if e["event"] == "refused"]) == 1


def test_r3_the_gate_folds_a_minute_of_refusals_into_the_next_line():
    now = [0.0]
    gate = runtime_journal.RefusalGate(window_s=60, clock=lambda: now[0])
    assert gate.admit("1.2.3.4") == 1
    assert [gate.admit("1.2.3.4") for _ in range(4)] == [None] * 4
    assert gate.admit("5.6.7.8") == 1, "each source has its own window"
    now[0] = 61
    assert gate.admit("1.2.3.4") == 5, "the line after the window counts the four it held back"


def test_r3_record_never_writes_on_the_callers_thread(tmp_path):
    import threading

    class Slow:
        settings = None
        def __init__(self):
            self.threads = []
        def record(self, event, **kw):
            self.threads.append(threading.current_thread().name)
            time.sleep(0.3)

    inner = Slow()
    j = runtime_journal.AgentJournal(inner, "x")
    started = time.monotonic()
    j.record("received", task_id="k")
    assert time.monotonic() - started < 0.1
    j.flush(5)
    assert inner.threads and inner.threads[0] != threading.current_thread().name


def test_r6_a_request_subject_never_reaches_the_events_file(jdir):
    params = {"message": {"role": "ROLE_USER", "messageId": "m-r6", "parts": [{"text": "please"}],
                          "metadata": {ACTION: {"kind": "request", "subject": "invite me to x"}}},
              "configuration": {"returnImmediately": True}}
    with _client(_cfg()) as c:
        r = c.post(DEFAULT_RPC_URL, json={"jsonrpc": "2.0", "id": "1", "method": "SendMessage", "params": params},
                   headers={**V1, "A2A-Extensions": ACTION})
        _final(c, r.json()["result"]["task"]["id"])
    events = _events(jdir)
    assert any(e["event"] == "received" and e["kind"] == "request" for e in events)
    assert "invite me to x" not in json.dumps(events)


def _content(folder):
    return [json.loads(x) for f in sorted(folder.glob("content-*.jsonl")) for x in f.read_text().splitlines()]


def test_drill_at_level_content_question_and_answer_reach_the_content_file_only(jdir, monkeypatch):
    monkeypatch.setenv("A2A_JOURNAL_LEVEL", "content")
    with _client(_cfg()) as c:
        task = _send(c).json()["result"]["task"]
        _final(c, task["id"])
    texts = [(x["event"], x.get("state"), x["text"]) for x in _content(jdir)]
    assert ("received", None, QUESTION) in [(e, None, t) for e, _, t in texts]
    assert any(e == "state" and t == ANSWER for e, _, t in texts)
    assert ANSWER not in json.dumps(_events(jdir)) and QUESTION not in json.dumps(_events(jdir))


def test_drill_below_content_no_wording_anywhere(jdir, monkeypatch):
    monkeypatch.setenv("A2A_JOURNAL_LEVEL", "steps")
    with _client(_cfg()) as c:
        _final(c, _send(c).json()["result"]["task"]["id"])
    assert _content(jdir) == []
