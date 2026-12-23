# SPDX-License-Identifier: MIT
"""The return channel: what became of a row handed to an agent tab ("do it", "advise", "collect context").

Every start is kept in <state_dir>/launches.json (row key, item, title, mode, when), so the page can follow
it after a restart: the newest start of a row replaces the one before, and a week later it drops out.

Where a start stands is read from what the Bridge already has, nothing is asked of the tab:

- started   no tab for it yet, within the first minutes
- working   its tab works
- asks      its tab waits for you: a dialog the terminal reports (needs-you), or a question on its screen
            (asks.py: a question mark, numbered options, or words typed in its prompt)
- idle      its tab stopped working and the words read off its screen ask nothing, or it is back at its
            shell: still, most likely through (a screen not read keeps it at asks)
- result    it left an answer: a filed inbox item (the tab's `filed_by`), a note on its inbox item
            written after the start (work/inbox/<id>/events/<UTC stamp>-...-note.yaml), or a note on its
            task since the day of the start, after the cockpit's own start line of that day, that begins
            with the result head ("Result:", "Ergebnis:"). A newest note on its inbox item that begins with
            the question head ("Question:", "Frage:") asks instead, also once its tab is gone, until its tab
            works again or the item ends; the result then says `asks: true`. A tab still since well after
            the question (ANSWERED_MS) with nothing asked on its screen was answered in the terminal: idle
- done      its inbox item was ended after the start (closed, executed, dropped, rejected), or its task
            moved to work/done/
- lost      no tab, no answer, and the start is a while ago

A done start carries what became of it in plain words (`plain`, plain_line, in the cockpit's language: text.py
returns.plain): a close by the item's own check says the check found the problem gone and the item closed itself,
nothing to do; a close by a person, an action that ran or failed, a drop or a reject say so; a note keeps its own
words without its head; a task that moved to work/done/ says it is closed. With it the moment its item ended
(`ended_ms`, None where unknown) and when the person marked it read (`read_ms`, Launches.read; the page's group
Finished, to read leaves it out from then, and by itself cockpit.flow.read_days after it ended).

The return channel also writes to the item itself, so the task's notes and the inbox item's events carry it
for every other reader (the briefing, other sessions, a later look back): one line when it starts, and one
when it ends with an answer or without a word. What the agent wrote itself (a note on, or the close of, its
inbox item) is not written again, nor a task's close, which is its own record.
"""
from __future__ import annotations

import datetime as dt
import re
import threading
from pathlib import Path
from typing import Callable

import yaml

from .store import atomic_write_json, read_json
from .text import TABLES

try:
    from ..inbox_verbs import TERMINAL
except ImportError:  # loaded as a top-level package (tests that put scripts/lib on the path)
    from inbox_verbs import TERMINAL  # type: ignore[no-redef]

KEEP_MS = 7 * 24 * 3600 * 1000
KEEP_MAX = 60
SHOW_MAX = 12
GRACE_MS = 3 * 60 * 1000        # a start without a tab counts as starting this long
ANSWERED_MS = 60 * 1000         # a tab still this long after its question note worked on it since
INBOX_ID_RE = re.compile(r"^\d{8}-\d{4}-[a-z0-9-]{1,80}\Z")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}\Z")
CONV_RE = re.compile(r"^q[0-9a-f]{10}\Z")       # a quick chat (quick.py CONV_RE)
# the person's own sentence for a start (actions_work.py start_noted), on the item before the agent reads it
START_NOTE = "Start note:"
STAMP_RE = re.compile(r"^(\d{8}T\d{6}Z)")
ANSWER_VERBS = ("note", "close", "executed", "failed")
MODES = ("go", "report", "context")
# what the agent started with when the cockpit chose it (launch.py), and who decided the start when it was not the
# person's own click (by: suggestion, batch, instruction), kept for the Activity tab
PICK_FIELDS = ("model", "effort", "routed_by", "by")


