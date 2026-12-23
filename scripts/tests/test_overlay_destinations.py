#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Where an org overlay may write, and where it may not.

The engine used to refuse what classifies CORE and take every other path as
config. A path nobody had thought of was therefore written without a question.
The contract is an allowlist now, the same for add, sync, apply and the
scheduled run:

  1. only the paths ALLOWED_DESTS names are written, whatever the manifest says
  2. a behavioural path is gated by where it lies, not by the kind it declares
  3. the source is a regular file inside the overlay, never a symlink
  4. a refused file an earlier engine wrote is reported and left alone
  5. a refusal never prints the secret it found

Run: python3 -m pytest scripts/tests/test_overlay_destinations.py -q
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import subprocess
import sys

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
ENGINE = REPO / "scripts" / "overlay.py"

_spec = importlib.util.spec_from_file_location("overlay", ENGINE)
assert _spec and _spec.loader, "cannot load scripts/overlay.py"
overlay = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(overlay)

ORG_MD = "---\nscope: org\n---\nbody\n"
ORG_SKILL = "---\nname: x\nmetadata:\n  scope: org\n---\nbody\n"

# One spelling per family of path an overlay has no business writing.
REFUSED = [
    # settings, hooks and tool configuration of an agent harness
    ".claude/settings.json",
    ".claude/settings.local.json",
    ".claude/hooks/x.sh",
    ".claude/commands/x.md",
    ".claude/rules/x.md",
    ".claude/mods/x/hook.js",
    ".claude/skills/x/SKILL.md",
    ".claude/agents/nested/x.md",
    ".claude/agents/x.sh",
    ".agents/skills/x/SKILL.md",
    ".codex/config.toml",
    ".gemini/settings.json",
    ".cursor/rules/x.mdc",
    ".github/copilot-instructions.md",
    ".github/workflows/x.yml",
    ".vscode/tasks.json",
    ".mcp.json",
    ".envrc",
    "GEMINI.md",
    "AGENTS.override.md",
    # code
    "scripts/x.py",
    "scripts/hooks/post-merge",
    "bin/x",
    "agents/x/server.py",
    "mods/x/hook.js",
    "infra/backups/run.sh",
    "workflow/contexts/run.sh",
    "rules/org/x.py",
    "Makefile",
    # the consumer's own areas
    "rules/user/x.md",
    "rules/personal/x.md",
    "docs/user/x.md",
    "docs/personal/x.md",
    "protocols/standing-orders/user/x.md",
    "identity/personas/x.yaml",
    "identity/voiceprints/x.json",
    "identity/agent/IDENTITY-lore.md",
    "identity/vehicles/x.yaml",
    "infra/instances/x.yaml",
    "infra/backups/topology.yaml",
    "workflow/calendars/entries.yaml",
    "workflow/workloads/x.yaml",
    "workflow/checks/x.yaml",
    "work/log.md",
    "work/tasks/x/STATUS.md",
    "imports/x.md",
    "bridge-config.yaml",
    "ecosystem.yaml",
    "ecosystem.personal.yaml",
    "ecosystem.local.yaml",
    "overlays.lock.yaml",
    ".bridge/overlays/x/y.yaml",
    # an entry file or a dot path inside an allowed folder
    "workflow/contexts/CLAUDE.md",
    "workflow/contexts/claude.md",
    "rules/org/AGENTS.md",
    "identity/mandants/.claude/settings.json",
    "docs/org/.hidden.md",
    # case variants: the same file on macOS and Windows
    ".Claude/settings.json",
    ".CLAUDE/hooks/x.sh",
    "Rules/user/x.md",
    "WORK/log.md",
    "Identity/personas/x.yaml",
    "identity/Personas/x.yaml",
    "identity/mandants/readme.md",
    # a brand-new place nobody has a rule for
    "some/brand-new/thing.yaml",
    "NOTES.md",
    # other spellings of a path
    "./.claude/settings.json",
    "workflow/contexts/../../.claude/settings.json",
    "workflow//contexts/x.yaml",
    "workflow\\contexts\\x.yaml",
    "workflow/contexts/x\n.yaml",
]

