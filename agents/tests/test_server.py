"""``build_app()`` composes a plain Starlette A2A app against a2a-sdk 1.x.

a2a-sdk 1.x has no ``A2AStarletteApplication`` wrapper; the runtime hand-wires
the JSON-RPC + agent-card + health routes. These assert the app composes and
imports cleanly against the pinned (newest) SDK, without touching the network,
and pin the SDK floor so a downgrade below the current-newest turns CI red.
"""
from __future__ import annotations

import dataclasses
from importlib.metadata import version

from starlette.applications import Starlette
from starlette.testclient import TestClient

from a2a.utils import DEFAULT_RPC_URL

from _runtime.config import load_agent_config
from _runtime.server import _restore_a2a_error_code, build_app


def _cfg():
    return load_agent_config("_template", environment="test")


def test_build_app_returns_starlette_with_core_routes():
    app = build_app(_cfg())
    assert isinstance(app, Starlette)
    paths = {getattr(r, "path", None) for r in app.routes}
    assert DEFAULT_RPC_URL in paths     # JSON-RPC surface (message/send, tasks/*)
    assert "/health" in paths


def test_runs_against_newest_a2a_sdk():
    # The runtime targets A2A spec v1.0.1 via a2a-sdk 1.x. Pin the floor to the
    # current newest (1.4.0, 2026-11-30) so a downgrade below it fails CI. 1.3.0
    # is the first release whose v0.3 adapter keeps the A2A error codes, which
    # the shim in server.py relies on (see the compat error-code tests below).
    parts = tuple(int(x) for x in version("a2a-sdk").split(".")[:3])
    assert parts >= (1, 4, 0), f"a2a-sdk must be >=1.4.0 (A2A v1.0), got {parts}"


def test_agent_card_carries_an_etag():
    # Since a2a-sdk 1.2.0 the card endpoint sends caching headers, so a website
    # widget that loads the card on every page view can revalidate instead of
    # refetching. The card is public and changes only on deploy.
    client = TestClient(build_app(_cfg()))
    first = client.get("/.well-known/agent-card.json")
    assert first.status_code == 200
    etag = first.headers.get("etag")
    assert etag, "agent card has no ETag (a2a-sdk < 1.2.0?)"
    again = client.get("/.well-known/agent-card.json", headers={"If-None-Match": etag})
    assert again.status_code == 304


def test_cors_preflight_allows_the_a2a_version_header():
    # A v1.0 client sends ``A2A-Version: 1.0`` on every JSON-RPC call. From a browser
    # on another origin that header triggers a preflight, and a preflight that does
    # not list it blocks the call before it reaches the server.
    cfg = _cfg()
    origin = "https://widget.example"
    cfg.cors_origins = [origin]
    client = TestClient(build_app(cfg))
    response = client.options(
        DEFAULT_RPC_URL,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,a2a-version",
        },
    )
    assert response.status_code == 200
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "a2a-version" in allowed


# --- version-mismatch reporting on the v0.3 compat path -----------------------
#
# A 0.3 method name paired with a non-0.x ``A2A-Version`` header trips
# ``@validate_version`` inside the compat adapter. The adapter's broad
# ``except Exception`` (jsonrpc_adapter.py:141-145) re-raises it as a generic
# InternalError, so the -32009 the spec defines — and the typed ``data`` details
# the v1 path emits — are lost. These pin the repair.


def _version_error(client, method, params, header):
    response = client.post(
        DEFAULT_RPC_URL,
        json={"jsonrpc": "2.0", "id": "1", "method": method, "params": params},
        headers={"A2A-Version": header},
    )
    return response.json()["error"]


