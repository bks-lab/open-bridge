# SPDX-License-Identifier: MIT
"""The parts of a task that several agents build: the `parts:` list in the frontmatter of its STATUS.md.

One line per part, written by `task.py part`, read by `task.py parts`. The list holds what no live source knows: what
each part delivers, what it needs first, and who looked at it besides its author. Whether a pull request is merged is
GitHub's to say (`live_notes`). Format: work/templates/_schema.status.yaml `parts`; the way of working: skill `delegate`.
"""
from __future__ import annotations

import json
import re
import unicodedata

#: open: nobody works on it; building; checking: somebody other than its author looks at it; decision: it waits for the
#: person; done: checked, and landed where it had to land; dropped: not wanted any more
STATES = ("open", "building", "checking", "decision", "done", "dropped")
FIELDS = ("id", "what", "state", "needs", "repo", "branch", "pr", "result", "checked")
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
PR_RE = re.compile(r"(?!\.+/)[\w.-]+/(?!\.+#)[\w.-]+#\d+")     # a name of dots would lead the address elsewhere
REPO_RE = re.compile(r"[\w.-]+/[\w.-]+")     # on GitHub; any other repository goes by its folder name
WORKING = ("building", "checking")


def _said(part: dict, key: str) -> bool:
    return bool(str(part.get(key) or "").strip())


def ground(part: dict) -> bool:
    """Whether another part may build on this one: done, or checked and only waiting for the person's yes"""
    return part.get("state") == "done" or (part.get("state") == "decision" and _said(part, "checked"))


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
        i = p.get("id")
        if not isinstance(i, str) or not ID_RE.fullmatch(i):
            out.append(f"id {i!r}: small letters, digits and hyphens, at most 40, in quotes where YAML reads a number or date")
            continue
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
        needs = p.get("needs")            # written without a value: nothing, like every other field
        if needs is not None and (not isinstance(needs, list) or not all(isinstance(n, str) for n in needs)):
            out.append(f"{i}: needs is a list of ids")
        for k in ("what", "repo", "branch", "pr", "result", "checked"):
            v = p.get(k)
            if v is not None and not isinstance(v, str):
                out.append(f"{i}: {k} is a line of text")
            elif v and any(unicodedata.category(ch) in ("Cc", "Cs", "Zl", "Zp") for ch in v):
                out.append(f"{i}: {k} holds a line break or an invisible character")
        if p.get("pr") and not PR_RE.fullmatch(str(p["pr"])):
            out.append(f"{i}: pr {p['pr']!r} is not owner/repo#number")
        if isinstance(p.get("repo"), str) and any(seg and not seg.strip(".") for seg in p["repo"].split("/")):
            out.append(f"{i}: repo {p['repo']!r} names no repository")
    if out:
        return out
    for i, p in by_id.items():
        needs = p.get("needs") or []
        out += [f"{i}: needs {n}, which is no part of this task" for n in needs if n not in by_id]
        state = p["state"]
        if state == "done" and not _said(p, "checked"):
            out.append(f"{i}: done takes a check by somebody other than its author (--checked: what they ran or read)")
        if state == "done" and not (_said(p, "pr") or _said(p, "result")):
            out.append(f"{i}: done takes something to show (--pr or --result)")
        if state in WORKING and p.get("branch"):
            repo = (p.get("repo") or "").lower()
            for other, there in branches.get(p["branch"], []):
                if not repo or not there or repo == there:
                    out.append(f"{i}: {other} works on the branch {p['branch']} already"
                               + ("" if repo and there else " (say --repo for both when these are two repositories)"))
            branches.setdefault(p["branch"], []).append((i, repo))
    if _circle(by_id):
        out.append("needs: the parts wait for each other in a circle")
    return out


def unmet(parts: list[dict], part_id: str) -> list[str]:
    """What a part that is worked on or finished needs and does not have yet. Asked when that part moves; one it builds
    on may go back at any time, a later finding does not wait (`shaky` names it then)"""
    by_id = {p["id"]: p for p in parts}
    p = by_id[part_id]
    if p["state"] not in (*WORKING, "done") and not (p["state"] == "decision" and _said(p, "checked")):
        return []
    return [n for n in p.get("needs") or [] if not ground(by_id[n])]


