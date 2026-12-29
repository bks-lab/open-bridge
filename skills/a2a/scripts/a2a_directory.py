#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""a2a_directory: who this Bridge can address over A2A, and what is really known about each.

Four places name another Bridge or agent: ``infra/a2a-peers/`` (reached directly),
``infra/a2a-brokers/`` and ``cockpit.a2a_sources`` (reached through a client script) and
``infra/instances/`` (your own other Bridges, often without an address). This module reads
them into one list. It never says "online": a row carries what was seen and when.

A route is ``<way>/<id>``: ``direct/peer-a`` for a peer file, ``<broker>/peer-a`` through a
broker, so the same id on two brokers stays two routes. Two routes become one row only on
declared evidence: ``a2a: [<route>, ...]`` in an instance file, ``also: [<route>, ...]`` in a
peer file, or two peer files with the same ``card_url``. Similar names are never merged, and a
contradicting claim merges nothing. ``route`` of a row is the way a question should take: the first
one whose last look succeeded. Whoever asks names a route, and exactly that one is used.

Agent sessions on this machine are not here on purpose: they have no route, so no round can
name one. Used by ``a2a_round.py``; shapes and limits: ``references/rounds.md``.

Stdlib plus PyYAML. Whatever a client or a card says is untrusted data: cut, cleaned, quoted.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, NamedTuple

import a2a
import a2a_journal as aj

try:  # one writer at a time across processes, as in a2a_journal.py
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None
try:  # the same on Windows
    import msvcrt
except ImportError:
    msvcrt = None

DIRECT = "direct"            # the way to a peer file; no broker may take the name
INSTANCE = "instance"        # the prefix of a row without a route; no way to ask it
RESERVED = (DIRECT, INSTANCE, "instances")
STATE_DIR = Path(".bridge")
CACHE_FILE = "a2a-directory.json"
PEERS_TTL_S = 300
CARD_TTL_S = 300
FAIL_TTL_S = 60              # what failed is looked at again sooner
LIST_TIMEOUT_S = 20
CARD_TIMEOUT_S = 10
CARD_MAX_BYTES = 256 * 1024
MAX_PEERS = 200              # per source
WORKERS = 6                  # client processes at once, and direct cards beside them
PER_WAY = 3                  # of them through one broker: with six at once each took 2.5 times as long to start
LOOKS_START_S = 80           # no look starts later than this in one call; what had no turn stays due
SUMMARY_MAX, OWNER_MAX, ERROR_MAX = 300, 80, 300
ENVIRONMENTS = ("prod", "test", "dev")

# The checks of scripts/lib/bridge_cockpit/config.py (a2a_sources_of, a2a_brokers_of), repeated because
# a skill does not import the cockpit; test_both_readers_of_the_source_files_agree holds them together.
SOURCE_NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
SOURCE_SCRIPT_RE = re.compile(r"skills/[a-z0-9][a-z0-9-]{0,63}/scripts/[a-z0-9_][a-z0-9_-]{0,63}\.py")
MAX_SOURCES, MAX_BROKERS = 4, 8
PEER_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
KEY_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}/[a-z0-9][a-z0-9-]{0,63}")
# control characters, and those that turn the reading direction of what stands beside them
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


# ------------------------------------------------------------------ small tools

def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(when: datetime) -> str:
    return aj._iso(when)


def age_s(value: Any, now: datetime) -> float | None:
    """Seconds since an ISO time, or None when it is missing or unreadable."""
    try:
        return (now - aj.parse_ts(value)).total_seconds() if value else None
    except (ValueError, TypeError):
        return None


def clean(value: Any, cap: int) -> tuple[str, bool]:
    """Foreign text as (text, was it cut): no control characters, no lone surrogates, at most `cap`."""
    text = value if isinstance(value, str) else ""
    text = _CONTROL.sub("", text.replace("\r\n", "\n")).encode("utf-8", "replace").decode("utf-8").strip()
    return text[:cap], len(text) > cap


