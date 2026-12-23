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
                                  {"status": "planned"}, {"scope": "private"}, {"sign_in": []}])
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
])
def test_schema_and_reader_refuse_the_same(tmp_path, over):
    write(tmp_path, "team.yaml", good(**over))
    assert not schema_ok(good(**over))
    found = data_rooms.read(tmp_path)
    assert found["rooms"] == [] and found["warnings"][0].startswith("team.yaml: ")


@pytest.mark.parametrize("extra", ["members", "token", "share_link"])
def test_the_schema_has_no_place_for_members_or_secrets(extra):
    assert not schema_ok(good(**{extra: "x"}))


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
