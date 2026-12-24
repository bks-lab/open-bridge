# Security model of <program>

Read this before you propose a protection, report a weakness or call something a
risk. Judge by these lines, not by the worst case you can imagine.

State: <draft | decided by <owner>, <date>>. A line that starts with `open:` is a
question to the owner, not a rule. How to report a vulnerability: <SECURITY.md>.

## What is protected

The worst loss first, three to five lines.

1. <data, right or service>: <who is harmed, and how, when it leaks, changes or stops>

## Who may do what

| Who | May | May not | Held by |
|---|---|---|---|
| <the owner, their own agents and scripts, a user, another service, a stranger> | <...> | <...> | <the check in the code, `agreement`, or `nothing`> |

## A real incident

Drop other work for one of these:

- <who gets or does what they must not, seen from outside>

A bug, not an incident: <what looks alarming here and is not, because ...>.

## How strict

- Refuse when <...>. Warn when <...>. Say nothing when <the person chose it themselves, ...>.

## Accepted on purpose

Do not propose a fix for these unless the last part has come true.

- <risk>: accepted by <owner, or the document that says so>, because <reason>. Look again when <what would change it>.

## Out of scope

- <attack or duty>: not covered, because <who takes care of it, or why nobody has to>.

## Check your proposal

1. It adds protection: which protected thing, from whom in the table? None: drop it.
   Is it accepted or out of scope above? Name what has changed, or drop it.
2. It opens something up: which incident above can then happen, through whom? None:
   propose it as it is, without extra locks. One: name it and ask the owner.
3. What does it cost the people who use this every day? Say it in the proposal.
