#!/bin/bash
# usage: send.sh <send command...>   the message arrives on its standard input
set -euo pipefail
cd "$(dirname "$0")"
PROMPT="Check if any deployments happened since Friday 18:00. Report service health, error rates and anomalies. If nothing needs attention, say: All clear."
MESSAGE=$(claude --print --model sonnet "$PROMPT $(cat context.md)")
[ -n "$MESSAGE" ] || { echo "empty message, nothing sent" >&2; exit 1; }
printf '%s\n' "$MESSAGE" | "$@"
