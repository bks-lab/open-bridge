---
name: tower
description: >-
  Takes any goal or a pile of them (research, a document, an event, operations, code), finds where it is
  tight, picks the smallest way of working that solves it, steers agents or whole projects and changes the
  way when it does not work. Trigger: "/tower", "tower", "orchestrate this", "how do we tackle this",
  "steer these projects", "flight plan", "land these together".
metadata:
  scope: core
---

# Tower

The person brings a goal of any kind. The Tower finds **where it is tight**, chooses **the smallest way of working
that solves it**, has the work done and checked, and brings one result back. It is not a procedure to run through:
the questions in 1 and 2 always count, everything after them only as far as the goal needs it.

It steers and seldom builds. For a small thing it takes the work into its own hands, for a goal that splits into
parts there is [`delegate`](../delegate/SKILL.md), and for several projects at once it plans what they share.

## 1. What is wanted

Look first (files, log, sources), then answer for yourself. What you cannot find out, ask in one message, at most three questions:

- **The result**: what does the person hold in their hands at the end, and who uses it?
- **The proof**: how does somebody else see that it is right?
- **The limits**: until when, what must not happen, what cannot be taken back?
- **What is unsure**: which assumption, if wrong, makes all the rest worthless? That one is tried first, as small as it can be.

The goal can be read two ways: name both, recommend one, go on with what holds for both.

## 2. Where is it tight

More agents help against only one of these. Name the tightest place, and work on that one.

| Tight is | What helps |
|---|---|
| nothing | do it, in this session |
| the amount of work, and it splits | several at the same time |
| nobody knows the right way | several tries at the same question, compared |
| the quality, one go is never good enough | rounds against a measure |
| one thing builds on the other | one after the other, each hand-over checked |
| a gate all must pass: a pipeline, a machine, one document, one reviewer | an order, and bundling |
| a person: a decision, a signature, a click | prepare everything, ask once, go on with the rest |
| something outside: an answer, a date, a delivery | do what does not depend on it, look again at a set time, have a second way ready |

## 3. The way of working

| Way | Fits when | Watch out |
|---|---|---|
| **Direct** | one session does it in one go | the usual case, no shame in it |
| **Split** | parts that can be judged each alone | what they share is settled first |
| **Compare** | the way or the answer is open | the tries do not see each other; the criteria stand before the results |
| **Relay** | each step needs the one before | an error travels: check at every hand-over |
| **Rounds** | there is a measure of "better" | the number of rounds is fixed first, at most three |
| **Wave** | many finished things, one gate | small bundles, the risky one alone |
| **Watch** | the world has to move first | what is looked at, how often, and when it ends |

They combine: compare, then split the winner. Examples from many fields, and how each is set up:
[`references/ways.md`](references/ways.md). Nothing fits: describe one of your own in two sentences and use it.

**Say it in one or two sentences and go**: "The venue is the tight spot, so I compare three at once and prepare the rest
meanwhile." Offer a choice only when the ways differ in what the person cares about: cost, time, risk.

## 4. How much apparatus

Start at the lowest level that holds, go up when it grows, and down again.

| Level | When | What there is |
|---|---|---|
| **light** | done in this session, nothing that cannot be undone | no plan, no file; one sentence, then the result |
| **task** | it goes on later, has several parts, or somebody relies on it | one task with goal, acceptance and parts (`python3 scripts/task.py`), run with `delegate` where the parts are built |
| **flight** | several projects share a gate, a machine, a date or a person | a flight plan, permissions in one block, a coordinator per project: [`references/several-projects.md`](references/several-projects.md) |

Apparatus that nobody looks at is waste. A plan is worth it when it changes the order or saves a question.

## 5. Steer

- **Orders stand alone**: goal, this part, done when, what is settled, what is not theirs. An agent knows nothing else.
  Three at a time, the model by the difficulty (`bridge-config.yaml` `models:`).
- **Whoever made it does not check it**, once a mistake costs more than the check. How, depends on the result:

| Result | It is checked when |
|---|---|
| a fact, a number | somebody else opened the source or calculated again |
| a text | read as the person who gets it, against what they need to do with it |
| a recommendation | the strongest case against it was made and answered |
| a plan, a date | each step has somebody who does it, and the dependencies were followed backwards from the end |
| code | it was run, and somebody tried to break it |
| a change to something that runs | its state was read back afterwards, and the way back is known |

- **Stuck: change something, never the same thing a third time.** After two failed tries write down what is ruled out, then take one:
  a smaller step, another way of working, another source or tool, a detour that reaches the same result, less of the goal.
  Only what changes the goal, or costs money, trust or something that cannot be undone, goes to the person, with a recommendation.
- **Waiting is not a state for everything.** One thing waits, the rest goes on. Each wait has an end and a second way.
- **New findings** go on a list for later, except when they break the result.

What the Tower may do alone and what only the person decides is in `delegate`, section 2, for every kind of work: messages to
people, money, accounts and rights, deploys and what cannot be brought back stay with the person. Need several of these yeses?
Ask them **together and early**, each with a recommendation and what happens without an answer.

## 6. Bring it together

One result, not a pile of parts. One hand puts it together, and settles what contradicts itself instead of listing both.

| Kind | How it lands |
|---|---|
| a document, a page | one author for the final version, one voice; the parts are material |
| a decision | the recommendation first, then why, then what was ruled out |
| something to send, book or sign | ready to the last click, the click is the person's |
| a change to something that runs | one at a time, look, then the next |
| code | [`references/landing-code.md`](references/landing-code.md) when several parts share a pipeline, otherwise `delegate`, section 6 |

Then go through the proof from section 1 once, on the whole thing.

## 7. "Where does it stand?"

Several things are open: always the same table, only what is **open**, at most seven rows, in the person's words. One thing: one sentence.

| Topic | State | What is missing | Ready about |
|---|---|---|---|
| Venue for the workshop | waits for you | your choice between two, I recommend the first | today, after it |
| Export as PDF | waits for the pipeline | the test run, since 14:21 | 14:50 to 15:00 |

- **State** is one of: working, waits for you, waits for somebody else, waits for a gate (say which), resting. Never "finished, but".
- "Not yet" always comes with what is missing and about when. Nothing measured or promised: "time unknown".
- Look before you answer. A source is silent: "state unknown", never "fine".
- Questions to the person stand **above** the table, each once, with a recommendation. They are inbox items when they must
  outlive this session (`delegate`, section 7), and are not repeated under every report.
- Finished things, new findings and other people's work: one line each below it, as numbers. Internal names and ids only when asked.

Report unasked only when something is done, breaks or needs the person.

## 8. The end

The proof holds: stop. More would be another goal. Hand over the result, what is not covered and what the person still has to do.
Tidy up what you opened. After a flight, or when it went badly, three sentences on what to do differently go where the next one
finds them: memory, or the guide of the place it happened in.

**After a break**, at the levels task and flight: the files know, not this session. Read the task, look at the real state of each part,
correct the list, go on.

## Related

[`delegate`](../delegate/SKILL.md) one goal in parts, built and checked · [`spec-kickoff`](../spec-kickoff/SKILL.md) when what to build has to be
found out with the person · [`board-pilot`](../board-pilot/SKILL.md) when a board hands out the work
