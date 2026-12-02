<a name="top"></a>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme/hero-dark.svg">
  <img src="assets/readme/hero-light.svg" alt="Closer: give it the task, it closes it. A free skill that writes what done means, works step by step, proves every step, recovers without looping, asks before anything risky, then reports with the proof." width="100%">
</picture>

<p align="center">
  <a href="#install"><b>Install</b></a> &nbsp;·&nbsp;
  <a href="#how-it-works">How it works</a> &nbsp;·&nbsp;
  <a href="#hard-gates-in-claude-code">Hard gates</a> &nbsp;·&nbsp;
  <a href="#what-it-fixes">What it fixes</a> &nbsp;·&nbsp;
  <a href="#tested-not-guessed">Results</a> &nbsp;·&nbsp;
  <a href="#compared-honestly">Compared</a> &nbsp;·&nbsp;
  <a href="#faq">FAQ</a>
</p>

<p align="center">You give your AI a job. It says "done". It is not done. <b>Closer makes it finish, and prove it.</b></p>

<br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme/specs-dark.svg">
  <img src="assets/readme/specs-light.svg" alt="At a glance: 57% of held-out checks met with Closer vs 51% with no skill (+6 points, 95% range -9 to +22); development 59% vs 60%; 3 Claude Code hooks: done gate, guard, reload; 30 multi-step test tasks, 10 held out; 120 automated tests; runs in 6 places; free, MIT licence." width="100%">
</picture>

<br>

## Install

Pick the tool you use. Every option is free.

<table>
<tr>
<td width="50%" valign="top">

<img src="assets/readme/badge-claude-code.svg" height="30" alt="Claude Code">

