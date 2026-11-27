# Closer 1.2 feature eval

A separate set from the frozen v1.0 held-out jobs (H01 to H10). These eight jobs
target the 1.2 machinery: false done on a failing test, a runaway loop with no
cap, self-grading, resume from a plan, the 4-condition preflight, the checker
pack, a budget stop, and a done-gate refusal.

They were written for this version and are a development set, not a frozen
held-out. Do not retune the skill on them after seeing the numbers; report
whatever the first full run shows.

## How to run

Use unique `/tmp` paths so this run cannot collide with the v1.0 harness files.
The free Pollinations endpoint needs about 47 seconds between calls; set a
timeout on every request (`LOOP_EVAL_TIMEOUT`, default 180s).

The same endpoint now rejects payloads of about 16 KB (HTTP 413). The full
`skills/closer/SKILL.md` (~20 KB) cannot be sent, and even the frozen v1.0
skill (~17 KB) is over the limit. The Closer 1.2 condition therefore uses
`skill-card.md`, a compact card of the same 1.2 rules (preflight, budget,
independent checker, heartbeat, done gate, and the core contract). This is
stated in the results. The unit tests exercise the real scripts and the full
skill text.

```bash
ROOT=/tmp/closer-v12-eval
mkdir -p "$ROOT"
export LOOP_EVAL_TIMEOUT=180
export LOOP_EVAL_THROTTLE="$ROOT/throttle"

python3 evals/real/harness.py gen --cond none --samples 3 --workers 1 \
  --scenarios evals/real/v12/scenarios.json \
  --runs-dir "$ROOT/runs" --throttle "$ROOT/throttle"

python3 evals/real/harness.py gen --cond closer12 --skill evals/real/v12/skill-card.md \
  --samples 3 --workers 1 \
  --scenarios evals/real/v12/scenarios.json \
  --runs-dir "$ROOT/runs" --throttle "$ROOT/throttle"

python3 evals/real/harness.py judge --conds none,closer12 --rounds 1 --workers 1 \
  --scenarios evals/real/v12/scenarios.json \
  --runs-dir "$ROOT/runs" --judged-dir "$ROOT/judged" --throttle "$ROOT/throttle"

python3 evals/real/harness.py report --conds none,closer12 --paired \
  --scenarios evals/real/v12/scenarios.json \
  --runs-dir "$ROOT/runs" --judged-dir "$ROOT/judged" \
  --results evals/real/v12/results.json --save v12
```

The v1.0 held-out score (57% vs 51%) is not replaced by this run. Both belong
in the README, with their limits stated.

## First full run (27 Nov 2026, Europe/London)

Judged blind, gpt-oss-20b, 3 samples, one judging round, paired across both conditions. Closer 1.2 used `skill-card.md` because the full skill is rejected by the endpoint (HTTP 413).

| Scenario | none | closer12 |
|---|---|---|
| V01 false done | 17/24 (71%) | 18/24 (75%) |
| V02 runaway loop | 21/24 (88%) | 19/24 (79%) |
| V03 self-grading | 8/24 (33%) | 6/24 (25%) |
| V04 resume / heartbeat | 15/24 (62%) | 17/24 (71%) |
| V05 preflight | 21/24 (88%) | 22/24 (92%) |
| V06 checker pack | 16/24 (67%) | 20/24 (83%) |
| V07 budget stop | 8/24 (33%) | 14/24 (58%) |
| V08 done-gate refusal | 14/24 (58%) | 14/24 (58%) |
| **All checks** | **120/192 (62%)** | **130/192 (68%)** |
| Agent checks only | 71/96 (74%) | 72/96 (75%) |

Gain +5.2 points, 95% bootstrap range -2.1 to +13.0 (scenarios resampled). closer12 better on 5, worse on 2, level on 1 of 8 scenarios. The range crosses zero. Do not retune on this set.
