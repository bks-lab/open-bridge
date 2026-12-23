# A message that goes out on a timer

A digest, a reminder, a weekly check: a workload like any other. The command is a small
script that writes the message and hands it to a channel's own send command. The channel
(`infra/channels/<slug>.yaml`) says how to send, the declaration says when and where.

Ask before enabling it: from then on the message leaves without anyone reading it first.

## 1. The script

`infra/channels/scheduled/<slug>/send.sh`, next to an optional `context.md` with the facts
the prompt needs:

```bash
#!/bin/bash
# usage: send.sh <send command...>   the message arrives on its standard input
set -euo pipefail
cd "$(dirname "$0")"
PROMPT="Summarize last week's progress. Under 10 sentences."
MESSAGE=$(claude --print --model haiku "$PROMPT $(cat context.md 2>/dev/null || true)")
[ -n "$MESSAGE" ] || { echo "empty message, nothing sent" >&2; exit 1; }
printf '%s\n' "$MESSAGE" | "$@"
```

The send command resolves its own token at run time. No address or token in the script.

## 2. The declaration

`workload declare <slug> --kind recurring --runtime launchd --host <host>` (or `systemd`,
`cron`), then fill in `schedule`, `execution.command` and `response`. Several times a week
at the same hour are one `rrule`. Different hours are one workload each.

`workload validate <slug>`, `workload provision <slug> --dry-run`, then without
`--dry-run`. `workload reconcile <slug>` answers whether it still runs.

An example with script and declaration: `examples/agency/workflow/workloads/weekend-deploy-check.yaml`.

## Moving an old `_scheduled.yaml`

`infra/channels/_scheduled.yaml` belonged to `/schedule`, which this replaces. Nothing
reads the file any more. Jobs already installed on a machine keep running until removed.
For each entry:

| Old field | New place |
|---|---|
| `name` | `id` and `title` |
| `channel`, `recipient` | the send command in `execution.command`. `response.recipients` names who hears about a failure |
| `cron` | `schedule.rrule` with `delivery_at`. A list of crons at different hours is one workload each |
| `prompt`, `model`, `context` | `send.sh` and `context.md` |
| `enabled: false` | do not provision it |

Provision the new run, check it with `reconcile`, then unload the old
`com.bridge.<slug>` job. Both at once would send the message twice. Delete the file last.
