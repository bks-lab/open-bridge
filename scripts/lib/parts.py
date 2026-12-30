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


def overview(parts: list[dict], ci: dict | None = None, asked: set | frozenset = frozenset()) -> dict:
    """{done, total, can_start, waits_for_you, ci_running}: total leaves dropped parts out; `ci`: {"owner/repo#n": word}
    of the open pull requests whose CI is known, so a checked part whose CI still runs waits for that, not for you;
    `asked`: the parts an open question names, which wait for you whatever their CI"""
    by_id, ci = {p["id"]: p for p in parts}, ci or {}
    running = [p["id"] for p in parts if p["id"] not in asked and ci_wait(p, ci.get(p.get("pr") or ""))]
    return {"done": sum(p["state"] == "done" for p in parts), "total": sum(p["state"] != "dropped" for p in parts),
            "can_start": [p["id"] for p in parts if p["state"] == "open" and all(ground(by_id[n]) for n in p.get("needs") or [])],
            "waits_for_you": [p["id"] for p in parts if p["state"] == "decision" and p["id"] not in running], "ci_running": running}


QUESTION_KEY_RE = re.compile(r"delegate:([^:]+):([^:]+)(?::|\Z)")
OPEN_LIST = ("open", "building", "checking", "decision")


def question_part(item: dict) -> str | None:
    """The part an inbox question names in its key (`delegate:<task>:<part>:...`, skill delegate), of its own task only"""
    named = QUESTION_KEY_RE.match(str(item.get("key") or ""))
    return named[2] if named and named[1] == item.get("task") else None


def ask_order(item: dict) -> tuple:
    """How the open questions of the inbox are ordered, for the page Projects and `task.py parts` alike: urgency now
    first, then the oldest; the first question of a part is the one its line names"""
    return (item.get("urgency") != "now", str(item.get("created") or ""))


def word_of(part: dict, ci: str | None, asked: bool = False, unasked: bool = False) -> str:
    """The state a part is drawn in, the same on its tile, in the bar and on its line: `stuck` where the CI of its open
    pull request is red while it is worked on, or while it is a decision nobody asks; `decision` where its question is
    open, whatever its CI; `ci_wait` for a checked decision whose CI runs and that nobody asks about; else its state.
    `ci`: the word of its open pull request's CI, None unknown; `asked`: an open question names it; `unasked`: it is a
    decision and it is known that no question names it"""
    if ci == "failing" and (part["state"] in WORKING or (part["state"] == "decision" and unasked and not asked)):
        return "stuck"
    if part["state"] == "decision" and asked:
        return "decision"
    return "ci_wait" if ci_wait(part, ci) else part["state"]