def last_json(text: str) -> Any:
    """The last line of a client's output that is JSON, or None (the contract of docs/a2a-brokers.md)."""
    for line in reversed((text or "").strip().splitlines()):
        try:
            return json.loads(line)
        except (ValueError, RecursionError):
            continue
    return None


def last_line(*texts: str) -> str:
    """The last non-empty line of the first text that has one, cleaned: a client's reason for failing."""
    for text in texts:
        lines = [x for x in (text or "").strip().splitlines() if x.strip()]
        if lines:
            return clean(lines[-1], ERROR_MAX)[0]
    return ""


_THREADS: dict[str, threading.Lock] = {}


def can_lock() -> bool:
    """Can this system keep two processes off one file? Without that no round is sent."""
    return fcntl is not None or msvcrt is not None


@contextmanager
def locked(path: Path):
    """Hold an exclusive lock on `path`: across threads always, across processes with flock or, on
    Windows, a locked byte. Not re-entrant, and never held during a network call."""
    with _THREADS.setdefault(str(path), threading.Lock()):
        if not can_lock():
            yield
            return
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_EX)       # closing the descriptor releases it
                yield
                return
            while True:
                try:
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.02)
            try:
                yield
            finally:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        finally:
            os.close(fd)


def write_json(path: Path, data: Any) -> None:
    """Replace `path` in one step, mode 0600, on the disk before the name changes."""
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


# --------------------------------------------------------------- running a client

class Run(NamedTuple):
    out: str
    err: str
    code: int
    timed_out: bool = False


class NotStarted(Exception):
    """The client process could not be started, so nothing it would have sent has left."""


def run_client(argv: list[str], timeout: float, cwd: Path) -> Run:
    """Run one client script without a terminal, in its own process group; ended after `timeout` seconds.

    Its own group, so a stop of the caller does not cut a question in half: the client finishes and
    leaves its trace in the journal, from which the round is settled later. A token in this process
    belongs to one peer; every client resolves its own.
    """
    env = {**{k: v for k, v in os.environ.items() if k != a2a.TOKEN_ENV}, "PYTHONIOENCODING": "utf-8"}
    try:
        p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             cwd=str(cwd), env=env, start_new_session=True)
    except (OSError, ValueError) as exc:
        raise NotStarted(exc.__class__.__name__) from exc
    timed_out = False
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (OSError, AttributeError):
            p.kill()
        try:
            out, err = p.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            out, err = b"", b""
    return Run(out.decode("utf-8", "replace"), err.decode("utf-8", "replace"),
               p.returncode if p.returncode is not None else -1, timed_out)


def fetch_card(url: str) -> dict:
    """GET one agent card within CARD_TIMEOUT_S in all, however slowly it drips.

    A socket timeout starts anew with every byte, so the read runs on a thread that is left behind at the limit.
    """
    box: dict[str, Any] = {}

    def work() -> None:
        try:
            box["card"] = _read_card(url)
        except Exception as exc:  # noqa: BLE001, handed to the caller below
            box["error"] = exc

    t = threading.Thread(target=work, name="a2a-card", daemon=True)
    t.start()
    t.join(CARD_TIMEOUT_S)
    if "error" in box:
        raise box["error"]
    if "card" not in box:
        raise TimeoutError
    return box["card"]


def _read_card(url: str) -> dict:
    """At most CARD_MAX_BYTES; an https card is never taken from plain http."""
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "open-bridge-a2a/1"})
    with a2a._open(req, CARD_TIMEOUT_S) as resp:
        if url.startswith("https://") and not str(resp.geturl()).startswith("https://"):
            raise a2a.A2AError("the card redirects to plain http")
        raw = resp.read(CARD_MAX_BYTES + 1)
    if len(raw) > CARD_MAX_BYTES:
        raise a2a.A2AError("the card is too large")
    card = json.loads(raw.decode("utf-8"))
    if not isinstance(card, dict):
        raise a2a.A2AError("the card is not a JSON object")
    return card


# ------------------------------------------------------------------ the registries

def _load_yaml(path: Path) -> Any:
    return a2a._yaml().safe_load(path.read_text("utf-8"))


def _files(folder: Path) -> list[Path]:
    return [f for f in sorted(folder.glob("*.yaml")) if not f.name.startswith("_")] if folder.is_dir() else []


