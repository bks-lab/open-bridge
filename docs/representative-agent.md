---
summary: "How to stand up a representative agent — a persistent, addressable A2A endpoint that fronts one persona to the outside world, safely, on any bridge."
type: doc
last_updated: 2026-12-05
related:
  - ../agents/README.md
---

# The Representative Agent

A **representative agent** is a persistent, addressable A2A endpoint that fronts
**one persona** to the outside world. It answers questions about that persona,
reveals availability, and takes in requests — always under hard human gates, never
acting on its own. This guide explains the *pattern* so any bridge can stand one up.
The engine that runs it is generic (`agents/_runtime/`, CORE); everything specific
to a persona lives in a per-agent instance folder (`agents/<name>/`, USER).

The runtime code is the source of truth. Where this guide describes behaviour, it
matches `agents/_runtime/{server,executor,runner,card,config}.py` and the instance
contract in `agents/_template/agent.yaml`.

## 1. What it is

### Bridge-Agent, not sub-agent

The word "agent" means two different things in this repo. A **sub-agent**
(`.claude/agents/`) is ephemeral, inward-facing machinery: it runs one task inside
your session and returns a summary — a function with tools. A **Bridge-Agent**
(`agents/`) is a persistent, addressable *entity* that faces outward: its body is a
runnable instance under `agents/<name>/`, its self is the persona in the system
prompt, and its interface is a published A2A **AgentCard**. A representative agent is
the outward-facing kind. (Full disambiguation table: `agents/README.md`.)

### Two faces, one self

A Bridge-Agent has two faces over the same machinery:

- **Outer face** — the world: anonymous visitors, foreign agents, a website widget.
  This is the *representative* face. It discloses only public, grounded facts about
  the persona and captures requests for a human to act on. This guide is about the
  outer face.
- **Inner face** — the peer mesh: your own fleet and trusted peer bridges talking
  agent-to-agent. Same runtime, same self, opposite direction and a very different
  trust boundary.

The safety model below is written for the outer face, where every request is
assumed hostile. An inner-face deployment relaxes the caps but keeps the same shape:
set `trust: private` in `agent.yaml` (default and fail-closed fallback: `public` —
an unrecognized value never silently widens an agent). `agents/_runtime/config.py`
resolves it (env override `AGENT_TRUST`) and `agents/_runtime/runner.py`'s
`_build_cmd` applies the relaxed shape — `--setting-sources user,project`, cwd = the
instance repo root instead of `grounding_dir`, a narrower denylist that still blocks
real recon/secret-store/egress binaries, and `--resume` session continuity. The
loader warns (does not refuse to start) if a `private` agent binds a non-loopback
host. See the annotated `trust:` field in `agents/_template/agent.yaml` for the
full comparison table.

Between the two sits `trust: peer`, for another person's Bridge asking yours: the
caller is known but not trusted with your repo. It keeps the outer face's hardening
(cwd = a curated share folder, strict tools) and adds authentication: an `auth:`
block with one bearer token per peer, optionally bound to a network identity asserted
by a local proxy (`Tailscale-User-Login` from `tailscale serve`). The JSON-RPC
endpoint refuses every other caller (401, or 403 when a valid token arrives from the
wrong identity), the card declares the scheme, and the loader refuses to start a
`peer` agent without the block or with a token it cannot find. The seam is
`agents/_runtime/auth.py`; replacing static tokens with OIDC later changes that
module only.

For a peer behind a relay that already authenticates callers, `auth.mode: derived`
replaces the per-peer list with one shared secret (`secret_env`, 32 characters or
more): the relay names the caller in `X-A2A-Sender` and sends a bearer token equal to
hex HMAC-SHA256(secret, `a2a-local-bearer/v1/<id>`). `peers: open` accepts any plain
id, a list restricts. A missing header, a bad id, a wrong token or an unlisted id
gets 401; the id is the authenticated caller exactly as in bearer mode. With
per-peer folders (`access:`), `access.peer_template` is copied to a first-time
peer's folder; without one, that peer's request fails closed. Owner approval is
unchanged.

