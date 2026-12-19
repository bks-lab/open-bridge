# SPDX-License-Identifier: MIT
"""scripts/lib/bridge_language.py: the one chain every program walks for a language code.

`language.conversation: auto` lets the orchestrator follow the user's message. A program
cannot, so it resolves `auto` through its own key, the conversation, the artifacts, then
English, and never sees the word `auto` itself.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from lib import bridge_language as bl  # noqa: E402


def test_a_code_is_the_bridges_language():
    cfg = {"language": {"conversation": "de", "artifacts": "en"}}
    assert bl.conversation(cfg) == "de"
    assert bl.fixed_code(cfg) == "de"
    assert bl.fixed_code(cfg, "en") == "en"            # a program's own key comes first
    assert bl.fixed_code(cfg, None, "") == "de"        # an unset own key is skipped
    assert bl.is_auto("de") is False


def test_auto_is_skipped_and_the_chain_walks_on():
    assert bl.is_auto("auto") and bl.is_auto(" Auto ")
    assert bl.conversation({"language": {"conversation": "auto"}}) == "auto"   # the orchestrator reads the word
    assert bl.fixed_code({"language": {"conversation": "auto", "artifacts": "de"}}) == "de"
    assert bl.fixed_code({"language": {"conversation": "auto", "artifacts": "auto"}}) == "en"
    assert bl.fixed_code({"language": {"conversation": "auto"}}) == "en"
    assert bl.fixed_code({"language": {"conversation": "auto", "artifacts": "de"}}, "auto") == "de"   # own key auto too
    assert bl.fixed_code({"language": {"conversation": "auto", "artifacts": "de"}}, "en") == "en"


def test_a_plain_string_and_an_empty_config_keep_the_old_meaning():
    assert bl.fixed_code({"language": "de-DE"}) == "de-de"   # as written, lower-cased: the caller's table decides
    assert bl.block({"language": "de"}) == {"conversation": "de", "artifacts": None}
    assert bl.fixed_code({}) == "en" and bl.fixed_code(None) == "en" and bl.fixed_code({"language": None}) == "en"
    assert bl.fixed_code({"language": {"conversation": 7}}) == "en"   # not a string: unset
    assert bl.fixed_code({}, default="fr") == "fr"


def test_names_for_prompts():
    assert bl.name_of("de") == "German" and bl.name_of("de-DE") == "German" and bl.name_of("EN") == "English"
    assert bl.name_of("tlh") == "tlh"                    # unknown: the code itself, never a guess
    assert bl.name_of("") == "English" and bl.name_of(None) == "English"
    assert bl.name_of("auto") == "English"               # the caller resolves auto first; the word never reaches a prompt


def _inbox():
    name = "inbox_for_language_test"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "inbox.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod          # dataclasses resolve their annotations through sys.modules
    spec.loader.exec_module(mod)
    return mod


def test_the_inbox_title_lint_walks_the_same_chain(tmp_path):
    inbox = _inbox()
    cfg = tmp_path / "bridge-config.yaml"
    cfg.write_text("language:\n  conversation: auto\n  artifacts: de\n", encoding="utf-8")
    assert inbox._language(tmp_path) == "de"
    cfg.write_text("language:\n  conversation: auto\ncockpit:\n  language: en\n", encoding="utf-8")
    assert inbox._language(tmp_path) == "en"
    cfg.write_text("language:\n  conversation: auto\n", encoding="utf-8")
    assert inbox._language(tmp_path) == "en"
    assert inbox.title_lint("Check the backup of the server", inbox._language(tmp_path)) == []   # no German lint on en
