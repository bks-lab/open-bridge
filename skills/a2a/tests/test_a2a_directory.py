"""Hermetic tests for skills/a2a/scripts/a2a_directory.py: who can be addressed, from which
file, and what is really known about them. No network: every client and card is a fake.

Run: bash skills/a2a/run-tests.sh
"""
from __future__ import annotations

import json
import stat
import sys
import threading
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
    assert a["routes"] == [{"key": "direct/peer-a", "via": None, "kind": "peer", "environment": None, "state": a["state"]}]
    b = entries["relay/peer-b"]
    assert b["routes"][0] == {"key": "relay/peer-b", "via": "relay", "kind": "broker", "environment": "prod", "state": b["state"]}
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


# ------------------------------------------------------- a look that failed

class Slow(Client):
    """A client whose card calls time out: all of `late`, or as long as `left` says; counts how many ran at once."""

    def __init__(self, peers, late=(), left=None, hold=0.0):
        super().__init__(peers)
        self.late, self.left, self.hold = set(late), left, hold
        self.now, self.most, self.guard = {}, {}, threading.Lock()

    def __call__(self, argv, timeout, cwd):
        name = argv[3]
        with self.guard:
            for k in (name, "all"):
                self.now[k] = self.now.get(k, 0) + 1
                self.most[k] = max(self.most.get(k, 0), self.now[k])
        try:
            time.sleep(self.hold)
            res = super().__call__(argv, timeout, cwd)
            with self.guard:
                if argv[4] == "card" and (argv[-1] in self.late or (self.left or 0) > 0):
                    self.left = None if self.left is None else self.left - 1
                    return ad.Run("", "", -9, True)
            return res
        finally:
            with self.guard:
                for k in (name, "all"):
                    self.now[k] -= 1

    def looked(self):
        return [c[-1] for c in self.calls if c[1] == "card"]


def many(n):
    return [{"id": f"p-{i:02d}"} for i in range(n)]


def test_a_failed_look_is_due_again_after_a_minute_a_good_one_after_five(root, clock):
    peer(root, "bad")
    peer(root, "good")
    seen = []

    def fetch(url):
        seen.append(url.split("//")[1].split(".")[0])
        if "bad" in url:
            raise OSError("gone")
        return {}
    d = directory(root, clock, fetch=fetch)
    d.build()
    clock.skip(seconds=ad.FAIL_TTL_S - 1)
    d.build()
    assert sorted(seen) == ["bad", "good"], "nothing is due yet"
    clock.skip(seconds=1)
    d.build()
    assert seen[2:] == ["bad"]
    clock.skip(seconds=ad.CARD_TTL_S - ad.FAIL_TTL_S)
    d.build()
    assert sorted(seen[3:]) == ["bad", "good"]


def test_a_source_that_failed_is_asked_again_after_a_minute(root, clock):
    broker(root, "relay")
    client = Client({"relay": [{"id": "peer-b"}]})
    client.down.add("relay")
    d = directory(root, clock, client)
    assert d.build()["entries"] == []
    client.down.clear()
    clock.skip(seconds=ad.FAIL_TTL_S)
    assert set(by_key(d.build())) == {"relay/peer-b"}


def test_a_question_does_not_wait_for_a_broker_that_just_failed(root, clock):
    broker(root, "relay")
    client = Client({"relay": [{"id": "peer-b"}]})
    d = directory(root, clock, client)
    d.build()
    client.down.add("relay")
    clock.skip(seconds=ad.PEERS_TTL_S)
    d.build()
    before = client.count("peers")
    clock.skip(seconds=ad.FAIL_TTL_S)
    assert set(by_key(d.build("stale", cards=False))) == {"relay/peer-b"} and client.count("peers") == before


@pytest.mark.parametrize("error, tries", [(TimeoutError(), 2), (OSError("gone"), 1), (ConnectionRefusedError(), 1)])
def test_only_a_timeout_gets_a_second_try_at_once(root, clock, error, tries):
    peer(root, "peer-a")
    left = [error]
    seen = []

    def fetch(url):
        seen.append(url)
        if left:
            raise left.pop()
        return {}
    state = directory(root, clock, fetch=fetch).build()["entries"][0]["state"]
    assert len(seen) == tries and state["kind"] == ("card" if tries == 2 else "unreachable")


def test_a_second_timeout_is_a_failure_and_no_third_try(root, clock):
    peer(root, "peer-a")
    seen = []

    def fetch(url):
        seen.append(url)
        raise TimeoutError
    e = directory(root, clock, fetch=fetch).build()["entries"][0]
    assert len(seen) == 2 and (e["state"]["kind"], e["state"]["error"]) == ("unreachable", "timeout")


