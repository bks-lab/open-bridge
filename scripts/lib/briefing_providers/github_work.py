# SPDX-License-Identifier: MIT
"""One row per piece of GitHub work: your issues and pull requests (the `github` provider) and the
cards of the registered boards (the `github-board` provider), merged by their id.

Two sections showed the same card twice and disagreed (an issue `open` in one, `In Progress` in the
other, live 2026-10-17). Here the board's status wins, the search adds what only it knows (asked to
review, your own pull request), and each row names the board it sits on, who opened it, the pull requests
that close it and, for a pull request, its draft flag, review and checks (`pr_status`). briefing.py adds the Bridge task that syncs the issue and the inbox item an agent was
started on (`link`), and the steps a person can start on the row (`tracker_steps`).

query keys (all optional):
  everything the github provider takes: assignee, owners, repos, kinds, labels,
                review_requested, authored, others_prs, limit
  boards        [slug, ...]  only these boards (the others start switched off)
  cards         mine (default) | all   board cards: only yours, or every open card; a card that is not
                yours (`others`) stands on the page only, never among the rows of Work
                A person switches each board on a dashboard (off, mine, all); that choice is kept
                in .bridge/github-boards.json, beside the profile, never in it, and wins over both.
                The same file may hold the person's default for boards not switched yet, which wins
                over the profile too (a new board stays off until chosen, say).
  filter        the boards' own filter (default `is:open`, see github-board)
  board_limit   cards per board, default 200
  links         false: do not ask which pull requests close an issue
  done_days     N (default 7): also count your issues closed and your pull requests merged in the
                last N days, two searches (GitHub's search budget, not its GraphQL points); 0 asks none
  repo_issues   [owner/repo, ...]  every open issue of these repositories, also the ones no board holds:
                each repository switches like a board (off, mine, all; slug `repo-<owner>--<name>`, kept in
                the same file), its issues stand under its name, an issue on a board under the board. All
                lists every open issue (a teammate's is `others`, as a card), Mine only yours (its count then
                is yours, `mine_only`), Off asks nothing.
                One `gh issue list` per repository switched on, one after another, beside the search and the boards
  repo_limit    issues per repository, default 200
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import github, github_board, load_json

SEARCH_KEYS = {"assignee", "owners", "repos", "kinds", "state", "labels", "review_requested", "authored",
               "others_prs", "limit"}
ISSUE_ID = re.compile(r"^([\w.-]+)/([\w.-]+)#(\d+)$")
LINK_LIMIT = 80
BOARDS_FILE = Path(".bridge") / "github-boards.json"
MODES = ("off", "mine", "all")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}\Z")
REPO_RE = re.compile(r"^[\w.-]+/[\w.-]+\Z")
REPO_FIELDS = "number,title,url,state,createdAt,updatedAt,labels,assignees,author"
# Repositories are asked one after another: their listing runs beside the boards' four (github_board.BOARD_WORKERS)
# and the search, and four more at once tripped GitHub's secondary rate limit live (2026-12-01). The boards take longer.
REPO_WORKERS = 1
ISSUE_URL = re.compile(r"^https://github\.com/([\w.-]+/[\w.-]+)/issues/\d+")


def repo_slug(repo: str) -> str:
    """The switch of a repository, beside the boards' in one file: `repo-<owner>--<name>`, lowercase, a dot as `_`,
    at most 64; the double dash keeps `a/b-c` and `a-b/c` apart, the underscore `x/y.js` and `x/y-js`."""
    owner, _, name = repo.lower().partition("/")
    clean = lambda part: re.sub(r"[^a-z0-9_-]+", "-", part.replace(".", "_")).strip("-")  # noqa: E731
    return f"repo-{clean(owner)}--{clean(name)}"[:64]


def repos_of(query: dict) -> list:
    """The repositories `repo_issues` names, each once, in its order; a name that is not owner/repo is left out."""
    out, seen = [], set()
    for repo in query.get("repo_issues") or []:
        if isinstance(repo, str) and REPO_RE.match(repo) and repo.lower() not in seen:   # GitHub ignores the case
            out.append(repo)
            seen.add(repo.lower())
    return out


def _read(root: Path) -> dict:
    try:
        data = json.loads((Path(root) / BOARDS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def board_modes(root: Path) -> dict:
    """The person's own choice per board ({slug: off | mine | all}); nothing chosen is an empty choice."""
    boards = _read(root).get("boards")
    return {k: v for k, v in (boards if isinstance(boards, dict) else {}).items()
            if isinstance(k, str) and SLUG_RE.match(k) and v in MODES}


