# SPDX-License-Identifier: MIT
"""The triage's evaluation set: every case of scripts/tests/fixtures/triage/eval.yaml, end to end.

A case builds a small Bridge, answers the model with a fake that gives its answer only when the prompt carries the
evidence and the guidance the case needs (so a prompt that loses either fails here), runs `triage.py run` and, for
an apply case, `triage.py apply`, and checks what came out. No network: git, gh, HTTP and the model are fakes."""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts" / "tests"))
SPEC = importlib.util.spec_from_file_location("triage_eval_under_test", ROOT / "scripts" / "triage.py")
triage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(triage)
from test_task_review import Fake, HAIKU, SONNET, bare_claude  # noqa: E402,F401

CASES = yaml.safe_load((ROOT / "scripts" / "tests" / "fixtures" / "triage" / "eval.yaml").read_text(encoding="utf-8"))["cases"]
LOG_HEAD = "## Wed 30.09\n\n| Timestamp | Glyph | Context | What |\n|---|---|---|---|\n"


def build(root: Path, case: dict) -> Path | None:
    (root / "work" / "inbox").mkdir(parents=True)
    (root / "work" / "log.md").write_text(LOG_HEAD + "".join(f"{r}\n" for r in case.get("log") or []), encoding="utf-8")
    old = (dt.datetime.now() - dt.timedelta(hours=2)).timestamp()
    for t in case.get("tasks") or []:
        d = root / "work" / "tasks" / t["slug"]
        d.mkdir(parents=True)
        (d / "STATUS.md").write_text(
            f"---\nslug: {t['slug']}\nstatus: {t.get('status', 'doing')}\npriority: P2\ncreated: 2026-09-01\n"
            f"last_updated: 2026-09-20\n{t.get('extra', '')}---\n\n# {t.get('title') or t['slug']}\n", encoding="utf-8")
        os.utime(d / "STATUS.md", (old, old))
    for i in case.get("inbox") or []:
        d = root / "work" / "inbox" / i["id"]
        (d / "events").mkdir(parents=True)
        (d / "item.yaml").write_text(yaml.safe_dump({
            "schema_version": 1, "created": i.get("created", "2026-10-08T09:00"), "from": "tester", "kind": i["kind"],
            "summary": i["summary"], "gate": i.get("gate", "free"), "urgency": "later"}), encoding="utf-8")
    if case.get("config"):
        (root / "bridge-config.yaml").write_text(case["config"], encoding="utf-8")
    if case.get("check"):                           # the task check's last run (task.py review)
        (root / ".bridge").mkdir(exist_ok=True)
        (root / ".bridge" / "task-review.json").write_text(json.dumps(
            {"tasks": {}, "last": {"tasks": [{"kept": False, **c} for c in case["check"]]}}), encoding="utf-8")
    if case.get("profile"):
        (root / "workflow" / "briefings").mkdir(parents=True)
        (root / "workflow" / "briefings" / "p.yaml").write_text(case["profile"], encoding="utf-8")
    for name, data in (case.get("accounts") or {}).items():
        (root / "identity" / "accounts").mkdir(parents=True, exist_ok=True)
        (root / "identity" / "accounts" / f"{name}.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    if not case.get("view"):
        return None
    rows = [{"why": [], "task": None, "inbox_id": None, **r} for r in case["view"]]
    path = root / "view.json"
    path.write_text(json.dumps({"view": {"profile": "p" if case.get("profile") else None,
                                         "buckets": [{"id": "plan", "rows": rows}]}}), encoding="utf-8")
    return path


def model(case: dict, tier: str = "mechanical"):
    def answer(prompt: str) -> list:
        out = []
        for m in case.get("model") or []:
            if m.get("tier", "mechanical") != tier:
                continue
            if f"## {m['key']}\n" not in prompt:
                continue
            flat = " ".join(prompt.split())          # the guidance wraps its lines; a case names words, not breaks
            fits = all(w in flat for w in m.get("when") or [])
            got = m["answer"] if fits else m.get("otherwise")
            if got:
                out.append({"key": m["key"], "gist": m["key"], "why": "", **got})
        return out
    return answer


class Http:
    def __init__(self, answer):
        self.answer = answer

    def __call__(self, method, url, headers=None, body=None):
        return self.answer


def tree(root: Path) -> dict:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted((root / "work").rglob("*")) if p.is_file()}


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case(case, tmp_path):
    root = tmp_path / "bridge"
    view = build(root, case)
    fake = Fake(answers={HAIKU: model(case), SONNET: model(case, "directed")}, gh=case.get("github"))
    out = triage.triage(root, run=fake, now=dt.datetime.now(), view=view,
                        http=Http(case["jira"]) if case.get("jira") else None, secret=lambda ref: "tok")
    keys = [x["key"] for x in out["items"]]
    by = {x["key"]: x for x in out["items"]}
    prompt = " ".join("\n".join(p for _, p in fake.model_calls()).split())
    for text in case.get("prompt_has") or []:
        assert text in prompt, f"{case['id']}: the prompt lacks {text!r}"
    expect = dict(case.get("expect") or {})
    for key in expect.pop("absent", []):
        assert key not in keys, f"{case['id']}: {key} should not be an item"
    for key in expect.pop("once", []):
        assert keys.count(key) == 1, f"{case['id']}: {key} should stand once"
    for key, want in expect.items():
        got = by[key]
        if "verdict" in want:
            assert got["verdict"] == want["verdict"], f"{case['id']}: {key} {got['verdict']} ({got['reason']})"
        if "doer" in want:
            assert got["doer"] == want["doer"], f"{case['id']}: {key} doer {got['doer']}"
        if "doer_not" in want:
            assert got["doer"] != want["doer_not"], f"{case['id']}: {key} doer {got['doer']} ({got['why']})"
    step = case.get("apply")
    if not step:
        return
    if step.get("policy"):
        lines = "".join(f"      {k}: [{', '.join(v)}]\n" for k, v in step["policy"].items())
        (root / "bridge-config.yaml").write_text((case.get("config") or "") + "work:\n  review:\n    apply:\n" + lines,
                                                 encoding="utf-8")
    later = (dt.datetime.now() + dt.timedelta(minutes=1)).timestamp()
    for slug in step.get("touch") or []:
        os.utime(root / "work" / "tasks" / slug / "STATUS.md", (later, later))
    for slug in step.get("edit") or []:             # a person writes a note: the content changes
        path = root / "work" / "tasks" / slug / "STATUS.md"
        path.write_text(path.read_text(encoding="utf-8") + "\n- 2026-11-29: Kim: not yet\n", encoding="utf-8")
    calls = []

    def run(*a, **kw):
        calls.append(a)
        raise AssertionError("apply runs no command")

    before = tree(root)
    done = triage.apply(root, run=run)
    want = step["expect"]
    if "changed" in want:
        assert (tree(root) != before) is want["changed"]
    if "done" in want:
        assert sum(1 for s in done["steps"] if s["done"]) == want["done"]
    if "proposals" in want:
        assert len(done["proposals"]) == want["proposals"]
    if "tracker_commands" in want:
        assert len(calls) == want["tracker_commands"]
    for key in want.get("skipped") or []:
        assert any(s["key"] == key and s.get("skipped") for s in done["steps"]), f"{case['id']}: {key} not skipped"