class Launches:
    def __init__(self, state_dir: Path, clock: Callable[[], float]):
        self.path = Path(state_dir) / "launches.json"
        self.clock = clock
        self.lock = threading.Lock()
        data = read_json(self.path)
        items = data.get("launches") if isinstance(data, dict) else None
        self._items: list = [x for x in items if isinstance(x, dict) and isinstance(x.get("key"), str)] if isinstance(items, list) else []

    def all(self) -> list:
        with self.lock:
            return [dict(x) for x in self._items]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.path, {"v": 1, "launches": self._items})

    def record(self, entries: list) -> None:
        """Keep the starts that ran: [{key, item, title, mode, model?, effort?, routed_by?, by?, conv?}], newest first;
        `conv` is the quick chat a start was handed on from, so its card leads back to that question"""
        now = self.clock()
        with self.lock:
            for e in entries:
                if not (isinstance(e.get("key"), str) and isinstance(e.get("item"), str)):
                    continue
                self._items = [x for x in self._items if x["key"] != e["key"]]
                self._items.insert(0, {"key": e["key"], "item": e["item"], "title": str(e.get("title") or e["item"])[:200],
                                       "mode": e.get("mode") if e.get("mode") in MODES else "go", "at_ms": now,
                                       # what the agent started with, when the cockpit chose it (launch.py)
                                       **{k: e[k] for k in PICK_FIELDS if isinstance(e.get(k), str)},
                                       **({"conv": e["conv"]} if isinstance(e.get("conv"), str) and CONV_RE.match(e["conv"]) else {})})
            self._items = [x for x in self._items if now - float(x.get("at_ms") or 0) < KEEP_MS][:KEEP_MAX]
            self._save()

    def mark(self, key: str, stage: str) -> bool:
        """True once per start and stage: whether that stage is still to be written to the item's log"""
        with self.lock:
            for x in self._items:
                if x["key"] == key:
                    done = x.setdefault("logged", [])
                    if stage in done:
                        return False
                    done.append(stage)
                    self._save()
                    return True
            return False

    def read(self, key: str, on: bool = True) -> bool:
        """Mark a start read (its result looked at: the group Finished, to read leaves it out), or not read again;
        False for a start the channel does not hold, or one already so"""
        with self.lock:
            for x in self._items:
                if x["key"] == key:
                    if bool(x.get("read_ms")) == on:
                        return False
                    if on:
                        x["read_ms"] = self.clock()
                    else:
                        x.pop("read_ms", None)
                    self._save()
                    return True
            return False

    def forget(self, key: str) -> bool:
        """Take a start out of the return channel"""
        with self.lock:
            before = len(self._items)
            self._items = [x for x in self._items if x["key"] != key]
            if len(self._items) == before:
                return False
            self._save()
            return True


def _stamp_ms(name: str) -> float | None:
    m = STAMP_RE.match(name)
    if not m:
        return None
    return dt.datetime.strptime(m.group(1), "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc).timestamp() * 1000


def inbox_answers(root: Path, item: str, since_ms: float) -> list:
    """The note, close, executed and failed events of an inbox item after a moment, oldest first"""
    if not INBOX_ID_RE.match(item):
        return []
    folder = Path(root) / "work" / "inbox" / item / "events"
    if not folder.is_dir():
        return []
    out = []
    for path in sorted(folder.glob("*.yaml")):
        at = _stamp_ms(path.name)
        if at is None or at < since_ms:
            continue
        try:
            ev = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError):
            continue
        if isinstance(ev, dict) and ev.get("verb") in ANSWER_VERBS:
            text = ev.get("text") or ev.get("note") or ""
            if ev["verb"] == "note" and str(text).strip().startswith((*OWN_HEADS, START_NOTE)):
                continue   # the cockpit's own start and "no word" lines, in any language, and the person's order are no answer
            out.append({"verb": ev["verb"], "text": str(text).strip()[:600], "at_ms": at, "by": str(ev.get("by") or "")})
    return out


NOTE_RE = re.compile(r"^- (\d{4}-\d{2}-\d{2}): (.+)$")


def _task_files(root: Path, slug: str) -> list:
    work = Path(root) / "work"
    return [work / "tasks" / slug / "STATUS.md", work / "streams" / slug / "STATUS.md",
            *sorted(work.glob(f"done/*/{slug}/STATUS.md"))]


def task_result(root: Path, slug: str, since_ms: float) -> dict | None:
    """The newest result line on a task's notes (task.py note: `- YYYY-MM-DD: <text>`) dated on or after the
    day of the start and after the cockpit's own start line of that day, if it wrote one (a note carries a day
    only: a result line of an earlier start that day stands before it), as {kind: note, text}; at_ms stays None"""
    if not SLUG_RE.match(slug):
        return None
    since = dt.date.fromtimestamp(since_ms / 1000).isoformat()
    for path in _task_files(root, slug):
        try:
            body = path.read_text(encoding="utf-8")
        except OSError:
            continue
        found = re.search(r"^## Notes\s*$(.*?)(?=^## |\Z)", body, flags=re.M | re.S)
        lines = [NOTE_RE.match(ln.strip()) for ln in (found.group(1).splitlines() if found else [])]
        notes = [m.group(2).strip() for m in lines if m and m.group(1) >= since]
        starts = [i for i, text in enumerate(notes) if text in START_LINES]
        hits = [text for text in notes[starts[-1] + 1 if starts else 0:] if text.startswith(RESULT_HEADS)]
        if hits:
            return {"kind": "note", "text": hits[-1][:600], "key": None, "at_ms": None}
    return None


