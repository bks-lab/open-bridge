"""The cockpit's A2A traffic tab, server side: GET /api/a2a/traffic and /api/a2a/exchange.

The endpoints return what ``skills/a2a/scripts/a2a_journal.py list|health|show --json``
prints, read from the Bridge's own journal, so the page and the CLI never disagree
(docs/a2a-journal.md). Hermetic: a temp Bridge, a journal written here, invented ids.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "skills" / "a2a" / "scripts"))

import a2a_journal as aj  # noqa: E402
from test_bridge_cockpit import World, private_key_dir  # noqa: E402,F401  (the autouse fixture comes along)


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path)
    yield w
    w.close()


def write_story(root: Path) -> None:
    j = aj.Journal(aj.load_settings(root, environ={}))
    now = datetime.now(timezone.utc)
    t = lambda minutes: now - timedelta(minutes=minutes)  # noqa: E731
    j.record("prepared", direction="out", peer="peer-b", message_id="m-1", kind="question", now=t(30))
    j.record("accepted", direction="out", peer="peer-b", message_id="m-1", task_id="k-1", state="working", now=t(29))
    j.record("prepared", direction="out", peer="peer-c", message_id="m-2", now=t(20))
    j.record("send_failed", direction="out", peer="peer-c", message_id="m-2", error="ssl_eof", now=t(20))
    j.record("received", direction="in", peer="peer-c", task_id="k-3", now=t(10))
    j.record("state", direction="in", peer="peer-c", task_id="k-3", state="completed", now=t(9))


def test_traffic_is_the_overview_and_health_of_the_journal(world):
    write_story(world.root)
    status, _, body = world.request("GET", "/api/a2a/traffic?hours=48", headers=world.cookie)
    data = json.loads(body)
    assert status == 200 and data["ok"] is True
    rows = {r["id"]: r for r in data["overview"]["rows"]}
    assert set(rows) == {"k-1", "m-2", "k-3"}
    assert rows["m-2"]["waiting_on"] == "me" and rows["m-2"]["error"] == "ssl_eof"
    assert data["overview"]["counts"]["outbound"] == 2
    assert {r["peer"] for r in data["health"]["rows"]} == {"peer-b", "peer-c"}
    assert data["peers"] == ["peer-b", "peer-c"]


def test_traffic_equals_what_the_cli_prints(world):
    write_story(world.root)
    data = json.loads(world.request("GET", "/api/a2a/traffic?hours=48&peer=peer-c", headers=world.cookie)[2])
    # the CLI finds the Bridge it runs in by AGENTS.md and skills/
    (world.root / "AGENTS.md").write_text("x", encoding="utf-8")
    (world.root / "skills").mkdir(exist_ok=True)
    cli = subprocess.run([sys.executable, str(ROOT / "skills" / "a2a" / "scripts" / "a2a_journal.py"),
                          "list", "--json", "--hours", "48", "--peer", "peer-c"],
                         cwd=world.root, capture_output=True, text=True, check=True,
                         env={"PATH": "/usr/bin:/bin", "HOME": str(world.root)})
    printed = json.loads(cli.stdout)
    strip = lambda v: {k: x for k, x in v.items() if k != "generated"}  # noqa: E731
    assert strip(data["overview"]) == strip(printed)


def test_an_empty_journal_is_no_error(world):
    status, _, body = world.request("GET", "/api/a2a/traffic", headers=world.cookie)
    data = json.loads(body)
    assert status == 200 and data["overview"]["rows"] == [] and data["overview"]["hours"] == 48


@pytest.mark.parametrize("query", ["?hours=abc", "?hours=-1", "?peer=../x", "?peer=" + "p" * 80])
def test_bad_filters_are_refused(world, query):
    assert world.request("GET", "/api/a2a/traffic" + query, headers=world.cookie)[0] == 400


def test_the_exchange_view_by_task_or_message_id(world):
    write_story(world.root)
    status, _, body = world.request("GET", "/api/a2a/exchange?id=m-1", headers=world.cookie)
    data = json.loads(body)
    assert status == 200 and data["exchange"]["row"]["id"] == "k-1"
    assert any(s.get("recorded") is False for s in data["exchange"]["chain"])
    assert world.request("GET", "/api/a2a/exchange?id=nope", headers=world.cookie)[0] == 404
    assert world.request("GET", "/api/a2a/exchange?id=a%20b", headers=world.cookie)[0] == 400


def test_both_need_the_owner_session(world):
    assert world.request("GET", "/api/a2a/traffic")[0] == 401
    assert world.request("GET", "/api/a2a/exchange?id=k-1")[0] == 401


# ------------------------------------------------------------ review fixes (PR 719)

def test_r5_a_url_peer_by_host_and_port_is_a_valid_filter(world):
    assert world.request("GET", "/api/a2a/traffic?peer=peer.example:8443", headers=world.cookie)[0] == 200


def test_r6_both_endpoints_pass_their_answer_through_the_scrubber(world):
    write_story(world.root)
    seen = []
    real = world.app.scrub_tree
    # scrub_tree recurses through itself; only the two whole answers are counted here
    world.app.scrub_tree = lambda v: (seen.append(sorted(v)) if isinstance(v, dict) and {"overview", "row"} & set(v) else None) or real(v)
    assert world.request("GET", "/api/a2a/traffic", headers=world.cookie)[0] == 200
    assert world.request("GET", "/api/a2a/exchange?id=k-1", headers=world.cookie)[0] == 200
    assert [("overview" in k, "row" in k) for k in seen] == [(True, False), (False, True)]


def test_r9_the_exchange_view_takes_a_direction(world):
    j = aj.Journal(aj.load_settings(world.root, environ={}))
    j.record("accepted", direction="out", peer="p", message_id="m-9", task_id="k-same", state="working")
    j.record("received", direction="in", peer="p", task_id="k-same")
    data = json.loads(world.request("GET", "/api/a2a/exchange?id=k-same&direction=in", headers=world.cookie)[2])
    assert data["exchange"]["row"]["direction"] == "in" and data["exchange"]["also"][0]["direction"] == "out"
    assert world.request("GET", "/api/a2a/exchange?id=k-same&direction=sideways", headers=world.cookie)[0] == 400


def test_r11_a_bad_journal_config_is_no_500(world):
    cfg = world.root / "bridge-config.yaml"
    cfg.write_text(cfg.read_text() + "a2a:\n  journal:\n    peers: [peer-b]\n", encoding="utf-8")
    status, _, body = world.request("GET", "/api/a2a/traffic", headers=world.cookie)
    assert status == 200 and json.loads(body)["warnings"]


# ------------------------------------------------- drill down to the log (PR 719, round 3)

def test_drill_the_log_endpoint_is_the_cli_log_with_its_filters(world):
    write_story(world.root)
    data = json.loads(world.request("GET", "/api/a2a/log?hours=48&direction=out&event=send_failed",
                                    headers=world.cookie)[2])
    assert data["ok"] is True and [(r["event"], r["xid"]) for r in data["log"]["rows"]] == [("send_failed", "m-2")]
    found = json.loads(world.request("GET", "/api/a2a/log?q=k-3", headers=world.cookie)[2])["log"]["rows"]
    assert {r["event"] for r in found} == {"received", "state"}


@pytest.mark.parametrize("query", ["?direction=up", "?event=nonsense", "?q=" + "x" * 200, "?q=a%0Ab"])
def test_drill_bad_log_filters_are_refused(world, query):
    assert world.request("GET", "/api/a2a/log" + query, headers=world.cookie)[0] == 400


def test_drill_the_exchange_carries_raw_lines_and_content_scrubbed(world):
    j = aj.Journal(aj.load_settings(world.root, environ={"A2A_JOURNAL_LEVEL": "content"}))
    j.record("prepared", direction="out", peer="p", message_id="m-c", content="what is new?")
    j.record("accepted", direction="out", peer="p", message_id="m-c", task_id="k-c", state="completed",
             content="nothing new")
    seen = []
    real = world.app.scrub_tree
    world.app.scrub_tree = lambda v: (seen.append(1) if isinstance(v, dict) and "raw" in v else None) or real(v)
    data = json.loads(world.request("GET", "/api/a2a/exchange?id=k-c", headers=world.cookie)[2])["exchange"]
    assert [c["text"] for c in data["content"]] == ["what is new?", "nothing new"]
    assert len(data["raw"]["events"]) == 2 and len(data["raw"]["content"]) == 2 and seen
    assert world.request("GET", "/api/a2a/log")[0] == 401


# ------------------------------------------------------- the approved design (PR 719, round 4)

def write_design(root: Path) -> None:
    j = aj.Journal(aj.load_settings(root, environ={"A2A_JOURNAL_LEVEL": "content"}))
    now = datetime.now(timezone.utc)
    t = lambda minutes: now - timedelta(minutes=minutes)  # noqa: E731
    j.record("received", direction="in", peer="peer-b", task_id="k-held", content="Darf ich die Liste sehen?", now=t(30))
    j.record("approval_requested", direction="in", peer="peer-b", task_id="k-held", now=t(29))
    j.record("prepared", direction="out", peer="peer-f", message_id="m-f", now=t(20))
    j.record("accepted", direction="out", peer="peer-f", message_id="m-f", task_id="k-f", state="working", now=t(20))
    j.record("poll_failed", direction="out", peer="peer-f", task_id="k-f", error="http_500", now=t(19))
    j.record("send_failed", direction="out", peer="peer-off", ref="card-1", stage="card", error="connection_refused", now=t(10))


def declare_peer(root: Path, name: str) -> None:
    folder = root / "infra" / "a2a-peers"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.yaml").write_text(f"name: {name}\nscope: user\ncard_url: https://{name}.example/.well-known/agent-card.json\n",
                                         encoding="utf-8")


def test_r4_traffic_carries_needs_kpis_health_cards_and_question_starts(world):
    write_design(world.root)
    data = json.loads(world.request("GET", "/api/a2a/traffic?hours=1", headers=world.cookie)[2])
    # approvals first, then the oldest: the failing poll is older than the failed send
    assert [n["action"] for n in data["needs"]] == ["approve", "follow_up", "resend"]
    assert data["kpis"]["me"] == {"n": 3, "approvals": 1}
    assert {c["peer"] for c in data["health_cards"]["cards"]} == {"peer-b", "peer-f", "peer-off"}
    rows = {r["id"]: r for r in data["overview"]["rows"]}
    assert rows["k-held"]["question"] == "Darf ich die Liste sehen?" and rows["k-held"]["tone"] == "me"


def test_r4_needs_say_which_actions_the_cockpit_can_do_and_never_fake_one(world):
    write_design(world.root)
    declare_peer(world.root, "peer-f")
    needs = {n["id"]: n for n in json.loads(world.request("GET", "/api/a2a/traffic", headers=world.cookie)[2])["needs"]}
    assert needs["k-f"]["can"] == {"ok": True, "verb": "a2a_follow_up", "args": {"peer": "peer-f", "task": "k-f"}}
    assert needs["k-held"]["can"] == {"ok": False, "why": "no_backend"}
    assert needs["card-1"]["can"] == {"ok": False, "why": "no_backend"}


def test_r4_a_follow_up_without_a_declared_peer_or_task_is_not_offered(world):
    write_design(world.root)
    needs = {n["id"]: n for n in json.loads(world.request("GET", "/api/a2a/traffic", headers=world.cookie)[2])["needs"]}
    assert needs["k-f"]["can"] == {"ok": False, "why": "peer_not_declared"}


def test_r4_the_follow_up_verb_reads_the_task_again_through_a2a_get(world):
    declare_peer(world.root, "peer-f")
    calls = []
    world.app.agents.follow_up = lambda peer, task: calls.append((peer, task))
    status, _, body = world.post("/api/action", {"verb": "a2a_follow_up", "args": {"peer": "peer-f", "task": "k-f"}})
    assert status == 200, body
    assert calls == [("peer-f", "k-f")]
    status, _, _ = world.post("/api/action", {"verb": "a2a_follow_up", "args": {"peer": "nobody", "task": "k-f"}})
    assert status == 409
    status, _, _ = world.post("/api/action", {"verb": "a2a_follow_up", "args": {"peer": "peer-f", "task": "a b"}})
    assert status == 400


def test_r4_follow_up_runs_the_get_shape_the_runner_allows(world):
    declare_peer(world.root, "peer-f")
    argvs = []
    world.app.run = lambda argv, timeout, **kw: argvs.append(argv) or type("R", (), {"out": "{}", "err": "", "code": 0})()
    sent = []
    world.app.broadcast = lambda event, payload: sent.append(event)
    world.app.agents.follow_up("peer-f", "k-f", wait=True)
    assert argvs and argvs[0][2:] == ["get", "--json", "peer-f", "k-f"]
    assert "a2a" in sent


def test_r4_the_log_takes_several_event_types(world):
    write_design(world.root)
    data = json.loads(world.request("GET", "/api/a2a/log?events=poll_failed,send_failed", headers=world.cookie)[2])
    assert {r["event"] for r in data["log"]["rows"]} == {"poll_failed", "send_failed"}
    assert data["log"]["counts"]["received"] == 1
    assert world.request("GET", "/api/a2a/log?events=poll_failed,nonsense", headers=world.cookie)[0] == 400


def test_r4_the_exchange_carries_its_trace(world):
    write_design(world.root)
    ex = json.loads(world.request("GET", "/api/a2a/exchange?id=k-held", headers=world.cookie)[2])["exchange"]
    assert ex["trace"]["open"] is True and any(m["kind"] == "wait" and m["open"] for m in ex["trace"]["marks"])


def test_r4_a_deep_link_into_the_tab_survives_the_login_link(world):
    from test_bridge_cockpit import login_code  # noqa: E402
    code = login_code(world.app.token, world.clock())
    status, headers, _ = world.request("GET", f"/?code={code}&view=log&sel=in%3Ak-held-1&evil=x")
    assert status == 303 and headers["Location"] == "/?view=log&sel=in%3Ak-held-1"
    code = login_code(world.app.token, world.clock())
    status, headers, _ = world.request("GET", f"/?code={code}&sel=sideways%3A..%2Fx&view=nonsense")
    assert status == 303 and headers["Location"] == "/"