def _mapping(path: Path, where: str) -> dict:
    """One registry file, or ValueError with a reason that quotes nothing of its content."""
    try:
        data = _load_yaml(path)
    except Exception as exc:  # yaml, encoding and OS errors all mean the same here
        raise ValueError(f"{where}: not readable ({exc.__class__.__name__})") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{where}: must be a mapping")
    return data


def read_config(root: Path) -> dict:
    path = root / "bridge-config.yaml"
    try:
        data = _load_yaml(path) if path.is_file() else {}
    except Exception:  # noqa: BLE001, a broken config names no sources; other checks report it
        return {}
    return data if isinstance(data, dict) else {}


def read_sources(root: Path, config: dict) -> tuple[list[dict], list[dict]]:
    """(usable sources, broken ones as {name, error}): cockpit.a2a_sources first, then every broker file.

    A usable source is {name, script, args, environment}; its script exists under skills/.
    """
    good: list[dict] = []
    broken: list[dict] = []
    block = config.get("cockpit") if isinstance(config.get("cockpit"), dict) else {}
    listed = block.get("a2a_sources")
    if listed is not None and not isinstance(listed, list):
        broken.append({"name": "a2a_sources", "error": "cockpit.a2a_sources: must be a list"})
        listed = []
    seen: set[str] = set()
    for i, entry in enumerate(listed or []):
        at = f"cockpit.a2a_sources[{i}]"
        name = entry.get("name") if isinstance(entry, dict) else None
        script = entry.get("script") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not SOURCE_NAME_RE.fullmatch(name) or name in seen:
            broken.append({"name": at, "error": f"{at}: the name is missing, no short lower-case name, or repeats"})
        elif (why := _bad_script(root, script)):
            broken.append({"name": name, "error": f"{at}: script {why}"})
        elif len(seen) >= MAX_SOURCES:
            broken.append({"name": name, "error": f"{at}: more than {MAX_SOURCES} sources"})
        else:
            seen.add(name)
            good.append({"name": name, "script": script, "args": (), "environment": None})
    brokers = 0
    for path in _files(root / "infra" / "a2a-brokers"):
        at = f"infra/a2a-brokers/{path.name}"
        label = clean(path.stem, 64)[0]
        try:
            entry = _mapping(path, at)
        except ValueError as exc:
            broken.append({"name": label, "error": str(exc)})
            continue
        name = entry.get("name")
        if not isinstance(name, str) or not SOURCE_NAME_RE.fullmatch(name) or name != path.stem:
            broken.append({"name": label, "error": f"{at}: the name is no short lower-case name or not the filename"})
        elif name in seen:
            broken.append({"name": label, "error": f"{at}: cockpit.a2a_sources already has this name"})
        elif (why := _bad_script(root, entry.get("client"))):
            broken.append({"name": label, "error": f"{at}: client {why}"})
        elif brokers >= MAX_BROKERS:
            broken.append({"name": label, "error": f"{at}: more than {MAX_BROKERS} brokers"})
        else:
            brokers += 1
            env = entry.get("environment")
            good.append({"name": name, "script": entry["client"], "args": ("--broker", name),
                         "environment": env if env in ENVIRONMENTS else "prod"})
    for s in [s for s in good if s["name"] in RESERVED]:
        good.remove(s)
        broken.append({"name": s["name"], "error": f"the name {s['name']} is reserved; rename the source"})
    return good, broken


def _bad_script(root: Path, script: Any) -> str | None:
    if not isinstance(script, str) or not SOURCE_SCRIPT_RE.fullmatch(script):
        return "is not skills/<skill>/scripts/<name>.py"
    return None if (root / script).is_file() else "does not exist"


def read_peers(root: Path) -> tuple[dict[str, dict], list[str]]:
    """The peer files that a2a.py would accept, by id, and one reason per file left out."""
    found, broken = a2a.read_peers(root)
    good = {name: data for name, data in found.items() if PEER_RE.fullmatch(name)}
    errors = [*broken.values(), *(f"infra/a2a-peers/{name}.yaml: the name is too long" for name in found if name not in good)]
    return good, [clean(e, ERROR_MAX)[0] for e in errors]


