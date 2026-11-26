#!/usr/bin/env python3
"""Closer done gate: a Claude Code Stop hook that will not let "done" through on words alone.

Wire it as a Stop hook (the Closer plugin does this for you):

    {"hooks": {"Stop": [{"hooks": [{"type": "command",
        "command": "python3 /path/to/closer/scripts/done_gate.py"}]}]}}

When Claude tries to end its turn in a folder with an active .loop/ (made by loop.py), the gate:
  1. blocks while any "done means" line is unproved, any step is open, or no independent verifier
     pass has passed (the maker grading itself is not enough);
  2. runs every declared check command (loop.py criterion --check "npm test", loop.py check-cmd "...")
     and blocks while any fails, showing Claude the end of the output;
  3. if a round, wall-clock, token or cost budget is used up, stops the loop as "stopped: budget",
     writes .loop/handover.md, and lets the turn end;
  4. lets the turn end if the loop is already closed, there is an open blocker for the person, or
     it has blocked CLOSER_GATE_MAX times in a row (default 3), so it can never trap a session.

Check commands only run for loops this machine created, never for a .loop/ that came in a clone.
Turn it off for one session with CLOSER_GATE=off. Exit code 2 = keep working (reason on stderr).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loop  # noqa: E402


def main(argv=None):
    return loop.main(["gate"] + list(argv if argv is not None else sys.argv[1:]))


if __name__ == "__main__":
    sys.exit(main())
