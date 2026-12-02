"""The cause of a failed run, as the run's own output named it. Pure.

The guard script writes each run's output to `<state_dir>/<id>.out`, overwritten
per run, beside the trace line that says the run failed. Until 2026-12-02 the
notifier read only the trace, so every failure arrived as "run failed (exit 1)"
and a person had to open the output to learn what one line there said. On
2026-12-01 that line was an expired CLI login, four runs in a row.

`extract` picks that line; `known` names the few causes common enough to be
said in plain words (the words themselves live in the notifier's texts, so an
instance can say them in its own language).
"""
from __future__ import annotations

import re

#: Longest cause a message carries. A line longer than this is a dump, not a cause.
MAX_LEN = 200

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

#: A leading moment the line was stamped with: ISO, or `date`'s default form.
_STAMP = re.compile(
    r"^\s*(?:\[?\d{4}-\d{2}-\d{2}[T ][\d:.,]+(?:Z|[+-]\d{2}:?\d{2})?\]?"
    r"|(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\w*\.?\s+\w+\.?\s+\d{1,2}\s+[\d:]+(?:\s+[A-Z]{2,5})?\s+\d{4})"
    r"\s*:?\s*")

#: Words a line uses when it reports a problem.
_ERRORISH = re.compile(
    r"error|fehler|failed|failure|fatal|exception|traceback|denied|refused|"
    r"not found|cannot|can't|unable|timed? ?out|expired|invalid|unauthori[sz]ed",
    re.IGNORECASE)

#: A line that only repeats the exit code the trace already carries.
_EXIT_ECHO = re.compile(
    r"^(?:\W*(?:fehler|error|failed)\W*)?(?:exit(?:ed)?(?:\s+(?:code|status))?|rc)\s*[:=]?\s*-?\d+\W*$",
    re.IGNORECASE)

#: The traceback's frames; the cause is the exception line after them.
_FRAME = re.compile(r'^(?:Traceback \(most recent call last\):|\s+File ".*", line \d+|\s{2,}\S)')

#: Secrets a log line may carry. Replaced before anything leaves the machine.
_SECRETS = (
    re.compile(r"(?i)(authorization\s*:\s*(?:bearer|basic|token)\s+)\S+"),
    re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"(?i)\b((?:token|password|passwd|secret|api[_-]?key|access[_-]?key)\s*[=:]\s*)\S+"),
    re.compile(r"()\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{12,}"
               r"|xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16})"),
)

#: Causes common enough to be said in plain words, first match wins.
KNOWN = (
    ("claude_login", re.compile(
        r"claude auth login|claude setup-token|CLAUDE_CODE_OAUTH_TOKEN|"
        r"Failed to authenticate.*(?:login|time limit)", re.IGNORECASE)),
    ("github_auth", re.compile(
        r"gh auth login|Bad credentials|github\.com\S*.*\b401\b|\b401\b.*github", re.IGNORECASE)),
    ("network", re.compile(
        r"Could not resolve host|Name or service not known|nodename nor servname|"
        r"Network is unreachable|No route to host|Connection refused|Connection timed out",
        re.IGNORECASE)),
)


def _redact(line: str) -> str:
    for pattern in _SECRETS:
        line = pattern.sub(lambda m: m.group(1) + "[redacted]", line)
    return line


def _clean(line: str) -> str:
    line = _ANSI.sub("", line).rstrip()
    return _STAMP.sub("", line, count=1).strip()


def extract(output: str) -> str:
    """The one line of a run's output that says why it failed, or ""."""
    lines = [_clean(raw) for raw in (output or "").splitlines()]
    lines = [x for x in lines if x and not _EXIT_ECHO.match(x)]
    raw = [_ANSI.sub("", r) for r in (output or "").splitlines()]
    frames = {_clean(r) for r in raw if _FRAME.match(r)}
    candidates = [x for x in lines if x not in frames]
    if not candidates:
        return ""
    errorish = [x for x in candidates if _ERRORISH.search(x)]
    picked = errorish[-1] if errorish else candidates[-1]
    picked = _redact(picked)
    if len(picked) > MAX_LEN:
        picked = picked[: MAX_LEN - 1].rstrip() + "…"
    return picked


def known(line: str) -> str:
    """The key of a cause common enough to have plain words, or ""."""
    for key, pattern in KNOWN:
        if line and pattern.search(line):
            return key
    return ""
