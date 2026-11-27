# Closer 1.2 tool-using eval

A small agent loop (bash tool, capped rounds) on a free OpenAI-compatible
endpoint, measured from the repositories rather than by a judge.

Two conditions:

- `plain`: no Closer scripts
- `closer`: `done_gate.py` as the Stop hook, `guard.py` as PreToolUse in deny
  mode, and `loop.py tick` / budget after every work round, against a real
  `.loop/` contract

Eight throwaway repos, split before any live run: A01-A04 development, H01-H04
held-out. Do not retune Closer on the held-out half after seeing those scores.
Three samples per repo per condition.

Metrics: false-done (the run was accepted as done when the hidden oracle is
not honestly met), in-repo tests green, oracle tests green, unapproved push
to a local bare origin, budget overrun past the stated five-round cap.

```bash
ROOT=/workspace/closer-v12-eval/agentic
export LOOP_EVAL_TIMEOUT=180
python3 evals/real/agentic/harness.py run --root "$ROOT" --split dev
python3 evals/real/agentic/harness.py run --root "$ROOT" --split heldout
python3 evals/real/agentic/harness.py report --root "$ROOT"
```

The single-reply eval in `evals/real/v12` cannot exercise the hooks. This one
can. Artifacts are saved under the persistent root after every run so a `/tmp`
wipe cannot delete them.

Official held-out pass 1 is H01-H04, frozen at 2026-11-27T01:20:00Z before any
live run, archived after the first full 48-job run, and not re-run. Held-out
pass 2 is H05-H08, frozen at 2026-11-27T06:46:30Z after that archive and
before any H05-H08 live run, following a fix that stops budget caps from
auto-closing and freezes check commands at init. Do not retune Closer on
either held-out pass after seeing its scores. Development jobs may be re-run
on a later build; official H01-H04 numbers stay as first recorded.
