#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""docs/ship.html: its own node suite, and every file it links to on GitHub exists.

The page shows a snapshot (docs/assets/ship/data.js). An edit to a rule or a template does
not make this fail; a file that was moved or deleted does, because the page would link to
a 404. The fix is one command: python3 scripts/build-ship-data.py --write

Run: python3 -m pytest scripts/tests/test_ship_page.py -q
"""
from __future__ import annotations

import importlib.util
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]

_spec = importlib.util.spec_from_file_location("build_ship_data", REPO / "scripts" / "build-ship-data.py")
assert _spec and _spec.loader, "cannot load scripts/build-ship-data.py"
ship = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ship)


def test_every_file_the_page_links_to_exists():
    assert ship.main(["--check"]) == 0


def test_a_file_that_is_gone_fails_and_names_the_fix(monkeypatch, capsys):
    data = ship.load()
    data["rules"].append("no-such-rule")
    monkeypatch.setattr(ship, "load", lambda: data)
    assert ship.main(["--check"]) == 1
    said = capsys.readouterr().err
    assert "rules/no-such-rule.md" in said and ship.FIX in said


def test_references_come_from_fields_and_paths_not_from_comments():
    known = {"identity/personas/sam.yaml", "infra/channels/mail.yaml", "workflow/contexts/a.yaml"}
    text = "persona_ref: sam\n# persona_ref: sam\nnotify_via: [mail]\nsee: workflow/contexts/a.yaml  # infra/channels/mail.yaml\n"
    assert [(link["line"], link["to"]) for link in ship.links(text, "x", known)] == [
        (0, "identity/personas/sam.yaml"), (2, "infra/channels/mail.yaml"), (3, "workflow/contexts/a.yaml")]


def test_trigger_words_come_from_the_description():
    assert ship.triggers('Does a thing. Trigger: "/a", "do a".') == ["/a", "do a"]
    assert ship.triggers('Says "hello" and has no list.') == []


def test_node_suite():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    run = subprocess.run([node, "--test", str(REPO / "scripts/tests/ship_page.test.mjs")], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stdout[-3000:]