def board_default(root: Path) -> str | None:
    """The person's mode for a board not switched yet; None leaves it to the profile."""
    value = _read(root).get("default")
    return value if value in MODES else None


def _write(root: Path, modes: dict, default: str | None) -> None:
    """The file is written whole and swapped in, so a reader never sees half."""
    path = Path(root) / BOARDS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"boards": modes, **({"default": default} if default else {})}
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def save_board_mode(root: Path, slug: str, mode: str) -> dict:
    """Keep one board's choice; the default for the others stays."""
    if not SLUG_RE.match(slug or "") or mode not in MODES:
        raise ValueError("a board slug and one of off, mine, all")
    modes = {**board_modes(root), slug: mode}
    _write(root, modes, board_default(root))
    return modes


def save_board_default(root: Path, mode: str | None) -> None:
    """Keep the person's mode for boards not switched yet; None hands them back to the profile."""
    if mode is not None and mode not in MODES:
        raise ValueError("one of off, mine, all, or none")
    _write(root, board_modes(root), mode)


def _type(value) -> str:
    text = str(value or "issue").lower().replace("_", "")
    return "pr" if text in ("pr", "pullrequest") else "draft" if text == "draft" else "issue"


def collect(section: dict, ctx) -> list:
    query = dict(section.get("query") or {})
    search_q = {k: v for k, v in query.items() if k in SEARCH_KEYS}
    search_q.setdefault("review_requested", True)
    search_q.setdefault("authored", True)
    ts = github_board._tracker_sync(ctx)
    boards = ts.resolve_boards(ctx.root, ts.load_registries(ctx.root))
    default = "all" if query.get("cards") == "all" else "mine"
    named = set(query.get("boards") or [])
    saved = board_modes(ctx.root)
    fresh = board_default(ctx.root)
    mode_of = {b["slug"]: saved.get(b["slug"]) or fresh or (default if not named or b["slug"] in named else "off")
               for b in boards}
    asked = [b["slug"] for b in boards if mode_of[b["slug"]] != "off"]
    # a repository switches as a board does: the person's choice, their default for new ones, else the profile
    repos = [{"repo": r, "slug": repo_slug(r)} for r in repos_of(query)]
    for r in repos:
        r["mode"] = saved.get(r["slug"]) or fresh or default
    repos_on = [r for r in repos if r["mode"] != "off"]
    # every open card of the boards switched on, in one listing: a board's cost does not depend on whose cards
    # are kept, and two listings side by side would ask eight boards at once (GitHub's burst limit)
    board_q = {"assigned_to_me": False, "limit": query.get("board_limit", 200), "boards": asked}
    if "filter" in query:
        board_q["filter"] = query["filter"]
    has_boards = bool(asked)
    deadline = getattr(ctx, "deadline", None)

    def run(part: str):
        """The search and the boards side by side: one after another they took longer than a
        section may (about 20 s and 16 s live). The deadline lives per thread, so it is carried."""
        if deadline is not None:
            ctx.deadline = deadline
        if part == "search":
            search = {"query": search_q}
            rows = github.collect(search, ctx)
            section["_metrics"] = _done(query, ctx)
            return rows, search.get("_me")
        if part == "repos":
            return _repo_rows(repos_on, query, ctx)
        board_section = {"query": board_q, "summary": True}
        rows = github_board.collect(board_section, ctx)
        return rows, board_section.get("_summary") or []

    parts = ["search", *(["boards"] if has_boards else []), *(["repos"] if repos_on else [])]
    with ThreadPoolExecutor(max_workers=len(parts)) as pool:
        found = dict(zip(parts, pool.map(run, parts)))
    searched, me = found["search"]
    carded, counted = found.get("boards") or ([], [])
    listed, repo_counts = found.get("repos") or ([], {})
    # a card knows it is yours only from integrations.github.assignee_me; the login the search asked for
    # covers the rest, so an assigned card the search did not reach (another owner, past its limit) stays
    for card in carded:
        if me and me in (card.get("assignees") or []):
            card["assigned_to_me"] = True
        card["by_me"] = bool(me and card.get("author") == me)
    me_only = {b["slug"] for b in boards if mode_of[b["slug"]] == "mine"}
    carded = [c for c in carded if c["board"]["slug"] not in me_only or c.get("assigned_to_me")]
    # a card of a board on `all` that is neither assigned to you nor opened by you is a teammate's: it stands on the
    # page (its filters by board and person), never among the rows of Work (briefing_view skips `others`), so
    # cards: all does not flood Due and Work through; merge clears it when the search found the card for you
    for card in carded:
        card["others"] = not (card.get("assigned_to_me") or card.get("by_me"))
    # a repository's issue: yours when it is assigned to you or you opened it, else a teammate's (the page only)
    for row in listed:
        if me:
            row["assigned_to_me"] = me in (row.get("assignees") or [])
            row["by_me"] = row.get("author") == me
        row["others"] = not (row.get("assigned_to_me") or row.get("by_me"))
    # one entry per registered board, in the registry's order, each with its mode: a dashboard draws them as
    # the switches, a board switched off included (without counts: it was not asked)
    by_slug = {b.get("slug"): b for b in counted}
    section["_summary"] = [{**(by_slug.get(b["slug"]) or {"name": b["name"], "number": b["number"], "org": b["org"],
                                                         "slug": b["slug"], "counts": {}, "open": None, "capped": None}),
                            "mode": mode_of[b["slug"]], "default": fresh} for b in boards]
    # one entry per repository after the boards: the switches and the facts under its head, `kind: repo`
    section["_summary"] += [{"name": r["repo"], "slug": r["slug"], "org": r["repo"].split("/")[0], "number": None,
                             "kind": "repo", **(repo_counts.get(r["repo"]) or {"counts": {}, "open": None, "capped": None}),
                             "mode": r["mode"], "default": fresh} for r in repos]
    rows = merge(searched or [], carded, listed)
    if query.get("links") is not False:
        _links(rows, ctx)
        rows = fold(rows)
    return rows