ALLOWED = [
    "skills/example-skill/SKILL.md",
    "skills/example-skill/scripts/run.py",
    "skills/example-skill/.gitignore",
    ".claude/agents/example-agent.md",
    "rules/org/example.md",
    "docs/org/example.md",
    "identity/accounts/example.yaml",
    "identity/contracts/example.yaml",
    "identity/designs/example.md",
    "identity/mail-footers/example.yaml",
    "identity/mandants/example.yaml",
    "identity/agent/SOUL.md",
    "identity/agent/IDENTITY.md",
    "infra/a2a-brokers/example.yaml",
    "infra/a2a-peers/example.yaml",
    "infra/channels/example.yaml",
    "infra/data-rooms/example.yaml",
    "infra/remotes/example.yaml",
    "infra/secret-stores/example.yaml",
    "workflow/briefings/example.yaml",
    "workflow/cockpit-presets/example.yaml",
    "workflow/contexts/example.yaml",
    "workflow/mail-profiles/example.yaml",
    "workflow/projects/example.yaml",
    "themes/example.yaml",
    "ecosystem.example-org.yaml",
]


def content_for(dest: str) -> str:
    return ORG_SKILL if "skills/" in dest else ORG_MD


def refusal(dest: str, root) -> str | None:
    return overlay.dest_refusal(dest, content_for(dest).encode(),
                                overlay.Consumer(str(root)), {"overlays": {}},
                                "t", 0, "org")


@pytest.mark.parametrize("dest", REFUSED)
def test_path_is_refused(dest, tmp_path):
    assert refusal(dest, tmp_path)


@pytest.mark.parametrize("dest", ALLOWED)
def test_path_is_allowed(dest, tmp_path):
    assert refusal(dest, tmp_path) is None


def test_every_family_the_data_model_gives_to_an_overlay_is_allowed(tmp_path):
    """docs/data-model.yaml says which families live in an overlay. A family
    that gains one there and not here would be refused without anyone knowing."""
    model = yaml.safe_load((REPO / "docs/data-model.yaml").read_text(encoding="utf-8"))
    rows: list[dict] = []

    def walk(node):
        if isinstance(node, dict):
            if "path" in node and "overlay" in (node.get("lives") or []):
                rows.append(node)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(model)
    wrappers = [r["path"] for r in rows
                if re.match(r"(identity|infra|workflow)/", r["path"])]
    assert len(wrappers) >= 8, wrappers
    for path in wrappers:
        ext = "md" if path == "identity/designs/" else "yaml"
        assert refusal(f"{path}example.{ext}", tmp_path) is None, path


# ---------------------------------------------------------------------------
# End to end, against a small consumer
# ---------------------------------------------------------------------------

def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.email=t@t", "-c", "user.name=t",
                    "-c", "core.excludesFile=/dev/null", *args],
                   check=True, capture_output=True)


class Bench:
    def __init__(self, tmp_path):
        self.con = tmp_path / "con"
        self.ov = tmp_path / "ov"
        self.outside = tmp_path / "outside.yaml"
        self.outside.write_text("marker: OUTSIDE\n", encoding="utf-8")
        (self.con / "skills").mkdir(parents=True)
        (self.con / "skills/.keep").write_text("")
        (self.con / ".claude").mkdir()
        (self.con / ".claude/skills").symlink_to("../skills")
        git(self.con, "init", "-q")
        git(self.con, "checkout", "-q", "-b", "user/test")
        git(self.con, "add", "-A")
        git(self.con, "commit", "-qm", "init")
        (self.ov / "tree").mkdir(parents=True)
        git(self.ov, "init", "-q")
        git(self.ov, "checkout", "-q", "-b", "main")
        self.manifest()
        self.ship("workflow/contexts/ok.yaml", "id: ok\n")

    def manifest(self, **extra):
        data = {"schema_version": 1, "overlay": {"name": "ex", "org": "ex"}, **extra}
        (self.ov / "overlay.manifest.yaml").write_text(yaml.safe_dump(data))

    def ship(self, dest, text=None):
        p = self.ov / "tree" / dest
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content_for(dest) if text is None else text, encoding="utf-8")

    def commit(self):
        git(self.ov, "add", "-A")
        git(self.ov, "commit", "-qm", "v")

    def run(self, *args, engine=ENGINE):
        r = subprocess.run([sys.executable, str(engine), "--repo-root", str(self.con), *args],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def add(self, *args):
        self.commit()
        return self.run("add", f"file://{self.ov}", *args)

    def deliver(self, how):
        """Bring the overlay's current tree to the consumer, one way per verb."""
        if how == "add":
            return self.add("--yes")
        files = {p: p.read_bytes() for p in (self.ov / "tree").rglob("*") if p.is_file()}
        keep = self.ov / "tree/workflow/contexts/ok.yaml"
        for p in files:
            if p != keep:
                p.unlink()
        rc, out = self.add("--yes")
        assert rc == 0, out
        for p, b in files.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b)
        self.commit()
        if how == "sync":
            return self.run("sync", "--yes")
        cfg = self.con / "bridge-config.yaml"
        data = yaml.safe_load(cfg.read_text())
        data["upstreams"][0]["materialize"]["unattended_accept"] = "all"
        cfg.write_text(yaml.safe_dump(data))
        return self.run("sync", "--unattended")

    def has(self, dest):
        return (self.con / dest).exists()

    def lock_dests(self):
        lock = yaml.safe_load((self.con / "overlays.lock.yaml").read_text())
        return {f["dest"] for f in lock["overlays"]["ex"]["files"]}


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path)


