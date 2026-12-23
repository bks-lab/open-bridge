"""Hermetic tests for skills/a2a/scripts/a2a_directory.py: who can be addressed, from which
file, and what is really known about them. No network: every client and card is a fake.

Run: bash skills/a2a/run-tests.sh
"""
from __future__ import annotations

import json
import stat
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
sys.path.insert(0, str(REPO / "scripts"))

import a2a_directory as ad  # noqa: E402

CLIENT = "skills/fake-relay/scripts/relay.py"


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t

    def skip(self, **kw):
        self.t += timedelta(**kw)


class Client:
    """Stands in for run_client: answers `peers` and `card` per broker, records every call."""

    def __init__(self, peers=None):
        self.peers = peers or {}
        self.calls = []
        self.down = set()

    def __call__(self, argv, timeout, cwd):
        name = argv[3] if argv[2] == "--broker" else Path(argv[1]).stem
        rest = argv[4:] if argv[2] == "--broker" else argv[2:]
        self.calls.append((name, *rest))
        if name in self.down:
            return ad.Run("", "relay: no route to the broker\n", 2)
        if rest[0] == "peers":
            return ad.Run("a log line\n" + json.dumps({"peers": self.peers.get(name, [])}) + "\n", "", 0)
        return ad.Run(json.dumps({"card": {"name": "whatever the card says"}}), "", 0)

    def count(self, verb):
        return sum(1 for c in self.calls if c[1] == verb)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else yaml.safe_dump(data), "utf-8")


def peer(root, name, **extra):
    write(root / "infra/a2a-peers" / f"{name}.yaml",
          {"name": name, "scope": "user", "card_url": f"https://{name}.example.com/", "summary": f"Peer {name}", **extra})


def broker(root, name, **extra):
    write(root / "infra/a2a-brokers" / f"{name}.yaml",
          {"name": name, "scope": "user", "url": "https://relay.example.com", "client": CLIENT, **extra})


def instance(root, name, **extra):
    write(root / "infra/instances" / f"{name}.yaml",
          {"name": name, "scope": "user", "relationship": "sibling", "purpose": f"Bridge {name}", **extra})


@pytest.fixture
def root(tmp_path):
    (tmp_path / "AGENTS.md").write_text("x")
    write(tmp_path / CLIENT, "# a fake client\n")
    return tmp_path


@pytest.fixture
def clock():
    return Clock()


def directory(root, clock, client=None, fetch=None):
    return ad.Directory(root, now=clock, run=client or Client(), fetch=fetch or (lambda url: {"name": "card"}))


def by_key(out):
    return {e["key"]: e for e in out["entries"]}


# ------------------------------------------------------------------ sources

def test_every_source_is_listed_with_its_route(root, clock):
    peer(root, "peer-a", owner="Team A")
    broker(root, "relay")
    broker(root, "relay-test", environment="test")
    write(root / "bridge-config.yaml", {"cockpit": {"a2a_sources": [{"name": "older", "script": CLIENT}]}})
    instance(root, "studio")
    # the older source is called without --broker, so the fake knows it by its script, relay.py
    client = Client({"relay": [{"id": "peer-b", "summary": "B", "owner": "Team B"}], "relay-test": [{"id": "peer-b"}]})
    out = directory(root, clock, client).build()
    entries = by_key(out)
    assert set(entries) == {"direct/peer-a", "relay/peer-b", "relay-test/peer-b", "older/peer-b", "instance/studio"}
    a = entries["direct/peer-a"]
    assert (a["id"], a["group"], a["owner"], a["environment"], a["can_ask"]) == ("peer-a", "others", "Team A", None, True)
    assert a["routes"] == [{"key": "direct/peer-a", "via": None, "kind": "peer", "environment": None}]
    b = entries["relay/peer-b"]
    assert b["routes"][0] == {"key": "relay/peer-b", "via": "relay", "kind": "broker", "environment": "prod"}
    assert entries["relay-test/peer-b"]["environment"] == "test"
    assert [s["name"] for s in out["sources"]] == ["direct", "older", "relay-test", "relay", "instances"]
    assert all(s["ok"] for s in out["sources"]) and out["warnings"] == []


