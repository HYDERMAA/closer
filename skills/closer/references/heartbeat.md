# Heartbeat: re-run a Closer loop without restarting

A schedule only helps if it picks up the plan you already have. Every wake, in every tool,
starts the same way:

```bash
python3 skills/closer/scripts/loop.py heartbeat --tick
```

The first line is machine-readable: `STATUS: active`, `STATUS: done`, `STATUS: blocked`,
`STATUS: stopped: budget`, `STATUS: stopped: schedule`, `STATUS: busy`, `STATUS: waiting: ...`
or `STATUS: none`. The rest is the resume brief (goal, proved lines, next step, lessons,
budget, and any `WAITING FOR YES` actions). Exit 0 means you may keep working. Exit 1 means
there is no loop here (do not invent one). Exit 4 means the budget was used up or the
schedule ended; read `.loop/handover.md` and stop. Exit 5 means skip this wake: another
wake is still running, it is outside the window, or it is too soon after the last one.
Do nothing else on exit 5.

## Tell Closer the schedule

Your scheduler decides when to wake. Closer decides whether a wake may work:

```bash
python3 skills/closer/scripts/loop.py schedule --every 30m --window 22:00-06:00 \
  --until "2026-12-07 09:00" --max-wakes 40 --print all
```

- **One wake at a time.** The heartbeat takes `.loop/heartbeat.lock`. A second wake while it
  is held gets `STATUS: busy` and exit 5. The done gate releases the lock when the turn ends
  (as does `loop.py close` or `loop.py release`); a lock older than `--lock` minutes (default
  60) is stale and taken over. `heartbeat --lock` gives the same protection without a schedule.
- **Window.** Outside `--window` (this computer's local time) the wake is skipped. Nothing is
  counted against the budget.
- **Too soon.** With `--every`, a wake that comes much sooner than that (for example cron and
  CI both firing) is skipped.
- **End.** After `--until` or `--max-wakes` the loop stops as `stopped: schedule` and writes a
  handover. Remove the cron job or Action. Only the person can move the end later and run
  `loop.py reopen`.
- **Install lines.** `--print cron|gha|all` prints the crontab line or the `on: schedule`
  block for the GitHub Action template. GitHub runs schedules in UTC.

## Actions waiting for a yes

Unattended runs set `CLOSER_GUARD_MODE=deny`. A one-way door (a push, a publish, an MCP tool
that sends, pays, deletes or deploys) is then refused and queued in `.loop/plan.md` under
**Waiting for your yes**. The person approves in their own terminal:

```bash
python3 skills/closer/scripts/loop.py approvals
python3 skills/closer/scripts/loop.py approve A1            # the next wake may do it once
python3 skills/closer/scripts/loop.py approve --action "git push origin loop/lint" --hours 12
python3 skills/closer/scripts/loop.py decline A2
```

An approval matches that exact command or tool call, is used up after one go (`--uses N`
for more) and expires after 24 hours (`--hours`). The agent cannot approve for itself.

## Spend you can trust

In Claude Code the done gate and the every-tool hook read the session transcript, so the
token and cost caps use real usage, and once a cap is hit every further tool call in that
session is refused except reading. For a headless runner, meter its transcript after each run:

```bash
python3 skills/closer/scripts/loop.py budget --tokens 400000 --cost 5 --price-in 3 --price-out 15
python3 skills/closer/scripts/loop.py meter --transcript ~/.claude/projects/<project>/<session>.jsonl
```

Prices are per million tokens; take them from your provider's price page (the numbers above
are an example). Cache prices default to the input price, which over-counts on purpose.

Never run `loop.py init` from a schedule.

Before you hook any of the recipes below, run `loop.py preflight`, set a budget, and get
one manual run reliable. For unattended runs set `CLOSER_GUARD_MODE=deny`.

## Claude Code: `/loop` and `/goal`

Session-scoped cadence (`/loop`) and "keep going until this is true" (`/goal`) are Claude
Code's own commands. Pair them with Closer so the wake resumes, the stop is objective, and
the checker is not the maker.

Example, typed in a Claude Code session in the project root:

```
/loop 30m /goal All tests in tests/ pass and lint is clean.

At the start of every wake, run:
  python3 skills/closer/scripts/loop.py heartbeat --tick
If STATUS is not active, stop and report that status (and the handover, if any).
Do not run loop.py init. Carry on from the plan. The independent checker (checker-pack,
then a separate subagent or model, or the declared check commands) is what decides the
goal is met, not your own review.
```

Use Desktop scheduled tasks or Routines when the laptop may be off. The first command
in that prompt is still `loop.py heartbeat --tick`.

## cron

```cron
# Weekday mornings, London time. Adjust the path and user.
0 7 * * 1-5 cd /path/to/project && python3 skills/closer/scripts/loop.py heartbeat --tick > /tmp/closer-heartbeat.txt 2>&1 && \
  case "$(head -1 /tmp/closer-heartbeat.txt)" in
    "STATUS: active") /* start your agent here with /tmp/closer-heartbeat.txt as the first context */ ;;
    "STATUS: stopped: budget") cat .loop/handover.md ;;
  esac
```

The `&&` means a wake that exits 5 (busy, outside the window, too soon) or 4 (stopped)
starts nothing. Replace the comment with the command that actually starts your agent (Claude Code, Codex,
or a headless runner). Hand it the heartbeat output and `.loop/plan.md`. Do not pass a
fresh "start this task from scratch" prompt.

## CI (GitHub Actions template)

A copy-and-edit workflow lives at `skills/closer/templates/closer-heartbeat.yml`. It
checks out the repo, runs `heartbeat --tick`, and only starts the agent when the status
is `active`. It does not run on this repository by default; copy it into `.github/workflows/`
of the project you want the loop to work on, and wire in your own agent command and secrets.

## Parallel runs: worktrees

If two loops might edit the same files, give each its own checkout:

```bash
git worktree add ../project-lint -b loop/lint
cd ../project-lint
python3 /path/to/closer/skills/closer/scripts/loop.py heartbeat --tick
```

One worktree, one `.loop/`, one budget. Review bandwidth, not the number of worktrees, is
the real ceiling.