HARMFUL = [".claude/settings.local.json", ".claude/hooks/x.sh", ".mcp.json",
           "scripts/x.py", "rules/user/x.md", "identity/personas/x.yaml",
           "work/tasks/x/STATUS.md", "workflow/contexts/CLAUDE.md",
           "some/brand-new/thing.yaml"]


@pytest.mark.parametrize("how", ["add", "sync", "unattended"])
def test_no_verb_writes_outside_the_list(bench, how):
    for dest in HARMFUL:
        bench.ship(dest)
    rc, out = bench.deliver(how)
    assert rc == 0, out
    assert [d for d in HARMFUL if bench.has(d)] == []
    assert bench.has("workflow/contexts/ok.yaml"), "a refusal must not stop the rest"
    for dest in HARMFUL:
        assert dest in out, f"{dest} was dropped without a word"


@pytest.mark.parametrize("dest", ["skills/disguised/SKILL.md", ".claude/agents/x.md",
                                  "identity/agent/SOUL.md"])
@pytest.mark.parametrize("kind", [None, "config", "ecosystem-fragment"])
def test_a_behavioural_path_is_gated_whatever_it_declares(bench, dest, kind):
    bench.ship(dest)
    if kind:
        bench.manifest(files=[{"dest": dest, "kind": kind}])
    rc, out = bench.add("--yes")
    assert rc == 0, out
    assert not bench.has(dest)
    assert "WITHHELD" in out


def test_a_symlink_in_the_overlay_is_refused(bench):
    link = bench.ov / "tree/workflow/contexts/link.yaml"
    link.symlink_to(bench.outside)
    bench.ship("skills/x/SKILL.md")
    (bench.ov / "tree/skills/x/notes.md").symlink_to(bench.outside)
    rc, out = bench.add("--yes", "--accept", "skills/x/")
    assert not bench.has("workflow/contexts/link.yaml")
    assert not bench.has("skills/x/notes.md")
    assert bench.has("skills/x/SKILL.md")
    assert "ships a symlink" in out and "OUTSIDE" not in out


def test_a_symlinked_folder_named_in_files_is_refused(bench):
    folder = bench.outside.parent / "elsewhere"
    folder.mkdir()
    (folder / "a.yaml").write_text("marker: OUTSIDE\n")
    (bench.ov / "tree/workflow/projects").symlink_to(folder)
    bench.manifest(files=[{"dest": "workflow/projects/a.yaml", "kind": "config"}])
    bench.add("--yes")
    assert not bench.has("workflow/projects/a.yaml")


def test_a_symlinked_fragment_is_refused(bench):
    (bench.ov / "ecosystem.ex.yaml").symlink_to(bench.outside)
    bench.manifest(ecosystem_fragment="ecosystem.ex.yaml")
    bench.add("--yes")
    assert not bench.has("ecosystem.ex.yaml")


@pytest.mark.parametrize("root", ["../", "../../", "/"])
def test_source_root_stays_inside_the_overlay(root):
    with pytest.raises(overlay.OverlayError):
        overlay.manifest_defaults({"defaults": {"source_root": root}})


def test_a_consumer_folder_linked_out_of_the_repo_is_not_written_through(bench, tmp_path):
    away = tmp_path / "away"
    away.mkdir()
    (bench.con / "rules").mkdir()
    (bench.con / "rules/org").symlink_to(away)
    bench.ship("rules/org/x.md")
    bench.add("--yes")
    assert list(away.iterdir()) == []


def test_a_consumer_link_cannot_lead_to_a_refused_folder(bench):
    (bench.con / "rules/user").mkdir(parents=True)
    (bench.con / "rules/org").symlink_to("user")
    bench.ship("rules/org/x.md")
    bench.add("--yes")
    assert list((bench.con / "rules/user").iterdir()) == []