def _asks(tab: dict) -> bool:
    """Whether a tab that stopped working asks something: a dialog the terminal reports, or a question read off
    its screen (asks.py). Only last words read that ask nothing, or a shell its agent left, make it idle:
    nothing read (no screens, the questions off, not read yet) may ask, as model.is_idle has it"""
    if tab.get("state") == "shell":
        return False
    ask = tab.get("ask")
    if tab.get("state") == "needs-you" or not ask:
        return True
    return bool(ask.get("yes_no") or ask.get("options") or ask.get("draft"))


def task_done(root: Path, slug: str) -> bool:
    if not SLUG_RE.match(slug):
        return False
    return any(Path(root, "work", "done").glob(f"*/{slug}/STATUS.md"))


# the verbs that end an item (inbox.py owns them) and the one that takes an end back
EVENT_VERB_RE = re.compile(r"-(" + "|".join(sorted([*TERMINAL, "reopen"])) + r")\.yaml\Z")


def _last_end(root: Path, item: str) -> tuple[bool, float | None]:
    """(ended, when) of an inbox item from its event names: ended while its last end (closed, executed,
    dropped or rejected) is not followed by a reopen; `when` is None when that name carries no stamp"""
    if not INBOX_ID_RE.match(item):
        return False, None
    folder = Path(root) / "work" / "inbox" / item / "events"
    try:
        ends = [(m.group(1), p.name) for p in sorted(folder.iterdir()) if (m := EVENT_VERB_RE.search(p.name))]
    except OSError:
        return False, None
    if not ends or ends[-1][0] == "reopen":
        return False, None
    return True, _stamp_ms(ends[-1][1])