def test_a_cold_start_that_times_out_once_ends_with_every_card_read(root, clock):
    broker(root, "relay")
    client = Slow({"relay": many(10)}, left=ad.PER_WAY)
    out = directory(root, clock, client).build()
    assert {e["state"]["kind"] for e in out["entries"]} == {"card"}
    assert len(client.looked()) == 10 + ad.PER_WAY


def test_a_dead_broker_is_left_alone_after_the_second_try_and_the_others_come_first_next_time(root, clock):
    broker(root, "relay")
    names = [p["id"] for p in many(10)]
    client = Slow({"relay": many(10)}, late=names)
    d = directory(root, clock, client)
    out = d.build()
    assert len(client.looked()) == ad.PER_WAY + 1, "nothing piles up behind a broker that does not answer"
    kinds = {e["id"]: e["state"]["kind"] for e in out["entries"]}
    assert [n for n in names if kinds[n] == "unreachable"] == names[:ad.PER_WAY]
    assert kinds["p-09"] == "unknown", "who was not looked at is not called unreachable"
    client.late.clear()
    client.calls.clear()
    clock.skip(seconds=ad.FAIL_TTL_S)
    assert {e["state"]["kind"] for e in d.build()["entries"]} == {"card"}
    # PER_WAY run at once, so only the batches have an order, not the looks within one
    looked, n = client.looked(), ad.PER_WAY
    expected = names[n:] + names[:n]
    assert [set(looked[i:i + n]) for i in range(0, len(looked), n)] == \
        [set(expected[i:i + n]) for i in range(0, len(expected), n)], "who had no turn comes first"


def test_one_dead_peer_behind_a_living_broker_stops_nobody(root, clock):
    broker(root, "relay")
    out = directory(root, clock, Slow({"relay": many(8)}, late=["p-00"])).build()
    assert [e["id"] for e in out["entries"] if e["state"]["kind"] != "card"] == ["p-00"]


def test_many_dead_peers_behind_a_living_broker_get_few_second_tries(root, clock):
    broker(root, "relay")
    late = [f"p-{i:02d}" for i in range(12) if i % 3]
    client = Slow({"relay": many(12)}, late=late)
    out = directory(root, clock, client).build()
    assert len(client.looked()) == 12 + ad.PER_WAY
    assert {e["id"] for e in out["entries"] if e["state"]["kind"] == "unreachable"} == set(late)


def test_few_clients_at_once_and_a_direct_card_waits_for_none(root, clock):
    for name in ("relay", "other", "third"):
        broker(root, name)
    for i in range(ad.WORKERS):
        peer(root, f"peer-{i}")
    client = Slow({n: many(6) for n in ("relay", "other", "third")}, hold=0.03)
    all_read, waited, reading, guard = threading.Event(), [], [], threading.Lock()

    def fetch(url):                        # as many direct cards at once as clients may run, beside the clients
        with guard:
            reading.append(url)
            if len(reading) == ad.WORKERS:
                all_read.set()
        waited.append(all_read.wait(5))
        return {}

    def run(argv, timeout, cwd):
        if argv[4] == "card":              # no client gives its place free before that
            waited.append(all_read.wait(5))
        return client(argv, timeout, cwd)
    directory(root, clock, run, fetch=fetch).build()
    assert client.most["relay"] <= ad.PER_WAY and client.most["all"] <= ad.WORKERS
    assert len(client.looked()) == 18 and all(waited)


def test_many_dead_direct_peers_hold_up_no_broker(root, clock):
    for i in range(ad.WORKERS + 4):
        peer(root, f"dead-{i}")
    broker(root, "relay")
    client = Slow({"relay": many(1)})
    read, waited = threading.Event(), []

    def fetch(url):                        # no direct card comes back before the broker's was read
        waited.append(read.wait(10))
        raise OSError("gone")

    def run(argv, timeout, cwd):
        res = client(argv, timeout, cwd)
        if argv[4] == "card":
            read.set()
        return res
    directory(root, clock, run, fetch=fetch).build()
    assert client.looked() == ["p-00"] and all(waited)


def test_a_clock_that_was_set_back_asks_now(root, clock):
    peer(root, "peer-a")
    d = directory(root, clock)
    d.build()
    clock.skip(hours=-2)
    assert d.build("cached")["next_due_at"] == "2026-12-01T10:00:00.000Z"


