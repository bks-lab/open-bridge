# SPDX-License-Identifier: MIT
"""Contract of the provider-neutral evidence lookup (scripts/lib/briefing_providers `evidence`): given refs a
provider owns, its adapter returns {ref: {state, done, merged, text}}, read only, batched in one call, within the
context's time limit. A missing CLI, login or account is no evidence, never an error that stops the caller.

No live service is touched: CLI output and HTTP answers are recorded, as in test_briefing_providers."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


bf = sys.modules.get("briefing") or _load("briefing", ROOT / "scripts" / "briefing.py")
providers = bf._providers()

TOKEN = "tok-123"


class FakeRun:
    def __init__(self, answers: dict | None = None):
        self.answers, self.calls = answers or {}, []

    def __call__(self, argv, timeout=30, cwd=None):
        self.calls.append(list(argv))
        for prefix, answer in self.answers.items():
            if tuple(argv[: len(prefix)]) == prefix:
                if isinstance(answer, Exception):
                    raise answer
                return answer(argv) if callable(answer) else answer
        raise bf.SourceError(f"no recorded answer for {argv[:4]}")


class FakeHttp:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def __call__(self, method, url, headers=None, body=None, **_):
        self.calls.append((method, url, headers, body))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def root_with(tmp_path: Path, accounts: dict | None = None) -> Path:
    root = tmp_path / "bridge"
    root.mkdir(parents=True)
    (root / "bridge-config.yaml").write_text("{}\n", encoding="utf-8")
    for name, data in (accounts or {}).items():
        path = root / "identity" / "accounts" / f"{name}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return root


def ctx(root, **kw):
    c = bf.Context(root, secret=lambda ref: TOKEN, **kw)
    c.deadline = None
    return c


JIRA = {"base_url": "https://example.atlassian.net", "email": "kim@example.com", "token_ref": "keychain://x/jira"}
JIRA_SECTION = {"kind": "tracker", "id": "jira", "provider": "jira", "account_ref": "identity/accounts/jira.yaml"}


def test_every_provider_offers_a_lookup_or_says_it_has_none():
    for name in providers.MODULES:
        mod = providers.get(name)
        assert callable(getattr(mod, "lookup", None)), name


def test_jira_reads_state_and_text_of_its_keys_in_one_search(tmp_path):
    root = root_with(tmp_path, {"jira": JIRA})
    answer = {"issues": [
        {"key": "ACME-7", "fields": {"summary": "Export", "status": {"name": "Done", "statusCategory": {"key": "done"}},
                                     "description": {"type": "doc", "content": [{"type": "paragraph", "content": [
                                         {"type": "text", "text": "Shipped in release 4."}]}]}}},
        {"key": "ACME-8", "fields": {"summary": "Import", "status": {"name": "In Progress",
                                                                     "statusCategory": {"key": "indeterminate"}},
                                     "description": None}}]}
    http = FakeHttp(answer)
    got = providers.evidence("jira", ["ACME-7", "ACME-8"], JIRA_SECTION, ctx(root, http=http))
    assert got["ACME-7"] == {"state": "Done", "done": True, "merged": None, "text": "Shipped in release 4."}
    assert got["ACME-8"]["state"] == "In Progress" and got["ACME-8"]["done"] is False
    (method, url, headers, body), = http.calls          # one call for both keys
    assert method == "POST" and url.endswith("/rest/api/3/search/jql")
    assert "ACME-7" in body["jql"] and "ACME-8" in body["jql"] and "description" in body["fields"]
    assert TOKEN not in json.dumps(got)


def test_jira_api_v2_reads_a_plain_description(tmp_path):
    root = root_with(tmp_path, {"jira": {**JIRA, "api_version": 2}})
    http = FakeHttp({"issues": [{"key": "ACME-7", "fields": {"status": {"name": "Open"}, "description": "Plain text"}}]})
    got = providers.evidence("jira", ["ACME-7"], JIRA_SECTION, ctx(root, http=http))
    assert got["ACME-7"]["text"] == "Plain text" and http.calls[0][0] == "GET"


def test_jira_without_an_account_or_with_a_failing_call_is_no_evidence(tmp_path):
    root = root_with(tmp_path)
    assert providers.evidence("jira", ["ACME-7"], JIRA_SECTION, ctx(root, http=FakeHttp({}))) == {}
    root2 = root_with(tmp_path / "b", {"jira": JIRA})
    failing = FakeHttp(bf.SourceError("HTTP 401"))
    assert providers.evidence("jira", ["ACME-7"], JIRA_SECTION, ctx(root2, http=failing)) == {}
    assert providers.evidence("jira", [], JIRA_SECTION, ctx(root2, http=failing)) == {} and len(failing.calls) == 1


def test_ado_reads_its_work_items_in_one_wiql_query(tmp_path):
    root = root_with(tmp_path)
    answer = json.dumps([{"id": 31, "fields": {"System.State": "Closed", "System.Title": "A",
                                                "System.Description": "<p>Fixed by the <b>new</b> job</p>"}},
                         {"id": 32, "fields": {"System.State": "Active", "System.Title": "B"}}])
    run = FakeRun({("az", "boards", "query"): answer})
    section = {"provider": "ado", "query": {"organization": "https://dev.azure.com/example-org", "project": "Ops"}}
    got = providers.evidence("ado", ["#31", "#32"], section, ctx(root, run=run))
    assert got["#31"] == {"state": "Closed", "done": True, "merged": None, "text": "Fixed by the new job"}
    assert got["#32"]["done"] is False and got["#32"]["text"] is None
    (argv,) = run.calls
    wiql = argv[argv.index("--wiql") + 1]
    assert "IN (31, 32)" in wiql and "--org" in argv and "--project" in argv


def test_ado_without_the_cli_is_no_evidence(tmp_path):
    run = FakeRun({("az",): bf.SourceError("az: command not found")})
    assert providers.evidence("ado", ["#31"], {"provider": "ado"}, ctx(root_with(tmp_path), run=run)) == {}


def test_gitlab_reads_issues_per_project_through_glab_api(tmp_path):
    answer = json.dumps([{"iid": 5, "state": "closed", "description": "Done in !12"},
                         {"iid": 6, "state": "opened", "description": ""}])
    run = FakeRun({("glab", "api"): answer})
    got = providers.evidence("gitlab", ["example-org/app#5", "example-org/app#6"], {"provider": "gitlab"},
                             ctx(root_with(tmp_path), run=run))
    assert got["example-org/app#5"] == {"state": "closed", "done": True, "merged": None, "text": "Done in !12"}
    assert got["example-org/app#6"]["done"] is False
    (argv,) = run.calls
    assert "example-org%2Fapp" in argv[2] and "iids[]=5" in argv[2] and "iids[]=6" in argv[2]


def test_linear_reads_its_identifiers_in_one_graphql_call(tmp_path):
    root = root_with(tmp_path, {"linear": {"token_ref": "keychain://x/linear"}})
    http = FakeHttp({"data": {"i0": {"identifier": "ENG-1", "description": "Merged",
                                     "state": {"name": "Done", "type": "completed"}},
                              "i1": None}})
    section = {"provider": "linear", "account_ref": "identity/accounts/linear.yaml"}
    got = providers.evidence("linear", ["ENG-1", "ENG-2"], section, ctx(root, http=http))
    assert got == {"ENG-1": {"state": "Done", "done": True, "merged": None, "text": "Merged"}}
    (method, url, headers, body), = http.calls
    assert '"ENG-1"' in body["query"] and '"ENG-2"' in body["query"]


def test_github_keeps_its_one_graphql_call_behind_the_same_interface(tmp_path):
    data = {"data": {"r0": {"n4": {"__typename": "PullRequest", "state": "MERGED", "merged": True, "body": "Adds X"},
                            "n5": {"__typename": "Issue", "state": "OPEN", "body": "Needs Y"}}}}
    run = FakeRun({("gh", "api", "graphql"): json.dumps(data)})
    for name in ("github", "github-board", "github-work"):
        run.calls.clear()
        got = providers.evidence(name, ["org/app#4", "org/app#5"], {}, ctx(root_with(tmp_path / name), run=run))
        assert got["org/app#4"] == {"state": "MERGED", "done": True, "merged": True, "text": "Adds X"}
        assert got["org/app#5"]["state"] == "OPEN" and got["org/app#5"]["done"] is False
        assert len(run.calls) == 1


def test_github_not_logged_in_is_no_evidence(tmp_path):
    run = FakeRun({("gh",): bf.SourceError("gh: not logged in")})
    assert providers.evidence("github", ["org/app#4"], {}, ctx(root_with(tmp_path), run=run)) == {}


def test_an_unknown_provider_or_a_ref_of_another_shape_is_no_evidence(tmp_path):
    c = ctx(root_with(tmp_path), run=FakeRun())
    assert providers.evidence("nope", ["X-1"], {}, c) == {}
    assert providers.evidence("github", ["not a ref"], {}, c) == {}
