# SPDX-License-Identifier: MIT
"""The parts of a task that several agents build: the `parts:` list in the frontmatter of its STATUS.md.

One line per part, written by `task.py part`, read by `task.py parts`. The list holds what no live source knows: what
each part delivers, what it needs first, and who looked at it besides its author. Whether a pull request is merged is
GitHub's to say (`live_notes`). Format: work/templates/_schema.status.yaml `parts`; the way of working: skill `delegate`.
"""
from __future__ import annotations

import json
import re

#: open: nobody works on it; building; checking: somebody other than its author looks at it; decision: it waits for the
#: person; done: checked, and landed where it had to land; dropped: not wanted any more
STATES = ("open", "building", "checking", "decision", "done", "dropped")
FIELDS = ("id", "what", "state", "needs", "repo", "branch", "pr", "result", "checked")
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
PR_RE = re.compile(r"[\w.-]+/[\w.-]+#\d+")
REPO_RE = re.compile(r"[\w.-]+/[\w.-]+")
WORKING = ("building", "checking")


def ground(part: dict) -> bool:
    """Whether another part may build on this one: done, or checked and only waiting for the person's yes"""
    return part.get("state") == "done" or (part.get("state") == "decision" and bool(part.get("checked")))


def _circle(parts: dict) -> bool:
    left = {i: {n for n in p.get("needs") or [] if n in parts} for i, p in parts.items()}
    while True:
        free = {i for i, needs in left.items() if not needs}
        if not free:
            return bool(left)
        left = {i: needs - free for i, needs in left.items() if i not in free}


def problems(parts) -> list[str]:
    """What is wrong with the list, one sentence each; empty when it holds"""
    if not isinstance(parts, list) or not all(isinstance(p, dict) for p in parts):
        return ["parts: not a list of parts"]
    out, by_id, branches = [], {}, {}
    for p in parts:
        i = str(p.get("id") or "")
        if not ID_RE.fullmatch(i):
            out.append(f"id {i!r}: small letters, digits and hyphens, at most 40")
        elif i in by_id:
            out.append(f"{i}: there twice")
        by_id[i] = p
        if unknown := [k for k in p if k not in FIELDS]:
            out.append(f"{i}: unknown field {', '.join(map(str, unknown))}")
        what = p.get("what")
        if not isinstance(what, str) or not what.strip() or len(what) > 140 or "\n" in what:
            out.append(f"{i}: say what it delivers in one line of at most 140 characters (--what)")
        if p.get("state") not in STATES:
            out.append(f"{i}: state {p.get('state')!r} is none of {', '.join(STATES)}")
        if not isinstance(p.get("needs", []), list):
            out.append(f"{i}: needs is a list of ids")
        if p.get("pr") and not PR_RE.fullmatch(str(p["pr"])):
            out.append(f"{i}: pr {p['pr']!r} is not owner/repo#number")
        if p.get("repo") and not REPO_RE.fullmatch(str(p["repo"])):
            out.append(f"{i}: repo {p['repo']!r} is not owner/repo")
    if out:
        return out
    for i, p in by_id.items():
        needs = p.get("needs") or []
        out += [f"{i}: needs {n}, which is no part of this task" for n in needs if n not in by_id]
        state = p["state"]
        if state in WORKING and (wait := [n for n in needs if n in by_id and not ground(by_id[n])]):
            out.append(f"{i}: needs {', '.join(wait)} first, checked")
        if state == "done" and not p.get("checked"):
            out.append(f"{i}: done takes a check by somebody other than its author (--checked: what they ran or read)")
        if state == "done" and not (p.get("pr") or p.get("result")):
            out.append(f"{i}: done takes something to show (--pr or --result)")
        if state in WORKING and p.get("branch"):
            where = (p.get("repo"), p["branch"])
            if where in branches:
                out.append(f"{i}: {branches[where]} works on the branch {p['branch']} already")
            branches[where] = i
    if _circle(by_id):
        out.append("needs: the parts wait for each other in a circle")
    return out


def overview(parts: list[dict]) -> dict:
    """{done, total, can_start, waits_for_you}: total leaves dropped parts out"""
    by_id = {p["id"]: p for p in parts}
    return {"done": sum(p["state"] == "done" for p in parts), "total": sum(p["state"] != "dropped" for p in parts),
            "can_start": [p["id"] for p in parts if p["state"] == "open" and all(ground(by_id[n]) for n in p.get("needs") or [])],
            "waits_for_you": [p["id"] for p in parts if p["state"] == "decision"]}


def live_notes(parts: list[dict], states: dict) -> list[str]:
    """Where GitHub (`states`: {"owner/repo#n": {state, merged}}) says something else than the list"""
    out = []
    for p in parts:
        if not p.get("pr"):
            continue
        got = states.get(p["pr"]) or {}
        state, word = str(got.get("state") or "unknown").upper(), p["state"]
        if got.get("merged") or state == "MERGED":
            if word != "done":
                out.append(f"{p['id']}: {p['pr']} is merged, the list says {word}")
        elif state == "CLOSED":
            if word != "dropped":
                out.append(f"{p['id']}: {p['pr']} is closed without a merge, the list says {word}")
        elif state == "OPEN":
            if word == "done":
                out.append(f"{p['id']}: {p['pr']} is still open, the list says done")
        else:
            out.append(f"{p['id']}: {p['pr']} state unknown, GitHub did not answer")
    return out


def block(parts: list[dict], nl: str = "\n") -> str:
    """The list as the frontmatter block it is written as, one line per part; nothing for an empty list"""
    if not parts:
        return ""
    def value(key, v):
        if key in ("id", "state"):
            return v
        return json.dumps(v, ensure_ascii=False)
    lines = ["  - {" + ", ".join(f"{k}: {value(k, p[k])}" for k in FIELDS if p.get(k)) + "}" for p in parts]
    return nl.join(["parts:", *lines]) + nl


def render(parts: list[dict], notes: list[str] = ()) -> str:
    """The list for the terminal"""
    o = overview(parts)
    out = [f"{o['done']} of {o['total']} done"]
    width = max(len(p["id"]) for p in parts)
    for p in parts:
        tail = " · ".join(x for x in (p.get("pr") or p.get("branch") or p.get("result"),
                                      f"needs {', '.join(p['needs'])}" if p.get("needs") else None) if x)
        out.append(f"  {p['state']:<9} {p['id']:<{width}}  {p['what']}{f'  ({tail})' if tail else ''}")
    if o["can_start"]:
        out.append(f"can start: {', '.join(o['can_start'])}")
    if o["waits_for_you"]:
        out.append(f"waits for you: {', '.join(o['waits_for_you'])}")
    return "\n".join([*out, *(f"live: {n}" for n in notes)])
