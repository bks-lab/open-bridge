#!/bin/bash
# Shim for skills/a2a. Resolves its own real path through the discovery symlink,
# so it can be called from anywhere inside the Bridge.
set -euo pipefail
here="$(cd "$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")" && pwd)"
# `a2a.sh journal ...` reads the A2A journal (docs/a2a-journal.md), `a2a.sh round ...` asks several
# peers one question (references/rounds.md); everything else is a2a.py
if [ "${1:-}" = "journal" ]; then
  shift
  exec python3 "$here/scripts/a2a_journal.py" "$@"
fi
if [ "${1:-}" = "round" ]; then
  shift
  exec python3 "$here/scripts/a2a_round.py" "$@"
fi
exec python3 "$here/scripts/a2a.py" "$@"