def test_no_look_starts_after_the_limit_and_the_rest_stays_due(root, clock, monkeypatch):
    """The time of a call is counted, not waited for: every card takes as long as the whole call may."""
    broker(root, "relay")
    client, passed = Client({"relay": many(9)}), []

    class Ticks:
        monotonic = staticmethod(lambda: len(passed) * ad.LOOKS_START_S)

    def run(argv, timeout, cwd):
        res = client(argv, timeout, cwd)
        if argv[4] == "card":
            passed.append(1)
        return res
    monkeypatch.setattr(ad, "time", Ticks)
    d = directory(root, clock, run)
    out = d.build()
    left = [e["id"] for e in out["entries"] if e["state"]["kind"] == "unknown"]
    assert len(left) >= 9 - ad.PER_WAY and out["next_due_at"] <= out["at"]
    client.calls.clear()
    monkeypatch.setattr(Ticks, "monotonic", staticmethod(lambda: 0.0))
    d.build()
    assert sorted(c[-1] for c in client.calls if c[1] == "card") == left


def test_the_directory_says_when_something_is_due_again(root, clock):
    peer(root, "good")
    d = directory(root, clock)
    assert d.build("cached")["next_due_at"] == "2026-12-01T12:00:00.000Z", "never looked: now"
    assert d.build()["next_due_at"] == "2026-12-01T12:05:00.000Z"
    peer(root, "bad")
    d.fetch = lambda url: (_ for _ in ()).throw(OSError("gone"))
    assert d.build()["next_due_at"] == "2026-12-01T12:01:00.000Z"
    assert directory(root / "nobody", clock).build("cached")["next_due_at"] is None


# ---------------------------------------------------------- yours, and the same one twice

def test_a_peer_file_can_say_that_the_agent_is_yours(root, clock):
    peer(root, "mine", own=True)
    peer(root, "theirs")
    peer(root, "not-mine", own=False)
    peer(root, "odd", own="yes")
    out = directory(root, clock).build()
    assert {e["id"]: e["group"] for e in out["entries"]} == {"mine": "own", "theirs": "others", "not-mine": "others", "odd": "others"}
    assert len(out["warnings"]) == 1 and "odd.yaml" in out["warnings"][0]


def test_own_holds_for_the_whole_row_whichever_file_says_it(root, clock):
    peer(root, "mine", own=True, also=["relay/m"])
    peer(root, "second", also=["direct/third"])
    peer(root, "third", own=True)
    broker(root, "relay")
    out = directory(root, clock, Client({"relay": [{"id": "m"}, {"id": "x"}]})).build()
    assert {e["key"]: e["group"] for e in out["entries"]} == {"direct/mine": "own", "direct/second": "own", "relay/x": "others"}


SAME = "https://agent.example.com/.well-known/agent-card.json"


def signed(ref):
    return {"card_url": SAME, "auth": "bearer", "credential_ref": ref}


def test_two_files_with_one_card_url_are_one_row_and_the_credential_goes_first(root, clock):
    peer(root, "a-plain", card_url=SAME)
    peer(root, "b-signed", **signed("keychain://b"))
    seen = []
    out = directory(root, clock, fetch=lambda url: seen.append(url) or {}).build()
    assert [e["key"] for e in out["entries"]] == ["direct/b-signed"]
    assert [r["key"] for r in out["entries"][0]["routes"]] == ["direct/b-signed", "direct/a-plain"]
    assert out["warnings"] == [] and seen == [SAME], "one card, read once"
    assert {r["state"]["kind"] for r in out["entries"][0]["routes"]} == {"card"}


def test_one_card_url_with_two_credentials_is_said(root, clock):
    peer(root, "a", **signed("keychain://a"))
    peer(root, "b", **signed("keychain://b"))
    out = directory(root, clock).build()
    assert [e["key"] for e in out["entries"]] == ["direct/a"] and len(out["warnings"]) == 1
    assert "keychain" not in out["warnings"][0]
    peer(root, "b", **signed("keychain://a"))
    assert directory(root, clock).build()["warnings"] == [], "the same credential twice leaves nothing open"


def test_one_card_url_with_two_environments_is_merged_with_nothing(root, clock):
    peer(root, "a", card_url=SAME, environment="prod")
    peer(root, "b", card_url=SAME, environment="test")
    out = directory(root, clock).build()
    assert {e["key"]: e["environment"] for e in out["entries"]} == {"direct/a": "prod", "direct/b": "test"}
    assert len(out["warnings"]) == 1


