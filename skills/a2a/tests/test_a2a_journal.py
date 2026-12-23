"""Hermetic tests for the A2A journal (skills/a2a/scripts/a2a_journal.py) and the
journal writes of a2a.py: no network, no keychain, every file under tmp_path.

Run: bash skills/a2a/run-tests.sh
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))

import a2a  # noqa: E402
import a2a_journal as aj  # noqa: E402

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def at(minutes: float = 0, base: datetime = NOW) -> datetime:
    return base + timedelta(minutes=minutes)


def journal(tmp_path, level="states", peers=None, keep_days=None, **extra):
    cfg = {"level": level, "dir": str(tmp_path / "j"), **extra}
    if peers:
        cfg["peers"] = peers
    if keep_days:
        cfg["keep_days"] = keep_days
    return aj.Journal(aj.settings_from({"a2a": {"journal": cfg}}, root=tmp_path))


def lines(tmp_path, pattern="events-*.jsonl"):
    out = []
    for f in sorted((tmp_path / "j").glob(pattern)):
        out += [json.loads(x) for x in f.read_text("utf-8").splitlines() if x.strip()]
    return out


# ------------------------------------------------------------------ settings

def test_defaults_are_states_and_none_inside_the_local_state(tmp_path):
    s = aj.settings_from({}, root=tmp_path)
    assert s.level == "states" and s.share == "none"
    assert s.dir == tmp_path / ".bridge" / "a2a-journal"


def test_per_peer_overrides_win_for_that_peer_only(tmp_path):
    s = aj.settings_from({"a2a": {"journal": {
        "level": "states", "share": "states",
        "peers": {"peer-b": {"level": "content", "share": "steps"}}}}}, root=tmp_path)
    assert s.level_for("peer-b") == "content" and s.share_for("peer-b") == "steps"
    assert s.level_for("peer-c") == "states" and s.share_for("peer-c") == "states"


def test_an_unknown_level_or_share_falls_back_and_says_so(tmp_path):
    s = aj.settings_from({"a2a": {"journal": {"level": "everything", "share": "content"}}}, root=tmp_path)
    assert s.level == "states" and s.share == "none"
    assert any("level" in w for w in s.warnings) and any("share" in w for w in s.warnings)


def test_the_environment_can_move_the_journal_and_change_its_level(tmp_path):
    s = aj.settings_from({}, root=tmp_path, environ={"A2A_JOURNAL_DIR": str(tmp_path / "x"),
                                                     "A2A_JOURNAL_LEVEL": "steps"})
    assert s.dir == tmp_path / "x" and s.level == "steps"


def test_session_comes_from_the_first_configured_env_name_that_is_set(tmp_path):
    s = aj.settings_from({"a2a": {"journal": {"session_env": ["MY_TOOL_SESSION", "OTHER"]}}}, root=tmp_path)
    assert s.session({"OTHER": "o-1", "MY_TOOL_SESSION": "m-1"}) == "m-1"
    assert s.session({}) is None
    # the defaults name more than one client, none of them required
    assert len(aj.settings_from({}, root=tmp_path).session_env) > 1


def test_settings_load_from_the_bridge_config(tmp_path):
    (tmp_path / "bridge-config.yaml").write_text(yaml.safe_dump(
        {"a2a": {"journal": {"level": "steps", "keep_days": {"states": 10}}}}))
    s = aj.load_settings(tmp_path, environ={})
    assert s.level == "steps" and s.keep_days["states"] == 10 and s.keep_days["steps"] == aj.DEFAULT_KEEP_DAYS["steps"]


# -------------------------------------------------------------------- writes

def test_one_event_per_line_with_ids_and_the_recorded_level(tmp_path):
    j = journal(tmp_path)
    j.record("prepared", direction="out", peer="peer-b", message_id="m-1", context_id="c-1",
             trace_id="t" * 32, session="s-1", reason="issue#1", now=at())
    j.record("accepted", direction="out", peer="peer-b", message_id="m-1", task_id="k-1",
             state="submitted", now=at(1))
    got = lines(tmp_path)
    assert [e["event"] for e in got] == ["prepared", "accepted"]
    first = got[0]
    assert first["v"] == 1 and first["level"] == "states" and first["direction"] == "out"
    assert first["ts"].startswith("2026-11-30T12:00:00")
    assert first["message_id"] == "m-1" and first["trace_id"] == "t" * 32
    # local-only fields sit under `local`, so nothing that reads the wire ids picks them up by accident
    assert first["local"] == {"session": "s-1", "reason": "issue#1"}
    assert (tmp_path / "j" / "events-2026-11.jsonl").exists()


def test_a_step_event_is_not_written_at_level_states(tmp_path):
    j = journal(tmp_path, level="states")
    assert j.record("turn_finished", direction="in", peer="peer-c", task_id="k", duration_ms=5, now=at()) is None
    assert j.record("received", direction="in", peer="peer-c", task_id="k", now=at()) is not None
    assert [e["event"] for e in lines(tmp_path)] == ["received"]


def test_level_off_writes_nothing_and_a_peer_override_can_switch_it_on(tmp_path):
    j = journal(tmp_path, level="off", peers={"peer-b": {"level": "steps"}})
    j.record("received", direction="in", peer="peer-c", task_id="k1", now=at())
    j.record("turn_started", direction="in", peer="peer-b", task_id="k2", now=at())
    got = lines(tmp_path)
    assert [(e["peer"], e["event"], e["level"]) for e in got] == [("peer-b", "turn_started", "steps")]


def test_content_goes_to_its_own_file_and_only_at_level_content(tmp_path):
    j = journal(tmp_path, level="steps")
    j.record("prepared", direction="out", peer="p", message_id="m-1", content="secret wording", now=at())
    assert "secret wording" not in json.dumps(lines(tmp_path))
    assert not list((tmp_path / "j").glob("content-*.jsonl"))
    j2 = journal(tmp_path, level="content")
    j2.record("prepared", direction="out", peer="p", message_id="m-2", content="the question", now=at())
    assert "the question" not in json.dumps(lines(tmp_path))
    content = lines(tmp_path, "content-*.jsonl")
    assert content == [{"v": 1, "ts": content[0]["ts"], "direction": "out", "peer": "p",
                        "message_id": "m-2", "task_id": None, "event": "prepared", "text": "the question",
                        "length": 12}]


def test_a_journal_failure_never_raises_into_the_caller(tmp_path, capsys):
    blocker = tmp_path / "j"
    blocker.write_text("a file where the folder should be")
    j = journal(tmp_path)
    assert j.record("prepared", direction="out", peer="p", message_id="m", now=at()) is None
    assert j.record("prepared", direction="out", peer="p", message_id="m2", now=at()) is None
    # said once, on stderr, not once per event
    assert capsys.readouterr().err.count("a2a journal") == 1


def test_an_unknown_event_name_is_refused_quietly(tmp_path):
    j = journal(tmp_path)
    assert j.record("teleported", direction="out", peer="p", now=at()) is None
    assert lines(tmp_path) == []


def test_traceparent_is_w3c_and_carries_the_trace_id():
    header, trace_id = aj.new_traceparent()
    version, tid, span, flags = header.split("-")
    assert version == "00" and tid == trace_id and len(tid) == 32 and len(span) == 16 and flags == "01"
    assert aj.trace_id_of(header) == trace_id
    assert aj.trace_id_of("garbage") is None and aj.trace_id_of(None) is None
    assert aj.trace_id_of("00-" + "0" * 32 + "-" + "1" * 16 + "-01") is None   # all-zero id is invalid


# -------------------------------------------------------------------- prune

def test_prune_drops_lines_past_their_level_keep_days(tmp_path):
    j = journal(tmp_path, level="steps", keep_days={"states": 30, "steps": 5})
    for task, event, days in (("old", "received", 40), ("new", "received", 10),
                              ("new", "turn_finished", 10), ("new", "turn_finished", 1)):
        j.record(event, direction="in", peer="p", task_id=task, duration_ms=1, now=at(-60 * 24 * days), prune=False)
    removed = j.prune(now=at())
    assert removed == 2
    kept = [(e["event"], e["task_id"]) for e in lines(tmp_path)]
    assert kept == [("received", "new"), ("turn_finished", "new")]


def test_prune_runs_on_write_at_most_once_a_day(tmp_path):
    j = journal(tmp_path, keep_days={"states": 1})
    j.record("received", direction="in", peer="p", task_id="old", now=at(-60 * 24 * 3), prune=False)
    j.record("received", direction="in", peer="p", task_id="new", now=at())
    assert [e["task_id"] for e in lines(tmp_path)] == ["new"]
    assert (tmp_path / "j" / ".pruned").read_text().strip() == "2026-11-30"


# ------------------------------------------------------------------- query

def outbound_story(j):
    """Three outbound exchanges and two inbound ones, the shapes the Overview has to tell apart."""
    tp = "a" * 32
    j.record("prepared", direction="out", peer="peer-b", message_id="m-1", context_id="c-1",
             trace_id=tp, kind="question", reason="issue#7", now=at(0))
    j.record("accepted", direction="out", peer="peer-b", message_id="m-1", task_id="k-1", state="submitted", now=at(1))
    j.record("state", direction="out", peer="peer-b", task_id="k-1", state="working", now=at(2))
    # a send that broke on the way: only the event written before sending knows it (F-06)
    j.record("prepared", direction="out", peer="peer-c", message_id="m-2", kind="question", now=at(5))
    j.record("send_failed", direction="out", peer="peer-c", message_id="m-2", error="ssl_eof", now=at(5.1))
    j.record("prepared", direction="out", peer="peer-c", message_id="m-3", kind="request", subject="invite", now=at(6))
    j.record("accepted", direction="out", peer="peer-c", message_id="m-3", task_id="k-3", state="input_required", now=at(7))
    # inbound: one answered, one held for my approval
    j.record("received", direction="in", peer="peer-c", task_id="k-4", context_id="c-4", kind="question", now=at(10))
    j.record("state", direction="in", peer="peer-c", task_id="k-4", state="completed", now=at(11))
    j.record("received", direction="in", peer="peer-b", task_id="k-5", kind="question", now=at(12))
    j.record("approval_requested", direction="in", peer="peer-b", task_id="k-5", now=at(13))


def test_overview_has_one_row_per_exchange_and_derives_waiting_on(tmp_path):
    j = journal(tmp_path)
    outbound_story(j)
    view = aj.overview(aj.read_events(j.settings.dir, since=at(-60)), now=at(20), settings=j.settings)
    rows = {r["id"]: r for r in view["rows"]}
    assert set(rows) == {"k-1", "m-2", "k-3", "k-4", "k-5"}
    assert rows["k-1"]["direction"] == "out" and rows["k-1"]["state"] == "working"
    assert rows["k-1"]["waiting_on"] == "machine" and rows["k-1"]["message_id"] == "m-1"
    assert rows["k-1"]["reason"] == "issue#7" and rows["k-1"]["trace_id"] == "a" * 32
    assert rows["m-2"]["state"] == "send_failed" and rows["m-2"]["waiting_on"] == "me"
    assert rows["m-2"]["task_id"] is None and rows["m-2"]["error"] == "ssl_eof"
    # the subject is wording: the events file never carries it, so the row has none
    assert rows["k-3"]["waiting_on"] == "me" and rows["k-3"]["subject"] is None
    assert rows["k-4"]["waiting_on"] == "none" and rows["k-4"]["state"] == "completed"
    assert rows["k-5"]["waiting_on"] == "me" and rows["k-5"]["state"] == "awaiting_approval"
    assert rows["k-1"]["opened"] < rows["k-1"]["last_change"]
    assert all(r["recorded_level"] == "states" for r in rows.values())


def test_overview_tabs_are_named_on_each_row_and_counted(tmp_path):
    j = journal(tmp_path)
    outbound_story(j)
    view = aj.overview(aj.read_events(j.settings.dir), now=at(20), settings=j.settings)
    rows = {r["id"]: r for r in view["rows"]}
    assert set(rows["k-1"]["tabs"]) == {"outbound", "open"}
    assert set(rows["k-4"]["tabs"]) == {"inbound"}
    # open is everything that still waits on someone, a failed send included (it waits on me)
    assert view["counts"] == {"inbound": 2, "outbound": 3, "open": 4, "info_only": 0}
    # newest first, the way the Overview reads
    assert [r["id"] for r in view["rows"]][0] == "k-5"


def test_a_send_with_no_outcome_is_unknown_not_missing(tmp_path):
    j = journal(tmp_path)
    j.record("prepared", direction="out", peer="peer-b", message_id="m-9", now=at())
    row = aj.overview(aj.read_events(j.settings.dir), now=at(30), settings=j.settings)["rows"][0]
    assert row["state"] == "unknown" and row["waiting_on"] == "me"


def test_filters_by_peer_and_hours(tmp_path):
    j = journal(tmp_path)
    outbound_story(j)
    j.record("received", direction="in", peer="peer-b", task_id="k-old", now=at(-60 * 50))
    events = aj.read_events(j.settings.dir)
    only_b = aj.overview(events, now=at(20), peer="peer-b", settings=j.settings)
    assert {r["id"] for r in only_b["rows"]} == {"k-1", "k-5", "k-old"}
    last_48 = aj.overview(events, now=at(20), hours=48, settings=j.settings)
    assert "k-old" not in {r["id"] for r in last_48["rows"]}


def test_exchange_chain_says_not_recorded_below_the_recorded_level(tmp_path):
    j = journal(tmp_path, level="states")
    j.record("received", direction="in", peer="peer-c", task_id="k-1", now=at())
    j.record("state", direction="in", peer="peer-c", task_id="k-1", state="completed", now=at(1))
    ex = aj.exchange(aj.read_events(j.settings.dir), "k-1", now=at(2), settings=j.settings)
    assert [s["event"] for s in ex["chain"] if s.get("recorded", True)] == ["received", "state"]
    gap = [s for s in ex["chain"] if s.get("recorded") is False]
    assert gap and gap[0]["what"] == "steps" and "states" in gap[0]["why"]
    assert ex["steps"] == "not_recorded"


def test_exchange_chain_at_level_steps_has_durations_and_tokens(tmp_path):
    j = journal(tmp_path, level="steps")
    j.record("received", direction="in", peer="peer-c", task_id="k-1", now=at())
    j.record("turn_started", direction="in", peer="peer-c", task_id="k-1", turn=1, now=at(0.1))
    j.record("turn_finished", direction="in", peer="peer-c", task_id="k-1", turn=1, outcome="ok",
             duration_ms=38200, model="sonnet", tokens=4100, now=at(0.8))
    j.record("state", direction="in", peer="peer-c", task_id="k-1", state="completed", now=at(1))
    ex = aj.exchange(aj.read_events(j.settings.dir), "k-1", now=at(2), settings=j.settings)
    step = [s for s in ex["chain"] if s["event"] == "turn_finished"][0]
    assert step["duration_ms"] == 38200 and step["tokens"] == 4100 and step["model"] == "sonnet"
    assert ex["steps"] == "recorded" and ex["tokens"] == 4100
    assert not [s for s in ex["chain"] if s.get("recorded") is False and s["what"] == "steps"]


def test_exchange_is_found_by_message_id_too_and_outbound_names_the_peer_side_gap(tmp_path):
    j = journal(tmp_path, level="steps")
    j.record("prepared", direction="out", peer="peer-b", message_id="m-1", now=at())
    j.record("accepted", direction="out", peer="peer-b", message_id="m-1", task_id="k-1", state="working", now=at(1))
    ex = aj.exchange(aj.read_events(j.settings.dir), "m-1", now=at(2), settings=j.settings)
    assert ex["row"]["id"] == "k-1"
    assert any(s.get("recorded") is False and s["what"] == "peer_steps" for s in ex["chain"])
    assert aj.exchange(aj.read_events(j.settings.dir), "nope", now=at(2), settings=j.settings) is None


def test_health_per_peer_and_day(tmp_path):
    j = journal(tmp_path)
    outbound_story(j)
    h = aj.health(aj.read_events(j.settings.dir), now=at(20), settings=j.settings)
    by = {(r["peer"], r["day"]): r for r in h["rows"]}
    c = by[("peer-c", "2026-11-30")]
    assert c["out"] == 2 and c["in"] == 1 and c["errors"] == 1 and c["completed"] == 1
    b = by[("peer-b", "2026-11-30")]
    assert b["out"] == 1 and b["in"] == 1 and b["median_accept_ms"] == 60000
    assert b["recorded_levels"] == ["states"] and b["level_now"] == "states"


def test_health_lists_a_configured_peer_at_level_off_as_not_recorded(tmp_path):
    j = journal(tmp_path, level="states", peers={"peer-z": {"level": "off"}})
    h = aj.health([], now=at(), settings=j.settings)
    assert {"peer": "peer-z", "level_now": "off"}.items() <= h["peers"]["peer-z"].items()


def test_the_cli_prints_json_for_list_show_and_health(tmp_path, capsys):
    j = journal(tmp_path)
    outbound_story(j)
    base = ["--dir", str(tmp_path / "j")]
    assert aj.main(["list", "--json", "--hours", "100000", *base]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert {"rows", "counts", "generated", "hours"} <= set(listed)
    assert aj.main(["show", "k-1", "--json", *base]) == 0
    assert json.loads(capsys.readouterr().out)["row"]["id"] == "k-1"
    assert aj.main(["show", "nope", "--json", *base]) == 1
    capsys.readouterr()
    assert aj.main(["health", "--json", "--hours", "100000", "--peer", "peer-c", *base]) == 0
    assert {r["peer"] for r in json.loads(capsys.readouterr().out)["rows"]} == {"peer-c"}


def test_the_cli_reads_the_journal_of_the_bridge_it_runs_in(tmp_path, capsys, monkeypatch):
    (tmp_path / "AGENTS.md").write_text("x")
    (tmp_path / "skills").mkdir()
    jj = aj.Journal(aj.load_settings(tmp_path, environ={}))
    jj.record("received", direction="in", peer="p", task_id="k", now=datetime.now(timezone.utc))
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("A2A_JOURNAL_DIR", raising=False)
    assert aj.main(["list", "--json"]) == 0
    assert [r["id"] for r in json.loads(capsys.readouterr().out)["rows"]] == ["k"]


# ------------------------------------------------------ write before send (a2a.py)

def v1_card():
    return {"name": "peer", "supportedInterfaces": [
        {"url": "https://peer.example/", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}],
        "skills": [{"id": "peer_qa"}, {"id": "owner_request"}],
        "capabilities": {"extensions": [{"uri": "https://a2a.bks-lab.com/ext/bridge/action-request/v1"}]}}


def v1_task(state="TASK_STATE_COMPLETED", task_id="k-1"):
    return {"jsonrpc": "2.0", "id": "x", "result": {"task": {
        "id": task_id, "contextId": "c-1", "status": {"state": state},
        "artifacts": [{"parts": [{"text": "answer"}]}]}}}


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    (tmp_path / "AGENTS.md").write_text("x")
    (tmp_path / "skills").mkdir()
    peers = tmp_path / "infra" / "a2a-peers"
    peers.mkdir(parents=True)
    (peers / "open.yaml").write_text(yaml.safe_dump({
        "name": "open", "scope": "user", "card_url": "https://open.example/.well-known/agent-card.json"}))
    monkeypatch.setattr(a2a, "repo_root", lambda start=None: tmp_path)
    monkeypatch.setattr(a2a, "fetch_card", lambda url: v1_card())
    monkeypatch.delenv("A2A_JOURNAL_DIR", raising=False)
    monkeypatch.delenv("A2A_JOURNAL_LEVEL", raising=False)
    monkeypatch.setenv("A2A_SESSION_ID", "sess-demo")
    return tmp_path


def bridge_events(root):
    folder = root / ".bridge" / "a2a-journal"
    return [json.loads(x) for f in sorted(folder.glob("events-*.jsonl")) for x in f.read_text().splitlines()]


class Wire:
    """Stands in for http_json; records the headers and checks the journal before every call."""

    def __init__(self, root, answers):
        self.root, self.answers, self.calls = root, list(answers), []

    def __call__(self, url, *, body=None, headers=None, timeout=30):
        self.calls.append({"body": body, "headers": headers or {}, "journal": bridge_events(self.root)})
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def test_ask_writes_prepared_before_the_request_leaves(bridge, monkeypatch, capsys):
    wire = Wire(bridge, [(200, v1_task())])
    monkeypatch.setattr(a2a, "http_json", wire)
    assert a2a.main(["ask", "open", "a question", "--reason", "issue#7"]) == 0
    before = wire.calls[0]["journal"]
    sent_id = wire.calls[0]["body"]["params"]["message"]["messageId"]
    assert [e["event"] for e in before] == ["prepared"]
    assert before[0]["message_id"] == sent_id and before[0]["task_id"] is None
    assert before[0]["local"] == {"session": "sess-demo", "reason": "issue#7"}
    events = bridge_events(bridge)
    assert [e["event"] for e in events] == ["prepared", "accepted"]
    assert events[1]["task_id"] == "k-1" and events[1]["state"] == "completed"
    # no wording in the journal at the default level
    assert "a question" not in json.dumps(events) and "answer" not in json.dumps([e.get("state") for e in events])


def test_ask_sends_a_traceparent_and_journals_its_trace_id(bridge, monkeypatch):
    wire = Wire(bridge, [(200, v1_task())])
    monkeypatch.setattr(a2a, "http_json", wire)
    a2a.main(["ask", "open", "q"])
    header = wire.calls[0]["headers"]["traceparent"]
    assert aj.trace_id_of(header) == bridge_events(bridge)[0]["trace_id"]


def test_a_send_that_breaks_on_the_way_is_journaled_with_its_message_id(bridge, monkeypatch, capsys):
    import ssl
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [ssl.SSLEOFError(8, "EOF occurred in violation of protocol")]))
    with pytest.raises(ssl.SSLError):
        a2a.main(["ask", "open", "q"])
    events = bridge_events(bridge)
    assert [e["event"] for e in events] == ["prepared", "send_failed"]
    assert events[1]["error"] == "ssl_eof" and events[1]["message_id"] == events[0]["message_id"]


@pytest.mark.parametrize("answer,error", [
    ((401, {"error": "x"}), "refused"),
    ((502, None), "http_502"),
    ((200, {"jsonrpc": "2.0", "id": "x", "error": {"code": -32001, "message": "nope"}}), "rpc_-32001"),
])
def test_a_refused_or_broken_answer_is_send_failed_with_a_class(bridge, monkeypatch, capsys, answer, error):
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [answer]))
    assert a2a.main(["ask", "open", "q"]) == 2
    events = bridge_events(bridge)
    assert [e["event"] for e in events] == ["prepared", "send_failed"] and events[1]["error"] == error


def test_polling_journals_each_state_change_once(bridge, monkeypatch):
    monkeypatch.setattr(a2a.time, "sleep", lambda s: None)
    working = v1_task(state="TASK_STATE_WORKING")
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [(200, working), (200, working), (200, v1_task())]))
    assert a2a.main(["ask", "open", "q", "--wait", "60"]) == 0
    assert [(e["event"], e.get("state")) for e in bridge_events(bridge)] == [
        ("prepared", None), ("accepted", "working"), ("state", "completed")]


def test_get_journals_a_state_it_has_not_seen_before(bridge, monkeypatch, capsys):
    j = aj.Journal(aj.load_settings(bridge, environ={}))
    j.record("accepted", direction="out", peer="open", message_id="m-1", task_id="k-1", state="working")
    wire = Wire(bridge, [(200, v1_task(state="TASK_STATE_WORKING")), (200, v1_task())])
    monkeypatch.setattr(a2a, "http_json", wire)
    a2a.main(["get", "open", "k-1"])
    a2a.main(["get", "open", "k-1"])
    assert [(e["event"], e.get("state")) for e in bridge_events(bridge)] == [
        ("accepted", "working"), ("state", "completed")]


def test_request_journals_its_kind_and_subject(bridge, monkeypatch, capsys):
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [(200, v1_task(state="TASK_STATE_WORKING"))]))
    a2a.main(["request", "open", "please invite me", "--subject", "invite"])
    first = bridge_events(bridge)[0]
    # the subject is wording: it reaches only the content file (docs/a2a-journal.md)
    assert first["kind"] == "request" and "subject" not in first


def test_level_off_writes_nothing_and_the_ask_still_works(bridge, monkeypatch, capsys):
    (bridge / "bridge-config.yaml").write_text(yaml.safe_dump({"a2a": {"journal": {"level": "off"}}}))
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [(200, v1_task())]))
    assert a2a.main(["ask", "open", "q"]) == 0
    assert bridge_events(bridge) == []


def test_a_broken_journal_never_breaks_the_send(bridge, monkeypatch, capsys):
    (bridge / ".bridge").mkdir()
    (bridge / ".bridge" / "a2a-journal").write_text("not a folder")
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [(200, v1_task())]))
    assert a2a.main(["ask", "open", "q"]) == 0
    assert "answer" in capsys.readouterr().out


def test_ask_without_a_journal_still_works_for_library_callers(monkeypatch):
    monkeypatch.setattr(a2a, "http_json", lambda url, **kw: (200, v1_task()))
    assert a2a.ask(v1_card(), "q", token=None)["id"] == "k-1"


@pytest.mark.parametrize("exc,name", [
    (__import__("socket").gaierror(8, "nodename nor servname"), "dns"),
    (TimeoutError("timed out"), "timeout"),
    (ConnectionRefusedError(61, "refused"), "connection_refused"),
    (__import__("urllib.error").error.URLError(ConnectionResetError(54, "reset")), "connection_reset"),
])
def test_error_classes_name_the_failure(exc, name):
    assert a2a.error_class(exc) == name


# ------------------------------------------------------------ review fixes (PR 719)

def test_r1_an_append_waits_for_a_running_prune_and_is_not_lost(tmp_path, monkeypatch):
    import threading
    j = journal(tmp_path, keep_days={"states": 1})
    j.record("received", direction="in", peer="p", task_id="old", now=at(-60 * 24 * 3), prune=False)
    j.record("received", direction="in", peer="p", task_id="keep", now=at(), prune=False)
    inside, release = threading.Event(), threading.Event()
    real = aj.Journal._rewrite

    def slow(self, path, kept):
        inside.set()
        release.wait(5)
        return real(self, path, kept)

    monkeypatch.setattr(aj.Journal, "_rewrite", slow)
    pruner = threading.Thread(target=lambda: j.prune(now=at()))
    pruner.start()
    assert inside.wait(5)
    writer = threading.Thread(target=lambda: j.record("received", direction="in", peer="p", task_id="late",
                                                       now=at(), prune=False))
    writer.start()
    writer.join(0.3)
    assert writer.is_alive(), "the append must wait for the prune's lock"
    release.set()
    pruner.join(5)
    writer.join(5)
    assert sorted(e["task_id"] for e in lines(tmp_path)) == ["keep", "late"]
    assert not list((tmp_path / "j").glob("*.tmp*")), "no temporary file is left behind"


def test_r1_a_month_past_its_keep_days_goes_whole(tmp_path):
    j = journal(tmp_path, keep_days={"states": 10, "steps": 10, "content": 10})
    folder = tmp_path / "j"
    folder.mkdir()
    (folder / "events-2026-01.jsonl").write_text("not json at all\n")
    assert j.prune(now=at()) >= 1
    assert not (folder / "events-2026-01.jsonl").exists()


def test_r2_one_line_is_one_write_and_long_values_are_capped(tmp_path, monkeypatch):
    calls = []
    real = aj.os.write
    monkeypatch.setattr(aj.os, "write", lambda fd, data: calls.append(len(data)) or real(fd, data))
    j = journal(tmp_path, level="content")
    j.record("send_failed", direction="out", peer="p", message_id="m", error="x" * 5000,
             content="y" * (aj.CONTENT_MAX * 3), now=at(), prune=False)
    assert len(calls) == 2, "one os.write per line: the event and its content"
    e = lines(tmp_path)[0]
    assert len(e["error"]) <= aj.FIELD_MAX
    c = lines(tmp_path, "content-*.jsonl")[0]
    assert len(c["text"]) <= aj.CONTENT_MAX and c["truncated"] is True


def test_r4_a_refusal_without_ids_is_a_row_and_counts_in_health(tmp_path):
    j = journal(tmp_path)
    j.record("refused", direction="in", peer=None, cause="auth", ref="refused-1", count=3, now=at())
    j.record("refused", direction="in", peer=None, cause="auth", trace_id="b" * 32, now=at(1))
    events = aj.read_events(j.settings.dir)
    rows = aj.overview(events, now=at(2), settings=j.settings)["rows"]
    assert {r["state"] for r in rows} == {"refused"} and len(rows) == 2
    assert {r["id"] for r in rows} == {"refused-1", "trace:" + "b" * 32}
    h = aj.health(events, now=at(2), settings=j.settings)["rows"]
    assert sum(r["refused"] for r in h) == 4, "a folded line counts every refusal it stands for"


def test_r6_the_subject_never_reaches_the_events_file(tmp_path):
    j = journal(tmp_path, level="states")
    j.record("prepared", direction="out", peer="p", message_id="m-1", kind="request", subject="invite me", now=at())
    assert "invite me" not in json.dumps(lines(tmp_path))
    j2 = journal(tmp_path, level="content")
    j2.record("prepared", direction="out", peer="p", message_id="m-2", kind="request", subject="invite me",
              content="text", now=at())
    assert "invite me" not in json.dumps(lines(tmp_path))
    assert lines(tmp_path, "content-*.jsonl")[0]["subject"] == "invite me"


def test_r7_an_exchange_older_than_the_window_comes_back_whole(tmp_path):
    j = journal(tmp_path)
    j.record("prepared", direction="out", peer="peer-b", message_id="m-1", kind="request", now=at(-60 * 60))
    j.record("accepted", direction="out", peer="peer-b", message_id="m-1", task_id="k-1", state="working",
             now=at(-60 * 59))
    j.record("state", direction="out", peer="peer-b", task_id="k-1", state="completed", now=at(-30))
    events = aj.read_events(j.settings.dir, since=at(-60 * 48))
    row = aj.overview(events, now=at(), hours=48, settings=j.settings)["rows"][0]
    assert row["kind"] == "request" and row["opened"].startswith("2026-11-28T00:00")
    assert row["message_id"] == "m-1" and row["events"] == 3


def test_r9_show_tells_both_directions_apart_when_they_share_a_task_id(tmp_path, capsys):
    j = journal(tmp_path)
    j.record("accepted", direction="out", peer="p", message_id="m-1", task_id="k-same", state="working", now=at())
    j.record("received", direction="in", peer="p", task_id="k-same", now=at(1))
    events = aj.read_events(j.settings.dir)
    first = aj.exchange(events, "k-same", now=at(2), settings=j.settings)
    assert [(a["direction"], a["id"]) for a in first["also"]] in ([("in", "k-same")], [("out", "k-same")])
    inbound = aj.exchange(events, "k-same", direction="in", now=at(2), settings=j.settings)
    assert inbound["row"]["direction"] == "in"
    assert aj.main(["show", "k-same", "--direction", "out", "--json", "--dir", str(tmp_path / "j")]) == 0
    assert json.loads(capsys.readouterr().out)["row"]["direction"] == "out"


def test_r10_prune_leaves_other_files_alone(tmp_path):
    j = journal(tmp_path, keep_days={"states": 1})
    folder = tmp_path / "j"
    folder.mkdir()
    other = folder / "notes-2026-01.jsonl"
    other.write_text(json.dumps({"ts": "2020-01-01T00:00:00Z", "event": "received"}) + "\n")
    j.prune(now=at())
    assert other.exists()


@pytest.mark.parametrize("block", [{"peers": ["peer-b"]}, {"peers": "x"}, {"keep_days": "a lot"},
                                   "not a mapping", {"session_env": "ONE"}])
def test_r11_a_bad_config_degrades_to_defaults_with_a_warning(tmp_path, block):
    s = aj.settings_from({"a2a": {"journal": block}}, root=tmp_path)
    assert s.level == "states" and s.peers == {}
    (tmp_path / "bridge-config.yaml").write_text(yaml.safe_dump({"a2a": {"journal": block}}))
    loaded = aj.load_settings(tmp_path, environ={})
    assert loaded.level == "states"
    (tmp_path / "bridge-config.yaml").write_text(yaml.safe_dump({"a2a": "broken"}))
    assert aj.load_settings(tmp_path, environ={}).level == "states"


def test_r11_settings_from_never_raises_into_load_settings(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("bad")
    monkeypatch.setattr(aj, "_build_settings", boom)
    (tmp_path / "bridge-config.yaml").write_text("a2a: {}\n")
    s = aj.load_settings(tmp_path, environ={})
    assert s.level == "states" and any("defaults" in w for w in s.warnings)


# ----------------------------------------------------- review fixes on the send side

def test_r5_a_url_target_is_journaled_as_its_host_never_userinfo_or_query(bridge, monkeypatch, capsys):
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [(200, v1_task())]))
    a2a.main(["ask", "https://user:secret@peer.example:8443/x/.well-known/agent-card.json?token=abc", "q"])
    peers = {e["peer"] for e in bridge_events(bridge)}
    assert peers == {"peer.example:8443"}
    assert "secret" not in json.dumps(bridge_events(bridge)) and "token=abc" not in json.dumps(bridge_events(bridge))


def test_r5_a_named_peer_is_journaled_by_its_id(bridge, monkeypatch, capsys):
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [(200, v1_task())]))
    a2a.main(["ask", "open", "q"])
    assert {e["peer"] for e in bridge_events(bridge)} == {"open"}


def test_r8_a_poll_that_breaks_after_accepted_is_journaled(bridge, monkeypatch, capsys):
    monkeypatch.setattr(a2a.time, "sleep", lambda s: None)
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [(200, v1_task(state="TASK_STATE_WORKING")),
                                                        TimeoutError("timed out")]))
    with pytest.raises(TimeoutError):
        a2a.main(["ask", "open", "q", "--wait", "60"])
    events = bridge_events(bridge)
    assert [e["event"] for e in events] == ["prepared", "accepted", "poll_failed"]
    assert events[-1]["error"] == "timeout"
    row = aj.overview(aj.read_events(bridge / ".bridge" / "a2a-journal"), settings=aj.Settings())["rows"][0]
    assert row["waiting_on"] == "me" and row["error"] == "timeout"


def test_r8_a_refused_poll_is_journaled(bridge, monkeypatch, capsys):
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [(401, None)]))
    assert a2a.main(["get", "open", "k-1"]) == 2
    assert [(e["event"], e["error"]) for e in bridge_events(bridge)] == [("poll_failed", "refused")]


# ------------------------------------------------------ found in the clickable demo

def test_demo_get_writes_the_outbound_state_even_when_the_inbound_side_shares_the_folder(bridge, monkeypatch, capsys):
    # a Bridge asking an agent of its own: both sides write into one journal, with one task id
    j = aj.Journal(aj.load_settings(bridge, environ={}))
    j.record("accepted", direction="out", peer="open", message_id="m-1", task_id="k-1", state="working")
    j.record("state", direction="in", peer="caller", task_id="k-1", state="completed")
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [(200, v1_task())]))
    a2a.main(["get", "open", "k-1"])
    out = [(e["event"], e.get("state")) for e in bridge_events(bridge) if e["direction"] == "out"]
    assert out == [("accepted", "working"), ("state", "completed")]


def test_demo_a_peer_whose_card_cannot_be_read_is_journaled_as_send_failed(bridge, monkeypatch, capsys):
    def refused(url, timeout=20):
        raise a2a.urllib.error.URLError(ConnectionRefusedError(61, "Connection refused"))
    monkeypatch.setattr(a2a, "fetch_card", refused)
    with pytest.raises(a2a.urllib.error.URLError):
        a2a.main(["ask", "open", "q", "--reason", "issue#9", "--context", "ctx-1"])
    events = bridge_events(bridge)
    assert [(e["event"], e["error"], e["stage"]) for e in events] == [("send_failed", "connection_refused", "card")]
    assert events[0]["context_id"] == "ctx-1"      # a round finds its own failed send by it
    row = aj.overview(aj.read_events(bridge / ".bridge" / "a2a-journal"), settings=aj.Settings())["rows"][0]
    assert row["state"] == "send_failed" and row["waiting_on"] == "me" and row["reason"] == "issue#9"


# ------------------------------------------------- drill down to the log (PR 719, round 3)

def drill_story(j):
    j.record("prepared", direction="out", peer="peer-b", message_id="m-1", context_id="c-1", trace_id="a" * 32,
             kind="question", session="s-1", reason="issue#7", content="What is the plan?", now=at(0))
    j.record("accepted", direction="out", peer="peer-b", message_id="m-1", task_id="k-1", state="working",
             now=at(0.025))
    j.record("state", direction="out", peer="peer-b", task_id="k-1", state="completed",
             content="The plan stands.", now=at(1.5))


def test_drill_every_step_carries_all_its_fields_and_the_delta_to_the_previous(tmp_path):
    j = journal(tmp_path, level="steps")
    drill_story(j)
    ex = aj.exchange(aj.read_events(j.settings.dir), "k-1", now=at(2), settings=j.settings)
    first, second, third = [s for s in ex["chain"] if s["event"] in ("prepared", "accepted", "state")]
    assert first["message_id"] == "m-1" and first["context_id"] == "c-1" and first["trace_id"] == "a" * 32
    assert first["local"] == {"session": "s-1", "reason": "issue#7"} and first["peer"] == "peer-b"
    assert first["ts"] == "2026-11-30T12:00:00.000Z" and first["level"] == "steps"
    assert first["delta_ms"] == 0 and second["delta_ms"] == 1500 and third["delta_ms"] == 88500
    assert ex["total_ms"] == 90000


def test_drill_at_level_content_the_exchange_carries_question_and_answer(tmp_path):
    j = journal(tmp_path, level="content")
    drill_story(j)
    ex = aj.exchange(aj.read_events(j.settings.dir), "k-1", now=at(2), settings=j.settings,
                     content=aj.read_content(j.settings.dir))
    assert ex["content_status"] == "recorded"
    assert [(c["role"], c["text"], c["length"], c["truncated"]) for c in ex["content"]] == [
        ("question", "What is the plan?", 17, False), ("answer", "The plan stands.", 16, False)]


def test_drill_below_content_the_exchange_says_the_wording_was_not_recorded(tmp_path):
    j = journal(tmp_path, level="steps")
    drill_story(j)
    ex = aj.exchange(aj.read_events(j.settings.dir), "k-1", now=at(2), settings=j.settings,
                     content=aj.read_content(j.settings.dir))
    assert ex["content"] == [] and ex["content_status"] == "not_recorded" and ex["content_level"] == "steps"


def test_drill_raw_is_the_exact_journal_lines_of_the_exchange(tmp_path):
    j = journal(tmp_path, level="content")
    drill_story(j)
    j.record("received", direction="in", peer="other", task_id="k-other", now=at(3))
    ex = aj.exchange(aj.read_events(j.settings.dir), "k-1", now=at(4), settings=j.settings,
                     content=aj.read_content(j.settings.dir))
    file_lines = (tmp_path / "j" / "events-2026-11.jsonl").read_text().splitlines()
    assert ex["raw"]["events"] == file_lines[:3]
    assert len(ex["raw"]["content"]) == 2 and all(json.loads(x)["task_id"] in (None, "k-1") for x in ex["raw"]["content"])


def test_drill_the_log_is_every_event_newest_first_with_its_exchange(tmp_path):
    j = journal(tmp_path)
    outbound_story(j)
    events = aj.read_events(j.settings.dir)
    log = aj.log(events, now=at(20), settings=j.settings)
    assert log["total"] == 11 and len(log["rows"]) == 11
    assert log["rows"][0]["event"] == "approval_requested" and log["rows"][0]["xid"] == "k-5"
    prepared = [r for r in log["rows"] if r["event"] == "prepared" and r["message_id"] == "m-1"][0]
    assert prepared["xid"] == "k-1" and prepared["direction"] == "out"
    assert set(log["event_types"]) >= {"prepared", "accepted", "received", "send_failed"}
    assert {r["direction"] for r in aj.log(events, now=at(20), direction="in", settings=j.settings)["rows"]} == {"in"}
    assert {r["peer"] for r in aj.log(events, now=at(20), peer="peer-c", settings=j.settings)["rows"]} == {"peer-c"}
    assert {r["event"] for r in aj.log(events, now=at(20), event="state", settings=j.settings)["rows"]} == {"state"}
    found = aj.log(events, now=at(20), q="m-2", settings=j.settings)["rows"]
    assert {r["event"] for r in found} == {"prepared", "send_failed"}
    assert aj.log(events, now=at(20), limit=3, settings=j.settings)["rows"].__len__() == 3


def test_drill_overview_rows_carry_a_short_id(tmp_path):
    j = journal(tmp_path)
    j.record("received", direction="in", peer="p", task_id="49161471-f451-4d05-b676-3cdfc8a05a3b", now=at())
    row = aj.overview(aj.read_events(j.settings.dir), now=at(1), settings=j.settings)["rows"][0]
    assert row["short_id"] == "49161471" and row["id"].startswith(row["short_id"])


def test_drill_the_cli_log_takes_the_same_filters(tmp_path, capsys):
    j = journal(tmp_path)
    outbound_story(j)
    assert aj.main(["log", "--json", "--hours", "100000", "--direction", "out", "--peer", "peer-c",
                    "--event", "send_failed", "--dir", str(tmp_path / "j")]) == 0
    rows = json.loads(capsys.readouterr().out)["rows"]
    assert [(r["event"], r["message_id"]) for r in rows] == [("send_failed", "m-2")]


def test_drill_ask_records_the_answer_at_level_content(bridge, monkeypatch, capsys):
    (bridge / "bridge-config.yaml").write_text(yaml.safe_dump({"a2a": {"journal": {"level": "content"}}}))
    monkeypatch.setattr(a2a, "http_json", Wire(bridge, [(200, v1_task())]))
    a2a.main(["ask", "open", "the question"])
    content = [json.loads(x) for f in (bridge / ".bridge" / "a2a-journal").glob("content-*.jsonl")
               for x in f.read_text().splitlines()]
    assert [(c["event"], c["text"]) for c in content] == [("prepared", "the question"), ("accepted", "answer")]


# ------------------------------------------------------- the approved design (PR 719, round 4)

def design_story(j):
    """An approval held then decided (inbound, with a model run), an answered outbound question,
    a failed send, a poll that keeps failing, a send with no outcome, a folded auth refusal."""
    j.record("received", direction="in", peer="peer-b", task_id="k-in", message_id="m-in", kind="question",
             content="Darf ich die Liste sehen?", now=at(0))
    j.record("state", direction="in", peer="peer-b", task_id="k-in", state="working", now=at(0.01))
    j.record("turn_started", direction="in", peer="peer-b", task_id="k-in", turn=1, model="sonnet", now=at(0.02))
    j.record("turn_finished", direction="in", peer="peer-b", task_id="k-in", turn=1, outcome="ok", model="sonnet",
             duration_ms=1500, tokens=950, now=at(0.045))
    j.record("approval_requested", direction="in", peer="peer-b", task_id="k-in", what="answer", now=at(0.05))
    j.record("approval_decided", direction="in", peer="peer-b", task_id="k-in", what="answer", verdict="approve",
             auto=False, now=at(0.15))
    j.record("state", direction="in", peer="peer-b", task_id="k-in", state="completed", content="Ja.", now=at(0.16))
    j.record("prepared", direction="out", peer="peer-c", message_id="m-ok", kind="question", content="Wie spät?", now=at(1))
    j.record("accepted", direction="out", peer="peer-c", message_id="m-ok", task_id="k-ok", state="submitted", now=at(1.01))
    j.record("state", direction="out", peer="peer-c", task_id="k-ok", state="completed", content="12 Uhr", now=at(2))
    j.record("send_failed", direction="out", peer="peer-off", ref="card-1", stage="card", error="connection_refused",
             now=at(3))
    j.record("prepared", direction="out", peer="peer-f", message_id="m-f", now=at(4))
    j.record("accepted", direction="out", peer="peer-f", message_id="m-f", task_id="k-f", state="working", now=at(4.01))
    j.record("poll_failed", direction="out", peer="peer-f", task_id="k-f", error="http_500", now=at(4.1))
    j.record("poll_failed", direction="out", peer="peer-f", task_id="k-f", error="http_500", now=at(4.2))
    j.record("prepared", direction="out", peer="peer-b", message_id="m-unk", now=at(5))
    j.record("refused", direction="in", peer=None, cause="auth", ref="auth-1", count=4, now=at(6))
    j.record("received", direction="in", peer="peer-b", task_id="k-held", kind="question", now=at(7))
    j.record("approval_requested", direction="in", peer="peer-b", task_id="k-held", what="answer", now=at(7.1))


def design(tmp_path):
    j = journal(tmp_path, level="content")
    design_story(j)
    return j, aj.read_events(j.settings.dir), aj.read_content(j.settings.dir)


def test_r4_rows_carry_a_tone_and_at_level_content_the_start_of_the_question(tmp_path):
    j, events, content = design(tmp_path)
    rows = {(r["direction"], r["id"]): r for r in
            aj.overview(events, now=at(30), settings=j.settings, content=content)["rows"]}
    assert rows[("in", "k-in")]["question"] == "Darf ich die Liste sehen?"
    assert rows[("out", "k-ok")]["question"] == "Wie spät?"
    assert rows[("out", "m-f")]["question"] is None if ("out", "m-f") in rows else True
    tones = {k: r["tone"] for k, r in rows.items()}
    assert tones[("in", "k-in")] == "done" and tones[("out", "card-1")] == "failed"
    assert tones[("out", "m-unk")] == "unknown" and tones[("in", "k-held")] == "me"
    assert tones[("out", "k-f")] == "working"


def test_r4_the_question_start_is_cut_and_never_past_content(tmp_path):
    j = journal(tmp_path, level="content")
    j.record("received", direction="in", peer="p", task_id="k", content="x" * 500, now=at())
    row = aj.overview(aj.read_events(j.settings.dir), now=at(1), settings=j.settings,
                      content=aj.read_content(j.settings.dir))["rows"][0]
    assert len(row["question"]) <= aj.QUESTION_START_MAX + 1 and row["question"].endswith("…")
    j2 = journal(tmp_path / "s", level="steps")
    j2.record("received", direction="in", peer="p", task_id="k", content="secret", now=at())
    row2 = aj.overview(aj.read_events(j2.settings.dir), now=at(1), settings=j2.settings,
                       content=aj.read_content(j2.settings.dir))["rows"][0]
    assert row2["question"] is None


def test_r4_every_chain_entry_and_log_row_carries_its_severity(tmp_path):
    j, events, content = design(tmp_path)
    ex = aj.exchange(events, "k-in", direction="in", now=at(30), settings=j.settings, content=content)
    sev = {c["event"]: c["sev"] for c in ex["chain"] if c.get("ts")}
    assert sev["approval_requested"] == "wait" and sev["approval_decided"] == "ok" and sev["received"] == "info"
    log = aj.log(events, now=at(30), settings=j.settings)["rows"]
    assert {r["event"]: r["sev"] for r in log}["poll_failed"] == "err"


def test_r4_also_names_the_other_side_with_its_short_id_and_state(tmp_path):
    j = journal(tmp_path)
    j.record("accepted", direction="out", peer="p", message_id="m", task_id="k-same", state="working", now=at())
    j.record("received", direction="in", peer="q", task_id="k-same", now=at(1))
    j.record("state", direction="in", peer="q", task_id="k-same", state="completed", now=at(2))
    ex = aj.exchange(aj.read_events(j.settings.dir), "k-same", direction="out", now=at(3), settings=j.settings)
    assert ex["also"] == [{"direction": "in", "id": "k-same", "short_id": "k-same", "state": "completed"}]


def test_r4_needs_lists_what_waits_on_me_approvals_first_then_the_oldest(tmp_path):
    j, events, content = design(tmp_path)
    items = aj.needs(events, now=at(30), settings=j.settings)
    assert [(i["direction"], i["id"], i["action"]) for i in items] == [
        ("in", "k-held", "approve"), ("out", "card-1", "resend"), ("out", "k-f", "follow_up"),
        ("out", "m-unk", "follow_up")]
    by = {i["id"]: i for i in items}
    assert by["k-f"]["what"] == "poll_failed" and by["k-f"]["polls"] == 2 and by["k-f"]["error"] == "http_500"
    assert by["card-1"]["what"] == "send_failed" and by["m-unk"]["what"] == "no_answer"
    assert by["k-held"]["what"] == "awaiting_approval" and by["k-held"]["since"].startswith("2026-11-30T12:07")
    assert by["k-f"]["task_id"] == "k-f" and by["m-unk"]["task_id"] is None


def test_r4_needs_ignore_the_time_window_and_name_the_twin_of_a_send_without_outcome(tmp_path):
    j = journal(tmp_path)
    j.record("prepared", direction="out", peer="p", message_id="m-x", now=at(-60 * 24 * 20))
    j.record("received", direction="in", peer="q", message_id="m-x", task_id="k-x", now=at(-60 * 24 * 20))
    j.record("approval_requested", direction="in", peer="q", task_id="k-x", now=at(-60 * 24 * 20))
    items = aj.needs(aj.read_events(j.settings.dir), now=at(), settings=j.settings)
    unk = [i for i in items if i["id"] == "m-x"][0]
    assert unk["twin"] == {"direction": "in", "id": "k-x", "short_id": "k-x", "state": "awaiting_approval"}


def test_r4_kpis_count_open_me_errors_answer_time_and_tokens(tmp_path):
    j, events, content = design(tmp_path)
    k = aj.kpis(events, now=at(30), settings=j.settings)
    assert k["open"] == {"n": 4, "inbound": 1, "outbound": 3}
    assert k["me"] == {"n": 4, "approvals": 1}
    assert k["errors"] == {"n": 3, "send": 1, "poll": 1, "refused": 1}
    assert k["answer"] == {"median_ms": 60000 * 0.58, "n": 2}
    assert k["tokens_24h"] == 950


def test_r4_trace_of_an_inbound_approval_has_the_model_run_the_wait_and_the_dots(tmp_path):
    j, events, content = design(tmp_path)
    tr = aj.exchange(events, "k-in", direction="in", now=at(30), settings=j.settings, content=content)["trace"]
    assert tr["t0"] == "2026-11-30T12:00:00.000Z" and tr["open"] is False and tr["end_ms"] == 9600
    kinds = [(m["lane"], m["kind"]) for m in tr["marks"]]
    assert ("me", "bar") in kinds and ("me", "wait") in kinds
    bar = [m for m in tr["marks"] if m["kind"] == "bar"][0]
    assert (bar["a"], bar["b"], bar["model"], bar["duration_ms"], bar["tokens"]) == (1200, 2700, "sonnet", 1500, 950)
    wait = [m for m in tr["marks"] if m["kind"] == "wait"][0]
    assert (wait["who"], wait["a"], wait["b"], wait["verdict"], wait["auto"], wait["open"]) == ("me", 3000, 9000, "approve", False, False)
    dots = [m for m in tr["marks"] if m["kind"] == "dot"]
    assert len(dots) == 7 and all(isinstance(d["i"], int) for d in dots) and dots[0]["sev"] == "info"
    assert tr["notes"]["broker"] == {"code": "direct_inbound"} and tr["notes"]["peer"] == {"code": "own_journal", "peer": "peer-b"}


def test_r4_trace_of_an_outbound_answer_has_the_hop_and_the_peer_side_not_recorded(tmp_path):
    j, events, content = design(tmp_path)
    tr = aj.exchange(events, "k-ok", direction="out", now=at(30), settings=j.settings, content=content)["trace"]
    nr = [m for m in tr["marks"] if m["kind"] == "nr"][0]
    assert (nr["lane"], nr["a"], nr["b"], nr["what"]) == ("peer", 600, 60000, "peer_steps")
    inner = [m for m in tr["marks"] if m["kind"] == "wait"][0]
    assert (inner["lane"], inner["who"], inner["inner"]) == ("peer", "machine", True)
    hop = [m for m in tr["marks"] if m["kind"] == "hop"][0]
    assert hop["from"] == {"lane": "me", "at": 0} and hop["to"] == {"lane": "peer", "at": 600}
    assert tr["notes"]["broker"] == {"code": "direct"}


def test_r4_trace_of_a_failed_send_and_of_an_open_wait(tmp_path):
    j, events, content = design(tmp_path)
    fail = aj.exchange(events, "card-1", now=at(30), settings=j.settings)["trace"]
    assert fail["notes"]["peer"] == {"code": "not_reached", "error": "connection_refused", "stage": "card"}
    assert not [m for m in fail["marks"] if m["kind"] in ("nr", "hop")]
    held = aj.exchange(events, "k-held", now=at(30), settings=j.settings)["trace"]
    assert held["open"] is True and held["end_ms"] == 23 * 60000
    open_wait = [m for m in held["marks"] if m["kind"] == "wait" and m["open"]][0]
    assert (open_wait["who"], open_wait["lane"], open_wait["b"]) == ("me", "me", 23 * 60000)


def test_r4_health_cards_per_peer_with_badges_a_week_of_volume_and_loud_first(tmp_path):
    j, events, content = design(tmp_path)
    cards = aj.health_cards(events, now=at(30), settings=j.settings)
    by = {c["peer"]: c for c in cards["cards"]}
    b = by["peer-b"]
    assert (b["n"], b["out"], b["in"], b["completed"], b["me"], b["tokens"]) == (3, 1, 2, 1, 2, 950)
    assert b["answer_ms"] == 9600 and b["turn_ms"] == 1500
    assert {"kind": "me", "n": 2} in b["badges"] and b["loud"] == "warning"
    assert by[None]["refused"] == 4 and {"kind": "refused", "n": 4} in by[None]["badges"]
    assert by["peer-off"]["errors"] == 1 and by["peer-off"]["loud"] == "danger"
    assert len(cards["days"]) == 7 and cards["days"][-1] == "2026-11-30" and b["vol"][-1] == 3
    # loud first (any badge), then the busiest
    assert cards["max"] >= 3 and [c["peer"] for c in cards["cards"]][0] == "peer-b"
    assert all(c["loud"] for c in cards["cards"][:4]) and cards["cards"][-1]["loud"] is None


def test_r4_the_log_takes_several_event_types_and_counts_each_type(tmp_path):
    j, events, content = design(tmp_path)
    log = aj.log(events, now=at(30), types=["poll_failed", "send_failed"], settings=j.settings)
    assert {r["event"] for r in log["rows"]} == {"poll_failed", "send_failed"} and log["total"] == 3
    assert log["counts"]["poll_failed"] == 2 and log["counts"]["received"] == 2
    only_out = aj.log(events, now=at(30), direction="out", settings=j.settings)
    assert "received" not in only_out["counts"]


def test_r4_the_cli_log_takes_a_list_of_events(tmp_path, capsys):
    j, events, content = design(tmp_path)
    assert aj.main(["log", "--json", "--hours", "100000", "--event", "poll_failed", "--event", "refused",
                    "--dir", str(tmp_path / "j")]) == 0
    assert {r["event"] for r in json.loads(capsys.readouterr().out)["rows"]} == {"poll_failed", "refused"}