def test_an_instance_without_an_address_cannot_be_asked(root, clock):
    instance(root, "studio")
    e = by_key(directory(root, clock).build())["instance/studio"]
    assert e["group"] == "own" and e["can_ask"] is False and e["routes"] == []
    assert e["state"]["kind"] == "no_address"


def test_only_live_siblings_and_downstreams_are_listed(root, clock):
    instance(root, "me", relationship="self")
    instance(root, "core", relationship="upstream")
    instance(root, "old", status="archived")
    instance(root, "child", relationship="downstream")
    assert set(by_key(directory(root, clock).build())) == {"instance/child"}


def test_a_broken_file_takes_only_itself_out(root, clock):
    peer(root, "peer-a")
    broker(root, "good")
    write(root / "infra/a2a-brokers/bad.yaml", "name: [unclosed\n")
    write(root / "infra/a2a-brokers/other.yaml", {"name": "not-the-filename", "client": CLIENT})
    write(root / "infra/a2a-peers/leaky.yaml", {"name": "leaky", "card_url": "https://x.example.com", "token": "s3cr3t"})
    write(root / "infra/instances/odd.yaml", "- a list\n")
    out = directory(root, clock, Client({"good": [{"id": "peer-b"}]})).build()
    assert set(by_key(out)) == {"direct/peer-a", "good/peer-b"}
    src = {s["name"]: s for s in out["sources"]}
    assert src["good"]["ok"] and not src["bad"]["ok"] and not src["other"]["ok"]
    assert "bad.yaml" in src["bad"]["error"] and "leaky" in src["direct"]["error"] and "odd.yaml" in src["instances"]["error"]
    assert "s3cr3t" not in json.dumps(out)


def test_the_name_of_the_direct_route_is_not_available_to_a_broker(root, clock):
    broker(root, "direct")
    out = directory(root, clock, Client({"direct": [{"id": "peer-b"}]})).build()
    assert out["entries"] == [] and "reserved" in json.dumps(out["sources"])


def test_what_a_client_lists_is_untrusted_data(root, clock):
    broker(root, "relay")
    client = Client({"relay": [
        {"id": "ok", "summary": "x" * 900 + "\x1b[31m", "owner": "\ud800 lone"}, {"id": "--json"}, {"id": "../up"},
        {"id": 7}, "text", {"id": "ok", "summary": "a second one"}]})
    out = directory(root, clock, client).build()
    assert list(by_key(out)) == ["relay/ok"]
    e = by_key(out)["relay/ok"]
    assert len(e["summary"]) <= 300 and "\x1b" not in e["summary"]
    json.dumps(out, ensure_ascii=False).encode("utf-8")      # a lone surrogate would raise here


# ------------------------------------------------------------------ merging

def test_similar_names_are_never_merged(root, clock):
    peer(root, "studio")
    instance(root, "studio")
    broker(root, "relay")
    out = directory(root, clock, Client({"relay": [{"id": "studio"}]})).build()
    assert set(by_key(out)) == {"direct/studio", "relay/studio", "instance/studio"}


def test_a_declared_address_merges_in_the_declared_order(root, clock):
    peer(root, "peer-a")
    broker(root, "relay")
    instance(root, "studio", a2a=["relay/st", "direct/peer-a"])
    out = directory(root, clock, Client({"relay": [{"id": "st"}]})).build()
    assert len(out["entries"]) == 1
    e = out["entries"][0]
    assert (e["key"], e["id"], e["group"], e["can_ask"]) == ("relay/st", "studio", "own", True)
    assert [r["key"] for r in e["routes"]] == ["relay/st", "direct/peer-a"]


def test_also_merges_peers_and_reaches_through_to_the_instance(root, clock):
    peer(root, "peer-a", also=["relay/a"], environment="test")
    peer(root, "peer-c", also=["relay/c"])
    broker(root, "relay")
    instance(root, "studio", a2a=["direct/peer-c"])
    out = directory(root, clock, Client({"relay": [{"id": "a"}, {"id": "c"}, {"id": "d"}]})).build()
    entries = by_key(out)
    assert set(entries) == {"direct/peer-a", "relay/d", "direct/peer-c"}
    assert [r["key"] for r in entries["direct/peer-a"]["routes"]] == ["direct/peer-a", "relay/a"]
    assert entries["direct/peer-a"]["environment"] == "test"
    assert entries["direct/peer-c"]["id"] == "studio" and len(entries["direct/peer-c"]["routes"]) == 2


