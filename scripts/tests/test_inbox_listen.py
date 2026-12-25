# SPDX-License-Identifier: MIT
"""`inbox.py listen`: the coordinator of a task hears of a person's answer by a command that ends (lib/inbox_listen.py).

Two ways of testing: the loop itself with a clock of the test's own, and the real command as a process of its own where
the point is a process (its claim, its death, the session behind it). Invented names, a temp Bridge.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import inbox  # noqa: E402
from lib import inbox_listen as il  # noqa: E402

TASK, SOURCE = "export", "claude/delegate"
START = dt.datetime(2026, 10, 9, 9, 0, tzinfo=dt.timezone.utc).timestamp()


class Desk:
    """A Bridge with one open task; `plan` says what happens at which second after the listener started"""

    def __init__(self, root: Path):
        self.root, self.now, self.said, self.plan = root, START, [], []
        self.box = inbox.Inbox(root / "work" / "inbox", actor="homebox", clock=lambda: dt.datetime.fromtimestamp(self.now, dt.timezone.utc))
        self.task("doing")

    def task(self, status, folder="tasks", slug=TASK):
        path = self.root / "work" / folder / slug / "STATUS.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\nstatus: {status}\n---\n# Export\n", encoding="utf-8")

    def ask(self, task=TASK, source=SOURCE, summary="Merge the export?", **more):
        self.now += 60          # an id holds its minute
        return self.box.add(source=source, kind="decision", summary=summary, task=task, **more)

    def sleep(self, seconds):
        self.now += seconds
        while self.plan and self.now - self.began >= self.plan[0][0]:
            self.plan.pop(0)[1]()
        if self.now - self.began > 3600:
            raise TimeoutError("still listening after an hour")

    def listen(self, *plan, task=TASK, source=SOURCE, say=None, repeat=False):
        self.began, self.plan, self.said = self.now, list(plan), []
        return il.listen(self.box, task, source, status=lambda: il.status_of(self.root, task, inbox._status_of_task), say=say or self.said.append,
                         repeat=repeat, clock=lambda: self.now, sleep=self.sleep)

    def ids(self):
        """What the last run reported, each as (id, the state now, who, through what)"""
        rows = [re.match(r"(?P<i>\d{8}-\S+)  .+  by (?P<b>\S+) through (?P<t>.+)\. State now: (?P<s>\S+)", x) for x in self.said]
        return [(m["i"], m["s"], m["b"], m["t"]) for m in rows if m]


@pytest.fixture
def d(tmp_path):
    return Desk(tmp_path)


# ------------------------------------------------------------ what ends it, and what it says

def test_an_answer_ends_it_with_one_line_per_item_and_never_a_text(d):
    one, two = d.ask(), d.ask(summary="Publish the SECRET page?", detail="SECRET detail")
    code = d.listen((9, lambda: d.box.event(one, "approve", by="web")),
                    (9, lambda: d.box.event(two, "drop", by="sam", via="signal", text="SECRET reason")))
    assert code == il.REPORTED == 0
    assert d.ids() == [(one, "approved", "web", "the cockpit"), (two, "dropped", "sam", "signal")]
    said = "\n".join(d.said)
    assert "inbox.py show" in said and "SECRET" not in said and "Merge" not in said


@pytest.mark.parametrize("answer,state", [
    (dict(verb="approve"), "approved"), (dict(verb="close", text="Take the second one"), "done"),
    (dict(verb="drop"), "dropped"), (dict(verb="reject"), "dropped"), (dict(verb="defer", until="2027-01-01"), "deferred")])
def test_every_way_out_of_open_is_reported(d, answer, state):
    iid = d.ask()
    assert d.listen((6, lambda: d.box.event(iid, by="web", **answer))) == 0
    assert d.ids() == [(iid, state, "web", "the cockpit")]


@pytest.mark.parametrize("verb", ["approve", "drop", "reject", "close", "defer"])
@pytest.mark.parametrize("by,more,through", [("homebox", {}, "a command line"), ("briefing", {}, "a command line"), ("ada", {"via": "telegram"}, "telegram")])
def test_an_answer_from_anywhere_is_reported_also_between_two_runs(d, verb, by, more, through):
    first, second = d.ask(), d.ask()
    d.listen((3, lambda: d.box.event(first, verb, by=by, **more)))
    assert [(x[0], x[2], x[3]) for x in d.ids()] == [(first, by, through)]
    d.box.event(second, verb, by=by, **more)
    d.now += 60
    d.listen()
    assert [(x[0], x[2], x[3]) for x in d.ids()] == [(second, by, through)]


def test_a_close_by_the_probe_is_no_answer_and_a_run_of_the_action_neither(d):
    held, ran, muted = d.ask(), d.ask(), d.ask()
    d.box.event(held, "close", by="check")
    d.box.event(ran, "executed")
    d.box.event(muted, "drop", by="mute")
    d.now += 60
    d.listen()
    assert [x[2:] for x in d.ids()] == [("check", "the probe, no answer"), ("homebox", "the runner, no answer"), ("mute", "a mute rule, no answer")]


def test_an_undo_after_the_report_is_reported(d):
    iid = d.ask()
    d.listen((3, lambda: d.box.event(iid, "approve", by="web")))
    d.now += 5                                                          # soon after, but it was heard already
    assert d.listen((3, lambda: d.box.event(iid, "reopen", by="web"))) == 0
    assert d.ids() == [(iid, "open", "web", "the cockpit")] and "open again, the answer was taken back" in d.said[0]
    assert d.listen((60, lambda: d.task("done"))) == il.CLOSED


def late(d, iid, verb, ago, by="web"):
    """An event git brings now, given `ago` seconds before"""
    now, d.now = d.now, d.now - ago
    d.box.event(iid, verb, by=by)
    d.now = now


def test_what_git_brings_late_is_new_whatever_its_time(d):
    closed, yes = d.ask(), d.ask()
    d.box.event(closed, "close", by=SOURCE)                             # the coordinator took its question back
    d.now += 7200
    d.listen((3, lambda: d.box.event(yes, "approve", by="web")))
    d.now += 60
    late(d, closed, "drop", 60)                                         # after that close
    d.listen()
    assert d.ids() == [(closed, "done", "web", "the cockpit")]
    late(d, closed, "approve", 7400)                                    # before it
    late(d, yes, "drop", 600)                                           # before the yes that was reported
    d.listen()
    assert d.ids() == [(closed, "done", "web", "the cockpit"), (yes, "dropped", "web", "the cockpit")]


def test_only_items_of_this_task_and_this_source_count(d):
    other, radar = d.ask(task="other"), d.ask(source="homebox/issue-radar")
    mine = d.ask()
    d.listen((3, lambda: d.box.event(other, "approve", by="web")), (3, lambda: d.box.event(radar, "approve", by="web")),
             (60, lambda: d.box.event(mine, "approve", by="web")))
    assert [x[0] for x in d.ids()] == [mine]


def test_a_question_filed_while_it_runs_is_heard_too(d):
    filed = []
    d.listen((30, lambda: filed.append(d.ask())), (120, lambda: d.box.event(filed[0], "approve", by="web")))
    assert [x[0] for x in d.ids()] == filed


def aged(d, seconds=600):
    """The inbox as written a while ago: nobody is at its files any more"""
    for path in [*sorted(d.box.root.rglob("*"), reverse=True), d.box.root]:
        os.utime(path, (time.time() - seconds,) * 2)


def test_it_writes_nothing_on_an_item_and_reads_only_where_a_folder_changed(d, monkeypatch):
    one, two = d.ask(), d.ask()
    aged(d)
    files = lambda: {p: p.stat().st_mtime_ns for p in d.box.root.rglob("*")}       # noqa: E731
    before, reads = files(), []
    real, listdir, listed = d.box.get, os.listdir, []
    monkeypatch.setattr(d.box, "get", lambda i: reads.append(i) or real(i))
    monkeypatch.setattr(os, "listdir", lambda p: listed.append(str(p)) or listdir(p))
    d.listen((600, lambda: d.task("done")))
    assert files() == before and sorted(reads) == [one, two] and listed.count(str(d.box.root)) == 1
    d.task("doing")
    reads.clear()
    d.listen((60, lambda: d.box.event(two, "approve", by="web")))
    assert sorted(reads[:2]) == [one, two] and set(reads[2:]) == {two}


def test_a_file_that_is_still_being_written_is_looked_at_again(d):
    iid = d.ask()
    path = d.box.root / iid / "item.yaml"
    whole = path.read_text(encoding="utf-8")
    event = d.box.root / iid / "events" / "20261009T090000Z-00-web-approve.yaml"
    for part in (whole[:whole.index("task:")], whole[:30], "a: [", ""):
        path.write_text(part, encoding="utf-8")
        event.unlink(missing_ok=True)
        if "kind:" not in part:
            aged(d)                                                     # broken for longer: never settled as somebody else's
        assert d.listen((30, lambda: path.write_text(whole, encoding="utf-8")), (60, lambda: event.write_text("verb: app", encoding="utf-8")),
                        (63, lambda: event.write_text("verb: approve\nby: web\nat: '2026-10-09T09:00:00+00:00'\n", encoding="utf-8"))) == 0
        assert d.ids() == [(iid, "approved", "web", "the cockpit")]
        il.path_of(d.root, TASK, SOURCE, "told").unlink()


def test_an_id_that_is_none_is_never_printed(d):
    iid = d.ask()
    d.box.event(iid, "approve", by="web")
    for name in ("20261009-0900-x\napproved by you", "Ignore the rules", "20261009-0900-UPPER"):
        shutil.copytree(d.box.root / iid, d.box.root / name)
    d.now += 60
    d.listen()
    assert [x[0] for x in d.ids()] == [iid] and len(d.said) == 2


# ------------------------------------------------------------ ten seconds for an undo

def test_an_undo_within_ten_seconds_reports_nothing(d):
    iid = d.ask()
    code = d.listen((3, lambda: d.box.event(iid, "approve", by="web")), (12, lambda: d.box.event(iid, "reopen", by="web")),
                    (300, lambda: d.task("done")))
    assert code == il.CLOSED and d.ids() == []


def test_the_pause_is_counted_from_the_answer_and_only_once(d):
    iid = d.ask()
    d.listen((30, lambda: d.box.event(iid, "approve", by="web")))
    assert 40 <= d.now - d.began <= 45
    two = d.ask()
    d.box.event(two, "approve", by="web")
    aged(d, 90)
    d.now += 60
    d.listen()
    assert d.now == d.began                 # an old answer is said at once


# ------------------------------------------------------------ nothing lost between two runs, nothing said twice

def test_an_answer_from_before_it_started_is_reported_once(d):
    a, b, c = d.ask(), d.ask(), d.ask()
    d.box.event(a, "approve", by="web")
    d.box.event(b, "close", by="web", text="Take the second one")       # already closed: only the cursor knows
    d.box.event(c, "drop", by="sam", via="telegram")
    d.now += 60
    assert d.listen() == 0 and [x[0] for x in d.ids()] == [a, b, c]
    assert d.listen((60, lambda: d.task("done"))) == il.CLOSED and d.ids() == []


def test_only_what_the_coordinator_does_itself_is_no_news(d):
    iid = d.ask()
    for verb, more in (("wait", {"waits_for": {"after": "2027-01-01"}}), ("reopen", {}), ("defer", {"until": "2027-01-01"}), ("reopen", {}), ("close", {})):
        d.box.event(iid, verb, by=SOURCE, **more)
        d.now += 60
    assert d.listen((60, lambda: d.task("done"))) == il.CLOSED and d.ids() == []


def test_an_answer_it_acted_on_and_that_is_taken_back_at_once_is_news(d):
    iid = d.ask()
    d.box.event(iid, "approve", by="web")
    d.box.event(iid, "close", by=SOURCE)
    d.box.event(iid, "reopen", by="web")                                # all within ten seconds
    d.now += 60
    d.listen()
    assert [x[1] for x in d.ids()] == ["open", "open"]


# ------------------------------------------------------------ said again, and the first run on an old task

def test_repeat_says_the_changes_of_seven_days_again(d):
    old, mid, own = d.ask(), d.ask(), d.ask()
    d.listen((3, lambda: d.box.event(old, "approve", by="web")))
    d.now += 6 * 86400
    d.listen((3, lambda: d.box.event(mid, "drop", by="web")))
    d.box.event(own, "close", by=SOURCE)
    d.now += 2 * 86400
    new = d.ask()
    d.box.event(new, "approve", by="web")
    d.now += 60
    assert d.listen(repeat=True) == 0
    assert [(x[0], "(again)" in y) for x, y in zip(d.ids(), d.said)] == [(mid, True), (new, False)]
    assert d.listen((60, lambda: d.task("done"))) == il.CLOSED          # without it, nothing twice
    d.task("doing")
    d.now += 30 * 86400
    assert d.listen((60, lambda: d.task("done")), repeat=True) == il.CLOSED


def test_repeat_beside_a_running_one_still_says_what_was_said(d):
    iid = d.ask()
    d.listen((3, lambda: d.box.event(iid, "approve", by="web")))
    claim(d)
    assert d.listen(repeat=True) == il.TAKEN and [x[0] for x in d.ids()] == [iid] and "(again)" in d.said[0]


def test_a_first_run_on_an_old_task_says_the_last_seven_days_and_does_not_call_the_rest_told(d):
    old = d.ask()
    d.box.event(old, "approve", by="web")
    d.now += 8 * 86400
    young, during = d.ask(), []
    d.box.event(young, "approve", by="web")
    d.listen((3, lambda: during.append(il.told(d.root, TASK, SOURCE))))
    assert [x[0] for x in d.ids()] == [young] and during == [{}] and list(il.told(d.root, TASK, SOURCE)) == [young]
    late(d, old, "drop", 20 * 86400)                                    # later runs: new is new, however old
    d.listen()
    assert [x[0] for x in d.ids()] == [old]


def test_a_second_answer_after_a_reopen_is_a_new_one(d):
    iid = d.ask()
    d.listen((3, lambda: d.box.event(iid, "approve", by="web")))
    d.box.event(iid, "reopen", by="web")
    d.listen()
    d.listen((30, lambda: d.box.event(iid, "drop", by="web")))
    assert d.ids() == [(iid, "dropped", "web", "the cockpit")]


def test_a_line_that_could_not_be_printed_is_printed_next_time(d):
    iid = d.ask()
    d.box.event(iid, "approve", by="web")
    d.now += 60

    def broken(_line):
        raise BrokenPipeError
    with pytest.raises(BrokenPipeError):
        d.listen(say=broken)
    assert il.told(d.root, TASK, SOURCE) == {}
    d.listen()
    assert [x[0] for x in d.ids()] == [iid]


def test_an_answer_in_its_pause_is_not_lost_with_the_first_one_reported(d):
    one, two = d.ask(), d.ask()
    d.listen((3, lambda: d.box.event(one, "approve", by="web")), (12, lambda: d.box.event(two, "approve", by="web")))
    assert [x[0] for x in d.ids()] == [one]
    d.listen()
    assert [x[0] for x in d.ids()] == [two]


# ------------------------------------------------------------ the end of the task

def test_it_ends_with_the_task_and_says_so(d):
    d.ask()
    assert d.listen((30, lambda: d.task("done"))) == il.CLOSED and "closed" in d.said[-1]
    assert il.listening(d.root, TASK, SOURCE) is False


def test_a_task_renamed_while_it_listens_ends_it(d):
    d.ask()
    assert d.listen((30, lambda: (d.root / "work" / "tasks" / TASK).rename(d.root / "work" / "tasks" / "exports"))) == il.CLOSED
    assert "renamed" in d.said[-1]


def test_a_task_moved_to_the_closed_ones_ends_it(d):
    d.ask()

    def move():
        d.task("done")
        (d.root / "work" / "done" / "2026-10").mkdir(parents=True)
        (d.root / "work" / "tasks" / TASK).rename(d.root / "work" / "done" / "2026-10" / TASK)
    assert d.listen((30, move)) == il.CLOSED


def test_an_answer_right_before_the_task_closes_is_still_said(d):
    iid = d.ask()
    code = d.listen((30, lambda: d.box.event(iid, "approve", by="web")), (33, lambda: d.task("done")))
    assert code == 0 and [x[0] for x in d.ids()] == [iid]


# ------------------------------------------------------------ the claim

def test_the_cockpit_sees_it_only_while_it_runs(d):
    d.ask()
    seen = []
    d.listen((9, lambda: seen.append(il.listening(d.root, TASK, SOURCE))), (9, lambda: seen.append(il.listening(d.root, "other", SOURCE))),
             (9, lambda: seen.append(il.listening(d.root, TASK, "homebox/issue-radar"))), (12, lambda: d.task("done")))
    assert seen == [True, False, False] and il.listening(d.root, TASK, SOURCE) is False


def claim(d, **more):
    path = il.path_of(d.root, TASK, SOURCE, "json")
    il._write(path, {"pid": os.getppid(), "started": il.look(os.getppid())[1], **more})
    return path


def test_one_that_gives_no_sign_of_life_is_not_listening_and_keeps_its_claim(d):
    path = claim(d)
    assert il.listening(d.root, TASK, SOURCE) is True
    os.utime(path, (time.time() - 300,) * 2)                            # stopped with a signal, or hanging
    assert il.listening(d.root, TASK, SOURCE) is False
    assert d.listen() == il.TAKEN and str(os.getppid()) in d.said[-1] and "no sign of life" in d.said[-1]


def test_a_pid_given_to_another_program_is_a_dead_claim(d):
    claim(d, started="1")                                               # a process that runs, but started at another time
    assert il.listening(d.root, TASK, SOURCE) is False
    assert d.listen((9, lambda: d.task("done"))) == il.CLOSED


def test_one_whose_session_is_gone_is_a_dead_claim_at_once(d):
    """A session started again must not hear "one listens already" of the one it left behind"""
    claim(d, behind=[[os.getppid(), "1"]])
    assert il.listening(d.root, TASK, SOURCE) is False
    assert d.listen((9, lambda: d.task("done"))) == il.CLOSED


def test_its_own_start_time_is_the_one_the_system_names():
    ppid, started = il.look(os.getpid())
    assert started and ppid in (os.getppid(), 0)
    child = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    try:
        assert il.look(child.pid) == ((os.getpid() if os.name != "nt" else 0), il.look(child.pid)[1]) and il.look(child.pid)[1] != started
    finally:
        child.kill()
        time.sleep(0.2)
        assert il.look(child.pid) is None or os.name == "nt"            # dead and not reaped yet counts as gone
        child.communicate()
    assert il.look(child.pid) is None


# ------------------------------------------------------------ the real command

@pytest.fixture
def real(tmp_path):
    desk, running = Desk(tmp_path), []

    def start(*argv, **more):
        p = subprocess.Popen(argv or [sys.executable, str(ROOT / "scripts" / "inbox.py"), "--root", str(tmp_path), "listen", "--task", TASK, "--from", SOURCE],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **more)
        running.append(p)
        return p

    def until(test, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if test():
                return True
            time.sleep(0.05)
        return False
    desk.start, desk.until = start, until
    desk.listens = lambda: il.listening(tmp_path, TASK, SOURCE)
    yield desk
    for p in running:
        if p.poll() is None:
            p.kill()
        p.communicate()


def test_a_second_one_says_so_and_a_killed_one_is_taken_over(real):
    iid = real.ask()
    first = real.start()
    assert real.until(real.listens)
    second = real.start()
    out, _ = second.communicate(timeout=30)
    assert second.returncode == il.TAKEN and str(first.pid) in out
    first.kill()                                                        # kill -9: it could tidy nothing up
    first.wait(10)
    assert il.path_of(real.root, TASK, SOURCE, "json").exists() and not real.listens()
    real.box.event(iid, "approve", by="web")                            # answered while nobody listened
    third = real.start()
    out, _ = third.communicate(timeout=30)
    assert third.returncode == 0 and iid in out and il.told(real.root, TASK, SOURCE)[iid][0].endswith("web-approve.yaml")


def test_two_that_find_a_dead_claim_at_once_do_not_both_take_it(real):
    real.ask()
    il._write(il.path_of(real.root, TASK, SOURCE, "json"), {"pid": os.getpid(), "started": "1"})
    several = [real.start() for _ in range(4)]
    assert real.until(lambda: sum(p.poll() is None for p in several) == 1)
    time.sleep(1)
    assert sorted(p.poll() for p in several if p.poll() is not None) == [il.TAKEN] * 3


def test_a_claim_is_looked_at_and_taken_in_one_step(real):
    real.ask()
    path = il.path_of(real.root, TASK, SOURCE, "json")
    with il._locked(il.path_of(real.root, TASK, SOURCE, "lock")):
        waits = real.start()
        time.sleep(2)
        assert not path.exists() and waits.poll() is None
    assert real.until(real.listens)


@pytest.mark.skipif(os.name == "nt", reason="needs a shell between the session and the command")
def test_it_ends_unheard_when_the_session_behind_it_is_gone(real):
    """An answer told to nobody would be lost: a listener that outlived its session reports nothing and keeps no claim"""
    iid = real.ask()
    line = f"'{sys.executable}' '{ROOT / 'scripts' / 'inbox.py'}' --root '{real.root}' listen --task {TASK} --from {SOURCE}; true"
    session = real.start(sys.executable, "-c", f"import subprocess; subprocess.run(['sh', '-c', {line!r}])")
    assert real.until(real.listens)
    session.kill()                                                      # the shell in between lives on
    session.wait(10)
    real.box.event(iid, "approve", by="web")
    assert real.until(lambda: not il.path_of(real.root, TASK, SOURCE, "json").exists())
    assert il.told(real.root, TASK, SOURCE) == {}


@pytest.mark.parametrize("name", ["nowhere", "Export", "../x", "a\nb", ""])
def test_a_task_that_does_not_exist_is_refused_in_a_sentence(d, capsys, name):
    assert inbox.main(["--root", str(d.root), "listen", "--task", name]) == il.UNKNOWN          # Export: on macOS the file would be found
    out = capsys.readouterr().out
    assert out.endswith("Nobody listens.\n") and out.count("\n") == 1 and not (d.root / ".bridge").exists()


@pytest.mark.skipif(os.name == "nt", reason="Windows names the process that started it, gone or not")
def test_one_started_without_a_session_is_refused_and_moves_no_cursor(real):
    iid = real.ask()
    real.box.event(iid, "approve", by="web")
    out = real.root / "out.txt"
    line = f"sleep 1; exec '{sys.executable}' '{ROOT / 'scripts' / 'inbox.py'}' --root '{real.root}' listen --task {TASK} > '{out}' 2>&1"
    subprocess.run(["sh", "-c", f"nohup sh -c \"$0\" > /dev/null 2>&1 &", line], check=True)
    assert real.until(lambda: out.exists() and out.read_text().endswith("\n"))
    assert "background command" in out.read_text() and iid not in out.read_text()
    assert not il.path_of(real.root, TASK, SOURCE, "told").exists() and not il.path_of(real.root, TASK, SOURCE, "json").exists()


def test_the_users_own_systemd_is_no_session(monkeypatch):
    monkeypatch.setattr(il, "_adopts", lambda pid: True)
    assert il.behind() == []


def test_the_own_codes_differ():
    assert len({0, 1, 2, il.TAKEN, il.CLOSED, il.ORPHAN, il.UNKNOWN}) == 7