def test_v0_3_version_mismatch_matches_the_v1_path():
    """Parity, asserted without naming a single literal.

    Both legs below are the same class of error — a version the handler cannot
    speak — so the wire shape must be identical whichever dialect the client
    used. Comparing the two paths against each other (rather than against
    hardcoded values) is deliberate: this test cannot drift when the SDK changes
    its message text, its detail schema or its code, which is exactly the
    failure mode that produced the bug (an exact-match table against a message
    that interpolates version strings).
    """
    client = TestClient(build_app(_cfg()))
    # v1 method + a 0.3 header -> the v1 path, which reports this correctly.
    # Params are the proto GetTaskRequest's; they must parse, because ParseDict
    # runs before the version check and a bad field would mask it as -32602.
    v1 = _version_error(client, "GetTask", {"id": "x"}, "0.3")
    # 0.3 method + a 1.0 header -> the compat path, which did not.
    v0_3 = _version_error(client, "tasks/get", {"id": "x"}, "1.0")

    assert v0_3["code"] == v1["code"]
    assert v0_3["data"][0]["reason"] == v1["data"][0]["reason"]


def test_v0_3_version_mismatch_reports_32009_with_reason():
    """The absolute pin. Parity alone would also be satisfied by two matching
    wrongs, so anchor the shared value at what the A2A spec actually defines."""
    client = TestClient(build_app(_cfg()))
    err = _version_error(client, "tasks/get", {"id": "x"}, "1.0")

    assert err["code"] == -32009
    assert err["data"][0]["reason"] == "VERSION_NOT_SUPPORTED"


# --- A2A error codes on the v0.3 compat path ----------------------------------
#
# Up to a2a-sdk 1.2.x the compat adapter turned every A2AError into -32603, and
# server.py mapped five of them back by message text. Since 1.3.0 the adapter
# keeps the codes itself. These pin that on the wire, so the shim only has to
# carry the version error, which 1.4.0 still loses.


def _memory_cfg():
    # These calls reach the task store; keep it in memory so no state/tasks.sqlite
    # lands in agents/_template (test_template reads every file there as text).
    return dataclasses.replace(_cfg(), task_store_path="")


def _rpc_error(client, method, params):
    response = client.post(
        DEFAULT_RPC_URL,
        json={"jsonrpc": "2.0", "id": "1", "method": method, "params": params},
    )
    return response.json()["error"]


def test_v0_3_get_unknown_task_reports_32001():
    client = TestClient(build_app(_memory_cfg()))
    assert _rpc_error(client, "tasks/get", {"id": "nope"})["code"] == -32001


def test_v0_3_cancel_unknown_task_reports_32001():
    client = TestClient(build_app(_memory_cfg()))
    assert _rpc_error(client, "tasks/cancel", {"id": "nope"})["code"] == -32001


def test_v0_3_push_config_reports_32003():
    client = TestClient(build_app(_memory_cfg()))
    err = _rpc_error(
        client,
        "tasks/pushNotificationConfig/set",
        {"taskId": "x", "pushNotificationConfig": {"url": "https://example.invalid"}},
    )
    assert err["code"] == -32003


def test_shim_leaves_codes_the_sdk_already_maps_alone():
    """The message table is gone: a -32603 whose text happens to match an old
    entry is a genuine internal error now, not a lost -32001."""
    payload = {"error": {"code": -32603, "message": "Task not found", "data": None}}

    assert _restore_a2a_error_code(payload) is False
    assert payload["error"]["code"] == -32603


def test_genuine_internal_error_is_not_reported_as_a_version_error():
    """The guard against an over-broad rule. Mislabelling a real internal error
    as -32009 is worse than the original bug: the client trusts the diagnosis."""
    payload = {"error": {"code": -32603, "message": "Internal error", "data": None}}

    assert _restore_a2a_error_code(payload) is False
    assert payload["error"]["code"] == -32603


def test_a_part_with_a_media_type_outside_the_card_is_content_type_not_supported():
    """A2A 1.0.1 §3.3.2 (TCK CORE-SEND-003): the card says text/plain, so another media type is -32005."""
    client = TestClient(build_app(_memory_cfg()))
    message = {"messageId": "m-1", "role": "ROLE_USER",
               "parts": [{"raw": "dGNr", "mediaType": "application/x-unsupported-tck-type"}]}
    response = client.post(
        DEFAULT_RPC_URL,
        json={"jsonrpc": "2.0", "id": "1", "method": "SendMessage", "params": {"message": message}},
        headers={"A2A-Version": "1.0"},
    )
    assert response.json()["error"]["code"] == -32005
