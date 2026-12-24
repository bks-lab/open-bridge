#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Pytest suite for scripts/repo-rules.py.

CONTRACT, this file is the authoritative spec for that surface.

WHY THIS EXISTS. A Bridge that writes to a repository it does not own (an
issue, a PR, a commit, a label, a board move) follows its own habits unless it
reads that repository's working rules first. Reading AGENTS.md is not enough:
an AGENTS.md often names `docs/workflow.md` only in a folder table, and the
labels, the assignment model and the task-id scheme live there. Nine issues
were once created and redone for exactly that reason.

    THE CORE (pure, offline)

        discover(listing)            candidate files present in a listing,
                                     in CANDIDATES order
        extract_links(text, entry)   paths an entry file links or names that
                                     look like working rules (one hop)

    THE SEAM

        collect(source)              orchestrates discovery over a Source:
                                     list_dir, stat, read, labels
        RemoteSource(repo, ref, run) the GitHub source; `run` replaces `gh`

    EXIT CODES

        0 rule files found, 3 none found, 4 access error. An access error is
        never reported as "no rules": a repo the agent cannot read may still
        have rules, and saying otherwise licenses the habits this exists to stop.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CLI = REPO_ROOT / "scripts" / "repo-rules.py"


def _load():
    spec = importlib.util.spec_from_file_location("repo_rules", CLI)
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(module)
    return module


rr = _load()


# ---------------------------------------------------------------- discovery


def test_discover_orders_by_candidates_not_by_listing():
    listing = {
        "docs/workflow.md": 10,
        "README.md": 5,
        "CONTRIBUTING.md": 7,
        "AGENTS.md": 3,
        ".github/ISSUE_TEMPLATE/bug.md": 2,
        ".github/pull_request_template.md": 4,
        "src/main.py": 1,
    }
    assert rr.discover(listing) == [
        "AGENTS.md",
        "CONTRIBUTING.md",
        "docs/workflow.md",
        ".github/ISSUE_TEMPLATE/bug.md",
        ".github/pull_request_template.md",
    ]


def test_discover_matches_case_insensitively_and_keeps_real_spelling():
    listing = {"docs/WORKFLOW-board.md": 1, ".github/PULL_REQUEST_TEMPLATE.md": 1}
    assert rr.discover(listing) == ["docs/WORKFLOW-board.md", ".github/PULL_REQUEST_TEMPLATE.md"]


def test_discover_ignores_lookalikes_outside_candidate_dirs():
    listing = {"src/docs/workflow.md": 1, "docs/sub/workflow.md": 1, "README.md": 1}
    assert rr.discover(listing) == []


def test_candidate_dirs_cover_every_pattern():
    assert set(rr.candidate_dirs()) == {"", ".github", "docs", ".github/ISSUE_TEMPLATE"}


# ---------------------------------------------------------------- links


def test_extract_links_finds_markdown_link_backtick_and_table_cell():
    text = (
        "See [the workflow](docs/workflow.md#labels) first.\n"
        "| Folder | Holds |\n|---|---|\n| `docs/` | `docs/process/release-process.md` |\n"
        "Plain mention: guides/conventions.md, and README.md.\n"
    )
    assert rr.extract_links(text, "AGENTS.md") == [
        "docs/workflow.md",
        "docs/process/release-process.md",
        "guides/conventions.md",
    ]


def test_extract_links_skips_urls_ci_workflows_and_escapes():
    text = (
        "[x](https://example.org/workflow.md) [y](../outside/workflow.md)\n"
        "`.github/workflows/ci.yml` `.github/workflows/process.md` [z](#workflow)\n"
    )
    assert rr.extract_links(text, "AGENTS.md") == []


def test_extract_links_resolves_relative_to_the_entry_file():
    assert rr.extract_links("[w](./workflow.md) [r](/docs/CONTRIBUTING.md)", "docs/AGENTS.md") == [
        "docs/workflow.md",
        "docs/CONTRIBUTING.md",
    ]