def test_contradicting_claims_merge_nothing_and_say_so(root, clock):
    peer(root, "peer-a", also=["relay/x"])
    peer(root, "peer-b", also=["relay/x"])
    broker(root, "relay")
    instance(root, "one", a2a=["relay/y"])
    instance(root, "two", a2a=["relay/y"])
    out = directory(root, clock, Client({"relay": [{"id": "x"}, {"id": "y"}]})).build()
    assert set(by_key(out)) == {"direct/peer-a", "direct/peer-b", "relay/x", "relay/y", "instance/one", "instance/two"}
    assert len(out["warnings"]) == 2


def test_also_never_joins_two_instances(root, clock):
    peer(root, "peer-a", also=["direct/peer-b"])
    peer(root, "peer-b")
    instance(root, "one", a2a=["direct/peer-a"])
    instance(root, "two", a2a=["direct/peer-b"])
    out = directory(root, clock).build()
    assert {e["id"]: len(e["routes"]) for e in out["entries"]} == {"one": 1, "two": 1}
    assert out["warnings"]


def test_an_address_nobody_lists_is_unknown_not_missing(root, clock):
    instance(root, "studio", a2a=["relay/st", "not a key"])
    out = directory(root, clock).build()
    e = by_key(out)["instance/studio"]
    assert e["can_ask"] is False and e["state"]["kind"] == "unknown" and "relay/st" in e["state"]["error"]
    assert len(out["warnings"]) == 2


# ------------------------------------------------------------ state and cache

def test_a_card_says_when_it_was_read_and_a_failure_keeps_the_last_success(root, clock):
    peer(root, "peer-a")
    answers = [{"name": "ok"}, OSError("gone")]

    def fetch(url):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    d = directory(root, clock, fetch=fetch)
    first = d.build()["entries"][0]["state"]
    assert first["kind"] == "card" and first["at"] == "2026-12-01T12:00:00.000Z"
    clock.skip(minutes=6)
    second = d.build()["entries"][0]["state"]
    assert second["kind"] == "unreachable" and second["at"] == first["at"]
    assert second["checked_at"] == "2026-12-01T12:06:00.000Z" and second["error"]


def test_cached_starts_nothing_and_fresh_answers_are_not_asked_again(root, clock):
    broker(root, "relay")
    client = Client({"relay": [{"id": "peer-b"}]})
    d = directory(root, clock, client)
    empty = d.build("cached")
    assert client.calls == [] and empty["entries"] == []
    assert {s["name"]: s["at"] for s in empty["sources"]}["relay"] is None
    d.build()
    d.build()
    assert client.count("peers") == 1 and client.count("card") == 1
    d.build("refresh")
    assert client.count("peers") == 2 and client.count("card") == 2
    clock.skip(minutes=6)
    d.build()
    assert client.count("peers") == 3


def test_a_source_that_is_down_keeps_its_last_list_with_error_and_age(root, clock):
    broker(root, "relay")
    client = Client({"relay": [{"id": "peer-b"}]})
    d = directory(root, clock, client)
    d.build()
    client.down.add("relay")
    clock.skip(hours=1)
    out = d.build()
    assert set(by_key(out)) == {"relay/peer-b"}
    src = {s["name"]: s for s in out["sources"]}["relay"]
    assert src["ok"] is False and src["at"] == "2026-12-01T12:00:00.000Z" and "no route" in src["error"]


def test_the_cache_is_private_and_a_broken_one_is_only_empty(root, clock):
    broker(root, "relay")
    d = directory(root, clock, Client({"relay": [{"id": "peer-b"}]}))
    d.build()
    path = root / ".bridge" / "a2a-directory.json"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    path.write_text("{broken")
    assert d.build("cached")["entries"] == []
    assert set(by_key(d.build())) == {"relay/peer-b"}


# --------------------------------------------- parity with the cockpit's reader

