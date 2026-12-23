# /promote --all: everything pending, to every upstream

One run over all pending `core`, `org` and `personal` commits, one PR per destination.
It is [`workflow.md`](workflow.md) with a longer list of commits: every step, guard and
scan there applies unchanged. This file holds only what a batch adds.

| Step in `workflow.md` | What `--all` adds |
|---|---|
| after Step 0b | [Drift check](#drift-check-before-the-first-commit) |
| Step 1 | [The window](#the-window) |
| Step 3 | [Three kinds of hit](#three-kinds-of-hit) |
| Step 5 | mixed commits, conflict recipes and scrub rules (below), one temporary clone per destination |
| after Step 5 | [Scan again after scrubbing](#scan-again-after-scrubbing) |
| after Step 7 | [Tag](#tag-the-point) and [After the merge](#after-the-merge) |

## Drift check, before the first commit

Commits can all be promoted while a skill is still missing in the target, or a `user`
skill still sits there. [`drift-detection.md`](drift-detection.md) compares the file
trees. Show the result and ask before fixing. Each fix is its own PR, never part of the
batch. Without someone to ask, log the result and go on.

## The window

```bash
# From the last tag this command set. Tags before 2026-12-23 are called bridge-sync-*.
SINCE=$(git tag --list 'bridge-sync-*' 'bridge-promote-*' --sort=-creatordate | head -1)
[ -z "$SINCE" ] && SINCE="{name}/{branch}"   # first run: the target ref Step 0 fetched
git log "$SINCE..HEAD" --oneline --no-merges
```

`--since <ref>` sets another start.

A commit that mixes two of `core`, `org` and `personal` is refused: split it, or promote
it on its own with Mode B. A commit that mixes one of them with `user` files is not
skipped: take only its shippable paths (below).

## Three kinds of hit

| Hit | Meaning | What happens |
|---|---|---|
| scrubable | a `scrub_rules.<destination>` pattern rewrites it | the commit ships, rewritten |
| adaptable | real content without a rewrite, such as a customer name in an example | this commit waits for this destination; show it as 🟡 with "needs /contribute --adapt" |
| personal data | names, ID numbers | the commit is refused |

One waiting commit does not stop the others. `--no-scrub` switches off only the rewrite,
never the scans.

## Commits that mix CORE or org files with user files

```bash
# Stage everything from the source commit
git cherry-pick -n "$hash"

# DU conflicts will appear if user-paths were deleted in the destination.
# That's fine — we're about to drop them all anyway. Reset everything,
# then re-checkout ONLY the core/org paths from the source commit.
git reset HEAD -- .

# Clean working-tree leftovers from -n cherry-pick (user-scope dirs
# that got added but are now unstaged). Hard-coded list of USER roots:
git clean -fdq work/ identity/personas/ identity/accounts/ \
                identity/mandants/ workflow/calendars/entries.yaml 2>/dev/null

# Re-checkout only the CORE/org paths from the source commit.
# Two cases — most files are identical between seed and destination
# (safe full checkout); a file that INTENTIONALLY diverges (README.md,
# per-tier framing differs) must get the COMMIT'S DIFF applied, not the
# whole seed file. A root CLAUDE.md never gets here: the prefilter drops it.
DIVERGED_FILES="README.md"   # files that differ seed ↔ upstream
for path in $CORE_ORG_PATHS_IN_THIS_COMMIT; do
  if echo " $DIVERGED_FILES " | grep -q " $path "; then
    # Apply only this commit's diff for the file (preserves the
    # destination's own divergent content). --3way escalates to a
    # real conflict if the destination also touched these lines.
    git --git-dir="$SEED_REPO_PATH/.git" format-patch -1 --stdout "$hash" -- "$path" \
      | git am --3way --keep-non-patch
  else
    # Identical between seed and destination → safe to take the seed copy.
    git checkout "$hash" -- "$path"
  fi
done

# Commit the non-diverged paths preserving original author + message.
# (Diverged files were already committed by `git am` above; if every
# path was diverged, there is nothing left to stage and this is skipped.)
git diff --cached --quiet || git commit -C "$hash"
```

**Why the split — never `git checkout <hash> -- file` for a diverged file.**
`git checkout <hash> -- file` is "get the file *out of* that commit", not
"apply that commit's *diff*". For `README.md` the seed and the
upstream hold the file differently on purpose (per-tier framing), so a blind
checkout replaces the upstream's whole file with the seed's — the symptom is a
single commit reporting e.g. `1 file changed, 179 insertions(+), 305
deletions(-)` when the original commit only added ~70 lines. `format-patch -1
| git am --3way` applies just the diff and lets git 3-way-merge it onto the
destination's version; a resulting `UU` conflict is a genuine semantic conflict
to escalate (Conflict recipe **B**), not something to silently overwrite.

Don't use `git cherry-pick "$hash"` (without `-n`) on a mixed commit
— it produces "DU" conflicts on every user-path because the destination
never had those files. The `-n` + selective-checkout pattern sidesteps
the noise.

## Conflict recipes

Three conflict types come up in practice; each has a deterministic recipe.

**A) `DU` — destination doesn't have the file the source modifies**

```bash
# The destination never had this file: take it from the source.
git checkout "$hash" -- "$conflicted_file"
git add "$conflicted_file"
git cherry-pick --continue --no-edit
```

Only for a file the destination never had. One it **deleted** stays deleted: the
filter in `workflow.md` Step 2 already dropped it, so if it shows up here, `git rm` it.

**B) `UU` — both sides modified, divergent structure**

```bash
# Source and destination both edited the file in incompatible ways
# (e.g. seed's 10-step onboarding workflow vs OSS variant's 7-step
# workflow). Auto-merge fails.

# Decision: can the source's intent land in destination's structure?
if SOURCE_CHANGE_FITS_DESTINATION_STRUCTURE; then
  # Take theirs verbatim
  git checkout "$hash" -- "$conflicted_file"
  git add "$conflicted_file"
else
  # Drop the file from this cherry-pick — keep destination's version
  git checkout HEAD -- "$conflicted_file"
  git add "$conflicted_file"
  DEFERRED_FILES+=("$conflicted_file")  # accumulate for commit-message note
fi

git cherry-pick --continue --no-edit

# After cherry-pick succeeds, if files were deferred, amend message:
if [ ${#DEFERRED_FILES[@]} -gt 0 ]; then
  git commit --amend -m "$(git log -1 --format=%B)

Note: ${#DEFERRED_FILES[@]} file(s) deferred — destination has divergent
structure that needs manual adaptation: ${DEFERRED_FILES[*]}"
fi
```

**C) `AA` / merge conflicts in shared content** — escalate to user.
These mean genuine semantic conflict; don't auto-resolve.

## Scrub rules: after the cherry-pick, before the commit is final

The `scrub_rules.<destination>` block in `bridge-config.yaml` defines
auto-rewrites. The skill compiles them into a single `perl -i -pe`
expression and runs it over files touched by the cherry-pick.

```bash
apply_scrub_rules() {
  local dest="$1"
  # Compile scrub_rules.<dest> into a perl substitution chain
  local perl_expr
  perl_expr=$(yq -r "
    .promote.scrub_rules.\"${dest}\" // []
    | map(\"s|\" + .pattern + \"|\" + .replacement + \"|g;\")
    | join(\" \")
  " "$BRIDGE_REPO_PATH/bridge-config.yaml" 2>/dev/null)

  [ -z "$perl_expr" ] && return 0

  # Apply over the just-cherry-picked diff (not the whole tree)
  git diff HEAD~1 --name-only --diff-filter=ACMR -z | \
    xargs -0 -I{} sh -c '[ -f "$1" ] && [ ! -L "$1" ] && perl -i -pe "$2" "$1"' \
                  _ {} "$perl_expr"

  # Fold scrub changes back into the cherry-picked commit
  if ! git diff --quiet; then
    git add -A
    git commit --amend --no-edit
  fi
}
```

Notes:
- Skip symlinks (`! -L`) — perl `-i` errors on directory-symlinks
  (`.claude/skills/`) and aborts the xargs entry.
- Run scrub AFTER cherry-pick, BEFORE the final commit (or `--amend`
  immediately after) so scrub changes don't appear as a separate commit
  in the upstream history.
- DCO sign-off (`git commit --amend -s --no-edit`) happens AFTER scrub
  on open-bridge.

## Scan again after scrubbing

Re-run the safety scan on the **post-scrub** state of each destination
clone — but distinguish new leaks (introduced by our cherry-picks)
from pre-existing leaks (already in the destination branch tip).

```bash
# Scan files that our cherry-picks touched, not the whole tree.
TOUCHED=$(git log origin/<base-branch>..HEAD --name-only --format= | sort -u | grep -v '^$')

for f in $TOUCHED; do
  [ -f "$f" ] || continue
  hits=$(scan_file_against_blocklist "$f" "$DEST")
  if [ "$hits" -gt 0 ]; then
    # Is this leak in lines our cherry-picks added, or already there?
    added_by_us=$(git log origin/<base-branch>..HEAD -p -- "$f" | \
                  grep -E "^\+" | grep -EcI "$BLOCKLIST_PATTERN")
    if [ "$added_by_us" -gt 0 ]; then
      RESIDUAL_NEW_LEAKS+=("$f")
    else
      PRE_EXISTING_LEAKS+=("$f")
    fi
  fi
done
```

**Residual new leaks** (something the scrub_rules didn't catch — typo
in the rule, missed pattern variant): apply the **fixup-and-rebase
pattern** to fold the fix into the original cherry-picked commit so
upstream sees a single clean commit.

```bash
# Manual scrub on residual files
for f in "${RESIDUAL_NEW_LEAKS[@]}"; do
  perl -i -pe "$EXTRA_SCRUB_EXPR" "$f"
  git add "$f"
done

# Find which of our cherry-picked commits introduced the offending line
LEAK_ORIGIN_HASH=$(git log origin/<base-branch>..HEAD --format=%H -- "$f" | head -1)

# Create a fixup commit + autosquash-rebase to fold it in
git commit --fixup="$LEAK_ORIGIN_HASH" --no-edit
git -c sequence.editor=true rebase -i --autosquash "origin/<base-branch>"
```

This produces a history where the leak never appeared — important
because the commit message ends up in the upstream `git log` permanently.

**Pre-existing leaks** (already on the destination branch tip before
this run): don't block the run. Log them, surface for a follow-up
`cleanup/scrub-pre-existing-leaks` PR (see [After the merge](#after-the-merge)).

Hard-fail only if there are residual NEW leaks AFTER fixup, or if the
fixup pattern wasn't applicable (e.g. leak is in commit message — that
requires `git rebase -i --edit` + reword, which is interactive and
should escalate to user).

## Tag the point

After the PRs are open, merged or not:

```bash
TAG="bridge-promote-$(date +%Y-%m-%d-%H%M)"
git tag "$TAG" && git push origin "$TAG"
```

With `--repo <name>` append `-<name>` to the tag, and pass `--since` on the next full run:
the other destinations have not had this window yet.

## After the merge

The scans above prove that this run was clean, not that the destination is. Clone each
merged destination fresh and check it:

```bash
TMP_VERIFY=$(mktemp -d)/verify
git clone --depth=1 -b {branch} git@github.com:{repo}.git "$TMP_VERIFY"
```

Then run the `bridge-leak-check` skill with `--strict-oss --target-dir "$TMP_VERIFY"`. For
personal data or hard-coded internal names it finds there, ask whether to open a separate
`cleanup/scrub-pre-existing-leaks` PR. If not, log the hits.

## When something fails

- **A cherry-pick conflicts:** resolve it in the temporary clone, `git cherry-pick --continue`,
  then scan again.
- **A scan fails:** adapt the source commit on the user branch, or add a scrub rule, and
  start over.
- **`gh pr create` fails:** the branches are pushed, so repeat only that call.
- **A PR cannot be merged after another was squash-merged:**
  [`pr-recovery-patterns.md`](pr-recovery-patterns.md) Pattern 1.