# ---------------------------------------------------------------- collect


class FakeSource:
    def __init__(self, files: dict[str, str], labels=None):
        self.files = files
        self._labels = labels
        self.reads: list[str] = []

    def list_dir(self, d):
        prefix = f"{d}/" if d else ""
        return {p: len(t) for p, t in self.files.items()
                if p.startswith(prefix) and "/" not in p[len(prefix):]}

    def stat(self, path):
        return len(self.files[path]) if path in self.files else None

    def read(self, path):
        self.reads.append(path)
        return self.files[path]

    def labels(self):
        return self._labels

    def tree(self):
        return list(self.files)


def test_collect_follows_one_hop_from_agents_md():
    src = FakeSource({
        "AGENTS.md": "Folders: `handbook/team-process.md`, see also [c](CONTRIBUTING.md).",
        "CONTRIBUTING.md": "Read `handbook/deeper-conventions.md`.",
        "handbook/team-process.md": "Labels: `handbook/never-followed-workflow.md`",
        "handbook/deeper-conventions.md": "x",
        "handbook/never-followed-workflow.md": "x",
    })
    result = rr.collect(src)
    assert [f["path"] for f in result["files"]] == [
        "AGENTS.md", "CONTRIBUTING.md", "handbook/team-process.md"]
    assert result["files"][2]["via"] == "AGENTS.md"
    assert result["status"] == "found"


def test_collect_names_a_link_that_does_not_resolve():
    result = rr.collect(FakeSource({"AGENTS.md": "see `docs/missing-workflow.md`"}))
    assert result["dangling"] == ["docs/missing-workflow.md"]


def test_collect_bare_name_matching_a_found_file_is_not_dangling():
    # A folder table names `workflow.md` in the `docs/` row: that is docs/workflow.md.
    src = FakeSource({
        "CLAUDE.md": "| `docs/` | `workflow.md`, `release-process.md` |",
        "docs/workflow.md": "x",
    })
    result = rr.collect(src)
    assert [f["path"] for f in result["files"]] == ["CLAUDE.md", "docs/workflow.md"]
    assert result["dangling"] == ["release-process.md"]


def test_collect_path_with_a_folder_still_needs_that_folder():
    src = FakeSource({"AGENTS.md": "see `references/workflow.md`", "docs/workflow.md": "x"})
    assert rr.collect(src)["dangling"] == ["references/workflow.md"]


def test_collect_reports_none_with_labels_kept():
    result = rr.collect(FakeSource({"README.md": "hi"}, labels=[{"name": "bug", "description": ""}]))
    assert result["status"] == "none"
    assert result["files"] == []
    assert result["labels"] == [{"name": "bug", "description": ""}]


def test_collect_with_content_includes_text():
    result = rr.collect(FakeSource({"AGENTS.md": "rules"}), with_content=True)
    assert result["files"][0]["content"] == "rules"


# ---------------------------------------------------------------- readiness


def _gaps(paths, texts=None):
    """{piece: state} for a tree; `texts` answers the reads, anything else fails."""
    def read(path):
        if path not in (texts or {}):
            raise rr.AccessError(path)
        return texts[path]
    return {g["piece"]: g["state"] for g in rr.readiness(paths, read)}


EVERYTHING = {
    ".claude/skills/verify/SKILL.md": "x",
    "docs/security-model.md": "x",
    "PRODUCT.md": "x",
    "docs/design-principles.md": "x",
}


@pytest.mark.parametrize("path", [
    ".claude/skills/verify/SKILL.md",
    ".agents/skills/verify/SKILL.md",
    "skills/verify-app/SKILL.md",
    "apps/cli/.claude/skills/verify/SKILL.md",
    ".github/skills/Verify/SKILL.md",
])
def test_readiness_finds_a_verify_skill_wherever_skills_live(path):
    assert "verify skill" not in _gaps(["README.md", path])


