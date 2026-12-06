# SPDX-License-Identifier: MIT
"""A calendar section that icalBuddy cannot read for lack of Calendar access says so, and falls back.

icalBuddy answers "No calendars." to a process with no (or write-only) Calendar access, which reads like an
empty account instead of a missing permission. The section names the cause and the fix; and when another
profile's run on this machine read the same calendar a few hours ago, those rows stand, marked as earlier.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "scripts" / "tests" / "fixtures" / "briefing"
sys.dont_write_bytecode = True


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


bf = sys.modules.get("briefing") or _load("briefing", ROOT / "scripts" / "briefing.py")
bv = sys.modules.get("briefing_view") or _load("briefing_view", ROOT / "scripts" / "lib" / "briefing_view.py")

NOW = dt.datetime(2026, 10, 4, 12, 0)
GOOD = (FIX / "calendar" / "icalbuddy.txt").read_text(encoding="utf-8")
RAW = "icalBuddy: error: No calendars."


class Run:
    """icalBuddy as a script: one answer per call (an Exception is raised)."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, argv, timeout=30, cwd=None):
        self.calls.append(list(argv))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def denied(text=RAW):
    return bf.SourceError(text)


def bridge(tmp_path: Path, language: str | None = None) -> Path:
    root = tmp_path / "bridge"
    (root / "work" / "inbox").mkdir(parents=True)
    (root / "bridge-config.yaml").write_text(yaml.safe_dump({"language": language} if language else {}),
                                             encoding="utf-8")
    return root


def section(**extra):
    return {"kind": "calendar", "provider": "icalbuddy", "days": 1, **extra}


def run_profile(root, pid, run, now=NOW, **extra):
    ctx = bf.Context(root, now=now, run=run)
    return bf.collect(root, {"id": pid, "sections": [section(**extra)]}, ctx)["sections"][0]


def kept(root, pid, now=NOW, **extra):
    """A profile whose live call worked: it leaves its answer where other profiles can find it."""
    sec = run_profile(root, pid, Run(GOOD), now=now, **extra)
    assert sec["status"] == "ok", sec
    return sec


def test_no_calendars_names_the_missing_access_and_keeps_the_raw_text(tmp_path):
    sec = run_profile(bridge(tmp_path), "p", Run(denied()))
    assert sec["status"] == "error"
    assert "System Settings" in sec["reason"] and "Calendars" in sec["reason"] and "full access" in sec["reason"]
    assert sec["reason"] != RAW and sec["detail"] == RAW


def test_the_message_follows_the_conversation_language(tmp_path):
    sec = run_profile(bridge(tmp_path, "de"), "p", Run(denied()))
    assert sec["reason"] == bv.LABELS_DE["calendar_no_access"] and "Systemeinstellungen" in sec["reason"]
    assert bv.LABELS["calendar_no_access"] != bv.LABELS_DE["calendar_no_access"]


def test_other_permission_shaped_errors_say_the_same(tmp_path):
    raws = ("icalBuddy: error: Access to calendars was denied.", "icalBuddy: error: not authorized to access calendars")
    for n, raw in enumerate(raws):
        sec = run_profile(bridge(tmp_path / str(n)), "p", Run(denied(raw)))
        assert "System Settings" in sec["reason"] and sec["detail"] == raw


def test_an_unrelated_failure_stays_as_it_is(tmp_path):
    sec = run_profile(bridge(tmp_path), "p", Run(denied("icalBuddy: boom")))
    assert sec["status"] == "error" and sec["reason"] == "icalBuddy: boom" and "detail" not in sec


def test_a_recent_answer_of_another_profile_stands_marked_as_earlier(tmp_path):
    root = bridge(tmp_path)
    kept(root, "cockpit", now=NOW - dt.timedelta(hours=2))
    sec = run_profile(root, "morning", Run(denied()))
    assert sec["status"] == "ok"
    assert [i["title"] for i in sec["items"]] == ["Standup", "Customer review", "Holiday"]
    assert sec["cached_at"] == "2026-10-04T10:00:00"
    assert sec["stale"]["permission"] is True and sec["stale"]["as_of"] == "10:00"
    assert "System Settings" in sec["stale"]["reason"] and sec["detail"] == RAW


