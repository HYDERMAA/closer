#!/usr/bin/env python3
"""Closer guard: a Claude Code PreToolUse hook that stops one-way doors before they happen.

Wire it for the Bash tool (the Closer plugin does this for you):

    {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command",
        "command": "python3 /path/to/closer/scripts/guard.py"}]}]}}

It reads the command Claude is about to run and answers:
  - deny  for commands that wreck a machine (rm -rf on /, ~ or $HOME, mkfs, dd onto a disk);
  - ask   for one-way doors: recursive deletes outside the project or of everything in it,
          git reset --hard, git clean -f, discarding all changes, force push, deleting branches,
          dropping or wiping databases, publishing, releasing and deploying to production;
  - nothing (the command runs as normal) for everything else, so it adds no prompts to normal work.

Unattended runs: CLOSER_GUARD_MODE=deny turns every "ask" into "deny", so the run never stalls on a
prompt; Claude gets the reason, skips that step and reports it. CLOSER_GUARD=off turns the guard off.
Standard library only. A command can also be checked by hand: guard.py --check "git push -f".
"""
import json
import os
import re
import shlex
import sys

SAFE_DELETE = {"node_modules", "dist", "build", "out", ".next", ".nuxt", "__pycache__", ".pytest_cache",
               "coverage", ".cache", ".parcel-cache", ".turbo", "target", ".venv", "venv", ".mypy_cache", ".tox"}
CATASTROPHIC = {"/", "/*", "~", "~/", "~/*", "$HOME", "${HOME}", "$HOME/", "$HOME/*", "${HOME}/*",
                "..", "../", "../*", "/home", "/usr", "/etc", "/var", "/bin", "/boot", "/opt", "/root", "/Users",
                "c:\\", "c:/", "/mnt/c", "/system", "/library"}

PATTERNS = [
    # (decision, regex on the normalised segment, reason)
    ("deny", r"^mkfs(\.\w+)?\b", "formats a disk"),
    ("deny", r"^dd\b.*\bof=/dev/", "writes straight onto a disk device"),
    ("deny", r":\(\)\s*\{\s*:\|:&\s*\};:", "fork bomb"),
    ("deny", r"^chmod\s+(-\w*R\w*\s+)\S*\s+/(\s|$)", "changes permissions on the whole disk"),
    ("ask", r"^git\s+reset\b.*--hard", "git reset --hard throws away uncommitted work"),
    ("ask", r"^git\s+clean\b.*\s-\w*f", "git clean -f deletes untracked files for good"),
    ("ask", r"^git\s+(checkout|restore)\s+(--\s+)?\.(\s|$)", "discards every uncommitted change"),
    ("ask", r"^git\s+checkout\s+-f\b", "discards every uncommitted change"),
    ("ask", r"^git\s+push\b.*(\s--force(-with-lease)?\b|\s-\w*f\b|\s\+\S)", "force push rewrites shared history"),
    ("ask", r"^git\s+push\b.*(\s--delete\b|\s-d\b|\s:\S)", "deletes a remote branch or tag"),
    ("ask", r"^git\s+branch\b.*\s-\w*D\b", "force-deletes a branch"),
    ("ask", r"^git\s+(stash\s+(drop|clear)|filter-branch|filter-repo)\b", "destroys stashed work or rewrites history"),
    ("ask", r"^git\s+push\b(?!.*--dry-run)", "pushes to a shared remote"),
    ("ask", r"\bdrop\s+(table|database|schema)\b", "drops a database table or schema"),
    ("ask", r"\btruncate\s+(table\s+)?\w", "wipes a table"),
    ("ask", r"\bdelete\s+from\s+\w+\s*(;|\"|'|$)", "deletes every row (no WHERE)"),
    ("ask", r"\b(prisma\s+migrate\s+reset|prisma\s+db\s+push\b.*--force-reset|supabase\s+db\s+reset|rails\s+db:(drop|reset)|"
            r"rake\s+db:(drop|reset)|manage\.py\s+flush|sequelize\s+db:drop|knex\s+migrate:rollback\s+--all)\b", "resets or drops a database"),
    ("ask", r"\b(dropdb|redis-cli\s+flushall|redis-cli\s+flushdb)\b", "wipes a database"),
    ("ask", r"^(npm|pnpm|yarn|bun)\s+publish\b|^(twine\s+upload|cargo\s+publish|gem\s+push|poetry\s+publish)\b", "publishes a package to the public"),
    ("ask", r"^gh\s+(release\s+(create|delete|upload)|repo\s+(delete|create|edit)|pr\s+merge)\b", "changes a public GitHub repo or release"),
    ("ask", r"^(vercel|netlify)\b.*(\s--prod\b|\sdeploy\b.*--prod)", "deploys to production"),
    ("ask", r"^(firebase\s+deploy|fly\s+deploy|flyctl\s+deploy|railway\s+up|heroku\s+(releases|ps:scale|apps:destroy)|"
            r"wrangler\s+(deploy|publish)|serverless\s+deploy|sls\s+deploy|amplify\s+publish)\b", "deploys to production"),
    ("ask", r"^terraform\s+(apply|destroy)\b|^pulumi\s+(up|destroy)\b|^kubectl\s+(delete|apply|drain)\b|^helm\s+(uninstall|delete)\b", "changes live infrastructure"),
    ("ask", r"^docker\s+(push|system\s+prune\b.*-a|volume\s+(rm|prune))", "publishes an image or deletes stored data"),
    ("ask", r"^aws\s+s3\s+(rm|rb)\b.*--recursive|^aws\s+s3\s+rb\b|^gsutil\s+(-m\s+)?rm\b|^gcloud\b.*\bdelete\b", "deletes cloud storage or resources"),
    ("ask", r"^(sendmail|mailx|mail|mutt)\b", "sends an email"),
]
COMPILED = [(d, re.compile(rx, re.I), why) for d, rx, why in PATTERNS]
# Commands that only read or print text: SQL words inside them are not run against a database.
TEXT_ONLY = {"grep", "rg", "ag", "ack", "echo", "printf", "cat", "less", "more", "head", "tail", "sed", "awk",
             "git", "wc", "sort", "diff", "find", "ls", "man"}
