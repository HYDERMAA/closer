# Changelog

## 1.3.0 - 27 Nov 2026

- One-step close: `loop.py close` (or `close done`) runs the locked check commands, records them
  as the script verifier if they pass, checks tamper hashes, and closes as done in one step if
  the gate would pass. It still refuses a failing check, a stubbed or unapproved check file, or
  an unproved contract line. A used-up budget still never auto-closes as done.
- Tick reports when the done gate would already pass (`The done gate would pass. Run loop.py
  close`) but does not close the loop itself.
- `tick --dedup` (or `CLOSER_TICK_DEDUP=1`) does not increment if there has been no progress
  since the last tick. When a host already ticks after each turn, `CLOSER_TICK_HOST=1` makes
  an unflagged `tick` status-only, so the agent's own tick cannot double-count. The default
  `tick` still always counts. `tick --count` and `heartbeat --tick` force a count.
- Guard: wrappers such as `nice`, `timeout`, `stdbuf`, `dash -c`, `eval`, `busybox git` and
  `python -c` / `perl -e` no longer hide a `git push`. Shell operators inside quotes are not
  treated as command separators. `cp`, `install`, `mv`, `ln`, `rsync` and `dd of=` onto a
  snapshotted check file are now asked (or denied when unattended).
- Tamper snapshot: a check command such as `pytest` or `python3 -m unittest discover` that does
  not name a test file now snapshots `test_*.py` and `tests/`, not the implementation under test.
- Eval harness: a last-round or close-ready advisory is not treated as the loop having closed
  as done (the phrase "closes as done" in the advice was previously enough). Host ticks use
  `tick --count`, and the agent's environment sets `CLOSER_TICK_HOST=1`.

## 1.2.0 - 27 Nov 2026

- Preflight: `loop.py preflight` runs the 4-condition test (task repeats, verification is
  automated, budget can absorb the waste, the agent can run the code) before you schedule a loop.
- Hard stop: caps on rounds, wall-clock minutes, tokens and cost, enforced in `loop.py` and the
  Stop hook. Used-up budgets close the loop as `stopped: budget` and write `.loop/handover.md`.
- Independent checker: `loop.py checker-pack` hands a separate subagent or model only the goal,
  contract, evidence and diff, not the maker's reasoning. `review pass` without `--via
  subagent|model|script` is the maker grading itself and is not enough to close. Offline fallback:
  declared check commands, recorded with `--via script`.
- Heartbeat: `loop.py heartbeat` resumes from `.loop/plan.md` for `/loop`, `/goal`, cron, CI and
  a GitHub Action template. It will not start a new loop.
- The done gate and `loop.py check` now run declared check commands and require an independent
  verifier.
- Close-cost fix: once declared check commands pass they count as the script verifier
  (the done gate records that itself), so a leftover review round is not required to close
  explicitly.
- Budget caps never auto-close as done, even if declared checks already pass. A used-up
  budget is always `stopped: budget` with a handover. Check commands are fixed at init
  and cannot be changed once the loop has started, so a weak or self-declared check
  cannot close the loop on the last tick.
- Tamper protection: at init, Closer snapshots hashes of the test files, check scripts
  and fixtures the declared checks depend on. The guard asks (or denies when unattended)
  before those files are edited. The done gate, `loop.py check` and `close done` refuse
  if they changed without the person's approval (`loop.py approve-check-file`, which
  needs `CLOSER_APPROVE_CHECKS=1`). A stubbed or emptied check file is called out
  plainly. The implementation the agent is meant to fix is not locked.
- Last remaining round is reserved for closing. When one round is left, `tick`
  and the done gate tell the agent to stop working and run the done gate now,
  using the locked checks and tamper verification. An explicit `close done` is
  allowed in that round if the gate passes. If the cap is then hit, the loop
  still stops as `stopped: budget` and never auto-closes.

## 1.1.0 - 26 Nov 2026

- Guard now treats every `git push` form as a one-way door, including `git -C <path> push`,
  `git --git-dir=... push`, `git -c key=value push`, env-prefixed commands, commands chained
  with `&&`, `;` or `|`, and pushes inside `sh -c` or `bash -c`. `gh release create` is still
  asked about first.
- Check commands run in the project root (set with `--cwd` or `loop.py cwd`, stored in the plan).
  The default is the git root of the working directory, or the directory where the loop was
  started, not the parent of the loop folder.
- Skill and docs now point at `skills/closer/scripts/...`. Without the Claude Code plugin the
  Stop hook does not fire, so the agent must run `done_gate.py` itself before claiming done.

## 1.0.0 - 25 Nov 2026

- First public release.