def read_instances(root: Path) -> tuple[list[dict], list[str]]:
    """Your other Bridges (sibling or downstream, not archived), from their registry files only."""
    good, errors = [], []
    for path in _files(root / "infra" / "instances"):
        at = f"infra/instances/{clean(path.name, 80)[0]}"
        try:
            data = _mapping(path, at)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if data.get("relationship") not in ("sibling", "downstream") or data.get("status") == "archived":
            continue
        if data.get("name") != path.stem or not PEER_RE.fullmatch(path.stem):
            errors.append(f"{at}: the name is no slug or not the filename")
            continue
        good.append(data)
    return good, errors


# ------------------------------------------------------------------------ merging

def _keys(value: Any, where: str, warnings: list[str]) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        warnings.append(f"{where}: must be a list of <route>/<id>; ignored")
        return []
    out = []
    for item in value:
        if not isinstance(item, str) or not KEY_RE.fullmatch(item):
            warnings.append(f"{where}: an item is not <route>/<id>; ignored")
        elif item not in out:
            out.append(item)
    return out


def _single_claims(claims: dict[str, list[str]], what: str, warnings: list[str]) -> dict[str, list[str]]:
    """The claims without every route that two claimants want: neither gets it."""
    count: dict[str, list[str]] = {}
    for who, keys in claims.items():
        for key in keys:
            count.setdefault(key, []).append(who)
    for key, whos in count.items():
        if len(whos) > 1:
            warnings.append(f"{key} is claimed by {what} {' and '.join(sorted(whos))}; merged with none of them")
    return {who: [k for k in keys if len(count[k]) == 1] for who, keys in claims.items()}


def same_address(peers: dict[str, dict], warnings: list[str]) -> dict[str, str]:
    """Peer files with one card_url are one agent: {the route of each further file: the one that stands for them}.

    The file with a credential stands for the others. Files that name different environments are left apart.
    """
    by_url: dict[str, list[str]] = {}
    for pid, p in peers.items():
        by_url.setdefault(p["card_url"], []).append(pid)
    out: dict[str, str] = {}
    for pids in [x for x in by_url.values() if len(x) > 1]:
        who = f"the peers {' and '.join(pids)} have the same card_url"
        if len({peers[p]["environment"] for p in pids if peers[p].get("environment") in ENVIRONMENTS}) > 1:
            warnings.append(f"{who} and different environments; merged with none of them")
            continue
        signed = [p for p in pids if peers[p].get("auth") == "bearer"]
        first = (signed or pids)[0]
        if len({peers[p]["credential_ref"] for p in signed}) > 1:
            warnings.append(f"{who} and different credentials; a question goes out as {first}")
        out.update({f"{DIRECT}/{p}": f"{DIRECT}/{first}" for p in pids if p != first})
    return out


def _component(start: str, edges: dict[str, list[str]]) -> set[str]:
    seen, todo = {start}, [start]
    while todo:
        for other in edges.get(todo.pop(), []):
            if other not in seen:
                seen.add(other)
                todo.append(other)
    return seen


