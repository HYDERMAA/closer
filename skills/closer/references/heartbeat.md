# Heartbeat: re-run a Closer loop without restarting

A schedule only helps if it picks up the plan you already have. Every wake, in every tool,
starts the same way:

```bash
python3 skills/closer/scripts/loop.py heartbeat --tick
```

The first line is machine-readable: `STATUS: active`, `STATUS: done`, `STATUS: blocked`,
`STATUS: stopped: budget`, or `STATUS: none`. The rest is the resume brief (goal, proved
lines, next step, lessons, budget). Exit 0 means you may keep working. Exit 1 means there
is no loop here (do not invent one). Exit 4 means the budget was used up; read
`.loop/handover.md` and stop.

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

Replace the comment with the command that actually starts your agent (Claude Code, Codex,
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
