#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The data rooms (infra/data-rooms/): the schema, the reader and the list for programs.

The reader does not run the schema, so both get the same entries here: what one refuses the other must
refuse, or a tile would open an address the check in CI rejects.

Run: python3 -m pytest scripts/tests/test_data_rooms.py -q
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
jsonschema = pytest.importorskip("jsonschema")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from lib import data_rooms  # noqa: E402

FAMILY = ROOT / "infra" / "data-rooms"


def good(**over) -> dict:
    return {"name": "team", "scope": "org", "title": "Team pages", "url": "https://pages.example.org", "audience": "team",
            "sign_in": ["sso"], **over}


def schema_ok(entry) -> bool:
    schema = yaml.safe_load((FAMILY / "_schema.yaml").read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema).is_valid(entry)


def write(root: Path, name: str, data) -> None:
    folder = root / "infra" / "data-rooms"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(data if isinstance(data, str) else yaml.safe_dump(data), encoding="utf-8")


def test_the_template_is_valid_and_never_a_room():
    assert schema_ok(yaml.safe_load((FAMILY / "_template.yaml").read_text(encoding="utf-8")))
    assert "example-room" not in [r["id"] for r in data_rooms.read(ROOT)["rooms"]]


@pytest.mark.parametrize("over", [{}, {"url": "https://data.example.org/a1b2c3/"}, {"url": "https://data.example.org:8443/x"},
                                  {"status": "planned"}, {"scope": "private"}, {"sign_in": []},
                                  {"items": {"skill": "pages", "api": "https://api.example.org/v1", "auth": "sso"}},
                                  {"skill": "pages", "items": {"api": "https://api.example.org", "auth": "keychain://team-pages"}}])
def test_schema_and_reader_take_the_same(tmp_path, over):
    write(tmp_path, "team.yaml", good(**over))
    assert schema_ok(good(**over))
    found = data_rooms.read(tmp_path)
    assert [r["id"] for r in found["rooms"]] == ["team"] and not found["warnings"]


@pytest.mark.parametrize("over", [
    {"url": "http://pages.example.org"}, {"url": "javascript:alert(1)"}, {"url": "https://user:pw@pages.example.org"},
    {"url": "https://pages.example.org/s?token=x"}, {"url": "https://pages.example.org/#x"}, {"url": "https://pages.example.org\\@evil.example"},
    {"url": "https://pages.example.org/a b"}, {"url": "https://localhost"}, {"url": None}, {"title": ""}, {"title": "x" * 61},
    {"scope": "core"}, {"scope": None}, {"audience": "everyone"}, {"status": "off"}, {"sign_in": ["magic"]}, {"sign_in": "sso"},
    *({"skill": "pages", "items": x} for x in (
        "x", {}, {"api": "https://api.example.org"}, {"api": "http://api.example.org", "auth": "sso"},
        {"api": "https://api.example.org/?key=1", "auth": "sso"}, {"api": "https://api.example.org", "auth": "Bearer abc123"},
        {"api": "https://api.example.org", "auth": "s3cretvalue"}, {"api": "https://api.example.org", "auth": "sso", "skill": "../x"},
        {"api": "https://api.example.org", "auth": "sso", "token": "x"})),
    {"items": {"api": "https://api.example.org", "auth": "sso"}},
])
def test_schema_and_reader_refuse_the_same(tmp_path, over):
    write(tmp_path, "team.yaml", good(**over))
    assert not schema_ok(good(**over))
    found = data_rooms.read(tmp_path)
    assert found["rooms"] == [] and found["warnings"][0].startswith("team.yaml: ")


@pytest.mark.parametrize("extra", ["members", "token", "share_link"])
def test_the_schema_has_no_place_for_members_or_secrets(extra):
    assert not schema_ok(good(**{extra: "x"}))