def test_both_readers_of_the_source_files_agree(root):
    config = pytest.importorskip("lib.bridge_cockpit.config")
    for i in range(10):
        broker(root, f"relay-{i}", environment="test" if i % 2 else "nonsense")
    broker(root, "taken")
    broker(root, "UPPER")
    broker(root, "no-client", client="skills/none/scripts/none.py")
    broker(root, "outside", client="../evil.py")
    write(root / "infra/a2a-brokers/broken.yaml", "a: [\n")
    write(root / "infra/a2a-brokers/list.yaml", "- 1\n")
    broker(root, "_template")
    value = [{"name": "taken", "script": CLIENT}, {"name": "taken", "script": CLIENT}, "text",
             {"name": "Bad Name", "script": CLIENT}, {"name": "gone", "script": "skills/x/scripts/x.py"},
             {"name": "s2", "script": CLIENT}, {"name": "s3", "script": CLIENT}, {"name": "s4", "script": CLIENT},
             {"name": "s5", "script": CLIENT}]
    theirs = config.a2a_peer_sources(value, root)[0]
    mine, _broken = ad.read_sources(root, {"cockpit": {"a2a_sources": value}})
    assert [(s["name"], s["script"], tuple(s["args"]), s["environment"]) for s in mine] == \
           [(s["name"], s["script"], tuple(s.get("args", ())), s.get("environment")) for s in theirs]
    assert len(mine) == 4 + 8


# ------------------------------------------------------------------ the client

def test_the_client_runner_ends_a_client_that_hangs(tmp_path):
    script = tmp_path / "hang.py"
    script.write_text("import sys, time\nprint('started', flush=True)\ntime.sleep(60)\n")
    run = ad.run_client([sys.executable, str(script)], 1.0, tmp_path)
    assert run.timed_out and run.code != 0


def test_a_card_that_drips_ends_at_the_total_limit(monkeypatch):
    class Drip:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def geturl(self): return "https://x.example.com/"

        def read(self, n=-1):
            time.sleep(5)              # a socket that always has one more byte just in time
            return b"{}"

    monkeypatch.setattr(ad, "CARD_TIMEOUT_S", 0.2)
    monkeypatch.setattr(ad.a2a, "_open", lambda req, timeout: Drip())
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        ad.fetch_card("https://x.example.com/")
    assert time.monotonic() - start < 3


def test_a_changed_card_url_is_read_at_once(root, clock):
    seen = []
    peer(root, "peer-a")
    d = directory(root, clock, fetch=lambda url: seen.append(url) or {})
    d.build()
    peer(root, "peer-a", card_url="https://moved.example.com/")
    assert d.build("cached")["entries"][0]["state"]["kind"] == "unknown"
    assert d.build()["entries"][0]["state"]["kind"] == "card"
    assert seen == ["https://peer-a.example.com/", "https://moved.example.com/"]


def test_a_token_of_one_peer_never_reaches_another_client(tmp_path, monkeypatch):
    monkeypatch.setenv("A2A_TOKEN", "for-one-peer-only")
    code = "import os; print(os.environ.get('A2A_TOKEN'), 'PATH' in os.environ)"
    assert ad.run_client([sys.executable, "-c", code], 20, tmp_path).out.split() == ["None", "True"]


def test_a_client_that_cannot_start_says_it_never_started(tmp_path):
    with pytest.raises(ad.NotStarted):
        ad.run_client([str(tmp_path / "no-such-program")], 1.0, tmp_path)


@pytest.mark.parametrize("folder", ["a2a-peers", "instances"])
def test_the_new_fields_are_in_the_schemas(folder):
    jsonschema = pytest.importorskip("jsonschema")
    schema = yaml.safe_load((REPO / "infra" / folder / "_schema.yaml").read_text("utf-8"))
    base = {"name": "x", "scope": "user", "card_url": "https://x.example.com/", "relationship": "sibling", "purpose": "p"}
    field = "also" if folder == "a2a-peers" else "a2a"
    jsonschema.validate({**base, field: ["relay/peer-a", "direct/peer-b"]}, schema)
    for bad in (["no-route"], ["Relay/x"], "relay/x", ["a/b/c"]):
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({**base, field: bad}, schema)
    if folder == "a2a-peers":
        jsonschema.validate({**base, "environment": "test"}, schema)
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({**base, "environment": "staging"}, schema)
