#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The A2A broker family (infra/a2a-brokers/): what its schema lets in and what it refuses.

A broker file says how this Bridge reaches peers THROUGH a relay (docs/a2a-brokers.md): the
address, the script that speaks it, this Bridge's name there and references to its identity.
The refusals matter more than the happy path: a raw secret, a credential that is not a
reference, plain http to a remote host or a client outside skills/ must fail in CI, not at
the first question.

Run: python3 -m pytest scripts/tests/test_a2a_brokers_schema.py -q
"""
from __future__ import annotations

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
jsonschema = pytest.importorskip("jsonschema")

ROOT = Path(__file__).resolve().parents[2]
FAMILY = ROOT / "infra" / "a2a-brokers"


def schema() -> dict:
    return yaml.safe_load((FAMILY / "_schema.yaml").read_text(encoding="utf-8"))


def errors(entry: dict) -> list[str]:
    validator = jsonschema.Draft202012Validator(schema())
    return [e.message for e in validator.iter_errors(entry)]


def good(**over) -> dict:
    entry = {
        "name": "team-test",
        "scope": "user",
        "summary": "The team's test broker",
        "url": "https://a2a-test.example.org",
        "client": "skills/team-a2a/scripts/team_broker.py",
        "bridge": "alex",
        "environment": "test",
        "credentials": {"client_id": "keychain://team-a2a-test/alex-client-id",
                        "client_secret": "keychain://team-a2a-test/alex-client-secret"},
        "peers": ["sam-a", "sam-b"],
    }
    entry.update(over)
    return entry


def test_a_complete_broker_entry_is_valid():
    assert errors(good()) == []


def test_the_template_is_a_valid_entry():
    entry = yaml.safe_load((FAMILY / "_template.yaml").read_text(encoding="utf-8"))
    assert errors(entry) == []


@pytest.mark.parametrize("missing", ["name", "scope", "url", "client"])
def test_the_fields_a_client_cannot_work_without_are_required(missing):
    entry = good()
    del entry[missing]
    assert errors(entry), f"{missing} must be required"


@pytest.mark.parametrize("raw", ["token", "secret", "password", "api_key", "client_secret_value"])
def test_a_raw_secret_at_the_top_is_refused(raw):
    assert errors(good(**{raw: "abc"}))


def test_a_credential_must_be_a_reference_never_a_value():
    assert errors(good(credentials={"client_id": "0123456789abcdef"}))
    assert errors(good(credentials={"client_secret": "keychain:/missing-slash"}))
    assert errors(good(credentials={"client_id": "env://TEAM_CLIENT_ID"})) == []


def test_only_https_or_loopback_http():
    assert errors(good(url="http://a2a.example.org"))
    assert errors(good(url="https://a2a.example.org/path"))
    assert errors(good(url="http://127.0.0.1:8787")) == []


def test_the_client_is_a_skill_script_and_nothing_else():
    for bad in ("scripts/x.py", "skills/../x.py", "/usr/bin/python3", "skills/a/scripts/x.sh"):
        assert errors(good(client=bad)), bad


def test_a_shared_entry_leaves_out_the_identity_and_labels_its_peers():
    # an org overlay ships what is the same for everyone; each member's client derives its own name and identity
    shared = {k: v for k, v in good(scope="org").items() if k not in ("bridge", "credentials")}
    shared["peers"] = [{"id": "sam-a", "summary": "Test bridge of Sam"}, "sam-b"]
    assert errors(shared) == []
    assert errors({**shared, "peers": [{"summary": "no id"}]})
    assert errors({**shared, "peers": [{"id": "sam-a", "token": "x"}]})


def test_scope_is_never_core():
    # a broker names this Bridge's identity at somebody's relay: user, or org when an overlay ships it
    assert errors(good(scope="core"))
    assert errors(good(scope="org")) == []


def test_names_are_short_lower_case_slugs():
    assert errors(good(name="Team Test"))
    assert errors(good(bridge="Alex"))
    assert errors(good(peers=["ok", "Not OK"]))


def test_environment_is_a_closed_list():
    assert errors(good(environment="staging-ish"))
    for env in ("prod", "test", "dev"):
        assert errors(good(environment=env)) == []