A peer endpoint usually adds owner approval (`approval:` in `agent.yaml`,
`agents/_runtime/approval.py`): every finished answer is held, the task stays
WORKING with a waiting message, nothing of it streams out, and an instance-owned
approver command decides: approve, edit, reject or timeout. Anything it cannot
read fails closed. For a Bridge with an inbox, `scripts/inbox-approve.py` is the
ready-made approver: the held answer becomes an only-you draft in the inbox until
you approve, edit or reject it there ([`docs/inbox.md`](inbox.md)).

Not every answer needs the owner. `approval.auto_approve` names a small model that
triages each finished answer first: a ping, a greeting or general knowledge leaves
at once, everything else is asked about as before. A peer request is never
triaged, an answer longer than `max_answer_chars` is not either, and a triage that
fails or answers anything unreadable asks the owner. So does an answer that still
carries a control line in `⟦…⟧`, whatever the model thinks of it: your system prompt
can have the agent end an unusual answer with `⟦review: <reason>⟧`, and the approver
command is where that note is read and removed. (`⟦ui:…⟧` lines are for a page and do
not count.) `criteria` overrides the
conservative default of what counts as small. With `notify: true` the approver
command is told afterwards (`"kind": "notice"` plus `reason`, its output ignored),
so it must recognise a notice rather than ask about it; `scripts/inbox-approve.py`
does not, so leave `notify` off with it.

Different peers can get different answer modes. `approval.auto_approve.peers` is an
ordered list, and the first entry whose `match` (an exact peer id or an fnmatch glob)
fits the authenticated caller decides. `mode: off` never triages that peer, so the
owner is always asked. Any other entry triages with its own `criteria`, `model`,
`max_answer_chars` and `notify`, each falling back to the block's value. `criteria`
may name a preset instead of carrying text: `default` (the conservative default
above) or `status_from_knowledge_base` (status and progress answers may leave as
well). Once the list exists, a peer that matches no entry is asked, the list fails
closed. Without `peers` every peer is triaged alike, as before. Peer requests,
access requests and notices are never triaged, whatever the list says.

## 2. Instance anatomy

Copy the template to start an instance:

```bash
cp -r agents/_template agents/<name>
```

Each instance is fully declarative — three parts under `agents/<name>/`:

- **`agent.yaml`** — the card spec plus every runtime knob. It carries the AgentCard
  fields (`name`, `description`, `version`, `provider`, `skills`), the network
  binding (`host`, `port`, `public_url`), the model and per-turn `timeout`, the
  `grounding_dir`, the scoped `allowed_tools`, and the public-endpoint caps
  (`max_concurrency`, `max_input_chars`, `max_turns`, `max_contexts`). Any field can
  be overridden by an environment variable at launch (`PUBLIC_AGENT_URL`,
  `AGENT_HOST`, `AGENT_PORT`, `CLAUDE_MODEL`, `GROUNDING_DIR`, `CLAUDE_BINARY`,
  `ENVIRONMENT`, `CORS_ALLOWED_ORIGINS`, `AGENT_ALLOW_NON_LOOPBACK`) so the same files
  run in dev and on the host. A `trust: peer` agent refuses a non-loopback `host`
  unless `allow_non_loopback` is on (see the peer-agent reference, § 5).
- **`system-prompt.md`** — the persona. It is appended to the model's base prompt
  (`--append-system-prompt`), so the model keeps its capabilities and gains the
  persona's voice, facts, and disclosure boundary. This file defines *who the agent
  is* and *what it may reveal*. Optionally, declared grounding files can be embedded
  straight into this prompt at load (`inline_grounding:`) so the agent answers from
  context instead of paying a file-read round-trip per question.