def end_event(root: Path, item: str) -> dict | None:
    """The last end of an inbox item not taken back since (closed, executed, dropped or rejected), as {verb, by, text,
    at_ms}: who ended it (`check`: its own closes_when, inbox.py check) and what it said; None while it is open"""
    if not INBOX_ID_RE.match(item):
        return None
    folder = Path(root) / "work" / "inbox" / item / "events"
    try:
        ends = sorted((p for p in folder.iterdir() if EVENT_VERB_RE.search(p.name)), key=lambda p: p.name)
    except OSError:
        return None
    if not ends:
        return None
    verb = EVENT_VERB_RE.search(ends[-1].name).group(1)
    if verb == "reopen":
        return None
    try:
        ev = yaml.safe_load(ends[-1].read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        ev = None
    ev = ev if isinstance(ev, dict) else {}
    return {"verb": verb, "by": str(ev.get("by") or ""), **({"via": ev["via"]} if ev.get("via") in PERSON_VIA else {}),
            "text": " ".join(str(ev.get("text") or ev.get("note") or "").split())[:600],
            "at_ms": _stamp_ms(ends[-1].name)}


# the words inbox.py check writes when an item's closes_when holds (inbox.py Inbox.check)
CHECK_TEXT = "closes_when holds"
# who the person is in an item's events: the cockpit acts as web (BRIDGE_ACTOR), the command line as cli
PERSON_BY = ("web", "cli")
# and a button on the phone: the event names the person and the channel (`by: ada`, `via: signal`)
PERSON_VIA = ("telegram", "signal")


def plain_line(kind: str, result: dict | None, end: dict | None, lang: str) -> str:
    """What became of a done start in plain words (module doc): `kind` inbox or task, `result` the start's answer,
    `end` its item's last end (end_event)"""
    w = _words(lang)["plain"]
    res = result or {}
    text = " ".join(str(res.get("text") or "").split())
    if res.get("kind") == "note" and text:
        return _without_head(text)
    if res.get("kind") == "filed" and text:
        return w["filed"].format(text=text)
    if kind == "task":
        return w["task_done"]
    e = end or {}
    verb, by = e.get("verb") or res.get("kind"), e.get("by") or res.get("by") or ""
    said = " ".join(str(e.get("text") or text or "").split())
    if verb == "close" and (by == "check" or said == CHECK_TEXT):
        return w["check"]
    base = {"close": w["closed_you"] if by in PERSON_BY or e.get("via") in PERSON_VIA else w["closed"], "executed": w["executed"], "failed": w["failed"],
            "drop": w["dropped"], "reject": w["rejected"]}.get(verb, w["ended"])
    return f"{base} ({_without_head(said)[:300]})" if said and said != CHECK_TEXT else base


def _without_head(text: str) -> str:
    """A note's words without the head the channel puts before them (Result:, Question:, in either language)"""
    for head in (*RESULT_HEADS, *QUESTION_HEADS):
        if text.startswith(head):
            return text[len(head):].strip()
    return text


def ended_at(root: Path, item: str) -> float | None:
    """When an inbox item was ended and not reopened since, in ms; None while it is open, and None as well
    when its end carries no readable time: "closed at an unknown moment" never counts as closed after a start"""
    ended, at = _last_end(root, item)
    return at if ended else None


_ended_at = ended_at   # the older private name


def inbox_settled(root: Path, item: str) -> bool:
    """An inbox item that is ended, and not reopened since: read from its event names, whenever it was"""
    return _last_end(root, item)[0]


def tab_settled(root: Path, tab: dict) -> str | None:
    """Whether a tab has nothing left to do, and why: its inbox item is settled ("item", "dropped" when it was closed
    as not done: Obsolete, a drop or a reject) or its task moved to work/done/ ("task"). Read from the Bridge, never
    from the tab"""
    item, slug = tab.get("item"), tab.get("slug")
    if isinstance(item, str) and item and inbox_settled(root, item):
        end = end_event(root, item) or {}
        return "dropped" if TERMINAL.get(str(end.get("verb") or "")) == "dropped" else "item"
    if isinstance(slug, str) and slug and task_done(root, slug):
        return "task"
    return None


def tab_behind(root: Path, tab: dict, task: str | None = None) -> dict | None:
    """What still stands behind a tab and can be done with it: its open task (a folder under work/tasks/, never a
    stream) and its open inbox item (there, not ended), as {task, item}, each None where it has none; None when
    neither stands. Read from the Bridge by the tab's binding (its slug, its item), never from the tab's words; a
    tab known by its name alone (no slug) takes `task`, the task of the session that works in it (server.py tab_tasks)"""
    item, slug = tab.get("item"), tab.get("slug") or task
    task = slug if isinstance(slug, str) and SLUG_RE.match(slug) and (Path(root, "work", "tasks", slug, "STATUS.md")).is_file() else None
    open_item = (item if isinstance(item, str) and INBOX_ID_RE.match(item) and Path(root, "work", "inbox", item).is_dir()
                 and not inbox_settled(root, item) else None)
    return {"task": task, "item": open_item} if task or open_item else None


def _tab_for(item: str, tabs: list) -> dict | None:
    mine = [t for t in tabs if not t.get("is_control") and (t.get("slug") == item or t.get("item") == item)]
    order = {"needs-you": 0, "waiting": 1, "working": 2, "shell": 3}
    mine.sort(key=lambda t: order.get(t.get("state"), 4))
    return mine[0] if mine else None


def build(launches: list, tabs: list, rows: dict, root: Path, now: float, lang: str = "en") -> list:
    """Where each start stands, newest first, at most SHOW_MAX; a done one with its plain sentence (module doc)"""
    out = []
    for x in launches[:SHOW_MAX]:
        item, at = x["item"], float(x.get("at_ms") or 0)
        tab = _tab_for(item, tabs or [])
        result, done = None, False
        if tab and tab.get("filed_by"):
            filed = rows.get(tab["filed_by"]) or {}
            result = {"kind": "filed", "text": filed.get("title") or tab["filed_by"], "key": tab["filed_by"], "at_ms": None}
        if INBOX_ID_RE.match(item):
            ended = ended_at(root, item)
            done = ended is not None and ended >= at     # closed, executed, dropped or rejected since the start
            for ev in inbox_answers(root, item, at):
                if ev["text"] or not result:
                    result = {"kind": ev["verb"], "text": ev["text"], "key": None, "at_ms": ev["at_ms"]}
        else:
            done = task_done(root, item)
            if not result:
                result = task_result(root, item, at)
        if result and not done and result["kind"] == "note" and str(result.get("text") or "").startswith(QUESTION_HEADS):
            result["asks"] = True
        if (result and result.get("asks") and not done and tab and tab.get("state") not in ("working", "needs-you")
                and float(tab.get("since_ms") or 0) > float(result.get("at_ms") or 0) + ANSWERED_MS and not _asks(tab)):
            # still since well after its question, with nothing asked on its screen: answered in the tab meanwhile
            result.pop("asks")
            stage = "idle"
        elif done:
            stage = "done"
        elif result and result.get("asks") and not (tab and tab.get("state") == "working"):
            stage = "asks"
        elif result and result.get("asks"):
            stage = "working"     # its tab took the question up again
        elif result:
            stage = "result"
        elif tab and tab.get("state") == "working":
            stage = "working"
        elif tab:
            stage = "asks" if _asks(tab) else "idle"
        elif now - at < GRACE_MS:
            stage = "started"
        else:
            stage = "lost"
        out.append({"key": x["key"], "item": item, "title": x.get("title") or item, "mode": x.get("mode", "go"), "at_ms": at,
                    "conv": x.get("conv"),
                    "stage": stage, "in_briefing": x["key"] in rows,
                    "tab": {"ref": tab["ref"], "state": tab.get("state"), "since_ms": tab.get("since_ms"),
                            "last": str(tab.get("last") or "")[:300]} if tab else None,
                    "result": result, **_done_words(x, item, stage, result, root, lang)})
    return out


#: written again at least this often while the set stays the same, so the briefing knows the cockpit still runs
RUNNING_REFRESH_MS = 5 * 60 * 1000


def running_keys(returns: list, tabs: list) -> list:
    """The row keys an agent works on now, the Bridge's in I'll do as running (the page's lane): a start that is
    starting or at work, and a tab at work bound to a task or an inbox item"""
    keys = {r["key"] for r in returns or [] if r.get("stage") in ("started", "working") and isinstance(r.get("key"), str)}
    for t in tabs or []:
        if t.get("is_control") or t.get("state") != "working":
            continue
        if isinstance(t.get("slug"), str) and SLUG_RE.match(t["slug"]):
            keys.add(f"task:{t['slug']}")
        if isinstance(t.get("item"), str) and INBOX_ID_RE.match(t["item"]):
            keys.add(f"inbox:{t['item']}")
    return sorted(keys)


def write_running(state_dir: Path, keys: list, now_ms: float) -> bool:
    """<state_dir>/running.json, what the printed briefing reads (briefing.py running_record) to put a running point
    in I'll do as the page does: written when the keys change and every RUNNING_REFRESH_MS; True when written"""
    path = Path(state_dir) / "running.json"
    old = read_json(path)
    if (isinstance(old, dict) and old.get("keys") == keys
            and now_ms - float(old.get("at_ms") or 0) < RUNNING_REFRESH_MS):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, {"v": 1, "at_ms": int(now_ms), "keys": keys})
    return True


