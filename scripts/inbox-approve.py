#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Owner approval through the inbox: an agent's held answer waits where everything else waits.

agents/_runtime/approval.py keeps a finished answer until its owner released it
and leaves HOW the owner is asked to a command. This is that command, for a
Bridge with an inbox. Declare it in an agent's agent.yaml:

    approval:
      command: ["python3", "/path/to/bridge/scripts/inbox-approve.py", "--sync"]
      timeout_sec: 3600

It reads the request from stdin, files it as an inbox item (kind draft, gate
only-you, urgency now: an answer leaving to someone else is the owner's call;
actions approve and reject, expires_at when timeout_sec runs out),
and waits until a person decided on that item.

A peer named in ``inbox.auto_release_peers`` (bridge-config.yaml, fnmatch patterns) exists only to test
this path: its answer is released at once, no item is filed, and a line in
work/inbox/_auto-released.jsonl records it.

A request with ``ask_id`` files its item under the key ``agent-approval:<ask_id>``.
The runtime sends the same ``ask_id`` again when it restarted while the owner
thought; that ask waits on the item already there (one notice, not two) and
returns at once if the owner decided in the meantime. Each held answer has
its own ``ask_id``, so an old yes still never meets a new answer.

Decisions:

    python3 scripts/inbox.py approve <id>                 -> {"decision": "approve"}
    python3 scripts/inbox.py approve <id> --text "..."    -> {"decision": "edit", "text": "..."}
    python3 scripts/inbox.py reject <id>   (or drop)      -> {"decision": "reject"}
    nobody decided before timeout_sec                     -> {"decision": "timeout"}, item dropped

--sync pushes the new item and, while waiting, fetches and takes only this
item's folder from the upstream, for an owner who decides on another machine.
It never rebases or stashes the working tree. Every held answer is its own
item: a second answer in the same task never meets the first answer's yes, and
a decided item is closed at once. The runtime fails closed on anything
else, so a crash here means the answer is not sent. Model: docs/inbox.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


# the item is read by the owner, so it speaks the Bridge's language
WORDS = {"en": {"summary": "Answer to {peer} waits for your release", "question": "Question", "answer": "Drafted answer"},
         "de": {"summary": "Antwort an {peer} wartet auf deine Freigabe", "question": "Frage", "answer": "Entworfene Antwort"}}


def _words(root: Path) -> dict:
    """The item's words in the language of bridge-config.yaml; English when it cannot be read."""
    try:
        import yaml
        sys.path.insert(0, str(ROOT / "scripts" / "lib"))
        from bridge_language import fixed_code
        cfg = yaml.safe_load((root / "bridge-config.yaml").read_text(encoding="utf-8"))
        return WORDS.get(fixed_code(cfg if isinstance(cfg, dict) else {}), WORDS["en"])
    except Exception:      # noqa: BLE001  a held answer must reach its owner in any language
        return WORDS["en"]


def _load_inbox():
    spec = importlib.util.spec_from_file_location("inbox", Path(__file__).with_name("inbox.py"))
    if spec is None or spec.loader is None:  # pragma: no cover
        raise RuntimeError("cannot load scripts/inbox.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("inbox", module)
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def _git(root: Path, *args: str, timeout: float) -> int:
    if timeout <= 0:
        return 1
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                              timeout=timeout).returncode
    except subprocess.TimeoutExpired:
        return 1


def decision_of(item) -> dict | None:
    for event in reversed(item.events):
        if event.verb == "approve":
            text = event.data.get("text")
            return {"decision": "edit", "text": text} if text else {"decision": "approve"}
        if event.verb in ("reject", "drop", "close"):
            return {"decision": "reject"}
    return None


def earlier_decision(item) -> dict | None:
    """The decision on an item this approver filed before (same ``ask_id``), if any.

    Like ``decision_of``, except that the approver's own close after a yes does not
    hide that yes: the runtime may have stopped before it recorded the answer.
    """
    closed = False
    for event in reversed(item.events):
        if event.verb == "approve":
            text = event.data.get("text")
            return {"decision": "edit", "text": text} if text else {"decision": "approve"}
        if event.verb in ("reject", "drop"):
            return {"decision": "reject"}
        if event.verb == "close":
            closed = True
    return {"decision": "reject"} if closed else None


