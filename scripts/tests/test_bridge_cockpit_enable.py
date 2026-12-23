# SPDX-License-Identifier: MIT
"""Contract for `bridge-cockpit.py enable` and `disable` (scripts/lib/bridge_cockpit/enable.py).

The command sets cockpit.enabled in bridge-config.yaml and nothing else. The file belongs to a person: every comment,
quote, order, line ending and blank stays, a shape that cannot be edited without a doubt is refused, and what was
written loads through the cockpit's own reader as enabled. k2a Desktop calls `enable --json`, so exit code and the
one JSON line are a contract.

Run: pytest -q scripts/tests/test_bridge_cockpit_enable.py
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
from lib.bridge_cockpit import enable as en  # noqa: E402
from lib.bridge_cockpit.config import load_web_config  # noqa: E402

CLI = ROOT / "scripts" / "bridge-cockpit.py"


def bridge(tmp_path: Path, text: str | bytes | None) -> Path:
    root = tmp_path / "bridge"
    root.mkdir()
    if text is not None:
        (root / en.CONFIG).write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return root


def run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CLI), "--root", str(root), *args], capture_output=True, text=True, timeout=60)


def refused(done: subprocess.CompletedProcess, *words: str) -> None:
    """A refusal: non-zero, nothing on stdout, one line on stderr that names the file and the reason"""
    assert done.returncode == 2, done
    assert done.stdout == ""
    lines = done.stderr.splitlines()
    assert len(lines) == 1 and lines[0].startswith("bridge-cockpit: "), done.stderr
    assert "Traceback" not in done.stderr
    for word in (en.CONFIG, *words):
        assert word in lines[0], lines[0]


# ---------------------------------------------------------------- the text: one splice, everything else stays

# (before, after enable): the shapes a person's file has
SHAPES = {
    "block, false": ("a: 1\ncockpit:\n  enabled: false\nb: 2\n", "a: 1\ncockpit:\n  enabled: true\nb: 2\n"),
    "block with comments, quotes and order": (
        "# my Bridge\nname: 'x'   # quoted\n\ncockpit:   # the page\n  # the port\n  port: 8801\n"
        "  enabled: false   # off for now\n  language: \"de\"\n\n# the end\n",
        "# my Bridge\nname: 'x'   # quoted\n\ncockpit:   # the page\n  # the port\n  port: 8801\n"
        "  enabled: true   # off for now\n  language: \"de\"\n\n# the end\n"),
    "one line": ("cockpit: {enabled: false}\n", "cockpit: {enabled: true}\n"),
    "one line with more": ("cockpit: { port: 8801, enabled: false } # c\nz: [1,  2]\n",
                           "cockpit: { port: 8801, enabled: true } # c\nz: [1,  2]\n"),
    "one line, key missing": ("cockpit: {port: 8801}\n", "cockpit: {enabled: true, port: 8801}\n"),
    "one line, spaced, key missing": ("cockpit: { port: 8801 }\n", "cockpit: {enabled: true, port: 8801 }\n"),
    "one line, empty": ("cockpit: {}\n", "cockpit: {enabled: true, work_tab: false}\n"),
    "one line, key without a value": ("cockpit: {enabled: }\n", "cockpit: {enabled: true }\n"),
    "one line, key alone": ("cockpit: {enabled}\n", "cockpit: {enabled: true}\n"),
    "flow over lines": ("cockpit: {\n  port: 8801\n}\n", "cockpit: {enabled: true,\n  port: 8801\n}\n"),
    "block, key missing": ("cockpit:\n  # the port\n  port: 8801\nb: 2\n",
                           "cockpit:\n  enabled: true\n  # the port\n  port: 8801\nb: 2\n"),
    "block, four spaces": ("cockpit:\n    port: 8801\n", "cockpit:\n    enabled: true\n    port: 8801\n"),
    "block, key without a value": ("cockpit:\n  enabled:   # later\n  port: 8801\n",
                                   "cockpit:\n  enabled: true   # later\n  port: 8801\n"),
    "block without a body": ("cockpit:\nb: 2\n", "cockpit:\n  enabled: true\n  work_tab: false\nb: 2\n"),
    "block with only comments": ("cockpit:   # the page\n  # enabled: false\nb: 2\n",
                                 "cockpit:   # the page\n  enabled: true\n  work_tab: false\n  # enabled: false\nb: 2\n"),
    "block without a body at the end": ("b: 2\ncockpit:", "b: 2\ncockpit:\n  enabled: true\n  work_tab: false\n"),
    "block, null": ("cockpit: ~  # none\nb: 2\n", "cockpit: {enabled: true, work_tab: false}  # none\nb: 2\n"),
    "a text in place of the switch": ("cockpit:\n  enabled: \"false\"\n", "cockpit:\n  enabled: true\n"),
    "a quoted key": ("\"cockpit\":\n  'enabled': no\n", "\"cockpit\":\n  'enabled': true\n"),
    "no block": ("a: 1\n", "a: 1\n\ncockpit:\n  enabled: true\n  work_tab: false\n"),
    "no block, no last line break": ("a: 1", "a: 1\n\ncockpit:\n  enabled: true\n  work_tab: false\n"),
    "no block, a blank line at the end": ("a: 1\n\n", "a: 1\n\ncockpit:\n  enabled: true\n  work_tab: false\n"),
    "no block, comments at the end": ("a: 1\n# cockpit:\n#   enabled: false\n",
                                      "a: 1\n# cockpit:\n#   enabled: false\n\ncockpit:\n  enabled: true\n  work_tab: false\n"),
    "no block in a flow file": ("{a: 1}\n", "{cockpit: {enabled: true, work_tab: false}, a: 1}\n"),
    "a nested key of the same name": ("x:\n  cockpit:\n    enabled: false\n",
                                      "x:\n  cockpit:\n    enabled: false\n\ncockpit:\n  enabled: true\n  work_tab: false\n"),
    "a document start": ("---\na: 1\n", "---\na: 1\n\ncockpit:\n  enabled: true\n  work_tab: false\n"),
    "only comments": ("# nothing yet\n", "# nothing yet\n\ncockpit:\n  enabled: true\n  work_tab: false\n"),
    "an empty file": ("", "cockpit:\n  enabled: true\n  work_tab: false\n"),
    "umlauts before the key": ("n: \"Grüße 😀 ß\"\ncockpit: {enabled: false}\n", "n: \"Grüße 😀 ß\"\ncockpit: {enabled: true}\n"),
    "a merge key": ("d: &d {port: 8801}\ncockpit:\n  <<: *d\n", "d: &d {port: 8801}\ncockpit:\n  enabled: true\n  <<: *d\n"),
}


@pytest.mark.parametrize("name", SHAPES)
def test_enable_changes_the_switch_and_no_other_byte(name):
    before, after = SHAPES[name]
    assert en.switched(before, True) == after


@pytest.mark.parametrize("name", SHAPES)
def test_line_endings_stay(name):
    before, after = (x.replace("\n", "\r\n") for x in SHAPES[name])
    if "\n" not in before:      # nothing in the file says which ending it uses
        after = after.replace("\r\n", "\n")
    assert en.switched(before, True) == after


@pytest.mark.parametrize("name", SHAPES)
def test_a_second_enable_changes_nothing_and_disable_only_the_word(name):
    on = en.switched(SHAPES[name][0], True)
    assert en.switched(on, True) == on
    off = en.switched(on, False)
    assert yaml.safe_load(off)["cockpit"]["enabled"] is False
    assert len(off) == len(on) + 1 and off.replace("false", "true") == on.replace("false", "true")
    assert en.switched(off, False) == off
    assert en.switched(off, True) == on


@pytest.mark.parametrize("text", ["a: 1\n", "cockpit:\n  port: 8801\n", "", "cockpit:\n"])
def test_disable_leaves_a_cockpit_that_is_off_alone(text):
    assert en.switched(text, False) == text


@pytest.mark.parametrize("text", ["cockpit:\n  enabled: true\n", "cockpit: {enabled: yes}\n", "cockpit:\n  enabled: on # c\n"])
def test_enable_leaves_what_the_reader_calls_on_as_written(text):
    assert en.switched(text, True) == text


def test_only_a_first_cockpit_starts_without_the_work_tab():
    # a block with any key of its own is a cockpit somebody set up: it keeps the work tab until its owner says so
    assert yaml.safe_load(en.switched("a: 1\n", True))["cockpit"] == {"enabled": True, "work_tab": False}
    for text in ("cockpit:\n  enabled: false\n", "cockpit:\n  port: 8801\n"):
        assert "work_tab" not in en.switched(text, True)
    once = en.switched("a: 1\n", True)
    assert en.switched(en.switched(once, False), True) == once


def test_the_template_of_a_bridge_takes_the_block():
    text = (ROOT / "bridge-config.yaml.template").read_text(encoding="utf-8")
    assert en.switched(text, True) == text + "\ncockpit:\n  enabled: true\n  work_tab: false\n"


REFUSED = {
    "a list as the file": ("- a\n- b\n", "mapping"),
    "a text as the file": ("just words\n", "mapping"),
    "the block is a list": ("cockpit: [enabled]\n", "cockpit"),
    "the block is a word": ("cockpit: on\n", "cockpit"),
    "the switch is a mapping": ("cockpit:\n  enabled: {a: 1}\n", "enabled"),
    "the switch is a block text": ("cockpit:\n  enabled: |\n    false\n", "enabled"),
    "the block stands twice": ("cockpit:\n  enabled: false\ncockpit:\n  port: 8801\n", "twice"),
    "the switch stands twice": ("cockpit:\n  enabled: false\n  enabled: no\n", "twice"),
    "the block is an alias": ("x: &x {enabled: false}\ncockpit: *x\n", "alias"),
    "the switch is an alias": ("x: &x false\ncockpit:\n  enabled: *x\n", "alias"),
    "another key shares the block": ("cockpit: &x {enabled: false}\nother: *x\n", "anchor"),
    "another key shares the switch": ("cockpit:\n  enabled: &x false\nother: *x\n", "anchor"),
    "the switch has a tag": ("cockpit:\n  enabled: !!bool false\n", "tag"),
    "the block comes from a merge": ("b: &b\n  cockpit: {port: 8801}\n<<: *b\n", "more than"),
    "a closed document": ("a: 1\n...\n", "after"),
}


@pytest.mark.parametrize("name", REFUSED)
def test_a_shape_it_cannot_edit_safely_is_refused(name):
    text, word = REFUSED[name]
    yaml.safe_load(text)        # valid as it stands: the shape is the reason
    with pytest.raises(en.EnableError) as error:
        en.switched(text, True)
    assert word in str(error.value) and "\n" not in str(error.value)


@pytest.mark.parametrize("text", ["a: [1\n", "a: b: c\n", "a:\n\t- b\n", "a: !secret x\n", "a: *nowhere\n", "a: 1\n---\nb: 2\n",
                                  "a: \x07\n", "when: 2026-13-45\n"])
def test_what_is_no_valid_yaml_is_refused_without_quoting_it(text):
    with pytest.raises(en.EnableError) as error:
        en.switched("token: hunter2\n" + text, True)
    assert "not valid YAML" in str(error.value) and "\n" not in str(error.value) and "hunter2" not in str(error.value)


def test_a_config_the_cockpit_would_refuse_is_not_switched_on_but_off():
    text = "cockpit:\n  port: 80\n  enabled: {on}\n"
    for word in ("false", "true"):
        with pytest.raises(en.EnableError, match="cockpit.port"):
            en.switched(text.format(on=word), True)
    assert en.switched(text.format(on="true"), False) == text.format(on="false")


# ---------------------------------------------------------------- the command

@pytest.mark.parametrize("text", ["cockpit:\n  enabled: false\n", "cockpit: {enabled: false}\n", "a: 1\n"])
def test_enable_json_is_the_contract_and_the_reader_agrees(tmp_path, text):
    root = bridge(tmp_path, text)
    assert load_web_config(root).enabled is False
    done = run(root, "enable", "--json")
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == '{"ok": true, "enabled": true, "changed": true, "file": "bridge-config.yaml"}\n'
    cfg = load_web_config(root)
    assert cfg.enabled is True and cfg.config_warnings == ()
    written = (root / en.CONFIG).read_bytes()
    again = run(root, "enable", "--json")
    assert again.returncode == 0
    assert json.loads(again.stdout) == {"ok": True, "enabled": True, "changed": False, "file": "bridge-config.yaml"}
    assert (root / en.CONFIG).read_bytes() == written


def test_disable_json(tmp_path):
    root = bridge(tmp_path, "cockpit:\n  enabled: true   # on\n")
    done = run(root, "disable", "--json")
    assert done.returncode == 0
    assert json.loads(done.stdout) == {"ok": True, "enabled": False, "changed": True, "file": "bridge-config.yaml"}
    assert (root / en.CONFIG).read_bytes() == b"cockpit:\n  enabled: false   # on\n"
    assert json.loads(run(root, "disable", "--json").stdout)["changed"] is False


def test_it_starts_nothing_and_leaves_no_other_file(tmp_path):
    root = bridge(tmp_path, "a: 1\n")
    done = run(root, "enable")
    assert done.returncode == 0 and "bridge-cockpit.py open" in done.stdout and len(done.stdout.splitlines()) == 1
    assert sorted(p.name for p in root.iterdir()) == [en.CONFIG]
    assert run(root, "status", "--json").returncode == 1


def test_the_off_message_of_start_names_the_command(tmp_path):
    root = bridge(tmp_path, "a: 1\n")
    done = run(root, "start")
    assert done.returncode == 2 and "bridge-cockpit.py enable" in done.stderr


def test_a_missing_file_is_refused(tmp_path):
    root = bridge(tmp_path, None)
    refused(run(root, "enable", "--json"), "missing")
    assert list(root.iterdir()) == []


@pytest.mark.parametrize("raw,word", [(b"a: [1\n", "not valid YAML"), (b"a: \xff\xfe\n", "UTF-8"), (b"cockpit: 3\n", "cockpit")])
def test_a_refusal_leaves_the_file_as_it_was(tmp_path, raw, word):
    root = bridge(tmp_path, raw)
    refused(run(root, "enable", "--json"), word)
    assert (root / en.CONFIG).read_bytes() == raw
    assert sorted(p.name for p in root.iterdir()) == [en.CONFIG]


@pytest.mark.skipif(os.name == "nt", reason="file modes")
@pytest.mark.parametrize("mode", [0o600, 0o640, 0o644])
def test_the_file_keeps_its_mode(tmp_path, mode):
    root = bridge(tmp_path, "a: 1\n")
    (root / en.CONFIG).chmod(mode)
    assert en.switch(root, True) is True
    assert stat.S_IMODE((root / en.CONFIG).stat().st_mode) == mode


@pytest.mark.skipif(os.name == "nt" or os.geteuid() == 0, reason="file modes")
def test_a_read_only_file_is_refused(tmp_path):
    root = bridge(tmp_path, "a: 1\n")
    (root / en.CONFIG).chmod(0o444)
    refused(run(root, "enable", "--json"), "read-only")
    assert (root / en.CONFIG).read_text() == "a: 1\n"


@pytest.mark.skipif(os.name == "nt", reason="symlinks")
def test_a_link_out_of_the_bridge_is_refused_and_one_inside_followed(tmp_path):
    root = bridge(tmp_path, None)
    outside = tmp_path / "bridge-other.yaml"       # beside the root, sharing its name's start
    outside.write_text("a: 1\n")
    (root / en.CONFIG).symlink_to(outside)
    refused(run(root, "enable", "--json"), "outside")
    assert outside.read_text() == "a: 1\n"
    (root / en.CONFIG).unlink()
    (root / "conf").mkdir()
    (root / "conf" / "mine.yaml").write_text("a: 1\n")
    (root / en.CONFIG).symlink_to("conf/mine.yaml")
    assert en.switch(root, True) is True
    assert (root / en.CONFIG).is_symlink()
    assert (root / "conf" / "mine.yaml").read_text() == "a: 1\n\ncockpit:\n  enabled: true\n  work_tab: false\n"


def test_a_folder_in_its_place_is_refused(tmp_path):
    root = bridge(tmp_path, None)
    (root / en.CONFIG).mkdir()
    refused(run(root, "enable", "--json"), "no file")


def test_a_write_that_fails_leaves_the_file_and_no_rest(tmp_path, monkeypatch):
    root = bridge(tmp_path, "a: 1\n")

    def no(*_args, **_kw):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(en.os, "replace", no)
    with pytest.raises(en.EnableError, match="No space left"):
        en.switch(root, True)
    assert (root / en.CONFIG).read_text() == "a: 1\n"
    assert sorted(p.name for p in root.iterdir()) == [en.CONFIG]


def test_a_change_made_meanwhile_is_not_overwritten(tmp_path, monkeypatch):
    root = bridge(tmp_path, "a: 1\n")
    switched = en.switched

    def slow(text, on):
        out = switched(text, on)
        (root / en.CONFIG).write_text("a: 2\n")      # an editor saves while the edit is worked out
        return out
    monkeypatch.setattr(en, "switched", slow)
    with pytest.raises(en.EnableError, match="again"):
        en.switch(root, True)
    assert (root / en.CONFIG).read_text() == "a: 2\n"