def test_a_room_is_asked_only_where_it_is_active_and_its_skill_can(tmp_path):
    items = {"skill": "pages", "api": "https://api.example.org/v1", "auth": "keychain://team-pages"}
    write(tmp_path, "team.yaml", good(items=items))
    room = data_rooms.read(tmp_path)["rooms"][0]
    assert data_rooms.items_argv(tmp_path, room) is None
    script = tmp_path / "skills" / "pages" / "scripts" / "cockpit_items.py"
    script.parent.mkdir(parents=True)
    script.write_text("", encoding="utf-8")
    assert data_rooms.items_argv(tmp_path, room) == [
        "python3", "skills/pages/scripts/cockpit_items.py", "--base", "https://api.example.org/v1",
        "--view", "https://pages.example.org", "--auth", "keychain://team-pages"]
    assert data_rooms.items_argv(tmp_path, {**room, "status": "planned"}) is None
    assert data_rooms.items_argv(tmp_path, {**room, "items": None}) is None


def test_one_bad_file_does_not_hide_the_others(tmp_path):
    write(tmp_path, "team.yaml", good())
    write(tmp_path, "broken.yaml", "a: [")
    write(tmp_path, "list.yaml", "- x\n")
    write(tmp_path, "other.yaml", good())                     # its name is not the filename
    write(tmp_path, "old.yaml", good(name="old", status="retired"))
    write(tmp_path, "a.yaml", good(name="a", title="archive"))
    found = data_rooms.read(tmp_path)
    assert [r["id"] for r in found["rooms"]] == ["a", "team"]
    assert sorted(w.split(":")[0] for w in found["warnings"]) == ["broken.yaml", "list.yaml", "other.yaml"]


def test_no_folder_is_no_room(tmp_path):
    assert data_rooms.read(tmp_path) == {"rooms": [], "warnings": []}


def test_the_list_for_programs(tmp_path):
    write(tmp_path, "team.yaml", good(title="Räume"))
    run = lambda: subprocess.run([sys.executable, str(ROOT / "scripts/data-rooms.py"), "--root", str(tmp_path), "list", "--json"],  # noqa: E731
                                 capture_output=True, text=True, encoding="utf-8")
    done = run()
    out = json.loads(done.stdout)
    assert done.returncode == 0 and (out["format"], out["version"]) == ("open-bridge/data-rooms", 1)
    assert out["rooms"][0]["title"] == "Räume" and out["rooms"][0]["host"] == "pages.example.org"
    write(tmp_path, "bad.yaml", "x: 1\n")
    done = run()
    assert done.returncode == 1 and "bad.yaml" in done.stderr and json.loads(done.stdout)["rooms"]


def catalog(root: Path) -> dict:
    return json.loads((root / data_rooms.CATALOG).read_text(encoding="utf-8"))


def test_the_catalog_holds_what_a_click_may_open_and_nothing_else(tmp_path):
    write(tmp_path, "team.yaml", good(title="Räume", skill="pages", repo="acme/pages"))
    write(tmp_path, "later.yaml", good(name="later", status="planned"))
    write(tmp_path, "old.yaml", good(name="old", status="retired"))
    write(tmp_path, "bad.yaml", good(name="bad", url="http://pages.example.org"))
    assert data_rooms.write_catalog(tmp_path) is True
    assert catalog(tmp_path) == {"format": "open-bridge/desktop-catalog", "version": 1, "data_rooms": [
        {"id": "team", "title": "Räume", "summary": None, "url": "https://pages.example.org"}]}


def test_the_same_rooms_do_not_touch_the_catalog(tmp_path):
    write(tmp_path, "team.yaml", good())
    assert data_rooms.write_catalog(tmp_path) is True
    before = (tmp_path / data_rooms.CATALOG).stat()
    assert data_rooms.write_catalog(tmp_path) is False
    after = (tmp_path / data_rooms.CATALOG).stat()
    assert (before.st_ino, before.st_mtime_ns) == (after.st_ino, after.st_mtime_ns)


