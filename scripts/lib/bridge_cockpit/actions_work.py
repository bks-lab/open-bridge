# SPDX-License-Identifier: MIT
"""Verbs on inbox items and tasks: start, put off, hide, drop, close, reopen, review, note, approve, teams, and the
files tab's question to its records.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import threading

from .. import inbox_listen, work_find as wf
from . import activity as act
from . import delegations as dg
from . import model as m
from .describe import _module
from .details import INBOX_ID_RE, inbox_facts, split_front
from .history import REOPEN_AS, item as history_item
from .actions_base import (CLOSE_TIMEOUT, DATE_RE, DECLINED_REASONS, LIST_DAY, MERGE_MAX, SHORT_TIMEOUT, SLUG_RE, TEAM_RE, ActionError, Ctx,
                           bad_arg, row_go)
from .quick import MODELS
from .text import TABLES

FILES_ASK_TIMEOUT = 90
# the one write path to a GitHub board (skills/github-projects-manager): a few gh calls, each read back
ISSUE_SCRIPT = "skills/github-projects-manager/scripts/issue_transition.py"
ISSUE_TIMEOUT = 120
ISSUE_REF_RE = re.compile(r"^[\w.-]{1,100}/[\w.-]{1,100}#\d{1,9}\Z")
# the issues a board script works on now: one run per issue, a second click (a reload, another window) waits
_ISSUES_MOVING: set[str] = set()
_ISSUES_LOCK = threading.Lock()
_ISSUES_CHECKING: set[str] = set()
# one question to the records at a time (v_files_ask), on a lock of its own, never the write lock
_FILES_ASKING = threading.Lock()
# one question to the history at a time (v_timeline_ask), on a lock of its own as well
_TIMELINE_ASKING = threading.Lock()


def record_check(app, words: list[str], themes, path: str, slug: str, kind: str) -> dict:
    """What the block list says of one record (cockpit.files_search.block): its front matter, title, row, theme, the
    text a question would send (work_find.ask_text) and `held`, the words any of them holds: its area (front matter
    and row, every area name), context, theme, path, title and that text, so a word in the body or in `related:`
    holds it as well. A word also matches inside a longer one (Steuer holds Steuerberater and Steuerung alike): it
    holds back more, never less. The question (v_files_ask) and the records the page lists (GET /api/records) both
    read it, so the page counts what the server sends"""
    whole = wf.status_text(app.root, path)      # read once, by the search's rules (no symlink, no huge file)
    front = wf.front_from(whole)
    title = wf.title_from(whole, slug)
    row = {} if kind == "done" else ((app.collector.resolve(f"task:{slug}") or {}).get("out") or {})
    theme = app.themes.theme_name(themes, f"task:{slug}")
    text = (whole or "")[:wf.ASK_TEXT_MAX]
    held = wf.held_by([front.get("area"), front.get("context"), row.get("area"), *(row.get("area_names") or []),
                       theme, path, title, text], words)
    return {"front": front, "title": title, "row": row, "theme": theme, "text": text, "held": held}


def merge_marks(slug: str) -> tuple[str, str]:
    """The two lines a merged section stands between in the kept task's STATUS.md, as task.py merge writes them
    (task.py _marks); an undo is only taken while both are there"""
    return f"<!-- merged-from: {slug} -->", f"<!-- /merged-from: {slug} -->"


class WorkVerbs:
    """A part of Actions (actions.py), which holds the registry and the helpers called here."""

    def guard_was(self, keys: list, was: str) -> None:
        """An answer reaches only the point as the page saw it (`was`): an inbox item that ended or was put off or
        taken back since, or a task whose status moved (another browser parked or closed it), refuses the answer
        before anything is written. A row of any other kind, or one the files cannot tell, is not compared."""
        moved = ActionError(409, "point_moved", self.tx["point_moved"], None)
        today = self.today().isoformat()
        for key in keys:
            if not isinstance(key, str):
                continue
            row = self.entry(key, "keys")["row"]
            if row.get("inbox_id"):
                facts = inbox_facts(self.app.root, str(row["inbox_id"]))
                if facts is None:
                    continue
                now = "ended" if facts.get("ended") else "deferred" if (facts.get("deferred") or "") > today else "active"
                if now != ("deferred" if was == "deferred" else "active"):
                    raise moved
            elif row.get("task"):
                status = self.task_status(self.slug(row))
                if status is None or (was in ("doing", "review", "backlog") and status != was):
                    raise moved
            if not row.get("inbox_id") and (str(self.app.store.hidden().get(key) or "") > today or key in self.app.store.dismissed()):
                # put off or settled in the cockpit since the page saw it (round 1: a Later in one browser and a
                # Done 50 ms later in another both ran)
                raise moved

    def refuse_approved(self, rows: list[dict]) -> None:
        """A yes already given runs on the next pass: no start verb goes at the same item a second time."""
        if any(row.get("inbox_state") == "approved" for row in rows):
            raise self.not_applicable("an approved item runs on its own; take the yes back first", "keys")

    def start_noted(self, ctx: Ctx, entries: list[dict], note: str, mode: str, target: str, word: str | None = None) -> None:
        """A start with the person's sentence. A row whose agent tab runs gets the sentence typed into that tab;
        every other row gets it on the item first ("Start note: ..."), and the agent is told to read it before
        anything else (workplace.py launch --start-note). A tab that asks something takes no text: it is refused
        before anything is written."""
        for e in entries:
            tab = e.get("tab")
            if tab and m.is_live(tab) and tab.get("state") == "needs-you":
                raise self.not_applicable("the tab asks you something; answer it there first", "keys")
        rows = []
        for e in entries:
            tab = e.get("tab")
            if tab and m.is_live(tab):
                # kept on the item too: typed into a tab, the sentence would otherwise live only on a screen
                if self.send_to(ctx, tab, note):
                    self.write_note(ctx, e["row"], self.tx["tab_note"].format(text=note))
            else:
                rows.append(e["row"])
        rows = [r for r in rows if m.launch_item(r) is not None] + self.file_all(ctx, rows)
        # the start's own note is no activity on a task: a nudge that only drafts left the briefing's waiting days at 0
        started = [r for r in rows if self.write_note(ctx, r, f"Start note: {note}", quiet=True)]
        if started:
            self.launch(ctx, started, mode, target, word=word, start_note=True)

    def write_note(self, ctx: Ctx, row: dict, text: str, quiet: bool = False) -> bool:
        """The person's sentence, or a decision with it, where the row lives: an inbox item's notes, a task's or a
        stream's notes, and for any other row (an issue, a deadline) a row in work/log.md, since it has no place of
        its own here and its source stays as it is."""
        if row.get("inbox_id"):
            item = self.inbox_id(row)
            run = ctx.call("inbox.note", item, self.inbox("note", item, "--", text), SHORT_TIMEOUT)
        elif row.get("task"):
            slug = self.slug(row)
            run = ctx.call("task.note", slug, self.task_cmd("note", slug, *(["--quiet"] if quiet else []), "--", text), SHORT_TIMEOUT)
        else:
            ref = str(row.get("ref") or "")
            # the repo of an issue, else the source the row came from (an application, a protocol)
            context = (ref.split("#")[0].rsplit("/", 1)[-1] if "#" in ref else str((row.get("sources") or [""])[0])) or "cockpit"
            label = str(row.get("title") or row["key"])[:120] + (f" ({ref})" if ref else "")
            run = ctx.call("task.log_row", row["key"], self.task_cmd("log", "--", context, f"{label} · {text}"), SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["note_failed"].format(err=m.short(run.err, 100)), bad=True)
        return run.ok

    def v_do_it(self, ctx: Ctx, keys: list[str], target: str | None = None, note: str | None = None,
                yes: bool = False, said: str | None = None, saw: str | None = None) -> None:
        """Let the AI do it: a your-yes item with an action of its own is approved, everything else started on.
        With `yes` (Do's first answer) it is the briefing's yes (control.md: yes = inbox.py approve): every inbox item
        but an only-you one is approved, so the briefing no longer asks for it, and the Bridge starts on the ones
        whose yes nothing would run (no action of their own, no tab at work on them)."""
        entries = self.entries(keys)
        rows = [e["row"] for e in entries]
        if said or saw:
            if not yes or note or not said:
                raise self.not_applicable("`said` goes with a plain yes", "said")
            self.yes_as_said(ctx, rows, said, target, saw)
            return
        if yes and not note and rows and all(r.get("inbox_state") == "approved" for r in rows):
            # Do it in I'll do on an item whose yes is given: it starts now instead of on the next pass (round 3 of the
            # four answers: the bucket promised it, the card had no Do it)
            self.run_now(ctx, entries, target)
            return
        self.refuse_approved(rows)
        if note:
            # a sentence of the person's is an order for an agent, never the item's own canned action
            self.start_noted(ctx, entries, note, "go", target or self.app.cfg.target)
            return
        working = {e["row"]["key"] for e in entries if e.get("tab") and m.is_live(e["tab"])}
        rows = [r for r in rows if m.launch_item(r) is not None] + self.file_all(ctx, rows)
        if yes:
            approve = [r for r in rows if r.get("inbox_id") and r.get("gate") != "only-you"]
            rest = [r for r in rows if (r not in approve or not r.get("has_action")) and r["key"] not in working]
        else:
            approve = [r for r in rows if r.get("inbox_id") and r.get("gate") == "your-yes" and r.get("has_action")]
            rest = [r for r in rows if r not in approve]
        yes_given = [r for r in approve if self.approve(ctx, r)]
        rest = [r for r in rest if r not in approve or r in yes_given]
        if yes:
            # the one who asked listens (inbox.py listen) and is told of the yes: no agent beside it
            rest = [r for r in rest if r not in yes_given or not inbox_listen.listening_for(self.app.root, r["inbox_id"])]
        if yes and yes_given and "launch" not in self.app.driver_caps():
            # the yes is the answer, as the briefing's is (approve, then the runner's pass): without a terminal to start
            # an agent in, nothing beside it is tried, so a yes that went through never reads as a failure (round 2 of
            # the four answers: "Freigegeben" stood beside "Die Aktion ging nicht")
            rest = [r for r in rest if r not in yes_given]
        if rest:
            self.launch(ctx, rest, "go", target or self.app.cfg.target)
        if not approve and not rest and not ctx.failed:
            ctx.note(self.tx["nothing_to_do"])

    def still_asked(self, ids: list) -> list[dict]:
        """These inbox items as a new reading of the inbox has them, each still open in the strict sense: not approved,
        put off or ended. Called under the write lock, right before the write"""
        self.app.inbox_cache = (0.0, None)      # a click a moment ago in another browser counts
        listing = self.app.inbox_listing()
        if listing is None:
            raise ActionError(503, "inbox_silent", self.tx["inbox_silent"], None)
        items = {i.get("id"): i for i in listing if isinstance(i, dict)}
        found = [items.get(i) or {} for i in ids]
        if any(i.get("state") != "open" for i in found):
            raise ActionError(409, "point_moved", self.tx["point_moved"], None)
        return found

    def yes_as_said(self, ctx: Ctx, rows: list[dict], said: str, target: str | None, saw: str | None) -> None:
        """The yes of a page that said beforehand what it does (delegations.py yes_plan), worked out again at the click:
        an agent starts only where both say so, a command runs only when it is the one the page showed. Anything that
        moved on since refuses the yes or leaves it at the approval; `yes_did` of the answer is what it came to,
        `failed` with `yes_failed` (why) when the yes went in and the agent did not start."""
        found = self.still_asked([r.get("inbox_id") for r in rows]) if all(r.get("inbox_id") for r in rows) else []
        if not found or any(i.get("gate") == "only-you" for i in found):
            raise self.not_applicable("a yes with `said` goes to inbox items a yes can approve", "keys")
        plans = [self.app.delegations.yes_plan(i) for i in found]
        if said == "start" and any(p["do"] == "start" for p in plans):
            self.app.tabs.poll(asks=False)      # whoever came since the last look counts
            plans = [self.app.delegations.yes_plan(i) for i in found]
        if any(p["do"] == "run" and (said != "run" or p["saw"] != saw) for p in plans):
            raise ActionError(409, "command_moved", self.tx["command_moved"], None)
        did = []
        for row, plan in zip(rows, plans):
            does = plan["do"] if plan["do"] == said else "approve"
            if not self.approve(ctx, row, None if does == "run" else self.tx["approved_only"]):
                return
            self.app.delegations.on_answer()
            if does == "start" and self.launch(ctx, [row], "go", target or self.app.cfg.target) == "failed":
                does = "failed"
                ctx.extra["yes_failed"] = self.app.scrub(re.sub(r"^ERROR:?\s*", "", ctx.start_report))
            did.append(does)
        ctx.extra["yes_did"] = did[0] if len(set(did)) == 1 else "approve"

    def run_now(self, ctx: Ctx, entries: list[dict], target: str | None) -> None:
        """Approved items started now: one with an action of its own by the runner's pass (inbox.py run, as the
        briefing runs a yes), any other by an agent, unless a tab already works on it"""
        rows = [e["row"] for e in entries]
        working = {e["row"]["key"] for e in entries if e.get("tab") and m.is_live(e["tab"])}
        if any(r.get("has_action") for r in rows):
            run = ctx.call("inbox.run", "run", self.inbox("run"), CLOSE_TIMEOUT)
            if not run.ok:
                ctx.note(self.tx["later_failed"].format(err=m.short(run.err, 100)), bad=True)
                return
        rest = [r for r in rows if not r.get("has_action") and r["key"] not in working and m.launch_item(r) is not None]
        if rest:
            self.launch(ctx, rest, "go", target or self.app.cfg.target)
        if not ctx.failed:
            ctx.note(self.tx["run_now"].format(title=m.short(rows[0]["title"], 60)))
        ctx.delta()
        self.app.collector.request("both")

    def v_coordinator_start(self, ctx: Ctx, slug: str, saw: str | None = None, anyway: str | None = None) -> None:
        """The coordinator of a task again, on a click only, and never beside anybody who works on the task or listens.
        `saw`: the note on what comes next that the page showed; it may say by now not to go on. `anyway`: "Start anyway",
        confirmed beside the sessions that may be its coordinator (delegations.py anyway_of), exactly those"""
        self.app.tabs.poll(asks=False)
        task = next((t for t in self.app.delegations.tasks() if t["slug"] == slug), None)
        if task is None:
            raise self.not_applicable("a coordinator starts on an open task with parts", "slug")
        if saw is not None and saw != (task["next_said"] or ""):
            raise ActionError(409, "point_moved", self.tx["next_moved"], None)
        page = self.app.delegations
        if not page.unheld(slug):
            raise ActionError(409, "coordinator_there", self.tx["coordinator_there"], None)
        maybe = page.candidates(slug)            # a session tied to nothing works: it may be the coordinator
        if maybe and anyway != dg.anyway_of(maybe):
            raise ActionError(409, "coordinator_unseen", self.tx["coordinator_unseen"].format(names=", ".join(x["name"] for x in maybe[:5])), None)
        self.start_coordinator(ctx, slug, task["title"])

    def start_coordinator(self, ctx: Ctx, slug: str, title: str) -> None:
        """What a start came to stands on the task's card until one works (delegations.py `failed`)"""
        page, why = self.app.delegations, None
        page.start_begins(slug)
        try:
            came = self.launch(ctx, [{"key": f"task:{slug}", "task": slug, "title": title}], "delegate", "workspace", word=self.tx["launch_delegate"])
            if came in ("failed", "manual"):
                why = self.app.scrub(re.sub(r"^ERROR:?\s*", "", ctx.start_report) or ctx.notes[-1])
        finally:
            page.start_came(slug, why)

    def v_project_new(self, ctx: Ctx, form: str, goal: str, released: str | None = None, name: str | None = None,
                      area: str | None = None, session: str | None = None) -> None:
        """The form "New project": a task from what the person typed (task.py new --goal), then its coordinator; with
        `session` that session is linked to the task instead, and nothing starts. One form makes one project, whoever
        sends it again and whenever: its slug is kept before the task is written, so also a write that was cut off or
        answered too late is found again. `project` of the answer names the task once it is there"""
        store, app = self.app.store, self.app
        mark = hashlib.sha256(json.dumps([goal, released, name, area, session]).encode("utf-8")).hexdigest()[:16]
        kept = store.project_form(form) or {}
        slug = kept.get("slug") or ""
        written = bool(slug) and app.task_open(slug)
        if kept.get("made") or written:
            if kept["mark"] != mark:
                raise ActionError(409, "project_made", self.tx["project_made"].format(slug=slug))
            if kept.get("made"):
                ctx.subject, ctx.extra["project"] = slug, {"slug": slug, "again": True}
                ctx.note(self.tx["project_there"].format(slug=slug), go={"kind": "item", "key": f"task:{slug}"})
                return
        place = next((n for n in app.cfg.areas if app.access.canon(n) == app.access.canon(area)), None) if area else None
        if area and not place:
            raise bad_arg("area", "not an area")
        if session is None and "launch" not in app.driver_caps():
            raise ActionError(503, "driver_cannot", "the terminal driver cannot launch a tab")
        if session is not None and (app.delegations.session_of(session) is None or app.delegations.taken(session)):
            raise ActionError(409, "stale_row", self.tx["project_session"], "session")
        tasks = _module("_cockpit_task", "task.py")
        title = tasks.project_headline(goal, name)
        if not written:
            slug = tasks.project_slug(app.root, goal, name)
            store.set_project_form(form, slug, mark, False)
            run = ctx.call("task.new", slug, self.task_cmd(
                "new", slug, f"--goal={goal}", *([f"--headline={name}"] if name else []), *([f"--released={released}"] if released else []),
                *([f"--area={place}"] if place else []), "--status", "doing", "--json"), CLOSE_TIMEOUT)
            if not run.ok and not app.task_open(slug):
                ctx.subject = slug
                ctx.note(self.tx["task_new_failed"].format(err=m.short(run.err, 100)), bad=True)
                return
        store.set_project_form(form, slug, mark, True)
        ctx.subject, ctx.extra["project"] = slug, {"slug": slug}
        ctx.note(self.tx["project_new"].format(title=m.short(title, 60)), go={"kind": "item", "key": f"task:{slug}"})
        ctx.delta()
        if session is not None:
            self.v_session_link(ctx, session, slug)
            app.delegations.on_answer()
            return
        self.start_coordinator(ctx, slug, title)

    def v_project_close(self, ctx: Ctx, slug: str, saw: str) -> None:
        """A project closed from its card, as task_close closes a task that is done. What stays behind is worked out again:
        a question, a step or somebody at work since the page showed it refuses the click, and so does a second one"""
        self.app.tabs.poll(asks=False)
        if all((self.app.root / "work" / kind / slug / "STATUS.md").is_file() for kind in ("tasks", "streams")):
            raise ActionError(409, "same_name", self.tx["project_twin"], None)     # its undo would find the name taken
        found = self.app.delegations.closing(slug)
        if found is None or found[1]["saw"] != saw:
            raise ActionError(409, "point_moved", self.tx["project_moved"], "saw")
        self.close_rows(ctx, [(m.task_row(slug, found[0]), {})], "done")
        self.app.delegations.on_answer()

    def session_name(self, session: str) -> str | None:
        found = self.app.delegations.session_of(session)
        return m.short(found.get("name") or session[:8], 40) if found else None

    def v_work_hide(self, ctx: Ctx, session: str) -> None:
        """"Not a project": the work of this session is not listed as recognised any more"""
        name = self.session_name(session)
        if name is None:
            raise ActionError(409, "stale_row", "no such session here", "session")
        self.app.store.hide_work(session)
        ctx.subject = session
        ctx.extra["undo"] = [{"title": name, "kind": "other", "undo": {"verb": "work_unhide", "args": {"session": session}}}]
        ctx.note(self.tx["work_hidden"].format(name=name))
        self.app.delegations.update()

    def v_work_unhide(self, ctx: Ctx, session: str) -> None:
        if not self.app.store.unhide_work(session):
            raise ActionError(409, "stale_row", "the session is not hidden", "session")
        ctx.subject = session
        ctx.note(self.tx["work_unhidden"].format(name=self.session_name(session) or session[:8]))
        self.app.delegations.update()

    def v_advise(self, ctx: Ctx, keys: list[str], note: str | None = None) -> None:
        if note:
            self.start_noted(ctx, self.entries(keys), note, "report", self.app.cfg.target)
            return
        rows = [e["row"] for e in self.entries(keys)]
        # a row with nothing to start on (an issue, a deadline) becomes an inbox item first, as for do_it:
        # it gets a tab of its own and never goes into a running session (14.10.)
        startable = [r for r in rows if m.launch_item(r) is not None] + self.file_all(ctx, rows)
        if startable:
            self.launch(ctx, startable, "report", self.app.cfg.target)

    def v_start_agent(self, ctx: Ctx, keys: list[str], note: str | None = None) -> None:
        """An agent tab that goes at the item at once ("go"), for an inbox item as for a task: unlike
        do_it it never approves an item's own action, unlike advise it does not stop at a report"""
        entries = self.entries(keys)
        rows = [e["row"] for e in entries]
        if any(m.launch_item(r) is None for r in rows):
            raise self.not_applicable("an agent starts on an inbox item or a task", "keys")
        self.refuse_approved(rows)
        if note:
            self.start_noted(ctx, entries, note, "go", self.app.cfg.target, word=self.tx["btn_start_agent"])
            return
        self.launch(ctx, rows, "go", self.app.cfg.target, word=self.tx["btn_start_agent"])

    def v_collect_context(self, ctx: Ctx, key: str, note: str | None = None) -> None:
        entry = self.entry(key)
        row = entry["row"]
        if m.launch_item(row) is None:
            raise self.not_applicable("collecting context needs an inbox item or a task")
        if note:
            self.start_noted(ctx, [entry], note, "context", self.app.cfg.target)
            return
        self.launch(ctx, [row], "context", self.app.cfg.target)

    def v_later(self, ctx: Ctx, key: str, until: str, text: str | None = None, revisit: bool = False,
                plan: bool = False, done: bool = False) -> None:
        """Put off until a day. An inbox item records its defer itself and keeps the sentence as a note; a task, a
        stream and any other row are only hidden here, so the decision is written where the row lives
        (write_note), with the sentence when there is one. With `revisit` (Work through's Revisit ▾ while the read
        marks are on) nothing is hidden or put off: the point is read now and comes back unread on that day
        (revisit_on); a person's page has no marks, so its Later stays as it was."""
        row = self.entry(key)["row"]
        if revisit and ctx.person is None and self.app.seen_on():
            self.revisit_on(ctx, row, until, text)
            return
        # the watch list (until LIST_DAY) is put off without a day: its words name the list, never the far day
        listed = until == LIST_DAY
        words = self.tx["list_note" if listed else "later_note"].format(until=until) + (f": {text}" if text else "")
        # every inbox item is put off, whatever its gate: hidden only, a free one would still run meanwhile
        if row.get("inbox_id"):
            item = self.inbox_id(row)
            if text and not self.write_note(ctx, row, words):
                return
            run = ctx.call("inbox.defer", item, self.inbox("defer", item, "--until", until), SHORT_TIMEOUT)
            if not run.ok:
                ctx.note(self.tx["later_failed"].format(err=m.short(run.err, 100)), bad=True)
                return
            # like a hide, a defer can be taken back from the note and the history (inbox_reopen)
            ctx.history.append(history_item(row["key"], row["title"], "inbox", "on the watch list" if listed else f"later until {until}", item))
            self.settle(ctx, row, self.tx["list_back" if listed else "planned_back" if plan else "later_back"].format(until=until))
            return
        if done:
            # a stream done for this time (its Done): out of sight until `until`, counted as done today, the stream
            # runs on; nothing is written where it lives, so the undo leaves no trace
            self.clear_twins(row["key"])
            self.app.store.hide(row["key"], until, str(row["title"]), done=True)
            ctx.history.append(history_item(row["key"], row["title"], "other", "done for this time"))
            ctx.note(self.tx["done_stream_note"].format(title=m.short(row["title"], 60)))
            return
        # a plain Later on a task is the cockpit's record only while the buckets are on (round 1: its undo left a note
        # and last_updated in STATUS.md); the classic page keeps its note (round 4: the switch off changes nothing). A
        # sentence the person wrote is kept where the row lives, any other row keeps its log line
        if text or not row.get("task") or not self.buckets_on():
            self.write_note(ctx, row, words)
        self.hide_until(ctx, row, until)

    def revisit_on(self, ctx: Ctx, row: dict, until: str, text: str | None) -> None:
        """Revisit (seen.py): read now, unread again on `until` or on something new before it. The sentence, when
        there is one, is a note where the row lives, written first so the mark takes it in as seen; without one the
        task or item is not touched. Undone by marking it unread again (seen_unread)"""
        key = row["key"]
        if text and not self.write_note(ctx, row, self.tx["revisit_note"].format(until=until) + f": {text}"):
            return
        self.app.seen.revisit(key, until, self.app.seen_markers([key])[key])
        ctx.history.append({"key": key, "title": str(row["title"])[:200], "kind": "other", "did": f"revisit on {until}",
                            "ident": key, "undo": {"verb": "seen_unread", "args": {"key": key}}, "undone_ms": None})
        ctx.note(self.tx["revisit_set"].format(until=until, title=m.short(row["title"], 60)))
        self.app.broadcast("seen", self.app.seen.state())

    def seen_guard(self) -> None:
        if not self.app.seen_on():
            raise ActionError(409, "seen_off", self.tx["seen_off"], None)

    def v_seen_read(self, ctx: Ctx, keys: list[str]) -> None:
        """Points read: opened (cockpit.flow.seen.open_reads auto), Read clicked, or Mark all read. Quiet: no note, no
        history; the mark keeps the markers each had now. A key need not be a row the model holds (a closed point
        opened on its own reads too)"""
        self.seen_guard()
        self.app.seen.read(self.app.seen_markers(keys))
        self.app.broadcast("seen", self.app.seen.state())

    def v_seen_unread(self, ctx: Ctx, key: str) -> None:
        """Mark unread (More ▾, key U), and the undo of a revisit: unread until it is opened again"""
        self.seen_guard()
        # the undo a revisit handed out is taken back once: a stale Undo in the history can no longer force it unread
        history = getattr(self.app, "history", None)
        if history is not None:
            history.mark_undone("seen_unread", key)
        if self.app.seen.unread(key):
            found = self.app.collector.resolve(key)
            title = ((found or {}).get("row") or {}).get("title") or key.split(":", 1)[-1]
            ctx.note(self.tx["seen_unread"].format(title=m.short(title, 60)))
        self.app.broadcast("seen", self.app.seen.state())

    def v_seen_focus(self, ctx: Ctx, key: str, on: bool) -> None:
        """Keep in focus: a doing task in focus counts as active (cockpit.flow.seen.active_days), whatever moved"""
        self.seen_guard()
        if self.app.seen.focus(key, on):
            found = self.app.collector.resolve(key)
            title = ((found or {}).get("row") or {}).get("title") or key.split(":", 1)[-1]
            ctx.note(self.tx["seen_focus_on" if on else "seen_focus_off"].format(title=m.short(title, 60)))
        self.app.broadcast("seen", self.app.seen.state())

    def v_runs_on(self, ctx: Ctx, keys: list[str], until: str, on: str | None = None) -> None:
        """"Runs on": quiet until a day, waiting on someone or something. An inbox item is put off with what
        it waits on (inbox.py defer --on), a task keeps doing with blocked_by and quiet_until (task.py wait),
        any other row is hidden until the day. Each can be taken back."""
        on = " ".join((on or "").split()) or None
        rows = [e["row"] for e in self.entries(keys)]
        for row in rows:     # a row gone with a refresh, or one whose id fails, refuses before anything is written
            if row.get("inbox_id"):
                self.inbox_id(row)
            elif row.get("task"):
                self.slug(row)
        for row in rows:
            title = m.short(row["title"], 60)
            if row.get("inbox_id"):
                item = self.inbox_id(row)
                run = ctx.call("inbox.defer", item, self.inbox("defer", item, "--until", until, *(["--on", on] if on else [])),
                               SHORT_TIMEOUT)
                if not run.ok:
                    ctx.note(self.tx["later_failed"].format(err=m.short(run.err, 100)), bad=True)
                    continue
                ctx.history.append(history_item(row["key"], row["title"], "inbox", f"runs on until {until}", item))
                self.settle(ctx, row, self.tx["runs_on_note"].format(until=until))
            elif row.get("task"):
                slug = self.slug(row)
                # what it waited on before, so the undo gives that back instead of clearing it (task.py wait --back)
                was = self.task_fields(slug, ("blocked_by", "blocked_since", "quiet_until"))
                kept = bool(was.get("blocked_by")) and not on
                trace = self.trace_of(slug, f"Runs on until {until}" + ("" if kept else f": {on or 'runs on'}"))
                run = ctx.call("task.wait", slug, self.task_cmd("wait", slug, "--until", until,
                                                              *(["--on", on] if on else []), "--json"), SHORT_TIMEOUT)
                if not run.ok:
                    ctx.note(self.tx["later_failed"].format(err=m.short(run.err, 100)), bad=True)
                    continue
                ctx.history.append({"key": row["key"], "title": str(row["title"])[:200], "kind": "task",
                                    "did": f"runs on until {until}", "ident": slug, "undone_ms": None,
                                    "work_kind": "stream" if row.get("stream") else "task",
                                    "undo": {"verb": "task_running", "args": {**self.wait_back(slug, was), **trace}}})
                ctx.note(self.tx["later_back" if self.buckets_on() else "runs_on_note"].format(until=until) + f": {title}")
                ctx.delta()
            else:
                self.write_note(ctx, row, self.tx["runs_on_note"].format(until=until) + (f": {on}" if on else ""))
                self.hide_until(ctx, row, until)
        self.app.collector.request("both")

    def v_work_on(self, ctx: Ctx, key: str, who: str, until: str, text: str | None = None) -> None:
        """In progress with someone until a check-in day (stage 4 of the one point view): an inbox item is put off
        with who has it and the check-in marker (inbox.py defer --on --check), a task's step goes to them with the day
        (task.py next --who --check, the step kept), any other row is hidden until the day; the sentence (What runs?)
        as a note. On the day the point comes back and asks how it stands. Each can be taken back."""
        who = " ".join(str(who or "").split())
        if not who or "\n" in str(who) or len(who) > 60:
            raise bad_arg("who", "one line of 1 to 60 characters: who has it")
        found = self.entry(key)
        row = found["row"]
        # with the read marks on (cockpit.flow.seen) the page calls it Hand over: the same check-in, its own words
        hand = self.app.seen_on() if hasattr(self.app, "seen_on") else False
        note_w, back_w = ("hand_over_note", "hand_over_back") if hand else ("work_on_note", "work_on_back")
        did = f"handed over to {who} until {until}" if hand else f"in progress with {who} until {until}"
        words = self.tx[note_w].format(who=who, until=until) + (f": {text}" if text else "")
        if row.get("inbox_id"):
            item = self.inbox_id(row)
            if not self.write_note(ctx, row, words):
                return
            run = ctx.call("inbox.defer", item, self.inbox("defer", item, "--until", until, "--on", who, "--check"), SHORT_TIMEOUT)
            if not run.ok:
                ctx.note(self.tx["later_failed"].format(err=m.short(run.err, 100)), bad=True)
                return
            ctx.history.append(history_item(row["key"], row["title"], "inbox", did, item))
            if self.buckets_on():
                # the point stays: with someone it waits on them, where the briefing lists it (round 2 of the four
                # answers: settled, it left every bucket while the briefing had it under Waiting on others)
                ctx.note(self.tx[back_w].format(who=who, until=until) + f": {m.short(row['title'], 60)}")
                ctx.delta()
                self.app.collector.request("both")
                return
            self.settle(ctx, row, self.tx[back_w].format(who=who, until=until))
            return
        if row.get("task"):
            slug = self.slug(row)
            step, cleared = self.step_for(slug, row)
            trace = self.trace_of(slug, f"In progress with {who}, check-in {until}", *([words] if text else []))
            run = ctx.call("task.next", slug, self.task_cmd("next", slug, *step, "--who", who, "--check", until, "--json"),
                           SHORT_TIMEOUT)
            if not run.ok:
                ctx.note(self.tx["owner_failed"].format(err=m.short(run.err, 100)), bad=True)
                return
            if text:
                self.write_note(ctx, row, words)
            # who had the step before: the undo gives it back (the card's next.who, else the owner)
            old_who = (((found.get("out") or {}).get("card") or {}).get("next") or {}).get("who")
            ctx.history.append({"key": row["key"], "title": str(row["title"])[:200], "kind": "task",
                                "did": did, "ident": slug, "undone_ms": None,
                                "work_kind": "stream" if row.get("stream") else "task",
                                "undo": {"verb": "task_next", "args": {**(cleared or {"slug": slug, "who": old_who or "me",
                                                                                     "clear_check": True}), **trace}}})
            ctx.note(self.tx[back_w].format(who=who, until=until) + f": {m.short(row['title'], 60)}")
            ctx.delta()
            self.app.collector.request("both")
            return
        self.write_note(ctx, row, words)
        self.hide_until(ctx, row, until)

    def v_task_next(self, ctx: Ctx, slug: str, who: str | None = None, check: str | None = None,
                    clear_check: bool = False, clear: bool = False, last_updated: str | None = None,
                    drop: list | None = None) -> None:
        """Who takes a task's step and its check-in day (task.py next --who --check / --clear-check), the step kept:
        the undo of In progress, and the check-in's answers on a task. `clear` takes the step away (task.py next
        --clear): the undo of a hand-over that named the task itself as its step"""
        if who is None and check is None and not clear_check and not clear:
            raise bad_arg("who", "give who, a check-in day, clear_check or clear")
        trace = self.trace_argv(last_updated, drop)
        argv = (self.task_cmd("next", slug, "--clear", *trace, "--json") if clear else
                self.task_cmd("next", slug, *(["--who", who] if who else []), *(["--check", check] if check else []),
                              *(["--clear-check"] if clear_check else []), *trace, "--json"))
        run = ctx.call("task.next", slug, argv, SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["reopen_failed"].format(err=m.short(run.err, 100)), bad=True)
            return
        if getattr(self.app, "history", None) is not None:
            self.app.history.mark_undone("task_next", slug)
        ctx.delta()
        self.app.collector.request("both")

    def v_task_owner(self, ctx: Ctx, key: str, who: str) -> None:
        """With … under More of a bucket card: who takes a task's next step, you (me) or the Bridge (bridge), the step
        and any check-in kept (task.py next --who). The point moves to the bucket that says so (Do or Plan for you, I'll
        do for the Bridge); the undo gives the step back to whoever had it (task_next)."""
        who = " ".join(str(who or "").split())
        if not who or "\n" in str(who) or len(who) > 60:
            raise bad_arg("who", "one line of 1 to 60 characters: who has the step")
        found = self.entry(key)
        row = found["row"]
        if row.get("inbox_id"):
            self.inbox_owner(ctx, key, row, who)
            return
        if not row.get("task"):
            raise self.not_applicable("only a task or an inbox item has someone who takes it", "key")
        slug = self.slug(row)
        old_next = self.task_next_of(slug) or ((found.get("out") or {}).get("card") or {}).get("next") or {}
        old_who = old_next.get("who")
        old_check = str(old_next.get("check") or "")[:10] if DATE_RE.match(str(old_next.get("check") or "")[:10]) else ""
        # a check-in asks someone else how the step stands: a step that comes to you or the Bridge drops it (round 3:
        # With … du kept "In progress with me, check-in 2026-11-29"); the undo gives it back
        drop_check = bool(old_check) and who.lower() in ("me", "bridge")
        step, cleared = self.step_for(slug, row)
        trace = self.trace_of(slug, f"Next step with {who}, no check-in")
        run = ctx.call("task.next", slug, self.task_cmd("next", slug, *step, "--who", who,
                                                        *(["--clear-check"] if drop_check else []), "--json"), SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["owner_failed"].format(err=m.short(run.err, 100)), bad=True)
            return
        said = self.tx.get(f"owner_{who.lower()}", who)
        ctx.history.append({"key": row["key"], "title": str(row["title"])[:200], "kind": "task", "did": f"next step with {who}",
                            "ident": slug, "undone_ms": None, "work_kind": "stream" if row.get("stream") else "task",
                            "undo": {"verb": "task_next", "args": {**(cleared or {"slug": slug, "who": old_who or "me",
                                                                                **({"check": old_check} if drop_check else {})}),
                                                                     **trace}}})
        ctx.note(self.tx["owner_set"].format(who=said, title=m.short(row["title"], 60)))
        ctx.delta()
        self.app.collector.request("both")

    def inbox_owner(self, ctx: Ctx, key: str, row: dict, who: str) -> None:
        """With … on an inbox item (round 3 of the four answers: it offered only a name): the Bridge puts it off with
        the Bridge for a week (inbox.py defer --on bridge, in sight in I'll do, its undo the reopen of every defer),
        you take it back from whoever had it (inbox.py reopen), a name is In progress with them (work_on)"""
        low = who.lower()
        item = self.inbox_id(row)
        if low not in ("me", "bridge"):
            week = (self.today() + dt.timedelta(days=7)).isoformat()
            self.v_work_on(ctx, key, who, week)
            return
        if low == "me":
            if row.get("inbox_state") != "deferred":
                raise self.not_applicable("the item is yours already", "who")
            run = ctx.call("inbox.reopen", item, self.inbox("reopen", item), SHORT_TIMEOUT)
            if not run.ok:
                ctx.note(self.tx["owner_failed"].format(err=m.short(run.err, 100)), bad=True)
                return
        else:
            week = (self.today() + dt.timedelta(days=7)).isoformat()
            run = ctx.call("inbox.defer", item, self.inbox("defer", item, "--until", week, "--on", "bridge"), SHORT_TIMEOUT)
            if not run.ok:
                ctx.note(self.tx["owner_failed"].format(err=m.short(run.err, 100)), bad=True)
                return
            ctx.history.append(history_item(row["key"], row["title"], "inbox", "with the Bridge", item))
        ctx.note(self.tx["owner_set"].format(who=self.tx.get(f"owner_{low}", who), title=m.short(row["title"], 60)))
        ctx.delta()
        self.app.collector.request("both")

    def v_checkin_stuck(self, ctx: Ctx, key: str, text: str | None = None) -> None:
        """Stuck, an answer on a check-in (stage 4): the check-in ends and the point needs the owner again, with the
        person's reason as a note. An inbox item opens again (inbox.py reopen takes its defer back), a task's step
        comes back to its owner without a day (task.py next --who me --clear-check)."""
        row = self.entry(key)["row"]
        words = self.tx["stuck_note"].format(text=text) if text else self.tx["stuck_plain"]
        if row.get("inbox_id"):
            item = self.inbox_id(row)
            run = ctx.call("inbox.reopen", item, self.inbox("reopen", item, "--note", words), SHORT_TIMEOUT)
            if not run.ok:
                ctx.note(self.tx["reopen_failed"].format(err=m.short(run.err, 100)), bad=True)
                return
        elif row.get("task"):
            slug = self.slug(row)
            run = ctx.call("task.next", slug, self.task_cmd("next", slug, "--who", "me", "--clear-check", "--json"), SHORT_TIMEOUT)
            if not run.ok:
                ctx.note(self.tx["reopen_failed"].format(err=m.short(run.err, 100)), bad=True)
                return
            self.write_note(ctx, row, words)
        else:
            self.write_note(ctx, row, words)
        ctx.note(words + f": {m.short(row['title'], 60)}", go=row_go(row))
        ctx.delta()
        self.app.collector.request("both")

    @staticmethod
    def wait_back(slug: str, was: dict) -> dict:
        """The undo of a wait: a task that waited on nothing runs again (--clear), one that waited already gets back
        its blocker, the day it began and its quiet day as they were (--back)"""
        if not was.get("blocked_by"):
            return {"slug": slug}
        return {"slug": slug, "back": True, "on": was["blocked_by"],
                **{k: was[f] for k, f in (("since", "blocked_since"), ("until", "quiet_until")) if was.get(f)}}

    def task_next_of(self, slug: str) -> dict:
        """The task's own next step as its STATUS.md holds it ({what, who, check, ...}), {} where it has none: a row
        that folds an inbox item shows the item's step, never the task's"""
        for kind in ("tasks", "streams"):
            try:
                text = (self.app.root / "work" / kind / slug / "STATUS.md").read_text(encoding="utf-8")
                break
            except (OSError, UnicodeDecodeError):
                continue
        else:
            return {}
        nxt = split_front(text)[0].get("next")
        return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in nxt.items()} if isinstance(nxt, dict) else {}

    def task_step(self, slug: str) -> str | None:
        """The what of a task's next step as its STATUS.md names it (next: {what} or next: "..."), else None"""
        for kind in ("tasks", "streams"):
            try:
                text = (self.app.root / "work" / kind / slug / "STATUS.md").read_text(encoding="utf-8")
                break
            except (OSError, UnicodeDecodeError):
                continue
        else:
            return None
        nxt = split_front(text)[0].get("next")
        what = nxt.get("what") if isinstance(nxt, dict) else nxt
        return " ".join(what.split()) if isinstance(what, str) and what.strip() else None

    def step_for(self, slug: str, row: dict) -> tuple:
        """(argv words, undo args) of a hand-over: a task without a step of its own takes itself as the step (its
        title), so task.py next has something to give someone (round 1: 36 of 40 tasks had none and every With …
        was refused); the undo of such a hand-over clears the step again"""
        if self.task_step(slug):
            return (), None
        title = " ".join(str(row.get("title") or slug).split())[:300]
        return (title,), {"slug": slug, "clear": True}

    def trace_of(self, slug: str, *notes: str) -> dict:
        """What an undo needs to leave no trace (task.py undo_trace): the task's last_updated as it is now, before the
        step, and the notes the step writes. {} where the task has no day (an older STATUS.md)"""
        day = str(self.task_fields(slug, ("last_updated",)).get("last_updated") or "")[:10]
        if not DATE_RE.match(day):
            return {}
        drop = [" ".join(n.split()) for n in notes if n and n.strip()][:4]
        return {"last_updated": day, **({"drop": drop} if drop else {})}

    @staticmethod
    def trace_argv(last_updated: str | None, drop: list | None) -> list:
        """The task.py flags of an undo that leaves no trace (round 2 of the four answers: an undo moved last_updated to
        today and left its notes, so a resting task lost its quiet days)"""
        if not last_updated:
            return []
        return ["--last-updated", last_updated, *[a for n in (drop or []) for a in ("--drop-note", n)]]

    def task_title(self, slug: str) -> str:
        """A task's or stream's own name, its STATUS.md H1, for a note a person reads; its slug where it has none
        (round 4 of the four answers: an undo said "check-the-api-key-rotation-for-northwind ist wieder dran")"""
        for kind in ("tasks", "streams"):
            try:
                text = (self.app.root / "work" / kind / slug / "STATUS.md").read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            body = split_front(text)[1]
            head = next((line[2:].strip() for line in str(body).splitlines()
                         if line.startswith("# ") and "yaml-language-server" not in line), "")
            return m.short(head, 60) if head else slug
        return slug

    def task_fields(self, slug: str, keys: tuple) -> dict:
        """Plain values of these frontmatter fields of an open task or stream ({} where it has none): a blocker as
        its text, a day as YYYY-MM-DD"""
        for kind in ("tasks", "streams"):
            try:
                text = (self.app.root / "work" / kind / slug / "STATUS.md").read_text(encoding="utf-8")
                break
            except (OSError, UnicodeDecodeError):
                continue
        else:
            return {}
        front = split_front(text)[0]
        out = {}
        for k in keys:
            v = front.get(k)
            if isinstance(v, (dt.date, dt.datetime)):
                v = v.isoformat()[:10]
            if isinstance(v, str) and v.strip():
                out[k] = " ".join(v.split())[:200]
        return out

    def v_task_running(self, ctx: Ctx, slug: str, back: bool = False, on: str | None = None, since: str | None = None,
                       until: str | None = None, last_updated: str | None = None, drop: list | None = None) -> None:
        """A task that ran on is worked on again: blocked_by and quiet_until go (task.py wait --clear). With `back`
        (the undo of a wait on a task that waited already) it waits on what it waited on before (task.py wait --back)."""
        trace = self.trace_argv(last_updated, drop)
        argv = (self.task_cmd("wait", slug, "--back", *(["--on", on] if on else []), *(["--since", since] if since else []),
                              *(["--until", until] if until else []), *trace, "--json") if back
                else self.task_cmd("wait", slug, "--clear", *trace, "--json"))
        run = ctx.call("task.wait", slug, argv, SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["reopen_failed"].format(err=m.short(run.err, 100)), bad=True)
            return
        if getattr(self.app, "history", None) is not None:
            self.app.history.mark_undone("task_running", slug)
        ctx.note(self.tx["running_again"].format(slug=self.task_title(slug)), go={"kind": "item", "key": f"task:{slug}"})
        self.app.collector.request("both")

    def v_to_task(self, ctx: Ctx, key: str, status: str | None = None) -> None:
        """An inbox item that is work for more than one sitting becomes a task (task.py new --from-inbox);
        the item closes with a pointer to it."""
        row = self.entry(key)["row"]
        if not row.get("inbox_id"):
            raise self.not_applicable("only an inbox item becomes a task", "key")
        item = self.inbox_id(row)
        run = ctx.call("task.new", item, self.task_cmd("new", "--from-inbox", item, "--status", status or "backlog",
                                                       "--json"), SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["to_task_failed"].format(err=m.short(run.err, 100)), bad=True)
            return
        try:
            slug = json.loads(run.out).get("slug") or ""
        except ValueError:
            slug = ""
        self.settle(ctx, row, self.tx["to_task_note"].format(slug=slug))
        if slug:
            ctx.history.append({"key": row["key"], "title": str(row["title"])[:200], "kind": "inbox", "did": f"to task {slug}",
                                "ident": item, "undo": {"verb": "to_task_undo", "args": {"id": item, "slug": slug}},
                                "undone_ms": None})
        ctx.extra["task"] = slug
        self.app.collector.request("both")

    def v_to_task_undo(self, ctx: Ctx, id: str, slug: str) -> None:  # noqa: A002 - the API name
        """Takes a to_task back. Nothing is deleted: the task it made closes as declined, so its folder and
        notes stay findable under work/done/, and the inbox item opens again. Only an undo the server handed out."""
        history = getattr(self.app, "history", None)
        it = history.open_undo("to_task_undo", {"id": id, "slug": slug}) if history else None
        if it is None:
            raise self.not_applicable("nothing of that to take back", "id")
        closed, err = self.run_close(ctx, slug, self.task_cmd("close", slug, "--declined", "--reason",
                                                              self.tx["to_task_undone_reason"]))
        if not closed:
            ctx.note(self.tx["task_close_failed"].format(title=slug, err=m.short(err, 100)), bad=True)
            return
        self.v_inbox_reopen(ctx, id)
        history.mark_undone("to_task_undo", id)

    # ------------------------------------------------------------ a finished AI run (stage 2 of the one point view)

    def done_start(self, key: str) -> dict:
        """The done start of the return channel under `key` as the model holds it (returns.py build), else refused"""
        found = next((r for r in (self.app.collector.model or {}).get("returns") or [] if r.get("key") == key), None)
        if not found or found.get("stage") != "done":
            raise self.not_applicable("no finished AI run of that row in the return channel")
        return found

    @staticmethod
    def start_said(start: dict) -> str:
        """What a done start came to, for a new run or a task: its plain sentence, else its own words"""
        return " ".join(str(start.get("plain") or (start.get("result") or {}).get("text") or "").split())

    def v_return_read(self, ctx: Ctx, key: str) -> None:
        """A finished AI run read: it leaves the group Finished, to read (the item and its Activity keep it); undone by
        return_unread, which the history hands out"""
        start = self.done_start(key)
        if not self.app.launches.read(key, True):
            raise self.not_applicable("that run is read already")
        ctx.history.append({"key": key, "title": str(start.get("title") or key)[:200], "kind": "return", "did": "read",
                            "ident": key, "undo": {"verb": "return_unread", "args": {"key": key}}, "undone_ms": None})
        ctx.note(self.tx["return_read"].format(title=m.short(start.get("title") or key, 60)))
        self.app.collector.rebuild()

    def v_return_unread(self, ctx: Ctx, key: str) -> None:
        """Takes a return_read back: the run stands under Finished, to read again. Only an undo the server handed out"""
        history = getattr(self.app, "history", None)
        if history is None or history.open_undo("return_unread", {"key": key}) is None:
            raise self.not_applicable("nothing of that to take back", "key")
        if not self.app.launches.read(key, False):
            raise self.not_applicable("that run is not read", "key")
        history.mark_undone("return_unread", key)
        ctx.note(self.tx["return_unread"])
        self.app.collector.rebuild()

    def v_return_analyse(self, ctx: Ctx, key: str, note: str) -> None:
        """Analyse further: a new run on the same item or task, the person's sentence with the run's result handed in
        (start_noted, as Let AI do it with a sentence). Its item ended with the run, and nothing starts on a closed
        item or task: it opens again first (inbox.py reopen, task.py reopen), with a note why. Without a terminal
        driver nothing would run, so nothing opens: refused before anything is written"""
        start = self.done_start(key)
        if "launch" not in self.app.driver_caps():
            raise self.not_applicable("no terminal driver starts a run here", "key")
        item, title = start["item"], str(start.get("title") or start["item"])
        sentence = self.tx["analyse_note"].format(note=note, result=m.short(self.start_said(start), 600))
        if INBOX_ID_RE.match(item):
            self.v_inbox_reopen(ctx, item, note=self.tx["analyse_reopen"])
            row = {"key": f"inbox:{item}", "inbox_id": item, "title": title, "inbox_state": "open"}
        elif SLUG_RE.match(item):
            if not (self.app.root / "work" / "tasks" / item / "STATUS.md").is_file():
                self.v_task_reopen(ctx, item, note=self.tx["analyse_reopen"])
            row = {"key": f"task:{item}", "task": item, "title": title}
        else:
            raise self.not_applicable("a run starts on an inbox item or a task", "key")
        if ctx.failed:
            return
        self.start_noted(ctx, [{"row": row, "tab": None}], sentence, "go", self.app.cfg.target)

    def v_return_task(self, ctx: Ctx, key: str, title: str, area: str | None = None, describe: bool = True,
                      close: bool = True) -> None:
        """Make it a task: a new task in the backlog (task.py new, the code the inbox's to_task runs) with the run's
        result as its situation (`describe`) and the run as its origin; `close` marks the run read. Undone by
        return_task_undo: the task closes as declined, the run stands to read again"""
        start = self.done_start(key)
        name = None
        if area:
            name = next((n for n in self.app.cfg.areas if self.app.access.canon(n) == self.app.access.canon(area)), None)
            if not name:
                raise bad_arg("area", "not an area")
        day = dt.datetime.fromtimestamp(float(start.get("at_ms") or self.app.clock()) / 1000).date().isoformat()
        origin = self.tx["return_origin"].format(day=day, title=m.short(start.get("title") or key, 80), key=key)
        said = self.start_said(start)
        argv = self.task_cmd("new", f"--headline={title}", "--status", "backlog", f"--origin={origin}",
                             *([f"--area={name}"] if name else []), *([f"--situation={said}"] if describe and said else []), "--json")
        run = ctx.call("task.new", key, argv, SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["to_task_failed"].format(err=m.short(run.err, 100)), bad=True)
            return
        try:
            slug = json.loads(run.out).get("slug") or ""
        except ValueError:
            slug = ""
        read = bool(close) and self.app.launches.read(key, True)
        if slug:
            ctx.history.append({"key": key, "title": str(start.get("title") or key)[:200], "kind": "return", "did": f"to task {slug}",
                                "ident": key, "undo": {"verb": "return_task_undo", "args": {"key": key, "slug": slug, "read": read}},
                                "undone_ms": None})
            ctx.extra["task"] = slug
        ctx.note(self.tx["to_task_note"].format(slug=slug), go={"kind": "item", "key": f"task:{slug}"} if slug else None)
        self.app.collector.request("both")

    def v_return_task_undo(self, ctx: Ctx, key: str, slug: str, read: bool = False) -> None:
        """Takes a return_task back: the task it made closes as declined (its folder stays findable under
        work/done/), the run stands to read again where the task had marked it read. Only an undo the server handed out"""
        history = getattr(self.app, "history", None)
        it = history.open_undo("return_task_undo", {"key": key, "slug": slug, "read": read}) if history else None
        if it is None:
            raise self.not_applicable("nothing of that to take back", "slug")
        closed, err = self.run_close(ctx, slug, self.task_cmd("close", slug, "--declined", "--reason",
                                                              self.tx["return_task_undone_reason"]))
        if not closed:
            ctx.note(self.tx["task_close_failed"].format(title=slug, err=m.short(err, 100)), bad=True)
            return
        if read:
            self.app.launches.read(key, False)
        history.mark_undone("return_task_undo", slug)   # the slug names this one task: the key may have made several
        ctx.note(self.tx["return_unread"])
        self.app.collector.request("both")

    def v_hide(self, ctx: Ctx, key: str, until: str) -> None:
        self.hide_until(ctx, self.entry(key)["row"], until)

    def v_unhide(self, ctx: Ctx, key: str) -> None:
        """Show again: under the row's own key and under the keys of the same thing (collector.twins: an issue in
        Due and on the GitHub page), wherever the decision was taken"""
        found = self.entry(key)
        taken = [k for k in self.app.collector.twins(key) if self.app.store.unhide(k)] if found["hidden"] else []
        if not taken:
            raise self.not_applicable("the row is not hidden")
        if getattr(self.app, "history", None) is not None:
            for k in taken:                 # only a decision taken back: an expired Later of a twin keeps its entry
                self.app.history.mark_undone("unhide", k)
        ctx.note(self.tx["unhidden_note"].format(title=m.short(found["row"]["title"], 60)), go=row_go(found["row"]))

    def v_drop(self, ctx: Ctx, key: str, reason: str | None = None) -> None:
        row = self.entry(key)["row"]
        if not row.get("inbox_id"):
            # Discard means discard: a task closes as declined, any other row leaves for good (settle not_doing).
            # It used to hide the row for a week, so a discarded task came back
            self.v_settle(ctx, [key], "not_doing")
            return
        item = self.inbox_id(row)
        argv = self.inbox("drop", item, "--note", self.tx["drop_note"], *(["--reason", reason] if reason else []))
        run = ctx.call("inbox.drop", item, argv, SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["drop_failed"].format(err=m.short(run.err, 100)), bad=True)
            return
        ctx.history.append(history_item(row["key"], row["title"], "inbox", "dropped", item))
        self.end_also(ctx, row, "drop")
        # inbox.py prints `muted <rule>` when the reason left a rule behind; the page offers to lift it
        muted = next((line.split()[1] for line in run.out.splitlines() if line.startswith("muted ") and len(line.split()) == 2), None)
        if muted:
            ctx.extra["muted"] = muted
        self.settle(ctx, row, self.tx["dropped_muted" if muted else "dropped"])
        self.settle_soon(ctx)

    def v_shelve(self, ctx: Ctx, key: str, reason: str, until: str | None = None) -> None:
        """"Drop because" on a task (the Work through page): parked without being lost, in one step of task.py shelve,
        an idea in the inbox deferred until a day and the task closed as declined, the reason on both. Only a finite
        task: a stream never ends this way, an inbox item or any other row is dropped or settled instead. The reason
        is one argv word, glued to its flag, so a reason that looks like a flag stays text. Taken back by reopening
        the task, which closes the idea again (task.py reopen)."""
        entry = self.entry(key)
        row = entry["row"]
        if not row.get("task") or row.get("inbox_id") or row.get("stream") or (entry["out"] or {}).get("stream"):
            raise self.not_applicable("only a task is shelved; a stream runs on, an inbox item is dropped", "key")
        slug = self.slug(row)
        # cockpit.flow.drop_idea false: Drop drops, the task closes as declined with its reason and no idea is filed
        if (getattr(self.app.cfg, "flow", None) or {}).get("drop_idea", True) is False:
            self.v_task_close(ctx, [key], "not_doing", reason)
            return
        before = self.task_status(slug)     # read before the shelve moves the folder: the undo restores it
        argv = self.task_cmd("shelve", slug, f"--reason={reason}", *(["--until", until] if until else []))
        run = ctx.call("task.shelve", slug, argv, SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["shelve_failed"].format(title=m.short(row["title"], 40), err=m.short(run.err, 100)), bad=True)
            return
        ctx.history.append({**history_item(row["key"], row["title"], "task", "shelved", slug, before, work_kind="task"),
                            "reason": reason})
        self.settle(ctx, row, self.tx["task_shelved"])
        self.settle_soon(ctx)

    def v_task_park(self, ctx: Ctx, key: str, reason: str | None = None) -> None:
        """Park of Park or drop on a task, the briefing's park (control.md: park = status: backlog): the task stays in
        work/tasks with status backlog and a dated note with the reason (task.py status), so no bucket of the
        briefing holds it any more. Never closed: Shelve and Obsolete close, Park only sets aside. A stream runs on and
        an inbox item is put off instead. Taken back by its old status (task_unpark)."""
        entry = self.entry(key)
        row = entry["row"]
        if not row.get("task") or row.get("inbox_id") or row.get("stream") or (entry["out"] or {}).get("stream"):
            raise self.not_applicable("only a task is parked in the backlog; a stream runs on, an inbox item is put off", "key")
        slug = self.slug(row)
        before = self.task_status(slug) or "doing"
        # what the undo gives back besides the status: last_updated as it was, so the task keeps its quiet days
        was_date = str(self.task_fields(slug, ("last_updated",)).get("last_updated") or "")[:10]
        reason = " ".join((reason or "").split())[:200]
        # the watch list's own words while the buckets are on (round 4: "Parked: Auf der Merkliste", half English)
        note = reason if self.buckets_on() and reason else "Parked" + (f": {reason}" if reason else "")
        run = ctx.call("task.status", slug, self.task_cmd("status", slug, "backlog", "--note", note, "--json"), SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["park_failed"].format(title=m.short(row["title"], 40), err=m.short(run.err, 100)), bad=True)
            return
        ctx.history.append({"key": row["key"], "title": str(row["title"])[:200], "kind": "task", "did": "parked",
                            "ident": slug, "undone_ms": None, "work_kind": "task",
                            "undo": {"verb": "task_unpark", "args": {"slug": slug, "as": before if before in REOPEN_AS else "doing",
                                                                      **({"last_updated": was_date} if DATE_RE.match(was_date) else {}),
                                                                      "note": note}}})
        ctx.note(self.tx["task_listed" if self.buckets_on() else "task_parked"].format(title=m.short(row["title"], 60)), go=row_go(row))
        ctx.delta()
        self.app.collector.request("both")

    def v_task_unpark(self, ctx: Ctx, slug: str, last_updated: str | None = None, note: str | None = None, **kw) -> None:
        """The undo of a park: what the park changed given back (task.py status --back): the status before,
        last_updated as it was and the park's own note gone, so the task keeps its quiet days and its place in Park or
        drop. An undo from before round 2 (no date, no note) keeps its old way: the status with a note"""
        status = kw.get("as") or "doing"
        if last_updated or note:
            argv = self.task_cmd("status", slug, status, "--back", *(["--last-updated", last_updated] if last_updated else []),
                                 *(["--drop-note", note] if note else []), "--json")
        else:
            argv = self.task_cmd("status", slug, status, "--note", "Park taken back", "--json")
        run = ctx.call("task.status", slug, argv, SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["reopen_failed"].format(err=m.short(run.err, 100)), bad=True)
            return
        if getattr(self.app, "history", None) is not None:
            self.app.history.mark_undone("task_unpark", slug)
        ctx.note(self.tx["running_again"].format(slug=self.task_title(slug)), go={"kind": "item", "key": f"task:{slug}"})
        ctx.delta()
        self.app.collector.request("both")

    def v_inbox_unmute(self, ctx: Ctx, id: str) -> None:  # noqa: A002 - the API name
        run = ctx.call("inbox.unmute", id, self.inbox("unmute", id), SHORT_TIMEOUT)
        if run.ok:
            ctx.note(self.tx["unmuted"])
        else:
            ctx.note(self.tx["unmute_failed"].format(err=m.short(run.err, 100)), bad=True)

    def end_also(self, ctx: Ctx, row: dict, verb: str) -> None:
        """The asks a line took in (briefing_view._fold, `also_inbox`) end with it, the same way (close or drop),
        with a note that names the line. Only the ids the row itself carries and only items still active: one that
        ended meanwhile is left as it ended. A failure is said and the next one goes on; the line stays ended."""
        note = self.tx["also_closed_note"].format(title=m.short(row.get("title") or row["key"], 80))
        for item in row.get("also_inbox") or []:
            if not isinstance(item, str) or not INBOX_ID_RE.match(item) or item == row.get("inbox_id"):
                continue
            facts = inbox_facts(self.app.root, item)
            if facts is None or facts.get("ended"):
                continue
            run = ctx.call(f"inbox.{verb}", item, self.inbox(verb, item, "--note", note), SHORT_TIMEOUT)
            if not run.ok:
                ctx.note(self.tx["done_failed" if verb == "close" else "drop_failed"].format(err=m.short(run.err, 100)),
                         bad=True)

    def v_done(self, ctx: Ctx, key: str) -> None:
        row = self.entry(key)["row"]
        if not row.get("inbox_id") or row.get("gate") != "only-you":
            raise self.not_applicable("Done is for inbox items only you can do")
        item = self.inbox_id(row)
        run = ctx.call("inbox.close", item, self.inbox("close", item, "--note", self.tx["done_note"]), SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["done_failed"].format(err=m.short(run.err, 100)), bad=True)
            return
        ctx.history.append(history_item(row["key"], row["title"], "inbox", "done", item))
        self.end_also(ctx, row, "close")
        self.settle(ctx, row, self.tx["res_done"])
        self.settle_soon(ctx)

    def v_urgency(self, ctx: Ctx, key: str, value: str) -> None:
        row = self.entry(key)["row"]
        if not row.get("inbox_id"):
            raise self.not_applicable("urgency is for inbox items")
        item = self.inbox_id(row)
        run = ctx.call("inbox.urgency", item, self.inbox("urgency", item, value), SHORT_TIMEOUT)
        if run.ok:
            ctx.note(self.tx["urgency_set"].format(word=self.tx["urgency"].get(value, value), title=m.short(row["title"], 60)),
                     go=row_go(row))
            ctx.delta()
        else:
            ctx.note(self.tx["urgency_failed"].format(err=m.short(run.err, 100)), bad=True)

    def v_area(self, ctx: Ctx, key: str, value: str | None = None) -> None:
        """Give an inbox item one of the configured areas, or take its area back (no value). An item with a task
        shows the task's area, so only one without gets one here."""
        row = self.entry(key)["row"]
        if not row.get("inbox_id") or row.get("task"):
            raise self.not_applicable("an area is for inbox items without a task")
        if value and value not in self.app.cfg.areas:
            raise bad_arg("value", "not a configured area (workplace.workspaces)")
        item = self.inbox_id(row)
        run = ctx.call("inbox.area", item, self.inbox("area", item, value or "--clear"), SHORT_TIMEOUT)
        if run.ok:
            ctx.note((self.tx["area_set"].format(area=value, title=m.short(row["title"], 60)) if value
                      else self.tx["area_cleared"].format(title=m.short(row["title"], 60))), go=row_go(row))
            ctx.delta()
        else:
            ctx.note(self.tx["area_failed"].format(err=m.short(run.err, 100)), bad=True)

    def v_task_new(self, ctx: Ctx, title: str, area: str) -> None:
        """A new task in the backlog of an area, by the name the Bridge knows it under"""
        access = self.app.access
        name = next((n for n in self.app.cfg.areas if access.canon(n) == access.canon(area)), None)
        if not name:
            raise bad_arg("area", "not an area")
        run = ctx.call("task.new", title, self.task_cmd("new", f"--headline={title}", f"--area={name}", "--status", "backlog", "--json"), SHORT_TIMEOUT)
        if run.ok:
            ctx.note(self.tx["task_new"].format(title=m.short(title, 60)))
            ctx.delta()
        else:
            ctx.note(self.tx["task_new_failed"].format(err=m.short(run.err, 100)), bad=True)

    def v_priority(self, ctx: Ctx, key: str, value: str) -> None:
        row = self.entry(key)["row"]
        # an inbox row names the task it came from; its priority is not that task's to change from here
        if not row.get("task") or row.get("inbox_id"):
            raise self.not_applicable("priority is for tasks")
        slug = self.slug(row)
        run = ctx.call("task.priority", slug, self.task_cmd("priority", slug, value), SHORT_TIMEOUT)
        if run.ok:
            ctx.note(self.tx["prio_set"].format(priority=value, title=m.short(row["title"], 60)), go=row_go(row))
            ctx.delta()
        else:
            ctx.note(self.tx["prio_failed"].format(err=m.short(run.err, 100)), bad=True)

    def v_task_set_next(self, ctx: Ctx, key: str, text: str) -> None:
        """The person takes over a suggested next step: STATUS.md keeps it as next: {what} with a dated note
        (task.py next), only on this click; the step shown before was derived and never stored."""
        row = self.entry(key)["row"]
        if not row.get("task") or row.get("inbox_id"):
            raise self.not_applicable("a next step is for tasks")
        slug = self.slug(row)
        run = ctx.call("task.next", slug, self.task_cmd("next", slug, "--", " ".join(text.split())), SHORT_TIMEOUT)
        if run.ok:
            ctx.note(self.tx["next_set"].format(title=m.short(row["title"], 60)), go=row_go(row))
            ctx.delta()
        else:
            ctx.note(self.tx["next_failed"].format(err=m.short(run.err, 100)), bad=True)

    def task_rows(self, keys: list[str], closing: bool = False, stream: bool = False) -> list[tuple[dict, dict]]:
        """(row, out) per key, every one a task row; closing also needs every one finite, or a stream the page
        asked about (stream)."""
        found = []
        for key in keys:
            entry = self.entry(key, "keys")
            row = entry["row"]
            if not row.get("task") or row.get("inbox_id"):
                raise self.not_applicable("this is for tasks", "keys")
            self.slug(row)
            out = entry["out"] or {}
            if closing and not out.get("closable") and not (stream and out.get("stream")):
                raise self.not_applicable("a stream ends only when the page asked first", "keys")
            found.append((row, entry["out"] or {}))
        return found

    def task_status(self, slug: str) -> str | None:
        """The status in an open task's or stream's STATUS.md, or None when there is none to read."""
        for kind in ("tasks", "streams"):
            try:
                text = (self.app.root / "work" / kind / slug / "STATUS.md").read_text(encoding="utf-8")
                break
            except (OSError, UnicodeDecodeError):
                continue
        else:
            return None
        status = split_front(text)[0].get("status")
        return status if isinstance(status, str) else None

    def closed_on_disk(self, slug: str) -> bool:
        """What task.py close leaves behind, whichever way its run ended: no open folder of that name, one under
        work/done/ whose STATUS.md says done"""
        work = self.app.root / "work"
        if any((work / kind / slug / "STATUS.md").is_file() for kind in ("tasks", "streams")):
            return False
        for path in (work / "done").glob(f"*/{slug}/STATUS.md"):
            try:
                if split_front(path.read_text(encoding="utf-8"))[0].get("status") == "done":
                    return True
            except (OSError, UnicodeDecodeError):
                continue
        return False

    def run_close(self, ctx: Ctx, slug: str, argv: list[str]) -> tuple[bool, str]:
        """task.py close with the time a write needs. A run that timed out once the folder had moved and STATUS.md
        said done closed the task (what still ran was its board, log row or link hint): it counts, its step says so."""
        run = ctx.call("task.close", slug, argv, CLOSE_TIMEOUT)
        if not run.ok and run.code == -1 and self.closed_on_disk(slug):
            ctx.steps[-1].update(ok=True, err="timeout after the close had landed")
            return True, ""
        return run.ok, run.err or ""

    def v_task_close(self, ctx: Ctx, keys: list[str], reason: str, text: str | None = None, stream: bool = False) -> None:
        self.close_rows(ctx, self.task_rows(keys, closing=True, stream=stream), reason, text)

    def close_rows(self, ctx: Ctx, rows: list[tuple[dict, dict]], reason: str, text: str | None = None) -> None:
        """Close the tasks of these (row, out), each with the undo that gives it back its status"""
        done = failed = 0
        for row, out in rows:
            slug = self.slug(row)
            if self.closed_on_disk(slug):
                # closed before this click (a pass still listed it, another tab closed it): the row goes, and no undo
                # is handed out for a close this click did not make
                if len(rows) == 1:
                    self.settle(ctx, row, self.tx["task_already_closed"])
                else:
                    self.app.collector.settle(row["key"], self.tx["task_already_closed"])
                    ctx.settled.append(row["key"])
                continue
            why = reason
            if why == "auto":
                why = "not_doing" if ((out.get("review") or {}).get("verdict") == "stale") else "done"
            words = self.tx["close_reason"][why] + (f": {text}" if text else "")
            argv = self.task_cmd("close", slug, *(["--stream"] if out.get("stream") else []),
                                 *(["--declined"] if why in DECLINED_REASONS else []), "--reason", words)
            before = self.task_status(slug)     # read before the close moves the folder: the undo restores it
            ended = out.get("stream") or row.get("stream")
            said = (("Stream ended, declined" if why in DECLINED_REASONS else "Stream ended") if ended
                    else "Declined" if why in DECLINED_REASONS else "Closed")
            trace = self.trace_of(slug, f"{said}: {words}")
            closed, err = self.run_close(ctx, slug, argv)
            if not closed:
                failed += 1
                ctx.note(self.tx["task_close_failed"].format(title=m.short(row["title"], 40),
                                                             err=m.short(err, 100)), bad=True)
                continue
            done += 1
            ctx.history.append({**history_item(row["key"], row["title"], "task",
                                               "declined" if why in DECLINED_REASONS else "done", slug, before,
                                               work_kind="stream" if out.get("stream") or row.get("stream") else "task"),
                                **({"reason": text} if text else {})})
            if trace and (ctx.history[-1].get("undo") or {}).get("verb") == "task_reopen":
                ctx.history[-1]["undo"]["args"].update(trace)
            if len(rows) == 1:
                word = ("task_obsolete" if self.buckets_on() else "task_declined") if why in DECLINED_REASONS else "task_closed"
                self.settle(ctx, row, self.tx[word])
            else:
                self.app.collector.settle(row["key"], self.tx["task_closed"])
                ctx.settled.append(row["key"])
        if len(rows) > 1:
            ctx.note(self.tx["tasks_closed"].format(n=done) + (f" · {failed} ✗" if failed else ""), bad=bool(failed))
            ctx.delta()
        if done:
            self.settle_soon(ctx)

    def v_settle(self, ctx: Ctx, keys: list[str], outcome: str, text: str | None = None, stream: bool = False,
                 reason: str | None = None, unanswered: bool = False) -> None:
        """Done or not doing, for any row: a finite task closes through task.py, an inbox item closes or
        drops, every other row (a GitHub issue, an application, a deadline from a protocol) leaves the
        briefing for good, while its source stays as it is. A stream never settles. All rows are checked
        before the first write. `reason` (not doing only) goes with an inbox item's drop, so inbox.py stats
        counts it under the item's source; family and source leave a mute rule the page offers to lift."""
        if reason and outcome != "not_doing":
            raise bad_arg("reason", "only with outcome not_doing")
        plan = []
        for key in keys:
            entry = self.entry(key, "keys")
            row, out = entry["row"], entry["out"] or {}
            if row.get("task") and not row.get("inbox_id"):
                if not out.get("closable") and not (stream and out.get("stream")):
                    raise self.not_applicable("a stream ends only when the page asked first", "keys")
                plan.append(("task", key, row))
            elif row.get("inbox_id"):
                self.inbox_id(row)
                plan.append(("inbox", key, row))
            else:
                plan.append(("other", key, row))
        extra = f": {text}" if text else ""
        if unanswered:
            self.still_asked([self.inbox_id(row) for kind, _, row in plan if kind == "inbox"])
        tasks = [k for kind, k, _ in plan if kind == "task"]
        if tasks:
            self.v_task_close(ctx, tasks, outcome, text, stream)
        for kind, key, row in plan:
            if kind == "inbox":
                item = self.inbox_id(row)
                verb, note = ("close", self.tx["done_note"]) if outcome == "done" else ("drop", self.tx["drop_note"])
                why = ["--reason", reason] if reason and verb == "drop" else []
                run = ctx.call(f"inbox.{verb}", item, self.inbox(verb, item, "--note", note + extra, *why), SHORT_TIMEOUT)
                if not run.ok:
                    ctx.note(self.tx["done_failed" if outcome == "done" else "drop_failed"].format(err=m.short(run.err, 100)), bad=True)
                    continue
                # inbox.py prints `muted <rule>` when the reason left a rule behind; the page offers to lift it
                muted = next((line.split()[1] for line in (run.out or "").splitlines()
                              if line.startswith("muted ") and len(line.split()) == 2), None)
                if muted:
                    ctx.extra["muted"] = muted
                ctx.history.append({**history_item(key, row["title"], "inbox", "done" if outcome == "done" else "dropped", item),
                                    **({"reason": text} if text else {})})
                self.end_also(ctx, row, verb)
                self.settle(ctx, row, self.tx["res_done" if outcome == "done" else "dropped_muted" if muted
                                              else "obsolete_done" if self.buckets_on() else "dropped"])
                self.settle_soon(ctx)
            elif kind == "other":
                # not collector.settle: its source still lists the row, so it would stay invisible for good;
                # dismissed it shows under the hidden rows with "show again"; a twin's older Later goes first
                self.clear_twins(key)
                self.app.store.dismiss(key, outcome, row["title"])
                self.write_note(ctx, row, self.tx["close_reason"][outcome] + extra)
                ctx.history.append({**history_item(key, row["title"], "other", outcome), **({"reason": text} if text else {})})
                ctx.settled.append(key)
                ctx.note(f"{self.tx['dismissed_' + outcome]}: {m.short(row['title'], 60)}")
                ctx.delta()

    def reopened(self, ctx: Ctx, verb: str, ident: str, keys: tuple, word: str) -> None:
        """After a reopen: the history says it was taken back, the row is no longer settled, a fresh pass."""
        it = self.app.history.mark_undone(verb, ident) if getattr(self.app, "history", None) is not None else None
        title = (it or {}).get("title") or ident
        for key in {*keys, *(((it or {}).get("key"),) if it else ())}:
            self.app.collector.unsettle(key)
        ctx.note(word.format(title=m.short(title, 60)), go={"kind": "item", "key": keys[0]})
        self.app.collector.request("both")   # the quick pass brings the row back in seconds, the full one follows

    def v_task_reopen(self, ctx: Ctx, slug: str, note: str | None = None, last_updated: str | None = None,
                      drop: list | None = None, status: str | None = None, **kw) -> None:
        """A closed task back to work/tasks/: doing, backlog when it only should still be done, or review
        when an undo restores a task closed while in review. With `last_updated` (an undo) it leaves no trace: the
        day as it was, the close's note (`drop`) and its own gone; `status` is the word it had where `as` knows none"""
        was, status = status, kw.get("as") or "doing"
        argv = self.task_cmd("reopen", slug, *(["--status-was", was] if was else ["--as", status]), *(["--note", note] if note else []),
                             *self.trace_argv(last_updated, drop), "--json")
        run = ctx.call("task.reopen", slug, argv, SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["reopen_failed"].format(err=m.short(run.err, 100)), bad=True)
            return
        self.settle_soon(ctx)
        self.reopened(ctx, "task_reopen", slug, (f"task:{slug}",),
                      self.tx[{"doing": "task_reopened", "review": "task_reopened_review"}.get(status, "task_reopened_backlog")])

    def v_inbox_reopen(self, ctx: Ctx, id: str, note: str | None = None) -> None:  # noqa: A002 - the API name
        run = ctx.call("inbox.reopen", id, self.inbox("reopen", id, *(["--note", note] if note else [])), SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["reopen_failed"].format(err=m.short(run.err, 100)), bad=True)
            return
        self.settle_soon(ctx)
        self.reopened(ctx, "inbox_reopen", id, (f"inbox:{id}",), self.tx["inbox_reopened"])

    def v_task_review(self, ctx: Ctx, keys: list[str] | None = None, escalate: bool = False,
                      fresh: bool = False) -> None:
        slugs = [self.slug(row) for row, _ in self.task_rows(keys or [])]
        if escalate and not slugs:
            raise bad_arg("keys", "a closer check names its tasks")
        if not self.app.review.start(slugs, escalate, fresh):
            raise ActionError(409, "review_busy", "a check is already running")
        ctx.steps.append({"call": "task.review", "subject": ",".join(slugs) or "all", "ok": True, "exit": 0,
                          "took_ms": 0, "err": ""})
        ctx.note(self.tx["review_started_closer" if escalate else "review_started"])

    def v_task_keep(self, ctx: Ctx, keys: list[str]) -> None:
        if self.app.review.running:     # both write .bridge/task-review.json
            raise ActionError(409, "review_busy", "a check is running, keep open after it")
        rows = self.task_rows(keys)
        slugs = [self.slug(row) for row, _ in rows]
        run = ctx.call("task.keep", ",".join(slugs), self.task_cmd("review", "--keep", *slugs, "--json"), SHORT_TIMEOUT)
        if run.ok:
            ctx.note(self.tx["task_kept" if len(slugs) == 1 else "task_kept_many"].format(n=len(slugs), title=m.short(rows[0][0]["title"], 60)),
                     go=row_go(rows[0][0]) if len(slugs) == 1 else None)
        else:
            ctx.note(self.tx["task_keep_failed"].format(err=m.short(run.err, 100)), bad=True)

    def v_issue_review(self, ctx: Ctx, key: str, text: str | None = None) -> None:
        self.issue_move(ctx, "review", key, text or "")

    def v_issue_done(self, ctx: Ctx, key: str, text: str | None = None) -> None:
        self.issue_move(ctx, "done", key, text or "")

    def v_issue_check(self, ctx: Ctx, key: str) -> None:
        """Check with AI: the issue's detail read fresh, a small model judges it from that evidence, unclear asks the
        stronger one once; the answer is kept for the card (issue_check.py). Nothing on GitHub changes"""
        from .. import ai_services as ai
        from . import describe
        from . import issue_check as ic
        row = self.entry(key)["row"]
        ref = str(row.get("ref") or "")
        if not key.startswith("ref:") or not ISSUE_REF_RE.match(ref):
            raise self.not_applicable("only a GitHub issue is checked", "key")
        app, tx = self.app, self.tx
        try:
            chosen = ai.select(app.root, ic.SERVICE, ic.DEFAULT_MODEL)
        except ValueError:
            chosen = None
        if not chosen or not ai.supports(ic.SERVICE, chosen.provider) or chosen.model not in MODELS.values() or not app.runner.claude:
            raise ActionError(503, "issue_check_unavailable", tx["issue_check_unavailable"])
        tiers = [chosen.model, *([ic.STRONGER] if chosen.model == MODELS["haiku"] else [])]
        ctx.subject = ref
        with _ISSUES_LOCK:
            if ref in _ISSUES_CHECKING:
                raise ActionError(409, "issue_busy", "this issue is being checked already")
            _ISSUES_CHECKING.add(ref)
        try:
            with ctx.unlocked():
                run = ctx.call("briefing.detail", ref, [sys.executable, app.runner.script("scripts/briefing.py"), "--root",
                                                        str(app.root), "detail", ref, "--fresh"], ic.DETAIL_TIMEOUT)
                try:
                    detail = json.loads(((run.out if run.ok else run.err) or "").strip().splitlines()[-1])
                except (ValueError, IndexError):
                    detail = None
                if not run.ok or not isinstance(detail, dict) or not detail.get("ok") or detail.get("stale"):
                    raise ActionError(502, "issue_check_failed", tx["issue_check_failed"].format(why="GitHub"))
                system, text = ic.prompt(detail, describe.language(app.root))
                got, cost, calls = None, 0.0, 0
                for model in tiers:
                    argv = ic.argv(app.runner.claude, model, system, text)
                    if not ic.argv_ok(argv, app.runner.claude):
                        raise ActionError(409, "issue_check_failed", tx["issue_check_failed"].format(why="too big"))
                    calls += 1
                    answer = ic.parse(ctx.call("claude.issue_check", ref, argv, ic.TIMEOUT).out or "", model)
                    cost += answer["cost_usd"] or 0.0
                    if answer["answer"] is None:
                        break
                    got = {**answer["answer"], "model": answer["used"] or model}
                    if got["verdict"] != "unclear":
                        break
        finally:
            with _ISSUES_LOCK:
                _ISSUES_CHECKING.discard(ref)
        self.audit_line("issue_check", ref, verdict=(got or {}).get("verdict", "-"), calls=calls, cost_ct=round(cost * 100, 3))
        if got is None:
            raise ActionError(502, "issue_check_failed", tx["issue_check_failed"].format(why="no verdict"))
        got = ic.settle(got, detail, tx["issue_check_no_proof"])
        result = {**got, "cost_usd": round(cost, 5), "at": ic.stamp(), "updated": detail.get("updated")}
        ic.keep(app.state_dir, ref, result)
        ctx.extra["issue_check"] = result
        ctx.note(tx[f"issue_check_{got['verdict']}"].format(title=m.short(row.get("title") or ref, 60), reason=m.short(got["reason"], 140)))

    def issue_move(self, ctx: Ctx, to: str, key: str, text: str) -> None:
        """A GitHub issue to its board's review or done state, on a person's click: the board script writes and reads
        back (comment, status, close), the cockpit only says what happened. Done takes the row out of the list at
        once (dismissed, as Done on any other row of a tracker); the next pass no longer lists the closed issue"""
        row = self.entry(key)["row"]
        ref = str(row.get("ref") or "")
        if not key.startswith("ref:") or not ISSUE_REF_RE.match(ref):
            raise self.not_applicable("only a GitHub issue moves on its board", "key")
        app = self.app
        argv = [sys.executable, app.runner.script(ISSUE_SCRIPT), "--root", str(app.root), to, ref,
                *([f"--text={text}"] if text.strip() else [])]
        ctx.subject = ref
        with _ISSUES_LOCK:
            if ref in _ISSUES_MOVING:
                raise ActionError(409, "issue_busy", "this issue is moving on its board already")
            _ISSUES_MOVING.add(ref)
        try:
            with ctx.unlocked():
                run = ctx.call(f"issue.{to}", ref, argv, ISSUE_TIMEOUT)
        finally:
            with _ISSUES_LOCK:
                _ISSUES_MOVING.discard(ref)
        try:
            data = json.loads((run.out or "").strip().splitlines()[-1])
        except (ValueError, IndexError):
            data = {}
        title = m.short(row.get("title") or ref, 60)
        if not run.ok or not isinstance(data, dict) or not data.get("ok"):
            why = (data.get("detail") or data.get("error")) if isinstance(data, dict) else None
            # stopped after a first write (a comment, one board): the board may have changed, say so
            word = "issue_partial" if isinstance(data, dict) and data.get("error") in ("partial", "readback") else "issue_failed"
            ctx.note(self.tx[word].format(title=title, err=m.short(str(why or run.err or "no answer"), 160)), bad=True)
            ctx.delta()
            return
        state = next((b.get("now") for b in data.get("boards") or [] if b.get("now")), None) or ""
        if to == "done":
            self.clear_twins(key)
            self.app.store.dismiss(key, "done", row.get("title") or ref)
            ctx.settled.append(key)
            ctx.note(self.tx["issue_closed"].format(title=title, state=state))
        else:
            ctx.note(self.tx["issue_in_review"].format(title=title, state=state))
        self.app.collector.request("both")
        ctx.delta()

    def v_note(self, ctx: Ctx, key: str, text: str) -> None:
        row = self.entry(key)["row"]
        if self.write_note(ctx, row, " ".join(text.split())):
            ctx.note(self.tx["note_added"].format(title=m.short(row["title"], 40), line=m.short(text, 60)), go=row_go(row))
            ctx.delta()

    def v_approve_all(self, ctx: Ctx, keys: list[str], confirm: bool = False) -> None:
        model = self.app.collector.model or {}
        allowed = set(model.get("approvable", []))
        if len(keys) < 2 or any(k not in allowed for k in keys):
            raise self.not_applicable("approve all needs more than one approvable row", "keys")
        rows = [e["row"] for e in self.entries(keys)]
        if not confirm:
            ctx.confirm = {"count": len(rows)}
            return
        done = sum(1 for row in rows if self.approve(ctx, row))
        ctx.note(self.tx["approve_all_done"].format(n=done, total=len(rows)), bad=done < len(rows))

    def v_team_role(self, ctx: Ctx, key: str, team: str) -> None:
        app, tx = self.app, self.tx
        row = self.entry(key)["row"]
        if not row.get("task") or row.get("inbox_id"):
            raise self.not_applicable("teams start on task rows")
        slug = self.slug(row)
        recipe = next(t for t in app.collector.teams if t["id"] == team)
        now = app.clock()
        runs = app.store.team_runs()
        st = m.team_state(row, runs, app.collector.teams, app.tabs.tab_list(), now)
        is_same = st is not None and st["team"]["id"] == team
        if is_same and not st["is_ready"]:
            ctx.note(tx["waits_for_role"].format(name=st["waiting_for"] or tx["prev_role"]))
            return
        role = st["next"] if is_same else (recipe["roles"][0] if recipe["roles"] else None)
        if not role:
            ctx.note(tx["all_roles_started"])
            return
        if not TEAM_RE.match(role["id"]):
            raise self.not_applicable("the role id fails validation", "team")
        if slug in app.collector.starting_items():
            ctx.note(tx["starting_already"].format(title=m.short(row["title"], 40)))
            return
        before = runs.get(slug)
        if is_same:
            # an inferred run (started elsewhere) has no record: its roles come from the team state
            earlier = list(before["roles"]) if before else [r["id"] for r in st["team"]["roles"][:st["started"]]]
            roles = earlier + [role["id"]]
        else:
            roles = [role["id"]]
        app.store.set_team_run(slug, {"team": team, "roles": roles, "at": int(now)})
        result = self.launch(ctx, [row], role["mode"], app.cfg.target, {"id": team, "role": role["id"], "name": role["name"]})
        if result in ("failed", "manual"):
            app.store.set_team_run(slug, before)

    # ------------------------------------------------------------ Merge of Work through (task.py merge, unmerge)

    def merge_row(self, key: str, field: str) -> dict:
        """The row of an open finite task under work/tasks/, else merge_not_task: no stream, no inbox item, no
        other row, no task closed meanwhile"""
        entry = self.entry(key, field)
        row, out = entry["row"], entry["out"] or {}
        slug = row.get("task")
        if (not key.startswith("task:") or row.get("inbox_id") or not isinstance(slug, str) or not SLUG_RE.match(slug)
                or row.get("stream") or out.get("stream")
                or not (self.app.root / "work" / "tasks" / slug / "STATUS.md").is_file()):
            raise ActionError(409, "merge_not_task", "only open tasks merge: no streams, no inbox items", field)
        return row

    def v_flow_merge(self, ctx: Ctx, keep: str, keys: list[str]) -> None:
        """Merge: the tasks of keys close as merged into the task of keep, one task.py merge each in the order given
        (their goal, notes and open steps come over as a section, their documents are linked). Every row is checked
        before the first write; a merge that fails is said and the next one goes on. One history entry, per merged
        task its undo (task_unmerge, back to the status it had) and an item on the kept task."""
        if len(keys) > MERGE_MAX:
            raise bad_arg("keys", f"must be 1 to {MERGE_MAX} task keys")
        if keep in keys:
            raise bad_arg("keys", "the task that stays is not merged into itself")
        for key in (keep, *keys):                       # every key first, then what each one is
            self.entry(key, "keep" if key == keep else "keys")
        kept = self.merge_row(keep, "keep")
        rows = [self.merge_row(key, "keys") for key in keys]
        into = self.slug(kept)
        merged, failed = [], []
        for row in rows:
            slug = self.slug(row)
            before = self.task_status(slug)     # read before the merge moves the folder: the undo restores it
            argv = self.task_cmd("merge", into, "--from", slug, "--heading", self.tx["merge_heading"], "--json")
            run = ctx.call("task.merge", slug, argv, SHORT_TIMEOUT)
            if not run.ok:
                failed.append(slug)
                ctx.note(self.tx["merge_failed"].format(title=m.short(row["title"], 40), err=m.short(run.err, 100)), bad=True)
                continue
            merged.append(slug)
            ctx.history.append({"key": row["key"], "title": str(row["title"])[:200], "kind": "task", "did": "merged",
                                "ident": slug, "into": into, "work_kind": "task", "undone_ms": None,
                                "undo": {"verb": "task_unmerge", "args": {"keep": into, "slug": slug,
                                                                          **({"as": before} if before in REOPEN_AS else {})}}})
            ctx.history.append({"key": kept["key"], "title": str(kept["title"])[:200], "kind": "task", "did": "merged_in",
                                "ident": into, "from": slug, "undo": None, "undone_ms": None})
            self.app.collector.settle(row["key"], self.tx["merge_heading"].replace("{slug}", slug))
            ctx.settled.append(row["key"])
        ctx.extra["merge"] = {"keep": into, "merged": merged, "failed": failed}
        if merged:
            names = ", ".join(m.short(r["title"], 40) for r in rows if r["task"] in merged)
            ctx.note(self.tx["merged"].format(names=names, title=m.short(kept["title"], 60)), go=row_go(kept))
            self.settle_soon(ctx)
        ctx.delta()
        self.app.collector.request("both")

    def v_task_unmerge(self, ctx: Ctx, keep: str, slug: str, **kw) -> None:
        """The undo of one merge: the section and the related lines leave the kept task, the merged task opens again
        with the status it had (task.py unmerge). Only an undo flow_merge handed out, only while the section stands
        between its markers as the merge left it. No flow gate: an undo, also from the history drawer."""
        status = kw.get("as")
        history = getattr(self.app, "history", None)
        it = history.open_undo("task_unmerge", {"keep": keep, "slug": slug, **({"as": status} if status else {})}) \
            if history is not None else None
        if it is None:
            raise self.not_applicable("nothing of that to take back", "slug")
        try:
            text = (self.app.root / "work" / "tasks" / keep / "STATUS.md").read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            text = ""
        first, last = merge_marks(slug)
        lines = [ln.strip() for ln in text.splitlines()]
        if first not in lines or last not in lines or lines.index(last) < lines.index(first):
            raise ActionError(409, "merge_changed", "the merged section was changed by hand", "keep")
        argv = self.task_cmd("unmerge", keep, "--from", slug, *(["--as", status] if status else []), "--json")
        run = ctx.call("task.unmerge", slug, argv, SHORT_TIMEOUT)
        if not run.ok:
            ctx.note(self.tx["reopen_failed"].format(err=m.short(run.err, 100)), bad=True)
            return
        history.mark(it)
        history.mark_where({"key": f"task:{keep}", "did": "merged_in", "from": slug})
        for key in (f"task:{slug}", f"task:{keep}"):
            self.app.collector.unsettle(key)
        ctx.extra["unmerge"] = {"keep": keep, "slug": slug}
        ctx.note(self.tx["merge_undone"].format(title=m.short(it.get("title") or slug, 60)),
                 go={"kind": "item", "key": f"task:{slug}"})
        self.settle_soon(ctx)
        self.app.collector.request("both")

    # ------------------------------------------------------------ describe (describe.py)

    def describe_ctx(self, ctx: Ctx):
        """The steps of a describe verb go on its record like any other call"""
        return lambda name, subject, argv, timeout, **kw: ctx.call(name, subject, argv, timeout, **kw)

    def v_describe_run(self, ctx: Ctx, key: str, ahead: bool = False) -> None:
        """One item's brief now: written while no person changed it, else a proposal; the model call runs
        without the write lock. A click always runs; a brief prepared ahead (the Work through page) only while
        the hour's budget has a call left"""
        app = self.app
        tx = app.describe.tx()
        if ahead and app.describe.budget_left() <= 0:
            raise ActionError(429, "describe_budget", tx["budget"], "ahead")
        result = app.describe.run_key(key, why="ahead" if ahead else "click", call=self.describe_ctx(ctx),
                                      unlocked=ctx.unlocked)
        # a brief prepared ahead stays quiet (no note to every page, so no toast per card); a click says what it did
        if not ahead:
            ctx.note(tx["written"].format(title=result["title"]) if result["outcome"] == "written" else tx["proposed"])
        ctx.extra["describe"] = app.describe.state_for(key)
        ctx.extra["outcome"] = result["outcome"]
        ctx.delta()

    # ------------------------------------------------------------ themes of the Work through page (themes.py)

    def v_flow_themes_run(self, ctx: Ctx, mode: str, keys: list) -> None:
        """One run of the themes over open points. A key whose row is gone since the page drew it (settled in
        between) is left out, the others run; only a run with no open key left is refused, before any model call.
        The model call runs on the themes' own lock, never the write lock (it writes nothing of the Bridge)"""
        app = self.app
        rows = []
        for key in keys:
            found = app.collector.resolve(key)
            if found:
                rows.append({**found["out"], "key": key})
        if not rows:
            raise ActionError(409, "stale_row", "the row is no longer there", "keys")
        done = app.themes.run(mode, rows, call=lambda name, subject, argv, timeout, **kw: ctx.call(name, subject, argv, timeout, **kw))
        # the page's own run for new points stays quiet; the click that orders all anew says what it did
        if mode == "regroup":
            ctx.note(app.themes.tx()["ordered"].format(n=done["n"]))
        ctx.extra["themes"] = app.themes.state()

    def _theme_row(self, key: str) -> None:
        if not self.app.collector.resolve(key):
            raise ActionError(409, "stale_row", "the row is no longer there", "key")

    def v_flow_theme_move(self, ctx: Ctx, key: str, theme: str) -> None:
        self._theme_row(key)
        name = self.app.themes.move(key, theme)
        ctx.note(self.app.themes.tx()["moved"].format(name=name))
        ctx.extra["themes"] = self.app.themes.state()

    def v_flow_theme_new(self, ctx: Ctx, key: str, name: str) -> None:
        self._theme_row(key)
        made = self.app.themes.new(key, name)
        ctx.note(self.app.themes.tx()["moved"].format(name=made))
        ctx.extra["themes"] = self.app.themes.state()

    def v_flow_theme_rename(self, ctx: Ctx, theme: str, name: str) -> None:
        made = self.app.themes.rename(theme, name)
        ctx.note(self.app.themes.tx()["renamed"].format(name=made))
        ctx.extra["themes"] = self.app.themes.state()

    # ------------------------------------------------------------ the Activity tab and the instruction line

    def v_flow_activity_summary(self, ctx: Ctx, key: str) -> None:
        """The summary of a point's activity (activity.py): the kept one while the rows are the same, else one model
        call outside the write lock. Quiet: the page shows it in place, no note goes to every page"""
        app = self.app
        summary = app.activity.summarize(key, call=self.describe_ctx(ctx))
        ctx.extra["summary"] = summary
        ctx.extra["flow_ai"] = app.activity.flow_ai()
        ctx.audit_extra["cached"] = summary["cached"]

    def v_flow_instruct(self, ctx: Ctx, text: str, keys: list, point: bool = False) -> None:
        """One sentence turned into a plan of steps (instruct.py); nothing runs here, the page runs it on a click"""
        app = self.app
        plan = app.instruct.run(text, keys, point, call=self.describe_ctx(ctx))
        ctx.extra["plan"] = plan
        ctx.extra["flow_ai"] = app.activity.flow_ai()
        ctx.audit_extra.update(points=plan["n"], steps=len(plan["steps"]))

    # ------------------------------------------------------------ the files tab's question to its records

    def v_files_ask(self, ctx: Ctx, text: str, paths: list) -> None:
        """One question over the records the page shows (cockpit.files_search, lib/work_find.py ask_*). A record a word
        of the block list names in its area (front matter and row), theme, path, title or the text that would go
        (record_check) is held back before anything is built, so it never reaches the model; a folder that is no
        record is left out, and when only such folders came the page is stale (files_ask_stale). Off by default,
        within budget_per_day (counted in activity.py's store, read again once the lock is taken), one at a time.
        The answer names records by number only"""
        app = self.app
        tx = TABLES["de" if str(getattr(app.cfg, "language", "en")).startswith("de") else "en"]["files_ask"]
        cfg = act.block(app, "files")
        if not cfg.get("enabled"):
            raise ActionError(409, "files_ask_off", tx["off"])
        words = list(cfg.get("block") or [])
        known = {folder: (slug, kind) for slug, kind, folder in wf.known_folders(app.root)}
        themes = app.themes.load()
        recs, held = [], []
        for path in paths:
            if path not in known:
                continue
            slug, kind = known[path]
            x = record_check(app, words, themes, path, slug, kind)
            if x["held"]:
                held.append(x["held"])
                continue
            front, row = x["front"], x["row"]
            recs.append({"slug": slug, "path": path, "title": x["title"], "status": front.get("status") or kind,
                         "area": row.get("area") or front.get("area") or front.get("context"), "theme": x["theme"],
                         "updated": next((str(front[k])[:10] for k in ("last_updated", "closed", "created") if front.get(k)), None),
                         "text": x["text"]})
        held_words = [w for w in words if any(w in h for h in held)]
        if not recs and not held:
            raise ActionError(409, "files_ask_stale", tx["stale"])
        if not recs:
            raise ActionError(409, "files_ask_held", tx["held"].format(n=len(held)))
        model = act.select_model(app, "files", act.FILES_SERVICE)
        if model is None:
            raise ActionError(503, "files_ask_unavailable", tx["unavailable"])
        if app.activity.budget_left("files") <= 0:
            raise ActionError(429, "files_ask_budget", tx["budget"])
        if not _FILES_ASKING.acquire(blocking=False):
            raise ActionError(409, "files_ask_running", tx["running"])
        try:
            # a second click that came in as the first call let go of the lock passed the read above: read it again
            if app.activity.budget_left("files") <= 0:
                raise ActionError(429, "files_ask_budget", tx["budget"])
            data = [{"n": i + 1, **{k: app.scrub(str(r[k])) if r[k] else r[k] for k in ("title", "slug", "status", "area", "theme", "updated")},
                     "text": app.scrub(r["text"])} for i, r in enumerate(recs)]
            from .describe import language
            system, prompt = wf.ask_prompt(app.scrub(text), data, language(app.root))
            argv = wf.ask_argv(app.runner.claude, model, system, prompt)
            if not wf.ask_argv_ok(argv, app.runner.claude, MODELS.values()):
                raise ActionError(409, "files_ask_too_big", tx["too_big"], "paths")
            run = self.describe_ctx(ctx)("claude.files", "files", argv, FILES_ASK_TIMEOUT)
            got = wf.ask_parse(run.out if run.ok else "", len(recs))
            app.activity.count_call("files", got["cost_usd"])
        finally:
            _FILES_ASKING.release()
        ctx.audit_extra.update(records=len(recs), held=len(held))
        if got["answer"] is None:
            why = "the answer holds none" if run.ok else ((run.err or "").strip().splitlines()[-1:] or ["no answer"])[0]
            raise ActionError(502, "files_ask_failed", tx["failed"].format(why=app.scrub(why)[:200]))
        files = [{**f, "slug": recs[f["n"] - 1]["slug"], "path": recs[f["n"] - 1]["path"], "title": recs[f["n"] - 1]["title"]}
                 for f in got["files"]]
        ctx.extra["ask"] = app.scrub_tree({"answer": got["answer"], "files": files, "sent": len(recs),
                                           "held": {"n": len(held), "words": held_words}, "model": act.alias(got["used"] or model),
                                           "left": app.activity.budget_left("files"), "at_ms": int(app.clock())})

    def v_timeline_ask(self, ctx: Ctx, text: str, since: str | None = None, until: str | None = None) -> None:
        """When was it done or discussed (cockpit.files_search, lib/work_find.py history_*): the first call turns the
        question into search terms and maybe a range of days, the lines of the history that hold the most of them are
        picked (history_candidates), every one a word of the block list names in its path, source or text is held back
        before anything is built, and the second call answers from the rest, naming them by number only. Off with the
        files tab's question, within its budget_per_day (one question counts once, both calls' cost together), one at
        a time. Nothing found: no second call, an answer of None. With `since`/`until` (the log page's range) only the
        lines of those days count; a range the question names narrows it further, never past it"""
        app = self.app
        tx = TABLES["de" if str(getattr(app.cfg, "language", "en")).startswith("de") else "en"]["timeline_ask"]
        cfg = act.block(app, "files")
        if not cfg.get("enabled"):
            raise ActionError(409, "timeline_ask_off", tx["off"])
        words = list(cfg.get("block") or [])
        model = act.select_model(app, "files", act.FILES_SERVICE)
        if model is None:
            raise ActionError(503, "timeline_ask_unavailable", tx["unavailable"])
        if app.activity.budget_left("files") <= 0:
            raise ActionError(429, "timeline_ask_budget", tx["budget"])
        if not _TIMELINE_ASKING.acquire(blocking=False):
            raise ActionError(409, "timeline_ask_running", tx["running"])
        got, sent, held, run = None, [], [], None
        try:
            if app.activity.budget_left("files") <= 0:
                raise ActionError(429, "timeline_ask_budget", tx["budget"])
            from .describe import language
            lang, today, question = language(app.root), dt.date.fromtimestamp(app.clock() / 1000).isoformat(), app.scrub(text)
            call = self.describe_ctx(ctx)
            system, prompt = wf.history_terms_prompt(question, lang, today)
            argv = wf.history_argv(app.runner.claude, model, system, prompt, wf.HISTORY_TERMS_SCHEMA)
            if not wf.history_argv_ok(argv, app.runner.claude, MODELS.values(), wf.HISTORY_TERMS_SCHEMA):
                raise ActionError(409, "timeline_ask_too_big", tx["too_big"], "text")
            run = call("claude.history", "files", argv, FILES_ASK_TIMEOUT)
            terms = wf.history_terms_parse(run.out if run.ok else "")
            cost = terms["cost_usd"] or 0.0
            # no terms came back: the question's own longer words still find something
            asked = terms["terms"] or [w for w in dict.fromkeys(text.lower().split()) if len(w) >= 4][:wf.HISTORY_TERMS_MAX]
            find = lambda since=None, until=None: wf.history_candidates(  # noqa: E731
                app.root, asked, transcripts=app.cfg.transcripts, meetings=app.cfg.meetings, since=since, until=until,
                block=words)
            # the page's range bounds whatever range the question names; nothing in the narrower one: the page's range
            lo = max(filter(None, (since, terms["from"])), default=None)
            hi = min(filter(None, (until, terms["to"])), default=None)
            narrower = (lo, hi) != (since, until)
            found = find(lo, hi) if not (lo and hi and hi < lo) else []
            found = found or (find(since, until) if narrower else [])
            # a line a word of the block list names, in itself, its path, its source or its file, never goes
            sent, held = [e for e in found if not e["held"]], [e["held"] for e in found if e["held"]]
            if sent:
                data = [{"n": i + 1, "date": e["date"], "time": e["time"], "kind": e["kind"], "source": app.scrub(e["source"]),
                         "text": app.scrub(e["text"])} for i, e in enumerate(sent)]
                system, prompt = wf.history_answer_prompt(question, data, lang, today)
                argv = wf.history_argv(app.runner.claude, model, system, prompt, wf.HISTORY_ANSWER_SCHEMA)
                # the most entries that fit into one call: the last ones go first
                while data and not wf.history_argv_ok(argv, app.runner.claude, MODELS.values(), wf.HISTORY_ANSWER_SCHEMA):
                    data, sent = data[:-1], sent[:-1]
                    system, prompt = wf.history_answer_prompt(question, data, lang, today)
                    argv = wf.history_argv(app.runner.claude, model, system, prompt, wf.HISTORY_ANSWER_SCHEMA)
                if not data:
                    raise ActionError(409, "timeline_ask_too_big", tx["too_big"], "text")
                run = call("claude.history", "files", argv, FILES_ASK_TIMEOUT)
                got = wf.history_answer_parse(run.out if run.ok else "", len(sent))
                cost += got["cost_usd"] or 0.0
            app.activity.count_call("files", cost or None)
        finally:
            _TIMELINE_ASKING.release()
        ctx.audit_extra.update(entries=len(sent), held=len(held), terms=len(asked))
        if sent and got["answer"] is None:
            why = "the answer holds none" if run.ok else ((run.err or "").strip().splitlines()[-1:] or ["no answer"])[0]
            raise ActionError(502, "timeline_ask_failed", tx["failed"].format(why=app.scrub(why)[:200]))
        keep = ("date", "time", "kind", "source", "path", "line", "text", "folder")
        cited = [{**{k: sent[c["n"] - 1].get(k) for k in keep}, **c} for c in (got["entries"] if got else [])]
        ctx.extra["timeline"] = app.scrub_tree({
            "answer": got["answer"] if got else None, "entries": cited, "terms": asked, "sent": len(sent),
            "held": {"n": len(held), "words": [w for w in words if any(w in h for h in held)]},
            "model": act.alias((got or {}).get("used") or terms.get("used") or model),
            "left": app.activity.budget_left("files"), "at_ms": int(app.clock())})

    def v_flow_attach(self, ctx: Ctx, key: str, name: str, data: bytes) -> None:
        """A document into the open task's deliverables/, flat, under its safe name (a taken one numbered -2 to -99),
        never through a link, never over a file; then a note on the task (text.py activity.attached) that the feed
        folds into the document's row. An inbox row attaches to the task it names. The audit line counts the bytes,
        never the name"""
        app = self.app
        tx = act.TEXT[act._lang(app)]
        if not act.flow_on(app):
            raise ActionError(409, "flow_off", tx["off"])
        if not act.block(app, "attach").get("enabled"):
            raise ActionError(409, "attach_off", tx["attach_off"])
        entry = self.entry(key)
        row = {**entry["row"], **(entry.get("out") or {})}
        task = act.open_task(app.root, row)
        if task is None:
            raise ActionError(409, "attach_no_task", tx["attach_no_task"], "key")
        slug, folder = task
        deliv = folder / "deliverables"
        try:
            inside = folder.resolve().is_relative_to((app.root / "work").resolve())
            if folder.is_symlink() or not inside or deliv.is_symlink() or (deliv.exists() and not deliv.is_dir()):
                raise self.not_applicable(tx["attach_folder"])
            if not deliv.exists():
                deliv.mkdir(mode=0o755)
                os.chmod(deliv, 0o755)
        except OSError as exc:
            raise self.not_applicable(tx["attach_failed"].format(err=m.short(str(exc), 100))) from None
        final = act.free_name(deliv, name)
        if final is None:
            raise ActionError(409, "attach_exists", tx["attach_exists"], "name")
        path = deliv / final
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        except FileExistsError:
            raise ActionError(409, "attach_exists", tx["attach_exists"], "name") from None
        except OSError as exc:
            raise self.not_applicable(tx["attach_failed"].format(err=m.short(str(exc), 100))) from None
        try:
            os.fchmod(fd, 0o644)
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
        except OSError as exc:
            os.close(fd)
            path.unlink(missing_ok=True)
            raise self.not_applicable(tx["attach_failed"].format(err=m.short(str(exc), 100))) from None
        os.close(fd)
        ctx.audit_extra["bytes"] = len(data)
        line = tx["attached"].format(name=final)
        run = ctx.call("task.note", slug, self.task_cmd("note", slug, "--", line), SHORT_TIMEOUT)
        if run.ok:
            ctx.note(line, go=row_go(row))
        else:
            ctx.note(self.tx["note_failed"].format(err=m.short(run.err, 100)), bad=True)
        app.activity.drop([key, f"task:{slug}"])
        rel = f"deliverables/{final}"
        found = app.activity.doc_row(key, entry, rel)
        if found:
            found["doc"]["attached"] = True
            found["by"] = {"kind": "you", "name": None}
        ctx.extra["attach"] = {"path": rel, "name": final, "bytes": len(data), "row": found}
        ctx.delta()

    def v_describe_apply(self, ctx: Ctx, key: str, proposal: str, brief: dict | None = None) -> None:
        app = self.app
        result = app.describe.apply(key, proposal, brief, call=self.describe_ctx(ctx))
        ctx.note(app.describe.tx()["applied"].format(title=result["title"]))
        ctx.extra["describe"] = app.describe.state_for(key)
        ctx.delta()

    def v_describe_discard(self, ctx: Ctx, key: str, proposal: str) -> None:
        app = self.app
        app.describe.discard(key, proposal)
        ctx.note(app.describe.tx()["discarded"])
        ctx.extra["describe"] = app.describe.state_for(key)
