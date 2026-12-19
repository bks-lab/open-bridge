#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The Bridge's language settings, resolved in one place.

bridge-config.yaml:

    language:
      conversation: en      # en | de | fr | ... | auto
      artifacts: en         # en | de | ... | auto

`auto` means the Bridge has no language of its own and follows the conversation: each
reply in the language of the user's latest message (rules/session-start.md § Rules,
rules/language-policy.md § Axis B values). A program cannot follow a conversation, so
wherever one needs a single code (the cockpit's own words, a lint, a model prompt) it
asks fixed_code(): the program's own key first (cockpit.language), then
language.conversation, then language.artifacts, each skipped while empty or `auto`,
else English.

A plain string (`language: de`) counts as the conversation language, as every reader
accepted it before this module existed.
"""
from __future__ import annotations

from typing import Any

AUTO = "auto"
DEFAULT = "en"
NAMES = {"de": "German", "en": "English", "fr": "French", "es": "Spanish", "it": "Italian",
         "nl": "Dutch", "pt": "Portuguese", "pl": "Polish", "zh": "Chinese"}


def _code(value: Any) -> str | None:
    """A configured value as a lower-case code; None when it is not a non-empty string."""
    if not isinstance(value, str):
        return None
    code = value.strip().lower()
    return code or None


def block(cfg: Any) -> dict:
    """The `language` block of a config as {conversation, artifacts}: codes lower-cased, None when unset."""
    lang = cfg.get("language") if isinstance(cfg, dict) else None
    if isinstance(lang, dict):
        return {"conversation": _code(lang.get("conversation")), "artifacts": _code(lang.get("artifacts"))}
    return {"conversation": _code(lang), "artifacts": None}


def is_auto(value: Any) -> bool:
    """Whether a configured value is `auto` (case and blanks ignored)."""
    return _code(value) == AUTO


def conversation(cfg: Any) -> str | None:
    """language.conversation as configured, `auto` included; None when unset."""
    return block(cfg)["conversation"]


def fixed_code(cfg: Any, *own: Any, default: str = DEFAULT) -> str:
    """The one code a program uses: the first of `own` (a program's own key, such as cockpit.language),
    language.conversation, language.artifacts that is set and not `auto`; else `default`.
    The code comes back as written, lower-cased: `de-DE` stays `de-DE`, the caller's table decides."""
    b = block(cfg)
    for value in (*own, b["conversation"], b["artifacts"]):
        code = _code(value)
        if code and code != AUTO:
            return code
    return default


def name_of(code: Any, default: str = "English") -> str:
    """A language name for a prompt: German for de or de-DE, the code itself when unknown, `default` when
    empty or `auto` (a prompt cannot follow a conversation; the caller resolves `auto` with fixed_code first)."""
    c = _code(code)
    if not c or c == AUTO:
        return default
    return NAMES.get(c) or NAMES.get(c.split("-")[0]) or c
