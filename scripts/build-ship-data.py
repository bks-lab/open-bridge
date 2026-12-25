#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Collect what docs/ship.html shows: docs/assets/ship/data.js from this repo.

The page draws a Bridge as a ship cut open from above: every room is a folder, every
part in it a file. Nothing in data.js is typed by hand:
- folders and the references between them come from docs/data-model.yaml;
- what a session reads before its first answer comes from kernel/manifest.yaml;
- the tier of a file comes from classify_file() in scripts/categorize-commits.py;
- the cargo is the shipped invented example, examples/portfolio, and the org overlay
  beside it, examples/overlay-example.

    python3 scripts/build-ship-data.py --write    # collect again
    python3 scripts/build-ship-data.py --check    # exit 1 when the page links to a file that is gone

--check does not ask for a fresh copy after every edit: the page names the commit it was
collected from, and links each file to its current state on GitHub. It only fails when
such a link would lead nowhere.

The words about folders, files and fields are not collected. They live in English and
German in docs/assets/ship/texts.js, notes.js and explain.js; --write names what has
no words yet.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
SHIP = REPO / "docs" / "assets" / "ship"
OUT = SHIP / "data.js"
FIX = "python3 scripts/build-ship-data.py --write"
CARGO = (("examples/portfolio", "user"), ("examples/overlay-example/tree", "org"))
HEAD = "// Collected by scripts/build-ship-data.py --write. Do not edit by hand.\nexport default "
# Which folder a field points into, for the references inside the example files
POINTS = {
    "persona_ref": "identity/personas/", "persona": "identity/personas/", "mandant_ref": "identity/mandants/",
    "mandant": "identity/mandants/", "default_mandant": "identity/mandants/", "mandants": "identity/mandants/",
    "mandant_refs": "identity/mandants/", "context_ref": "workflow/contexts/", "notify_via": "infra/channels/",
    "host": "infra/remotes/", "machines": "infra/remotes/", "remote": "infra/remotes/", "remote_ref": "infra/remotes/",
    "boards": "workflow/projects/", "footer": "identity/mail-footers/", "mail_profile": "workflow/mail-profiles/",
}


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True, text=True).stdout.strip()


def collected_from() -> str:
    """The newest commit of main this tree contains. A commit of a feature branch is gone after a squash merge."""
    try:
        return git("merge-base", "HEAD", "origin/main")
    except subprocess.CalledProcessError:
        return git("rev-parse", "HEAD")


def router():
    """classify_file() reads a skill's scope relative to the working directory, so the caller stands in REPO."""
    spec = importlib.util.spec_from_file_location("ship_router", REPO / "scripts" / "categorize-commits.py")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(REPO / "scripts"))
    spec.loader.exec_module(module)
    return module


def front(path: Path) -> dict:
    match = re.match(r"---\n(.*?)\n---", path.read_text(encoding="utf-8"), re.S)
    return (yaml.safe_load(match.group(1)) or {}) if match else {}


def triggers(description: str) -> list[str]:
    """The words a skill answers to, from the 'Trigger: "a", "b"' part of its description."""
    _, found, rest = description.partition("Trigger")
    return re.findall(r'"([^"]+)"', rest)[:8] if found else []


def links(text: str, own: str, known: set[str]) -> list[dict]:
    """References inside one example file, each with its line and the word that carries it."""
    out: list[dict] = []
    key = None

    def add(line: int, word: str, to: str) -> None:
        if to in known and to != own and not any(o["line"] == line and o["to"] == to for o in out):
            out.append({"line": line, "word": word, "to": to})

    for n, raw in enumerate(text.splitlines()):
        body = raw.split(" #")[0]
        if body.lstrip().startswith("#"):
            continue
        for full in re.findall(r"(?:identity|infra|workflow)/[a-z0-9-]+/[a-z0-9-]+\.ya?ml", body):
            add(n, full, full)
        for field, value in re.findall(r"([a-z_]+):\s*(\[[^\]]*\]|[\"']?[\w-]+[\"']?)", body):
            for word in re.findall(r"[\w-]+", value) if field in POINTS else ():
                add(n, word, f"{POINTS[field]}{word}.yaml")
        opened = re.match(r"\s*([a-z_]+):\s*$", body)
        key = opened.group(1) if opened else key
        item = re.match(r"\s*-\s+([\w-]+)\s*$", body)
        if item and key in POINTS:
            add(n, item.group(1), f"{POINTS[key]}{item.group(1)}.yaml")
    return out


