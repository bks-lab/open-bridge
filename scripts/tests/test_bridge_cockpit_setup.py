# SPDX-License-Identifier: MIT
"""Contract for the cockpit's Setup page (scripts/bridge-setup.py, briefing.py collect --setup).

The first visit of the cockpit advises on setting the Bridge up; a later visit says on the same page
what still keeps the cockpit from working well. The page is three ordinary `command` sections, so the
row machinery acts: a finding gets Let AI do it, Advise, Close and Later, and an item filed for a row
that is gone closes by itself after a full pass.

- `check --part checks`: a finding only when something is actually wrong, an empty list when all is well;
  read only, each probe short, an external tool probed only for an integration that is switched on;
- `check --part available`: catalogue features that are off and not silenced, each naming how it is
  switched on, with the steps later and not for me; `--part on`: what is on, information only;
- `act <id> later|silence`: the only write, into work/onboarding-state.yaml, with an undo token the
  command checks itself;
- the catalogue (skills/bridge-onboard/references/features.yaml) has one entry or skip per heading of
  feature-catalog.md, and names no heading it does not have.

Run: pytest -q scripts/tests/test_bridge_cockpit_setup.py
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bridge_cockpit import World, private_key_dir  # noqa: E402,F401  (the autouse fixture comes along)
from lib.bridge_cockpit.config import load_web_config  # noqa: E402


def _load(name: str, path: Path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


bs = _load("bridge_setup", ROOT / "scripts" / "bridge-setup.py")
bf = _load("briefing", ROOT / "scripts" / "briefing.py")
bv = _load("briefing_view", ROOT / "scripts" / "lib" / "briefing_view.py")

TODAY = dt.date(2026, 10, 28)
GOOD = {"work": {"enabled": True}, "inbox": {"runner": "homebox"}, "language": {"conversation": "en"},
        "cockpit": {"enabled": True}}


class Probes:
    """Stands in for the probes that leave the Bridge's files: the terminal driver, the gh CLI and this Python."""

    def __init__(self, launch=True, gh="ok", fast_yaml=True):
        self._launch, self._gh, self._fast_yaml, self.calls = launch, gh, fast_yaml, []

    def fast_yaml(self):
        return self._fast_yaml

    def launch(self):
        self.calls.append("launch")
        return self._launch

    def gh(self):
        self.calls.append("gh")
        return self._gh


def bridge(tmp: Path, cfg: dict | None = None, profile: str | None = "mine") -> Path:
    root = tmp / "bridge"
    (root / "workflow" / "briefings").mkdir(parents=True)
    (root / "bridge-config.yaml").write_text(yaml.safe_dump(GOOD if cfg is None else cfg), encoding="utf-8")
    if profile:
        (root / "workflow" / "briefings" / f"{profile}.yaml").write_text(yaml.safe_dump({
            "schema_version": 1, "scope": "user", "id": profile, "for": "ada",
            "sections": [{"kind": "inbox"}, {"kind": "tracker", "id": "gh", "provider": "github",
                                             "query": {"owners": ["example-org"]}}]}), encoding="utf-8")
    return root


def ids(rows) -> list:
    return [r["id"] for r in rows]


def checks(root, probes=None):
    return bs.check_part(root, "checks", probes=probes or Probes(), today=TODAY)


# ---------------------------------------------------------------- the catalogue

def catalog_headings() -> list:
    text = (ROOT / "skills" / "bridge-onboard" / "references" / "feature-catalog.md").read_text(encoding="utf-8")
    return re.findall(r"^### (.+?)\s*$", text, re.M)


def test_every_catalogue_heading_has_one_entry_or_skip_and_no_entry_names_another():
    entries = bs.load_catalog()
    named = [e["catalog"] for e in entries]
    headings = catalog_headings()
    assert sorted(set(headings) - set(named)) == [], "a heading of feature-catalog.md has no entry in features.yaml"
    assert sorted(set(named) - set(headings)) == [], "an entry of features.yaml names a heading the catalogue lacks"
    assert len(named) == len(set(named)), "a heading has two entries"


def test_every_entry_says_how_it_is_on_how_it_is_switched_on_and_where_its_state_lives():
    groups = {"identity", "communication", "infrastructure", "productivity", "integrations", "visualization"}
    features = [e for e in bs.load_catalog() if "skip" not in e]
    assert features
    for e in features:
        assert re.fullmatch(r"[a-z][a-z0-9-]{0,39}", e["id"]), e
        assert e["group"] in groups, e
        assert e["title"].strip() and e["when"].strip() and e["activate"].strip(), e
        assert re.fullmatch(r"[a-z][a-z0-9_]{0,39}", e["state_key"]), e
        assert isinstance(e["enabled_when"], list) and e["enabled_when"], e
        for test in e["enabled_when"] + (e["offer_only_when"] if isinstance(e.get("offer_only_when"), list) else []):
            assert isinstance(test, dict) and len(test) == 1 and next(iter(test)) in ("config", "files", "exists", "login_item", "platform"), e
        assert e.get("offer_only_when", []) == "never" or isinstance(e.get("offer_only_when", []), list), e
        if e.get("doc"):
            assert (ROOT / e["doc"]).is_file(), e["doc"]
    for key in ("id", "state_key"):
        values = [e[key] for e in features]
        assert len(values) == len(set(values)), key
    for e in bs.load_catalog():
        if "skip" in e:
            assert set(e) == {"catalog", "skip"} and e["skip"].strip(), e


