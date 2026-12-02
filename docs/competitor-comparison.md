# Closer vs other agent loops and harnesses

Checked 1 December 2026 against each project's own docs or source (links below). Where a page
did not show a feature, this file says "not found in the pages checked", not "missing".
No star counts or benchmark numbers are used.

## Bottom line

Closer 1.3 already had the parts the 0xCodez roadmap asks for (preflight, hard stop, independent
checker, state file, heartbeat), but four of them were weaker than the strongest harnesses:

1. **Spend:** caps used what the agent *reported* (`loop.py spend`). OpenHands and SWE-agent own
   the model client, so their cost caps use real metered spend. Fixed in 1.4: Closer meters the
   host transcript and refuses further tool calls once a cap is hit.
2. **Checker:** a subagent pass stayed valid even after the maker edited files again. Fixed in
   1.4: a pass is tied to the files it saw and goes stale; the checker can run in an isolated copy.
3. **Before-action gate:** only shell commands were gated, and unattended runs could only say no.
   OpenHands and LangGraph pause and wait for a person. Fixed in 1.4: MCP tools are gated too, and
   refused actions queue for the person's yes, then run once.
4. **Scheduling:** recipes only. LangGraph Platform cron jobs have an end time and a rule for
   overlapping runs; OpenHands automations run on a cron. Fixed in 1.4: `loop.py schedule` adds a
   one-wake lock, a time window, an end date and a wake cap, and prints the cron line.

Where others are still ahead: OpenHands and SWE-agent run the agent inside a sandbox and own the
model client, so their metering covers every call; Closer can only meter what the host writes to
the transcript. LangGraph's checkpointed interrupt can pause *inside* a step and resume with the
person's answer; Closer's queue makes the agent skip the action and do it on a later run.

## Side by side

Legend: **yes** built in, **partly** some of it, **no** not found in the pages checked.

| | Closer 1.3 | **Closer 1.4** | ralph-loop | OpenHands | SWE-agent | Aider | LangGraph |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Shape | Skill + Claude Code hooks + state file | same | Claude Code Stop hook | Agent SDK, app and cloud | Research agent and batch runner | Pair-programming CLI | Graph library + Platform |
| Done means / contract | yes | yes | partly (one exact promise phrase) | no | no | no | no (you build it) |
| Objective done gate | yes (check commands) | yes | no | no | partly (submission review) | partly (lint and test after edits) | no (you build it) |
| Iteration cap | yes (rounds) | yes | yes (`--max-iterations`, default unlimited) | yes (`max_iterations`) | yes (`per_instance_call_limit`) | partly (3 fix reflections) | yes (`recursion_limit`) |
| Spend cap | partly (self-reported) | **yes (metered transcript, priced)** | no | yes (`max_budget_per_task`) | yes (`per_instance_cost_limit`, `total_cost_limit`) | no | no |
| Stop mid-turn when the cap is hit | no (end of turn) | **yes (every tool call)** | no | yes (owns the loop) | yes (raises on the limit) | no | yes (recursion limit) |
| Separate checker | yes (pack without maker reasoning) | **yes, goes stale on change, optional isolated copy** | no | no | yes (reviewer and retry loops) | no | no (you build it) |
| Before-action gate | partly (shell only, unattended = no) | **yes (shell and MCP tools, queue, approve once)** | no | yes (confirmation mode, risk analyser) | no | partly (asks before fixes; `--yes-always`) | yes (`interrupt()`, `interrupt_before`) |
| Agent cannot approve or loosen its own limits | partly (check files only) | **yes** | no | n/a (the person answers in the UI) | n/a | n/a | n/a |
| Scheduling | partly (recipes) | **yes (lock, window, end, wake cap, cron line)** | no (session only) | yes (automations on cron) | no | no | yes (Platform cron, `end_time`, multitask strategy) |
| State survives resets | yes (`.loop/`) | yes | yes (state file) | yes | partly (trajectories) | partly (chat history) | yes (checkpointer) |
| Stuck detection | yes (same error twice, 3 rounds) | yes | no | yes (StuckDetector) | no | partly | no |

## Notes and sources

