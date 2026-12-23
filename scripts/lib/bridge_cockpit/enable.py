# SPDX-License-Identifier: MIT
"""`bridge-cockpit.py enable` and `disable`: set cockpit.enabled in bridge-config.yaml, and nothing else. The one
exception: a Bridge that never had a `cockpit:` block (none, or an empty one) also gets `work_tab: false`, so a first
cockpit opens on the Briefing and the Log. A block that holds any key keeps the work tab until its owner says so.

The file belongs to a person, so it is never parsed and dumped again: the YAML parser says where the switch stands
(or where it belongs), and one word or one line is put there. Every comment, quote, blank and line ending stays.
The new text counts only when it reads as the old data with that one value changed, and when it switches the cockpit
on, only when the cockpit's own reader (config.py) takes it. Anything else is an EnableError and writes nothing.
"""
from __future__ import annotations

import os
import re
import stat
import tempfile
from pathlib import Path

import yaml

from .config import WebConfigError, load_web_config

CONFIG = "bridge-config.yaml"
BLOCK, SWITCH = "cockpit", "enabled"
FRESH = {"work_tab": False}      # what a first `cockpit:` block says beside the switch
BREAK_RE = re.compile(r"\r\n|[\r\n]")


class EnableError(Exception):
    """Why the switch was not set, in one line"""


def switched(text: str, on: bool) -> str:
    """`text` of a bridge-config.yaml with cockpit.enabled at `on`; the text itself when the cockpit reads it so"""
    old = _load(text, "it is not valid YAML")
    if old is not None and not isinstance(old, dict):
        raise EnableError("its top level is no mapping")
    old = old or {}
    block = old.get(BLOCK)
    if ((block.get(SWITCH) if isinstance(block, dict) else None) is True) == on:
        new = text
    else:
        fresh = FRESH if on and not block else {}
        new = _edited(text, "true" if on else "false", [f"{k}: {str(v).lower()}" for k, v in fresh.items()])
        want = {**old, BLOCK: {**(block or {}), SWITCH: on, **fresh}}
        if _load(new, "it would not be valid YAML after the edit") != want:
            raise EnableError(f"the edit would change more than {BLOCK}.{SWITCH}, set it by hand")
    if on:
        try:        # the reader's errors only: a missing file it names (a broker, a source) is a warning there
            load_web_config(Path("."), data=_load(new, "it is not valid YAML"))
        except WebConfigError as error:
            raise EnableError(" ".join(str(error).split())) from None
    return new


def switch(root: Path, on: bool) -> bool:
    """Set the switch in the file of the Bridge at `root`: True when it was written, False when it stood so already.
    A link is followed inside the Bridge only; the new file takes the old one's place in one step and keeps its mode."""
    path = Path(root) / CONFIG
    home, real = Path(os.path.realpath(root)), Path(os.path.realpath(path))
    if home not in real.parents:
        raise EnableError("it is a link to a file outside this Bridge")
    if not os.path.lexists(path):
        raise EnableError("it is missing, /bridge-onboard writes it")
    if not real.is_file():
        raise EnableError("there is no file at that place")
    try:
        raw = real.read_bytes()
        new = switched(raw.decode("utf-8"), on).encode("utf-8")
        if new == raw:
            return False
        if not os.access(real, os.W_OK):
            raise EnableError("it is read-only")
        _replace(real, raw, new)
    except UnicodeDecodeError:
        raise EnableError("it is not UTF-8 text") from None
    except OSError as error:
        raise EnableError(error.strerror or type(error).__name__) from None
    return True


def _replace(path: Path, old: bytes, new: bytes) -> None:
    """`new` in place of `path`, unless it no longer holds `old` (an editor saved it meanwhile)"""
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(new)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, stat.S_IMODE(path.stat().st_mode))
        if path.read_bytes() != old:
            raise EnableError("it changed just now, run the command again")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------- where the switch stands

def _load(text: str, what: str):
    """The data of `text`, or an EnableError of one line that names the place and never quotes the file"""
    try:
        return yaml.safe_load(text)
    except yaml.MarkedYAMLError as error:
        mark = error.problem_mark or error.context_mark
        where = f" (line {mark.line + 1}: {error.problem or error.context})" if mark else ""
        raise EnableError(" ".join(f"{what}{where}".split())) from None
    except (yaml.YAMLError, ValueError, RecursionError):      # a control character, a date that is none
        raise EnableError(what) from None


