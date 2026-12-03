"""A2A v1.0 AgentCard conformance for the Bridge-Agent runtime (hermetic).

Locks the wire-level shape A2A spec v1.0 requires, so a refactor or an SDK bump
can't silently regress it: transport lives in ``supported_interfaces[]`` (the
v1.0 mechanism that replaced a single top-level ``url``), each binding JSON-RPC,
and the card is served at the canonical ``/.well-known/agent-card.json`` (the
legacy ``/.well-known/agent.json`` alias is a PATH alias for clients that only know
the old URL — it serves the same v1.0 bytes, not the 0.3 dialect).

No network, no ``claude`` subprocess: build the card, serve it, and inspect the routes.

**Why some of these assert on served BYTES, not on the built object.** The card the SDK
serialises is not simply the card we built: without an explicit ``protocol_version`` on
the interface, the v0_3-compat layer emits the card in the LEGACY dialect (top-level
``protocolVersion: "0.3"`` + ``preferredTransport``, no version on the interface). That
difference is invisible in ``build_agent_card()``'s return value, so an object-only test
can never see it — and didn't: this suite claimed "v1.0 conformance" while every Bridge
agent served 0.3 to the world. A peer reads the bytes; so do we.
"""
from __future__ import annotations

import dataclasses

from a2a.utils import TransportProtocol
from a2a.utils.constants import PROTOCOL_VERSION_CURRENT
from starlette.testclient import TestClient

from _runtime.card import build_agent_card
from _runtime.config import load_agent_config
from _runtime.server import LEGACY_AGENT_CARD_PATH, build_app

WELL_KNOWN = "/.well-known/agent-card.json"


def _cfg():
    return load_agent_config("_template", environment="test")


def test_card_declares_v1_supported_interfaces():
    card = build_agent_card(_cfg())
    assert card.supported_interfaces, "v1.0 card must expose supported_interfaces[]"
    iface = card.supported_interfaces[0]
    assert iface.protocol_binding == TransportProtocol.JSONRPC
    assert iface.url.endswith("/")


def test_card_has_all_v1_required_fields():
    card = build_agent_card(_cfg())
    assert card.name and card.description and card.version
    assert card.capabilities.streaming is True
    # A2A 1.0.1 §4.4.1: input and output modes are media types (the spec's examples say "text/plain").
    assert card.default_input_modes == ["text/plain"]
    assert card.default_output_modes == ["text/plain"]
    # a2a-sdk 1.x cards are protobuf: skills is a repeated field, not a py list.
    assert len(card.skills) >= 1


def test_served_card_advertises_the_current_protocol_version():
    """The regression this whole file was supposed to prevent, and missed.

    A v1.0 client reads the protocol version off ``supportedInterfaces[]``. If we don't
    put it there, the compat layer serves the 0.3 dialect instead — and the peer either
    reads "0.3" or, if it only knows the v1.0 location, nothing at all. Both happened in
    production: every Bridge agent advertised 0.3, and a sibling agent that had moved to
    v1.0 became unreachable to its 0.3-only mesh clients.
    """
    client = TestClient(build_app(_cfg()))
    card = client.get(WELL_KNOWN).json()
    iface = card["supportedInterfaces"][0]
    assert iface["protocolVersion"] == PROTOCOL_VERSION_CURRENT
    assert iface["protocolBinding"] == "JSONRPC"


def test_served_card_is_not_the_v0_3_dialect():
    """The 0.3 dialect is recognisable by where it puts the interface descriptor.

    Asserted as its own case because the failure is silent: a 0.3-dialect card is still
    valid JSON, still 200s, still passes every object-level check above.
    """
    client = TestClient(build_app(_cfg()))
    card = client.get(WELL_KNOWN).json()
    assert card.get("protocolVersion") != "0.3", "served card fell back to the 0.3 dialect"


def test_legacy_card_path_is_a_path_alias_not_a_dialect_alias():
    """Both well-known paths serve the same v1.0 bytes.

    ``server.py`` hands the *same* card object to both ``create_agent_card_routes``
    calls and the SDK's serialisation is pure, so the two payloads are identical by
    construction. Asserted rather than assumed, because the docstring above and the
    docs both used to read as if the legacy path served a different, older card.
    """
    client = TestClient(build_app(_cfg()))
    modern = client.get(WELL_KNOWN)
    legacy = client.get(LEGACY_AGENT_CARD_PATH)
    assert modern.status_code == 200
    assert legacy.status_code == 200
    assert legacy.json() == modern.json()


def test_legacy_card_path_does_not_serve_the_v0_3_discovery_dialect():
    """The alias serves the old URL, never the old card shape.

    ``agent_card_to_dict`` always tries ``to_compat_agent_card`` and merges the legacy
    keys in where absent — but that conversion keeps only interfaces whose version is
    empty or ``0.3 <= v < 1.0``. Ours says ``1.0``, so the conversion raises
    ``VersionNotSupportedError``, the merge contributes nothing, and no top-level
    ``url``/``protocolVersion`` reaches the wire. A 0.3 client that resolves the
    endpoint from a top-level ``url`` therefore finds nothing here; what it does get is
    the JSON-RPC wire compat (``enable_v0_3_compat=True``), which is a different thing.
    Pinned because an SDK bump could start emitting the merge silently.
    """
    client = TestClient(build_app(_cfg()))
    card = client.get(LEGACY_AGENT_CARD_PATH).json()
    assert "url" not in card
    assert card.get("protocolVersion") is None


def test_card_served_at_canonical_well_known_path():
    app = build_app(_cfg())
    paths = {getattr(r, "path", None) for r in app.routes}
    assert WELL_KNOWN in paths                 # v1.0 canonical discovery path
    assert LEGACY_AGENT_CARD_PATH in paths     # legacy path alias, same v1.0 bytes
    assert "/health" in paths


def test_served_card_text_carries_no_yaml_folding_whitespace():
    # A folded YAML block (``description: >``) ends in a newline. The card is the
    # agent's public self-description, read by peers and directories, so the served
    # text must be the text, without the YAML artefact.
    client = TestClient(build_app(_cfg()))
    card = client.get(WELL_KNOWN).json()
    assert card["description"] == card["description"].strip()
    for skill in card.get("skills", []):
        assert skill["description"] == skill["description"].strip()


def test_every_mode_on_the_card_is_a_media_type():
    """A skill configured with the old bare "text" still advertises text/plain."""
    cfg = _cfg()
    cfg = dataclasses.replace(cfg, skills=[{"id": "s", "input_modes": ["text"], "output_modes": ["text", "application/json"]}])
    card = build_agent_card(cfg)
    modes = list(card.default_input_modes) + list(card.default_output_modes)
    for skill in card.skills:
        modes += list(skill.input_modes) + list(skill.output_modes)
    assert all("/" in m for m in modes), modes
    assert list(card.skills[0].output_modes) == ["text/plain", "application/json"]


def test_interface_url_has_one_trailing_slash_when_public_url_ends_with_one():
    """public_url "https://broker/agents/x/" must not become ".../x//" on the card."""
    cfg = dataclasses.replace(_cfg(), public_url="https://broker.example/agents/x/")
    assert build_agent_card(cfg).supported_interfaces[0].url == "https://broker.example/agents/x/"