@pytest.mark.parametrize("paths", [
    [],
    ["docs/verify.md", "scripts/verify.sh"],
    [".claude/skills/verify/notes.md"],
    [".claude/skills/deploy/SKILL.md"],
    ["skills/deploy/references/verify/SKILL.md"],
])
def test_readiness_names_a_missing_verify_skill(paths):
    assert _gaps(paths)["verify skill"] == "missing"


def test_readiness_names_the_pieces_in_the_order_they_pay_off():
    assert list(_gaps([])) == [
        "verify skill", "security model", "product principles", "design principles"]
    assert _gaps(list(EVERYTHING)) == {}


@pytest.mark.parametrize("piece, path", [
    ("security model", "SECURITY-MODEL.md"),
    ("security model", "docs/security_model.md"),
    ("security model", "docs/threat-model.md"),
    ("security model", "ThreatModel.md"),
    ("security model", "docs/security/threat-model.md"),
    ("security model", "docs/architecture/threat-model.rst"),
    ("product principles", "PRODUCT.md"),
    ("product principles", "docs/product.md"),
    ("product principles", "docs/product-principles.md"),
    ("product principles", "docs/Product-Vision.md"),
    ("product principles", "VISION.md"),
    ("design principles", "DESIGN-PRINCIPLES.md"),
    ("design principles", "docs/design-principles.md"),
    ("design principles", "docs/ux-principles.md"),
])
def test_readiness_counts_a_principle_file_by_its_name(piece, path):
    # No read is needed, and none is made: _gaps fails every one of them.
    assert piece not in _gaps([path])


@pytest.mark.parametrize("piece, path", [
    ("security model", "src/security-model.md"),
    ("security model", "skills/x/references/threat-model.md"),
    ("security model", "docs/threat-model.png"),
    ("security model", "docs/security-model-review-2024.md"),
    ("product principles", "docs/api/product.md"),
    ("product principles", "docs/products.md"),
    ("product principles", "docs/supervision.md"),
    ("design principles", "docs/design-system.md"),
    ("design principles", "tests/fixtures/DESIGN.md"),
])
def test_readiness_does_not_count_a_lookalike(piece, path):
    assert _gaps([path])[piece] == "missing"


POLICY = "# Security Policy\n\n## Reporting a Vulnerability\nMail us.\n\n## Scope\n\n## Supported Versions\n"


@pytest.mark.parametrize("path", ["SECURITY.md", ".github/SECURITY.md", "docs/security.md"])
def test_readiness_a_reporting_policy_is_not_a_security_model(path):
    assert _gaps([path], {path: POLICY})["security model"] == "missing"
    # A mention in the prose is not a model either.
    assert _gaps([path], {path: POLICY + "We have no threat model yet.\n"})["security model"] == "missing"


@pytest.mark.parametrize("heading", [
    "## Security model", "# Threat Model", "### Trust boundaries", "## Accepted risks",
    "## 3. Threat model ##", "Threat model\n------------",
])
def test_readiness_a_policy_that_also_holds_the_model_counts(heading):
    assert "security model" not in _gaps(["SECURITY.md"], {"SECURITY.md": f"{POLICY}\n{heading}\n\ntext\n"})


def test_readiness_finds_the_model_as_a_chapter_of_the_architecture_document():
    paths = ["docs/architecture.md"]
    assert "security model" not in _gaps(paths, {paths[0]: "# Architecture\n\n## Security model of the viewer\n"})
    assert _gaps(paths, {paths[0]: "# Architecture\n\n## Data flow\n"})["security model"] == "missing"


TOKENS = "---\nname: x\ncolors:\n  primary: \"#111111\"\n---\n\n## Colors\n\n## Do's and Don'ts\n"


def test_readiness_brand_tokens_and_software_design_are_not_design_principles():
    assert _gaps(["DESIGN.md"], {"DESIGN.md": TOKENS})["design principles"] == "missing"
    software = "# Design\n\n## Data model\n\n## Design principles of the parser\n"
    assert _gaps(["docs/design.md"], {"docs/design.md": software})["design principles"] == "missing"