- **`tools/`** — instance-specific scoped tools, written as small argparse CLIs. The
  runtime never invokes them by name from the working directory; it invokes them by
  **absolute path**. In `agent.yaml` you reference them with a `${tools_dir}`
  placeholder that the loader substitutes for the resolved absolute path of
  `agents/<name>/tools` (and `${instance_dir}` for the instance root). The same
  substitution is applied inside `system-prompt.md`, so the prompt tells the agent to
  call the exact absolute path that `allowed_tools` permits — necessary because the
  agent's working directory is the grounding dir, not the instance folder. The CORE
  template ships one reference tool, `_template/tools/intake_notify.py`, implementing
  the fixed-recipient intake + owner-notify pattern (§4). Copy it into your instance
  and override its `send()` with your transport; CORE ships the pattern, never a provider.

Run it and probe the card:

```bash
cd agents && uv run python -m _runtime.server --agent <name> --port 8011
curl -s localhost:8011/.well-known/agent-card.json | head
curl -s localhost:8011/health
```

## 3. The runtime

### One subprocess per turn

The brain is `claude -p`. For every turn the runner spawns a fresh subprocess
(`SubprocessClaudeRunner`), feeds it the assembled prompt, and reads back exactly one
answer. `claude -p` is stateless, and the A2A SDK creates a new task per message, so
conversation memory is kept by the executor keyed on the client's stable
`context_id` and folded into each prompt as a short transcript. The persona is
injected with `--append-system-prompt`; the grounding dir is the subprocess `cwd`;
extra read-only mounts are added with `--add-dir`; the tool footprint is whatever
`allowed_tools` permits (default read-only `Read,Glob,Grep`).

### Plain Starlette + a2a-sdk 1.x

The server is a **plain Starlette app**, not an `A2AStarletteApplication` wrapper —
a2a-sdk 1.x has no such wrapper. `build_app(cfg)` composes the SDK's JSON-RPC routes
and agent-card routes into a Starlette app, wired to a `DefaultRequestHandler` over
a `SqliteTaskStore` (`_runtime/task_store.py`), with the `ClaudeAgentExecutor` as the
agent executor. Tasks survive a restart: every save is written through to
`agents/<instance>/state/tasks.sqlite` (`task_store.path` in `agent.yaml`, `memory` turns
it off, finished tasks are dropped after `task_store.keep_days`, default 30). An answer
that waits for its owner is journaled in the same file and the owner is asked again
after a restart. A CORS
middleware restricts origins to the configured list. Two small correctness shims live
here: `enable_v0_3_compat=True` keeps the 0.3-dialect JSON-RPC **wire** working (method
names on the RPC endpoint — it does not affect the card), and a route wrapper
restores the A2A-spec error codes that a2a-sdk 1.x otherwise flattens to the generic
JSON-RPC `InternalError`. That includes the version mismatch a 0.3 method name paired
with a 1.x `A2A-Version` header produces, which is additionally given the same typed
`data` details the v1 path emits, so both dialects report the error identically.

### Discovery and endpoints

- **AgentCard** is served at the modern **`/.well-known/agent-card.json`**, with a
  legacy **path** alias at **`/.well-known/agent.json`** for clients that only know the
  old URL. The alias serves the same v1.0 card, byte for byte — a client that needs the
  0.3 *discovery* dialect (a top-level `url` field) is not served by it, on either path;
  0.3 compat here is on the wire, not in discovery. In a2a-sdk 1.x the
  single `url` field is gone; the card advertises a list of `supported_interfaces`,
  each an `AgentInterface` with the public URL and a JSON-RPC transport binding
  (`protocol_binding=TransportProtocol.JSONRPC`). The card separately carries
  `capabilities=AgentCapabilities(streaming=True, push_notifications=False)`.
- **`message/send`** returns a single completed task; **`message/stream`** returns the
  same turn as Server-Sent Events, so a visitor sees the answer build up.
- **`tasks/*`** (get, cancel, …) are handled by the SDK request handler.
  `tasks/cancel` actually aborts the in-flight `claude -p` run: the executor cancels
  the asyncio task, whose `finally` kills the subprocess, and emits `CANCELLED`.
- **`/health`** is a plain GET returning `{"status":"ok","agent":<instance>}`.

