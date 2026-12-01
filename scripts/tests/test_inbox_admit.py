# SPDX-License-Identifier: MIT
"""Contract for the inbox admission policy (`inbox.admit`, `inbox.cap` in bridge-config.yaml).

Why: automatic sources filed everything they noticed, and the person's list filled with reports
nobody had to act on. The policy turns the default around: a source reaches the person's list only
when it is admitted, and an admitted source shows at most `cap` open items at a time.

* no policy (no `admit`, no `cap`): every item is visible, exactly as before;
* a source that is not admitted is logged, not listed: its item is filed and closed at once by
  `admission`, so it stays countable and readable (`list --hidden`);
* a not-admitted item that carries buttons (`action`, `actions`) is a carrier: it stays open so the
  buttons keep working, but no list, briefing or watcher shows it;
* an admitted source over its cap: the further items stay open but hidden, the visible one says how
  many more wait behind it, and when it closes the next one moves up;
* exempt from both, always: urgency `now` (an outage), gate `only-you`, an item with a `due` date.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "inbox.py"

spec = importlib.util.spec_from_file_location("inbox", SCRIPT)
assert spec is not None and spec.loader is not None
inbox = importlib.util.module_from_spec(spec)
sys.modules["inbox"] = inbox
sys.dont_write_bytecode = True
spec.loader.exec_module(inbox)

NOW = dt.datetime(2026, 12, 1, 10, 0)


def make(tmp_path, policy=None):
    now = [NOW]
    box = inbox.Inbox(tmp_path / "work" / "inbox", actor="laptop", clock=lambda: now[0], policy=policy)
    box.tick = lambda: now.__setitem__(0, now[0] + dt.timedelta(minutes=1))
    return box


def add(box, **kw):
    """One item, one minute after the last: the order of filing is the order the cap keeps."""
    base = dict(source="host/watcher", kind="finding", summary="Something was noticed")
    base.update(kw)
    if hasattr(box, "tick"):
        box.tick()
    return box.add(**base)


def visible(box):
    return [i.id for i in box.open_items()]


# ---------------------------------------------------------------- no policy

def test_without_a_policy_everything_stays_visible(tmp_path):
    box = make(tmp_path, policy={})
    ids = [add(box, summary=f"finding {n}") for n in range(3)]
    assert visible(box) == ids


def test_policy_is_read_from_bridge_config(tmp_path):
    (tmp_path / "bridge-config.yaml").write_text("inbox:\n  admit: [person/*]\n", encoding="utf-8")
    box = inbox.Inbox(tmp_path / "work" / "inbox", actor="laptop", clock=lambda: NOW)
    noise = add(box, source="host/watcher")
    keep = add(box, source="person/chat")
    assert box.get(noise).state == "done"
    assert visible(box) == [keep]


# ---------------------------------------------------------------- admission

def test_a_source_not_admitted_is_logged_and_closed(tmp_path):
    box = make(tmp_path, policy={"admit": ["claude"]})
    item_id = add(box, source="host/nightly")
    item = box.get(item_id)
    assert item.state == "done"
    assert item.events[-1].by == inbox.ADMIT_ACTOR
    assert visible(box) == []


def test_admitted_sources_match_by_pattern_and_case(tmp_path):
    box = make(tmp_path, policy={"admit": ["Session*", "tab:*"]})
    a = add(box, source="session:review")
    b = add(box, source="tab:offer")
    assert visible(box) == [a, b]


def test_a_carrier_with_buttons_stays_open_but_hidden(tmp_path):
    box = make(tmp_path, policy={"admit": ["claude"]})
    item_id = add(box, source="chain/notify", kind="decision",
                  action={"argv": ["true"], "label": "go on"})
    assert box.get(item_id).state == "open"
    assert visible(box) == []
    assert item_id in [i.id for i in box.open_items(include_hidden=True)]


def test_empty_actions_is_no_carrier(tmp_path):
    box = make(tmp_path, policy={"admit": ["claude"]})
    item_id = add(box, source="host/nightly", actions=[])
    assert box.get(item_id).state == "done"


@pytest.mark.parametrize("extra", [{"urgency": "now"}, {"gate": "only-you"}, {"due": "2026-12-03"}])
def test_exempt_items_pass_admission(tmp_path, extra):
    box = make(tmp_path, policy={"admit": ["claude"]})
    item_id = add(box, source="host/watcher", **extra)
    assert visible(box) == [item_id]


def test_a_repeat_under_its_key_is_not_closed_again(tmp_path):
    box = make(tmp_path, policy={"admit": ["host/*"]})
    first = add(box, key="k:1")
    assert add(box, key="k:1") == first
    assert box.get(first).state == "open"


def test_a_muted_item_stays_dropped_not_closed(tmp_path):
    box = make(tmp_path, policy={"admit": ["claude"]})
    seed = add(box, source="host/watcher", urgency="now", key="w:a:1")
    box.drop(seed, reason="source")
    again = add(box, source="host/watcher", summary="other")
    assert box.get(again).state == "dropped"


# ---------------------------------------------------------------- cap

def test_cap_shows_one_and_counts_the_rest(tmp_path):
    box = make(tmp_path, policy={"cap": 1})
    first = add(box, summary="one")
    add(box, summary="two")
    add(box, summary="three")
    rows = box.open_items()
    assert [r.id for r in rows] == [first]
    assert rows[0].more == 2
    assert len(box.open_items(include_hidden=True)) == 3


def test_the_next_moves_up_when_the_visible_one_closes(tmp_path):
    box = make(tmp_path, policy={"cap": 1})
    first = add(box, summary="one")
    second = add(box, summary="two")
    box.close(first)
    assert visible(box) == [second]


def test_cap_is_per_source(tmp_path):
    box = make(tmp_path, policy={"cap": 1})
    a = add(box, source="host/a")
    add(box, source="host/a", summary="a again")
    b = add(box, source="host/b")
    assert sorted(visible(box)) == sorted([a, b])


def test_a_source_entry_can_lift_the_cap(tmp_path):
    box = make(tmp_path, policy={"cap": 1, "admit": [{"source": "claude", "cap": 0}, "host/*"]})
    mine = [add(box, source="claude", summary=f"mine {n}") for n in range(3)]
    add(box, source="host/x")
    add(box, source="host/x", summary="x again")
    assert len([i for i in visible(box) if i in mine]) == 3
    assert len(visible(box)) == 4


def test_exempt_items_neither_hide_nor_use_the_cap(tmp_path):
    box = make(tmp_path, policy={"cap": 1})
    urgent = add(box, summary="down", urgency="now")
    normal = add(box, summary="normal")
    assert sorted(visible(box)) == sorted([urgent, normal])


# ---------------------------------------------------------------- reading what was held back

def test_hidden_lists_carriers_capped_and_logged(tmp_path):
    box = make(tmp_path, policy={"admit": ["host/*"], "cap": 1})
    add(box, source="host/a")
    capped = add(box, source="host/a", summary="capped")
    carrier = add(box, source="chain/notify", action={"argv": ["true"], "label": "go"})
    logged = add(box, source="other/thing")
    held = {i.id: why for i, why in box.held_back(days=7)}
    assert held == {capped: "cap", carrier: "carrier", logged: "logged"}


def test_render_says_how_much_is_held_back(tmp_path):
    box = make(tmp_path, policy={"cap": 1})
    add(box, summary="one")
    add(box, summary="two")
    text = box.render()
    assert "1 open" in text
    assert "1 held back" in text


def test_check_still_reaches_hidden_items(tmp_path):
    box = make(tmp_path, policy={"admit": ["claude"]})
    marker = tmp_path / "done.flag"
    marker.write_text("x", encoding="utf-8")
    item_id = add(box, source="chain/notify", action={"argv": ["true"], "label": "go"},
                  closes_when={"path_exists": str(marker)})
    box.check()
    assert box.get(item_id).state == "done"


def test_cli_list_hidden_prints_what_is_held_back(tmp_path, capsys):
    (tmp_path / "bridge-config.yaml").write_text("inbox:\n  admit: [claude]\n", encoding="utf-8")
    box = inbox.Inbox(tmp_path / "work" / "inbox", actor="laptop")
    box.add(source="host/nightly", kind="result", summary="Nightly green")
    assert inbox.main(["--root", str(tmp_path), "list", "--hidden"]) == 0
    out = capsys.readouterr().out
    assert "logged" in out and "Nightly green" in out


def test_cli_add_warns_when_an_item_is_only_logged(tmp_path, capsys):
    (tmp_path / "bridge-config.yaml").write_text("inbox:\n  admit: [claude]\n", encoding="utf-8")
    assert inbox.main(["--root", str(tmp_path), "add", "--from", "made-up-source", "--kind", "question",
                       "--summary", "Ask the landlord about the key"]) == 0
    assert "not admitted" in capsys.readouterr().err