def _clip(text: str, limit: int) -> str:
    """At most ``limit`` characters, cut between words: a question cut inside a word
    reads as a typo in the briefing (07.11.2026)."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    head = text[:limit + 1].rsplit(" ", 1)[0].rstrip(" ,;:")
    return (head or text[:limit]) + "…"


#: where an answer released without asking is written down, one JSON line each (the `_` keeps it out of the items)
AUTO_RELEASED = "_auto-released.jsonl"


def _auto_release(inbox, root: Path, peer: str, request: dict) -> bool:
    """A peer named in `inbox.auto_release_peers` (fnmatch patterns) only tests the approval path, so its
    answer is released at once without an item; the release is written to work/inbox/_auto-released.jsonl.
    The peer name is the one the runtime authenticated; list only peers that exist to test."""
    patterns = inbox._settings(root).get("auto_release_peers")
    if not isinstance(patterns, list) or not any(
            isinstance(p, str) and fnmatch.fnmatchcase(peer.casefold(), p.casefold()) for p in patterns):
        return False
    row = {"at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "peer": peer,
           "ask_id": request.get("ask_id"), "question": _clip(str(request.get("question") or ""), 300)}
    target = root / "work" / "inbox" / AUTO_RELEASED
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="inbox-approve.py", description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--poll", type=float, default=5.0, help="seconds between looks at the inbox")
    ap.add_argument("--sync", action="store_true", help="push the item, fetch the owner's decision")
    ap.add_argument("--by", default="agent-approval")
    args = ap.parse_args(argv)

    try:
        request = json.loads(sys.stdin.read())
        answer = str(request["answer"])
    except (ValueError, KeyError, TypeError) as exc:
        print(f"inbox-approve: unreadable request ({exc})", file=sys.stderr)
        return 2
    timeout = float(request.get("timeout_sec") or 3600)
    # Everything, git included, runs inside the owner's time. The runtime kills
    # this process shortly after it; the timeout path must still get to write
    # its drop, so it keeps a few seconds back for that.
    deadline = time.monotonic() + max(0.0, timeout - 5.0 if timeout > 10 else timeout)
    left = lambda: deadline - time.monotonic()  # noqa: E731
    peer = str(request.get("peer") or "a peer")

    inbox = _load_inbox()
    if _auto_release(inbox, args.root, peer, request):
        print(json.dumps({"decision": "approve"}))
        return 0
    box = inbox.Inbox(args.root / "work" / "inbox", actor=args.by)
    # One item per held answer: keyed by ask_id when the runtime sends one, never by
    # task: a second answer in the same task must never meet the first answer's yes.
    ask_id = str(request.get("ask_id") or "").strip()
    key = f"agent-approval:{ask_id}" if ask_id else None
    earlier = [i for i in box.items() if i.key == key] if key else []
    if earlier:
        decided = earlier_decision(earlier[-1])
        if decided:
            if decided["decision"] != "reject" and earlier[-1].state not in ("done", "dropped"):
                box.close(earlier[-1].id, note="answer released to the agent")
            print(json.dumps(decided, ensure_ascii=False))
            return 0
    words = _words(args.root)
    item_id = earlier[-1].id if earlier else box.add(
        source=f"agent-approval/{peer}", kind="draft", gate="only-you", urgency="now",
        summary=f"{words['summary'].format(peer=peer)}: {_clip(str(request.get('question') or ''), 80)}",
        detail=f"{words['question']}:\n{request.get('question') or ''}\n\n{words['answer']}:\n{answer}",
        # A notifier offers exactly these, and shows until when: the runtime gives up after timeout_sec.
        actions=["approve", "reject"],
        expires_at=(dt.datetime.now().astimezone() + dt.timedelta(seconds=timeout)).isoformat(timespec="seconds"),
        key=key,
    )
    item_path = f"work/inbox/{item_id}"
    inbox_py = Path(__file__).with_name("inbox.py")

    def sync():
        if args.sync and left() > 0:
            try:
                subprocess.run([sys.executable, str(inbox_py), "--root", str(args.root), "--by", args.by, "sync"],
                               capture_output=True, timeout=max(1.0, min(60.0, left())))
            except subprocess.TimeoutExpired:
                pass

    sync()
    while left() > 0:
        if args.sync:
            # Fetch and take only THIS item's events from the upstream: the rest
            # of the working tree, a person's checkout, is never rebased or stashed.
            if _git(args.root, "fetch", "--quiet", timeout=min(30.0, left())) == 0:
                _git(args.root, "checkout", "@{u}", "--", item_path, timeout=min(10.0, left()))
        decided = decision_of(box.get(item_id))
        if decided:
            if decided["decision"] != "reject":
                box.close(item_id, note="answer released to the agent")
            sync()
            print(json.dumps(decided, ensure_ascii=False))
            return 0
        time.sleep(max(0.0, min(args.poll, left())))
    box.event(item_id, "drop", text="nobody released the answer in time")
    print(json.dumps({"decision": "timeout"}))
    sys.stdout.flush()
    sync()
    return 0


if __name__ == "__main__":
    sys.exit(main())