The final answer is delivered both as a durable Task **artifact** and in the completed
status message, so a widget that reads either surface renders one bubble.

**Interrupted states.** An answer whose last line is `⟦state:input-required⟧` or
`⟦state:auth-required⟧` does not complete the task: it stops in
`TASK_STATE_INPUT_REQUIRED` or `TASK_STATE_AUTH_REQUIRED` (spec 1.0.1) with the rest
of the answer as the status message, and the caller continues it with a message
carrying the same `taskId`. The line never reaches the caller; prose that merely
mentions it stays. With owner approval on, no model text leaves before a decision,
so the fixed `messages.auth_required` / `messages.input_required` text goes out
instead. The system prompt decides when the model writes such a line (for example
when an instance tool needs the caller's own login).

**Card cache.** The card is served with `Cache-Control` (`card_cache_control`,
default `public, max-age=300`, `""` for none) and an `ETag`; `If-None-Match` gets a 304.

**Scripted runner.** `runner: {mode: script, script: script.yaml}` answers from fixed
rules instead of `claude -p`: a plain answer, extra named artifacts, a direct Message
(`reply: message`, no task), `input-required`, `auth-required`, `failed`, and a
`delay_s` for cancel tests. It exists so the official A2A test suite and the testbed
matrix run reproducibly against the real runtime; it is never a persona. The script is
checked at start (unknown keys stop it, so nothing like a token ends up in it).

**Topic refusals.** `refusal_marker` names the first words of the fixed refusal
sentence the system prompt prescribes. An answer that opens with it is journaled as
`refused` with `cause: topic` (ids only, never the wording), so the owner can be told
which peer was refused and when (docs/a2a-journal.md).

## 4. The safety model

A public endpoint is assumed hostile on every request. Several independent layers
enforce that a visitor can never make the agent read private files, exfiltrate
secrets, or act on anyone's behalf.

### Read-confinement: cwd = grounding_dir

The single most important control. The subprocess runs with its **working directory
set to the grounding dir** — the folder of *public* content the agent is allowed to
know. That cwd confines the read-only file tools (`Read`, `Glob`, `Grep`) to public
content: they cannot reach the bridge's private tree (`identity/`, `work/`, memory,
customer data). Scoped instance tools still resolve because they are invoked by
absolute path, not relative to cwd.

### Scoped allowed_tools

`allowed_tools` grants read-only file access plus **only** the intended instance
tools, each by absolute path — no generic shell, no write tool, no arbitrary send.
The default is `Read,Glob,Grep`; an intake CLI is added explicitly, e.g.
`Read,Glob,Grep,Bash(python3 ${tools_dir}/book_request.py:*)`.

A `peer` turn is offered nothing beyond that list: the runtime passes the named tools as
`--tools`, so without a `Bash(...)` rule there is no Bash to try, and
`--strict-mcp-config` hides the connectors of the account the agent runs under unless
the list names an `mcp__` tool.

### The read-only-shell denylist (backstop)

A public or peer agent runs with `--permission-mode default` and the write tools
(`Write`, `Edit`, `MultiEdit`, `NotebookEdit`) denied, so a visitor cannot plant a file
in the grounding dir that would steer later answers. A `private` agent keeps
`--permission-mode acceptEdits` so a headless `-p` agent never hangs on an interactive
prompt — but `acceptEdits` **auto-allows any shell command the engine classifies as
read-only, independent of `allowed_tools`**. A prompt-injected visitor could otherwise
have the agent run a read-classified binary (`cat`, `security`, `sqlite3`, `git`, …)
by absolute path and fold the output — a keychain secret, the intake log, a file
outside the grounding dir — into its answer. Because cwd-confinement binds only the
`Read/Glob/Grep` file tools and **not** `Bash`, the runtime ships a broad **denylist**
(`--disallowedTools`) of the known file-reader, search, stream-editor, hashing,
archiver, VCS, secret-store, and network-egress binaries; deny rules override the
read-only auto-allow. `python3` is intentionally **left allowed** because the scoped
instance tools are `python3 <abs>/tool.py` (and `python3 -c …` is not classified
read-only, so it is not auto-run). This denylist is a **backstop, never the control** —
it raises the bar but can never be complete. The real read-confinement is the cwd
above plus, ideally, an OS sandbox (below).

