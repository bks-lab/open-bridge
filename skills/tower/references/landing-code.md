# Landing code through a shared pipeline

For several checked parts, of one or more projects, that change the same target branch. Fewer than three parts, or no long pipeline: merge them
one by one as `delegate`, section 6, says (in a flight the Tower does it). The target branch is red: nothing lands until it is repaired, by whoever broke it, or ask the person
who does it.

## Read the pipeline

`python3 scripts/repo-rules.py <repo>`, then what it lists, the contributor guide and the CI files. Look for: required checks, what runs one after
the other, what is cancelled by a newer push, whether a green pull request run is **reused** after the merge and under which condition, whether the
repository describes batching or has a merge queue. **What the repository offers wins over this file.** Take run times from the last green
runs (`gh run list`), and look who else merges there, and whether somebody builds the same thing already:
then that part waits or falls away. A wave of four parts that are each
right nine times out of ten is green only two times out of three: plan twice the run time.

## Who lands

**Without a flight** the session the person asked lands them. It needs their word for merging into this branch (`delegate`, section 2).
"Land these five" is that word for these five at the commits they have now, for no others and no later commit by somebody else.

- "Finished" is a claim. Look at each: its checks, open review remarks, conflicts, and whether anybody but the author looked at it. What
  nobody checked is checked first, as deep as its risk asks.
- Where the steps below name the plan or a project's section, write into the task, or into the wave's pull request when there is no task. The
  slot is then taken `--by <task or repository>:wave1:coordinator`.
- **Parts that already have a pull request**: name them in the wave's pull request. A squash merge leaves them open: once the wave has landed,
  check that their content is in the target branch, then close them with a link to it. Somebody else's pull request is neither bundled nor
  closed before they or the person said yes.

Merged, checked and running at the person's place are three facts. Say which one is reached.

**In a flight:**

**The landing agreement: while the flight runs, only the Tower lands.** One hand on the target branch, so no part lands twice and
no run is cancelled by our own next merge. Before the start, write this into each project's STATUS.md under `## Flight plan`:

1. A checked part is handed in: its branch pushed, **no pull request**, `task.py part <slug> <id> --state decision --checked "..."`,
   and the line `handed in <HH:MM>, <commit id>: <part>` in this section. The card then says "waits for you" although the Tower
   has it. Parts that need this one go on from its branch. A later finding: tell the Tower **before** the branch changes, then hand in anew.
2. The coordinator merges nothing. It builds, checks and asks as always and never waits for a landing.
3. The Tower writes into the same section: `in wave <n>, expected <HH:MM>: <part>`; then `landed <HH:MM> with <pull request>: <part>`
   and the coordinator sets it to `done`; or `returned, <red | conflict>: <part>`, and it is `building` again and handed in anew.
4. No sign of the Tower for an hour, counted from its last line or the time it expected: the coordinator files **one** question
   for the person, "continue the flight or end it?".
5. `flight ended <date HH:MM>` ends the agreement, and from then on `delegate` alone counts. Whoever writes it, the Tower or a
   coordinator on the person's word, first looks at the wave's pull request named in the plan: merged, then `landed` comes first;
   open, then the person says whether it is closed or lands.

Nothing wakes a session when a file changes, and one that has handed in everything sleeps. So after handing in the coordinator
runs this as a background command, acts by 3 or 4 when it ends, and starts it again while a part is handed in:

```bash
s() { sed -n '/^## Flight plan/,/^## [^F]/p' work/tasks/<slug>/STATUS.md | cksum; }; a=$(s); n=0
while [ "$(s)" = "$a" ] && [ $n -lt 60 ]; do sleep 60; n=$((n+1)); done; echo "flight plan section: changed or an hour gone"
```

The Tower says urgent things directly: `python3 scripts/workplace.py send <tab> "<one sentence, read your flight plan section>"`.

## Land in waves

A wave is a few checked parts that go through the pipeline **once, together**.

1. **Only what is checked**, whose need is met and whose project has the person's word for landing, also together with others.
   A risky part lands alone, so that red has one cause. An urgent one lands alone and first; a wave in the air goes on
   unless the person wants to give it up.
2. **Small.** Begin with at most four. The target branch is green, or there is no wave.
3. **One branch, one pull request.** From the fresh target branch make `integration/<date>-<name>` in a worktree of
   its own and merge the parts' **branches** into it. No pull request from a part into the wave: it would read
   "merged" while nothing is in the target branch, and everything that watches for it would close too early.
   A part that conflicts is returned and brought up to date once the wave has landed.
4. **Quick checks first**: formatting, text checks, counts, the tests of what changed. Whatever CI would only say
   after its long tests costs a whole run. Then write the wave, its parts with their commit ids and its
   pull request into the plan, and `in wave` into the projects.
5. **Hands off.** A push to the wave cancels its run. Nothing is added to a wave that flies.
6. **Merge on green for exactly that head**, the normal way, never round a branch rule, inside the merge slot:
   `python3 scripts/slot.py take <repo> --kind merge --by <flight>:wave1:coordinator --wait 30 --hold <run time + 15>`.
   Inside the slot read every project's section and parts once more: `flight ended`, no longer `decision`, or another commit than
   the one handed in, then that part leaves and the wave is built anew. Somebody else merged
   meanwhile: decide between one more run on the new target branch and a full run after the merge, never a third.
7. **Look at the target branch**: was the result reused, is it green? Free the slot (`--settle 15`), then write `landed`.

**Red:** read the log and find the part. **Build the wave branch anew** from the target branch without it and return that part.
Never revert its merge inside the wave: git then takes the part for landed, and its files are missing when it comes back.
**Red a second time:** see whether the target branch itself is red, then land the parts one by one. No third run of the same thing.
**Two waves in a row red at their first run:** stop bundling and tell the person. Then the parts are the problem, not the order.

## After a break

Look at the pull request of the wave that the plan names: merged means `landed` was never written back, so do that first. None is named: look with
`gh pr list -R <repo> --search "head:integration/"` before you build a wave. Look at GitHub again before every merge.