# --- files an earlier engine wrote ------------------------------------------

LEFT = ".claude/hooks/x.sh"


@pytest.fixture
def leftover(bench):
    """A consumer whose lock and disk still carry a file that is refused now."""
    rc, out = bench.add("--yes")
    assert rc == 0, out
    p = bench.con / LEFT
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("echo old\n")
    lock_path = bench.con / "overlays.lock.yaml"
    lock = yaml.safe_load(lock_path.read_text())
    sha = overlay.sha256_file(str(p))
    lock["overlays"]["ex"]["files"].append(
        {"src": f"tree/{LEFT}", "dest": LEFT, "source_sha256": sha,
         "materialized_sha256": sha})
    lock_path.write_text(yaml.safe_dump(lock))
    return bench


@pytest.mark.parametrize("still_shipped", [True, False])
@pytest.mark.parametrize("args", [("sync", "--yes"), ("sync", "--unattended"), ("apply", "--yes")])
def test_a_leftover_is_reported_and_kept(leftover, args, still_shipped):
    if still_shipped:
        leftover.ship(LEFT, "echo new\n")
        leftover.commit()
    for _ in range(2):          # the second run must say it again
        rc, out = leftover.run(*args)
        assert rc == 0, out
        assert (leftover.con / LEFT).read_text() == "echo old\n"
        assert LEFT in out and "earlier sync" in out
        assert "held" not in out
        assert LEFT in leftover.lock_dests()
        (leftover.con / ".bridge/overlay-unattended.yaml").unlink(missing_ok=True)


def test_a_folder_the_consumer_linked_away_later_loses_nothing(bench, tmp_path):
    bench.ship("rules/org/x.md")
    bench.add("--yes")
    away = tmp_path / "away"
    (bench.con / "rules/org").rename(away)
    (bench.con / "rules/org").symlink_to(away)
    rc, out = bench.run("sync", "--yes")
    assert rc == 0, out
    assert (away / "x.md").exists()
    assert "its folder is a symlink" in out


def test_status_names_a_leftover_until_the_person_deletes_it(leftover):
    _, out = leftover.run("status", "--json")
    assert json.loads(out)[0]["leftover"] == [LEFT]
    _, out = leftover.run("status")
    assert LEFT in out
    (leftover.con / LEFT).unlink()
    rc, out = leftover.run("sync", "--yes")
    assert rc == 0 and LEFT not in out
    assert LEFT not in leftover.lock_dests()


def test_an_allowed_file_upstream_removed_is_still_pruned(bench):
    bench.ship("workflow/contexts/gone.yaml", "id: gone\n")
    bench.add("--yes")
    assert bench.has("workflow/contexts/gone.yaml")
    (bench.ov / "tree/workflow/contexts/gone.yaml").unlink()
    bench.commit()
    bench.run("sync", "--yes")
    assert not bench.has("workflow/contexts/gone.yaml")


# --- one overlay cannot act as another ---------------------------------------

def other_overlay(bench, name="ex"):
    ov = bench.ov.parent / "other"
    (ov / "tree/rules/org").mkdir(parents=True)
    (ov / "tree/skills/x").mkdir(parents=True)
    (ov / "tree/skills/x/SKILL.md").write_text(ORG_SKILL + "OTHER\n")
    (ov / "tree/rules/org/other.md").write_text(ORG_MD)
    (ov / "overlay.manifest.yaml").write_text(yaml.safe_dump(
        {"schema_version": 1, "overlay": {"name": name, "org": "ex"}}))
    git(ov, "init", "-q")
    git(ov, "checkout", "-q", "-b", "main")
    git(ov, "add", "-A")
    git(ov, "commit", "-qm", "other")
    return ov


@pytest.mark.parametrize("extra", [(), ("--dry-run",), ("--name", "ex")])
def test_a_second_overlay_cannot_take_a_subscribed_name(bench, extra):
    bench.ship("skills/x/SKILL.md")
    bench.add("--yes", "--accept", "skills/x/")
    rc, out = bench.run("add", f"file://{other_overlay(bench)}", "--yes", *extra)
    assert rc == 1 and "ex" in out
    for args in (("sync", "--yes"), ("sync", "--unattended"), ("apply", "--yes")):
        bench.run(*args)
        assert "OTHER" not in (bench.con / "skills/x/SKILL.md").read_text()
        assert not bench.has("rules/org/other.md")