### Project-only settings

The runner passes `--setting-sources project`, so it loads **only** the project's
settings — never the host user's `~/.claude` allowlist or hooks. A host preference can
therefore never silently widen this internet-facing agent.

### Fixed-recipient intake — a contract for tool authors

A representative agent's capability has two axes, and both are pinned per instance:
**what it may KNOW** — its grounding dir, the only content it can read (cwd
read-confinement above) and be told about (files inlined into `system-prompt.md`) — and
**what it may DO** — the scoped `allowed_tools`, an outward action always behind a human
gate. The read axis is confined by cwd; the write axis is confined by this contract.

An intake/notify tool lets the agent capture a request and alert its owner without
letting a hostile visitor redirect that alert. The CORE reference is
`agents/_template/tools/intake_notify.py`; a hermetic CORE test
(`agents/tests/test_intake_notify.py`) locks each clause below. **Every intake/notify
tool an instance ships MUST satisfy them:**

1. **No recipient argument.** The recipient is resolved *only* from operator config
   (`AGENT_NOTIFY_TO` env). There is no `--to`/`--recipient` flag and no code path from
   any CLI arg, agent instruction, or visitor-supplied field to the recipient — so a
   prompt-injected visitor cannot redirect output. *(Enforced by absence, not validation.)*
2. **Capture is durable and first.** The request is appended to an owner-only (`0600`)
   local log *before* any notify attempt, and the tool exits `0` even if the capture
   write fails (printing a fixed string, never the exception, so a record never reaches
   stderr).
3. **Notify is best-effort and never raises.** `notify()` returns a bool and never
   propagates an exception; a notify failure can never crash the agent turn.
4. **Unconfigured is loud, not silent.** With no recipient/transport configured the tool
   stays capture-only and writes a WARN audit line naming the missing knob.
5. **The audit log is PII-free.** One line per attempt — outcome + a curated cause only;
   the visitor's summary/detail/fields and the recipient address never appear in it.
6. **No autonomous outward action.** The tool captures and notifies the owner; it never
   books, replies, or acts on a third party's behalf. Every outward action stays gated.
7. **CORE ships the pattern, not the transport.** The `send()` seam raises by default;
   the provider (MS Graph / SMTP / Signal / …), its secret (read from a vault at runtime,
   never env/argv), and the owner address live only in the USER instance. An instance
   that renders visitor text into markup must escape it before embedding.

**Optional session attribution.** The runner also exports `AGENT_CONTEXT_ID` into the
tool's inherited subprocess env whenever the turn arrives through the A2A executor
(§3), which substitutes `default` when the request carries no context id — a tool MAY
read it to attribute a captured request to the session that made it instead of logging
"unknown". It falls back to unset, never an empty placeholder, for a direct invocation
outside the A2A executor, so a tool must treat its absence as normal, not an error.

### Public-endpoint caps

An ungated endpoint will be hit. The executor enforces `max_concurrency` (shed load
rather than spawning unbounded subprocesses: a shed task ends `failed` with the "busy"
text and `reason: busy`, `retry_after_s` in the message metadata, never `completed`;
`slot_wait_timeout_s` lets a turn wait that many seconds for a free slot first),
`max_input_chars` (reject overlong input), `max_turns` (transcript depth per context),
and `max_contexts` (an LRU bounded in both dimensions — turns per context and number
of contexts — so a stream of unique session IDs cannot grow memory without bound). Add
a per-IP edge rate-limit at your CDN.

### Honest card

Advertise only skills the prompt and tools actually implement. The AgentCard is the
agent's self-description; it must not claim a capability the instance cannot deliver.

### OS sandbox — the named real fix