def test_the_catalogue_rules_the_offers_it_spells_out():
    by_id = {e["id"]: e for e in bs.load_catalog() if "skip" not in e}
    deck = next(e for e in bs.load_catalog() if e["catalog"].startswith("Bridge-Deck"))
    assert "skip" in deck                                           # not public yet: never offered
    assert {"config": "integrations.typesafe.key_ref"} in by_id["jev"]["offer_only_when"]
    assert {"exists": "mods/cockpit-relay"} in by_id["cockpit-relay"]["offer_only_when"]
    assert by_id["github-projects"]["enabled_when"] == [{"config": "integrations.github.enabled"}]


# ---------------------------------------------------------------- checks: findings only when something is wrong

def test_a_bridge_set_up_well_has_no_finding(tmp_path):
    assert checks(bridge(tmp_path)) == []


def test_task_management_off_is_a_finding(tmp_path):
    root = bridge(tmp_path, {**GOOD, "work": {"enabled": False}})
    rows = checks(root)
    assert ids(rows) == ["work-off"]
    assert rows[0]["tone"] == "warn" and "work.enabled" in rows[0]["detail"]


def test_a_slow_yaml_package_is_a_finding_once_the_inbox_is_large(tmp_path):
    root, slow = bridge(tmp_path), Probes(fast_yaml=False)
    assert checks(root, slow) == []                                 # no inbox yet
    box = root / "work" / "inbox"
    for n in range(bs.SLOW_YAML_ITEMS - 1):
        (box / f"2026-{n:04}").mkdir(parents=True)
    (box / "_mutes").mkdir()
    assert checks(root, slow) == []
    (box / "2026-last").mkdir()
    rows = checks(root, slow)
    assert ids(rows) == ["slow-yaml"] and str(bs.SLOW_YAML_ITEMS) in rows[0]["detail"]
    assert checks(root) == []                                       # built with libyaml


def test_no_terminal_driver_is_a_finding_and_an_unknown_answer_is_none(tmp_path):
    root = bridge(tmp_path)
    rows = checks(root, Probes(launch=False))
    assert ids(rows) == ["no-driver"] and "workplace.driver" in rows[0]["detail"]
    assert checks(root, Probes(launch=None)) == []


def test_inbox_approvals_without_a_runner_are_a_finding(tmp_path):
    cfg = {k: v for k, v in GOOD.items() if k != "inbox"}
    rows = checks(bridge(tmp_path, cfg))
    assert ids(rows) == ["no-runner"]
    assert "inbox.runner" in rows[0]["detail"] and "inbox.py run" in rows[0]["detail"]


def test_only_the_builtin_profile_is_a_finding(tmp_path):
    rows = checks(bridge(tmp_path, profile=None))
    assert ids(rows) == ["builtin-profile"]
    assert "workflow/briefings/_template.yaml" in rows[0]["detail"]