def collect() -> dict:
    tracked = [t for t in git("ls-files", "--cached", "--others", "--exclude-standard").splitlines() if (REPO / t).is_file()]
    model = yaml.safe_load((REPO / "docs/data-model.yaml").read_text(encoding="utf-8"))
    manifest = yaml.safe_load((REPO / "kernel/manifest.yaml").read_text(encoding="utf-8"))
    paths = [f["path"] for f in model["families"]]

    def family_of(rel: str) -> str | None:
        return max((p for p in paths if rel.startswith(p)), key=len, default=None)

    files: dict[str, dict] = {}

    def take(rel: str, src: str, family: str, tier: str) -> None:
        files[rel] = {"path": rel, "src": src, "family": family, "tier": tier, "text": (REPO / src).read_text(encoding="utf-8").rstrip()}

    for base, tier in CARGO:
        for src in tracked:
            rel = src.removeprefix(base + "/")
            if rel == src or rel.endswith((".sh", ".py")) or Path(rel).name.startswith("."):
                continue
            family = family_of(rel)
            if family or rel in ("bridge-config.yaml", "ecosystem.yaml"):
                take(rel, src, family or "", tier)

    core: dict[str, list[str]] = {p: [] for p in paths}
    for rel in tracked:
        family = family_of(rel)
        if family and family.startswith(("identity/", "infra/", "workflow/")) and router_module.classify_file(rel) == "core":
            core[family].append(rel)
            if Path(rel).name.startswith("_template"):
                take(rel, rel, family, "core")
    for f in files.values():
        f["links"] = [] if f["tier"] == "core" else links(f["text"], f["path"], set(files))

    edges = []
    for f in model["families"]:
        for ref in f["references"]:
            field, _, goal = ref.partition(" → ")
            hits = [p for p in paths if p in goal] or (["infra/secret-stores/"] if "secret store" in goal else [])
            edges += [{"from": f["path"], "to": h, "field": field} for h in hits if h != f["path"]]

    def names(folder: str, suffix: str = ".md") -> list[str]:
        return sorted(Path(t).stem for t in tracked if re.fullmatch(re.escape(folder) + r"[a-z][\w-]*" + re.escape(suffix), t))

    def order(name: str) -> dict:
        head = front(REPO / f"protocols/standing-orders/{name}.md")
        return {"name": name, "load": head.get("load") or "eager", "enforcement": head.get("enforcement")}

    skills = sorted(t.split("/")[1] for t in tracked if re.fullmatch(r"skills/[^/]+/SKILL\.md", t) and router_module.classify_file(t) == "core")
    probe = ("skills/briefing/SKILL.md", "identity/mandants/_template.yaml", "rules/push-guard.md", "rules/org/example-routing.md",
             "ecosystem.example-org.yaml", "identity/personas/sam-partner.yaml", "work/log.md", "notes/new-idea.md")
    base = collected_from()
    return {
        "commit": base[:9], "date": git("log", "-1", "--format=%cs", base),
        "families": [{k: f.get(k) for k in ("path", "skill", "guide")} | {"core": core[f["path"]]} for f in model["families"]],
        "edges": edges, "files": list(files.values()),
        "rules": names("rules/"), "orders": [order(n) for n in names("protocols/standing-orders/")],
        "agents": [a for a in names(".claude/agents/") if router_module.classify_file(f".claude/agents/{a}.md") == "core"],
        "trackers": names("trackers/"), "themes": names("themes/", ".yaml"),
        "mods": sorted({t.split("/")[1] for t in tracked if re.match(r"mods/[a-z][^/]*/", t)}),
        "skills": skills, "words": {s: triggers(str(front(REPO / f"skills/{s}/SKILL.md").get("description", ""))) for s in skills},
        "docs": sum(bool(re.fullmatch(r"docs/[\w-]+\.md", t)) for t in tracked),
        "scripts": sum(t.startswith("scripts/") and "/tests/" not in t for t in tracked),
        "examples": sorted({t.split("/")[1] for t in tracked if t.startswith("examples/") and t.count("/") > 1}),
        "start": [{"what": e.get("path") or e.get("glob") or e.get("command") or e.get("harness"), "read": e["read"], "reaches": e["reaches"]}
                  for e in manifest["entries"] if e["read"] in ("import", "harness", "start", "command") and e.get("expect") != "absent"],
        "tiers": [{"path": p, "tier": router_module.classify_file(p)} for p in probe],
    }