def test_an_environment_one_of_the_files_names_holds_for_the_agent(root, clock):
    peer(root, "a", **signed("keychain://a"))
    peer(root, "b", card_url=SAME, environment="test")
    e = directory(root, clock).build()["entries"][0]
    assert e["key"] == "direct/a" and e["environment"] == "test", "a test system never looks like a real one"
    assert {r["environment"] for r in e["routes"]} == {"test"}


def test_claims_on_either_file_reach_the_one_row(root, clock):
    peer(root, "a", **signed("keychain://a"))
    peer(root, "b", card_url=SAME, also=["relay/x"])
    broker(root, "relay")
    instance(root, "studio", a2a=["direct/b"])
    out = directory(root, clock, Client({"relay": [{"id": "x"}]})).build()
    assert len(out["entries"]) == 1 and out["warnings"] == []
    e = out["entries"][0]
    assert (e["id"], e["group"], e["key"]) == ("studio", "own", "direct/a")
    assert [r["key"] for r in e["routes"]] == ["direct/a", "direct/b", "relay/x"]


def test_two_instances_at_one_address_are_a_contradiction(root, clock):
    peer(root, "a", card_url=SAME)
    peer(root, "b", card_url=SAME)
    instance(root, "one", a2a=["direct/a"])
    instance(root, "two", a2a=["direct/b"])
    out = directory(root, clock).build()
    assert {e["id"]: e["can_ask"] for e in out["entries"]} == {"one": False, "two": False, "a": True} and out["warnings"]


# ------------------------------------------------------------------ the route a question takes

def two_ways(root, **first):
    peer(root, "peer-a", also=["relay/a"], **first)
    broker(root, "relay")
    return Client({"relay": [{"id": "a"}]})


def test_the_first_route_that_answered_is_taken_and_the_row_keeps_its_key(root, clock):
    down = {"on": True}

    def fetch(url):
        if down["on"]:
            raise OSError("gone")
        return {}
    client = two_ways(root)
    d = directory(root, clock, client, fetch=fetch)
    e = d.build()["entries"][0]
    assert (e["key"], e["route"], e["state"]["kind"]) == ("direct/peer-a", "relay/a", "card")
    assert [(r["key"], r["state"]["kind"]) for r in e["routes"]] == [("direct/peer-a", "unreachable"), ("relay/a", "card")]
    assert d.build("cached")["entries"][0]["route"] == "relay/a"
    down["on"] = False
    clock.skip(seconds=ad.FAIL_TTL_S)
    assert d.build()["entries"][0]["route"] == "direct/peer-a"
    down["on"] = True
    client.down.add("relay")
    clock.skip(seconds=ad.CARD_TTL_S)
    e = d.build()["entries"][0]
    assert (e["route"], e["state"]["kind"]) == ("direct/peer-a", "unreachable"), "none answers: the first one"


def test_no_route_was_looked_at_yet_the_first_one(root, clock):
    d = directory(root, clock, two_ways(root))
    d.build("stale", cards=False)
    e = d.build("cached")["entries"][0]
    assert (e["route"], e["state"]["kind"]) == ("direct/peer-a", "unknown")


@pytest.mark.parametrize("first, second, taken", [
    ({}, "test", "direct/peer-a"), ({"environment": "test"}, "prod", "direct/peer-a"), ({"environment": "dev"}, "test", "relay/a")])
def test_a_dead_route_is_never_replaced_across_test_and_real(root, clock, first, second, taken):
    client = two_ways(root, **first)
    broker(root, "relay", environment=second)

    def fetch(url):
        raise OSError("gone")
    assert directory(root, clock, client, fetch=fetch).build()["entries"][0]["route"] == taken


def test_a_row_without_an_address_has_no_route(root, clock):
    instance(root, "studio")
    assert directory(root, clock).build()["entries"][0]["route"] is None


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
        jsonschema.validate({**base, "own": True}, schema)
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({**base, "own": "yes"}, schema)
        jsonschema.validate({**base, "environment": "test"}, schema)
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({**base, "environment": "staging"}, schema)


def test_a_source_can_say_that_a_peer_is_yours(root, clock):
    """Your own Bridge behind a broker needs no peer file: its client names it. Only a real true counts."""
    broker(root, "relay")
    client = Client({"relay": [{"id": "me", "own": True}, {"id": "peer-b"}, {"id": "odd", "own": "yes"}]})
    d = directory(root, clock, client)
    want = {"relay/me": "own", "relay/peer-b": "others", "relay/odd": "others"}
    assert {k: e["group"] for k, e in by_key(d.build()).items()} == want
    assert {k: e["group"] for k, e in by_key(d.build("cached")).items()} == want, "the cache keeps it"
