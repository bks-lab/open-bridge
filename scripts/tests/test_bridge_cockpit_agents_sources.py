# SPDX-License-Identifier: MIT
"""Which source an argv belongs to (scripts/lib/bridge_cockpit/agents.py source_prefix), and the address status prints."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from lib.bridge_cockpit import agents  # noqa: E402

PY, SCRIPT = "/usr/bin/python3", "/bridge/a2a_broker.py"
PLAIN, NAMED = (SCRIPT, ()), (SCRIPT, ("--broker", "demo-test"))


def test_a_script_listed_with_and_without_arguments_is_read_by_its_longest_match():
    # a script may stand in cockpit.a2a_sources and serve a named broker too; the set has no order
    for sources in ((PLAIN, NAMED), (NAMED, PLAIN)):
        for tail in (["peers", "--json"], ["card", "--json", "demo"]):
            assert agents.argv_ok([PY, SCRIPT, *tail], PY, "/bridge/a2a.py", sources)
            assert agents.argv_ok([PY, SCRIPT, "--broker", "demo-test", *tail], PY, "/bridge/a2a.py", sources)
        assert agents.source_prefix([PY, SCRIPT, "--broker", "demo-test", "peers", "--json"], sources) == 3


def test_a_broker_nobody_named_stays_refused():
    for sources in ((PLAIN, NAMED), (NAMED, PLAIN)):
        assert not agents.argv_ok([PY, SCRIPT, "--broker", "other", "peers", "--json"], PY, "/bridge/a2a.py", sources)


def test_status_names_the_plain_address_beside_a_name_of_its_own():
    spec = importlib.util.spec_from_file_location("bridge_cockpit_cli", ROOT / "scripts" / "bridge-cockpit.py")
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    assert cli.addresses(8797, "my-bridge") == "http://my-bridge.localhost:8797/ (also http://127.0.0.1:8797/)"
    assert cli.addresses(8797, None) == "http://127.0.0.1:8797/"