def test_readiness_a_design_md_with_the_section_counts():
    text = TOKENS + "\n## How it looks, feels and behaves\n"
    assert "design principles" not in _gaps(["DESIGN.md"], {"DESIGN.md": text})


def test_readiness_an_unreadable_file_is_unknown_unless_another_one_settles_it():
    gaps = _gaps(["SECURITY.md"])
    assert gaps["security model"] == "unknown"
    assert gaps["product principles"] == "missing"
    model = {"docs/security.md": "# Security model\n"}
    assert "security model" not in _gaps(["SECURITY.md", "docs/security.md"], model)
    assert "security model" not in _gaps(["SECURITY.md", "docs/threat-model.md"])
    assert _gaps(["SECURITY.md", "docs/security.md"], {"docs/security.md": POLICY})["security model"] == "unknown"


def test_the_shipped_templates_count_under_the_names_the_skill_gives_them():
    assets = REPO_ROOT / "skills" / "repo-readiness" / "assets"
    text = {n: (assets / n).read_text(encoding="utf-8") for n in ("security-model.md", "design.md", "product.md")}
    assert "security model" not in _gaps(["SECURITY.md"], {"SECURITY.md": text["security-model.md"]})
    assert "design principles" not in _gaps(["DESIGN.md"], {"DESIGN.md": text["design.md"]})
    for name, body in text.items():
        assert len(body.splitlines()) <= 50, f"{name} does not fit on one screen"


def test_readiness_is_unknown_not_missing_when_the_tree_cannot_be_read():
    assert rr.readiness(None, None) is None


def test_collect_carries_the_gaps():
    gap = rr.collect(FakeSource({"AGENTS.md": "x"}))["gaps"][0]
    assert (gap["piece"], gap["state"]) == ("verify skill", "missing")


def test_collect_reads_at_most_the_ambiguous_files():
    src = FakeSource({"SECURITY.md": "# Threat model", "docs/product.md": "x", "docs/guide.md": "x"})
    assert "security model" not in [g["piece"] for g in rr.collect(src)["gaps"]]
    assert src.reads == ["SECURITY.md"]


# ---------------------------------------------------------------- remote seam


def _b64(text):
    return base64.b64encode(text.encode()).decode()


class FakeGh:
    """Answers `gh api <endpoint>` from a table; anything else is a 404."""

    def __init__(self, table, fail=None):
        self.table = table
        self.fail = fail
        self.calls: list[list[str]] = []

    def __call__(self, args):
        self.calls.append(args)
        if self.fail:
            return 1, "", self.fail
        assert args[0] == "api"
        endpoint = next(a for a in args[1:] if a.startswith("repos/")).split("?")[0]
        if endpoint in self.table:
            return 0, self.table[endpoint], ""
        return 1, "", "gh: Not Found (HTTP 404)"


def _remote_table():
    return {
        "repos/example-org/example-repo": json.dumps({"full_name": "example-org/example-repo"}),
        "repos/example-org/example-repo/contents": json.dumps([
            {"path": "AGENTS.md", "type": "file", "size": 40},
            {"path": "docs", "type": "dir", "size": 0},
        ]),
        "repos/example-org/example-repo/contents/docs": json.dumps([
            {"path": "docs/workflow.md", "type": "file", "size": 12},
        ]),
        "repos/example-org/example-repo/contents/AGENTS.md": json.dumps(
            {"path": "AGENTS.md", "type": "file", "size": 40, "content": _b64("see docs/workflow.md")}),
        "repos/example-org/example-repo/contents/docs/workflow.md": json.dumps(
            {"path": "docs/workflow.md", "type": "file", "size": 12, "content": _b64("labels: x")}),
        "repos/example-org/example-repo/labels": '{"name":"bug","description":"broken"}\n'
                                                  '{"name":"Let AI do this","description":null}\n',
    }


