# The ways of working, with examples

Read the row that fits, not the whole file. The examples are invented. Each way says how it is set up, when it is over
and what to change when it does not work.

## Direct

One session, one go. Over when the proof holds. It does not work: usually the goal was bigger or less clear than it looked.
*Example: a reply to a supplier, a formula in a sheet, a look into why a job failed last night.*

## Split

Cut so that somebody who sees only one part can say whether it is right. Settle first what the parts share: terms, format, sources,
the reader. One hand joins them. It does not work: the parts wait for each other, then it is a relay, or cut along another line.
*Example: a market overview, one agent per competitor with the same eight questions. A move to a new office: contracts, network,
furniture, people, each with its own list and one shared calendar.*

## Compare

The same question to two to four agents that do not see each other, each with **another starting point** (cheapest, safest, fastest, or
"what if the assumption is wrong"), not the same prompt again. Write the criteria down first. Somebody else judges. Take the best
one and what the others had that it lacks. It does not work: all are alike, then the starting points were; all are bad, then the question is.
*Example: three outlines for a talk. Two explanations for falling numbers, each with what would disprove it. Three venues.*

## Relay

Each step gets a checked result, not a transcript. Name for each hand-over what must be true. The most uncertain step is tried once at small
scale before the first is done in full. It does not work: an early error shows late, then check earlier, not more.
*Example: interviews, then themes, then report. Collect receipts, match them, prepare the return for the tax adviser.*

## Rounds

Maker and checker in turn, against a measure that stood before: a reader's questions, a test set, a list of requirements. Fix the number
of rounds, at most three. A round that brings little is the last one. It does not work: the same objections come again, then question the
approach and not the wording.
*Example: a proposal read by "the buyer" and "their lawyer". A prompt against twenty real cases. A training plan against last month's results.*

## Wave

Finished things that must pass one gate. Bundle what is alike and low in risk, send the risky one alone, change nothing while a bundle is in
the gate. It does not work: bundles come back, then the things were not finished.
*Example: five questions to one busy expert in one message instead of five. Twenty contracts to one legal reviewer, the standard ones first.
Several changes through one test pipeline: [`landing-code.md`](landing-code.md).*

## Watch

Say what is looked at, where, how often, what counts as a change, and when watching ends. Prepare the next step for each likely outcome.
Use what the Bridge has: an inbox item with a due date, `waits_for` when it should come up once something has happened, `closes_when`
only when nothing is left to do then ([`docs/inbox.md`](../../../docs/inbox.md)); a workload for something regular. An inbox item wakes no session:
write into it what the second way is, so that whoever opens it can start it.
It does not work: nothing moves by the date, then the second way starts.
*Example: an offer that was sent, a ticket at a provider, prices for a trip, a running migration.*

## Mixed

Most larger goals change their way as they go. Plan the first one well and only name the next.
*Example, a customer workshop in four weeks: **compare** three concepts today, the person chooses. **Split** into content, venue, invitations.
**Watch** the replies. **Rounds** on the slides with a trial listener. The invitation waits for the person's click.*
*Example, a service that fails at night: **direct**, read the logs. Cause unclear: **compare** two explanations. Found: a **relay** of fix, trial
on a copy, change with the way back ready, then **watch** two nights.*