def _edited(text: str, word: str, more: list) -> str:
    """`text` with the one splice that sets the switch to `word`, `more` lines after it in a block that is new or
    empty; the caller checks what came out"""
    top = yaml.compose(text, Loader=yaml.SafeLoader)
    if top is None or _empty(top):
        return _append(text, [f"{SWITCH}: {word}", *more], 0)
    if not isinstance(top, yaml.MappingNode):
        raise EnableError("its top level is no mapping")
    key, block = _child(text, top, BLOCK, BLOCK)
    lines = [f"{SWITCH}: {word}", *more]
    line = ", ".join(lines)
    if key is None:
        return _into_flow(text, top, f"{BLOCK}: {{{line}}}") if top.flow_style else _append(text, lines, _column(top))
    if isinstance(block, yaml.ScalarNode) and block.tag == "tag:yaml.org,2002:null":
        if not _empty(block):
            return _splice(text, block.start_mark.index, block.end_mark.index, f"{{{line}}}")
        if top.flow_style:
            return _fill(text, key, block, f"{{{line}}}")
        return _line_below(text, key, key.start_mark.column + 2, *lines)
    if not isinstance(block, yaml.MappingNode):
        raise EnableError(f"{BLOCK} is no mapping, set {BLOCK}.{SWITCH} by hand")
    name, value = _child(text, block, SWITCH, f"{BLOCK}.{SWITCH}")
    if name is None:
        return _into_flow(text, block, line) if block.flow_style else _line_below(text, key, _column(block), line)
    if not isinstance(value, yaml.ScalarNode) or value.style in ("|", ">"):
        raise EnableError(f"{BLOCK}.{SWITCH} is no plain value, set it by hand")
    if _empty(value):
        return _fill(text, name, value, word)
    return _splice(text, value.start_mark.index, value.end_mark.index, word)


def _child(text: str, node: yaml.MappingNode, name: str, called: str):
    """(key, value) nodes of `name`, (None, None) without it. An alias's node stands where its anchor is, before the
    key; an anchor or a tag is part of the value's own place, and an edit there would reach or drop more"""
    found = [(k, v) for k, v in node.value if isinstance(k, yaml.ScalarNode) and k.value == name]
    if not found:
        return None, None
    if len(found) > 1:
        raise EnableError(f"{called} stands twice, keep one")
    key, value = found[0]
    if value.start_mark.index < key.end_mark.index:
        raise EnableError(f"{called} is an alias, set {BLOCK}.{SWITCH} by hand")
    if text[value.start_mark.index:value.start_mark.index + 1] in ("&", "!"):
        raise EnableError(f"{called} carries an anchor or a tag, set {BLOCK}.{SWITCH} by hand")
    return key, value


def _empty(node: yaml.Node) -> bool:
    """A key (or a document) with nothing after it"""
    return isinstance(node, yaml.ScalarNode) and node.start_mark.index == node.end_mark.index


def _column(node: yaml.MappingNode) -> int:
    return node.value[0][0].start_mark.column


def _ending(text: str, pos: int = 0) -> str:
    """The line ending in use at `pos`, else the file's first"""
    found = BREAK_RE.search(text, pos) or BREAK_RE.search(text)
    return found.group(0) if found else "\n"


def _splice(text: str, start: int, end: int, new: str) -> str:
    return text[:start] + new + text[end:]


def _fill(text: str, key: yaml.Node, value: yaml.Node, new: str) -> str:
    """`new` as the value of a key that has none; `{enabled}` has no colon either"""
    at = value.start_mark.index
    if ":" in text[key.end_mark.index:at]:
        return _splice(text, at, at, f" {new}")
    return _splice(text, key.end_mark.index, key.end_mark.index, f": {new}")


def _line_below(text: str, key: yaml.Node, column: int, *lines: str) -> str:
    """`lines` right below the line of `key`, so a comment above the block's first key stays with that key"""
    ending = _ending(text, key.end_mark.index)
    found = BREAK_RE.search(text, key.end_mark.index)
    new = "".join(f"{' ' * column}{line}{ending}" for line in lines)
    if found is None:
        return f"{text}{ending}{new}"
    return _splice(text, found.end(), found.end(), new)


def _into_flow(text: str, node: yaml.MappingNode, item: str) -> str:
    """`item` as the first entry of a `{...}`"""
    at = node.start_mark.index + 1
    if node.value:
        item += "," if text[at:at + 1].isspace() else ", "
    return _splice(text, at, at, item)


def _append(text: str, lines: list, column: int) -> str:
    """The block at the end of the file, a blank line before it"""
    ending = _ending(text)
    if not text.strip("\ufeff"):
        gap = ""
    elif not BREAK_RE.search(text[-1]):
        gap = ending * 2
    else:
        gap = "" if text.endswith(ending * 2) else ending
    pad = " " * column
    return f"{text}{gap}{pad}{BLOCK}:{ending}" + "".join(f"{pad}  {line}{ending}" for line in lines)