def open_lines(parts: list[dict], ci: dict | None = None, asks: dict | None = None, who: dict | None = None,
               slots: dict | None = None, unasked: set | None = None, unread: set | frozenset = frozenset()) -> dict:
    """{done, total, open}: every part not done and not dropped as one line {id, what, state, word, who, waits}, in the
    order of the list. The same function with the same inputs makes the lines of `task.py parts` and of the cockpit
    page Projects (delegations.py).

    `word`: word_of. `who`: the agents and sessions at work on it as [{kind, name}], [] for nobody; None where it is not
    known (task.py has no session scan, a session's state could not be read). `waits`, the first that holds: red CI
    (stuck, or a part at work or a decision with a question and red CI); the CI of a checked decision
    nobody asks about; the person without a question (a decision); the parts it needs that are not ground yet; a build
    or merge slot (`holds`: it holds it and waits for nothing, else it stands in the line); the CI of its open pull
    request while that runs, or `ci: None` where that CI was not read (`unread`); else nothing (`on`: None). An open
    question for the person is added in any state (`question`): beside that wait, or as `on: you` where there is none.
    `ci`: {"owner/repo#n": word} of open pull requests (lib/pull_ci.py words); `asks`: {part id: question text}, the
    first by ask_order; `unasked`: the decisions known to have no question, by default those not in `asks`;
    `slots`: {part id: {slot: "build owner/repo", holds}} (slot_lines); `unread`: pull requests whose CI nobody read"""
    by_id, ci, asks, slots = {p["id"]: p for p in parts}, ci or {}, asks or {}, slots or {}
    unasked = {p["id"] for p in parts if p["state"] == "decision" and p["id"] not in asks} if unasked is None else unasked
    out = []
    for p in parts:
        if p["state"] not in OPEN_LIST:
            continue
        said = ci.get(p.get("pr") or "")
        word = word_of(p, said, p["id"] in asks, p["id"] in unasked)
        q = asks.get(p["id"])
        if word == "stuck" or (q and said == "failing" and p["state"] in (*WORKING, "decision")):
            waits = {"on": "ci", "ci": "failing"}
        elif p["state"] == "decision" and q:
            waits = {"on": None}
        elif word == "ci_wait":
            waits = {"on": "ci", "ci": "running"}
        elif p["state"] == "decision":
            waits = {"on": "you", "question": None}
        elif need := [n for n in p.get("needs") or [] if n in by_id and not ground(by_id[n])]:
            waits = {"on": "parts", "parts": [{"id": n, "what": by_id[n]["what"]} for n in need]}
        elif p["id"] in slots:
            waits = {"on": "slot", "slot": slots[p["id"]]["slot"], "holds": bool(slots[p["id"]]["holds"])}
        elif said == "running":
            waits = {"on": "ci", "ci": "running"}
        elif p.get("pr") in unread:
            waits = {"on": "ci", "ci": None}
        else:
            waits = {"on": None}
        if q:                        # an open question is added to what it waits for, in any state, and never replaces it
            waits = {"on": "you", "question": q} if waits["on"] in (None, "you") else {**waits, "question": q}
        out.append({"id": p["id"], "what": p["what"], "state": p["state"], "pr": p.get("pr"), "branch": p.get("branch"), "word": word,
                    "who": None if who is None or (p["id"] in who and who[p["id"]] is None) else list(who.get(p["id"]) or []), "waits": waits})
    return {"done": sum(p["state"] == "done" for p in parts), "total": sum(p["state"] != "dropped" for p in parts), "open": out}


def slot_lines(slug: str, parts: list[dict], views: list[dict]) -> dict[str, dict]:
    """{part id: {slot: "build owner/repo", holds}} from what slot.py read_slots gives: a holder or waiter is a part's
    when its `by` is `<task>:<part>`, begins with `<task>:<part>:` (skill delegate adds the role: author, check1, check2,
    coordinator) or is the part's branch, on a slot of the part's repository. Holding a slot shows before waiting"""
    out: dict[str, dict] = {}
    for v in views:
        names = ([(str(v["holder"]["by"]), True)] if v.get("holder") else []) + [(str(w["by"]), False) for w in v.get("waiting") or []]
        for p in parts:
            if p["state"] not in OPEN_LIST or (p.get("repo") or "").casefold().removesuffix(".git") != v["key"] or (out.get(p["id"]) or {}).get("holds"):
                continue
            me = f"{slug}:{p['id']}"
            for by, holds in names:
                if by == me or by.startswith(f"{me}:") or (p.get("branch") and by == p["branch"]):
                    if holds or p["id"] not in out:
                        out[p["id"]] = {"slot": f"{v['kind']} {v['key']}", "holds": holds}
                    break
    return out


def line_words(line: dict) -> str:
    """One open part for the terminal: state, id, what, who, and what it waits for"""
    w = line["waits"]
    waits = ("waits for you" + (f": {w['question']}" if w.get("question") else "") if w["on"] == "you"
             else ("checked, CI running" if line["word"] == "ci_wait" else "CI running" if w["ci"] == "running"
                   else "waits for its red CI to be fixed" if w["ci"] == "failing" else "CI not read (--live)") if w["on"] == "ci"
             else "waits for " + ", ".join(f"{x['id']} ({x['what']})" for x in w["parts"]) if w["on"] == "parts"
             else (f"holds the slot: {w['slot']}" if w.get("holds") else f"waits for a slot: {w['slot']}") if w["on"] == "slot" else None)
    if w.get("question") and w["on"] != "you":
        waits = f"{waits}, and you: {w['question']}"
    who = None if line["who"] is None else ", ".join(x["name"] for x in line["who"]) or "nobody"
    tail = " · ".join(x for x in (line.get("pr") or line.get("branch"), who and f"who: {who}", waits) if x)
    word = {"ci_wait": "checked", "stuck": "red CI"}.get(line["word"], line["word"])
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
    lines = lines or open_lines(parts, ci)
    o = overview(parts, ci, {x["id"] for x in lines["open"] if x["waits"].get("question")})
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