def test_a_profile_copied_from_the_template_keeps_its_placeholders_and_says_so(tmp_path):
    root = bridge(tmp_path, profile=None)
    (root / "workflow" / "briefings" / "morning.yaml").write_text(
        (ROOT / "workflow" / "briefings" / "_template.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    rows = checks(root)
    assert "placeholder-morning-github-mine" in ids(rows)
    row = next(r for r in rows if r["id"] == "placeholder-morning-github-mine")
    assert "your-org" in row["detail"] and row["tone"] == "warn"
    # once the owner is a real one the section finds its rows, and the finding goes
    text = (root / "workflow" / "briefings" / "morning.yaml").read_text(encoding="utf-8")
    (root / "workflow" / "briefings" / "morning.yaml").write_text(text.replace("your-org", "example-org"), encoding="utf-8")
    assert not [r for r in checks(root) if r["id"].startswith("placeholder-morning-github")]


def test_github_on_without_gh_or_without_a_login_is_red_and_gh_is_asked_only_when_github_is_on(tmp_path):
    root = bridge(tmp_path, {**GOOD, "integrations": {"github": {"enabled": True}}})
    rows = checks(root, Probes(gh="missing"))
    assert ids(rows) == ["gh-missing"] and rows[0]["tone"] == "bad"
    rows = checks(root, Probes(gh="signed_out"))
    assert ids(rows) == ["gh-signed-out"] and rows[0]["tone"] == "bad" and "gh auth login" in rows[0]["detail"]
    assert checks(root, Probes(gh=None)) == []                     # unknown (it timed out): no claim
    off = Probes(gh="missing")
    assert checks(bridge(tmp_path / "off"), off) == [] and "gh" not in off.calls


def test_cockpit_keys_it_does_not_use_are_findings(tmp_path):
    root = bridge(tmp_path, {**GOOD, "cockpit": {"enabled": True, "tuor": False}})
    rows = checks(root)
    assert len(rows) == 1 and rows[0]["id"].startswith("config-") and "tuor" in rows[0]["detail"]
    assert ids(checks(root)) == ids(rows)                         # a stable id: the same finding keys the same item


def test_checks_speak_the_bridges_language(tmp_path):
    root = bridge(tmp_path, {**GOOD, "work": {"enabled": False}, "language": {"conversation": "de"}})
    assert checks(root)[0]["title"] == bv.LABELS_DE["setup_work_off"]


# ---------------------------------------------------------------- available and on

def available(root, **kw):
    return bs.check_part(root, "available", probes=Probes(), today=kw.get("today", TODAY))


def test_available_lists_what_is_off_with_how_to_switch_it_on_and_the_two_steps(tmp_path):
    rows = {r["id"]: r for r in available(bridge(tmp_path))}
    gh = rows["github-projects"]
    assert "/bridge-onboard --add github-projects" in gh["detail"]
    assert [a["id"] for a in gh["actions"]] == ["later", "silence"]
    assert "cockpit" not in rows                                   # on: not offered
    assert "task-management" not in rows                           # never offered: the check names it
    assert "jev" not in rows and "cockpit-relay" not in rows       # their offer conditions do not hold here


def test_offer_conditions_follow_the_catalogue(tmp_path):
    cfg = {**GOOD, "integrations": {"typesafe": {"key_ref": "keychain://jev/key"}}}
    root = bridge(tmp_path, cfg)
    (root / "mods" / "cockpit-relay").mkdir(parents=True)
    rows = ids(available(root))
    assert "jev" in rows and "cockpit-relay" in rows
    assert "bridge-deck" not in rows


def test_a_feature_with_its_files_counts_as_on(tmp_path):
    root = bridge(tmp_path)
    (root / "infra" / "remotes").mkdir(parents=True)
    (root / "infra" / "remotes" / "_template.yaml").write_text("x: 1\n", encoding="utf-8")
    assert "remotes" in ids(available(root))                     # a `_` file is no machine
    (root / "infra" / "remotes" / "box.yaml").write_text("x: 1\n", encoding="utf-8")
    assert "remotes" not in ids(available(root))
    assert "remotes" in ids(bs.check_part(root, "on", probes=Probes(), today=TODAY))


def state(root) -> dict:
    return yaml.safe_load((root / "work" / "onboarding-state.yaml").read_text(encoding="utf-8"))


def write_state(root, suggestions: dict) -> None:
    (root / "work").mkdir(exist_ok=True)
    (root / "work" / "onboarding-state.yaml").write_text(yaml.safe_dump({"suggestions": suggestions}), encoding="utf-8")


def test_deferred_shows_dim_with_its_date_until_it_is_due_and_silenced_or_declined_never(tmp_path):
    root = bridge(tmp_path)
    write_state(root, {"github_projects": {"status": "deferred", "remind_after": "2026-11-20"},
                       "remotes": {"status": "silenced"}, "personas": {"status": "declined", "decline_count": 1},
                       "mandants": {"status": "deferred", "remind_after": "2026-10-01"}})
    rows = {r["id"]: r for r in available(root)}
    assert rows["github-projects"]["tone"] == "dim" and "2026-11-20" in rows["github-projects"]["detail"]
    assert [a["id"] for a in rows["github-projects"]["actions"]] == ["silence"]
    assert "remotes" not in rows and "personas" not in rows
    assert rows["mandants"].get("tone") != "dim"                     # its date passed: offered as before


def test_on_lists_what_is_on_as_information(tmp_path):
    rows = bs.check_part(bridge(tmp_path), "on", probes=Probes(), today=TODAY)
    assert {"cockpit", "task-management"} <= set(ids(rows))
    assert all(r["tone"] == "dim" and not r.get("actions") for r in rows)


# ---------------------------------------------------------------- act: the one write

def test_later_defers_for_30_days_and_its_undo_restores_what_was_there(tmp_path):
    root = bridge(tmp_path)
    write_state(root, {"github_projects": {"status": "not_evaluated"}})
    code, out = bs.act(root, "github-projects", "later", today=TODAY)
    assert code == 0 and out["did"] == "later"
    entry = state(root)["suggestions"]["github_projects"]
    assert entry["status"] == "deferred" and str(entry["remind_after"]) == "2026-11-27" and entry["decided_at"]
    assert re.fullmatch(r"restore:[A-Za-z0-9._~-]{1,120}", out["undo"])
    code, back = bs.act(root, "github-projects", out["undo"], today=TODAY)
    assert code == 0, back
    assert state(root)["suggestions"]["github_projects"] == {"status": "not_evaluated"}


def test_not_for_me_silences_and_an_undo_without_an_earlier_entry_removes_it(tmp_path):
    root = bridge(tmp_path)
    code, out = bs.act(root, "remotes", "silence", today=TODAY)
    assert code == 0 and state(root)["suggestions"]["remotes"]["status"] == "silenced"
    assert "remotes" not in ids(available(root))
    assert bs.act(root, "remotes", out["undo"], today=TODAY)[0] == 0
    assert "remotes" not in (state(root).get("suggestions") or {})
    assert "remotes" in ids(available(root))


def test_the_command_checks_its_undo_token_itself(tmp_path):
    root = bridge(tmp_path)
    code, out = bs.act(root, "remotes", "later", today=TODAY)
    # someone decided anew meanwhile: the undo would overwrite that, so it is refused
    write_state(root, {"remotes": {"status": "accepted"}})
    assert bs.act(root, "remotes", out["undo"], today=TODAY)[0] == 2
    assert state(root)["suggestions"]["remotes"] == {"status": "accepted"}
    for bad in ("restore:nope.none._", "restore:remotes.bogus._", "restore:remotes.none.2026-13-40",
                "restore:personas.none._", "restore:remotes", "restore:../x"):
        assert bs.act(root, "remotes", bad, today=TODAY)[0] == 2, bad


def test_a_stale_or_crafted_undo_never_replaces_a_newer_decision(tmp_path):
    root = bridge(tmp_path)
    _, first = bs.act(root, "remotes", "later", today=TODAY)
    _, second = bs.act(root, "remotes", "silence", today=TODAY)
    # the undo of the first step is stale: the entry is what the second wrote
    assert bs.act(root, "remotes", first["undo"], today=TODAY)[0] == 2
    assert state(root)["suggestions"]["remotes"]["status"] == "silenced"
    # a token with another earlier status, or another hash, is refused as well
    head, _, digest = second["undo"].rpartition(".")
    for bad in (second["undo"].replace(".deferred.", ".accepted."), f"{head}.{'0' * len(digest)}"):
        assert bs.act(root, "remotes", bad, today=TODAY)[0] == 2, bad
    assert state(root)["suggestions"]["remotes"]["status"] == "silenced"
    assert bs.act(root, "remotes", second["undo"], today=TODAY)[0] == 0
    assert state(root)["suggestions"]["remotes"]["status"] == "deferred"


def test_the_undo_restores_the_earlier_entry_exactly_with_its_decided_at(tmp_path):
    root = bridge(tmp_path)
    before = {"status": "declined", "decided_at": "2026-05-16T14:34:00+02:00", "decline_count": 1}
    write_state(root, {"remotes": dict(before)})
    _, out = bs.act(root, "remotes", "silence", today=TODAY)
    assert len(out["undo"]) <= 128
    assert bs.act(root, "remotes", out["undo"], today=TODAY)[0] == 0
    assert state(root)["suggestions"]["remotes"] == before


@pytest.mark.parametrize("text", ["suggestions: [unclosed\n", "- a list\n", "suggestions: [1, 2]\n"])
def test_a_state_file_it_cannot_read_is_never_overwritten(tmp_path, text):
    root = bridge(tmp_path)
    (root / "work").mkdir()
    path = root / "work" / "onboarding-state.yaml"
    path.write_text(text, encoding="utf-8")
    assert bs.act(root, "remotes", "later", today=TODAY)[0] == 2
    assert bs.act(root, "remotes", "restore:remotes.none._._.0000000000", today=TODAY)[0] == 2
    assert path.read_text(encoding="utf-8") == text


def test_the_state_file_keeps_its_mode(tmp_path):
    root = bridge(tmp_path)
    write_state(root, {})
    path = root / "work" / "onboarding-state.yaml"
    path.chmod(0o644)
    bs.act(root, "remotes", "later", today=TODAY)
    assert path.stat().st_mode & 0o777 == 0o644


def test_steps_side_by_side_lose_no_decision(tmp_path):
    import subprocess
    root = bridge(tmp_path)
    write_state(root, {})
    picks = ["personas", "doc-system", "accounts", "mandants", "calendar", "channels", "remotes", "backups"]
    procs = [subprocess.Popen([sys.executable, str(ROOT / "scripts" / "bridge-setup.py"), "--root", str(root), "act",
                               fid, "later"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) for fid in picks]
    assert all(p.wait(timeout=60) == 0 for p in procs)
    keys = {e["state_key"] for e in bs.features() if e["id"] in picks}
    assert keys <= set(state(root)["suggestions"])


def test_a_profile_whose_sections_are_no_list_is_no_crash(tmp_path):
    root = bridge(tmp_path, profile=None)
    (root / "workflow" / "briefings" / "odd.yaml").write_text("id: odd\nsections: 5\n", encoding="utf-8")
    assert ids(checks(root)) == []


def test_the_available_steps_say_they_are_the_onboarding_decision():
    assert "30" in bv.LABELS["setup_later"] and bv.LABELS["setup_later"] != "Later"
    assert bv.LABELS["setup_later"].split()[0] not in ("Later", "Later:")


def test_act_refuses_what_it_does_not_know(tmp_path):
    root = bridge(tmp_path)
    assert bs.act(root, "no-such-feature", "later", today=TODAY)[0] == 2
    assert bs.act(root, "remotes", "enable", today=TODAY)[0] == 2
    assert not (root / "work" / "onboarding-state.yaml").exists()


def test_act_keeps_the_other_entries_and_keys_of_the_state_file(tmp_path):
    root = bridge(tmp_path)
    (root / "work").mkdir()
    (root / "work" / "onboarding-state.yaml").write_text(yaml.safe_dump({
        "scanned_at": "2026-05-16", "suggestions": {"finance": {"status": "accepted"},
                                                    "remotes": {"status": "declined", "decline_count": 2}}}),
        encoding="utf-8")
    bs.act(root, "remotes", "silence", today=TODAY)
    data = state(root)
    assert data["scanned_at"] == "2026-05-16" and data["suggestions"]["finance"] == {"status": "accepted"}
    assert data["suggestions"]["remotes"]["decline_count"] == 2 and data["suggestions"]["remotes"]["status"] == "silenced"


def test_the_cli_prints_the_list_a_command_section_reads(tmp_path, capsys):
    root = bridge(tmp_path, {**GOOD, "work": {"enabled": False}})
    assert bs.main(["--root", str(root), "check", "--part", "available", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert isinstance(rows, list) and all({"id", "title", "detail"} <= set(r) for r in rows)


# ---------------------------------------------------------------- briefing.py collect --setup

SETUP_IDS = ["setup-checks", "setup-available", "setup-on"]


def collected(root, *extra, capsys) -> dict:
    assert bf.main(["--root", str(root), "collect", "mine", "--json", "--no-save", "--skip", "tracker", *extra]) == 0
    return json.loads(capsys.readouterr().out)


def test_collect_with_setup_appends_three_command_sections_and_without_it_none(tmp_path, capsys):
    root = bridge(tmp_path, {**GOOD, "work": {"enabled": False}})
    plain = collected(root, capsys=capsys)
    assert not {s["id"] for s in plain["sections"]} & set(SETUP_IDS)
    data = collected(root, "--setup", capsys=capsys)
    sections = {s["id"]: s for s in data["sections"]}
    assert all(sections[sid]["kind"] == "command" and sections[sid]["status"] == "ok" for sid in SETUP_IDS)
    assert "work-off" in ids(sections["setup-checks"]["items"])
    # the briefing's own rows never carry them
    rows = [it for b in (data.get("view") or {}).get("buckets", []) for it in b["items"]]
    assert not [r for r in rows if str(r.get("section", "")).startswith("setup-")]


def test_the_setup_page_stands_on_its_own_and_never_on_the_rest_page(tmp_path, capsys):
    root = bridge(tmp_path, {**GOOD, "work": {"enabled": False}})
    pages = {p["id"]: p for p in collected(root, "--setup", capsys=capsys)["pages"]}
    setup = pages["setup"]
    assert setup["title"] == "Setup"
    assert setup["group"] == "settings"           # no tab and not behind More: the cockpit shows it in Settings, Setup
    assert [s["id"] for s in setup["sections"]] == SETUP_IDS
    by = {s["id"]: s for s in setup["sections"]}
    assert by["setup-checks"]["items"][0]["actionable"] is True and by["setup-checks"]["weight"] >= 1
    assert all(it["actionable"] is True for it in by["setup-available"]["items"])
    assert by["setup-available"]["weight"] == 0 and by["setup-on"]["weight"] == 0
    assert all(it["actionable"] is False for it in by["setup-on"]["items"])
    assert all(sid not in [s["id"] for s in p["sections"]] for p in pages.values() if p["id"] != "setup"
               for sid in SETUP_IDS)


def test_the_setup_page_title_follows_the_language():
    assert bv.LABELS["page_setup"] == "Setup" and bv.LABELS_DE["page_setup"] == "Einrichtung"


def test_the_section_titles_speak_the_language_and_a_profile_may_rename_them(tmp_path):
    root = bridge(tmp_path)
    de = bf.setup_sections(root, {"language": {"conversation": "de"}})
    assert [s["title"] for s in de] == [bv.LABELS_DE[f"section_{x.replace('-', '_')}"] for x in SETUP_IDS]
    own = bf.setup_sections(root, {}, {"labels": {"section_setup_on": "Active"}})
    assert own[2]["title"] == "Active" and all(s["bucket"] == "none" for s in own)


def test_a_profile_that_places_the_setup_sections_itself_keeps_them_there():
    result = {"collected_at": "2026-10-28T09:00", "sections": [
        {"id": sid, "kind": "command", "title": sid, "status": "ok", "items": [], "total": 0} for sid in SETUP_IDS]}
    profile = {"id": "p", "view": {"pages": [{"id": "ops", "title": "Ops", "sections": ["setup-checks"]}]}}
    pages = {p["id"]: p for p in bv.pages(result, profile)}
    assert [s["id"] for s in pages["ops"]["sections"]] == ["setup-checks"]
    assert [s["id"] for s in pages["setup"]["sections"]] == ["setup-available", "setup-on"]
    assert "more" not in pages


def test_a_profile_page_named_setup_takes_the_sections_only_when_it_names_one():
    result = {"collected_at": "2026-10-28T09:00", "sections": [
        {"id": sid, "kind": "command", "title": sid, "status": "ok", "items": [], "total": 0}
        for sid in [*SETUP_IDS, "probes"]]}
    own = {"id": "p", "view": {"pages": [{"id": "setup", "title": "Install", "sections": ["probes"]}]}}
    pages = {p["id"]: p for p in bv.pages(result, own)}
    assert [s["id"] for s in pages["setup"]["sections"]] == ["probes"]
    other = next(p for p in pages.values() if p["id"] != "setup" and "setup-checks" in [s["id"] for s in p["sections"]])
    assert [s["id"] for s in other["sections"]] == SETUP_IDS
    named = {"id": "p", "view": {"pages": [{"id": "setup", "sections": ["probes", "setup-on"]}]}}
    pages = {p["id"]: p for p in bv.pages(result, named)}
    assert [s["id"] for s in pages["setup"]["sections"]] == ["probes", "setup-on", "setup-checks", "setup-available"]


def test_a_failed_setup_section_adds_no_status_or_housekeeping_line_to_the_briefing():
    result = {"collected_at": "2026-10-28T09:00", "sections": [
        {"id": "inbox", "kind": "inbox", "title": "Inbox", "status": "ok", "items": [], "total": 0},
        {"id": "setup-checks", "kind": "command", "title": "Setup", "status": "error", "reason": "boom",
         "items": [], "total": 0},
        {"id": "setup-on", "kind": "command", "title": "On", "status": "skipped", "reason": "left out",
         "left_out": True, "items": [], "total": 0}]}
    profile = {"id": "p", "sections": [{"kind": "inbox"}, {"kind": "command", "id": "setup-checks", "bucket": "none"},
                                       {"kind": "command", "id": "setup-on", "bucket": "none"}],
               "view": {"style": "triage"}}
    view = bv.build(result, profile)
    text = json.dumps(view, ensure_ascii=False)
    assert "boom" not in text and "Setup" not in json.dumps(view.get("status"), ensure_ascii=False)
    assert not [s for s in view.get("status") or [] if s.get("title") in ("Setup", "On")]


def test_validate_reserves_the_setup_ids_but_a_page_may_name_them(tmp_path):
    root = bridge(tmp_path)
    path = root / "workflow" / "briefings" / "mine.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["view"] = {"pages": [{"id": "ops", "sections": ["setup-checks", "gh"]}]}
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert bf.validate(root) == []
    data["sections"].append({"kind": "command", "id": "setup-on", "argv": ["true"]})
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert any("setup-on" in p and "reserved" in p for p in bf.validate(root))


def test_a_step_of_the_setup_page_runs_through_briefing_act(tmp_path, capsys):
    root = bridge(tmp_path)
    assert bf.main(["--root", str(root), "act", "mine", "setup-available", "remotes", "later"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["did"] == "later" and out["undo"].startswith("restore:")
    assert state(root)["suggestions"]["remotes"]["status"] == "deferred"
    # the undo goes to the command, which checks it
    assert bf.main(["--root", str(root), "act", "mine", "setup-available", "remotes", out["undo"]]) == 0
    capsys.readouterr()
    # a step the row does not offer is refused before anything runs
    assert bf.main(["--root", str(root), "act", "mine", "setup-on", "cockpit", "later"]) == 2


# ---------------------------------------------------------------- the cockpit passes --setup

def test_the_cockpit_collects_the_setup_page_unless_switched_off(tmp_path):
    root = tmp_path / "c"
    root.mkdir()
    assert load_web_config(root, {"cockpit": {"enabled": True}}).setup is True
    off = load_web_config(root, {"cockpit": {"enabled": True, "setup": False}})
    assert off.setup is False and off.config_warnings == ()
    bad = load_web_config(root, {"cockpit": {"enabled": True, "setup": "yes"}})
    assert bad.setup is True and any("setup" in w for w in bad.config_warnings)


def test_collect_argv_carries_setup_on_every_pass_unless_switched_off(tmp_path):
    w = World(tmp_path / "on", config="cockpit:\n  enabled: true\n  language: en\n", serve=False, prepare=False)
    try:
        for kind in ("quick", "full", "delta"):
            assert "--setup" in w.app.collector.collect_argv(kind, False), kind
    finally:
        w.close()
    w = World(tmp_path / "off", config="cockpit:\n  enabled: true\n  language: en\n  setup: false\n", serve=False,
              prepare=False)
    try:
        assert "--setup" not in w.app.collector.collect_argv("full", False)
    finally:
        w.close()


def test_the_cockpit_model_keeps_the_setup_page_in_its_settings_group():
    from lib.bridge_cockpit import model as cm
    sec = {"id": "setup-checks", "kind": "command", "title": "Checks", "status": "ok", "total": 1,
           "items": [{"id": "work-off", "title": "Task management is off", "tone": "warn", "detail": "", "when": "",
                      "ask": True, "mark": None, "actionable": True}], "weight": 1, "bad": 0}
    pages = cm.parse_pages({"pages": [{"id": "setup", "title": "Setup", "group": "settings", "sections": [sec]},
                                      {"id": "ops", "title": "Ops", "group": "settings", "sections": [{**sec, "id": "x"}]}]})
    assert [p["group"] for p in pages] == ["settings", "main"]   # only the Setup page may stand in Settings


def test_a_profile_cannot_put_a_page_of_its_own_into_settings(tmp_path):
    root = bridge(tmp_path)
    path = root / "workflow" / "briefings" / "mine.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["view"] = {"pages": [{"id": "ops", "group": "settings", "sections": ["gh"]}]}
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert any("group" in p for p in bf.validate(root))


def test_the_cockpit_knows_the_setup_sections_the_briefing_reserves():
    from lib.bridge_cockpit import model as cm
    assert cm.SETUP_SECTIONS == bv.SETUP_SECTIONS


# ---------------------------------------------------------------- a provider a service cannot run

def service_file(root: Path, service: str, provider: str) -> None:
    folder = root / "workflow" / "ai-services"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{service}.yaml").write_text(yaml.safe_dump({"schema_version": 1, "scope": "user", "id": service,
                                                            "provider": provider}), encoding="utf-8")


def test_a_service_on_a_provider_it_cannot_run_is_one_finding(tmp_path):
    themes_on = {**GOOD, "cockpit": {"enabled": True, "flow": {"themes": {"enabled": True}}}}
    root = bridge(tmp_path, themes_on)
    service_file(root, "briefing-chat", "codex")          # runs on codex: no finding
    service_file(root, "cockpit-describe", "claude")
    assert checks(root) == []
    service_file(root, "cockpit-themes", "codex")
    rows = checks(root)
    assert ids(rows) == ["provider-gap-cockpit-themes"]
    row = rows[0]
    assert row["tone"] == "warn" and row["url"] == "docs/ai-services.md"
    assert row["title"] == bv.LABELS["setup_provider_gap"].format(service="cockpit-themes", provider="codex")
    assert "workflow/ai-services/cockpit-themes.yaml" in row["detail"] and "claude" in row["detail"]
    de = bridge(tmp_path / "de", {**themes_on, "language": {"conversation": "de"}})
    service_file(de, "cockpit-themes", "codex")
    assert checks(de)[0]["title"] == bv.LABELS_DE["setup_provider_gap"].format(service="cockpit-themes", provider="codex")


def test_a_gap_counts_only_for_a_service_that_is_on_and_not_pinned(tmp_path):
    flow = lambda **blocks: {**GOOD, "cockpit": {"enabled": True, "flow": blocks}}  # noqa: E731
    # prio and themes off (their default): a codex file for them is no finding
    root = bridge(tmp_path / "off", flow())
    for sid in ("cockpit-prio", "cockpit-themes", "cockpit-activity", "cockpit-instruct", "cockpit-files"):
        service_file(root, sid, "codex")
    service_file(root, "cockpit-describe", "codex")          # no block of its own: always a finding
    assert ids(checks(root)) == ["provider-gap-cockpit-describe"]
    # on but pinned to a Claude model: the file is never read, so no finding either
    root = bridge(tmp_path / "pinned", flow(prio={"haiku": {"enabled": True, "model": "haiku"}},
                                             themes={"enabled": True, "model": "haiku"},
                                             summary={"enabled": True, "model": "haiku"}))
    for sid in ("cockpit-prio", "cockpit-themes", "cockpit-activity"):
        service_file(root, sid, "codex")
    assert checks(root) == []
    # on and unpinned: one finding each
    root = bridge(tmp_path / "on", flow(prio={"haiku": {"enabled": True}}, instruct={"enabled": True}))
    for sid in ("cockpit-prio", "cockpit-instruct", "cockpit-themes"):
        service_file(root, sid, "codex")
    assert ids(checks(root)) == ["provider-gap-cockpit-instruct", "provider-gap-cockpit-prio"]


def test_a_broken_service_file_is_one_finding(tmp_path):
    root = bridge(tmp_path)
    folder = root / "workflow" / "ai-services"
    folder.mkdir(parents=True)
    (folder / "triage.yaml").write_text("provider: [", encoding="utf-8")
    rows = checks(root)
    assert ids(rows) == ["ai-config-triage"] and rows[0]["tone"] == "warn" and rows[0]["url"] == "docs/ai-services.md"
    assert rows[0]["title"] == bv.LABELS["setup_ai_config_invalid"].format(service="triage")
    assert "workflow/ai-services/triage.yaml" in rows[0]["detail"]
    de = bridge(tmp_path / "de", {**GOOD, "language": {"conversation": "de"}})
    (de / "workflow" / "ai-services").mkdir(parents=True)
    (de / "workflow" / "ai-services" / "triage.yaml").write_text("provider: [", encoding="utf-8")
    assert checks(de)[0]["title"] == bv.LABELS_DE["setup_ai_config_invalid"].format(service="triage")


# ---------------------------------------------------------------- the cockpit at login: a row read from the login item

def test_the_cockpit_at_login_is_offered_on_macos_and_counts_as_on_once_its_login_item_is_there(tmp_path, monkeypatch):
    from lib.bridge_cockpit import autostart
    monkeypatch.setattr(autostart, "LAUNCH_AGENTS", tmp_path / "agents")
    monkeypatch.setattr(bs.sys, "platform", "darwin")
    root = bridge(tmp_path)
    rows = {r["id"]: r for r in available(root)}
    assert "python3 scripts/bridge-cockpit.py autostart on" in rows["cockpit-autostart"]["detail"]
    (tmp_path / "agents").mkdir()
    autostart.plist_path(root).write_text("<plist/>", encoding="utf-8")
    assert "cockpit-autostart" not in ids(available(root))
    assert "cockpit-autostart" in ids(bs.check_part(root, "on", probes=Probes(), today=TODAY))


def test_the_cockpit_at_login_is_never_offered_elsewhere_or_with_the_cockpit_off(tmp_path, monkeypatch):
    from lib.bridge_cockpit import autostart
    monkeypatch.setattr(autostart, "LAUNCH_AGENTS", tmp_path / "agents")
    monkeypatch.setattr(bs.sys, "platform", "linux")
    assert "cockpit-autostart" not in ids(available(bridge(tmp_path / "a")))
    monkeypatch.setattr(bs.sys, "platform", "darwin")
    assert "cockpit-autostart" not in ids(available(bridge(tmp_path / "b", {**GOOD, "cockpit": {"enabled": False}})))


def test_a_login_item_or_platform_test_with_a_wrong_argument_holds_nothing(tmp_path):
    root = bridge(tmp_path)
    assert bs.holds({"login_item": "other"}, root, GOOD) is False
    assert bs.holds({"platform": 3}, root, GOOD) is False


# ---------------------------------------------------------------- briefing.py collect --cockpit-pages

def pages_of(root, capsys, *extra) -> dict:
    data = collected(root, "--skip", "calendar", "--cockpit-pages", *extra, capsys=capsys)
    return {p["id"]: p for p in data["pages"]}


def test_the_cockpit_gets_a_briefing_and_a_log_and_the_chat_briefing_gets_neither(tmp_path, capsys):
    root = bridge(tmp_path, {**GOOD, "work": {"enabled": False}})
    plain = collected(root, capsys=capsys)
    assert not {p["id"] for p in plain["pages"]} & set(bv.COCKPIT_SECTIONS)
    assert not {s["id"] for s in plain["sections"]} & set(bv.COCKPIT_SECTIONS)
    pages = pages_of(root, capsys)
    block, log = pages["cockpit-block"], pages["cockpit-log"]
    assert (block["title"], block["group"], block["sections"][0]["view"]) == ("Briefing", "main", "checkoff")
    assert (log["title"], log["group"], log["sections"][0]["view"]) == ("Log", "main", "log")
    assert log["search"] is True
    # each on its own page only: no Status tab that holds nothing but the block
    assert [p for p in pages if any(s["id"] in bv.COCKPIT_SECTIONS for s in pages[p]["sections"])] == ["cockpit-block", "cockpit-log"]


def test_a_page_of_the_profile_wins_over_the_cockpits_own(tmp_path):
    root = bridge(tmp_path)  # never the checkout: a Bridge with data rooms of its own gets their page too
    own = {"id": "mine", "sections": [{"kind": "command", "id": "tidy", "argv": ["x"]}, {"kind": "activity"}],
           "view": {"pages": [{"id": "tidy", "sections": [{"id": "tidy", "view": "checkoff"}]},
                              {"id": "log", "group": "more", "sections": [{"id": "activity", "view": "log"}]}]}}
    assert bf.with_cockpit_pages(own, root, {})["_cockpit_pages"] == []
    # a log that only stands under the day list has no tab: it gets one, with the section the profile has
    own["view"]["pages"][1]["group"] = "day"
    got = bf.with_cockpit_pages(own, root, {})
    assert [(p["id"], p["sections"][0]["id"]) for p in got["_cockpit_pages"]] == [("cockpit-log", "activity")]
    assert len(got["sections"]) == 2
    # left out for good
    own["view"] = {"page_skip": ["cockpit-block", "cockpit-log"]}
    assert bf.with_cockpit_pages(own, root, {})["_cockpit_pages"] == []


def room_bridge(tmp_path):
    root = bridge(tmp_path, {**GOOD, "work": {"enabled": False}})
    (root / "infra" / "data-rooms").mkdir(parents=True)
    for name, extra in (("team", {"items": {"skill": "pages", "api": "https://api.example.org", "auth": "sso"}}), ("quiet", {})):
        (root / "infra" / "data-rooms" / f"{name}.yaml").write_text(yaml.safe_dump({
            "name": name, "scope": "org", "title": name.title(), "url": "https://pages.example.org", "audience": "team", **extra}), encoding="utf-8")
    script = root / "skills" / "pages" / "scripts" / "cockpit_items.py"
    script.parent.mkdir(parents=True)
    script.write_text("import json, sys\n"
                      "if '--act' in sys.argv: print('did ' + sys.argv[-1])\n"
                      "else: print(json.dumps([{'id': 'c1', 'title': 'A comment', 'tone': 'warn', 'group': 'Comments',"
                      " 'actions': [{'id': 'done', 'label': 'Done'}]}]))\n", encoding="utf-8")
    return root


def test_what_is_open_in_a_data_room_is_a_page_without_a_place_in_the_bar(tmp_path, capsys):
    root = room_bridge(tmp_path)
    assert "cockpit-rooms" not in {p["id"] for p in collected(root, capsys=capsys)["pages"]}, "the terminal briefing asks no room"
    data = collected(root, "--skip", "calendar", "--cockpit-pages", capsys=capsys)
    pages = {p["id"]: p for p in data["pages"]}
    page = pages["cockpit-rooms"]
    assert (page["group"], [s["id"] for s in page["sections"]]) == ("rooms", ["cockpit-room-team"])
    row = page["sections"][0]["items"][0]
    assert (row["title"], row["tone"], row["group"]) == ("A comment", "warn", "Comments")
    # on that page alone, and in no bucket of the briefing
    assert [p for p in pages if any(s["id"] == "cockpit-room-team" for s in pages[p]["sections"])] == ["cockpit-rooms"]
    assert not [r for b in (data.get("view") or {}).get("buckets", []) for r in b["items"] if r.get("section") == "cockpit-room-team"]
    # the row's step runs through the same script, whether or not this run collected the page
    assert bf.main(["--root", str(root), "act", "mine", "cockpit-room-team", "c1", "done"]) == 0
    assert "did done" in capsys.readouterr().out
    assert "cockpit-rooms" not in pages_of(root, capsys, "--skip-page", "cockpit-rooms")


def test_the_ids_of_the_rooms_are_reserved():
    own = {"schema_version": 1, "scope": "user", "id": "mine", "for": "ada", "sections": [{"kind": "command", "id": "cockpit-room-x", "argv": ["x"]}]}
    assert any("cockpit-room-x" in p and "reserved" in p for p in bf.profile_problems(own, "mine"))


def test_one_computer_may_switch_the_two_pages_off(tmp_path, capsys):
    root = bridge(tmp_path, {**GOOD, "work": {"enabled": False}})
    data = collected(root, "--skip", "calendar", "--cockpit-pages", "--skip-page", "cockpit-log", "--skip-page", "cockpit-block",
                     capsys=capsys)
    assert not {p["id"] for p in data["pages"]} & set(bv.COCKPIT_SECTIONS)
    assert "cockpit-block" not in {s["id"] for s in data["sections"]}
    assert {"cockpit-block", "cockpit-log"} <= {p["id"] for p in data["page_catalog"]}      # so they can come back


def test_no_dates_tab_without_a_calendar_tool(monkeypatch):
    skipped = {"id": "calendar", "kind": "calendar", "status": "skipped", "reason": "no calendar tool", "items": []}
    result = {"collected_at": "2026-12-22T08:00:00", "sections": [skipped]}
    assert "dates" not in {p["id"] for p in bv.pages(result, {"id": "x", "sections": []})}
    asked = {"id": "x", "sections": [], "view": {"pages": [{"id": "dates", "sections": ["calendar"]}]}}
    assert "dates" in {p["id"] for p in bv.pages(result, asked)}


def test_the_cockpit_always_asks_for_its_own_pages(tmp_path):
    w = World(tmp_path / "off", config="cockpit:\n  enabled: true\n  setup: false\n", serve=False, prepare=False)
    try:
        assert "--cockpit-pages" in w.app.collector.collect_argv("quick", False)
    finally:
        w.close()