def _done_words(x: dict, item: str, stage: str, result: dict | None, root: Path, lang: str) -> dict:
    """A done start's plain sentence, when its item ended and when the person read it; nothing for any other stage"""
    if stage != "done":
        return {}
    inbox = bool(INBOX_ID_RE.match(item))
    end = end_event(root, item) if inbox else None
    return {"plain": plain_line("inbox" if inbox else "task", result, end, lang), "ended_ms": end.get("at_ms") if end else None,
            "read_ms": x.get("read_ms")}


LINES = {code: TABLES[code]["returns"] for code in TABLES}   # the words live in text.py
OWN_HEADS = tuple(f"{w['head']}:" for w in LINES.values())
RESULT_HEADS = tuple(f"{w['result']}:" for w in LINES.values())
QUESTION_HEADS = tuple(f"{w['question']}:" for w in LINES.values())
START_LINES = frozenset(f"{w['head']}: {w['start'].format(mode=w['mode'].get(mode, mode))}"
                         for w in LINES.values() for mode in MODES)


def _words(lang: str) -> dict:
    return LINES["de" if str(lang).startswith("de") else "en"]


def start_line(mode: str, lang: str, word: str | None = None) -> str:
    """The note a start leaves in its item's own log; `word` names the act as the page did (Do it of the four answers,
    round 2: it still said "AI machen lassen"), else the mode's own word"""
    w = _words(lang)
    return f"{w['head']}: {w['start'].format(mode=word or w['mode'].get(mode, mode))}"


def log_line(r: dict, lang: str) -> tuple[str, str, str] | None:
    """(task|inbox, id, text) to write for a start's stage, or None when nothing new is to be said"""
    w = _words(lang)
    item, stage, result = r["item"], r["stage"], r.get("result") or {}
    kind = "inbox" if INBOX_ID_RE.match(item) else "task"
    if stage == "lost":
        return kind, item, f"{w['head']}: {w['lost']}"
    if stage == "result" and result.get("kind") == "filed":
        return kind, item, f"{w['head']}: {w['filed'].format(text=' '.join(str(result.get('text') or '').split())[:160], key=result.get('key'))}"
    return None
