#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""a2a_round: ask several Bridges one question, and keep what comes back.

Commands, always JSON on stdout (``--json`` is accepted and changes nothing)::

    a2a_round.py directory [--cached | --refresh]             who can be asked (a2a_directory.py)
    a2a_round.py ask --id ID --to KEY [KEY ...] [--dry-run] -- TEXT
    a2a_round.py list                                         every round, newest first
    a2a_round.py show ID
    a2a_round.py poll [ID] [--due | --now]                    read the open tasks again
    a2a_round.py read ID [--to KEY]                           mark what came back as read
    a2a_round.py close ID                                     stop reading; goes after 90 days

Exit codes: 0 done; 1 a recipient of this call failed or is unclear, the JSON is still printed;
2 refused, nothing was sent: ``{"error": {"code", "message"}}``. The same shape with exit 1 and
``storage``, ``gone`` or ``unreadable`` means that the question may be out: do not ask again.

One file per round, ``.bridge/a2a-rounds/<id>.json`` (0600, folder 0700). A question goes out at
most once: the file is created exclusively and its id noted in ``.bridge/a2a-rounds.ids`` before
anything is sent, ``sending`` is on the disk before the client starts, and nothing here ever sends
again, not even when the file of the round is gone. When the outcome cannot be known the
recipient is ``unclear``, not failed and not retried.

The status of a recipient follows the A2A state alone. Whatever the other side writes is kept as
an untrusted answer or note and never read for a meaning. Shapes: ``references/rounds.md``.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

import a2a
import a2a_directory as ad
import a2a_journal as aj
from a2a_directory import age_s, clean, iso

FOLDER = ad.STATE_DIR / "a2a-rounds"
IDS_FILE = ad.STATE_DIR / "a2a-rounds.ids"      # every id ever used, one per line; beside the folder, never cleaned up
MAX_RECIPIENTS = 10
TEXT_MAX = 4000              # the agent runtime's default maximum (agents/_runtime, max_input_chars)
ANSWER_MAX, NOTE_MAX = 20000, 500
MAX_OPEN = 50                # rounds with a recipient that is still open
WORKERS = 4
SEND_TIMEOUT_S, READ_TIMEOUT_S = 120, 60
# Longer than a2a.py can still be at work after its caller was killed: the card, every send to a busy
# peer, the waits in between, and half a minute to start and to resolve a token.
SETTLE_AFTER_S = int(a2a.CARD_TIMEOUT_S + (a2a.BUSY_RETRIES + 1) * a2a.SEND_TIMEOUT_S
                     + a2a.BUSY_RETRIES * a2a.BUSY_MAX_WAIT_S + 30)
LATE_LINE_S = 86400          # how long after a send a journal line may still correct an unclear one
QUEUE_MAX_S = 600            # longer than ten recipients can wait for their turn
MAX_READS = 20               # per poll call; the rest stays due for the next one
LOOK_AGAIN_S = 5             # two "look now" within this time are one
STOP_AFTER_S = 14 * 86400
KEEP_CLOSED_S = 90 * 86400

ID_RE = re.compile(r"r-[0-9a-f]{16}")
# An id the peer made goes back to it on a command line, so it may not look like an option.
PEER_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
STATE_RE = re.compile(r"[a-z][a-z_]{0,39}")
STATUS_OF = {"submitted": "sent", "working": "in_progress", "input_required": "needs_you", "auth_required": "needs_you",
             "completed": "answered", "rejected": "declined", "canceled": "canceled", "failed": "failed"}
ENDED = ("answered", "declined", "canceled", "failed", "unclear")
OPEN = ("sent", "in_progress", "needs_you")
PENDING = ("queued", "sending", *OPEN)
STATUSES = ("queued", "sending", *OPEN, *ENDED, "stopped")
FIELDS = ("key", "name", "via", "environment", "status", "state", "task_id", "context_id", "sent_at", "in_progress_at",
          "ended_at", "read_at", "answer", "note", "error", "polls", "polled_at", "next_poll_at")