def linked(data: dict) -> list[str]:
    """Every address in this repo the page links to."""
    out = [f["src"] for f in data["files"]]
    for f in data["families"]:
        out += f["core"] + list(f["guide"] or []) + ([f"skills/{f['skill']}"] if f["skill"] in data["skills"] else [])
    out += [f"rules/{r}.md" for r in data["rules"]] + [f"skills/{s}/SKILL.md" for s in data["skills"]]
    out += [f"protocols/standing-orders/{o['name']}.md" for o in data["orders"]] + [f".claude/agents/{a}.md" for a in data["agents"]]
    out += [f"trackers/{t}.md" for t in data["trackers"]] + [f"themes/{t}.yaml" for t in data["themes"]]
    out += [f"mods/{m}" for m in data["mods"]] + [f"examples/{e}" for e in data["examples"]]
    return sorted(set(out))


def load() -> dict:
    return json.loads(OUT.read_text(encoding="utf-8").removeprefix(HEAD).rstrip().removesuffix(";"))


def wordless(data: dict) -> list[str]:
    """What the page has no words for yet: folders, rules, orders, skills, example files, keys."""
    words = "".join((SHIP / n).read_text(encoding="utf-8") for n in ("texts.js", "notes.js", "explain.js"))
    want = [f["path"] for f in data["families"]] + [f"rules/{r}" for r in data["rules"]] + [f"skills/{s}" for s in data["skills"]]
    want += [f"protocols/standing-orders/{o['name']}" for o in data["orders"]] + [f["path"] for f in data["files"] if f["tier"] != "core"]
    keys = {(f["family"], k) for f in data["files"] for k in top_keys(f)}
    return [w for w in want if f"'{w}'" not in words] + sorted(f"{family or 'top level'} {k}:" for family, k in keys if not re.search(rf"\b{k}: \[", words))


def top_keys(f: dict) -> list[str]:
    """The top-level keys of one shown file; of a Markdown file those of its front matter."""
    text = f["text"]
    if f["path"].endswith(".md"):
        match = re.match(r"(?:#.*\n)?---\n(.*?)\n---", text, re.S)
        text = match.group(1) if match else ""
    return re.findall(r"^([A-Za-z_]+):", text, re.M)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="collect again and write docs/assets/ship/data.js")
    mode.add_argument("--check", action="store_true", help="exit 1 when the page links to a file that is gone")
    args = parser.parse_args(argv)
    if args.write:
        global router_module
        os.chdir(REPO)
        router_module = router()
        data = collect()
        OUT.write_text(HEAD + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
        print(f"build-ship-data: {data['commit']}, {len(data['families'])} folders, {len(data['files'])} files, "
              f"{sum(len(f['links']) for f in data['files'])} references, {len(data['skills'])} skills")
        for w in wordless(data):
            print(f"  no words yet: {w}")
        return 0
    gone = [p for p in linked(load()) if not (REPO / p).exists()]
    for p in gone:
        print(f"docs/ship.html links to {p}, which is gone. Fix: {FIX}", file=sys.stderr)
    if not gone:
        print("build-ship-data: every file the ship page links to exists")
    return 1 if gone else 0


if __name__ == "__main__":
    raise SystemExit(main())