def _repo_rows(repos: list, query: dict, ctx) -> tuple:
    """Every open issue of each repository switched on (yours only on `mine`), one repository after another. A
    repository that cannot be read (renamed, no access) costs its own rows and nothing else: its count stays None.
    Returns the rows and, per repository, its open issues per state and where the listing was cut."""
    limit = query.get("repo_limit", 200)
    limit = limit if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0 else 200
    deadline = getattr(ctx, "deadline", None)

    def one(r: dict):
        if deadline is not None:
            ctx.deadline = deadline
        argv = ["gh", "issue", "list", "-R", r["repo"], "--state", "open", "--limit", str(limit),
                *(["--assignee", "@me"] if r["mode"] == "mine" else []), "--json", REPO_FIELDS]
        try:
            raws = load_json(ctx.run(argv, timeout=ctx.timeout), f"gh issue list {r['repo']}")
        except Exception as exc:  # noqa: BLE001 - one repository that cannot answer never costs the others their rows
            # but a spent budget or the section's time limit fails the section, so its last good answer stays
            if github_board.engine_limited(exc) or "section time limit" in str(exc):
                raise
            return r["repo"], None
        rows = []
        for raw in raws if isinstance(raws, list) else []:
            if not isinstance(raw, dict):
                continue
            # the row id in GitHub's own spelling (the url's), as the search and the boards write it, whatever the
            # profile's case: one row per issue, not one per spelling
            found = ISSUE_URL.match(str(raw.get("url") or ""))
            raw = {**raw, "state": str(raw.get("state") or "open").lower(), "repository": found[1] if found else r["repo"]}
            rows.append(github.normalize(raw, is_pr=False, me=None, assignee_query="@me" if r["mode"] == "mine" else None))
        return r["repo"], rows

    rows, counts = [], {}
    if not repos:
        return rows, counts
    with ThreadPoolExecutor(max_workers=min(REPO_WORKERS, len(repos))) as pool:
        for repo, got in pool.map(one, repos):
            if got is None:
                continue
            by_state: dict = {}
            for row in got:
                by_state[row["state"]] = by_state.get(row["state"], 0) + 1
            counts[repo] = {"counts": by_state, "open": len(got), "capped": limit if len(got) >= limit else None,
                            # on mine the listing asked for yours: the count is yours, not the repository's
                            **({"mine_only": True} if next(r for r in repos if r["repo"] == repo)["mode"] == "mine" else {})}
            rows += got
    return rows, counts