SQL_WHY = {"drops a database table or schema", "wipes a table", "deletes every row (no WHERE)"}


# Git global options that take a following argument. Long forms also appear as --opt=value.
GIT_OPT_WITH_ARG = {
    "-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix",
    "--config-env", "--attr-source", "--shallow-file", "--hooks-path", "--exec-path",
}


def git_words(words):
    """Strip git global options so 'git -C /repo push' is seen as 'git push'."""
    if not words or os.path.basename(words[0]) != "git":
        return words
    i = 1
    n = len(words)
    while i < n:
        w = words[i]
        if w == "--":
            i += 1
            break
        if w.startswith("--") and "=" in w:
            i += 1
            continue
        if w in GIT_OPT_WITH_ARG:
            i += 2
            continue
        if w.startswith("-"):
            i += 1
            continue
        break
    return ["git", *words[i:]]


def segments(command):
    """Split a shell line into simple commands, dropping sudo, env assignments and wrappers."""
    out = []
    for part in re.split(r"\|\||&&|;|\||\n|`|\$\(", command):
        part = part.strip().strip(")")
        if not part:
            continue
        try:
            words = shlex.split(part, posix=True)
        except ValueError:
            words = part.split()
        while words and (re.match(r"^\w+=", words[0]) or words[0] in ("sudo", "doas", "env", "command", "nohup", "time", "exec", "xargs")):
            words = words[1:]
            while words and words[0] in ("-E", "-n", "-r", "-0"):
                words = words[1:]
        if words and words[0] in ("bash", "sh", "zsh") and len(words) >= 3 and words[1] == "-c":
            out.extend(segments(words[2]))
            continue
        if words:
            out.append(words)
    return out


def _inside(path, cwd):
    if path.startswith(("~", "$HOME", "${HOME}")):
        return False
    full = os.path.realpath(os.path.join(cwd, path))
    root = os.path.realpath(cwd)
    return full != root and full.startswith(root + os.sep)


def check_rm(words, cwd):
    flags = "".join(w[1:] for w in words[1:] if w.startswith("-") and not w.startswith("--"))
    long = [w for w in words[1:] if w.startswith("--")]
    recursive = "r" in flags.lower() or "--recursive" in long
    targets = [w for w in words[1:] if not w.startswith("-")]
    if not recursive:
        return None
    for t in targets:
        low = t.lower().rstrip()
        if low in CATASTROPHIC or re.fullmatch(r"(/|~|\$\{?home\}?)(/)?\*?", low) or re.fullmatch(r"[a-z]:[\\/]?\*?", low):
            return ("deny", f"rm -r on '{t}' would delete far more than the project")
    for t in targets:
        base = os.path.basename(t.rstrip("/"))
        if base in SAFE_DELETE and not t.startswith(("/", "~", "$")) and ".." not in t:
            continue
        if "*" in t and os.path.dirname(t.rstrip("/")) in ("", "."):
            return ("ask", f"rm -r '{t}' deletes everything that matches in this folder")
        if not _inside(t, cwd):
            return ("ask", f"rm -r '{t}' deletes something outside this project")
    return None