def test_no_room_makes_no_catalog_but_empties_one_that_stands(tmp_path):
    assert data_rooms.write_catalog(tmp_path) is False and not (tmp_path / ".bridge").exists()
    write(tmp_path, "team.yaml", good())
    data_rooms.write_catalog(tmp_path)
    (tmp_path / data_rooms.FOLDER / "team.yaml").unlink()
    assert data_rooms.write_catalog(tmp_path) is True and catalog(tmp_path)["data_rooms"] == []


def test_a_broken_catalog_is_written_anew_and_leaves_no_temp_file(tmp_path):
    write(tmp_path, "team.yaml", good())
    path = tmp_path / data_rooms.CATALOG
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\xff{")
    assert data_rooms.write_catalog(tmp_path) is True
    assert catalog(tmp_path)["data_rooms"] and [p.name for p in path.parent.iterdir()] == ["catalog.json"]


def test_a_catalog_that_cannot_be_written_is_a_reason_and_no_crash(tmp_path):
    write(tmp_path, "team.yaml", good())
    (tmp_path / ".bridge").write_text("a file in the way", encoding="utf-8")
    assert "not written" in data_rooms.refresh_catalog(tmp_path)


def test_the_catalog_verb(tmp_path):
    write(tmp_path, "team.yaml", good())
    run = lambda: subprocess.run([sys.executable, str(ROOT / "scripts/data-rooms.py"), "--root", str(tmp_path), "catalog"],  # noqa: E731
                                 capture_output=True, text=True, encoding="utf-8")
    first, second = run(), run()
    assert (first.returncode, second.returncode) == (0, 0)
    assert first.stdout.strip().endswith(": written") and second.stdout.strip().endswith(": nothing to change")
    assert catalog(tmp_path)["data_rooms"][0]["id"] == "team"


@pytest.mark.parametrize("argv, writes", [(["sync"], True), (["apply"], True), (["sync", "--dry-run"], False), (["status"], False)])
def test_an_overlay_run_that_writes_refreshes_the_catalog(tmp_path, monkeypatch, argv, writes):
    import importlib.util
    import os
    spec = importlib.util.spec_from_file_location("overlay_rooms", ROOT / "scripts" / "overlay.py")
    overlay = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(overlay)
    for name in ("cmd_sync", "cmd_apply", "cmd_status"):
        monkeypatch.setattr(overlay, name, lambda consumer, args: 0)
    write(tmp_path, "team.yaml", good())
    here = os.getcwd()
    try:
        assert overlay.main(["--repo-root", str(tmp_path), *argv]) == 0
    finally:
        os.chdir(here)
    assert (tmp_path / data_rooms.CATALOG).exists() is writes


@pytest.mark.skipif(sys.platform == "win32", reason="the hook is a shell script")
def test_a_commit_of_a_room_refreshes_the_catalog(tmp_path):
    import shutil
    git = lambda *a: subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.org", *a],  # noqa: E731
                                    capture_output=True, text=True)
    git("init", "-q", "-b", "user/t")
    (tmp_path / "scripts" / "lib").mkdir(parents=True)
    (tmp_path / "work").mkdir()
    (tmp_path / "bridge-config.yaml").write_text("work:\n  enabled: true\n", encoding="utf-8")
    shutil.copy(ROOT / "scripts/data-rooms.py", tmp_path / "scripts")
    for name in ("__init__.py", "data_rooms.py", "bridge-python.sh"):
        if (ROOT / "scripts/lib" / name).exists():
            shutil.copy(ROOT / "scripts/lib" / name, tmp_path / "scripts/lib")
    git("config", "core.hooksPath", str(ROOT / "scripts/hooks"))
    write(tmp_path, "team.yaml", good())
    git("add", "infra")
    done = git("commit", "-q", "-m", "room")
    assert done.returncode == 0, done.stderr
    assert catalog(tmp_path)["data_rooms"][0]["id"] == "team", done.stderr
