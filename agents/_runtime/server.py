"""Starlette-based A2A server for a Bridge-Agent (a2a-sdk 1.x).

a2a-sdk 1.x has no ``A2AStarletteApplication`` wrapper; we compose the JSON-RPC +
agent-card routes into a plain Starlette app. Two separate things, easy to conflate:
``enable_v0_3_compat=True`` covers the JSON-RPC **wire** (0.3 method names), never the
card. The **card** is served at the modern ``/.well-known/agent-card.json`` and at the
legacy ``/.well-known/agent.json`` — the latter a path alias for clients that only know
the old URL, serving the identical v1.0 bytes, not the 0.3 discovery dialect.

Generic: ``build_app(cfg)`` wires runner → executor → routes for any instance.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from contextlib import asynccontextmanager
from functools import partial

import click
import uvicorn
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.authentication import AuthenticationMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
from starlette.routing import Route

from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes.agent_card_routes import create_agent_card_routes
from a2a.server.routes.jsonrpc_routes import create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.utils import DEFAULT_RPC_URL
from a2a.utils.error_handlers import build_error_details
from a2a.utils.errors import JSON_RPC_ERROR_CODE_MAP, VersionNotSupportedError

from .access import GrantCommand, Scopes
from .approval import CommandApprover
from .auth import PeerAuthBackend, on_auth_error, require_peer
from .card import build_agent_card
from .config import AgentConfig, compose_inline_grounding, load_agent_config
from .executor import ClaudeAgentExecutor
from .journal import RefusalGate, open_journal, trace_id_from_headers
from .otlp_logging import current_status as logging_status
from .otlp_logging import setup_otlp_logging, setup_transcript_logging
from .otlp_logging import transcript_status
from .runner import ScriptedRunner, SubprocessClaudeRunner
from .task_store import SqliteTaskStore
from .work_claims import claims_block

logger = logging.getLogger(__name__)

LEGACY_AGENT_CARD_PATH = "/.well-known/agent.json"

# The v0.3 compat adapter keeps the A2A error codes since a2a-sdk 1.3.0, with one
# exception left in 1.4.0: the version check (``@validate_version``) still ends
# as the generic InternalError (-32603), so the -32009 the spec defines and its
# typed ``data`` details are lost. Restore that one off its message.
#
# A prefix rule rather than an exact match: the message interpolates both the
# client-supplied and the expected version (version_validator.py), so only this
# leading fragment is invariant. Anchored, and stopping at the opening quote, so a
# genuine internal error can never be relabelled as a version mismatch.
_VERSION_ERROR_RE = re.compile(r"^A2A version '[^']*' is not supported by this handler\.")


def _restore_a2a_error_code(payload: dict) -> bool:
    err = payload.get("error") if isinstance(payload, dict) else None
    if not (isinstance(err, dict) and err.get("code") == -32603):
        return False
    message = err.get("message")
    if isinstance(message, str) and _VERSION_ERROR_RE.match(message):
        # Both the code and the typed details come from the SDK's own tables, so
        # this shim cannot drift from the v1 path.
        err["code"] = JSON_RPC_ERROR_CODE_MAP[VersionNotSupportedError]
        err["data"] = build_error_details(VersionNotSupportedError(message=message))
        return True
    return False


def _with_spec_error_codes(route: Route) -> Route:
    """Wrap a JSON-RPC route so buffered error responses carry A2A-spec codes."""
    original = route.endpoint

    async def endpoint(request):
        response = await original(request)
        body = getattr(response, "body", None)
        if not body or b'"error"' not in body:
            return response
        try:
            payload = json.loads(body)
        except (ValueError, TypeError):
            return response
        if _restore_a2a_error_code(payload):
            return JSONResponse(payload, status_code=response.status_code)
        return response

    return Route(route.path, endpoint, methods=list(route.methods or ["POST"]))


def build_app(cfg: AgentConfig) -> Starlette:
    """Wire executor → request handler → routes → Starlette app for ``cfg``."""
    # runner.mode script: fixed replies from a YAML file, no claude -p (reproducible test runs).
    runner = ScriptedRunner.from_file(cfg.runner.script) if cfg.runner.mode == "script" else SubprocessClaudeRunner(
        binary=cfg.binary,
        model=cfg.model,
        system_prompt=cfg.system_prompt,
        working_dir=cfg.working_dir,
        extra_read_dirs=cfg.extra_read_dirs,
        timeout=cfg.timeout,
        allowed_tools=cfg.allowed_tools,
        trust=cfg.trust,
        timeout_message=cfg.messages.get(
            "timeout", "The request could not be processed in time. Please try again."
        ),
        empty_message=cfg.messages.get("empty_model", "No answer received from the model."),
        spawn_error_message=cfg.messages.get(
            "spawn_error", "The agent is briefly overloaded. Please try again in a moment."
        ),
    )
    # Tasks survive a restart unless the instance opts out (task_store.path: memory).
    task_store = (
        SqliteTaskStore(cfg.task_store_path, keep_days=cfg.task_keep_days)
        if cfg.task_store_path else InMemoryTaskStore()
    )
    # The A2A journal (docs/a2a-journal.md): what came in, from whom, how it ended.
    journal = open_journal(cfg.instance)
    executor = ClaudeAgentExecutor(
        runner=runner,
        journal=journal,
        model=cfg.model,
        max_turns=cfg.max_turns,
        max_concurrency=cfg.max_concurrency,
        max_input_chars=cfg.max_input_chars,
        max_contexts=cfg.max_contexts,
        messages=cfg.messages,
        approver=CommandApprover(cfg.approval, binary=cfg.binary) if cfg.approval.enabled else None,
        requests=cfg.requests,
        scopes=Scopes(
            cfg.access, system_prompt=cfg.base_system_prompt, allowed_tools=cfg.allowed_tools,
            inline_grounding=cfg.inline_grounding, compose=compose_inline_grounding,
            extra=partial(claims_block, cfg.work_claims) if cfg.work_claims.enabled else None,
        ) if cfg.access.enabled else None,
        grants=GrantCommand(cfg.access) if cfg.access.grant is not None else None,
        task_store=task_store,
        busy_retry_after_s=cfg.busy_retry_after_s,
        slot_wait_timeout_s=cfg.slot_wait_timeout_s,
        refusal_markers=cfg.refusal_markers,
    )
    if cfg.runner.mode == "script":
        logger.warning("runner: '%s' answers from the script %s, not from a model", cfg.instance, cfg.runner.script)
    agent_card = build_agent_card(cfg)

    request_handler = DefaultRequestHandler(
        agent_executor=executor,
        task_store=task_store,
        agent_card=agent_card,
        # A2A 1.0.1 §3.3.2: a part whose media type no mode of the card names is ContentTypeNotSupportedError
        # (-32005). Parts without a media type pass, so plain text clients are unaffected.
        validate_input_modes=True,
    )

    async def health_endpoint(_request):
        # `logging` is here because a deploy that forgot the export config is
        # otherwise indistinguishable from a healthy one: the agent answers
        # normally and writes nothing to the collector, and the first person to
        # notice is whoever searches for a line that never arrived.
        return JSONResponse(
            {
                "status": "ok",
                "agent": cfg.instance,
                "logging": logging_status(),
                # Whether conversations are being recorded is not a config-file
                # detail. It belongs where anyone operating this can see it.
                "transcript": transcript_status(),
            }
        )

    rpc_routes = [
        _with_spec_error_codes(r)
        for r in create_jsonrpc_routes(
            request_handler, DEFAULT_RPC_URL, enable_v0_3_compat=True
        )
    ]
    refusals = RefusalGate()

    def refused_auth(conn) -> None:
        # No peer is known yet: the caller did not prove who it is. One line per source and
        # minute at most, carrying how many refusals it stands for; the write is queued.
        client = getattr(conn, "client", None)
        count = refusals.admit(getattr(client, "host", None) or "unknown")
        if count is None:
            return
        journal.record("refused", cause="auth", peer=None, count=count, ref=f"auth-{uuid.uuid4().hex[:12]}",
                       trace_id=trace_id_from_headers(getattr(conn, "headers", None)))

    if cfg.auth.enabled:
        # Only the JSON-RPC surface is guarded: the card must stay readable so a
        # caller can see which scheme it needs, and /health is for the operator.
        rpc_routes = [
            Route(r.path, require_peer(r.endpoint, on_refused=refused_auth), methods=list(r.methods or ["POST"]))
            for r in rpc_routes
        ]

    routes = [
        *rpc_routes,
        # Cache-Control (spec SHOULD) from card_cache_control; the SDK adds the ETag and 304.
        *create_agent_card_routes(agent_card, cache_control=cfg.card_cache_control or None),
        *create_agent_card_routes(agent_card, card_url=LEGACY_AGENT_CARD_PATH,
                                  cache_control=cfg.card_cache_control or None),
        Route("/health", health_endpoint, methods=["GET"]),
    ]

    middleware = []
    if cfg.auth.enabled:
        middleware.append(
            Middleware(
                AuthenticationMiddleware,
                backend=PeerAuthBackend(cfg.auth),
                on_error=lambda conn, exc: (refused_auth(conn), on_auth_error(conn, exc))[1],
            )
        )

    @asynccontextmanager
    async def lifespan(_app):
        # Answers a restart left waiting for their owner are asked for again.
        executor.resume_pending()
        yield
        # What is still queued for the journal is written before the process goes.
        journal.flush()

    return Starlette(
        lifespan=lifespan,
        routes=routes,
        middleware=[
            *middleware,
            Middleware(
                CORSMiddleware,
                allow_origins=cfg.cors_origins,
                allow_credentials=False,
                allow_methods=["GET", "POST", "OPTIONS"],
                # ``A2A-Version`` rides on every v1.0 JSON-RPC call; a browser on
                # another origin preflights it, and an unlisted header fails there.
                allow_headers=["Content-Type", "A2A-Version", "A2A-Extensions"],
            )
        ],
    )


@click.command()
@click.option("--agent", "instance", required=True, help="Instance name (folder under agents/)")
@click.option("--host", default=None, help="Bind host (overrides agent.yaml / AGENT_HOST)")
@click.option("--port", default=None, type=int, help="Bind port (overrides agent.yaml / AGENT_PORT)")
@click.option("--model", default=None, help="claude model alias (overrides agent.yaml)")
def main(instance: str, host: str | None, port: int | None, model: str | None) -> None:
    """Run a Bridge-Agent — claude -p backend, A2A protocol (a2a-sdk 1.x)."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # Right after the console handler and BEFORE the first startup line, so the
    # startup diagnostics are the first thing the collector sees rather than the
    # first thing it misses. Never raises: without configuration this is a no-op
    # and the agent keeps logging to the console.
    log_export_status, _ = setup_otlp_logging(instance)
    logger.info("log export: %s", log_export_status)
    transcript_export_status, _ = setup_transcript_logging(instance)
    logger.info("transcript export: %s", transcript_export_status)

    cfg = load_agent_config(instance)
    if host:
        cfg.host = host
    if port:
        cfg.port = port
    if model:
        cfg.model = model

    app = build_app(cfg)
    logger.info(
        "Starting Bridge-Agent '%s' (%s) on %s:%d — public=%s cwd=%s trust=%s",
        cfg.instance, cfg.name, cfg.host, cfg.port, cfg.public_url, cfg.working_dir, cfg.trust,
    )
    logger.info("CORS origins: %s", cfg.cors_origins)
    print(f"Bridge-Agent '{cfg.instance}' starting at http://{cfg.host}:{cfg.port}")
    uvicorn.run(app, host=cfg.host, port=cfg.port)


if __name__ == "__main__":
    main()