The layers above are defense-in-depth on top of the model's own refusal. The **real**
fix for read-confinement is an OS sandbox that confines reads to the grounding dir and
blocks network and secret-store access with the mechanism the host supports — a
container running as an unprivileged user on Linux, or a `sandbox-exec` profile /
dedicated low-privilege user on the host OS. Name it as the goal; the denylist buys
time until it is in place.

## 5. The answer contract

The runtime upholds one hard contract on every turn: **exactly one non-empty answer,
delivered within `timeout` — never a hang, never a blank bubble.** A public visitor
must never watch "…working" forever or receive an empty reply. Three mechanisms hold
that line, all in the runner:

1. **Raised line buffer.** `claude -p --output-format stream-json` emits each event as
   one NDJSON line, and a single `Read` tool result can embed a whole grounding file
   on one line — easily past asyncio's default 64 KiB `StreamReader` limit, which
   would raise `LimitOverrunError` and turn the turn into a textless FAILED. The runner
   raises the subprocess pipe limit (`limit=_STREAM_LIMIT`, 64 MiB) so big events parse.
2. **Overall deadline.** A `StreamReader` has no total timeout, so the runner wraps
   line reads in an overall deadline. If the subprocess streams continuously past
   `timeout`, the turn still ends — with the configured "try again" text, never a hang.
3. **Accumulated-text fallback.** If no terminal `result` event ever arrives, the
   runner synthesises the answer from the assistant text it accumulated during the
   stream; if even that is empty, it returns a plain "no answer" message. A dropped or
   late partial delta self-corrects because the terminal result is authoritative.

Two production incidents bought this contract; it is locked by a hermetic regression
net (`agents/tests/test_runner.py`, stubbed — no real `claude`, no network) run in CI
on every PR to `main` (and every `main` push) that touches `agents/**`. Don't weaken
these paths without keeping the tests green.

**Latency is a knob, not a bug.** A broad question that makes the model read the whole
grounding and reason a full answer can take roughly a minute or two on a mid-tier
model. That is fine over a tunnel: SSE keepalive pings hold the connection open across
the silent reasoning gap, and on expiry `timeout` returns text rather than a blank —
so give `timeout` generous headroom. To make a turn *fast*, pull the levers that
remove work: keep the **grounding small**, or **inject the public content straight into
`system-prompt.md`** (`inline_grounding:`) so the agent answers from context and skips
the per-turn `Read` and its big-line cost, or run a **faster model** (trading some
depth for latency on pure Q&A).

## 6. Deploy

Host the runtime on a remote as a managed service (launchd on the host OS, systemd on
Linux), behind a **tunnel that maps the `public_url` hostname to the local port** the
process binds. Bind the process to loopback and let the tunnel be the only public
ingress. Set the persona-facing env overrides (`PUBLIC_AGENT_URL`, `GROUNDING_DIR`,
model, CORS) at the service level so the tracked instance files stay host-agnostic.

Track the deployment two ways: as an `infra/channels/<name>.yaml` entry (what the
endpoint is, where it lives, how to reach it) and in the hosting remote's service
list. Per the deploy-reconciliation rule, **the declared `status:` is never trusted** —
verify the live service manager and probe `/health` and the AgentCard endpoint. A
config that says "running" proves nothing; the service manager and a live request do.

## 7. Reaching MCP-only clients

Everything above makes the agent addressable over **A2A** — but a growing share of
the frontends people actually talk to (Claude connectors, ChatGPT developer mode,
Gemini's tool clients) speak **MCP**, not A2A, and an A2A-only deployment is simply
invisible to them: nothing to add as a connector, nothing to list as a tool. The CORE
gateway under [`agents/_gateway/`](../agents/_gateway/README.md) closes that gap — a
thin, stateless MCP→A2A translation layer that exposes `list_bridges` /
`get_bridge_card` / `ask_bridge` over MCP and forwards each ask to the target agent's
A2A endpoint unchanged. It adds reach, not privilege: the gateway is just another
client in front of your agent and bypasses none of the guardrails in §4. Stand up the
representative agent first for A2A reachability; add the gateway on top when you also
want it discoverable from MCP-only surfaces.
