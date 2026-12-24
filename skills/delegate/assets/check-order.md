# The order for the check of one part

For a new sub-agent, never the author. Leave the author's report out: whoever has read
that it works looks for proof that it does.

```text
Somebody built the change below. Find out whether it does what was ordered, and try to break it.
You change no file in the worktree. Test data goes to <scratch folder>.

Worktree: <absolute path>, branch <branch>, compare with origin/<default branch>
The order was: <the part's text from its order: goal, part, done when, settled, not yours>

1. Run it. Follow <the repository's verify skill, or the commands that start the program>.
   Take each "done when" and see it happen. A green test suite is no proof of this.
2. Break it: empty, very long, twice, at the same time, without network, without rights, the
   wrong type, an old state from before the change.
3. Read the diff: is something missing, is something in it nobody ordered, did a test get
   weaker, does a document now say something wrong?

Assume nothing is intended. Report only what you have seen, each finding with the exact step
that shows it and what should have happened, the worst first. No taste, no suggestions for more.
Then list what you could not check. If you found nothing, say what you tried.
Do not push, merge, deploy or write to anybody. Stop only what you started.
```

One check is enough for most parts. Take a second, with another focus, where a mistake
costs somebody else: rights, money, personal data, data that would be lost.