def test_remote_source_lists_reads_and_labels():
    gh = FakeGh(_remote_table())
    src = rr.RemoteSource("example-org/example-repo", ref=None, run=gh)
    result = rr.collect(src, with_content=True)
    assert [f["path"] for f in result["files"]] == ["AGENTS.md", "docs/workflow.md"]
    assert result["files"][1]["content"] == "labels: x"
    assert [lbl["name"] for lbl in result["labels"]] == ["bug", "Let AI do this"]


def test_remote_source_passes_ref():
    gh = FakeGh(_remote_table())
    src = rr.RemoteSource("example-org/example-repo", ref="dev", run=gh)
    rr.collect(src)
    contents_calls = [a for call in gh.calls for a in call if "/contents" in a]
    assert contents_calls and all("ref=dev" in a for a in contents_calls)


def test_remote_tree_is_read_once_recursively():
    table = _remote_table()
    table["repos/example-org/example-repo/git/trees/HEAD"] = json.dumps({"truncated": False, "tree": [
        {"path": ".claude/skills/verify/SKILL.md", "type": "blob"},
        {"path": ".claude/skills", "type": "tree"}]})
    src = rr.RemoteSource("example-org/example-repo", ref=None, run=FakeGh(table))
    assert src.tree() == [".claude/skills/verify/SKILL.md"]
    assert "verify skill" not in [g["piece"] for g in rr.collect(src)["gaps"]]


def test_remote_security_md_is_read_and_unknown_when_github_does_not_give_the_text():
    base = "repos/example-org/example-repo"
    table = _remote_table()
    table[f"{base}/git/trees/HEAD"] = json.dumps({"tree": [{"path": "SECURITY.md", "type": "blob"}]})

    def state():
        src = rr.RemoteSource("example-org/example-repo", run=FakeGh(table))
        return {g["piece"]: g["state"] for g in rr.collect(src)["gaps"]}.get("security model")

    assert state() == "unknown"  # the tree names it, the read answers 404
    # Above 1 MB GitHub answers with an empty text and `encoding: none`.
    table[f"{base}/contents/SECURITY.md"] = json.dumps({"type": "file", "content": "", "encoding": "none"})
    assert state() == "unknown"
    table[f"{base}/contents/SECURITY.md"] = json.dumps(
        {"type": "file", "content": _b64(POLICY), "encoding": "base64"})
    assert state() == "missing"
    table[f"{base}/contents/SECURITY.md"] = json.dumps(
        {"type": "file", "content": _b64("# Threat model"), "encoding": "base64"})
    assert state() is None


def test_remote_tree_cut_short_or_refused_is_unknown():
    table = _remote_table()
    assert rr.RemoteSource("example-org/example-repo", run=FakeGh(table)).tree() is None
    table["repos/example-org/example-repo/git/trees/dev"] = json.dumps({"truncated": True, "tree": []})
    src = rr.RemoteSource("example-org/example-repo", ref="dev", run=FakeGh(table))
    assert src.tree() is None
    assert rr.collect(src)["gaps"] is None


def test_remote_missing_repo_is_access_error_not_none():
    gh = FakeGh({})
    src = rr.RemoteSource("example-org/nope", ref=None, run=gh)
    with pytest.raises(rr.AccessError):
        rr.collect(src)


def test_remote_auth_failure_is_access_error():
    gh = FakeGh(_remote_table(), fail="HTTP 401: Bad credentials")
    with pytest.raises(rr.AccessError):
        rr.collect(rr.RemoteSource("example-org/example-repo", ref=None, run=gh))


def test_remote_dir_error_other_than_404_is_access_error():
    table = _remote_table()

    def run(args):
        if any(a.startswith("repos/example-org/example-repo/contents/docs") for a in args):
            return 1, "", "HTTP 403: rate limit exceeded"
        return FakeGh(table)(args)

    with pytest.raises(rr.AccessError):
        rr.collect(rr.RemoteSource("example-org/example-repo", ref=None, run=run))


# ---------------------------------------------------------------- CLI


