# SPDX-License-Identifier: MIT
"""The sync block of work/templates/_schema.status.yaml names every tracker a task can track (github, ado, jira,
gitlab, linear), and each `issues` pattern takes exactly the ids that tracker's adapter writes in its rows."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = yaml.safe_load((ROOT / "work" / "templates" / "_schema.status.yaml").read_text(encoding="utf-8"))
SYNC = SCHEMA["$defs"]["SyncBlock"]["properties"]

IDS = {"jira": (["ACME-7", "OPS2-120"], ["acme-7", "ACME", "ACME-7a"]),
       "gitlab": (["example-org/app#12", "group/sub/project#3"], ["#12", "app#12", "example-org/app"]),
       "linear": (["ENG-42", "eng-7"], ["ENG", "ENG-", "#42"])}


@pytest.mark.parametrize("tracker", sorted(IDS))
def test_each_tracker_has_an_issues_list_with_the_adapters_id_form(tracker):
    issues = SYNC[tracker]["properties"]["issues"]
    assert issues["type"] == "array" and SYNC[tracker]["additionalProperties"] is False
    pattern = re.compile(issues["items"]["pattern"])
    good, bad = IDS[tracker]
    assert all(pattern.search(x) for x in good) and not any(pattern.search(x) for x in bad)


def test_bridge_only_names_every_tracker():
    text = SYNC["bridge_only"]["description"]
    assert all(t in text for t in ("github", "ado", "jira", "gitlab", "linear"))


def test_a_full_sync_block_validates_when_jsonschema_is_there():
    jsonschema = pytest.importorskip("jsonschema")
    block = {"bridge_only": False, "jira": {"issues": ["ACME-7"]}, "gitlab": {"issues": ["g/p#3"]},
             "linear": {"issues": ["ENG-42"]}}
    jsonschema.validate(block, {**SCHEMA["$defs"]["SyncBlock"], "$defs": SCHEMA["$defs"]})
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"bridge_only": False, "jira": {"issues": ["nope"]}},
                            {**SCHEMA["$defs"]["SyncBlock"], "$defs": SCHEMA["$defs"]})
