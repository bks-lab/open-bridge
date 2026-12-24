---
name: verify-bridge
description: >-
  Proves a change to open-bridge in a running Bridge with invented data and tries to break it, before it is called done or sent for review: cockpit, script, skill, rule, hook, onboarding.
  Trigger: "/verify-bridge", "verify the bridge", "try it in a running Bridge".
metadata:
  scope: core
---

# Verify a change in a running Bridge

CI and `python3 scripts/check-all.py` are required and no proof: neither uses a Bridge. The fast tier also skips the
test suites and `python3 scripts/build-cockpit-demo.py --check` (run it after a change in `scripts/web/`).
Never verify against the user's instance, and send nothing.

## 1. Build a Bridge to try it in

In the checkout with the change. This copies its CORE files, committed or not, plus the invented data of
`examples/portfolio`, without that example's `AGENTS.md` and `CLAUDE.md`: they replace the manual under test.

```bash
export SB="$(mktemp -d)/bridge" PORT=8953
bash skills/onboard-sim/assets/build-sandbox.sh "$PWD" "$SB"
(cd examples/portfolio && cp -R bridge-config.yaml ecosystem.yaml identity infra workflow protocols work "$SB/newcomer/")
git -C "$SB/newcomer" checkout -q -b user/sam
mkdir -p "$SB/bin" "$SB/home" && for t in python3 node; do ln -s "$(command -v $t)" "$SB/bin/$t"; done
cat > "$SB/run" <<EOF
#!/bin/sh
cd "$SB/newcomer" && exec env -i HOME="$SB/home" PATH="$SB/bin:/usr/bin:/bin" PYTHONUSERBASE="$(python3 -m site --user-base)" LANG=en_US.UTF-8 PYTHONDONTWRITEBYTECODE=1 "\$@"
EOF
chmod +x "$SB/run"
```

Run everything through `"$SB/run"`: a plain call reads the real `~/.claude`, `gh` login and calendar, and the example
inbox holds commands such as a merge. Keep `$SB` and `$PORT` for later shell calls. After a fix, stop the server and
build again. A new file missing in the copy is ignored by git or not routed as CORE.

## 2. Walk the changed path

Do what the person does. For a bug, see it fail first, in a copy built from a checkout of `origin/main`.

**Cockpit page or server**

```bash
"$SB/run" python3 scripts/bridge-cockpit.py enable
"$SB/run" python3 scripts/bridge-cockpit.py start --port $PORT --json
"$SB/run" python3 scripts/bridge-cockpit.py status --json    # expect "can_launch": false, no agent tab can start
"$SB/run" python3 scripts/bridge-cockpit.py url              # login link, good once, for a minute
```

Open the link in a real browser (skill `browser`, or `uv run --with playwright python <your script>`). Skip the welcome
dialog of the first visit. Click the thing, reload, then read the file it should have written under
`$SB/newcomer/work/`. Look at screenshots, wide and 390 pixels wide. `?mock=1` and the website demo never reach the
server. If `start` says the port is taken, take another: what answers there is someone else's server.

**Script**: run it with real arguments, for example `"$SB/run" python3 scripts/inbox.py list`, and read what it wrote.

**Skill, rule or manual text**: the question is whether an agent that was not told follows it. Ask a fresh session what
a person would type, never "follow the new rule".

```bash
CLAUDE="$HOME/.local/bin/claude"   # or where yours is installed; a terminal app's wrapper fails under this PATH
(cd "$SB/newcomer" && env -i HOME="$HOME" USER="$USER" ZDOTDIR="$SB/home" PATH="$SB/bin:/usr/bin:/bin" \
  PYTHONUSERBASE="$(python3 -m site --user-base)" LANG=en_US.UTF-8 "$CLAUDE" -p "good morning" \
  --setting-sources project --strict-mcp-config --no-session-persistence \
  --allowedTools Read Glob Grep 'Bash(python3 scripts/*)' 'Bash(git status*)' 'Bash(cat *)' 'Bash(ls *)' \
  --disallowedTools 'Bash(python3 scripts/system-discovery.py*)' 'Bash(git push*)' \
  --output-format stream-json --verbose < /dev/null > "$SB/fresh.jsonl")
grep -o '"type":"tool_use".\{0,200\}' "$SB/fresh.jsonl"; tail -1 "$SB/fresh.jsonl"
```

It uses the person's login and tokens. Judge by the tool calls, not by the answer: none where the text demands one is
a failure. Run it twice and say which model ran (first line of the file). For onboarding, ask `hi` on `main` without
`bridge-config.yaml` in the copy, and keep the system scan denied: it reads this computer, not the copy.

**Hook or push guard**: provoke the case it must refuse and the one it must allow, in a copy. For the push guard:

```bash
S="$(mktemp -d)/sim"
bash skills/onboard-sim/assets/build-sandbox.sh "$PWD" "$S"
bash skills/onboard-sim/assets/run-scripted-newcomer.sh "$S/newcomer"
bash skills/onboard-sim/assets/assert-no-leak.sh "$S"
```

## 3. Try to break it

Pick what fits the change, and add what only this change can get wrong:

- the same action twice, a reload or a server stop halfway,
- an empty `work/`, a broken YAML file, a config without the new key, umlauts and a very long title,
- `theme: professional-de` and `language: {conversation: de}`, and the team-shaped data of `examples/agency`,
- no `gh`, no terminal driver, no network: the answer says so and does not look like "nothing to do",
- Windows: a Mac or Linux run proves nothing about it, and CI tries only the setup there, so say "not tried",
- the cockpit without sign-in: `/api/state` answers 401 and a foreign `Host` header 403.

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:$PORT/api/state
curl -s -w ' %{http_code}\n' -H 'Host: evil.example' http://127.0.0.1:$PORT/api/health
```

## 4. Report

One line per check: what you ran and saw, with a screenshot when a person can see the change (machine pages may read
this computer: look before it goes public). Name what you did not try. If it did not start, give the error and do not
call the change done. Stop what you started (`"$SB/run" python3 scripts/bridge-cockpit.py stop`), delete your copies.