def _done(query: dict, ctx) -> dict:
    """What you finished lately, as two numbers: issues assigned to you closed, pull requests you wrote merged,
    each in the last `done_days` days within the query's owners and repos. A search that fails leaves its number
    out; the rows never wait on it."""
    days = query.get("done_days", 7)
    if not isinstance(days, int) or isinstance(days, bool) or days <= 0:
        return {}
    since = (ctx.now.date() - dt.timedelta(days=days)).isoformat()
    scope = [*[a for o in query.get("owners") or [] for a in ("--owner", str(o))],
             *[a for r in query.get("repos") or [] for a in ("--repo", str(r))]]
    out = {"days": days}
    for name, argv in (("closed", ["gh", "search", "issues", "--assignee", "@me", "--closed", f">={since}"]),
                       ("landed", ["gh", "search", "prs", "--author", "@me", "--merged", f">={since}"])):
        try:
            found = load_json(ctx.run([*argv, *scope, "--limit", "100", "--json", "number"], timeout=ctx.timeout), name)
            out[name] = len(found) if isinstance(found, list) else None
        except Exception:  # noqa: BLE001 - a number is a nicety
            continue
    return out


def merge(searched: list, carded: list, listed: list | None = None) -> list:
    """One row per id: the board's card first (its status is where the work stands), then an issue of a
    repository no board holds (under the repository's name), the search's knowledge on top. A card on two
    boards (a theme board and a person's board) keeps the first board of the registry and names the others."""
    out: dict = {}
    for card in carded:
        rid = card["id"]
        if rid in out:
            out[rid].setdefault("also_on", []).append(card["board"]["name"])
            continue
        out[rid] = {**card, "type": _type(card.get("type")), "tracker": "github-work",
                    "group": card["board"]["name"]}
    for row in listed or []:
        out.setdefault(row["id"], {**row, "tracker": "github-work", "group": row.get("project") or row["id"].split("#")[0]})
    for hit in searched:
        rid = hit["id"]
        row = out.get(rid)
        if row is None:
            out[rid] = {**hit, "type": _type(hit.get("type")), "tracker": "github-work",
                        "group": hit.get("project") or rid.split("#")[0]}
            continue
        row["assigned_to_me"] = bool(row.get("assigned_to_me") or hit.get("assigned_to_me"))
        row["others"] = False                      # the search brought it: asked of you, by you or for you
        for key in ("labels", "assignee", "assignees", "changed_at", "created_at", "url", "author"):
            if not row.get(key) and hit.get(key):
                row[key] = hit[key]
        row["by_me"] = bool(row.get("by_me") or hit.get("by_me"))
        if hit.get("category") == "qa":            # asked to review it: the reading that needs you
            row["category"] = "qa"
            row["state"] = "review"
            row.pop("_category_from_state", None)
        if str(hit.get("raw_state") or "").startswith(("your PR", "by ")):
            row["note"] = hit["raw_state"]
    return list(out.values())