TEXTS = ("state", "task_id", "context_id", "sent_at", "in_progress_at", "ended_at", "read_at", "polled_at", "next_poll_at")


class Refused(Exception):
    """Nothing was sent. `code` is for a program, the message for a person."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class Lost(Exception):
    """The file of a round that exists or existed cannot be used. No refusal: its question may be out."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def wait_s(age: float, polls: int) -> float:
    """Seconds until the next read: 15 s doubling to 10 min in the first hour, 30 min on day one, then 2 h."""
    if age < 3600:
        return min(15 * 2 ** min(polls, 10), 600)
    return 1800 if age < 86400 else 7200


def surely_not_received(error: Any) -> bool:
    """Does this journal error class prove that the peer took no question? A broken line does not, nor
    does an error of the peer's own (-32603, -32000 and below): it can come after it took the question."""
    error = str(error or "")
    if error in ("dns", "connection_refused", "refused", "rpc_-32700", "rpc_-32600", "rpc_-32601", "rpc_-32602"):
        return True
    return error.startswith("http_4") and error != "http_408"


def exit_code_of(round_: dict) -> int:
    return 1 if any(r["status"] in ("failed", "unclear") for r in round_["recipients"]) else 0


class Rounds:
    """The rounds of one Bridge. `now` and `run` are replaced in tests."""

    def __init__(self, root: Path, *, now=ad.utcnow, run=ad.run_client, workers: int = WORKERS) -> None:
        self.root, self.now, self.run, self.workers = Path(root), now, run, workers
        self.folder = self.root / FOLDER
        self.directory = ad.Directory(self.root, now=now, run=run)

    # ....................................................................... files

    @contextmanager
    def _locked(self):
        """Every look at a round file and every change of one, across processes. Never during a call."""
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.folder.stat().st_mode & 0o777 != 0o700:
            self.folder.chmod(0o700)
        with ad.locked(self.folder / ".lock"):
            yield

    def _path(self, rid: str) -> Path:
        if not isinstance(rid, str) or not ID_RE.fullmatch(rid):
            raise Refused("bad_id", "a round id is r- and 16 hex digits")
        return self.folder / f"{rid}.json"

    def _load(self, rid: str) -> dict | None:
        """One round, None when there never was one. A file that is no round of ours is not repaired."""
        path = self._path(rid)
        try:
            data = json.loads(path.read_text("utf-8"))
        except FileNotFoundError:
            if rid in self._ids():
                raise Lost("gone", f"round {rid} was used and its file is gone; it is not sent again") from None
            return None
        except (OSError, ValueError, RecursionError) as exc:
            raise Lost("unreadable", f"the file of round {rid} cannot be read") from exc
        ok = (isinstance(data, dict) and data.get("v") == 1 and data.get("id") == rid
              and isinstance(data.get("text"), str) and isinstance(data.get("context_id"), str)
              and age_s(data.get("created_at"), self.now()) is not None and "closed_at" in data
              and isinstance(data.get("recipients"), list) and data["recipients"]
              and all(isinstance(r, dict) and set(FIELDS) <= set(r) and isinstance(r["key"], str)
                      and ad.KEY_RE.fullmatch(r["key"]) and r["status"] in STATUSES and isinstance(r["polls"], int)
                      and all(r[k] is None or isinstance(r[k], str) for k in TEXTS)
                      and all(r[k] is None or (isinstance(r[k], dict) and isinstance(r[k].get("text"), str))
                              for k in ("answer", "note", "error"))
                      for r in data["recipients"]))
        if not ok:
            raise Lost("unreadable", f"the file of round {rid} is no round this version can read")
        return data

    def _get(self, rid: str) -> dict:
        found = self._load(rid)
        if found is None:
            raise Refused("not_found", f"there is no round {rid}")
        return found

    def _save(self, round_: dict) -> None:
        ad.write_json(self._path(round_["id"]), round_)

    def _create(self, round_: dict) -> None:
        """Create the file exclusively: the one moment that decides who may send this round."""
        path = self._path(round_["id"])
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(round_, fh, ensure_ascii=False, indent=1)
                fh.flush()
                os.fsync(fh.fileno())
        except OSError:
            path.unlink(missing_ok=True)                # nothing was sent, so the id stays free
            raise

    def _ids(self) -> set[str]:
        try:
            return set((self.root / IDS_FILE).read_text("ascii", "replace").split())
        except FileNotFoundError:
            return set()

    def _remember(self, rid: str) -> None:
        """Note the id outside the folder, before anything goes out: without its file it is still used."""
        fd = os.open(self.root / IDS_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        size = os.fstat(fd).st_size
        try:
            line = f"\n{rid}\n".encode("ascii")         # a line of its own, also after a half-written one
            if os.write(fd, line) != len(line):
                raise OSError("the id was not written in full")
            os.fsync(fd)
        except OSError:                                 # nothing was sent: neither the id nor the file stays
            os.ftruncate(fd, size)
            self._path(rid).unlink(missing_ok=True)
            raise
        finally:
            os.close(fd)

    def _all(self) -> tuple[list[dict], list[str]]:
        good, bad = [], []
        for path in sorted(self.folder.glob("r-*.json")):
            if not ID_RE.fullmatch(path.stem):
                continue
            try:
                found = self._load(path.stem)
            except Lost:
                bad.append(path.stem)
                continue
            if found:
                good.append(found)
        return good, bad

    def _prune(self) -> None:
        """Drop closed rounds after 90 days and what a killed write left behind. Open rounds stay."""
        for r in self._all()[0]:
            if (age_s(r["closed_at"], self.now()) or 0) > KEEP_CLOSED_S:
                self._path(r["id"]).unlink(missing_ok=True)
        for tmp in self.folder.glob(".r-*.tmp"):
            if self.now().timestamp() - tmp.stat().st_mtime > 86400:
                tmp.unlink(missing_ok=True)

    # ............................................................. what is now known

    def _end(self, rec: dict, status: str, error: dict | None = None) -> None:
        rec.update(status=status, ended_at=iso(self.now()), read_at=None, next_poll_at=None, error=error)

    def _apply(self, round_: dict, rec: dict, data: dict, *, read_soon: bool = False) -> None:
        """Take over what the peer's task says. An ended recipient never goes back; only unclear can change."""
        if rec["status"] in ENDED and rec["status"] != "unclear":
            return
        now = iso(self.now())
        for key in ("task_id", "context_id"):
            value = data.get(key)
            if rec[key] is None and isinstance(value, str) and PEER_ID_RE.fullmatch(value):
                rec[key] = value
        state = str(data.get("state") or "").replace("-", "_")
        rec["state"] = state = state if STATE_RE.fullmatch(state) else "unknown"
        status = STATUS_OF.get(state)
        rec.update(error=None, ended_at=None)
        if status == "answered":
            text, cut = clean(data.get("text"), ANSWER_MAX)
            rec["answer"], rec["note"] = {"text": text, "truncated": cut, "untrusted": True}, None
        else:
            text = clean(data.get("text"), NOTE_MAX)[0]
            if text != (rec["note"] or {}).get("text"):
                rec["note"] = {"text": text, "at": now, "untrusted": True} if text else None
        if status in ENDED:
            self._end(rec, status)
        elif rec["task_id"] is None and status is None:
            self._end(rec, "unclear", {"class": "no_task_id", "text": "the other side gave no usable task id to read"})
        else:
            if rec["status"] != "stopped":
                new = status or (rec["status"] if rec["status"] in OPEN else "sent")
                if new != rec["status"]:
                    rec.update(status=new, read_at=None)
                if rec["task_id"] is None:              # its state is known, only there is nothing to read it by
                    rec["error"] = {"class": "no_task_id", "text": "the other side gave no usable task id to read"}
                elif not round_["closed_at"] and rec["next_poll_at"] is None:
                    rec["next_poll_at"] = now if read_soon else self._next(rec)
            if rec["status"] == "in_progress" and rec["in_progress_at"] is None:
                rec["in_progress_at"] = now

    def _next(self, rec: dict) -> str:
        return iso(self.now() + timedelta(seconds=wait_s(age_s(rec["sent_at"], self.now()) or 0, rec["polls"])))

    def _from_journal(self, round_: dict, rec: dict) -> dict | None:
        """What the A2A journal proves about a send without an answer: {"task": ...}, {"failed": class} or None.

        The journal is best effort, so a missing line proves nothing. It names the peer and not the way to it,
        so with one id on two ways in this round no line can be told apart, and none is used.
        """
        peer = rec["key"].split("/")[1]
        if sum(1 for r in round_["recipients"] if r["key"].split("/")[1] == peer) > 1:
            return None
        try:
            events = [e for e in aj.read_events(aj.load_settings(self.root).dir)
                      if e.get("direction") == "out" and e.get("peer") == peer]
        except Exception:  # noqa: BLE001, an unreadable journal proves nothing either
            return None
        mine = [e for e in events if e.get("context_id") == round_["context_id"]
                and (e.get("event") == "prepared" or e.get("stage") == "card")]
        if not mine:
            return None
        last = mine[-1]            # the client itself asks a busy peer again: only its last message counts
        if last["event"] == "send_failed":
            return {"failed": last.get("error") or "card"}
        for e in events:
            if last.get("message_id") and e.get("message_id") == last["message_id"]:
                if e["event"] == "accepted":
                    return {"task": {k: e.get(k) for k in ("task_id", "context_id", "state")}}
                if e["event"] == "send_failed" and surely_not_received(e.get("error")):
                    return {"failed": e["error"]}
        return None

    def _no_answer(self, round_: dict, rec: dict, klass: str, text: str) -> None:
        """A send ended without a usable answer: take what the journal proves, else it is unclear."""
        if not self._take(round_, rec, self._from_journal(round_, rec), text):
            self._end(rec, "unclear", {"class": klass, "text": text})

    def _take(self, round_: dict, rec: dict, found: dict | None, text: str) -> bool:
        """Take over what the journal proves; False when it proves nothing."""
        if found and "task" in found:
            state = str(found["task"].get("state") or "")
            if STATUS_OF.get(state) in ENDED:          # its words are not in the journal: read the task for them
                found["task"]["state"] = "submitted"
            self._apply(round_, rec, found["task"], read_soon=True)
        elif found:
            self._end(rec, "failed", {"class": clean(found["failed"], 40)[0], "text": text})
        return bool(found)

    def _settle(self, round_: dict) -> list[dict]:
        """Bring a round up to date without any call; returns the recipients that changed."""
        now, changed = self.now(), []
        for rec in round_["recipients"]:
            before = rec["status"]
            if before == "queued" and (round_["closed_at"] or (age_s(round_["created_at"], now) or 0) >= QUEUE_MAX_S):
                self._end(rec, "failed", {"class": "not_sent", "text": "the round ended before its turn came"})
            elif before == "sending":
                age = age_s(rec["sent_at"], now)
                if age is None or age >= SETTLE_AFTER_S:
                    self._no_answer(round_, rec, "interrupted", "the sending process ended before it had an answer")
            elif before == "unclear" and rec["task_id"] is None and (age_s(rec["sent_at"], now) or 0) < LATE_LINE_S:
                if (rec["error"] or {}).get("class") != "no_task_id":        # a client left behind may still write
                    self._take(round_, rec, self._from_journal(round_, rec), (rec["error"] or {}).get("text") or "")
            elif before in OPEN and (age_s(rec["sent_at"], now) or 0) >= STOP_AFTER_S:
                rec.update(status="stopped", next_poll_at=None)
            if rec["status"] != before:
                changed.append(rec)
        return changed

    def _due_at(self, round_: dict) -> list[str]:
        """The times at which `poll --due` has something to do for this round."""
        out = []
        for rec in round_["recipients"]:
            if rec["status"] == "queued":
                out.append(_plus(round_["created_at"], QUEUE_MAX_S))
            elif rec["status"] == "sending":
                out.append(_plus(rec["sent_at"], SETTLE_AFTER_S))
            elif rec["status"] in OPEN and not round_["closed_at"]:
                out.append(rec["next_poll_at"])
        return [x for x in out if x]

    # ......................................................................... ask

    def ask(self, rid: str, keys: list[str], text: str, *, dry_run: bool = False) -> dict:
        """Create the round and send it; with an id that exists, return that round and send nothing."""
        self._path(rid)
        if not ad.can_lock():
            raise Refused("no_lock", "this system cannot lock a file between processes, so nothing can be sent safely once")
        _check_text(text)
        if not keys:
            raise Refused("no_recipient", "name at least one recipient with --to")
        if len(set(keys)) != len(keys):
            raise Refused("same_recipient", "a recipient is named twice")
        if len(keys) > MAX_RECIPIENTS:
            raise Refused("too_many", f"at most {MAX_RECIPIENTS} recipients in one round")
        if (found := self._existing(rid, keys, text)):
            return found
        recipients = self._resolve(keys)
        round_ = {"v": 1, "id": rid, "created_at": iso(self.now()), "closed_at": None, "context_id": str(uuid.uuid4()),
                  "text": text, "recipients": recipients}
        if dry_run:
            return {"round": round_, "created": False, "dry_run": True}
        with self._locked():
            self._prune()
            mine = self._load(rid) is None              # else another process was faster with the same id
            if mine:
                if sum(1 for r in self._all()[0] if self._is_open(r)) >= MAX_OPEN:
                    raise Refused("too_many_open", f"{MAX_OPEN} rounds are open; close one first")
                self._create(round_)
                self._remember(rid)
        if not mine:
            return self._existing(rid, keys, text)
        try:
            self._send_all(round_)
            with self._locked():
                return {"round": self._get(rid), "created": True}
        except Refused as exc:                          # from here on nothing may read as "nothing was sent"
            raise Lost("unreadable", f"the file of round {rid} was changed while it was sent: {exc}") from exc

    def _is_open(self, round_: dict) -> bool:
        """Does anything still have to happen in it? Looked at as it stands now, not as it was last written."""
        self._settle(round_)
        return not round_["closed_at"] and any(r["status"] in PENDING for r in round_["recipients"])

    def _existing(self, rid: str, keys: list[str], text: str) -> dict | None:
        with self._locked():
            found = self._load(rid)
            if found is None:
                return None
            if found["text"] != text or {r["key"] for r in found["recipients"]} != set(keys):
                raise Refused("id_taken", f"round {rid} exists with another question or other recipients")
            if self._settle(found):
                self._save(found)
        return {"round": found, "created": False}

    def _resolve(self, keys: list[str]) -> list[dict]:
        """Recipients by their route. Only the directory names routes, and an agent session on this
        machine is in no directory, so it can never be one."""
        entries = self.directory.build("stale", cards=False)["entries"]
        by_route = {r["key"]: (e, r) for e in entries for r in e["routes"]}
        no_route = {e["key"] for e in entries if not e["can_ask"]}
        out, seen = [], set()
        for key in keys:
            if key in no_route:
                raise Refused("no_address", f"{key} has no A2A address")
            if key not in by_route:
                raise Refused("unknown_recipient", f"no recipient {clean(key, 100)[0]!r} in the directory")
            entry, route = by_route[key]
            if entry["key"] in seen:
                raise Refused("same_recipient", f"{key} and another recipient are the same Bridge")
            seen.add(entry["key"])
            rec = dict.fromkeys(FIELDS)
            rec.update(key=key, name=entry["name"], via=route["via"], environment=route["environment"],
                       status="queued", polls=0)
            out.append(rec)
        return out

    def _send_all(self, round_: dict) -> None:
        stop = threading.Event()
        pool = ThreadPoolExecutor(max_workers=self.workers)
        try:
            for job in [pool.submit(self._send, round_["id"], r["key"], stop) for r in round_["recipients"]]:
                job.result()
        except KeyboardInterrupt:
            stop.set()
            self._drop_queue(round_["id"])
            raise
        finally:
            pool.shutdown(wait=True, cancel_futures=True)

    def _drop_queue(self, rid: str) -> None:
        """What had no turn yet does not go out; what is out stays open and is read as usual."""
        def drop(round_: dict) -> bool:
            waiting = [r for r in round_["recipients"] if r["status"] == "queued"]
            for rec in waiting:
                self._end(rec, "failed", {"class": "not_sent", "text": "the sending was interrupted"})
            return bool(waiting)
        self._change(rid, drop)

    def _send(self, rid: str, key: str, stop: threading.Event) -> None:
        way, peer = key.split("/")
        prefix = self.directory.prefix(way)
        with self._locked():
            round_ = self._get(rid)
            self._settle(round_)
            rec = _of(round_, key)
            mine = False
            if rec["status"] == "queued" and not stop.is_set():
                if prefix:
                    mine = True
                    rec.update(status="sending", sent_at=iso(self.now()))
                else:
                    self._end(rec, "failed", {"class": "no_route", "text": f"there is no way {way} any more"})
            self._save(round_)                          # on the disk before the client starts
            if not mine:
                return
        klass, text, data, never = "client", "", None, False
        try:
            res = self.run([*prefix, "ask", "--json", "--wait", "0", "--context", round_["context_id"], peer, "--",
                            round_["text"]], SEND_TIMEOUT_S, self.root)
            data = ad.last_json(res.out)
            text = ad.last_line(res.err, res.out)
            if res.timed_out:
                klass, text = "timeout", f"no answer from the client within {SEND_TIMEOUT_S} s"
        except ad.NotStarted as exc:
            never, text = True, f"the client did not start ({exc})"
        except Exception as exc:  # noqa: BLE001, a bug here must not look like "not sent"
            text = f"the client call broke ({exc.__class__.__name__})"
        except BaseException:
            stop.set()                                  # the process is going down: no further recipient
            raise
        with self._locked():
            round_ = self._get(rid)
            rec = _of(round_, key)
            if isinstance(data, dict) and "state" in data:
                self._apply(round_, rec, data)
            elif rec["status"] == "sending":
                if never:
                    self._end(rec, "failed", {"class": "not_started", "text": text})
                else:
                    self._no_answer(round_, rec, klass, text or "the client gave no answer")
            self._save(round_)

    # ........................................................................ poll

    def poll(self, rid: str | None = None, *, now: bool = False) -> dict:
        """Read open tasks again: those that are due, or with `now` every open one, a stopped one too.

        Each read is claimed in the file first, so two pollers never read the same task for the same reason.
        """
        changed, failed = set(), 0
        with self._locked():
            self._prune()
            found = [self._get(rid)] if rid else self._all()[0]
            jobs = []
            for round_ in found:
                settled = self._settle(round_)
                if settled:
                    self._save(round_)
                    changed.add(round_["id"])
                    failed += sum(1 for r in settled if r["status"] in ("failed", "unclear"))
                if not round_["closed_at"]:
                    jobs += [(rec["polled_at"] if now else rec["next_poll_at"], round_, rec)
                             for rec in round_["recipients"] if self._readable(rec, now)]
            jobs = sorted(jobs, key=lambda j: j[0] or "")[:MAX_READS]
            for _, round_, rec in jobs:
                rec["polls"] += 1
                rec["polled_at"] = iso(self.now())
                if rec["status"] in OPEN:
                    rec["next_poll_at"] = self._next(rec)
            for round_ in {id(j[1]): j[1] for j in jobs}.values():
                self._save(round_)
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            for r_id, news, bad in pool.map(lambda j: self._read_one(j[1]["id"], j[2]["key"], j[2]["task_id"]), jobs):
                if news:
                    changed.add(r_id)
                failed += bad
        return {"polled": len(jobs), "changed": sorted(changed), "failed": failed}

    def _readable(self, rec: dict, now: bool) -> bool:
        if not isinstance(rec["task_id"], str) or not PEER_ID_RE.fullmatch(rec["task_id"]):
            return False
        if now:
            last = age_s(rec["polled_at"], self.now())
            return rec["status"] in (*OPEN, "stopped") and (last is None or not 0 <= last < LOOK_AGAIN_S)
        return rec["status"] in OPEN and (age_s(rec["next_poll_at"], self.now()) or 0) >= 0

    def _read_one(self, rid: str, key: str, task_id: str) -> tuple[str, bool, int]:
        """One `get`; returns (round, did anything visible change, 1 when it failed)."""
        way, peer = key.split("/")
        prefix, data, error = self.directory.prefix(way), None, None
        if not prefix:
            error = {"class": "no_route", "text": f"there is no way {way} any more"}
        else:
            try:
                res = self.run([*prefix, "get", "--json", peer, task_id], READ_TIMEOUT_S, self.root)
                data = ad.last_json(res.out)
                error = {"class": "timeout", "text": f"no answer from the client within {READ_TIMEOUT_S} s"} \
                    if res.timed_out else {"class": "client", "text": ad.last_line(res.err, res.out) or "no answer"}
            except Exception as exc:  # noqa: BLE001, a failed read is a state to show
                error = {"class": "client", "text": f"the client call broke ({exc.__class__.__name__})"}
        with self._locked():
            try:
                round_ = self._get(rid)
            except (Refused, Lost):                     # gone or broken meanwhile; `list` and `show` say so
                return rid, False, 1
            rec = _of(round_, key)
            before = _visible(rec)
            if isinstance(data, dict) and "state" in data:
                self._apply(round_, rec, data)
                bad = rec["status"] in ("failed", "unclear")
            else:
                bad = rec["status"] not in ENDED
                if bad:
                    rec["error"] = error                # the status stays: a failed read says nothing about the task
            news = _visible(rec) != before
            self._save(round_)
        return rid, news, int(bad)

    # ........................................................... list, show, read, close

    def list(self) -> dict:
        with self._locked():
            found, bad = self._all()
            for round_ in found:
                if self._settle(round_):
                    self._save(round_)
        found.sort(key=lambda r: r["created_at"], reverse=True)
        due = [x for r in found for x in self._due_at(r)]
        unread = sum(1 for r in found for rec in r["recipients"] if _unread(rec))
        return {"rounds": found, "unread": unread, "next_due_at": min(due) if due else None, "unreadable": bad}

    def _change(self, rid: str, change) -> dict:
        with self._locked():
            round_ = self._get(rid)
            settled = self._settle(round_)
            if change(round_) or settled:
                self._save(round_)
        return {"round": round_}

    def show(self, rid: str) -> dict:
        return self._change(rid, lambda round_: False)

    def read(self, rid: str, key: str | None = None) -> dict:
        """Mark what came back as read, for every page and terminal. What has not come back stays unread."""
        def mark(round_: dict) -> bool:
            recs = [_of(round_, key)] if key else round_["recipients"]
            news = [r for r in recs if _unread(r)]
            for r in news:
                r["read_at"] = iso(self.now())
            return bool(news)
        return self._change(rid, mark)

    def close(self, rid: str) -> dict:
        def shut(round_: dict) -> bool:
            if round_["closed_at"]:
                return False
            round_["closed_at"] = iso(self.now())
            for r in round_["recipients"]:
                r["next_poll_at"] = None
            self._settle(round_)
            return True
        return self._change(rid, shut)


def _plus(value: Any, seconds: float) -> str | None:
    try:
        return iso(aj.parse_ts(value) + timedelta(seconds=seconds))
    except (ValueError, TypeError):
        return None


def _of(round_: dict, key: str) -> dict:
    for r in round_["recipients"]:
        if r["key"] == key:
            return r
    raise Refused("unknown_recipient", f"round {round_['id']} has no recipient {clean(key, 100)[0]!r}")


def _unread(rec: dict) -> bool:
    return rec["read_at"] is None and rec["status"] in (*ENDED, "needs_you")


def _visible(rec: dict) -> str:
    """What a page draws of a recipient; the bookkeeping of the reads is not part of it."""
    return json.dumps([rec[k] for k in ("status", "state", "answer", "note", "error")], sort_keys=True)


def _check_text(text: str) -> None:
    if not text.strip():
        raise Refused("no_text", "the question is empty")
    if len(text) > TEXT_MAX:
        raise Refused("too_long", f"the question has {len(text)} characters, at most {TEXT_MAX}")
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise Refused("bad_text", "the question is not valid text") from exc
    if "\x00" in text:
        raise Refused("bad_text", "the question holds a NUL character")


# -------------------------------------------------------------------------------- cli

class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused("usage", message)


def _parser() -> argparse.ArgumentParser:
    p = _Parser(prog="a2a round", description="Ask several Bridges one question over A2A.")
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=_Parser)

    def verb(name: str, help_: str) -> argparse.ArgumentParser:
        s = sub.add_parser(name, help=help_)
        s.add_argument("--json", action="store_true", help="accepted for symmetry; the output is always JSON")
        return s

    d = verb("directory", "who can be asked, and what is known about each").add_mutually_exclusive_group()
    d.add_argument("--cached", action="store_true", help="start nothing, show what is known")
    d.add_argument("--refresh", action="store_true", help="ask every source and card again")
    a = verb("ask", "send one question to several recipients")
    a.add_argument("--id", required=True, help="r- and 16 hex digits, made by the caller; the same id never sends twice")
    a.add_argument("--to", required=True, nargs="+", action="extend", metavar="KEY", help="a route of the directory")
    a.add_argument("--dry-run", action="store_true", help="check everything, write and send nothing")
    a.add_argument("text", help="the question, after --")
    verb("list", "every round, newest first")
    verb("show", "one round").add_argument("id")
    o = verb("poll", "read the open tasks again")
    o.add_argument("id", nargs="?")
    g = o.add_mutually_exclusive_group()
    g.add_argument("--due", action="store_true", help="only what is due (default)")
    g.add_argument("--now", action="store_true", help="every open one, also one that is no longer read by itself")
    r = verb("read", "mark what came back as read")
    r.add_argument("id")
    r.add_argument("--to", metavar="KEY")
    verb("close", "stop reading a round; it goes after 90 days").add_argument("id")
    return p