def shaky(parts: list[dict]) -> list[str]:
    return [f"{p['id']} builds on {', '.join(wait)}, which is not checked" for p in parts if (wait := unmet(parts, p["id"]))]


def ci_wait(part: dict, ci: str | None) -> bool:
    """Whether a part in `decision` waits for its CI and not for the person: checked, and the CI of its open pull request
    still runs (`ci`: "running", or what else the caller knows, None for unknown or a pull request that is not open).
    Derived, never a state of its own: the yes is the person's once the CI has spoken"""
    return part.get("state") == "decision" and _said(part, "checked") and _said(part, "pr") and ci == "running"


def overview(parts: list[dict], ci: dict | None = None) -> dict:
    """{done, total, can_start, waits_for_you, ci_running}: total leaves dropped parts out; `ci`: {"owner/repo#n": word}
    of the open pull requests whose CI is known, so a checked part whose CI still runs waits for that, not for you"""
    by_id, ci = {p["id"]: p for p in parts}, ci or {}
    running = [p["id"] for p in parts if ci_wait(p, ci.get(p.get("pr") or ""))]
    return {"done": sum(p["state"] == "done" for p in parts), "total": sum(p["state"] != "dropped" for p in parts),
            "can_start": [p["id"] for p in parts if p["state"] == "open" and all(ground(by_id[n]) for n in p.get("needs") or [])],
            "waits_for_you": [p["id"] for p in parts if p["state"] == "decision" and p["id"] not in running], "ci_running": running}


QUESTION_KEY_RE = re.compile(r"delegate:([^:]+):([^:]+)(?::|\Z)")
OPEN_LIST = ("open", "building", "checking", "decision")


def question_part(item: dict) -> str | None:
    """The part an inbox question names in its key (`delegate:<task>:<part>:...`, skill delegate), of its own task only"""
    named = QUESTION_KEY_RE.match(str(item.get("key") or ""))
    return named[2] if named and named[1] == item.get("task") else None


def open_lines(parts: list[dict], ci: dict | None = None, asks: dict | None = None, who: dict | None = None,
               slots: dict | None = None) -> dict:
    """{done, total, open}: every part not done and not dropped as one line {id, what, state, word, who, waits}, in the
    order of the list. The same lines stand in `task.py parts` and on the cockpit page Projects (delegations.py).

    `word`: the state, or `ci_wait` for a checked decision whose CI still runs (derived, `ci_wait`). `who`: the agents
    and sessions at work on it as [{kind, name}], [] for nobody; None where nobody asked (task.py has no session scan).
    `waits`, the first that holds: the CI of a checked decision; the person (`question`: the text of its open question,
    None without one); the parts it needs that are not ground yet; a build or merge slot it stands in line for; the CI of
    its open pull request while that runs or is red; else nothing (`on`: None). A slot it holds (`holds`) is no wait: it
    builds or merges in that slot now, and stands there so that the line says where.
    `ci`: {"owner/repo#n": word} of open pull requests (lib/pull_ci.py words); `asks`: {part id: question text};
    `slots`: {part id: {slot: "build owner/repo", holds: whether it holds that slot or stands in its line}}"""
    by_id, ci, asks, slots = {p["id"]: p for p in parts}, ci or {}, asks or {}, slots or {}
    out = []
    for p in parts:
        if p["state"] not in OPEN_LIST:
            continue
        word = ci.get(p.get("pr") or "")
        if ci_wait(p, word):
            waits = {"on": "ci", "ci": word}
        elif p["state"] == "decision":
            waits = {"on": "you", "question": asks.get(p["id"])}
        elif need := [n for n in p.get("needs") or [] if n in by_id and not ground(by_id[n])]:
            waits = {"on": "parts", "parts": [{"id": n, "what": by_id[n]["what"]} for n in need]}
        elif p["id"] in slots:
            waits = {"on": "slot", "slot": slots[p["id"]]["slot"], "holds": bool(slots[p["id"]]["holds"])}
        elif word in ("running", "failing"):
            waits = {"on": "ci", "ci": word}
        else:
            waits = {"on": None}
        out.append({"id": p["id"], "what": p["what"], "state": p["state"], "pr": p.get("pr"), "branch": p.get("branch"), "word": "ci_wait" if ci_wait(p, word) else p["state"],
                    "who": None if who is None else list(who.get(p["id"]) or []), "waits": waits})
    return {"done": sum(p["state"] == "done" for p in parts), "total": sum(p["state"] != "dropped" for p in parts), "open": out}