def merge(routes: dict[str, dict], addresses: dict[str, list[str]], also: dict[str, list[str]],
          warnings: list[str]) -> tuple[dict[str, list[str]], list[list[str]]]:
    """Which routes lead to the same Bridge: ({instance: its routes}, [the routes of each other row]).

    `addresses` are the routes an instance file declares, `also` those a peer file declares for itself.
    The first route of a row gives it its key.
    """
    addresses = _single_claims(addresses, "the instances", warnings)
    also = {who: [k for k in keys if k != who] for who, keys in also.items()}
    also = _single_claims(also, "the peers", warnings)
    for claims, field in ((addresses, "a2a"), (also, "also")):
        for who, keys in claims.items():
            for key in [k for k in keys if k not in routes]:
                warnings.append(f"{who}: {field} names {key}, which no source lists")
                keys.remove(key)
    owner = {key: inst for inst, keys in addresses.items() for key in keys}

    def edges() -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        groups = [[who, *keys] for who, keys in also.items()] + list(addresses.values())
        for group in groups:
            for key in group[1:]:
                out.setdefault(group[0], []).append(key)
                out.setdefault(key, []).append(group[0])
        return out

    for key in list(owner):
        comp = _component(key, edges())
        names = sorted({owner[k] for k in comp if k in owner})
        if len(names) > 1:
            warnings.append(f"also joins the instances {' and '.join(names)}; ignored for them")
            for who in comp:
                also.pop(who, None)

    links, used = edges(), set()
    claimed = {k for keys in also.values() for k in keys}

    def walk(first: list[str]) -> list[str]:
        order = list(first)
        for key in order:                     # grows while it is read: a claimed route may claim more
            order += [k for k in also.get(key, []) if k not in order]
        comp = set().union(*(_component(k, links) for k in first)) if first else set()
        rest = sorted((k for k in comp if k not in order), key=lambda k: (k in claimed, list(routes).index(k)))
        used.update(order, rest)
        return order + rest

    own = {inst: walk(keys) for inst, keys in addresses.items()}
    others = [walk([key]) for key in sorted(routes, key=lambda k: k in claimed) if key not in used]
    return own, others


# ---------------------------------------------------------------------- directory

class Look(NamedTuple):
    """One look at a source or a card: who, through what (DIRECT: read here, no client), what is known, how."""
    key: str
    way: str
    old: dict | None
    work: Callable[[], dict]