def _print(data: dict) -> None:
    try:
        sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")
    except UnicodeEncodeError:                          # a terminal without UTF-8: the same JSON in ASCII
        sys.stdout.write(json.dumps(data) + "\n")


def main(argv: list[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
        rounds = Rounds(a2a.repo_root())
        code = 0
        if args.cmd == "directory":
            out = rounds.directory.build("cached" if args.cached else "refresh" if args.refresh else "stale")
        elif args.cmd == "ask":
            out = rounds.ask(args.id, args.to, args.text, dry_run=args.dry_run)
            code = exit_code_of(out["round"])
        elif args.cmd == "poll":
            out = rounds.poll(args.id, now=args.now)
            code = 1 if out["failed"] else 0
        elif args.cmd == "read":
            out = rounds.read(args.id, args.to)
        elif args.cmd == "list":
            out = rounds.list()
        else:
            out = getattr(rounds, args.cmd)(args.id)
    except Refused as exc:
        _print({"error": {"code": exc.code, "message": clean(str(exc), 500)[0]}})
        return 2
    except Lost as exc:
        _print({"error": {"code": exc.code, "message": clean(str(exc), 500)[0]}})
        return 1
    except OSError as exc:
        _print({"error": {"code": "storage", "message": f"a round file could not be read or written ({exc.__class__.__name__})"}})
        return 1
    except KeyboardInterrupt:
        print("a2a round: interrupted; look at the round before you ask again", file=sys.stderr)
        return 130
    _print(out)
    return code


if __name__ == "__main__":
    sys.exit(main())