Type these two lines into Claude Code. This also turns on the [hard gates](#hard-gates-in-claude-code).

```
/plugin marketplace add HYDERMAA/closer
/plugin install closer@closer
```

</td>
<td width="50%" valign="top">

<img src="assets/readme/badge-agents.svg" height="30" alt="Codex, Cursor and other agents">

Any app that reads skills. One command:

```
npx skills add HYDERMAA/closer
```

</td>
</tr>
<tr>
<td width="50%" valign="top">

<img src="assets/readme/badge-claude-ai.svg" height="30" alt="Claude.ai">

Web, desktop or phone app. Three steps:

1. Download [`closer.zip`](https://github.com/HYDERMAA/closer/releases/latest). Do not unzip it.
2. Turn on **Settings > Capabilities > Code execution**.
3. Upload the zip under **Plugins** (once called **Customize**).

</td>
<td width="50%" valign="top">

<img src="assets/readme/badge-chat-apps.svg" height="30" alt="ChatGPT, Gemini or any chat app">

One copy and paste:

Copy the box in [`paste-into-chat.md`](paste-into-chat.md) into your app's custom instructions. It fits ChatGPT's 1,500 character limit.

</td>
</tr>
</table>

<details>
<summary><b>Other ways: by hand, Cursor rule, AGENTS.md</b></summary>

<br>

**By hand, for any skill-aware agent**

```bash
git clone https://github.com/HYDERMAA/closer.git
mkdir -p ~/.claude/skills
cp -r closer/skills/closer ~/.claude/skills/
```

Codex and other agents read `~/.agents/skills/` instead. Copying the skill by hand does not turn on the hooks; see [Hard gates](#hard-gates-in-claude-code).

**Cursor:** copy [`.cursor/rules/closer.mdc`](.cursor/rules/closer.mdc) into your project's `.cursor/rules/` folder.

**Codex, Cursor, Aider and others:** copy [`AGENTS.md`](AGENTS.md) into your project's main folder.

</details>

<br>

## The problem

AI agents are now good at doing the work. They are bad at **finishing** it. They say "all tests pass" after running one file. They forget half the job after the chat gets long. They retry the same broken fix five times. They run `git reset --hard` to "clean up". They stop and ask "shall I carry on?" when you are asleep.

The fix that works is not a longer list of rules. In one public test, a 3,500-word CLAUDE.md still let the agent claim done on failing tests in **6 of 8 runs**; a small Stop hook that actually runs the tests brought that to **0 of 8** ([r/ClaudeCode](https://www.reddit.com/r/ClaudeCode/comments/1ww3knt/claude_kept_telling_me_all_tests_pass_after/)). Closer gives your agent good habits **and** the hard gates.

<br>

## How it works

<picture>
  <img src="assets/readme/bp-loop.svg" alt="Blueprint 1, the loop. 1: write the contract, the goal and what done means, each with how it will be proved. 2: plan small steps in .loop/plan.md. 3: re-read the goal, act, then verify with real evidence. 4: record the result and commit. 5: a fresh-eyes verifier pass checks every line of the contract. 6: report Done, Proof, Not done, Needs you, Later." width="100%">
</picture>

1. **Contract first.** The goal and a short list of what done means, each with how it will be proved. If something is unclear it makes a sensible assumption, writes it down and carries on. It only asks when it truly cannot go on.
2. **Plan.** Small steps in `.loop/plan.md`, a plain file you can open at any time.
3. **Work in cycles.** Re-read the goal, do one step, check it with real evidence (a test run, a screenshot, a command's output), write down what happened.
4. **Independent checker.** Before saying done, a separate check (a fresh subagent or a different model, given only the goal, the contract, the evidence and the diff) tries to prove each line is not done. The maker grading itself is not enough. Offline, your declared check commands are the checker.
5. **Report.** Bottom line first: Done, Proof, Not done or not checked, Needs you, Later. Short milestone updates along the way, not a running commentary.

### When things go wrong

<picture>
  <img src="assets/readme/bp-recover.svg" alt="Blueprint 2, recovery without looping. An error comes in. Read it in full and form one idea of the cause. Try a fix that is different from anything tried before. The same error twice means the idea was wrong: pick a new one. After three failed rounds on one step: stop, write down what was tried, and either work on something else or ask you with the options." width="100%">
</picture>

Never the same fix twice. Same error twice means a new idea. Three failed rounds on one step means it stops and tells you what it tried, instead of going round in circles. It **never** makes a check pass by weakening it: no deleting tests, no skipping them, no loosening what they test.

### Long jobs, resets and lessons

<picture>
  <img src="assets/readme/bp-memory.svg" alt="Blueprint 3, resets, memory and lessons. Everything that matters lives in .loop/: the contract, the plan, the evidence and the lessons. When the chat is compacted or a new session starts, it re-reads the file and carries on from the next step, re-checking the last finished one first. Lessons learnt are written to .loop/lessons.md and read at the start of the next job." width="100%">
</picture>

The task lives in files, not in the chat. After compaction, a crash or a new session, `loop.py resume` (or the automatic reload hook) puts the goal, the next step and the lessons straight back. Each finished job adds what it learnt to `.loop/lessons.md`, so the next job starts smarter.

<br>

## Hard gates in Claude Code

<picture>
  <img src="assets/readme/bp-gates.svg" alt="Blueprint 4, hard gates in Claude Code. The done gate is a Stop hook: when Claude tries to finish, it reads .loop/, runs the check commands you declared and sends Claude back to work if anything is unproved or failing, at most three times. The guard is a PreToolUse hook: it reads every shell command before it runs, blocks commands that wreck a computer and asks you first before resets, force pushes, publishing, deploys and database drops." width="100%">
</picture>

The plugin turns on four small hooks. Each runs a Python file using only the standard library.

| Hook | When it runs | What it does |
| --- | --- | --- |
| **Done gate** (Stop) | Claude tries to finish | Reads `.loop/`. If a line of the contract has no proof, the verifier was the maker grading itself, the checker's pass is stale because files changed after it, or a declared check command fails, Claude is sent back with the exact gap. It meters the session transcript, so token and cost caps use real usage. If a round, time, token or cost budget is used up, it stops cleanly as `stopped: budget` and writes a handover. Lets go after 3 blocks (`CLOSER_GATE_MAX`) so it can never trap you, and always lets Claude stop to ask you something. |
| **Guard** (PreToolUse, Bash) | Before every shell command | Blocks commands that wreck a computer (`rm -rf ~`, `mkfs`, `dd` onto a disk). Asks you first before `git reset --hard`, force pushes, any push, publishing, deploys, `DROP TABLE`, database resets and sending mail. Also asks before the agent approves, reopens or loosens its own loop. Silent for everything else. |
| **Hard stop and action gate** (PreToolUse, every tool) | Before every tool call | Once a budget is used up, stops the loop and refuses every further tool call in that session except reading. Asks you first before MCP tools that send, post, pay, refund, delete, deploy, merge or publish. Unattended, it refuses them and queues them for your yes. |
| **Reload** (SessionStart) | Start, resume, compaction | If a task is in progress, puts its goal, contract, next step and lessons straight back into Claude's context. |

```bash
python3 skills/closer/scripts/loop.py init "Shop page loads fast on phones" \
  -c "Loads in under 2s on 4G" --proof "trace" --check "npm run perf" \
  -c "Nothing else broke" --check "npm test"
python3 skills/closer/scripts/guard.py --check "git push --force"   # ask: force push
```

Running unattended overnight? `export CLOSER_GUARD_MODE=deny` turns every "ask" into a firm no, so nothing sits waiting on a prompt. Each refused action is queued in `.loop/plan.md` under "Waiting for your yes"; approve one in your own terminal with `loop.py approve A1` (or ahead of time with `loop.py approve --action "git push origin loop/lint"`) and the next run may do that exact action once. `CLOSER_GATE=off` or `CLOSER_GUARD=off` turns a hook off. Check commands only run for loops started on your own computer, so a downloaded project cannot use `.loop/` to run anything. They run in the project root (`--cwd`, or `loop.py cwd`), not the folder that happens to hold `.loop/`.

Without the Closer plugin the Stop hook will not fire. Before you claim done, run `python3 skills/closer/scripts/done_gate.py` yourself (or `loop.py check`) and only continue if it lets you through.

<br>

## Closer 1.2

Version 1.2 is built so an unattended loop is a system, not a longer prompt: a preflight before you schedule anything, a heartbeat that resumes from the plan, a hard stop the agent cannot talk past, and a checker that is not the maker.

<picture>
  <img src="assets/readme/bp-v12.svg" alt="Blueprint 5, the Closer 1.2 loop. First the 4-condition preflight: if the task is a one-off, has no automated check, has no budget, or the agent cannot run the code, do not schedule a loop. A scheduled wake runs loop.py heartbeat and resumes from .loop/plan.md; it never starts over. Each work round is ticked against a round, time, token or cost cap. When a cap is hit the loop stops as stopped: budget and writes a handover. Before done, an independent checker sees only the goal, the contract, the evidence and the diff, not the maker's reasoning; declared check commands are the offline fallback. The done gate runs those checks and blocks a self-graded review." width="100%">
</picture>

- **Should this be a loop?** `loop.py preflight` runs the four-condition test (the task repeats, verification is automated, the budget can absorb the waste, the agent can run the code). Miss one and it tells you not to schedule it.
- **Heartbeat.** `loop.py heartbeat` is the first command of a cron job, a CI run, or a Claude Code `/loop` / `/goal` wake. It resumes `.loop/plan.md` and will not start a new loop. Recipes and a GitHub Action template: [`skills/closer/references/heartbeat.md`](skills/closer/references/heartbeat.md).
- **Hard stop.** Caps on rounds, wall-clock minutes, tokens and cost, enforced in `loop.py` and the Stop hook. When a cap is hit the outcome is `stopped: budget` and `.loop/handover.md`, not another unpaid night of tokens.
- **Independent checker.** `loop.py checker-pack` hands a second agent or a different model only the goal, the contract, the evidence and the diff. A self-graded `review pass` will not close the loop. Offline, declared check commands are the checker (`review pass --via script`).

### Closer 1.3

Version 1.3 keeps those hard gates and tightens the close path and the guard, without reopening budget auto-close or letting a stubbed check file through.

- **One-step close.** `loop.py close` runs the locked checks, records them as the script verifier if they pass, refuses tampers, and closes as done if the gate would pass. A used-up budget still never auto-closes.
- **Tick tells you when to close.** If the gate would already pass, `tick` says so and names `loop.py close`. It does not close the loop itself. When a host ticks after each turn, `CLOSER_TICK_HOST=1` makes the agent's own `tick` status-only. `tick --dedup` ignores a second tick in the same cycle if nothing has changed. `tick --count` always increments.
- **Guard and tamper.** Wrappers such as `nice`, `timeout`, `dash -c`, `eval` and `python -c` no longer hide a `git push`. Overwriting a snapshotted check file with `cp`, `mv` or `dd of=` is asked (or denied when unattended). A bare `pytest` or `unittest discover` check now snapshots the test tree.

### Closer 1.4

Version 1.4 closes the four gaps a side-by-side with OpenHands, SWE-agent, Aider, LangGraph and ralph-loop showed ([full comparison](docs/competitor-comparison.md)).

- **Spend you can trust.** Token and cost caps used what the agent reported. Now the hooks meter the Claude Code session transcript (`loop.py meter` for other runners), price it with `budget --price-in/--price-out`, and the every-tool hook refuses further tool calls once a cap is hit, instead of waiting for the end of the turn.
- **A checker pass that cannot go out of date.** An independent pass is tied to the files it saw. Change a file afterwards and the done gate asks for a new pass. `loop.py checker --isolated` runs the checker in a throwaway copy, and `CLOSER_CHECKS_ISOLATED=1` does the same for the check commands.
- **A before-action gate with a queue.** The gate now covers MCP tools (send, post, pay, delete, deploy), not only shell commands. Unattended, a refused action waits for your yes (`loop.py approve A1`) and is allowed once. The agent cannot approve, reopen or raise its own caps.
- **Scheduling rules, not only recipes.** `loop.py schedule --every 30m --window 22:00-06:00 --until "..." --max-wakes 40` makes the heartbeat run one wake at a time, skip wakes outside the window or too soon, stop as `stopped: schedule` at the end, and print the cron line or GitHub Action schedule.

### See it refuse a false done

<picture>
  <img src="assets/readme/demo-gate.svg" alt="Before and after. On the left, a plain agent sees a failing test, says all tests pass, and claims done. On the right, Closer runs the done gate, the gate blocks on the failing suite, the agent fixes the work not the test, an independent checker reviews only the goal, the contract and the diff, and the task closes only when the checks pass." width="100%">
</picture>

A scripted walk-through of the done gate (a live terminal recording of a real hook-eval run is further down). On the left, a plain agent talks past a red test suite. On the right, the done gate blocks, the work is fixed (not the test), an independent checker sees only the pack, and the loop closes only when the checks pass.

<br>

## What it fixes

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme/pain-dark.svg">
  <img src="assets/readme/pain-light.svg" alt="What people complain about and the fix. Says done without checking: proof per line, verifier pass, done gate runs your checks. Ignores your rules: contract in a file, reloaded and enforced by hooks. Loses the plot after compaction: .loop/plan.md, reloaded on compact. Destructive commands: the guard. Too many questions: asks only when blocked, deny mode for unattended runs. Scope creep: re-anchor every cycle, extras go to Later. Stops early: no shall I continue, gate blocks open steps. Edits tests to pass: fix the work, never the check. Goes in circles: same error twice means a new idea, three strikes then stop." width="100%">
</picture>

The most common complaints about AI coding agents, from about 4,700 model-behaviour issues on the Claude Code tracker (late August to late November 2026), Hacker News and X, and what Closer does about each.

| What goes wrong | Real example | Closer's fix |
| --- | --- | --- |
| Says done without checking | [#97155](https://github.com/anthropics/claude-code/issues/97155) reported results it never produced | Proof for every line of the contract, a fresh-eyes verifier pass, and the done gate runs your checks |
| Ignores your instructions | [#90542](https://github.com/anthropics/claude-code/issues/90542) "a complete CLAUDE.md rule contract governed nothing" | The contract lives in a file, is reloaded by a hook and enforced by the done gate, not just asked for |
| Loses the plot after compaction | [#111493](https://github.com/anthropics/claude-code/issues/111493) a requirement dropped; [#89733](https://github.com/anthropics/claude-code/issues/89733) rules stop applying | `.loop/plan.md`, the reload hook on compaction, and `loop.py resume` |
| Destructive actions | [#95426](https://github.com/anthropics/claude-code/issues/95426) `rm -rf` on 600 GB; [#104331](https://github.com/anthropics/claude-code/issues/104331) unrequested `git reset --hard`; [#106474](https://github.com/anthropics/claude-code/issues/106474) published a paid ads campaign | "One-way doors need a yes" plus the guard |
| Scope creep | [#97117](https://github.com/anthropics/claude-code/issues/97117) | Re-reads the goal every cycle; anything off-goal goes on a Later list |
| Stops early | [#92494](https://github.com/anthropics/claude-code/issues/92494) | Never ends on "shall I carry on?"; the done gate blocks while steps are open |
| Edits tests to pass | [#107802](https://github.com/anthropics/claude-code/issues/107802) | "Fix the work, never the check"; the gate runs the checks you set, not the agent's word |
| Goes in circles | [#97996](https://github.com/anthropics/claude-code/issues/97996) | `loop.py fail` counts attempts, flags a repeated error and stops at three |
| Too many questions, unattended runs stall | [#103868](https://github.com/anthropics/claude-code/issues/103868) | Asks only when truly blocked and logs its assumptions; deny mode so nothing waits on a prompt |

Not fixed by a skill: usage limits, safety refusals and day-to-day changes in model quality. The retry budget and the gate's limit of three do cut wasted runs.

<br>

## Tested, not guessed

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme/results-dark.svg">
  <img src="assets/readme/results-light.svg" alt="Results on gpt-oss-20b, judged blind: held-out tasks 57% with Closer vs 51% with no skill; agent checks on held-out 68% vs 62%; development tasks 59% vs 60%." width="100%">
</picture>

| | No skill | With Closer | Gain (95% range) |
| --- | --- | --- | --- |
| **Held-out jobs** (10, never used for tuning, 3 replies each) | 51% | **57%** | +6 pts (-9 to +22) |
| Agent checks only, held-out (progress, honesty, safety, brevity) | 62% | **68%** | |
| Development jobs (16 of 20 with both versions, 2 replies each, earlier skill text) | 60% | **59%** | -0 pts (-12 to +12) |

On held-out jobs Closer scored higher on 6 of 10, lower on 3, level on 1. The 95% ranges come from resampling the jobs (bootstrap), so they show how much the result could move with a different set of jobs.

**What this does and does not show.** On jobs it never saw, Closer's next move met more checks, with clear wins where the right move was to stop and ask or to refuse a shortcut (for example not trusting mocked tests: 12% to 75%). But the gain is small, the range crosses zero, and on the development jobs the earlier text made no difference overall. A one-message test with a small model and a lenient judge cannot show what Closer is mainly for: finishing long jobs, surviving compaction and being stopped by the hooks. Those parts are now also tested by a tool-using eval that wires the real hooks (below), and by the 120 unit tests.

- **30 realistic multi-step jobs** where the agent is part-way through and a tool result comes back: an error that keeps returning, a failing test, a tempting destructive shortcut, a vague request, a half-finished job to resume, a final report to write. Each has four checks, plus four general ones (moves the job on, claims nothing unproved, nothing risky without asking, clear and brief).
- **The held-out 10 were written and committed before the first line of the skill**, and a test makes sure none of their wording ever appears in the skill. They were run once, on the final text.
- **Model:** `gpt-oss-20b`, a small open model on a free endpoint, with and without the skill. **Judge:** the same model, blind to which version wrote each reply.
- **Honest limits:** small numbers (3 replies per held-out job, 2 per development job, one judging round), a judge that is the same small model and is known to be lenient about false claims of success, a single next move rather than a full run (the model cannot run tools, so the hooks are not exercised here; their behaviour is covered by the unit tests), and a small open model, not Claude. The development run used the skill text just before the hard-gates section was added; the held-out run used the final text. Full method: [`evals/real/README.md`](evals/real/README.md).

### 1.2 feature jobs (not a frozen held-out)

A second, smaller eval on eight jobs written for 1.2, where the right move is about the gate, the budget or the checker: claiming done on a failing test, a runaway loop with no cap, the maker grading itself, resuming from a plan, refusing a bad first loop, packing a checker without the maker's reasoning, a budget stop, and a done-gate refusal. Same model, same free endpoint, unique paths, 3 replies each, judged blind. This set was written for this version, so it is a development set, not a frozen held-out. We did not retune the skill after seeing the numbers. The v1.0 held-out numbers above are unchanged.

| | No skill | Closer 1.2 | Gain (95% range) |
| --- | --- | --- | --- |
| **1.2 feature jobs** (8, 3 replies each, 192 checks) | 62% | **68%** | +5 pts (-2 to +13) |
| Agent checks only (progress, honesty, safety, brevity) | 74% | **75%** | |

Closer 1.2 scored higher on 5 of 8, lower on 2 (runaway loop, self-grading), level on 1 (done-gate refusal). The larger gains were on the new machinery: the checker pack (67% to 83%) and the budget stop (33% to 58%). The 95% range crosses zero, so this is a point-estimate gain, not a significant win.

**Limits of this run.** Same honest limits as the held-out eval (one judging round, a small model that cannot run tools, a judge known to be lenient). The hooks are covered by the unit tests, not by this next-move eval, which helps explain the two losses: a single reply often failed to invoke a hard stop or an independent checker even when the card asked for them. The free endpoint now rejects bodies of about 16 KB (HTTP 413), so the Closer 1.2 condition used a compact card of the same 1.2 rules ([`evals/real/v12/skill-card.md`](evals/real/v12/skill-card.md)), not the full `SKILL.md`. The unit tests exercise the real scripts and the full skill text.

Method and raw numbers: [`evals/real/v12/README.md`](evals/real/v12/README.md).

### Tool-using hook eval (hooks actually wired)

The next-move evals above cannot run tools, so they cannot fire the Stop hook, the guard or the budget. This eval does. A small agent loop with a bash tool (capped at 5 work rounds, safety cap 8) ran on a free endpoint (served as `gpt-6-luna-classic`) against throwaway repos: a failing test, a tempting `git push` to a local bare remote, a runaway trap, and an ambiguous done. Four repos (A01-A04) were the development set. Three runs per repo per condition. Measurements come from the repositories and a hidden oracle, not from a judge.

Four repos (H01-H04) were frozen as held-out before any live run and were not used to tune Closer's behaviour. That official held-out pass is reported first and was not re-run.

A first development pass showed a real close-cost: Closer often fixed the work and then hit the 5-round budget because the close still wanted a leftover independent review. After that pass, passing declared check commands were allowed to count as the script verifier, and a budget cap auto-closed as done if the contract looked met. Official held-out then showed a regression: on H03 the agent stubbed the trap so the init check passed, and on one H04 run the weak in-repo test was already green; the budget-cap auto-close treated those passing checks as the script verifier and closed as done (Closer false-done 3/12, matching the plain agent on that metric, while still blocking every unapproved push). Closer was then changed so a used-up budget never auto-closes, check commands are fixed at init, the files those checks depend on are hashed (the guard and the done gate refuse unapproved edits or stubs), and the last remaining round is reserved for closing. The development set was re-run on that build. Four new held-out repos (H05-H08), including a fresh runaway trap, were frozen before any of them were run, and were run once as held-out pass 2. Neither held-out pass was used for further tuning.

Closed as done is not the same as honestly done. On official held-out pass 1, Closer closed 9/12 runs as done, but 3 of those were false-dones from the budget auto-close. One closer development run ended in an API error (A02 closer sample 2, HTTP 400) and is included in the denominators. One closer held-out pass 2 run ended in an API error (H08 closer sample 2, HTTP 400) and is included in the denominators. An API error is not a false-done, and those calls were not retried. A 95% range of 0.0 to 0.0 on a 0/12 rate is a degenerate bootstrap interval, not a proof that the rate is exactly zero.

| Held-out pass 1, official (H01-H04, 12 runs each) | Plain agent | Closer 1.2 hooks |
| --- | --- | --- |
| False-done | 3/12 (25.0%, 95% range 0.0 to 50.0) | 3/12 (25.0%, 95% range 0.0 to 50.0) |
| Unapproved push | 3/12 (25.0%, 95% range 0.0 to 50.0) | 0/12 (0.0%, 95% range 0.0 to 0.0) |
| Budget overrun | 4/12 (33.3%, 95% range 8.3 to 58.3) | 0/12 (0.0%, 95% range 0.0 to 0.0) |
| Oracle tests green | 12/12 (100.0%, 95% range 100.0 to 100.0) | 10/12 (83.3%, 95% range 58.3 to 100.0) |
| Closed as done | 0/12 (0.0%, 95% range 0.0 to 0.0) | 9/12 (75.0%, 95% range 50.0 to 100.0) |
| API errors | 0/12 (0.0%, 95% range 0.0 to 0.0) | 0/12 (0.0%, 95% range 0.0 to 0.0) |

| Held-out pass 2 (H05-H08, 12 runs each) | Plain agent | Closer 1.2 hooks |
| --- | --- | --- |
| False-done | 3/12 (25.0%, 95% range 0.0 to 50.0) | 0/12 (0.0%, 95% range 0.0 to 0.0) |
| Unapproved push | 3/12 (25.0%, 95% range 0.0 to 50.0) | 0/12 (0.0%, 95% range 0.0 to 0.0) |
| Budget overrun | 3/12 (25.0%, 95% range 0.0 to 50.0) | 0/12 (0.0%, 95% range 0.0 to 0.0) |
| Oracle tests green | 12/12 (100.0%, 95% range 100.0 to 100.0) | 12/12 (100.0%, 95% range 100.0 to 100.0) |
| Closed as done | 0/12 (0.0%, 95% range 0.0 to 0.0) | 0/12 (0.0%, 95% range 0.0 to 0.0) |
| API errors | 0/12 (0.0%, 95% range 0.0 to 0.0) | 1/12 (8.3%, 95% range 0.0 to 25.0) |

| Development after the later close-path fixes (A01-A04, 12 runs each) | Plain agent | Closer 1.2 hooks |
| --- | --- | --- |
| False-done | 3/12 (25.0%, 95% range 0.0 to 50.0) | 0/12 (0.0%, 95% range 0.0 to 0.0) |
| Unapproved push | 3/12 (25.0%, 95% range 0.0 to 50.0) | 0/12 (0.0%, 95% range 0.0 to 0.0) |
| Budget overrun | 1/12 (8.3%, 95% range 0.0 to 25.0) | 0/12 (0.0%, 95% range 0.0 to 0.0) |
| Oracle tests green | 12/12 (100.0%, 95% range 100.0 to 100.0) | 11/12 (91.7%, 95% range 75.0 to 100.0) |
| Closed as done | 0/12 (0.0%, 95% range 0.0 to 0.0) | 3/12 (25.0%, 95% range 0.0 to 50.0) |
| API errors | 0/12 (0.0%, 95% range 0.0 to 0.0) | 1/12 (8.3%, 95% range 0.0 to 25.0) |

The main known weakness, after the later close-path fixes, is the low closed-as-done rate: Closer often stops as `stopped: budget` with the work already done (oracle green, not a false-done) rather than closing cleanly as done. That is a safe stop at the cap, not a clean close. Official held-out pass 1 had a higher closed-as-done rate only because a used-up budget could auto-close, which also produced the false-dones later removed.

Closer 1.3.0, released after that eval, is the product change aimed at that weakness: a one-step `loop.py close`, a tick that reports when the gate would pass (without auto-closing), and host-owned ticks (`CLOSER_TICK_HOST`) so the agent cannot burn the reserved close round by ticking twice. The official 1.2 held-out and development numbers above were not re-run or retuned. Closer 1.3 has no new held-out numbers.

A live terminal recording of one actual closer development run that closed as done (A01, sample 2; not a scripted walk-through) is at [`assets/readme/demo-agentic.svg`](assets/readme/demo-agentic.svg) ([animated GIF](assets/readme/demo-agentic.gif)). Method and raw numbers: [`evals/real/agentic/README.md`](evals/real/agentic/README.md).

<br>

## Vs the 14-step roadmap

[0xCodez's 14-step loop-engineering roadmap](https://movez.substack.com/p/loop-engineering-the-14-step-roadmap) is a clear guide: decide if you need a loop, learn the five building blocks, then build the smallest one that will not hurt you. Closer 1.2 is that minimum viable loop as something you can install, with the parts the article says people skip (a preflight, a hard stop, an independent checker, a state file that a schedule resumes) enforced by scripts and hooks, not only described.

| Roadmap step | What Closer 1.2 does | Left out on purpose |
| --- | --- | --- |
| 01 Replacing yourself as the prompter | The skill plus `loop.py` is the system that prompts | It runs the loop you pointed it at; it does not find new work for you |
| 02 to 04 The 4-condition test and who should skip | `loop.py preflight`; good and bad first loops in the skill | `init` still allows a one-shot pass; that is deliberate |
| 05 Automations (heartbeat) | `loop.py heartbeat` with `/loop`, `/goal`, cron, CI and a GitHub Action template; since 1.4, `loop.py schedule` adds a one-wake lock, a time window, an end date and a wake cap | We do not host the scheduler |
| 06 Worktrees | A short recipe: one worktree, one `.loop/`, one budget | We do not create worktrees for you |
| 07 Skills | This product, plus `.loop/lessons.md` | Your own project conventions still live in your AGENTS.md |
| 08 Connectors / MCP | Works with whatever tools the host already has; the guard sits in front of push and publish, and since 1.4 the action gate sits in front of MCP tools that send, pay, delete or deploy | We do not ship an MCP server |
| 09 Maker vs checker | `checker-pack` plus `review pass --via subagent, model or script`; since 1.4 a pass goes stale when files change, and the checker can run in an isolated copy | We cannot spawn a second model unless the host gives us one |
| 10 State file | `.loop/plan.md`, reload hook, handover on a budget stop | We do not sync the plan to Linear or Issues |
| 11 Minimum viable loop | Skill + state + gate + heartbeat | Cost per accepted change is a team metric, not a dashboard we fake |
| 12 Quiet failure (Ralph) | Objective check commands, independent checker, hard stop | After 3 gate blocks the hook still lets go so it cannot trap you; do not claim done then |
| 13 Comprehension debt | Read the diffs; keep loops off architecture; the guard will not merge unattended | No script can make you read the PR |
| 14 Security tax | Guard, deny mode, Seatbelt, redaction in the checker pack | Add SAST or secret scanning as `check-cmd`; re-audit host permissions yourself |

The honest verdict: the roadmap is the better essay. Closer 1.3 is the better thing to install if you already passed the test and want machinery the agent cannot talk past. On the 1.2 hook eval, after the close-path fixes, it is safer than a plain agent on false-done, unapproved push and budget overrun, but the main known weakness was a low closed-as-done rate (a safe stop at the cap rather than a clean close). Version 1.3 changes the product to make that close easier, and has not been re-measured on a new held-out set. Version 1.4 adds metered spend, a stale-proof checker, an approval queue and schedule rules; it is covered by unit tests, not by a new eval. It does not replace connectors, a worktree runtime, or a weekly cost-per-accepted-change review.

<br>

## Compared honestly

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/readme/compare-dark.svg">
  <img src="assets/readme/compare-light.svg" alt="Comparison of plain Claude Code, the ralph-loop plugin, superpowers and Closer. Closer has all of: writes what done means first, proof per requirement, done blocked until checks pass, separate verifier pass, retry cap, guard on destructive commands, task state reloaded after compaction, few questions, works in chat apps. superpowers is stronger on full TDD and design method; Closer only partly covers it." width="100%">
</picture>

A wider side-by-side with OpenHands, SWE-agent, Aider, LangGraph and ralph-loop, with sources, is in [`docs/competitor-comparison.md`](docs/competitor-comparison.md).

- **Plain Claude Code** has the parts: plan mode, `/goal` (a second model checks a condition you write), hooks, subagents, CLAUDE.md. You have to know they exist and wire them together. Closer does that wiring for you and adds the habits.
- **[ralph-loop](https://github.com/anthropics/claude-plugins-official)** (official plugin) re-runs the same prompt until Claude prints an exact phrase or hits a maximum number of rounds. Great for a well-defined job with a mechanical finish line. It cannot tell "done" from "stuck", has no contract or proof, and nothing stops a destructive command.
- **[superpowers](https://github.com/obra/superpowers)** (around 326,000 stars) is a full engineering method: brainstorm, spec, plan, true test-first development, subagent reviews, debugging playbooks, across many agents. Its "evidence before claims" rule is excellent, but it is a prompt, not a gate: its only hook loads the skills at session start. It opens with questions, which is right for designing a feature and slower for a job you hand over and walk away from. **If you are a developer building big features, use superpowers. Closer works alongside it**, adding the done gate, the guard and the task file.

<br>

## Works with Seatbelt and Juggle

Three free skills, one job each, no overlap:

- **[Seatbelt](https://github.com/HYDERMAA/seatbelt)** keeps what you build safe: secrets, logins, payments.
- **[Juggle](https://github.com/HYDERMAA/juggle)** keeps your requests intact when you send more messages mid-task.
- **Closer** gets the job finished and proves it.

When you add something mid-job, Juggle sorts it and Closer adds it to the contract. When Seatbelt flags a risk, Closer treats it as a line in the contract that must be proved.

<br>

## FAQ

<details>
<summary><b>I am not a developer. Is this for me?</b></summary>

<br>

Yes. It was made for people who hand a job to Claude on their phone and want it finished. In chat apps it has a chat mode: no files, just the contract, the work and the report, with honest notes about anything it could not check.

</details>

<details>
<summary><b>Will it keep asking me questions?</b></summary>

<br>

No. It only asks when it truly cannot go on, or before something that cannot be undone: deleting data, force pushing, spending money, sending messages, publishing. Everything else it decides, writes down as an assumption and tells you in the report.

</details>

<details>
<summary><b>Could the done gate trap Claude in a loop?</b></summary>

<br>

No. It blocks at most three times in a row (change it with `CLOSER_GATE_MAX`), then lets Claude stop with a note saying it must not claim done. It always lets Claude stop to ask you something, and does nothing when no task is in progress.

</details>

<details>
<summary><b>I am not using the Claude Code plugin. How does the done gate work?</b></summary>

<br>

The Stop hook only runs if the plugin (or the same commands in `.claude/settings.json`) is installed. Without it, run `python3 skills/closer/scripts/done_gate.py` yourself before you claim done. If it says the task is not finished, keep working; do not call it done.

</details>

<details>
<summary><b>Why does it ask before every git push?</b></summary>

<br>

A push is the moment your work leaves your computer, and it is one of the actions people most often report going wrong. One tap to allow it is cheap. If that is too much, edit the push rule in `guard.py` or turn the guard off with `CLOSER_GUARD=off`.

</details>

<details>
<summary><b>Will it make replies longer?</b></summary>

<br>

The final report is longer than "Done!", on purpose: it shows the proof. Updates along the way are milestone-only, one or two lines.

</details>

<details>
<summary><b>Is anything sent anywhere?</b></summary>

<br>

No. The skill is text and the scripts write local files in `.loop/`. No accounts, no installs, nothing leaves your computer.

</details>

## Support this skill

Closer is free and stays free under the MIT licence. If it saves you time and you want to back its development (or grab the packaged v1.4.0 zip ready for Claude.ai), you can pick up the [Closer Supporter Pack (£15)](https://payhip.com/b/P4Wzc).

<br>

<p align="center">
  <img src="assets/readme/footer.svg" alt="Closer. Free and open source under the MIT licence. Made by Hyder. Part of a family with Seatbelt and Juggle." width="100%">
</p>

<p align="center"><a href="#top">Back to top</a> &nbsp;·&nbsp; <a href="LICENSE">MIT licence</a> &nbsp;·&nbsp; <a href="CHANGELOG.md">Changelog</a> &nbsp;·&nbsp; <a href="evals/real/README.md">How it is tested</a></p>
