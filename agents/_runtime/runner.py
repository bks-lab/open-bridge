"""Async subprocess runner for ``claude -p`` — the Bridge-Agent brain.

One subprocess per turn. The agent's persona is injected with
``--append-system-prompt`` (so the model keeps its base capabilities); its
grounding content is mounted read-only with ``--add-dir``; its tool footprint is
whatever ``allowed_tools`` permits (default read-only ``Read,Glob,Grep``).

Generic by design — nothing here knows about a specific agent. The instance
supplies system_prompt / content_dir / allowed_tools via the config.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from pathlib import Path
from typing import AsyncIterator

logger = logging.getLogger(__name__)


def _describe(cmd: list[str]) -> str:
    """A spawn line WITHOUT the visitor's text.

    ``_build_cmd`` puts the prompt at ``cmd[2]`` (``-p <prompt>``), so the earlier
    ``" ".join(cmd[:6])`` logged the full question — the opposite of what the
    slice suggested it was doing. It only stayed invisible because the line is
    DEBUG and the service runs at INFO. That is a configuration away from a leak,
    and since the runtime can ship logs to a shared sink, the sink would be a
    cluster other people read. Binary and model are enough to debug a spawn.
    """
    model = ""
    if "--model" in cmd:
        index = cmd.index("--model")
        if index + 1 < len(cmd):
            model = cmd[index + 1]
    return f"{cmd[0]} --model {model} ({len(cmd)} args, prompt redacted)"

# claude -p ``--output-format stream-json`` emits each event as ONE NDJSON line.
# A ``Read`` tool_result embeds the whole file as a single line (the grounding CV
# is ~104 KiB), which blows past asyncio's DEFAULT 64 KiB StreamReader line limit
# → ``readline()`` raises ``LimitOverrunError`` (re-wrapped as ``ValueError``) and,
# being uncaught, turns the turn into a textless FAILED. Give the subprocess pipes
# a large line buffer so big events parse instead of crashing the turn.
_STREAM_LIMIT = 64 * 1024 * 1024  # 64 MiB

# Throttle for partial-message text deltas: forward a growing snapshot of the answer
# only after it has grown by at least this many characters, so the executor emits a
# handful of incremental updates rather than one A2A event per token.
_DELTA_MIN_CHARS = 48

# Public-endpoint hardening. ``--permission-mode acceptEdits`` auto-allows commands
# the engine classifies as read-only — independent of ``--allowedTools`` — and a
# headless ``-p`` agent has no human to gate them. A prompt-injected public visitor
# could otherwise have the agent run a read-classified ``cat``/``security``/``sqlite3``
# and fold the output (keychain secret, the request-intake PII log, a file outside the
# grounding dir) into its answer. Deny rules OVERRIDE the read-only auto-allow, so we
# explicitly deny the known read-only/recon/secret binaries. ``python3`` stays ALLOWED
# (the scoped instance tools are ``python3 <abs>/tool.py``; ``python3 -c …`` is not
# classified read-only, so it is not auto-run). Defense-in-depth on top of the model's
# own refusal + the cwd-confined file tools; the stronger control is a future sandbox.
# A denylist is a BACKSTOP, not the control. ``acceptEdits`` auto-allows ANY
# engine-read-only shell command, so every file-reading / scripting / archiver /
# egress binary NOT listed here is a potential read-out of arbitrary user-readable
# files via an absolute path (cwd-confinement binds only the Read/Glob/Grep file
# tools, not Bash). This list raises the bar but can never be complete — the real
# fix is an OS sandbox (sandbox-exec/Seatbelt or a dedicated low-priv user) that
# confines reads to the grounding dir. Keep this list broad. (2026-06-08 review:
# expanded from ~40 to cover awk/sed/perl/git/base64/tar/diff/… after a live
# jailbreak probe — the model refused, but the permission-layer gap is structural.)
_DISALLOWED_TOOLS = ",".join(
    f"Bash({_b}:*)"
    for _b in (
        # file readers / dumpers / formatters
        "cat", "ls", "head", "tail", "less", "more", "tac", "nl", "rev", "fold",
        "fmt", "pr", "col", "expand", "unexpand", "cut", "tr", "paste", "join",
        "comm", "look", "sort", "uniq", "wc", "xxd", "od", "hexdump", "strings", "vis",
        # search
        "grep", "egrep", "fgrep", "zgrep", "bzgrep", "xzgrep", "rg", "ag", "ack",
        "find", "mdfind", "pcregrep", "pcre2grep",
        # stream editors / scripting interpreters (arbitrary file read) — python3 stays ALLOWED (scoped tools)
        "sed", "awk", "gawk", "mawk", "perl", "ruby", "php", "node", "lua",
        "tclsh", "expect", "python", "python2", "m4", "xargs",
        # editors (read any file into a buffer / shell-out)
        "ed", "ex", "vi", "vim", "view", "nano", "emacs", "pico",
        # hashing / encoding (exfil-confirm + base64 read-out)
        "base64", "base32", "basenc", "shasum", "md5", "md5sum", "sha1sum",
        "sha256sum", "cksum", "sum", "openssl",
        # archivers (read files out)
        "tar", "cpio", "pax", "zip", "unzip", "gzip", "gunzip", "zcat", "bzip2",
        "bzcat", "xz", "xzcat", "ditto",
        # diff / compare (reveals content)
        "diff", "colordiff", "sdiff", "diff3", "cmp", "vimdiff",
        # VCS (read files + remote exfil)
        "git", "hg", "svn",
        # secret / config stores + macOS recon
        "security", "sqlite3", "defaults", "plutil", "dscl", "dscacheutil",
        "networksetup", "ioreg", "system_profiler", "scutil", "sysctl", "profiles",
        "tmutil", "log", "lsof", "id", "whoami", "ps", "env", "printenv", "set",
        "export", "last", "who", "w",
        # network egress
        "curl", "wget", "nc", "ncat", "socat", "ssh", "scp", "sftp", "ftp",
        "telnet", "rsync", "mail", "mailx", "sendmail",
        # misc side effects / clipboard / app launch
        "osascript", "open", "launchctl", "pbpaste", "pbcopy", "tee", "dd", "say",
    )
)

# trust: private relaxation. A private/trusted deployment (e.g. a teammate's own
# internal tooling talking to their own bridge-agent, cwd = the instance repo root
# — see config.py) plausibly needs ordinary file read/write/search/VCS work within
# its own repo, same as an interactive `claude` session has. It should NOT gain the
# real recon/secret-store/egress primitives just because it trusts its own content —
# those stay denied for BOTH trust levels. This is a backstop, same caveat as above:
# it raises the bar, it is not a sandbox.
_PRIVATE_DISALLOWED_TOOLS = ",".join(
    f"Bash({_b}:*)"
    for _b in (
        # secret / config stores + macOS recon
        "security", "sqlite3", "defaults", "plutil", "dscl", "dscacheutil",
        "networksetup", "ioreg", "system_profiler", "scutil", "sysctl", "profiles",
        "tmutil", "log", "lsof", "id", "whoami", "ps", "env", "printenv", "set",
        "export", "last", "who", "w",
        # network egress (openssl included — s_client/s_server dial out too)
        "curl", "wget", "nc", "ncat", "socat", "ssh", "scp", "sftp", "ftp",
        "telnet", "rsync", "mail", "mailx", "sendmail", "openssl",
        # misc side effects / clipboard / app launch
        "osascript", "open", "launchctl", "pbpaste", "pbcopy", "tee", "dd", "say",
    )
)


def _build_env(context_id: str | None) -> dict[str, str] | None:
    """Build the subprocess env, adding ``AGENT_CONTEXT_ID`` when ``context_id`` is set.

    Instance tools (argparse CLIs invoked via Bash, or anything reading its inherited
    env) have no other way to learn which A2A session is calling them — e.g. an
    intake/concern-notification tool wants the real session id instead of "unknown".
    Returns ``None`` (→ the subprocess inherits the parent's env unchanged, asyncio's
    default) when there is no context_id, so we never export an empty-string
    placeholder that a consumer could mistake for a real id.
    """
    if not context_id:
        return None
    return {**os.environ, "AGENT_CONTEXT_ID": context_id}


class ClaudeRunError(RuntimeError):
    """claude finished but reported an error itself (``is_error`` on the result).

    Raised instead of handing the error text on as an answer. Measured 2026-09-27: a
    claude process without credentials ends with ``"Not logged in · Please run
    /login"`` as its result text, and a caller took that for the agent's reply. The
    executor turns this into a FAILED task.
    """


def _raise_if_error(evt: dict) -> None:
    if evt.get("is_error"):
        detail = str(evt.get("result") or evt.get("subtype") or "unknown error")
        raise ClaudeRunError(detail[:300])


_SCOPED_WRITE_TOOLS = "Write,Edit,MultiEdit,NotebookEdit"


def _offer_only(allowed_tools: str) -> list[str]:
    """Argv that offers a peer turn just the tools ``allowed_tools`` names.

    A denied tool is still in the model's list, so it tries it, gets a refusal and
    tells the peer about it, sometimes with an offer to go on after an approval. It
    also sees the MCP connectors of the account ``claude`` runs under. A peer turn
    loads no settings, so ``allowed_tools`` is the whole set it can ever use.
    """
    names = set(re.findall(r"[A-Za-z_][\w-]*", re.sub(r"\([^()]*\)", "", allowed_tools)))
    mcp = {n for n in names if n.startswith("mcp__")}
    return ["--tools", ",".join(sorted(names - mcp)), *([] if mcp else ["--strict-mcp-config"])]


class SubprocessClaudeRunner:
    """Run ``claude -p <prompt> --output-format json ...`` and return the answer."""

    def __init__(
        self,
        *,
        binary: str,
        model: str,
        system_prompt: str,
        working_dir: str,
        extra_read_dirs: list[str] | None = None,
        timeout: float = 90.0,
        allowed_tools: str = "Read,Glob,Grep",
        trust: str = "public",
        timeout_message: str = "The request could not be processed in time. Please try again.",
        empty_message: str = "No answer received from the model.",
        spawn_error_message: str = "The agent is briefly overloaded. Please try again in a moment.",
    ) -> None:
        self._binary = binary
        self._model = model
        self._system_prompt = system_prompt
        # cwd = the agent's grounding dir (public) or the instance repo root
        # (private — see config.py). This CONFINES the read-only file tools
        # (Read/Glob/Grep) to that tree. Instance tools are invoked by ABSOLUTE
        # path (see allowed_tools), so they still resolve from here.
        self._working_dir = working_dir
        self._extra_read_dirs = list(extra_read_dirs or [])
        self._timeout = timeout
        self._allowed_tools = allowed_tools
        # Fail-closed independently of config.py's own normalization: anything
        # other than the literal string "private" is treated as public here too.
        self._trust = "private" if trust == "private" else "public"
        # A peer shares the public argv shape, but loads no project settings: its
        # folder sits inside the instance repo (see _build_cmd).
        self._peer = trust == "peer"
        self._timeout_message = timeout_message
        self._empty_message = empty_message
        self._spawn_error_message = spawn_error_message

    @property
    def failure_messages(self) -> frozenset[str]:
        """The texts returned in place of an answer when the turn failed (timeout, no
        output, no process). They are not the model's words, so the executor never puts
        them to the owner for release."""
        return frozenset(m for m in (self._timeout_message, self._empty_message,
                                     self._spawn_error_message) if m)

    def _build_cmd(
        self, prompt: str, *, stream: bool, resume_session_id: str | None = None,
        scope=None,
    ) -> list[str]:
        """Assemble the ``claude -p`` argv shared by ``__call__`` and ``stream``.

        ``stream`` toggles NDJSON streaming (``stream-json`` + ``--verbose``) vs a
        single buffered JSON document. ``acceptEdits`` (private) and
        ``default`` (public, peer, scoped) both stop interactive prompts so the subprocess
        never hangs.

        ``trust`` (set at construction) selects the argv shape: ``public`` (the
        default, and every argv below unless noted) loads ONLY project settings
        (``--setting-sources project``) and the full public denylist — never the
        host user's ``~/.claude`` allowlist/hooks, which would silently widen this
        internet-facing agent. ``private`` loads ``user,project`` settings (the same
        sources an interactive session has) and a narrower denylist that still keeps
        real recon/secret-store/egress binaries out (see ``_PRIVATE_DISALLOWED_TOOLS``).
        ``resume_session_id``, when given AND trust is private, appends ``--resume``
        for claude-native session continuity; ignored for a public agent.
        """
        cmd = [self._binary, "-p", prompt, "--model", self._model]
        if stream:
            # ``--include-partial-messages`` adds ``stream_event`` frames carrying the
            # model's text deltas AS THEY GENERATE, so the executor can forward them and
            # the visitor sees the answer build up within a few seconds instead of all at
            # once at the end. The terminal ``result`` event still arrives — it stays the
            # authoritative answer, so partial frames are purely additive.
            cmd += ["--output-format", "stream-json", "--verbose", "--include-partial-messages"]
        else:
            cmd += ["--output-format", "json"]
        # ``scope`` (see _runtime/access.py) replaces prompt, tool rules and cwd for one
        # turn, so a peer's turn reads only that peer's folder.
        system_prompt = scope.system_prompt if scope is not None else self._system_prompt
        allowed_tools = scope.allowed_tools if scope is not None else self._allowed_tools
        cmd += ["--append-system-prompt", system_prompt]
        if scope is None:
            for extra in self._extra_read_dirs:
                cmd += ["--add-dir", extra]
        private = self._trust == "private"
        # A peer turn, scoped or not, runs with its cwd inside the instance repo;
        # loading project settings there would pull in the repo's AGENTS.md chain and
        # its tool allowlist. It loads nothing (`--setting-sources ""` loads no
        # AGENTS.md either, verified 2026-10-30, so peer turns stay manual-free).
        if scope is not None or self._peer:
            sources = ""
            cmd += _offer_only(allowed_tools)
        else:
            sources = "user,project" if private else "project"
        denied = _PRIVATE_DISALLOWED_TOOLS if private else _DISALLOWED_TOOLS
        mode = "acceptEdits"
        # Read-only for real, for every turn that is not private (peer, scoped or not,
        # and public, which is also where any unknown trust falls back): acceptEdits
        # would accept writes inside the cwd, which is a peer's folder or the public
        # grounding dir, and a planted file would steer later answers to everyone who
        # may ask (UC-33). ``default`` denies anything not allowed in -p, so the agent
        # keeps exactly its allowed_tools.
        if not private:
            denied = denied + "," + _SCOPED_WRITE_TOOLS
            mode = "default"
        cmd += [
            "--allowedTools", allowed_tools,
            "--disallowedTools", denied,
            "--permission-mode", mode,
            "--setting-sources", sources,
        ]
        if private and resume_session_id:
            cmd += ["--resume", resume_session_id]
        return cmd

    async def __call__(
        self,
        prompt: str,
        *,
        context_id: str | None = None,
        resume_session_id: str | None = None,
        scope=None,
    ) -> str:
        """Invoke claude -p and return the assistant's answer text.

        ``context_id`` (the A2A session id), when present, is exported into the
        subprocess env as ``AGENT_CONTEXT_ID`` — see ``_build_env`` for why.
        ``resume_session_id`` is forwarded to ``_build_cmd`` (private trust only).
        """
        cmd = self._build_cmd(prompt, stream=False, resume_session_id=resume_session_id, scope=scope)
        logger.debug("claude_runner: spawning %s", _describe(cmd))

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=scope.working_dir if scope is not None else self._working_dir,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=_STREAM_LIMIT,
                env=_build_env(context_id),
            )
        except OSError:
            logger.exception("claude_runner: spawn failed (buffered)")
            return self._spawn_error_message
        try:
            out_bytes, err_bytes = await asyncio.wait_for(
                proc.communicate(), timeout=self._timeout
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()
            logger.error("claude_runner: timeout after %.0fs", self._timeout)
            return self._timeout_message

        stderr = err_bytes.decode("utf-8", "replace").strip()
        if stderr:
            logger.debug("claude_runner stderr: %s", stderr[:500])

        raw = out_bytes.decode("utf-8", "replace").strip()
        if not raw:
            logger.warning("claude_runner: empty stdout (rc=%s)", proc.returncode)
            return self._empty_message

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("claude_runner: stdout was not JSON, using raw")
            return raw
        if not isinstance(data, dict):
            return raw
        _raise_if_error(data)
        result = data.get("result") or data.get("text") or ""
        if result:
            return result
        logger.warning("claude_runner: json has no .result field: %s", list(data.keys()))
        return raw

    async def stream(
        self,
        prompt: str,
        *,
        context_id: str | None = None,
        resume_session_id: str | None = None,
        scope=None,
    ) -> AsyncIterator[dict]:
        """Run with ``--output-format stream-json --verbose`` and yield events.

        Yields ``{"kind":"step", "tool":..., "label":...}`` per tool_use block and
        exactly one ``{"kind":"answer", "text":...}`` from the terminal result
        event (or synthesised from accumulated assistant text if none arrives). For
        a private-trust agent, also yields ``{"kind":"session_id", "id":...}`` when
        claude's result carries one, so a caller can pass it back in as
        ``resume_session_id`` on the next turn for native session continuity.

        ``context_id`` (the A2A session id), when present, is exported into the
        subprocess env as ``AGENT_CONTEXT_ID`` — see ``_build_env`` for why.
        ``resume_session_id`` is forwarded to ``_build_cmd`` (private trust only).
        """
        cmd = self._build_cmd(prompt, stream=True, resume_session_id=resume_session_id, scope=scope)
        logger.debug("claude_runner: streaming %s", _describe(cmd))

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=scope.working_dir if scope is not None else self._working_dir,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=_STREAM_LIMIT,
                env=_build_env(context_id),
            )
        except OSError:
            logger.exception("claude_runner: spawn failed (stream)")
            yield {"kind": "answer", "text": self._spawn_error_message}
            return

        answer = ""
        text_fallback: list[str] = []
        answer_yielded = False
        streamed = ""        # text accumulated from partial-message deltas
        emitted_len = 0      # length of ``streamed`` at the last delta yield (throttle)
        try:
            async for raw_line in _readlines_with_timeout(proc.stdout, self._timeout):
                line = raw_line.decode("utf-8", "replace").strip()
                if not line:
                    continue
                try:
                    evt = json.loads(line)
                except json.JSONDecodeError:
                    continue

                etype = evt.get("type")
                if etype == "result":
                    _raise_if_error(evt)
                    answer = evt.get("result") or evt.get("text") or ""
                    usage = usage_of(evt)
                    if usage:
                        yield usage
                    if self._trust == "private":
                        session_id = evt.get("session_id")
                        if session_id:
                            yield {"kind": "session_id", "id": session_id}
                    yield {"kind": "answer", "text": answer or self._empty_message}
                    answer_yielded = True
                elif etype == "stream_event":
                    # Partial-message text delta (``--include-partial-messages``). Accumulate
                    # and emit the running total, throttled so we forward a handful of growing
                    # snapshots rather than one event per token. The widget renders each as the
                    # answer-so-far; the terminal ``result`` remains authoritative.
                    delta = _text_delta_from_stream_event(evt)
                    if delta:
                        streamed += delta
                        if len(streamed) - emitted_len >= _DELTA_MIN_CHARS:
                            emitted_len = len(streamed)
                            yield {"kind": "delta", "text": streamed}
                elif etype == "assistant":
                    for step in _steps_from_assistant_event(evt):
                        yield step
                    for block in (evt.get("message", {}) or {}).get("content", []) or []:
                        if isinstance(block, dict) and block.get("type") == "text":
                            txt = block.get("text") or ""
                            if txt:
                                text_fallback.append(txt)
        except asyncio.TimeoutError:
            logger.error("claude_runner: stream timeout after %.0fs", self._timeout)
        except (asyncio.LimitOverrunError, ValueError) as exc:
            # A single NDJSON line exceeded even the raised buffer limit. Degrade to
            # whatever assistant text we accumulated instead of crashing to FAILED.
            logger.error("claude_runner: stream line exceeded buffer (%s)", exc)
        finally:
            if proc.returncode is None:
                proc.kill()
            await proc.wait()

        if not answer_yielded:
            fallback = "\n".join(text_fallback).strip()
            yield {"kind": "answer", "text": fallback or self._empty_message}


class ScriptError(ValueError):
    """A runner script that cannot be used; the message names the rule and the key."""


_SCRIPT_KEYS = frozenset({"match", "text", "state", "reply", "artifacts", "delay_s"})
_SCRIPT_STATES = ("completed", "input-required", "auth-required", "failed")
_MAX_DELAY_S = 60.0


def _check_rule(rule, where: str, *, needs_match: bool) -> dict:
    if not isinstance(rule, dict):
        raise ScriptError(f"{where}: a mapping (match, text, state, reply, artifacts, delay_s)")
    unknown = sorted(set(rule) - _SCRIPT_KEYS)
    if unknown:
        raise ScriptError(f"{where}: unknown key(s) {', '.join(unknown)}; a script holds replies, never secrets")
    if needs_match and not (isinstance(rule.get("match"), str) and rule["match"].strip()):
        raise ScriptError(f"{where}: match (text the question contains) is missing")
    state = rule.get("state", "completed")
    if state not in _SCRIPT_STATES:
        raise ScriptError(f"{where}: state must be one of {', '.join(_SCRIPT_STATES)}, not {state!r}")
    reply = rule.get("reply", "task")
    if reply not in ("task", "message"):
        raise ScriptError(f"{where}: reply is task or message, not {reply!r}")
    if reply == "message" and (state != "completed" or rule.get("artifacts")):
        raise ScriptError(f"{where}: reply message is a final answer: no state, no artifacts")
    if not isinstance(rule.get("text", ""), str):
        raise ScriptError(f"{where}: text must be a string")
    delay = rule.get("delay_s", 0)
    if isinstance(delay, bool) or not isinstance(delay, (int, float)) or not 0 <= delay <= _MAX_DELAY_S:
        raise ScriptError(f"{where}: delay_s must be between 0 and {_MAX_DELAY_S:.0f} seconds")
    artifacts = rule.get("artifacts") or []
    if not isinstance(artifacts, list) or not all(
            isinstance(a, dict) and isinstance(a.get("name"), str) and a["name"].strip()
            and isinstance(a.get("text"), str) for a in artifacts):
        raise ScriptError(f"{where}: artifacts is a list of {{name, text}}")
    return {"match": str(rule.get("match", "")).strip().lower(), "text": rule.get("text", ""),
            "state": state, "reply": reply, "delay_s": float(delay),
            "artifacts": [{"name": a["name"].strip(), "text": a["text"]} for a in artifacts]}


class ScriptedRunner:
    """Answer from a script instead of ``claude -p`` (``runner.mode: script``).

    The first rule whose ``match`` occurs in the question (case-insensitive) answers;
    ``default`` answers the rest (``OK`` when there is none). Deterministic, so the
    official test suite and the testbed matrix get the same answer every run. A rule can
    end the task ``input-required`` or ``auth-required`` (the answer then carries the
    ``⟦state:…⟧`` line the executor reads, as a model answer would), fail it, add named
    artifacts, wait ``delay_s`` (for cancel tests) or come back as a direct Message.
    """

    takes_question = True

    def __init__(self, rules: list[dict], default: dict) -> None:
        self._rules = rules
        self._default = default

    @classmethod
    def from_file(cls, path) -> "ScriptedRunner":
        import yaml  # noqa: PLC0415, only script mode needs it here
        try:
            data = yaml.safe_load(Path(path).read_text("utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            raise ScriptError(f"runner script {path}: unreadable ({type(exc).__name__})") from exc
        if not isinstance(data, dict):
            raise ScriptError(f"runner script {path}: a mapping with rules and default")
        rules = data.get("rules") or []
        if not isinstance(rules, list):
            raise ScriptError("rules: a list")
        checked = [_check_rule(r, f"rules[{i}]", needs_match=True) for i, r in enumerate(rules)]
        default = _check_rule(data.get("default") or {"text": "OK"}, "default", needs_match=False)
        return cls(checked, default)

    @property
    def failure_messages(self) -> frozenset[str]:
        return frozenset()

    def _rule_for(self, question: str) -> dict:
        q = (question or "").lower()
        return next((r for r in self._rules if r["match"] in q), self._default)

    def direct_reply(self, question: str) -> str | None:
        """The text of a direct Message reply, or None when the answer is a task."""
        rule = self._rule_for(question)
        return rule["text"] if rule["reply"] == "message" else None

    async def _answer(self, rule: dict) -> str:
        if rule["delay_s"]:
            await asyncio.sleep(rule["delay_s"])
        if rule["state"] == "failed":
            raise ClaudeRunError(rule["text"] or "scripted failure")
        if rule["state"] in ("input-required", "auth-required"):
            return f"{rule['text']}\n⟦state:{rule['state']}⟧".lstrip("\n")
        return rule["text"]

    async def __call__(self, prompt, *, context_id=None, resume_session_id=None, scope=None,
                       question: str | None = None) -> str:
        return await self._answer(self._rule_for(question if question is not None else prompt))

    async def stream(self, prompt, *, context_id=None, resume_session_id=None, scope=None,
                     question: str | None = None) -> AsyncIterator[dict]:
        rule = self._rule_for(question if question is not None else prompt)
        text = await self._answer(rule)
        for art in rule["artifacts"]:
            yield {"kind": "artifact", "name": art["name"], "text": art["text"]}
        yield {"kind": "answer", "text": text}


# ---------------------------------------------------------------------------
# Streaming helpers
# ---------------------------------------------------------------------------

async def _readlines_with_timeout(stream, timeout: float) -> AsyncIterator[bytes]:
    """Yield lines from ``stream`` under an overall deadline (StreamReader has none)."""
    if stream is None:
        return
    loop = asyncio.get_event_loop()
    deadline = loop.time() + timeout
    while True:
        remaining = deadline - loop.time()
        if remaining <= 0:
            raise asyncio.TimeoutError
        line = await asyncio.wait_for(stream.readline(), timeout=remaining)
        if not line:  # EOF
            return
        yield line


def _text_delta_from_stream_event(evt: dict) -> str:
    """Return the text of a partial-message ``content_block_delta``, else "".

    ``--include-partial-messages`` wraps raw Anthropic streaming events as
    ``{"type":"stream_event","event":{...}}``. We only want assistant *text* deltas
    (``content_block_delta`` with a ``text_delta``); tool-argument deltas
    (``input_json_delta``) and lifecycle frames (start/stop) carry no answer text and
    are ignored. Shape-tolerant: any unexpected structure yields "".
    """
    event = evt.get("event") or {}
    if event.get("type") != "content_block_delta":
        return ""
    delta = event.get("delta") or {}
    if delta.get("type") != "text_delta":
        return ""
    return delta.get("text") or ""


def _steps_from_assistant_event(evt: dict) -> list[dict]:
    """Extract ``{"kind":"step", ...}`` dicts from an ``assistant`` NDJSON event."""
    steps: list[dict] = []
    content = (evt.get("message", {}) or {}).get("content", []) or []
    for block in content:
        if not isinstance(block, dict) or block.get("type") != "tool_use":
            continue
        tool, label = _label_from_tool_use(block.get("name") or "", block.get("input") or {})
        steps.append({"kind": "step", "tool": tool, "label": label})
    return steps


def _label_from_tool_use(name: str, tool_input: dict) -> tuple[str, str]:
    """Map a ``tool_use`` (name + input) to a (tool, short activity label) pair."""
    if name == "Read":
        path = tool_input.get("file_path") or ""
        return "Read", "Reading " + (os.path.basename(path) if path else "a file")
    if name == "Glob":
        return "Glob", "Searching files " + (tool_input.get("pattern") or "")
    if name == "Grep":
        return "Grep", "Searching content for “" + (tool_input.get("pattern") or "") + "”"
    if name == "Bash":
        command = tool_input.get("command") or ""
        if "book_request" in command:
            return "Bash", "Recording your request"
        if "availability" in command:
            return "Bash", "Checking availability"
        return "Bash", "Running a command"
    return "Other", "Working…"


def usage_of(evt: dict) -> dict | None:
    """Token counts of a ``result`` event as ``{"kind": "usage", ...}``, or None when absent.

    Input counts the cached tokens too, since they were read for this turn. Only the
    counts leave this function, never the text. The A2A journal records them at level
    steps (docs/a2a-journal.md).
    """
    raw = evt.get("usage") if isinstance(evt, dict) else None
    if not isinstance(raw, dict):
        return None
    num = lambda k: raw.get(k) if isinstance(raw.get(k), int) else 0  # noqa: E731
    inp = num("input_tokens") + num("cache_read_input_tokens") + num("cache_creation_input_tokens")
    out = num("output_tokens")
    if not inp and not out:
        return None
    return {"kind": "usage", "input_tokens": inp, "output_tokens": out, "tokens": inp + out}
