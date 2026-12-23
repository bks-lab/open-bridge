"""Public-endpoint hardening of the claude -p runner argv (hermetic).

``--permission-mode acceptEdits`` auto-allows engine-classified read-only shell
INDEPENDENT of ``--allowedTools``, so the runner ships an explicit deny-list
backstop and loads project-only settings. These lock that argv so a refactor
can't silently widen an internet-facing agent. No subprocess is spawned — only
argv assembly is exercised.
"""
from __future__ import annotations

from _runtime.runner import _DISALLOWED_TOOLS, _SCOPED_WRITE_TOOLS, SubprocessClaudeRunner

_WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


def _runner(**kw):
    return SubprocessClaudeRunner(
        binary="claude",
        model="sonnet",
        system_prompt="PERSONA",
        working_dir="/tmp",
        allowed_tools="Read,Glob,Grep",
        **kw,
    )


def test_denylist_blocks_known_exfil_and_recon_binaries():
    for binary in (
        "curl", "wget", "nc", "ssh", "scp", "security", "sqlite3",
        "base64", "openssl", "git", "osascript", "pbpaste", "defaults", "cat",
    ):
        assert f"Bash({binary}:*)" in _DISALLOWED_TOOLS, f"{binary} must be denied"


def test_python3_stays_allowed_for_scoped_tools():
    # Scoped instance tools run as `python3 <abs>/tool.py`; python3 must NOT be denied.
    assert "Bash(python3:*)" not in _DISALLOWED_TOOLS


def test_build_cmd_hardens_public_endpoint():
    cmd = _runner()._build_cmd("hello", stream=False)
    assert "--disallowedTools" in cmd
    deny = cmd[cmd.index("--disallowedTools") + 1]
    assert "Bash(curl:*)" in deny and "Bash(security:*)" in deny
    # project-only settings — never widen via the host user's ~/.claude
    assert cmd[cmd.index("--setting-sources") + 1] == "project"
    # read-only for real: acceptEdits would accept writes inside the grounding dir
    # (the cwd), so a visitor could plant text that steers later answers (UC-33).
    assert cmd[cmd.index("--permission-mode") + 1] == "default"


def test_public_turn_cannot_write():
    cmd = _runner()._build_cmd("hello", stream=False)
    denied = cmd[cmd.index("--disallowedTools") + 1].split(",")
    for tool in _WRITE_TOOLS:
        assert tool in denied, f"{tool} must be denied for a public agent"


def test_public_turn_keeps_its_allowed_tools():
    tools = "Read(//g/**),Bash(python3 /t/availability.py:*)"
    cmd = SubprocessClaudeRunner(binary="claude", model="m", system_prompt="p",
                                 working_dir="/g", allowed_tools=tools)._build_cmd("q", stream=False)
    assert cmd[cmd.index("--allowedTools") + 1] == tools


def test_unknown_trust_is_read_only_like_public():
    cmd = _runner(trust="pivate")._build_cmd("hello", stream=False)
    assert cmd[cmd.index("--permission-mode") + 1] == "default"


def test_private_trust_keeps_accept_edits():
    cmd = _runner(trust="private")._build_cmd("hello", stream=False)
    assert cmd[cmd.index("--permission-mode") + 1] == "acceptEdits"
    denied = cmd[cmd.index("--disallowedTools") + 1].split(",")
    assert "Write" not in denied


def test_unscoped_peer_turn_cannot_write():
    # trust: peer without a per-peer folder is read-only like a scoped peer turn
    # (UC-33): its cwd is the shared folder every allowed peer reads from.
    cmd = _runner(trust="peer")._build_cmd("hello", stream=False)
    assert cmd[cmd.index("--permission-mode") + 1] == "default"
    denied = cmd[cmd.index("--disallowedTools") + 1].split(",")
    for tool in _WRITE_TOOLS:
        assert tool in denied


def test_unscoped_peer_turn_loads_no_project_settings():
    # The peer's folder sits inside the instance repo; project settings would pull
    # in the repo's AGENTS.md chain and its tool allowlist, as for a scoped turn.
    cmd = _runner(trust="peer")._build_cmd("hello", stream=False)
    assert cmd[cmd.index("--setting-sources") + 1] == ""


def test_public_turn_still_loads_project_settings():
    cmd = _runner(trust="public")._build_cmd("hello", stream=False)
    assert cmd[cmd.index("--setting-sources") + 1] == "project"


def _offered(cmd: list[str]) -> set[str]:
    return set(cmd[cmd.index("--tools") + 1].split(","))


def test_peer_turn_is_offered_only_the_tools_it_may_use():
    # A denied tool is still offered, so the model tries it and then reports the refusal
    # or asks the peer for an approval. A tool that is not there is not tried.
    cmd = _runner(trust="peer")._build_cmd("hello", stream=False)
    assert _offered(cmd) == {"Read", "Glob", "Grep"}
    assert "--strict-mcp-config" in cmd      # the owner's own connectors are no peer's business


def test_peer_turn_keeps_bash_for_an_instance_tool():
    tools = "Read(//g/**),Bash(python3 /t/read_page.py:*),Bash(python3 /t/work.py)"
    cmd = SubprocessClaudeRunner(binary="claude", model="m", system_prompt="p", working_dir="/g",
                                 trust="peer", allowed_tools=tools)._build_cmd("q", stream=False)
    assert _offered(cmd) == {"Read", "Bash"}
    assert cmd[cmd.index("--allowedTools") + 1] == tools


def test_peer_turn_keeps_a_named_mcp_tool():
    cmd = SubprocessClaudeRunner(binary="claude", model="m", system_prompt="p", working_dir="/g",
                                 trust="peer", allowed_tools="Read,mcp__kb__search")._build_cmd("q", stream=False)
    assert _offered(cmd) == {"Read"}
    assert "--strict-mcp-config" not in cmd


def test_peer_turn_without_tools_is_offered_none():
    cmd = SubprocessClaudeRunner(binary="claude", model="m", system_prompt="p", working_dir="/g",
                                 trust="peer", allowed_tools="")._build_cmd("q", stream=False)
    assert cmd[cmd.index("--tools") + 1] == ""


def test_public_and_private_turns_keep_the_default_tool_set():
    for trust in ("public", "private"):
        cmd = _runner(trust=trust)._build_cmd("hello", stream=False)
        assert "--tools" not in cmd and "--strict-mcp-config" not in cmd
