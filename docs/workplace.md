---
summary: "Plan the day's work as workspaces with one agent tab per task, and steer the tabs from one place, through a driver so the same Bridge works with any terminal tool or none."
type: guide
last_updated: 2026-12-30
related:
  - ../scripts/workplace.py
  - ../scripts/task.py
  - inbox.md
  - ../skills/briefing/references/control.md
  - ../skills/cmux/SKILL.md
  - bridge-cockpit.md
---

# Workplace

One agent per task, each in its own terminal tab, grouped into workspaces (one per
client, one for the platform, one for everything else), and one place from which you
see and steer all of them. The briefing proposes the day ("two clients, five tabs,
want the whole day open?"), you say yes, and the tabs open with an agent that already
read its task.

```bash
python3 scripts/workplace.py propose            # the plan: workspaces, tabs, why
python3 scripts/workplace.py open               # dry run
python3 scripts/workplace.py open --yes         # hand the plan to the driver
python3 scripts/workplace.py launch --items a,b # dry run: one tab per task slug or inbox id
python3 scripts/workplace.py status             # every tab: task, state, last line
python3 scripts/workplace.py tasks              # every active task: area, priority, blocked, stale
python3 scripts/workplace.py teams              # team recipes: ordered role tabs on one task
python3 scripts/workplace.py send <tab> <text>  # type into one tab
python3 scripts/workplace.py adopt <tab> <slug> # name an open tab after its task
python3 scripts/workplace.py rename <ref> -- <title>            # name one tab of your own (its live ref only)
python3 scripts/workplace.py rename-workspace <ws_ref> -- <title> # name one workspace (its live ref only)
python3 scripts/workplace.py control --yes      # a new agent tab in the control workspace (workplace.control.command, default claude)
python3 scripts/workplace.py new-tab <ws_ref> [--kind agent|shell] [--text=<first sentence>]   # one new chat or shell in a workspace
python3 scripts/workplace.py new-workspace --title=<title> [--kind agent|shell|none] [--cwd=<folder>]   # one new workspace
python3 scripts/workplace.py close-workspace <ws_ref>   # close a workspace and what runs in it (only when you ask)
python3 scripts/workplace.py tidy               # dry run: finished tabs, each with its reason, and the workspaces left empty
python3 scripts/workplace.py tidy --yes --basis <hex>   # close exactly what the dry run listed
python3 scripts/workplace.py tidy --closed      # what tidy closed, with the command that brings each back
```

## Plan and driver are separate on purpose

The **plan** is CORE and knows no terminal. It reads the active tasks
(`work/tasks/`, `work/streams/`, status doing or review), ranks them by recent log
activity, recency and priority, puts each into a workspace (slug pattern first, then
the task's `context:`, then the default workspace) and caps the day at
`max_workspaces` with `max_tabs` each. Blocked tasks and tasks resting longer than
`stale_days` get no tab; the plan names them instead. Every new tab carries the
command that starts its agent (`agent.new`, default Claude Code), a resumable one
the command that resumes the last session (`agent.resume`).

The **driver** is everything a terminal does: list the tabs that are open, open the
plan, type into a tab, rename one. Terminal tools differ completely here, so the
driver is a command the instance points at, and the plan never imports it.
A driver is optional. Without one (`driver: none`) the plan prints the commands to
start by hand, `status` has nothing to report and `send` says so: the same Bridge,
the same plan, no dependency.

## Which terminal: one you can steer through an API

**Recommendation: a terminal the Bridge can drive through an API.** The workplace
needs four things from the terminal: list the tabs that are open (and which agent
waits for you), open a tab with a command in a named workspace, type into a tab, and
rename one. A terminal that only a person can click through gives the Bridge none of
them; it can then only print the commands (`driver: none`).

| Terminal | Steerable through | Driver |
|---|---|---|
| [cmux](https://github.com/manaflow-ai/cmux) (macOS) | CLI and socket API: workspaces, tabs, splits, sidebar status, notifications | ships as [`skills/cmux`](../skills/cmux/SKILL.md), the reference driver |
| tmux, in any terminal app (iTerm, Terminal, Ghostty, VS Code) | `tmux` commands (sessions, windows, `send-keys`, `list-panes`, `capture-pane`) | ships as [`skills/tmux`](../skills/tmux/SKILL.md) |
| WezTerm | `wezterm cli` (spawn, send-text, list) | write one (below) |
| kitty | remote control (`kitten @ launch`, `send-text`, `ls`) | write one (below) |
| none of these | | `driver: none`: the plan prints the commands to start by hand |

cmux is the recommendation because it was built for running many coding agents
side by side: workspaces with colors, tab status the agent itself reports (working,
waiting, needs you), notifications, and an API for all of it. It is also the driver
that ships and is tested, and so far the only one: every workplace feature,
`launch`, teams and the tab steering (`status`, `send`, `adopt`) included, and the
cockpit's tab actions built on them ([`bridge-cockpit.md`](bridge-cockpit.md)), has run
with Claude Code as the agent and cmux as the terminal; `skills/tmux` ships a
second driver. Other agents and
terminals are untested until an issue for that combination says otherwise. The
others are good choices too; their driver is a small program speaking the protocol
below, and the plan, the briefing and the inbox stay exactly the same.

## Configuration

```yaml
workplace:
  driver: none                       # or a driver skill's name (cmux, tmux), or {command: ["python3", "x.py"]}
  drivers: {tmux: {env: {}}}         # optional: the variables a named driver's command runs with
  control: {name: Control}           # the workspace whose session steers the others; the
                                     # cockpit hands it questions through the relay;
                                     # optional `command:` starts an
                                     # agent there when a driver creates the workspace
  workspaces:
    - {name: Bigcorp, contexts: [bigcorp], color: "#1565C0", description: "client work for Bigcorp"}
    - {name: Platform, slugs: ["platform-*"], aliases: [Infra], repos: ["example-org/*"]}
    - {name: Misc, default: true}
  limits: {max_workspaces: 4, max_tabs: 3, stale_days: 10, activity_days: 7}
  tab_names: {payments-incident: Payments}
  team_names: {build: Build, review: Review}   # team or role id -> display name
  teams: {}                          # add or replace team recipes (see Teams below)
  router: {command: "..."}           # only for launch --target auto (see below)
  agent: {new: "claude -n {slug} {prompt}", resume: "claude --resume {session}"}
```

A workspace entry takes `name` (required), `contexts` and `slugs` (which tasks go
there), `default`, `color`, `description` (one line a router reads to place work)
and `aliases` (other titles under which the terminal may already show that
workspace, so an existing one is reused rather than opened twice) and `repos`
(owner/repo globs, any case: an issue or pull request of a matching repository that
has no area of its own stands in this workspace's area on the cockpit's start page
and under its area filter; the first workspace that matches wins).

A task can name its workspace itself with `area:` in its STATUS.md head (a
workspace's `name` or one of its `aliases`, any case). That wins over `slugs` and
`contexts`; an `area:` that names no workspace is ignored and the rules decide.
The cockpit's start page groups its areas by the same match.

`agent.new` gets `{slug}` and `{prompt}` (a short instruction to read the task's
STATUS.md, log rows, commits and open inbox items, report in eight lines and wait),
`agent.resume` gets `{session}`. Any agent CLI that takes a prompt fits.

## Which driver: by name, and per machine

A driver skill announces itself in its `SKILL.md` with one metadata key, the driver
script relative to the skill folder:

```yaml
metadata:
  scope: core
  workplace_driver: scripts/cmux_driver.py
```

`workplace.driver` may then name it (`driver: cmux`, `driver: tmux`, or the name of a
driver skill your instance or org overlay ships), and `workplace.drivers.<name>.env`
gives the variables its command runs with, for a driver that needs one (which app,
which socket). `{command: [...]}` still runs any program that speaks the protocol.

The terminal is a matter of the machine more than of the Bridge: one laptop runs cmux,
another computer tmux, a third none. So one machine may choose its own driver over the
config, kept in `.bridge/workplace.json` (never committed):

```bash
python3 scripts/workplace.py drivers                # the drivers this Bridge has, configured, chosen here, in effect
python3 scripts/workplace.py driver --set tmux      # this machine's choice, over workplace.driver
python3 scripts/workplace.py driver --set none      # no driver here, whatever the config says
python3 scripts/workplace.py driver --clear         # the config again
```

The cockpit offers the same choice under **Settings, On this machine, Terminal**
([bridge-cockpit.md](bridge-cockpit.md#on-this-machine)). A choice whose driver skill is
gone falls back to the config, and `drivers` says so.

## Writing a driver

A driver is a program that reads one JSON object on stdin and writes one on stdout,
the same shape `agents/_runtime/approval.py` uses for owner approval:

| Request | Answer |
|---|---|
| `{"verb": "tabs"}` | `{"tabs": [{"name", "workspace", "ref", "state", "last"}]}`, state one of `working`, `waiting`, `needs-you`, `shell`; optionally `id` (a stable tab id), `is_self` (the tab the caller runs in), `ws_ref` (the driver's own name for the tab's workspace: `workspace:2` in cmux, the session id `$2` in tmux), what `tidy` needs before it closes anything, each left out when the terminal cannot tell it for this tab: `cwd` (the tab's own folder), `agents` (how many sub-agents it runs, 0 for none), `running` (its foreground command, the shell itself when idle; tmux reports `cwd` and `running` for a window of one pane) and `last_active` (ISO time of its last activity); and `state_source` (`hook` or `glyph`: where the state was read. A state read off the title's status glyph is lost once the tab has a title of its own, so the cockpit offers no rename for such an agent tab) |
| `{"verb": "sessions"}` | `{"sessions": {"<tab name>": "<session id>"}}` |
| `{"verb": "open", "plan": {...}, "only": [...] or null, "resume": bool, "here": ref or null}` | `{"report": ["line", ...]}` |
| `{"verb": "launch", "tabs": [{"label", "slug", "command", "workspace", "aliases", "ws_ref"}], "target": "tab" \| "workspace" \| "area", "here": ref \| null}`: `ws_ref` is optional and comes with `area`: the tab goes into exactly that workspace, an unknown ref is an `ERROR` line (cmux and tmux); one `target` key with one of three values, never `auto` (the CLI splits `--target auto` into one `workspace` call and one `area` call) | `{"report": ["line", ...]}` |
| `{"verb": "send", "tab": ref, "text": "..."}` | `{"report": [...]}` |
| `{"verb": "rename", "tab": ref, "title": "..."}` | `{"report": [...]}` |
| `{"verb": "caps"}` | `{"caps": ["tabs", "sessions", "open", "launch", "send", "rename", ...]}`: the verbs this driver serves. A driver that answers without a `caps` list counts as serving the six above; a call that fails (a crash, a non-zero exit, no readable JSON, an `error` key) is no answer: `workplace.py caps` then exits 1 with the driver's error, and the cockpit keeps the last good answer |
| `{"verb": "focus", "tab": ref}` | `{"report": [...]}`: the tab comes to the front |
| `{"verb": "key", "tab": ref, "key": k}` | `{"report": [...]}`: one key into the tab, `k` one of `enter`, `escape`, `y`, `n`, `1` to `9` |
| `{"verb": "screen", "tab": ref, "lines": n}` | `{"text": "..."}`: the last `n` lines the tab shows, plain text, read only. `workplace.py screen` and both shipped drivers let up to 5000 lines through (a shell tab's whole scrollback, which the cockpit's tab history reads; the tab view asks for 400). A tab with an agent shows only its repainted screen, whatever `n` is. Or `{"state": "not-started"}` instead of a text: the tab is there, but the terminal starts it only once a window has shown it, as after a restart of the app. That is a state and no failure: `workplace.py screen --json` passes it on with exit 0 (`{"text": null, "state": "not-started"}`), and the cockpit says so in the tab's place, offers the way to it and asks less often until it runs. A driver recognises its terminal's own refusal for this and answers the state; every other refusal stays an error |
| `{"verb": "close", "tab": ref}` | `{"report": [...]}`: closes that one tab, only ever on an explicit request (`workplace.py close`, `tidy --yes`, one call per tab) |
| `{"verb": "workspaces"}` | `{"workspaces": [{"ref", "title", "color", "color_name", "description", "pinned", "cwd", "branch", "dirty", "pr", "unread", "latest", "statuses"}]}`: the workspaces as the terminal shows them, read only (`workplace.py workspaces --json`; the cockpit's chat as cmux) |
| `{"verb": "control", "control": {...}, "command": "...", "root": "..."}` | `{"report": [...]}`: a new agent tab in the control workspace, which is created when it is missing (`workplace.py control --yes`) |
| `{"verb": "rename_workspace", "workspace": ws_ref, "title": "..."}` | `{"report": [...]}`: one workspace gets that title (cmux: `workspace rename`; tmux: `rename-session` on the session id, with `:` and `.` turned into `_` as tmux does). A ref the terminal does not know is an error, never a guess |
| `{"verb": "move_tab", "tab": ref, "workspace": ws_ref, "index": n}` | `{"report": [...]}`: one tab into another workspace, nothing focused; `index` (from 0) is optional (cmux: `move-surface --focus false`; tmux: `move-window -d` into the session, without an index). The last tab of a workspace is never moved (an `ERROR` line instead): the terminal would drop the emptied workspace |
| `{"verb": "set_color", "workspace": ws_ref, "color": name or null}` | `{"report": [...]}`: a palette colour by its name (see below), `null` takes the colour off (cmux: `workspace-action set-color` with the hex, `clear-color`; tmux has none) |
| `{"verb": "set_description", "workspace": ws_ref, "text": "..." or null}` | `{"report": [...]}`: one line of description, `null` takes it off (cmux: `workspace-action set-description`, `clear-description`; tmux has none) |
| `{"verb": "signal", "workspace": ws_ref, "progress": 0.0-1.0 or null, "label": "..." or null, "status": "..." or null, "color": "#RRGGBB"}` | `{"report": [...]}`: a project's progress (with `label` beside it, as `2 of 8`) and one short status (as `waits for you: 1`) on the workspace's row; what the request leaves null is taken off, and all three null clears both. `color` is optional and comes only beside a status, the hex of a token of the cockpit's design; a driver may ignore it. No focus change and never a notification or a sound. The cockpit's page Projects writes it (`workplace.py workspace-signal`, [bridge-cockpit.md](bridge-cockpit.md#the-projects-in-the-terminal)), only when it changed and only to a driver whose caps name `signal` (cmux: `set-progress <0.0-1.0> --label`, `clear-progress`, and `set-status bridge-project <status> --color`, `clear-status bridge-project`, one status key that belongs to the Bridge; a clear cmux refuses counts as done; tmux has no such row and leaves it out) |
| `{"verb": "new_tab", "workspace": ws_ref, "title": "..." or null, "command": "..." or null}` | `{"report": [...], "ref": "<the new tab>"}`: one new tab in that workspace, nothing focused. No `command` is a plain shell; a `command` is sent the way `launch` sends it (cmux: `new-surface --focus false`, the start marker awaited; tmux: `new-window -d` into the session by its id). The answer carries the ref of a tab that exists, also when its command did not start (an `ERROR` line says so) |
| `{"verb": "new_workspace", "title": "...", "color": name or null, "cwd": "..." or null, "command": "..." or null}` | `{"report": [...], "ws_ref": "<the workspace>", "ref": "<its first tab>"}`: one new workspace with its first tab, nothing focused; `cwd` defaults to the Bridge folder, a colour is a palette name (cmux: `workspace create`, then `set-color`; tmux: `new-session -d`, which has no colour and refuses one, and refuses a name another session has) |
| `{"verb": "close_workspace", "workspace": ws_ref}` | `{"report": [...]}`: closes that one workspace and what runs in it, only on an explicit request, and never the last workspace of a window (cmux) or of the server (tmux): an `ERROR` line instead (cmux: `close-workspace`; tmux: `kill-session`) |
| `{"verb": "browser", "url": "...", "title": "..." or null, "focus": bool}` | `{"report": [...]}`: a page in a browser tab of the caller's workspace (`workplace.py browser --url URL`; the cockpit opens itself so, `bridge-cockpit.py open --via terminal`). A driver that cannot tell the caller's workspace refuses with an `ERROR` line rather than open the page somewhere else |
| `{"verb": "keys", "tab": ref, "keys": [{"text": "..."}, {"key": name}, {"paste": "..."}]}` | `{"report": [...]}`: a keyboard, in order, for the live terminal of the cockpit. `text` is typed as it is, `paste` goes in whole with its lines, `key` is one of `TERM_KEYS` in `workplace.py`: enter, escape, tab, shift+tab, backspace, delete, the four arrows, home, end, pageup, pagedown, ctrl+a to ctrl+z. It must also type into a prompt that holds text and into an open dialog (cmux: `send --force`, `send-key --force`; tmux: `send-keys`). `workplace.py` checks the list before a driver sees it: text holds no control code, so no escape sequence comes through this door |

Every verb after `caps` is optional. A terminal that cannot do one leaves it out of
`caps`, and whoever steers the tabs (`workplace.py`, the cockpit) offers only
what the driver serves. With them the cockpit steers any terminal the same way:
jump to a tab, answer a question with a key, read what a tab shows, type into it
as a keyboard does, close a finished one, open a chat or a shell, open or close a workspace. A `ref` is the driver's own name for a tab (`surface:3` in cmux,
`%3` in tmux): letters, digits and `:%_.@/-`, at most 64 characters.

Rules every driver keeps: it never closes a tab or a workspace on its own (only
`close` and `close_workspace`, which a person asked for); a tab the plan has open already
is reused, never opened twice (`new_tab` and `launch` open one on purpose); `here` is the calling tab, which becomes the
control tab and moves last so no workspace is ever left empty. A driver that fails or
answers something unreadable is reported as a line, never raised, so the plan always
stands. A step the terminal refused is a report line starting with `ERROR`, never a
success line; `open --yes`, `send` and `adopt` then exit 1, so a script or workload
sees the failure the person reads. Names the workplace manages stay as they are. A tab of a task, an inbox item or a
team role is found by its name (the status rows and the session snapshots go by
it), and the plan finds a workspace by its configured name, alias or the control
name (`workplace.workspaces`, `workplace.control`). So the two rename commands
take a live ref only, never a name or a part of one, and refuse (exit 2) to give a
tab a managed name or the name another open tab has, to rename a task, inbox or team tab, to rename a configured
workspace or give a workspace a configured name or one in use, and an empty title,
one over 80 characters or one with a control character:

```bash
python3 scripts/workplace.py rename surface:5 -- Scratch pad
python3 scripts/workplace.py rename-workspace workspace:2 -- Research
```

The title goes after `--`, so a title that starts with a dash is no flag.

Three more commands arrange the workspaces, again by live refs only (exit 2 for a
name, a part of one, a ref that is not open, a verb the driver does not announce in
its `caps`). A configured workspace keeps the colour and description its config
gives it, since opening the plan sets them again:

```bash
python3 scripts/workplace.py move-tab surface:5 workspace:3 [--index 0]
python3 scripts/workplace.py workspace-color workspace:3 Teal        # or --clear
python3 scripts/workplace.py workspace-description workspace:3 -- Release work   # or --clear
```

A fourth puts a project's signal on a workspace's row, by its live ref only and only through a driver whose `caps`
name `signal` (exit 2 otherwise, before the driver hears of it). A progress is a number from 0 to 1, a label and a
status are one line of at most 40 characters each, a colour (`#RRGGBB`) goes only with a status; `--clear` takes both
off. The free texts go glued to their flag:

```bash
python3 scripts/workplace.py workspace-signal workspace:3 --progress 0.25 --label="2 of 8" --status="waits for you: 1"
python3 scripts/workplace.py workspace-signal workspace:3 --clear
```

A description is one line of at most 120 characters. Colours come from one
palette, `COLORS` in `workplace.py`, the sixteen names cmux knows with the hex it
stores for each:

| Name | Hex | Name | Hex | Name | Hex | Name | Hex |
|---|---|---|---|---|---|---|---|
| Red | `#C0392B` | Olive | `#4A5C18` | Blue | `#1565C0` | Magenta | `#AD1457` |
| Crimson | `#922B21` | Green | `#196F3D` | Navy | `#1A5276` | Rose | `#880E4F` |
| Orange | `#A04000` | Teal | `#006B6B` | Indigo | `#283593` | Brown | `#7B3F00` |
| Amber | `#7D6608` | Aqua | `#0E6B8C` | Purple | `#6A1B9A` | Charcoal | `#3E4B5E` |

A workspace in the `workspaces` answer reports its colour as the hex (`color`) and,
for a palette hex, its name (`color_name`, `null` for any other colour). Colours are
compared by that name, never by the hex as typed.

Three commands open and close, again by live refs only (exit 2 for a name, a part of one, a ref that is
not open, a verb the driver does not announce in its `caps`, a title that does not pass the rules of
`rename`, a sentence it cannot carry). They check everything before the driver is asked to make or close
anything; a driver that fails or refuses (an `ERROR` line) is exit 1:

```bash
python3 scripts/workplace.py new-tab workspace:2 --kind shell --title=Scratch --json
python3 scripts/workplace.py new-tab workspace:2 --text="Why is the build red?" --model sonnet
python3 scripts/workplace.py new-workspace --title=Research --color Teal --cwd=/path/to/folder --json
python3 scripts/workplace.py close-workspace workspace:3
```

`new-tab WS_REF` opens one tab in that workspace, `new-workspace --title=T` one workspace with its first tab,
`close-workspace WS_REF` closes a workspace and what runs in it. The free texts (`--title`, `--text`) are glued
to their flag, so a dash at the start is no flag. A title follows the rules of `rename`: not a name the workplace
manages (a task, inbox or team tab, a configured workspace) and not one in use. `--cwd` is an absolute folder that
exists; `--color` a palette name, and the driver must serve `set_color`.

`--kind agent` (the default) starts the configured agent, `workplace.agent.new`, the way `launch` does: `--model`,
`--effort` and the `agent.model` and `agent.effort` defaults work the same. What differs is the prompt. A free chat
has no task, so `--text` is the person's first sentence and the agent's whole prompt, quoted for the shell, or there
is no prompt at all and the `{prompt}` slot goes with its blank. A sentence needs that slot in the template (otherwise
it is refused, the words would be lost); one that starts with a dash is put after `--`. The tab carries
`BRIDGE_TAB_SLUG=chat-<8 hex>` like any agent tab, so it is no control session and takes no question of the
cockpit, and it starts in the Bridge folder (in the `--cwd` folder for a workspace). `--kind shell` starts no
command, the terminal's own shell; a workspace also takes `--kind none`, which is the same thing, since a terminal
cannot make a workspace without a tab. `--text` is for an agent only.

With `--json` the answer is `{"ok": bool, "report": [...], "ref": ..., "ws_ref": ...}` and carries the new refs
(`ref` for a tab, `ws_ref` and `ref` for a workspace), also when a step went wrong after the tab was made
(exit 1, `ok` false): the tab exists, and the caller may open it.

A driver ships as an optional skill or with the tool itself; the plan never
imports it. `skills/cmux` is the reference driver, active only where cmux is
installed:

```yaml
workplace:
  driver: cmux        # the same as {command: ["python3", "${root}/skills/cmux/scripts/cmux_driver.py"]}
```

`driver: {command: [...]}` may use `${root}` for the repository root. A driver skill
announces its script with `metadata.workplace_driver` (above), so a Bridge can name it
and the cockpit can offer it.

## From the briefing to open tabs

With a driver configured, the briefing's `workplace` section proposes one tab per
task, grouped into workspaces. On the person's yes, `workplace.py open --yes`
opens them through the driver; `status`, `send` and `adopt` steer them afterwards.

## Launching chosen items

`workplace.py launch --items A,B [--mode report|go|context|delegate] [--target tab|workspace|area|auto]
[--team T --role R] [--here <ref>] [--model haiku|sonnet|opus] [--effort low|medium|high|xhigh]
[--yes] [--json]` opens one new agent tab (or one
new workspace) per item the person picked. An item is
an active task slug (a directory in `work/tasks/` or `work/streams/`) or an open
inbox item id; an unknown or closed item is an error line, the others still launch,
and the exit code is 1. Without `--yes` it is a dry run that prints, per item, its label,
where the tab would go (`-> this workspace`, `-> new workspace`, `-> <workspace> (area)`)
and the command. Labels are unique within one launch.

`--model` and `--effort` go to the agent as `claude --model <id> --effort <level>`.
An agent template may place them itself with `{model}` and `{effort}`; an empty slot
goes with its flag, so `claude --model {model} -n {slug} {prompt}` starts without
`--model` when none is asked. A template without the slot gets the flag appended,
but only when its program is `claude`, and never beside a `--model` or `--effort`
the template fixes itself: the template wins, and the entry says so in `pick_note`.
`agent.model` (`haiku`, `sonnet`, `opus`) and `agent.effort` name what a launch
that asks for none starts with, the open plan's tabs too; without them, and
without both flags, the command is exactly the template's. The cockpit sets them
from `cockpit.launch_model` (docs/bridge-cockpit.md).

Each tab starts the configured `agent.new` command on an ASCII prompt, by `--mode`:

| Mode | The tab |
|---|---|
| `report` (default) | reads the item, prints at most eight lines and waits; an inbox item already done or overtaken it closes with its finding noted, and changes nothing else |
| `go` | starts on the next step right away, asks before anything that leaves the machine, and closes an inbox item once it is settled; an item already done or overtaken it closes without asking (its finding noted, `reopen` undoes it), and local follow-ups that only record a decision it makes itself |
| `context` | looks for what someone picking the item up would miss (log rows, related inbox items, commits, issues, mails, meeting notes), shows the facts with their sources and writes the essentials back as one note (`task.py note` or `inbox.py note`), changing nothing else |
| `delegate` | coordinates the task by the skill [`delegate`](../skills/delegate/SKILL.md): splits it, hands the parts to sub-agents, has them checked. What it may do says section 2 of the skill; the person's own words for the task stand in `released:` of its STATUS.md. A task only, never an inbox item, and without `--team`, `--resume` and `--start-note`. A tab already open for the task is an error here, since no coordinator started |

A task tab that reaches a result, a question only the person can answer, or a draft
files it once into the inbox (`inbox.py add --from tab:<slug> --kind result|question|draft
--gate only-you --closer person --key tab-<slug>-<topic>`), because the inbox is how
it reaches the briefing and every other reader.

`--target` decides where the tabs go:

| Target | Where |
|---|---|
| `tab` (default) | the workspace of the calling tab (`--here`, else the caller the driver reports); the cmux driver refuses when it cannot find one and never falls back to the selected workspace |
| `workspace` | one new workspace per item, named after its label |
| `area` | the workspace of the item's area, the same one `open` would choose (`workspaces:` by the task's `area:`, then slug, then context, then the default): a task by its own STATUS, an inbox item by the task it is linked to, an unlinked inbox item into the default workspace. A missing area workspace is created once, found by `name` or any of its `aliases`, and the tab goes into it as a named tab |
| `auto` | a router decides area and own workspace per item (below); with `--mode delegate` the topic rule decides instead ([A project goes where its topic is open](#a-project-goes-where-its-topic-is-open)). The driver then gets `workspace` for the items that get their own and `area` for the rest |

The driver receives, per tab, `label` (the tab title), `slug` (the agent session
name), `command` (the full shell command), `workspace` (the area's workspace name)
and `aliases` (its other names). No target ever closes anything. Area names and
aliases match a workspace title regardless of case.

A `command` may be several KB, since it carries the whole prompt. A driver must never type it
raw into a new tab: the tab's shell may still be starting, its terminal then keeps at
most 1024 bytes of a line (MAX_CANON on macOS), and the rest, the Enter included, is
lost, so nothing runs. The cmux driver writes the command to a private launcher file
(`~/.cmuxterm/commands/`, mode 0600, pruned after 7 days) and types only
`/bin/sh '<file>'`. The file first creates a start marker; a tab whose marker does not
appear within `CMUX_LAUNCH_WAIT_SEC` (default 20) becomes an `ERROR` line, never reported
as started. It keeps its label: after a slow shell start the line may still run, and the
label is how a later click finds that agent. Each opened tab's report line names where it
went: `tab <label> (<ref>) in <workspace>`. A restored terminal tab, which is only a `cd`,
has its launcher file sourced (`. '<file>'`), so the directory change reaches the tab's
own shell.

`launch --yes` skips an item whose agent already runs: an item whose agent tab is
open already (a task tab, the same team role, or an inbox item's tab, in any state but
`shell`) is skipped with `already open: <label> (<ref>)`, and `--json` marks it
`"skipped": "open"` with the tab's `ref`. A tab in state `shell` holds no agent (its
command never ran, or the agent ended) and does not block; so a tab that is still starting
(a shell until its agent comes up) does not block either, and a second click from another
session in those seconds can open a second tab. `--again` opens a second tab
on purpose. The router gets at most 45 s, then the rules of `area` stand.

`--target auto` asks a router where each item belongs: one call for all items, with the
configured `workspaces:` (name and description) and one line per item (the task's
`headline:`, else the heading of its STATUS.md, or the inbox summary). It answers with an area per item and whether the item deserves a
workspace of its own (a large piece over several days); everything else goes into its
area's workspace as a tab. The router is any command that reads the prompt on stdin and
prints the JSON answer, so a small model is enough:

```yaml
workplace:
  router: {command: "claude -p --model <small model id> --setting-sources '' --tools '' --no-session-persistence"}
```

An item that already has its place is never asked about: a task with `area:` in its
STATUS.md head, an inbox item with an area (set by a person or by `place`) or with a task.
It goes to that workspace whatever the router would say, and the router hears only the
rest. The default workspace reaches the router marked "only when no other workspace fits",
since a catch-all description reads like a fit for anything. With `--yes`, the router's pick
for an inbox item becomes the item's `area` (an `area` event by `router`, with its why), so
the item and its later starts know where its tab went and why; `--json` names, per item,
who placed it (`placed_by`: `area`, `task`, `rules`, `default` or `router`).

Without a router, or when it fails or names a workspace that is not configured, the
rules of `--target area` stand and nothing gets its own workspace. A dry run with
`--target auto` asks the router too, so it can show the answer: each line reads
`-> <workspace> (router: <why>)` or `-> new workspace (router: <why>)`, and `--json`
keeps `own` and `why` per item. That is one router call, a model call if the router is
one.

Every agent tab, launched or opened by the plan, starts with `BRIDGE_TAB_SLUG=<slug>` in
its environment, so a session, or any tool running in that tab, can tell it was started for
one item rather than as a free session. `status` names the task (`slug`) or inbox item (`item`) a tab works on, and keeps naming it once the item is closed or the task moved to `work/done/` (two month folders back), so a done tab can be told from a working one; an open item with the same label wins.
A task tab's slug is the task slug; an inbox item's tab gets `inbox-<short id>` as its
session name and opens with its summary as the tab name (cut at a word to 30 characters,
then ` · ` and the id's hash, so two items alike get two names; `Inbox <short id>` when it has
no summary). `status` finds an inbox tab by any of these names, and by the names tabs had
before.
The cockpit ([`bridge-cockpit.md`](bridge-cockpit.md)) reads `slug` and `item` from
`status` to tie a tab to the task or inbox row it works on, and uses the same driver
verbs for its tab buttons; without a driver it starts nothing and hands over the
command to start by hand. The relay mod `mods/cockpit-relay` reads `BRIDGE_TAB_SLUG`
itself: in a launched tab it never heartbeats, so an agent tab never takes the
cockpit's questions.

The same router places inbox items: `workplace.py place --items <id>[,<id>]` or
`place --unplaced` (every open item with neither a task nor an area) asks it once which
workspace each item belongs to and writes the answer as the item's `area`
([`inbox.md`](inbox.md)); `--dry-run` writes nothing. `inbox.py add` starts
`place --pending` for a new item when `inbox.place_on_add` is true: after a short wait, one
placer at a time (a lock in `.bridge/cache/`). The router runs in the repository root. An inbox item without a task then launches into
its area's workspace instead of the default one.

`workplace.py tasks [--json] [--all]` lists every active task flat, sorted by priority and then
activity: label, area, priority, score, `blocked_by`, and `stale` (no activity for longer
than `limits.stale_days`). `propose` decides which of them get a tab today; `tasks` is the
whole list, for any UI or script that drives `workplace.py`. Each row also carries what a
card is written from: the `brief:` block as a mapping, the `headline`, `next_who` and
`next_due` of a `next:` mapping, and `progress` {done, total} counted from the `- [x]` and
`- [ ]` lines of the body (none without a checklist), and `placeholder`, true while an open line
still reads as the template's first step ("First step", "First action"). `--all` adds the
backlog; the day plan never sees it.

### A project goes where its topic is open

`launch --mode delegate --target auto` hands a project to a coordinator (skill
[`delegate`](../skills/delegate/SKILL.md)) and puts it into an open workspace that fits by
topic before it opens a new one. No router is asked; the rule is one function,
`topic_fit` in `workplace.py`, so it is easy to change. An open workspace fits a task when

1. the task's `area:` names it (a configured name or alias, or the workspace's title),
2. the rules of `workplace.workspaces` (`slugs`, then `contexts`, never the default) give
   the task that workspace and it is open, or
3. it holds a tab on the same repository (`sync.github.repo` or the `repo` of a part) or of
   the same `context:` as the task.

Names compare by case and surrounding space only. The first fit in that order with room wins:
the coordinator opens there as an `area` tab, with the workspace's `ws_ref`, so a driver never
picks another workspace of the same name. Two open workspaces of the fit's name that no ref
tells apart open nothing for the task (an error line). A workspace is full at
`limits.max_tabs` tabs; it counts once whether its tabs carry a `ws_ref` or not. A new workspace, named after the task, is right
when nothing fits, when the fit is full, or with `--target workspace`. The dry run shows the
choice and the report repeats it:

```
Shop checkout -> Shop (fits: it holds a tab on acme/shop)
Newco onboarding -> new workspace (nothing open fits)
Shop checkout -> new workspace (Shop fits (it holds a tab on acme/shop) but is full (3 of 3 tabs))
```

Here the task for `acme/shop` joins the open workspace "Shop" that holds a tab on that
repository, and a task for a brand-new customer with nothing open gets a workspace of its own.
`--json` keeps `placed_by: topic`, `own` and `why` per item. When the driver gives no tab list,
the area rules decide and nothing gets its own workspace. Every other mode keeps the router.

A delegate launch whose task has no `released:` words in its frontmatter prints one line,
`warning: <slug> has no released: in its STATUS.md, so the coordinator asks for every merge`,
on stderr (and as `warning` in `--json`). It still starts: the warning is there so the person's
own words from the chat get written down first, not after the coordinator has waited days for
a permission it was given.

## Tidying finished tabs

`workplace.py tidy` is a dry run. It lists every tab that is finished, with its reason, every
other tab as `kept: <why>`, and the workspaces that would be empty afterwards. A tab is closed
only when every fact it needs is positively known for that tab. A field the driver does not
send keeps the tab (`kept: cwd unknown`, `agents unknown`, `running unknown`, `session id
unknown`); a missing folder is never replaced by the workspace's folder or the Bridge's. With
drivers that report little, tidy closes little or nothing, and that is correct. A tab is
finished when all of these hold:

- it is not the calling tab. tidy can tell that only when the driver marks the caller
  (`is_self` on every tab) or `--here REF` names it; without either, `tidy --yes` refuses;
- it does not work or ask (state `waiting` or `shell`). An agent tab (`waiting`) reports
  `agents: 0` and has a known session id. A shell tab counts as idle only when its foreground
  command (`running`) is the shell itself: vim, a dev server or ssh keep it;
- its task is done (in `work/done/`, two month folders back) and no pull request of it
  (`sync.github.pull_requests`, the `pr` of a part) is open or unreadable; or its inbox item is
  closed; or it belongs to neither and has been idle longer than `limits.stale_days` (the
  driver's `last_active`, else the newest write to its agent session's transcript);
- its own `cwd` loses nothing: `git status` there is empty and HEAD is reachable from origin's
  default branch (`refs/remotes/origin/HEAD` as last fetched; a branch not merged there, an
  unpushed commit, a detached HEAD with a commit on no branch, or an unknown default branch keep
  it). In the Bridge itself the branch is the person's, and only changes under the tab's own
  paths count. Every part of its task that has a branch must have its worktree clean and
  published too; a part in a repository whose worktrees are not visible from the tab's folder
  keeps it. A folder outside git has nothing to lose, unless a part has a branch.

A squash merge git does not see as merged keeps the tab as well. The dry run ends with the
command to close what it listed, carrying a mark of that set:

```bash
python3 scripts/workplace.py tidy --yes --basis 3f2a9c0d1e4b5a67
```

The mark proves only that the set is unchanged since the dry run: `tidy --yes` refuses without
it, and when the finished tabs changed (run the dry run again and look). It is not a person's
yes. Running `tidy --yes` is the person's step; an agent shows the dry run and leaves it there.

`tidy --yes` closes each tab through the driver's `close` verb, one call per tab, and stops at
the first failure. Before each close it appends a record to `.bridge/workplace-closed.jsonl`
(refused when `.bridge` or the file is a link, or lies outside the Bridge; a file it cannot
write closes nothing): name, workspace, refs, task or item, folder, session id and the command
that brings it back, `agent.resume` on that session in the folder the session ran in (its
transcript's `cwd`, else the tab's own), every value quoted. Each record goes from `closing` to
`closed`, or to `failed` with the driver's answer. `tidy --closed` lists them with their state.
A workspace it emptied is closed (`close_workspace`) only when the terminal still lists it with
no tab left. A driver whose `caps` do not name `close` makes the command say `this driver
cannot close; close by hand` and close nothing; without a terminal driver tidy says there is
none. Names, titles and refs are printed with their control characters escaped, so a tab name
cannot forge a line.

## Teams: several role tabs on one task

`workplace.py teams [--json]` lists the team recipes: an ordered group of roles that work
on one task, each in its own tab. Five ship as defaults: `build` (implement, review) for
features, bugs and refactors; `tdd` (tests, implement, review); `research` (evidence,
counter, summary); `reply` (context, draft, never sent) for customer communication; and
`ops` (diagnose read-only, then fix after asking). `team_names` in the `workplace:` block
renames teams and roles for display, `teams` adds or replaces whole recipes, each
`{id: {label, for_types: [...], roles: [{id, name, mode, brief}]}}` with `mode` `report`
or `go`. A `go` role starts on its part right away; a `report` role reports what it finds
in at most eight lines and changes nothing on its own. `--mode` does not apply to a role
tab: given together with `--team` it is ignored, with a note on stderr.

`launch --items <slug> --team <id> --role <id>` opens one role's tab, labelled
`<task label> · <team label> <role name>` with the session name `<slug>--<team>-<role>`
(both carry the team, since `build` and `tdd` share role names), in the same workspace
rules as any launch. Roles start one at
a time, when the person asks for the next one; they hand over through
`<task dir>/team.md`, where each role appends what it did and what the next one needs.
`status` names the task, team and role of such a tab, by its label or by the session
name the agent later titles it with. Inbox items have no team.

## Where tab state comes from

`status` shows what only the terminal knows: is the agent working, waiting for input,
or asking for a permission. What a tab has *achieved* (a finding, a question for you,
a draft, a result) does not come from the terminal: the agent files it in the inbox
(`docs/inbox.md`), the same place a scheduled job or a peer Bridge files theirs. That
keeps status equally good with any driver, and with none.