def test_the_note_names_the_time_and_keeps_the_permission_message(tmp_path):
    root = bridge(tmp_path)
    kept(root, "cockpit", now=NOW - dt.timedelta(hours=2))
    note = run_profile(root, "morning", Run(denied()))["stale"]["note"]
    assert bv.labels_for("en")["calendar_stale"].format(time="10:00") in note and "System Settings" in note


def test_an_answer_older_than_the_limit_is_not_used(tmp_path):
    root = bridge(tmp_path)
    kept(root, "cockpit", now=NOW - dt.timedelta(hours=7))
    sec = run_profile(root, "morning", Run(denied()))
    assert sec["status"] == "error" and "System Settings" in sec["reason"] and "stale" not in sec


def test_the_limit_is_a_config_key(tmp_path):
    root = bridge(tmp_path)
    kept(root, "cockpit", now=NOW - dt.timedelta(hours=7))
    assert run_profile(root, "m1", Run(denied()), calendar_fallback_hours=8)["status"] == "ok"
    kept(root, "cockpit", now=NOW - dt.timedelta(hours=2))
    assert run_profile(root, "m2", Run(denied()), calendar_fallback_hours=1)["status"] == "error"
    assert run_profile(root, "m3", Run(denied()), calendar_fallback_hours=0)["status"] == "error"


def test_a_different_calendar_source_gets_no_fallback(tmp_path):
    root = bridge(tmp_path)
    kept(root, "cockpit", now=NOW - dt.timedelta(hours=1), exclude_calendars=["Holidays"])
    assert run_profile(root, "m1", Run(denied()))["status"] == "error"                       # other exclusions
    assert run_profile(root, "m2", Run(denied()), exclude_calendars=["Holidays"],
                       info_calendars=["Family"])["status"] == "error"                       # other info calendars
    assert run_profile(root, "m3", Run(denied()), exclude_calendars=["Holidays"], days=3)["status"] == "error"
    assert run_profile(root, "m4", Run(denied()), exclude_calendars=["Holidays"])["status"] == "ok"


def test_a_different_own_calendars_list_gets_no_fallback(tmp_path):
    # the kept rows carry the info mark `own_calendars` decided, so another list is another source
    root = bridge(tmp_path)
    kept(root, "cockpit", now=NOW - dt.timedelta(hours=1), own_calendars=["Work"])
    assert run_profile(root, "m1", Run(denied()))["status"] == "error"                       # none at all
    assert run_profile(root, "m2", Run(denied()), own_calendars=["Work", "Family"])["status"] == "error"
    assert run_profile(root, "m3", Run(denied()), own_calendars=["Work"])["status"] == "ok"
    assert run_profile(root, "m4", Run(denied()), own_calendars=["Work"],
                       info_calendars=["Family"])["status"] == "error"                       # info list differs


def test_an_answer_of_yesterday_is_not_today(tmp_path):
    root = bridge(tmp_path)
    kept(root, "cockpit", now=NOW - dt.timedelta(hours=13))   # 23:00 the day before
    sec = run_profile(root, "m", Run(denied()), now=NOW.replace(hour=2), calendar_fallback_hours=24)
    assert sec["status"] == "error"


def test_another_profiles_answer_is_never_overwritten_or_aged(tmp_path):
    root = bridge(tmp_path)
    kept(root, "cockpit", now=NOW - dt.timedelta(hours=5, minutes=30))
    before = {p: p.read_bytes() for p in (root / ".bridge").rglob("*.json")}
    assert before
    assert run_profile(root, "m1", Run(denied()), now=NOW - dt.timedelta(minutes=1))["status"] == "ok"
    assert {p: p.read_bytes() for p in (root / ".bridge").rglob("*.json")} == before   # nothing written by the fallback
    # the earlier fetch does not look younger because a profile fell back to it
    assert run_profile(root, "m2", Run(denied()), now=NOW + dt.timedelta(hours=1))["status"] == "error"


def test_a_live_answer_carries_no_marks(tmp_path):
    sec = run_profile(bridge(tmp_path), "p", Run(GOOD))
    assert sec["status"] == "ok" and "stale" not in sec and "detail" not in sec
