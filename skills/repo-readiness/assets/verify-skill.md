---
name: verify
description: "Prove a change to <program> in the running <app | service | command> and try to break it. Use before calling a change to <what people see or call> done, and before asking for review. Not for a change to documentation alone."
---

# Verify a change in the running program

The tests say whether the code does what the tests expect. This says whether the
change works for a person. Both are needed.

Everything here runs on this machine with test data. Never verify against production.

## 1. Start it

<Commands from a fresh checkout to the running program. Own port, own data folder
or own build per branch, so that a parallel session keeps its own. How to see that
it is up. What to do when it does not start.>

## 2. Walk the changed path

Do what the person does, in the place where they do it. For a bug, reproduce it
without the fix first, then repeat the same steps with it.

<The roles, platforms or modes a change can reach, and how to get into each.>

## 3. Try to break it

Pick what fits the change and add what only this change can get wrong:

- the same action twice, and a stop halfway,
- empty, very long and unusual input, <the limits of this program>,
- without the right to do it, <how a refusal looks here>,
- <what broke before and no test caught>.

## 4. Report

Say what you ran and what you saw, one line per check, with a screenshot when a
person can see the change. Name what you did not check and why. If it did not
start, give the error, and do not call the change done.

Stop what you started. <Where the report goes: pull request, issue.>
