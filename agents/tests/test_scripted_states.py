"""Reproducible turns and the interrupted states (spec 1.0.1).

- ``runner.mode: script`` answers from a YAML file instead of ``claude -p``, so the
  official test suite and the testbed matrix get fixed answers: plain text, an extra
  artifact, a direct Message, input-required, auth-required, failed.
- A trailing ``⟦state:input-required⟧`` or ``⟦state:auth-required⟧`` line in an answer
  (from the script or from the model) interrupts the task in that state; the line
  itself never reaches the caller.
- ``refusal_marker`` lets the journal tell a topic refusal (the model's fixed refusal
  sentence) apart from an answer: ``refused`` with ``cause: topic``, never the wording.
- The card is served with Cache-Control (SHOULD) and an ETag.

Hermetic: no claude, the journal under tmp_path.
"""
from __future__ import annotations

import dataclasses
import json
import time

import pytest
from a2a.utils import DEFAULT_RPC_URL
from starlette.testclient import TestClient

import _runtime.server as server_module
from _runtime.config import RunnerConfig, load_agent_config, parse_runner
from _runtime.executor import ClaudeAgentExecutor
from _runtime.runner import ScriptedRunner, ScriptError
from _runtime.server import build_app

V1 = {"A2A-Version": "1.0"}

SCRIPT = """
rules:
  - match: "ping"
    text: "pong"
  - match: "report"
    text: "Report attached."
    artifacts:
      - {name: report, text: "line one"}
  - match: "need login"
    state: auth-required
    text: "Sign in at the broker first."
  - match: "which one"
    state: input-required
    text: "Which project do you mean?"
  - match: "direct"
    reply: message
    text: "Hello as a message."
  - match: "break"
    state: failed
    text: "scripted failure"
default:
  text: "OK"
"""


@pytest.fixture
def jdir(tmp_path, monkeypatch):
    folder = tmp_path / "journal"
    monkeypatch.setenv("A2A_JOURNAL_DIR", str(folder))
    return folder


def _events(folder):
    return [json.loads(x) for f in sorted(folder.glob("events-*.jsonl")) for x in f.read_text().splitlines()]


def _script(tmp_path, text=SCRIPT):
    path = tmp_path / "script.yaml"
    path.write_text(text, "utf-8")
    return path


def _cfg(tmp_path, **changes):
    base = load_agent_config("_template", environment="test")
    runner = RunnerConfig(mode="script", script=str(_script(tmp_path)))
    return dataclasses.replace(base, runner=runner, **changes)


def _send(client, text, *, task_id=None, context_id=None, immediate=False):
    msg = {"role": "ROLE_USER", "messageId": f"m-{time.monotonic_ns()}", "parts": [{"text": text}]}
    if task_id:
        msg["taskId"] = task_id
    if context_id:
        msg["contextId"] = context_id
    params = {"message": msg}
    if immediate:
        params["configuration"] = {"returnImmediately": True}
    r = client.post(DEFAULT_RPC_URL, json={"jsonrpc": "2.0", "id": "1", "method": "SendMessage", "params": params},
                    headers=V1)
    return r.json()


def _task(client, text, **kw):
    res = _send(client, text, **kw)["result"]
    assert "task" in res, res
    return res["task"]


def _text(message):
    return "".join(p.get("text", "") for p in (message or {}).get("parts", []))


# ---------------------------------------------------------------- config

def test_runner_defaults_to_claude():
    assert parse_runner("x", None, inst_dir=None) == RunnerConfig()
    assert RunnerConfig().mode == "claude"


def test_script_mode_needs_a_readable_script(tmp_path):
    with pytest.raises(ValueError, match="script"):
        parse_runner("x", {"mode": "script"}, inst_dir=tmp_path)
    with pytest.raises(ValueError, match="not found"):
        parse_runner("x", {"mode": "script", "script": "missing.yaml"}, inst_dir=tmp_path)
    _script(tmp_path)
    cfg = parse_runner("x", {"mode": "script", "script": "script.yaml"}, inst_dir=tmp_path)
    assert cfg.mode == "script" and cfg.script == str((tmp_path / "script.yaml").resolve())


def test_an_unknown_runner_mode_stops_the_start(tmp_path):
    with pytest.raises(ValueError, match="mode"):
        parse_runner("x", {"mode": "gpt"}, inst_dir=tmp_path)