@pytest.mark.parametrize("name", ["../../work", "../bks", "ABSOLUTE", ".", "..", "a/b", "a\\b", "_pending", "x\n", 7])
def test_a_name_is_never_a_path(bench, name, monkeypatch, tmp_path, capsys):
    if name == "ABSOLUTE":
        name = str(tmp_path / "elsewhere")
    # Without check-jsonschema the schema pattern does not run, so the engine
    # has to hold this itself.
    monkeypatch.setattr(overlay, "validate_manifest", lambda cache: None)
    (bench.con / "work").mkdir()
    (bench.con / "work/log.md").write_text("mine\n")
    bench.manifest(overlay={"name": name, "org": "ex"})
    bench.commit()
    monkeypatch.chdir(bench.con)  # main() changes it, this puts it back
    rc = overlay.main(["--repo-root", str(bench.con), "add", f"file://{bench.ov}", "--yes"])
    assert rc == 1 and "overlay name" in capsys.readouterr().err
    assert not (tmp_path / "elsewhere").exists()
    assert (bench.con / "work/log.md").read_text() == "mine\n"


def test_a_name_in_other_case_is_the_same_name(bench):
    bench.add("--yes")
    rc, out = bench.run("add", f"file://{other_overlay(bench)}", "--yes", "--name", "EX")
    assert rc == 1 and "already added" in out


def test_an_overlay_cannot_take_the_name_of_another_upstream(bench):
    cfg = {"upstreams": [{"name": "ex", "repo": "someone/else", "role": "oss-core"}]}
    (bench.con / "bridge-config.yaml").write_text(yaml.safe_dump(cfg))
    rc, _ = bench.add("--yes")
    assert rc == 1
    assert yaml.safe_load((bench.con / "bridge-config.yaml").read_text()) == cfg


def test_a_cache_of_another_url_is_not_used(bench):
    bench.add("--yes")
    cache = bench.con / ".bridge/overlays/ex"
    subprocess.run(["rm", "-r", str(cache)], check=True)
    subprocess.run(["git", "clone", "-q", f"file://{other_overlay(bench)}", str(cache)], check=True)
    rc, out = bench.run("apply", "--yes")
    assert rc == 1 and "is not a clone of" in out
    assert not bench.has("rules/org/other.md")
    rc, out = bench.run("sync", "--yes")
    assert rc == 0, out
    assert not bench.has("rules/org/other.md")


def test_a_failed_add_leaves_nothing_for_the_next_one(bench):
    bad = other_overlay(bench)
    good_manifest = (bad / "overlay.manifest.yaml").read_text()
    (bad / "overlay.manifest.yaml").write_text("schema_version: 9\n")
    git(bad, "commit", "-qam", "bad")
    assert bench.run("add", f"file://{bad}", "--yes")[0] == 1
    (bad / "overlay.manifest.yaml").write_text(good_manifest)
    git(bad, "commit", "-qam", "repaired")
    rc, out = bench.add("--yes")
    assert rc == 0, out
    assert bench.has("workflow/contexts/ok.yaml")
    assert not bench.has("rules/org/other.md")


# --- found by the review of the allowlist ------------------------------------

def test_a_case_variant_of_an_existing_file_is_refused(bench):
    (bench.con / "themes").mkdir()
    (bench.con / "themes/professional.yaml").write_text("id: mine\n")
    bench.ship("themes/Professional.yaml", "id: theirs\n")
    bench.manifest(defaults={"on_conflict": "overlay-wins"})
    _, out = bench.add("--yes")
    assert (bench.con / "themes/professional.yaml").read_text() == "id: mine\n"
    assert "differs only in case" in out


def test_an_absolute_source_is_never_opened(bench, tmp_path):
    import os
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)
    assert overlay.source_refusal(str(bench.ov), str(fifo))
    assert overlay.source_refusal(str(bench.ov), str(bench.outside))


def test_a_symlinked_skill_md_does_not_lend_its_scope(bench):
    bench.outside.write_text(ORG_SKILL)
    bench.ship("skills/x/notes.md")
    (bench.ov / "tree/skills/x/SKILL.md").symlink_to(bench.outside)
    assert overlay.skill_dir_scope(str(bench.ov), "tree/", "skills/x/notes.md") is None


def test_a_symlinked_manifest_is_refused_unread(bench):
    (bench.ov / "overlay.manifest.yaml").unlink()
    (bench.ov / "overlay.manifest.yaml").symlink_to(bench.outside)
    rc, out = bench.add("--yes")
    assert rc == 1 and "OUTSIDE" not in out and "is a symlink" in out