def fold(rows: list) -> list:
    """A pull request that closes an issue in the list stands in that issue's row, not in one of its
    own: one row per piece of work. A pull request someone asked you to review keeps its row."""
    # a teammate's issue (`others`) never takes your pull request in: it reaches the page only, and your pull request
    # would leave Work with it
    ids = {r["id"] for r in rows if r.get("others") is not True}
    every = {r["id"] for r in rows}
    kept = []
    for row in rows:
        closes = [c for c in row.get("closes") or [] if c in (every if row.get("others") is True else ids)]
        if row.get("type") == "pr" and closes and row.get("category") != "qa":
            continue
        kept.append(row)
    return kept


def _links(rows: list, ctx) -> None:
    """Which open pull requests close each issue, and which issues each pull request closes: one
    GraphQL call for all rows, split in halves when one row cannot be answered (as the board dates).
    The same call asks a pull request's draft flag, review decision and the checks of its last commit.
    At most LINK_LIMIT rows: yours before a teammate's card (`others`), pull requests first among them."""
    order = sorted(range(len(rows)), key=lambda i: (rows[i].get("others") is True, rows[i].get("type") != "pr", i))
    wanted = [(i, ISSUE_ID.match(str(rows[i].get("id")))) for i in order]
    wanted = [(i, m) for i, m in wanted if m][:LINK_LIMIT]
    _ask_halving(wanted, rows, ctx)


def _ask_halving(wanted: list, rows: list, ctx) -> None:
    if not wanted or _ask(wanted, rows, ctx) or len(wanted) == 1:
        return
    half = len(wanted) // 2
    _ask_halving(wanted[:half], rows, ctx)
    _ask_halving(wanted[half:], rows, ctx)


def _ask(wanted: list, rows: list, ctx) -> bool:
    parts = [f'i{i}: repository(owner: "{m[1]}", name: "{m[2]}") {{ issueOrPullRequest(number: {m[3]}) {{ '
             f'... on Issue {{ closedByPullRequestsReferences(first: 3, includeClosedPrs: false) '
             f'{{ nodes {{ number url isDraft repository {{ nameWithOwner }} }} }} }} '
             f'... on PullRequest {{ closingIssuesReferences(first: 3) '
             f'{{ nodes {{ number repository {{ nameWithOwner }} }} }} isDraft reviewDecision '
             f'commits(last: 1) {{ nodes {{ commit {{ statusCheckRollup {{ state }} }} }} }} }} }} }}' for i, m in wanted]
    try:
        data = load_json(ctx.run(["gh", "api", "graphql", "-f", "query={ " + " ".join(parts) + " }"],
                                 timeout=ctx.timeout), "linked pull requests").get("data") or {}
    except Exception:  # noqa: BLE001 - a link is a nicety, never a reason to lose the rows
        return False
    for i, _ in wanted:
        node = (data.get(f"i{i}") or {}).get("issueOrPullRequest") or {}
        prs = ((node.get("closedByPullRequestsReferences") or {}).get("nodes")) or []
        issues = ((node.get("closingIssuesReferences") or {}).get("nodes")) or []
        if prs:
            rows[i]["prs"] = [{"id": f"{(p.get('repository') or {}).get('nameWithOwner')}#{p.get('number')}",
                               "url": p.get("url"), "draft": bool(p.get("isDraft"))}
                              for p in prs if isinstance(p, dict) and p.get("number")]
        if issues:
            rows[i]["closes"] = [f"{(x.get('repository') or {}).get('nameWithOwner')}#{x.get('number')}"
                                 for x in issues if isinstance(x, dict) and x.get("number")]
        if "isDraft" in node or "reviewDecision" in node:          # only a pull request answers these
            last = (((node.get("commits") or {}).get("nodes") or [{}])[-1] or {}).get("commit") or {}
            rollup = last.get("statusCheckRollup") or {}
            rows[i]["pr_status"] = {"draft": node.get("isDraft") is True,
                                    "review": str(node.get("reviewDecision") or "").lower() or None,
                                    "checks": str(rollup.get("state") or "").lower() or None}
    return True


def lookup(refs: list, section: dict, ctx) -> dict:
    """The rows are GitHub issues and pull requests: the github provider's lookup."""
    return github.lookup(refs, section, ctx)