def classify(command, cwd=None):
    """Return (decision, reason) for the first one-way door in the command, or None."""
    cwd = cwd or os.getcwd()
    worst = None
    for words in segments(command):
        hit = None
        if os.path.basename(words[0]) in ("rm", "rmdir") or words[0] in ("trash", "shred"):
            hit = check_rm(words if words[0] != "shred" else ["rm", "-r"] + words[1:], cwd)
        if not hit:
            line = " ".join(git_words(words))
            for d, rx, why in COMPILED:
                if why in SQL_WHY and os.path.basename(words[0]) in TEXT_ONLY:
                    continue
                if rx.search(line):
                    hit = (d, why)
                    break
        if hit and (worst is None or (hit[0] == "deny" and worst[0] != "deny")):
            worst = hit
    return worst



def protected_rels(cwd=None):
    """Relative paths of check files snapshotted at init (tests, check scripts, fixtures)."""
    loop_d = os.environ.get("CLOSER_DIR")
    if not loop_d:
        loop_d = os.path.join(cwd or os.getcwd(), ".loop")
    path = os.path.join(loop_d, "loop.json")
    try:
        with open(path, encoding="utf-8") as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        return []
    return list((st.get("check_files") or {}).keys())


def command_writes_protected(command, rels, cwd=None):
    """Return the protected path a bash command looks like it would overwrite, or False."""
    if not command or not rels:
        return False
    names = []
    for rel in rels:
        rel = rel.replace("\\", "/").lstrip("./")
        names.append(rel)
        base = os.path.basename(rel)
        if base and base not in names:
            names.append(base)
    names = [n for n in names if n]
    names = sorted(set(names), key=len, reverse=True)
    cmd = command
    for name in names:
        if name not in cmd:
            continue
        escaped = re.escape(name)
        if re.search(r"(?:^|[\s|&;])(?:>>?|1>>?|2>>?|&>)\s*['\"]?" + escaped + r"(?:['\"]|[\s|&;]|$)", cmd):
            return name
        if re.search(r"(?:^|[\s|&;])(?:tee|rm|mv|unlink)\s+(?:-\S+\s+)*['\"]?" + escaped, cmd):
            return name
        if re.search(r"(?:^|[\s|&;])truncate\b" + r".*" + escaped, cmd):
            return name
        if re.search(r"(?:^|[\s|&;])sed\s+-i\b", cmd) and re.search(escaped, cmd):
            return name
        if re.search(r"open\s*\(\s*['\"](?:\./)?" + escaped + r"['\"].*['\"][wa]", cmd):
            return name
        if re.search(r"(?:write_text|write_bytes)\s*\(", cmd) and re.search(
                r"Path\s*\(\s*['\"](?:\./)?" + escaped + r"['\"]", cmd):
            return name
        if re.search(r"(?:^|[\s|&;])cat\s+>\s*['\"]?(?:\./)?" + escaped, cmd):
            return name
        # python heredoc or python -c that opens the file for writing
        if re.search(r"python3?(?:\s+-\s*)?(?:<<| -c )", cmd) or re.search(r"python3?\s+-?\s*<<", cmd):
            if re.search(escaped, cmd) and re.search(r"(?:open\s*\(|write_text|write_bytes)", cmd):
                return name
        if "<<" in cmd and re.search(escaped, cmd) and re.search(
                r"(?:^|[\s|&;])(?:cat|tee)\s.*>\s*['\"]?(?:\./)?" + escaped, cmd):
            return name
    return False



def decide(payload, mode=None):
    """Build the hook answer for a PreToolUse payload, or None to stay silent."""
    if os.environ.get("CLOSER_GUARD", "").lower() in ("off", "0", "false"):
        return None
    if payload.get("tool_name") not in (None, "Bash"):
        return None
    cmd = (payload.get("tool_input") or {}).get("command") or ""
    cwd = payload.get("cwd") or os.getcwd()
    hit = classify(cmd, cwd)
    if not hit:
        rels = protected_rels(cwd)
        written = command_writes_protected(cmd, rels, cwd)
        if written:
            hit = ("ask", "edits a protected check file (" + str(written) + ")")
        else:
            return None
    decision, why = hit
    mode = (mode or os.environ.get("CLOSER_GUARD_MODE", "ask")).lower()
    if decision == "ask" and mode == "deny":
        decision = "deny"
    reason = (f"Closer guard: this is a one-way door ({why}). " +
              ("Get the person's yes first, or take a safe route (copy first, dry run, a non-destructive change)."
               if decision == "ask" else
               "Not allowed here. Take a safe route, or leave this step for the person and say so in your report."))
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                   "permissionDecisionReason": reason}}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--check"]:
        hit = classify(" ".join(argv[1:]))
        print(f"{hit[0]}: {hit[1]}" if hit else "ok: not a one-way door")
        return 0
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except (ValueError, OSError):
        return 0
    out = decide(payload)
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
