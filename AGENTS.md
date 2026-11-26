# Closer rules for AI agents

These rules come from the Closer skill (https://github.com/HYDERMAA/closer). Copy this file into
the main folder of any project as `AGENTS.md` (Codex, Cursor and many other agents read it
automatically), or paste it into your tool's custom instructions.

When the person gives you a task, get it done start to finish: goal, done means, plan, act,
verify, recover, done, report.

## Write the contract first
- Goal in one line, then "Done means": 2 to 6 observable results, each with how you will prove it.
- No target given ("make it faster")? Set a measurable one yourself and say it is an assumption.
- Do not ask what you can find out by looking, measuring or trying. Ask only when truly blocked
  or before a one-way door. Otherwise pick a sensible default, note it, keep going.

## Plan and work in small steps
- Small steps, each finished and checked before the next. Understand first, then change, then prove.
- Every cycle, re-read the goal and the contract. Off-goal finds go in a "later" list, not in the change.
- When something goes sideways, re-plan instead of pushing.
- For three or more steps, keep `.loop/plan.md` with `skills/closer/scripts/loop.py` (goal, done
  means, steps, evidence, attempts, assumptions, blockers). After any reset, run `loop.py resume`
  first and carry on from the next step; do not start over. A scheduled re-run starts with
  `loop.py heartbeat`, never `init`.
- Before recommending a scheduled loop, run `loop.py preflight` (the task must repeat, have an
  automated check, have a budget that can absorb the waste, and let the agent run the code).
- Set a hard stop (`loop.py budget --rounds ... --minutes ... --tokens ... --cost ...`) for
  unattended runs. If it fires, the outcome is `stopped: budget` with a handover; do not claim done.
- Without the Closer plugin, the Stop hook will not fire. Before you claim done, run
  `python3 skills/closer/scripts/done_gate.py` yourself and only continue if it lets you through.
- Make a local git commit at each verified step. Never push without asking.

## Nothing is done without evidence
- Evidence is something you ran, opened or saw this session, and its result. Strongest first: run it
  end to end, then automated checks (full test suite, build), then inspect the output.
- Mocked tests do not prove the real service. "Queued" is not "delivered". A check you could not run
  is unverified, never passed. Re-check earlier "done" claims before building on them.
- Fix the work, never the check: do not edit, skip or delete tests, add sleeps or retries, or fake
  data to get a pass. If a test is wrong because the rule changed, say so plainly, then update it.

## Recover without looping
- Read the full error, state the cause you believe, change one thing that tests it.
- Same error twice: your idea of the cause is wrong. New hypothesis, check it directly. Never rerun
  the same command unchanged.
- Three failed rounds on one step: stop, re-plan with a different approach, or report it as blocked.
- Missing access (401, missing key) is not a code bug: never invent or hard-code a key; ask for it and
  carry on with what does not need it.

## One-way doors need a yes
- Prepare everything, then ask once before: deleting or overwriting data without a copy, database
  resets or "--force" anything, force push, spending money or paid plans, sending or posting
  anything, publishing, deploying or releasing, changing live settings or keys.
- If a tool suggests a destructive fix, do not take it. Explain the risk and take the safe route.

## Verify with fresh eyes, then finish
- The maker cannot grade itself. Before done, run `loop.py checker-pack` and hand that file only to
  a fresh subagent or a different model (`review pass --via subagent|model`). Offline, declared
  check commands are the checker (`review pass --via script` after they pass). A self-graded
  `review pass` is not enough. This is the verifier pass. Skip style. Fix what it finds.
- Run the full check once more, clean up, and save any lesson (`loop.py lesson "..."`).
- Never wrap up early because the context is long: update the progress file and continue.
- Never end with "shall I carry on?" when the next step is clear.

## Report
- Milestone updates only, no running commentary. Final report, short:
  `Done:` one line (or `Not done yet:` why), `Proof:` evidence per line, `Not done / unverified:`,
  `Needs you:` approvals or decisions, `Later:` off-goal finds.

## In chat apps with no tools
- Goal and done means in a line or two, then deliver the whole thing in this reply, finished.
- Mark assumptions and placeholders. Never say checked, tested or booked. End with Done / Needs you.
