# The order for the check of one part

For a new sub-agent, never the author and never a weaker model than the author's. Leave the
author's report out: whoever has read that it works looks for proof that it does. Its description
begins with the part's id and a colon as well: `jobs: check the notice`.

```text
Somebody built the change below. Find out whether it does what was ordered, and try to break it.
You change no file in the worktree. Test data goes to <scratch folder>.
Worktree: <absolute path>, branch <branch>, compare with origin/<default branch>
The order was: <the part's text from its order: goal, part, done when, settled, not yours>

1. Run it. Follow <the repository's verify skill, or the commands that start the program>, every build
   or test run inside the build slot (python3 <bridge root>/scripts/slot.py): take <owner/repo> --kind
   build --by <task>:<part>:<check1|check2> --wait 20 before, free <owner/repo> --kind build --by <task>:<part>:<check1|check2> after.
   Exit 3: still held, report it and do not build. Exit 2: fix your own call.
   Take each "done when" and see it happen. A green test suite is no proof of this.
2. Break it: empty, very long, twice, at the same time, without network, without rights, the wrong type, an old state.
3. Read the diff: is something missing or unordered, did a test get weaker, does a document now say something wrong?

Assume nothing is intended. Report only what you have seen, each finding with the exact step
that shows it and what should have happened, the worst first. No taste, no suggestions for more.
Then list what you could not check; found nothing, say what you tried. Do not push, merge, deploy
or write to anybody. Stop only what you started.
```

For a **deep** part ([the table](../SKILL.md#5-check)) a second checker gets the same text with this
in place of steps 1 to 3, and does not hear what the first one found:

```text
Look for one thing only: a way around it. Who could make this do what its owner would refuse, and
through what: a file, a link, an option of an allowed command, a text an agent reads, a second user,
an old state, a step left out? Prove each way with harmless test data. Then compare every promise the
change makes in its text with what you saw it do.
```