def _cli(*args):
    return subprocess.run([sys.executable, "-B", str(CLI), *args],
                          capture_output=True, text=True, cwd=REPO_ROOT)


def test_cli_local_found_summary_and_print(tmp_path):
    (tmp_path / "AGENTS.md").write_text("Read `docs/workflow.md`.\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "workflow.md").write_text("Labels: triage\n")
    out = _cli(str(tmp_path))
    assert out.returncode == 0, out.stderr
    assert "AGENTS.md" in out.stdout and "docs/workflow.md" in out.stdout
    printed = _cli(str(tmp_path), "--print")
    assert "Labels: triage" in printed.stdout


def test_cli_local_none_has_explicit_line_and_exit_3(tmp_path):
    (tmp_path / "README.md").write_text("hello\n")
    out = _cli(str(tmp_path))
    assert out.returncode == rr.EXIT_NONE == 3
    assert "no working rules found, Bridge defaults apply" in out.stdout


def test_cli_summary_offers_the_skill_once_and_readiness_is_short(tmp_path):
    (tmp_path / "AGENTS.md").write_text("rules", encoding="utf-8")
    assert "/repo-readiness" in _cli(str(tmp_path)).stdout
    short = _cli("--readiness", str(tmp_path))
    assert short.returncode == 0
    assert "missing: verify skill" in short.stdout
    assert "AGENTS.md" not in short.stdout
    offers = [line for line in _cli(str(tmp_path)).stdout.splitlines() if "security model" in line]
    assert len(offers) == 1 and "design principles" in offers[0]
    for path, text in EVERYTHING.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    assert "/repo-readiness" not in _cli(str(tmp_path)).stdout
    assert "nothing missing" in _cli("--readiness", str(tmp_path)).stdout


def test_cli_keeps_unknown_apart_from_missing(tmp_path):
    for path, text in EVERYTHING.items():
        if "security" not in path:
            (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / path).write_text(text, encoding="utf-8")
    (tmp_path / "SECURITY.md").symlink_to(tmp_path / "gone.md")
    short = _cli("--readiness", str(tmp_path)).stdout
    assert "unknown: security model" in short and "missing" not in short
    assert "/repo-readiness" not in _cli(str(tmp_path)).stdout


def test_cli_readiness_without_rule_files_is_not_an_error_but_no_access_is(tmp_path):
    assert _cli("--readiness", str(tmp_path)).returncode == 0
    assert _cli("--readiness", str(tmp_path / "nope")).returncode == 4


def test_local_tree_in_a_git_repository_leaves_out_what_git_ignores(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
    for d in ("node_modules/x/.claude/skills/verify", "app"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "node_modules/x/.claude/skills/verify/SKILL.md").write_text("x", encoding="utf-8")
    (tmp_path / "app/main.py").write_text("x", encoding="utf-8")
    assert sorted(rr.LocalSource(tmp_path).tree()) == [".gitignore", "app/main.py"]


def test_cli_missing_path_is_access_error(tmp_path):
    out = _cli(str(tmp_path / "absent" / "dir"))
    assert out.returncode == rr.EXIT_ACCESS == 4
    assert "no working rules found" not in out.stdout


def test_cli_json_several_targets_worst_exit_wins(tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    (a / "CONTRIBUTING.md").write_text("x")
    out = _cli(str(a), str(b), "--json")
    assert out.returncode == 3
    data = json.loads(out.stdout)
    assert [d["status"] for d in data] == ["found", "none"]
    assert data[0]["files"][0]["path"] == "CONTRIBUTING.md"


def test_cli_ref_with_local_path_is_usage_error(tmp_path):
    out = _cli(str(tmp_path), "--ref", "main")
    assert out.returncode == 2


def test_exit_code_aggregation():
    assert rr.aggregate_exit(["found", "found"]) == 0
    assert rr.aggregate_exit(["found", "none"]) == 3
    assert rr.aggregate_exit(["none", "error", "found"]) == 4