**0xCodez, "Loop engineering: the 14-step roadmap"** (published on movez.substack.com, 9 June
2026): run the 4-condition test (task repeats, verification is automated, the budget can absorb
the waste, the agent has a senior engineer's tools); one automation, one skill, one state file,
one gate; a hard stop; a checker that is not the maker. Listed mistakes include no state file,
vague stop conditions and no token budget cap.
https://movez.substack.com/p/loop-engineering-the-14-step-roadmap
Closer's step-by-step map against it is in the README ("Vs the 14-step roadmap").

**ralph-loop (Anthropic's Ralph Wiggum plugin)**: a Stop hook feeds the same prompt back until
Claude prints `<promise>TEXT</promise>` or `--max-iterations` is reached; without the cap it runs
forever; the promise is an exact string match; state in `.claude/.ralph-loop.local.md`;
`/cancel-ralph` stops it.
https://github.com/anthropics/claude-code/blob/a56ff02e/plugins/ralph-wiggum/README.md

**OpenHands**: `max_iterations` (default 500 in current conversation settings) and
`max_budget_per_task`; confirmation mode with a security analyser (LLM by default, plus
deterministic pattern and policy analysers in the SDK) and policies `AlwaysConfirm`,
`NeverConfirm`, `ConfirmRisky`; pending actions can be rejected with feedback; StuckDetector
halts repeated action and error loops; automations run a prompt on a cron schedule.
https://docs.openhands.dev/sdk/guides/security ,
https://docs.openhands.dev/openhands/usage/cloud/api-reference/settings/load-settings ,
https://docs.openhands.dev/sdk/guides/agent-stuck-detector ,
https://docs.openhands.dev/openhands/usage/automations/overview

**SWE-agent**: `per_instance_cost_limit` (default 3.0), `total_cost_limit` and
`per_instance_call_limit` on the model config, enforced by raising an error when exceeded;
commands run in a Docker sandbox (SWE-ReX); reviewer and retry loops (`ScoreRetryLoop`,
`ChooserRetryLoop`) with `max_attempts` and their own `cost_limit`.
https://swe-agent.com/latest/reference/model_config/ ,
https://github.com/SWE-agent/SWE-agent/blob/main/sweagent/agent/reviewer.py

**Aider**: `--lint-cmd`, `--auto-lint` (on), `--test-cmd`, `--auto-test` (off), `--test`;
asks before trying to fix lint or test errors unless `--yes-always`; `max_reflections = 3` in
the coder. No spend cap in the options reference (only a thinking-token setting).
https://aider.chat/docs/config/options.html ,
https://aider.chat/docs/usage/lint-test.html

**LangGraph**: `interrupt()` pauses a node and saves state with a checkpointer until resumed
with `Command(resume=...)`; static `interrupt_before` / `interrupt_after`; `recursion_limit`
(default 10,007 super-steps from 1.1.4); Platform cron jobs take `schedule`, `end_time`,
`interrupt_before` and a `multitask_strategy` of reject, interrupt, rollback or enqueue.
https://docs.langchain.com/oss/python/langgraph/interrupts ,
https://docs.langchain.com/oss/python/langgraph/graph-api ,
https://reference.langchain.com/python/langgraph-sdk/_async/cron/CronClient/create

**Claude Code hooks** (what Closer builds on): PreToolUse matchers can be `*` (every tool) or
`mcp__.*`; hook input includes `transcript_path` and `session_id`.
https://code.claude.com/docs/en/hooks

## What changed in Closer 1.4

| Gap | Change | Where |
| --- | --- | --- |
| Self-reported spend | Transcript meter (each message counted once, only after the budget started), prices per million tokens, caps use the larger of metered and reported | `loop.py meter`, done gate, `loop.py pretool`, `budget --price-in/--price-out` |
| Stop only at the end of a turn | Every-tool hook refuses tool calls once a cap is hit, except reading; `reopen` is the person's | `hooks/hooks.json` (`matcher: "*"`), `loop.py pretool`, `loop.py reopen` |
| Checker pass could go out of date | Pass stores a file fingerprint; stale passes block; passing checks refresh; isolated copy for the checker and checks | `review`, `checker --isolated`, `CLOSER_CHECKS_ISOLATED=1` |
| Gate on shell only, no way to say yes later | MCP send, pay, delete, deploy and similar are gated; unattended refusals queue as A1, A2; approve once, with expiry; agent cannot approve or raise its own caps | `loop.py pretool`, `guard.py`, `loop.py approve/decline/approvals` |
| Scheduling by recipe only | Lock, window, too-soon skip, end date, wake cap, cron and Action lines | `loop.py schedule`, `heartbeat`, `release`, GitHub Action template |

Limits that stay: the meter sees only what the host writes to the transcript it hands the hook
(add anything else with `spend`); the action gate matches tool names, so an oddly named tool can
slip past (add it with `CLOSER_ACTION_ASK`); the isolated copy links `node_modules` and virtual
environments rather than copying them; Closer still does not host a scheduler.