class Directory:
    """The directory of one Bridge. `now`, `run` and `fetch` are replaced in tests."""

    def __init__(self, root: Path, *, now=utcnow, run=run_client, fetch=fetch_card) -> None:
        self.root = Path(root)
        self.now, self.run, self.fetch = now, run, fetch
        self.path = self.root / STATE_DIR / CACHE_FILE
        self.lock = self.root / STATE_DIR / ".a2a-directory.lock"

    # ........................................................ how a route is called

    def prefix(self, way: str) -> list[str] | None:
        """The command in front of a verb for one way, read from the files now; None when it is gone."""
        if way == DIRECT:
            return [sys.executable, str(Path(__file__).resolve().parent / "a2a.py")]
        for s in read_sources(self.root, read_config(self.root))[0]:
            if s["name"] == way:
                return self._prefix(s)
        return None

    def _prefix(self, source: dict) -> list[str]:
        return [sys.executable, str(self.root / source["script"]), *source["args"]]

    # ....................................................................... cache

    def _cache(self) -> dict:
        try:
            data = json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError, RecursionError):
            data = {}
        data = data if isinstance(data, dict) and data.get("v") == 1 else {}
        return {"v": 1, **{part: {k: v for k, v in (data.get(part) or {}).items() if isinstance(v, dict)}
                           if isinstance(data.get(part), dict) else {} for part in ("sources", "cards")}}

    def _save(self, part: str, fresh: dict, keep: set) -> dict:
        """Put `fresh` into one part of the cache, drop what is no longer declared; returns the cache."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with locked(self.lock):
            cache = self._cache()
            cache[part] = {k: v for k, v in {**cache[part], **fresh}.items() if k in keep}
            write_json(self.path, cache)
        return cache

    def _due(self, entry: dict | None, ttl: float, force: bool) -> bool:
        age = age_s((entry or {}).get("checked_at"), self.now())
        return force or age is None or not 0 <= age < ttl

    def _due_at(self, entry: dict | None, ttl: float) -> str:
        """When a call looks at this again: now when nobody ever did, or the clock stood later then."""
        age = age_s((entry or {}).get("checked_at"), self.now())
        return iso(self.now() + timedelta(seconds=0 if age is None or age < 0 else _ttl(entry, ttl) - age))

    def _checked(self, old: dict | None, work) -> dict:
        """One look at a source or a card: the new entry, or the last good one with the error beside it."""
        at = iso(self.now())
        try:
            return {**work(), "at": at, "checked_at": at, "error": None}
        except Exception as exc:  # noqa: BLE001, whatever broke is a state to show, never a crash
            text = str(exc) if isinstance(exc, (a2a.A2AError, NotStarted)) else a2a.error_class(exc)
            if isinstance(exc, urllib.error.HTTPError):
                text = f"HTTP {exc.code}"
            return {**(old or {}), "at": (old or {}).get("at"), "checked_at": at,
                    "error": clean(text, ERROR_MAX)[0] or exc.__class__.__name__}

    def _call(self, prefix: list[str], *rest: str) -> dict:
        res = self.run([*prefix, *rest], LIST_TIMEOUT_S, self.root)
        data = last_json(res.out)
        if res.timed_out or not isinstance(data, dict):
            raise a2a.A2AError("timeout" if res.timed_out else last_line(res.err, res.out) or "no answer")
        return data

    def _list(self, source: dict) -> dict:
        listed = self._call(self._prefix(source), "peers", "--json").get("peers")
        if not isinstance(listed, list):
            raise a2a.A2AError("the client lists no peers")
        found: dict[str, dict] = {}
        for p in listed:
            pid = p.get("id") if isinstance(p, dict) else None
            if isinstance(pid, str) and PEER_RE.fullmatch(pid) and pid not in found and len(found) < MAX_PEERS:
                found[pid] = {"id": pid, "summary": clean(p.get("summary"), SUMMARY_MAX)[0],
                              "owner": clean(p.get("owner"), OWNER_MAX)[0], "own": p.get("own") is True}
        return {"peers": list(found.values())}

    def _card(self, route: dict) -> dict:
        """Read the card only to know that it can be read; none of its words are kept."""
        if route["kind"] == "peer":
            self.fetch(route["url"])
        elif not isinstance(self._call(route["prefix"], "card", "--json", route["id"]).get("card"), dict):
            raise a2a.A2AError("the client returned no card")
        return {}

    def _look(self, looks: list[Look], until: float, again: bool = True) -> dict[str, dict]:
        """Do these looks and return {key: new entry}; what had no turn before `until` is not in it.

        Direct cards wait for no client. Through one broker PER_WAY run at a time, the longest unseen first.
        A timeout gets a second try at once, alone, and PER_WAY of them are enough for one broker. When one
        fails too and nothing came through this broker yet, the rest is left for the next call: nothing piles
        up behind a broker that is gone, and who was not looked at is not called unreachable.
        """
        out: dict[str, dict] = {}
        slots = threading.Semaphore(WORKERS)

        def one(look: Look) -> bool:
            """Look once; True when it ended in a timeout."""
            with nullcontext() if look.way == DIRECT else slots:
                if time.monotonic() >= until:
                    return False
                entry = out[look.key] = self._checked(out.get(look.key) or look.old, look.work)
            return entry["error"] == "timeout"

        def through(looks: list[Look]) -> None:
            spare = PER_WAY if again else 0
            with ThreadPoolExecutor(max_workers=PER_WAY) as pool:
                for i in range(0, len(looks), PER_WAY):
                    batch = looks[i:i + PER_WAY]
                    late = [look for look, timed_out in zip(batch, pool.map(one, batch)) if timed_out]
                    late, spare = late[:spare], max(0, spare - len(late))
                    for look in late:
                        if one(look) and all(out[x.key]["error"] == "timeout" for x in looks if x.key in out):
                            return

        ways: dict[str, list[Look]] = {}
        for look in sorted(looks, key=lambda x: (x.old or {}).get("checked_at") or ""):
            ways.setdefault(f"{DIRECT}/{look.key}" if look.way == DIRECT else look.way, []).append(look)
        # a thread for every broker, so neither a slow one nor many dead direct peers hold up the others
        order = sorted(ways.values(), key=lambda v: v[0].way == DIRECT)
        with ThreadPoolExecutor(max_workers=WORKERS + sum(v[0].way != DIRECT for v in order)) as pool:
            for _ in pool.map(through, order):
                pass
        return out

    # ....................................................................... build

    def build(self, mode: str = "stale", cards: bool = True) -> dict:
        """The directory. `cached` starts nothing, `stale` asks again what is too old, `refresh` everything."""
        config = read_config(self.root)
        peers, peer_errors = read_peers(self.root)
        sources, broken = read_sources(self.root, config)
        instances, instance_errors = read_instances(self.root)
        cache = self._cache()
        force, until = mode == "refresh", time.monotonic() + LOOKS_START_S

        def ttl_of(entry: dict | None, ttl: float) -> float:
            # a question that is about to go out does not wait for a broker that just failed
            return _ttl(entry, ttl) if cards else ttl

        if mode != "cached":
            listed = cache["sources"]
            looks = [Look(s["name"], s["name"], listed.get(s["name"]), lambda s=s: self._list(s)) for s in sources
                     if self._due(listed.get(s["name"]), ttl_of(listed.get(s["name"]), PEERS_TTL_S), force)]
            if looks:
                cache = self._save("sources", self._look(looks, until, again=cards), {s["name"] for s in sources})
        warnings: list[str] = []
        same = same_address(peers, warnings)
        routes = self._routes(peers, sources, cache["sources"], same)
        entries = self._entries(routes, peers, instances, same, warnings)
        # files with one address are read once, over the first of them
        read_by = {k: r for k, r in routes.items() if k not in same}
        if mode != "cached" and cards:
            known = {k: _card_of(cache["cards"], r) for k, r in read_by.items()}
            looks = [Look(k, r["via"] or DIRECT, known[k], lambda r=r: self._card(r))
                     for k, r in read_by.items() if self._due(known[k], ttl_of(known[k], CARD_TTL_S), force)]
            if looks:
                got = {k: {**v, "url": routes[k].get("url")} for k, v in self._look(looks, until).items()}
                cache = self._save("cards", got, set(routes))
        seen = {k: _card_of(cache["cards"], routes[same.get(k, k)]) for k in routes}
        for e in entries:
            for r in e["routes"]:
                r["state"] = _card_state(seen[r["key"]])
            if e["routes"]:
                taken = _route_to_take(e["routes"])
                e["route"], e["state"] = taken["key"], taken["state"]
        due = [self._due_at(cache["sources"].get(s["name"]), PEERS_TTL_S) for s in sources]
        due += [self._due_at(seen[k], CARD_TTL_S) for k in read_by]
        now = iso(self.now())
        out = [_source(DIRECT, now, peer_errors)]
        for s in sources:
            c = cache["sources"].get(s["name"]) or {}
            out.append({"name": s["name"], "ok": bool(c.get("at")) and not c.get("error"),
                        "at": c.get("at"), "error": c.get("error")})
        out += [{"name": b["name"], "ok": False, "at": now, "error": b["error"]} for b in broken]
        out.append(_source("instances", now, instance_errors))
        return {"v": 1, "at": now, "next_due_at": min(due) if due else None, "entries": entries, "sources": out,
                "warnings": warnings}

    def _routes(self, peers: dict, sources: list[dict], listed: dict, same: dict[str, str]) -> dict[str, dict]:
        routes: dict[str, dict] = {}
        # what one file says of an agent's environment holds for every file with its address
        said = {same.get(f"{DIRECT}/{pid}", f"{DIRECT}/{pid}"): p["environment"] for pid, p in peers.items()
                if p.get("environment") in ENVIRONMENTS}
        for pid, p in peers.items():
            env = said.get(same.get(f"{DIRECT}/{pid}", f"{DIRECT}/{pid}"))
            routes[f"{DIRECT}/{pid}"] = {"id": pid, "via": None, "kind": "peer", "url": p["card_url"], "environment": env,
                                         "summary": clean(p.get("summary"), SUMMARY_MAX)[0],
                                         "owner": clean(p.get("owner"), OWNER_MAX)[0]}
        for s in sources:
            prefix = self._prefix(s)
            for p in (listed.get(s["name"]) or {}).get("peers") or []:
                if isinstance(p, dict) and PEER_RE.fullmatch(str(p.get("id") or "")):
                    routes[f"{s['name']}/{p['id']}"] = {
                        "id": p["id"], "via": s["name"], "kind": "broker", "environment": s["environment"], "prefix": prefix,
                        "summary": p.get("summary") or "", "owner": p.get("owner") or "", "own": p.get("own") is True}
        for key, r in routes.items():
            r["key"] = key
        return routes

    def _entries(self, routes: dict, peers: dict, instances: list[dict], same: dict[str, str],
                 warnings: list[str]) -> list[dict]:
        def one_each(keys: list[str]) -> list[str]:      # a claim on any file of an address is one on the agent
            return list(dict.fromkeys(same.get(k, k) for k in keys))

        declared = {i["name"]: _keys(i.get("a2a"), f"infra/instances/{i['name']}.yaml a2a", warnings)
                    for i in instances}
        addresses = {name: one_each(keys) for name, keys in declared.items()}
        also: dict[str, list[str]] = {}
        mine = {k for k, r in routes.items() if r.get("own")}      # what a broker's client calls yours
        for pid, p in peers.items():
            key = f"{DIRECT}/{pid}"
            claims = also.setdefault(same.get(key, key), [])
            claims += [k for k in one_each(_keys(p.get("also"), f"infra/a2a-peers/{pid}.yaml also", warnings)) if k not in claims]
            if p.get("own") is True:
                mine.add(key)
            elif p.get("own") not in (None, False):
                warnings.append(f"infra/a2a-peers/{pid}.yaml own: must be true or false; ignored")
        own, others = merge({k: r for k, r in routes.items() if k not in same}, addresses, also, warnings)

        def entry(keys: list[str], **own_fields) -> dict:
            keys = [x for k in keys for x in (k, *(other for other, first in same.items() if first == k))]
            rs = [routes[k] for k in keys]
            first = rs[0] if rs else {}
            return {"key": first.get("key"), "id": first.get("id"), "group": "own" if mine.intersection(keys) else "others",
                    "name": first.get("id"),
                    "owner": next((r["owner"] for r in rs if r["owner"]), "") or None,
                    "summary": next((r["summary"] for r in rs if r["summary"]), ""),
                    "environment": first.get("environment"), "can_ask": bool(rs), "route": first.get("key"),
                    "routes": [{k: r[k] for k in ("key", "via", "kind", "environment")} for r in rs],
                    "state": _state("unknown"), **own_fields}

        out = []
        for i in instances:
            name, keys = i["name"], own[i["name"]]
            fields = {"id": name, "name": name, "group": "own"}
            if (purpose := clean(i.get("purpose"), SUMMARY_MAX)[0]):
                fields["summary"] = purpose
            if not keys:
                fields["key"] = f"{INSTANCE}/{name}"
                fields["state"] = _state("unknown", error=f"no source lists {', '.join(declared[name])} for it alone") \
                    if declared[name] else _state("no_address")
            out.append(entry(keys, **fields))
        return out + [entry(keys) for keys in others]


def _ttl(entry: dict | None, ttl: float) -> float:
    """How long a look counts: one that failed only for a moment."""
    return min(ttl, FAIL_TTL_S) if (entry or {}).get("error") else ttl


def _is_test(route: dict) -> bool:
    return route["environment"] in ("test", "dev")


def _route_to_take(routes: list[dict]) -> dict:
    """The first route whose last look succeeded, else the first. Never from a real system to a test one or back."""
    return next((r for r in routes if r["state"]["kind"] == "card" and _is_test(r) == _is_test(routes[0])), routes[0])


def _state(kind: str, at=None, checked_at=None, error=None) -> dict:
    return {"kind": kind, "at": at, "checked_at": checked_at, "error": error}


def _card_of(cards: dict, route: dict) -> dict | None:
    """What is known of a route's card; what was read at another address does not count."""
    card = cards.get(route["key"])
    return card if card and card.get("url") == route.get("url") else None


def _card_state(card: dict | None) -> dict:
    if not card or not card.get("checked_at"):
        return _state("unknown")
    return _state("unreachable" if card.get("error") else "card", card.get("at"), card["checked_at"], card.get("error"))


def _source(name: str, now: str, errors: list[str]) -> dict:
    return {"name": name, "ok": not errors, "at": now, "error": "; ".join(errors)[:ERROR_MAX * 2] or None}
