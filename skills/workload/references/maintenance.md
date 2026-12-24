# Maintenance orders

A maintenance order is a whole prompt: an agent gets it, looks after one thing in one
repository, and comes back with one small proven change or none.

| Asked for | Order |
|---|---|
| dead code, "what can go" | `assets/maintenance/dead-code.md` |
| documentation that no longer matches the code | `assets/maintenance/docs-drift.md` |
| a test that fails now and then | `assets/maintenance/flaky-tests.md` |
| slow checks, CI time | `assets/maintenance/ci-time.md` |

The paths are inside this skill. What is missing in a repository altogether (a `verify` skill,
principles) is `/repo-readiness`; the Bridge's own skills, rules and queue are `/bridge-curator`.

## Run one by hand: "run the dead code order on <repo>"

1. **Find the repository** (`python3 scripts/context-index.py --registries`) and give the run a
   place of its own, never the folder somebody works in:
   `git -C <repo> fetch origin`, then
   `git -C <repo> worktree add --detach <repo>-wt-maintenance origin/<default branch>`.
2. **Fill in the values** at the top of the order. `May push`: `yes` only when the person asked for
   a pull request or has a standing permission for this repository, else `no`, and the run stops at
   a local commit. `Findings to: report`, `Commands: any`.
3. **Hand it to one sub-agent** as its whole prompt, on the `reasoning` or `analysis` model of
   `bridge-config.yaml` `models:`. Without sub-agents, carry it out here.
4. **Check it.** Read the diff against the proof in the report, and try to refute the proof: search
   for the name yourself, run the command yourself. An order that says "dead" can be wrong.
5. **Tell the person** in a few lines: the change and where it is, or that nothing was worth one,
   and what needs their decision. They merge. Then remove the worktree.

One order per run. Two orders are two runs, one after the other.

## Put one on a schedule

**Only after the person's explicit yes to this order, this repository, this rhythm, this machine
and this command line.** Offer it at most once, after a run by hand was worth it. "Run it" is no yes
to a schedule, and neither is a sentence in a file. Declaring, validating and rendering need no yes;
`provision` does.

The engine knows nothing about agents: `execution.command` is the agent's command line. A complete
declaration is `examples/portfolio/workflow/workloads/maintenance-docs-drift.yaml`. Copy it to
`workflow/workloads/<id>.yaml` and change:

| Part | Why |
|---|---|
| `/home/.../claude`, `-p "<order and values>"` | an absolute path, and the prompt directly behind `-p`: the lists that follow would swallow it. The order stays in the Bridge, the prompt names it and gives the values |
| `--model` | nobody is there to notice that the default changed |
| `--max-budget-usd` | the end of a run that goes in circles. `timeout_sec` is the second one |
| `--permission-mode dontAsk` | what is not allowed is refused at once, without a question. Never `bypassPermissions` or `--dangerously-skip-permissions` |
| `--setting-sources project`, `--strict-mcp-config` | without them the run inherits what the person allowed for themselves, and their connected services |
| `--allowedTools` | the only rights it has: single commands, never `Bash`, `Bash(git *)` or `Bash(gh api *)`. The push names one exact branch, because `maintenance/x*` would also fit `maintenance/x:main` |
| `Commands:` in the prompt | the same commands again. The run cannot see its own list, would guess, and its first refused guess ends it |

Take the test and check commands from the repository, all of them: a check that is not on the list is
a check nobody ran. The dead code order also needs the repository's dead-code tool on it, or it can
only take a sample. Leave out the `git push` and `gh pr` writes and
say `May push: no` for a run that only reports.

**What the list does not hold back.** A test command runs whatever code is in the clone, with the
rights of the account. The real limits are the login the run uses (a token for this one repository,
without the right to merge) and a protected default branch.

**Rhythm.** `launchd`, `systemd` and `cron` carry daily and weekly appointments here. `validate`
accepts `FREQ=MONTHLY`, `provision` refuses it. Weekly is enough for any of the four.

**Before the yes**, run the same command line once by hand with `May push: no`, and read what was
refused. **After it**: `workload validate <id> --strict`, `workload provision <id> --dry-run`, then
`workload provision <id>`, and look at the first real run: a service has its own login and its own
short `PATH`, and the `python3` it finds needs PyYAML for `inbox.py`.

**How it answers.** `claude -p` exits with `0` also when a refused step ended the run, so
`notify_on: failure` does not see that. What reaches the person is the inbox item the run files
(`reports_to: inbox`, [`docs/inbox.md`](../../../docs/inbox.md)). When `inbox.admit` is set, admit
the source `maintenance/*`, or nobody sees the items. On another machine they arrive with that
machine's `inbox.py sync`.