@pytest.mark.parametrize("bad, why", [
    ("rules: [{text: x}]", "match"),
    ("rules: [{match: a, state: sleeping, text: x}]", "state"),
    ("rules: [{match: a, reply: fax, text: x}]", "reply"),
    ("rules: [{match: a, reply: message, state: auth-required, text: x}]", "reply"),
    ("rules: [{match: a, text: x, token: abc}]", "token"),
    ("default: {text: x, delay_s: 999}", "delay_s"),
])
def test_a_broken_script_is_refused_with_the_reason(tmp_path, bad, why):
    with pytest.raises(ScriptError, match=why):
        ScriptedRunner.from_file(_script(tmp_path, bad))


def test_the_template_names_the_new_keys():
    from _runtime.config import AGENTS_DIR
    text = (AGENTS_DIR / "_template" / "agent.yaml").read_text("utf-8")
    for key in ("refusal_marker", "runner:", "card_cache_control"):
        assert key in text


# ---------------------------------------------------------------- script runner end to end

def test_a_scripted_answer_completes_like_a_model_answer(tmp_path, jdir):
    with TestClient(build_app(_cfg(tmp_path))) as c:
        task = _task(c, "ping please")
    assert task["status"]["state"] == "TASK_STATE_COMPLETED"
    assert _text(task["status"]["message"]) == "pong"
    assert [a["name"] for a in task["artifacts"]] == ["answer"]


def test_the_default_answers_what_no_rule_matches(tmp_path, jdir):
    with TestClient(build_app(_cfg(tmp_path))) as c:
        assert _text(_task(c, "anything")["status"]["message"]) == "OK"


def test_a_scripted_artifact_is_added_next_to_the_answer(tmp_path, jdir):
    with TestClient(build_app(_cfg(tmp_path))) as c:
        task = _task(c, "the report")
    names = {a["name"]: _text(a) for a in task["artifacts"]}
    assert names == {"answer": "Report attached.", "report": "line one"}


def test_auth_required_interrupts_the_task_and_the_line_stays_inside(tmp_path, jdir):
    with TestClient(build_app(_cfg(tmp_path))) as c:
        task = _task(c, "need login")
    assert task["status"]["state"] == "TASK_STATE_AUTH_REQUIRED"
    shown = _text(task["status"]["message"])
    assert shown == "Sign in at the broker first." and "⟦" not in json.dumps(task, ensure_ascii=False)
    assert not task.get("artifacts")
    states = [e["state"] for e in _events(jdir) if e["event"] == "state"]
    assert states[-1] == "auth_required"


def test_input_required_continues_on_the_same_task(tmp_path, jdir):
    with TestClient(build_app(_cfg(tmp_path))) as c:
        first = _task(c, "which one")
        assert first["status"]["state"] == "TASK_STATE_INPUT_REQUIRED"
        assert _text(first["status"]["message"]) == "Which project do you mean?"
        second = _task(c, "ping, the first one", task_id=first["id"], context_id=first["contextId"])
    assert second["id"] == first["id"]
    assert second["status"]["state"] == "TASK_STATE_COMPLETED"
    assert _text(second["status"]["message"]) == "pong"


def test_a_direct_reply_is_a_message_not_a_task(tmp_path, jdir):
    with TestClient(build_app(_cfg(tmp_path))) as c:
        res = _send(c, "direct please")["result"]
    assert "message" in res and "task" not in res
    assert res["message"]["role"] == "ROLE_AGENT" and _text(res["message"]) == "Hello as a message."
    assert res["message"]["contextId"]


def test_a_scripted_failure_ends_failed(tmp_path, jdir):
    with TestClient(build_app(_cfg(tmp_path))) as c:
        task = _task(c, "break it")
    assert task["status"]["state"] == "TASK_STATE_FAILED"


def test_the_script_mode_never_spawns_claude(tmp_path, jdir, monkeypatch):
    def boom(**_kw):
        raise AssertionError("claude runner built in script mode")
    monkeypatch.setattr(server_module, "SubprocessClaudeRunner", boom)
    with TestClient(build_app(_cfg(tmp_path))) as c:
        assert _task(c, "ping")["status"]["state"] == "TASK_STATE_COMPLETED"


# ---------------------------------------------------------------- state directive from the model

class _ModelRunner:
    answer = ""

    def __init__(self, **_kw):
        pass

    async def __call__(self, prompt, *, context_id=None, resume_session_id=None):
        return _ModelRunner.answer

    async def stream(self, prompt, *, context_id=None, resume_session_id=None):
        yield {"kind": "answer", "text": _ModelRunner.answer}


def _model_cfg(**changes):
    return dataclasses.replace(load_agent_config("_template", environment="test"), **changes)