def line_words(line: dict) -> str:
    """One open part for the terminal: state, id, what, who, and what it waits for"""
    w = line["waits"]
    waits = ("waits for you" + (f": {w['question']}" if w.get("question") else "") if w["on"] == "you"
             else ("checked, CI running" if line["word"] == "ci_wait" else "CI running" if w["ci"] == "running" else "CI is red") if w["on"] == "ci"
             else "waits for " + ", ".join(f"{x['id']} ({x['what']})" for x in w["parts"]) if w["on"] == "parts"
             else (f"holds the slot: {w['slot']}" if w.get("holds") else f"waits for a slot: {w['slot']}") if w["on"] == "slot" else None)
    who = None if line["who"] is None else ", ".join(x["name"] for x in line["who"]) or "nobody"
    tail = " · ".join(x for x in (line.get("pr") or line.get("branch"), who and f"who: {who}", waits) if x)
    word = {"ci_wait": "checked", "decision": "decision"}.get(line["word"], line["word"])
    return f"{word:<9} {line['id']}  {line['what']}{f'  ({tail})' if tail else ''}"


def live_notes(parts: list[dict], states: dict, heads: dict | None = None) -> list[str]:
    """Where GitHub says something else than the list, and what could not be asked. `states`: {"owner/repo#n": {kind,
    state, merged}}; `heads`: for a part with a branch and no pull request, the ones GitHub has for that branch
    ({id: [{number, state}]}, None without an answer)"""
    out = []
    for p in parts:
        if not p.get("pr"):
            if not p.get("branch") or p["state"] == "dropped":
                continue
            if not REPO_RE.fullmatch(p.get("repo") or ""):
                out.append(f"{p['id']}: not asked, --repo names no GitHub repository")
            elif (found := (heads or {}).get(p["id"])) is None:
                out.append(f"{p['id']}: pull request of {p['branch']} unknown, GitHub did not answer")
            else:
                out += [f"{p['id']}: {p['repo']}#{x['number']} is {str(x['state']).lower()}, the list has no --pr" for x in found[:1]]
            continue
        got = states.get(p["pr"]) or {}
        state, word = str(got.get("state") or "unknown").upper(), p["state"]
        if got.get("kind") == "issue":
            out.append(f"{p['id']}: {p['pr']} is an issue, no pull request")
        elif got.get("merged") or state == "MERGED":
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
        if key == "state":
            return v
        return json.dumps(v, ensure_ascii=False)
    lines = ["  - {" + ", ".join(f"{k}: {value(k, p[k])}" for k in FIELDS if p.get(k)) + "}" for p in parts]
    return nl.join(["parts:", *lines]) + nl


def render(parts: list[dict], notes: list[str] = (), ci: dict | None = None, lines: dict | None = None) -> str:
    """The list for the terminal: how many are done, then one line per open part (`lines`, as open_lines gives them,
    worked out here without them), the finished ones by id only; `ci` as for overview"""
    o, lines = overview(parts, ci), lines or open_lines(parts, ci)
    out = [f"{o['done']} of {o['total']} done"]
    out += [f"  {line_words(x)}" for x in lines["open"]]
    for word in ("done", "dropped"):
        if ids := [p["id"] for p in parts if p["state"] == word]:
            out.append(f"  {word}: {', '.join(ids)}")
    if o["can_start"]:
        out.append(f"can start: {', '.join(o['can_start'])}")
    if o["waits_for_you"]:
        out.append(f"waits for you: {', '.join(o['waits_for_you'])}")
    if o["ci_running"]:
        out.append(f"checked, CI running: {', '.join(o['ci_running'])}")
    out += shaky(parts)
    return "\n".join([*out, *(f"live: {n}" for n in notes)])
