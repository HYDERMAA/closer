# Changelog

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