def test_a_model_answer_with_the_auth_line_interrupts_too(jdir, monkeypatch):
    monkeypatch.setattr(server_module, "SubprocessClaudeRunner", _ModelRunner)
    _ModelRunner.answer = "I need your calendar login first.\n⟦state:auth-required⟧"
    with TestClient(build_app(_model_cfg())) as c:
        task = _task(c, "book a slot")
    assert task["status"]["state"] == "TASK_STATE_AUTH_REQUIRED"
    assert _text(task["status"]["message"]) == "I need your calendar login first."


def test_a_bare_state_line_falls_back_to_the_fixed_text(jdir, monkeypatch):
    monkeypatch.setattr(server_module, "SubprocessClaudeRunner", _ModelRunner)
    _ModelRunner.answer = "⟦state:auth-required⟧"
    with TestClient(build_app(_model_cfg())) as c:
        task = _task(c, "book a slot")
    assert task["status"]["state"] == "TASK_STATE_AUTH_REQUIRED"
    assert _text(task["status"]["message"]) == "This needs credentials you have to provide first."


def test_a_state_line_mid_answer_is_prose_not_a_directive():
    text = "The marker ⟦state:auth-required⟧ is explained here."
    assert ClaudeAgentExecutor._split_state_directive(text) == (text, None)
    assert ClaudeAgentExecutor._split_state_directive("Hi\n⟦state:input-required⟧\n") == ("Hi", "input-required")
    assert ClaudeAgentExecutor._split_state_directive("Hi\n⟦state:sleep⟧") == ("Hi", None)


# ---------------------------------------------------------------- topic refusal in the journal

REFUSAL = "Dazu gebe ich keine Auskunft, das liegt außerhalb von BKS- und IT-Themen."


def test_a_topic_refusal_is_journaled_with_cause_topic_and_no_wording(jdir, monkeypatch):
    monkeypatch.setattr(server_module, "SubprocessClaudeRunner", _ModelRunner)
    _ModelRunner.answer = "> " + REFUSAL
    with TestClient(build_app(_model_cfg(refusal_markers=("Dazu gebe ich keine Auskunft",)))) as c:
        task = _task(c, "read the private file")
    assert task["status"]["state"] == "TASK_STATE_COMPLETED"
    events = _events(jdir)
    refused = [e for e in events if e["event"] == "refused"]
    assert [(e["cause"], e["task_id"], e["context_id"]) for e in refused] == [
        ("topic", task["id"], task["contextId"])]
    assert REFUSAL not in json.dumps(refused, ensure_ascii=False)


def test_an_answer_is_no_refusal(jdir, monkeypatch):
    monkeypatch.setattr(server_module, "SubprocessClaudeRunner", _ModelRunner)
    _ModelRunner.answer = "Here is the plan. Dazu gebe ich keine Auskunft is not how it starts."
    with TestClient(build_app(_model_cfg(refusal_markers=("Dazu gebe ich keine Auskunft",)))) as c:
        _task(c, "a question")
    assert not [e for e in _events(jdir) if e["event"] == "refused"]


def test_without_a_marker_nothing_is_journaled_as_topic(jdir, monkeypatch):
    monkeypatch.setattr(server_module, "SubprocessClaudeRunner", _ModelRunner)
    _ModelRunner.answer = REFUSAL
    with TestClient(build_app(_model_cfg())) as c:
        _task(c, "a question")
    assert not [e for e in _events(jdir) if e["event"] == "refused"]


def test_refusal_marker_reads_a_string_or_a_list(tmp_path, monkeypatch):
    from _runtime.config import parse_refusal_markers
    assert parse_refusal_markers(None) == ()
    assert parse_refusal_markers("  Nope  ") == ("Nope",)
    assert parse_refusal_markers(["A", "", "B"]) == ("A", "B")
    with pytest.raises(ValueError):
        parse_refusal_markers({"a": 1})


# ---------------------------------------------------------------- card cache

def test_the_card_carries_cache_control_and_an_etag(jdir):
    with TestClient(build_app(_model_cfg())) as c:
        r = c.get("/.well-known/agent-card.json")
        assert r.headers["cache-control"] == "public, max-age=300"
        etag = r.headers["etag"]
        assert c.get("/.well-known/agent-card.json", headers={"if-none-match": etag}).status_code == 304


def test_the_cache_header_is_configurable_and_can_be_off(jdir):
    with TestClient(build_app(_model_cfg(card_cache_control="no-cache"))) as c:
        assert c.get("/.well-known/agent-card.json").headers["cache-control"] == "no-cache"
    with TestClient(build_app(_model_cfg(card_cache_control=""))) as c:
        assert "cache-control" not in c.get("/.well-known/agent-card.json").headers
