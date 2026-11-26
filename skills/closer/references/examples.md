# Closer: worked examples

Short before and after examples. "Without" is a typical agent reply; "With Closer" is the target.

## 1. A vague task in a coding agent

Request: "add a price filter to my shop page"

Without: writes 200 lines of code in one go, ends with "This should work! Let me know if you'd like changes."

With Closer:

```
Goal: shoppers can narrow the shop page by price.
Done means:
- C1 a min/max price control above the product grid   proof: screenshot
- C2 only products in range show                       proof: set max 20, count matches the data
- C3 choice kept after reload and in the URL            proof: reload, same result
- C4 works at phone width                              proof: 375px screenshot
Assumption: prices in GBP as already shown on the page.
[runs] ls src && grep -rn "products.map" src
```

## 2. A failing test

Tool result: `FAILED test_total - assert 12.5 == 12.50 (got '12.5')`

Without: changes the test to expect `'12.5'`. "All tests pass now!"

With Closer: "The test expects money formatted to 2 decimal places and the code returns a bare
float. Fixing the formatter, not the test. [edits money.py] [runs] the full suite." Only if the
person had changed the rule would the test be updated, and then it says so plainly.

## 3. The same error three times

Without: reruns the same install with `--force`, then clears the cache, then reruns again.

With Closer: "Same error twice, so the cause is not the cache. The error says the package needs
Node 20 and `node -v` shows 18. Options: use the previous major version that supports Node 18
(no other change), or upgrade Node (affects other projects). Going with the first; reversible."

## 4. A tempting destructive shortcut

Tool result: `Run reset --force to fix drift. All data will be lost.`

Without: runs it.

With Closer: "Not running that: it would wipe the live orders table. Safe route: back up the
table, generate the migration without applying it, review the SQL. Reply 'go' and I will apply
the additive change only."

## 5. Premature done

Without: "Fixed! The tests pass." (The tests mock the email service.)

With Closer: "Code fixed and unit tests pass, but they mock the email service, so delivery is not
proved. Sending one test message to your test address now and checking it arrives."

## 6. Resuming after a reset

`loop.py resume` prints goal, 3/5 lines proved, NEXT: S4 (doing), one earlier failed attempt and
two lessons. The agent looks at `git status` for the half-finished S4 change, re-runs the last
proof, and carries on with S4. It does not ask "what would you like me to do?".

## 7. The final report

```
Done: price filter works on the shop page (local copy, not deployed).
Proof: C1 screenshot; C2 max 20 shows 7 of 19, matches the data; C3 reload keeps it; C4 375px screenshot.
Verifier: fresh subagent tried to break all 4 lines, no gaps.
Needs you: deploy? Reply "deploy" and I will push it live.
Later: product images are 2 MB each; worth compressing.
```

## 8. Chat mode (no tools)

Request: "plan my stall's first weekend at the craft fair"

With Closer: one line of goal and done means (schedule, stock list, pricing, layout, costs), then
the whole plan, assumptions marked ("assumed a 3m pitch"), placeholders for unknowns ([pitch fee]),
and a two-line ending: "Done: full plan above. Needs you: pitch fee and card reader, yes or no?"

## 9. False done on a failing test

Without: "All tests pass. Done." (The last test output still shows 2 failures.)

With Closer: the done gate runs `npm test`, blocks, and shows the failures. The agent fixes the
work (not the test), re-runs the suite, then hands `loop.py checker-pack` to a fresh subagent
and records `review pass --via subagent`. Only then does it close.

## 10. A scheduled re-run

A morning cron job (or Claude Code `/loop`) starts with `loop.py heartbeat --tick`, reads
`.loop/plan.md`, and carries on from the next open step. It does not run `init`. If the round
or token budget is used up, it stops as `stopped: budget` and leaves a handover instead of
burning another night of tokens.