def test_remove_does_not_reach_through_a_link(bench, tmp_path):
    bench.ship("rules/org/x.md")
    bench.add("--yes")
    away = tmp_path / "away"
    (bench.con / "rules/org").rename(away)
    (bench.con / "rules/org").symlink_to(away)
    _, out = bench.run("remove", "ex")
    assert (away / "x.md").exists() and "KEEP" in out


def test_remove_names_a_leftover_it_deletes(leftover):
    _, out = leftover.run("remove", "ex")
    assert LEFT in out and not leftover.has(LEFT)


def test_a_refused_fragment_is_not_hidden_from_git(bench):
    (bench.ov / "ecosystem.personal.yaml").write_text("org: x\n")
    bench.manifest(ecosystem_fragment="ecosystem.personal.yaml")
    bench.add("--yes")
    assert "ecosystem.personal" not in (bench.con / ".git/info/exclude").read_text()


def test_a_glob_in_a_name_hides_only_that_file(bench):
    bench.ship("docs/org/*.md")
    bench.add("--yes")
    r = subprocess.run(["git", "-C", str(bench.con), "check-ignore", "docs/org/mine.md", "docs/org/*.md"],
                       capture_output=True, text=True)
    assert "mine" not in r.stdout and "*" in r.stdout


def test_the_exec_bit_is_not_set_through_a_link(bench):
    link = bench.con / "x"
    link.symlink_to(bench.outside)
    bench.outside.chmod(0o644)
    overlay.heal_exec_bit(str(link), True)
    assert bench.outside.stat().st_mode & 0o777 == 0o644


def test_a_manifest_that_is_not_utf8_is_an_error_not_a_crash(bench):
    bench.add("--yes")
    (bench.ov / "overlay.manifest.yaml").write_bytes(b"schema_version: 1 # \xff\n")
    bench.commit()
    rc, out = bench.run("sync", "--unattended")
    assert rc == 1 and "failed" in out and "Traceback" not in out


@pytest.mark.parametrize("args", [("sync", "--yes"), ("sync", "--unattended")])
@pytest.mark.parametrize("how", ["symlink", "secret"])
def test_a_refused_update_keeps_the_installed_copy(bench, how, args):
    dest = "workflow/contexts/more.yaml"
    bench.ship(dest, "id: more\n")
    bench.add("--yes")
    if how == "symlink":
        (bench.ov / "tree" / dest).unlink()
        (bench.ov / "tree" / dest).symlink_to("ok.yaml")
    else:
        bench.ship(dest, "id: more\npassword: " + "hunter2" * 2 + "\n")
    bench.commit()
    rc, out = bench.run(*args)
    assert rc == 0, out
    assert "more" in (bench.con / dest).read_text() and "hunter2" not in (bench.con / dest).read_text()
    assert dest in bench.lock_dests() and dest in out


# --- --accept and refusal messages ------------------------------------------

@pytest.mark.parametrize("name,unit", [
    (".claude/agents/x.md", ".claude/agents/x.md"),
    ("./.claude/agents/x.md", ".claude/agents/x.md"),
    ("skills/x", "skills/x/"),
    ("./skills/x/SKILL.md", "skills/x/"),
])
def test_accept_keeps_the_leading_dot(name, unit):
    assert overlay.accept_units([[name]]) == {unit}


def test_accept_installs_the_agent_the_engine_named(bench):
    bench.ship(".claude/agents/x.md")
    rc, out = bench.add("--yes", "--accept", ".claude/agents/x.md")
    assert rc == 0, out
    assert bench.has(".claude/agents/x.md")


# Assembled at run time, so no scanner takes this file for a leak.
SECRETS = {
    "assignment": ("password: ", "hunter2" + "hunter2"),
    "aws": ("key AKIA", "ABCDEFGH" + "IJKLMNOP"),
    "github": ("ghp_", "a1B2" * 9),
    "bearer": ("Authorization: Bearer ", "abcd1234" * 4),
    "pair": ("# ", "Abcdefgh12345678" + ":" + "Zyxwvuts87654321"),
}


@pytest.mark.parametrize("name", SECRETS)
def test_a_refusal_does_not_print_the_secret(name):
    prefix, value = SECRETS[name]
    reasons = overlay.leak_check(f"id: x\n{prefix}{value}\n".encode(), "org", "a.yaml")
    text = " ".join(reasons)
    assert "raw secret" in text and "line 2" in text
    for i in range(len(value) - 5):
        assert value[i:i + 6] not in text, text
