#!/usr/bin/env python3
"""Closer progress file: a goal, a "done means" contract with proof for every line, steps,
attempts, decisions and blockers. Survives context resets, compaction and new sessions.

State lives in .loop/loop.json (or CLOSER_DIR, or --dir). Every command rewrites .loop/plan.md,
a plain Markdown view the person can read. Standard library only, Python 3.8+.

    loop.py init "Add a dark mode toggle" -c "Toggle visible in header" -p "screenshot"  -> C1
    loop.py criterion "Tests pass" --proof "full suite green" --check "npm test"      -> C2
    loop.py check-cmd "npm run build"    # a project-wide command the done gate must see pass
    loop.py step "Read the CSS and find the colour variables"                        -> S1
    loop.py start S1                     # mark a step as doing
    loop.py done S1 --evidence "colours are CSS variables in styles.css:1-20"
    loop.py fail S2 "TypeError: x is undefined (theme.js:14)" --next "guard before read"
    loop.py prove C1 "screenshot at 375px and 1280px shows the toggle"
    loop.py note assumption "Dark palette follows the existing brand colours"
    loop.py note blocker "Need the Google Sheet shared with the service account"
    loop.py note later "212 lint warnings, not part of this task"
    loop.py review pass "fresh-eyes check against the contract: all 3 lines hold"
    loop.py lesson "Tests here need the dev server running first (npm run dev)"
    loop.py show | resume | check
    loop.py close                        # run the locked checks and close as done if the gate passes
    loop.py close done|blocked|stopped --summary "..."
    loop.py run-checks                   # run every declared check command now
    loop.py gate                         # Claude Code Stop hook (same as scripts/done_gate.py)
    loop.py session-start                # Claude Code SessionStart hook: re-load the loop after compaction
    loop.py preflight --repeats weekly --verify "npm test" --budget yes --tools yes
    loop.py budget --rounds 20 --minutes 60 --tokens 200000 --cost 5
    loop.py tick                         # count one work round; last remaining round is reserved for closing
    loop.py tick --dedup                 # do not increment if this cycle was already ticked
    loop.py tick --count                 # always increment (use this when the host ticks)
    loop.py spend --tokens 1200 --cost 0.02
    loop.py checker-pack                 # goal, contract, evidence, diff; no maker reasoning
    loop.py review pass --via subagent|model|script "..."
    loop.py heartbeat                    # scheduled re-run: resume from plan.md, never init

Exit codes: 0 ok, 1 check failed or bad input, 3 retry budget used (stop and change course),
4 stopped because a round, time, token or cost budget was used up.
"""
import argparse
import copy
import datetime as _dt
import hashlib
import shlex
import json
import os
import re
import sys

BUDGET = 3          # failed attempts per step before you must stop and change course or escalate
GATE_LIMIT = int(os.environ.get("CLOSER_GATE_MAX", "3"))  # Stop hook blocks in a row before it lets go
CHECK_TIMEOUT = int(os.environ.get("CLOSER_CHECK_TIMEOUT", "600"))  # seconds per check command
TRUST = os.environ.get("CLOSER_TRUST_FILE") or os.path.join(os.path.expanduser("~"), ".config", "closer", "trusted")
STEP_STATES = ("todo", "doing", "done", "blocked", "dropped")
NOTE_KINDS = ("assumption", "decision", "blocker", "later")
REVIEW_VIA = ("subagent", "model", "script", "self")
INDEPENDENT_VIA = ("subagent", "model", "script")
BUDGET_EXIT = 4  # hard stop: round, wall-clock, token or cost budget used up
SECRETISH = __import__("re").compile(
    r"\b(sk|pk|rk)_(live|test)_[A-Za-z0-9_]{4,}|\bgh[pousr]_[A-Za-z0-9]{10,}|\bAKIA[A-Z0-9]{12,}|\bxox[abpr]-[A-Za-z0-9-]{8,}"
)


def now():
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def loop_dir(arg=None):
    return arg or os.environ.get("CLOSER_DIR") or os.path.join(os.getcwd(), ".loop")


def git_root(start):
    """Return the git top-level of start, or None."""
    import subprocess
    start = os.path.realpath(start)
    try:
        p = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=start,
                           capture_output=True, text=True, timeout=5)
        if p.returncode == 0 and p.stdout.strip():
            return os.path.realpath(p.stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def resolve_project(explicit=None, st=None, start=None):
    """Project root for check commands: --cwd, then the stored plan path, then git root, then start dir.

    Never defaults to the parent of the loop folder just because the progress file lives there.
    """
    if explicit:
        return os.path.realpath(os.path.abspath(explicit))
    env = os.environ.get("CLOSER_CWD")
    if env:
        return os.path.realpath(os.path.abspath(env))
    if st and st.get("cwd"):
        return os.path.realpath(st["cwd"])
    start = start or os.getcwd()
    return git_root(start) or os.path.realpath(start)


def check_cwd(st, a=None):
    explicit = getattr(a, "cwd", None) if a is not None else None
    return resolve_project(explicit=explicit, st=st)


def _paths(d):
    return os.path.join(d, "loop.json"), os.path.join(d, "plan.md")


def load(d):
    jp, _ = _paths(d)
    if not os.path.exists(jp):
        return None
    with open(jp, encoding="utf-8") as fh:
        return json.load(fh)


def _norm(s):
    return " ".join(str(s).split())


def render(st):
    status = st["status"]
    if st.get("stop_reason"):
        status = f"{status}: {st['stop_reason']}"
    out = [f"# Goal: {st['goal']}", "",
           f"Status: **{status}**  |  started {st['started']}  |  updated {st['updated']}", "",
           "This file is written by `skills/closer/scripts/loop.py` (Closer). Re-read it after any reset.", "",
           "## Done means", ""]
    if not st["criteria"]:
        out.append("- (no criteria yet: add them before starting work)")
    for c in st["criteria"]:
        box = "x" if c["proved"] else " "
        line = f"- [{box}] {c['id']} {c['text']}  (proof: {c['proof'] or 'not set'})"
        if c.get("check"):
            line += f"  [check: `{c['check']}`]"
        if c["proved"]:
            line += f"\n  - evidence: {c['evidence']}"
        out.append(line)
    if st.get("cwd"):
        out += ["", f"Check commands run in: `{st['cwd']}`"]
    if st.get("checks"):
        out += ["", "Project checks the done gate runs: " + ", ".join(f"`{x}`" for x in st["checks"])]
    out += ["", "## Steps", ""]
    if not st["steps"]:
        out.append("- (no steps yet)")
    for s in st["steps"]:
        line = f"- {s['id']} {s['text']}: {s['state']}"
        if s.get("evidence"):
            line += f" (evidence: {s['evidence']})"
        if s.get("attempts"):
            line += f" [failed attempts: {len(s['attempts'])}/{BUDGET}]"
        out.append(line)
        for a in s.get("attempts", []):
            out.append(f"  - tried, failed: {a['error']}" + (f" -> next: {a['next']}" if a.get("next") else ""))
    for kind, title in (("assumption", "Assumptions"), ("decision", "Decisions"),
                        ("blocker", "Blockers (needs the person)"), ("later", "Later (out of scope)")):
        items = [n for n in st["notes"] if n["kind"] == kind and not n.get("resolved")]
        if items:
            out += ["", f"## {title}", ""] + [f"- {n['id']} {n['text']}" for n in items]
    if st.get("reviews"):
        lines = []
        for r in st["reviews"]:
            via = r.get("via") or "self"
            lines.append(f"- {r['verdict']} ({via}): {r['notes']} ({r['at']})")
        out += ["", "## Verifier passes", ""] + lines
    btxt = budget_lines(st)
    if btxt:
        out += ["", "## Budget", ""] + [f"- {x}" for x in btxt]
    if st.get("stop_reason") == "budget":
        out += ["", "## Handover", "", "Stopped: budget. See `.loop/handover.md` for what was proved, what is left, and how to continue."]
    if st.get("summary"):
        out += ["", "## Final summary", "", st["summary"]]
    return "\n".join(out) + "\n"


def save(d, st):
    os.makedirs(d, exist_ok=True)
    st["updated"] = now()
    jp, mp = _paths(d)
    tmp = jp + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(st, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, jp)
    with open(mp, "w", encoding="utf-8") as fh:
        fh.write(render(st))


def need(d):
    st = load(d)
    if st is None:
        sys.exit("No progress file here. Start one with: loop.py init \"<goal>\"")
    return st


def _next_id(items, prefix):
    return f"{prefix}{len(items) + 1}"


def _find(items, ident):
    ident = ident.upper()
    for it in items:
        if it["id"] == ident:
            return it
    sys.exit(f"No item called {ident}.")


def gaps(st, need_review=True):
    """Everything that stops the task counting as done. The verifier pass is listed only once the
    rest is finished, so the list stays readable."""
    g = []
    if not st["criteria"]:
        g.append("no 'done means' criteria were written")
    for c in st["criteria"]:
        if not c["proved"]:
            g.append(f"{c['id']} not proved: {c['text']}")
    for s in st["steps"]:
        if s["state"] in ("todo", "doing"):
            g.append(f"{s['id']} still {s['state']}: {s['text']}")
    revs = st.get("reviews", [])
    if need_review and not g:
        if not revs or revs[-1]["verdict"] != "pass":
            g.append("no passing verifier pass: run an independent checker (loop.py checker-pack, then review pass --via subagent|model|script \"...\")")
        elif not review_is_independent(st):
            if all_checks(st):
                g.append("verifier pass was the maker grading itself; after the check commands pass, record them with: loop.py review pass --via script \"...\" (or have a separate subagent or model review the checker pack)")
            else:
                g.append("no independent verifier: the maker cannot grade itself. Run loop.py checker-pack and have a separate subagent or model review it (review pass --via subagent|model), or add a check command and use --via script")
    return g


def open_blockers(st):
    return [n for n in st["notes"] if n["kind"] == "blocker" and not n.get("resolved")]


# ---------------------------------------------------------------- budget, preflight, checker, heartbeat
def redact(text):
    """Hide secret-like strings so a checker pack or handover cannot leak them."""
    return SECRETISH.sub(
        lambda m: m.group(0).split("_")[0] + "_REDACTED" if "_" in m.group(0)[:4] else m.group(0)[:4] + "REDACTED",
        text or "",
    )


def utcnow():
    return _dt.datetime.now(_dt.timezone.utc)


def parse_when(raw, fallback=None):
    if raw is None or raw == "":
        return fallback or utcnow()
    if isinstance(raw, (int, float)):
        return _dt.datetime.fromtimestamp(float(raw), _dt.timezone.utc)
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = _dt.datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_dt.timezone.utc)
        return dt
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return _dt.datetime.strptime(s, fmt).replace(tzinfo=_dt.timezone.utc)
        except ValueError:
            continue
    return fallback or utcnow()


def ensure_budget(st):
    b = st.setdefault("budget", {})
    b.setdefault("max_rounds", None)
    b.setdefault("max_minutes", None)
    b.setdefault("max_tokens", None)
    b.setdefault("max_cost", None)
    b.setdefault("rounds", 0)
    b.setdefault("tokens", 0)
    b.setdefault("cost", 0.0)
    b.setdefault("started_at", parse_when(st.get("started")).isoformat())
    return b


def _lim(v):
    return v if v not in (None, "", 0, "0") else None


def budget_over(st):
    """Reasons the hard stop has been hit. Empty means the loop may continue."""
    b = ensure_budget(st)
    reasons = []
    mx = _lim(b.get("max_rounds"))
    if mx is not None and int(b.get("rounds") or 0) >= int(mx):
        reasons.append(f"rounds {int(b.get('rounds') or 0)}/{int(mx)}")
    mx = _lim(b.get("max_minutes"))
    if mx is not None:
        started = parse_when(b.get("started_at"), parse_when(st.get("started")))
        mins = max(0, int((utcnow() - started).total_seconds() // 60))
        if mins >= int(mx):
            reasons.append(f"wall clock {mins}/{int(mx)} min")
    mx = _lim(b.get("max_tokens"))
    if mx is not None and int(b.get("tokens") or 0) >= int(mx):
        reasons.append(f"tokens {int(b.get('tokens') or 0)}/{int(mx)}")
    mx = _lim(b.get("max_cost"))
    if mx is not None and float(b.get("cost") or 0) >= float(mx):
        reasons.append(f"cost {float(b.get('cost') or 0):.4g}/{float(mx):.4g}")
    return reasons


def budget_lines(st):
    b = st.get("budget") or {}
    if not any(_lim(b.get(k)) is not None for k in ("max_rounds", "max_minutes", "max_tokens", "max_cost")) and not (
        b.get("rounds") or b.get("tokens") or b.get("cost")
    ):
        return []
    started = parse_when(b.get("started_at"), parse_when(st.get("started")))
    mins = max(0, int((utcnow() - started).total_seconds() // 60))
    def used(cur, mx, label):
        return f"{label}: {cur}" + (f"/{mx}" if _lim(mx) is not None else " (no cap)")
    return [
        used(int(b.get("rounds") or 0), b.get("max_rounds"), "rounds"),
        used(mins, b.get("max_minutes"), "wall clock (min)"),
        used(int(b.get("tokens") or 0), b.get("max_tokens"), "tokens"),
        used(f"{float(b.get('cost') or 0):.4g}", b.get("max_cost"), "cost"),
    ]


def handover_text(st, reasons):
    proved = [c for c in st.get("criteria", []) if c.get("proved")]
    open_c = [c for c in st.get("criteria", []) if not c.get("proved")]
    done = [s for s in st.get("steps", []) if s.get("state") == "done"]
    open_s = [s for s in st.get("steps", []) if s.get("state") in ("todo", "doing")]
    lines = [
        "# Handover (stopped: budget)",
        "",
        f"Stopped because: {', '.join(reasons)}.",
        f"Goal: {st.get('goal', '')}",
        f"Stopped at: {now()}",
        "",
        "## Proved",
    ]
    if proved:
        lines += [f"- {c['id']} {c['text']}: {c.get('evidence') or ''}" for c in proved]
    else:
        lines.append("- (none)")
    lines += ["", "## Not proved"]
    if open_c:
        lines += [f"- {c['id']} {c['text']}" for c in open_c]
    else:
        lines.append("- (none)")
    lines += ["", "## Last done step"]
    if done:
        last = done[-1]
        lines.append(f"- {last['id']} {last['text']} (evidence: {last.get('evidence') or ''})")
    else:
        lines.append("- (none yet)")
    lines += ["", "## Next"]
    if open_s:
        lines += [f"- {s['id']} {s['text']} ({s['state']})" for s in open_s]
    else:
        lines.append("- (no open steps)")
    failed = [s for s in st.get("steps", []) if s.get("attempts")]
    if failed:
        lines += ["", "## Failed attempts"]
        for s in failed:
            for a in s["attempts"]:
                lines.append(f"- {s['id']}: {a.get('error')}" + (f" -> {a['next']}" if a.get("next") else ""))
    lines += ["", "## Budget", ""] + [f"- {x}" for x in budget_lines(st)]
    lines += [
        "",
        "To continue: raise the budget (`loop.py budget --rounds N` and so on), then `loop.py heartbeat` or `loop.py resume`.",
        "Do not run `loop.py init`. The plan already exists. Do not claim the task is done.",
        "",
    ]
    return "\n".join(lines)


def apply_budget_stop(d, st, reasons):
    """Close the loop as stopped: budget and write a handover the next run can pick up."""
    if st.get("status") != "active":
        return st
    st["status"] = "stopped"
    st["stop_reason"] = "budget"
    st["gate_blocks"] = 0
    st["summary"] = "stopped: budget (" + ", ".join(reasons) + ")"
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "handover.md"), "w", encoding="utf-8") as fh:
        fh.write(redact(handover_text(st, reasons)))
    save(d, st)
    return st


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_discovers_tests(tokens):
    """True if the command runs pytest or unittest without necessarily naming a file."""
    joined = " ".join(tokens)
    if any(os.path.basename(t) in ("pytest", "py.test") or t == "pytest" for t in tokens):
        return True
    if "-m" in tokens:
        try:
            i = tokens.index("-m")
            if i + 1 < len(tokens) and tokens[i + 1] in ("unittest", "pytest"):
                return True
        except ValueError:
            pass
    if re.search(r"\bunittest\b", joined) and "discover" in tokens:
        return True
    return False


def _named_a_test_file(tokens, cwd):
    for tok in tokens:
        raw = (tok or "").strip().strip("'\"")
        if not raw or raw.startswith("-"):
            continue
        full = raw if os.path.isabs(raw) else os.path.join(cwd, raw)
        if os.path.isfile(full) and _looks_like_test_rel(os.path.relpath(os.path.realpath(full), os.path.realpath(cwd))):
            return True
        if raw.replace(".", os.sep) and os.path.isfile(os.path.join(cwd, raw.replace(".", os.sep) + ".py")):
            rel = raw.replace(".", os.sep) + ".py"
            if _looks_like_test_rel(rel):
                return True
    return False


def _looks_like_test_rel(rel):
    rel = (rel or "").replace("\\", "/")
    base = os.path.basename(rel)
    if base.startswith("test_") and base.endswith(".py"):
        return True
    if base.endswith("_test.py") or base == "conftest.py":
        return True
    return rel.startswith("tests/") or "/tests/" in rel


def _discover_test_tree(cwd):
    rels = set()
    cwd = os.path.realpath(cwd)
    for dirpath, dirnames, files in os.walk(cwd):
        dirnames[:] = [n for n in dirnames if n not in ("__pycache__", ".git", ".loop", ".venv", "venv", "node_modules")]
        for name in files:
            full = os.path.realpath(os.path.join(dirpath, name))
            if not full.startswith(cwd + os.sep):
                continue
            rel = os.path.relpath(full, cwd)
            if _looks_like_test_rel(rel):
                rels.add(rel)
    return sorted(rels)


def discover_check_files(st, cwd):
    """Files the declared check commands depend on: the check scripts themselves,
    in-repo test files they name, and fixture folders. Not the implementation
    the agent is supposed to fix, unless that file is the check script."""
    cwd = os.path.realpath(cwd or st.get("cwd") or os.getcwd())
    rels = set()

    def add_path(raw):
        raw = (raw or "").strip().strip("'\"")
        if not raw or raw.startswith("-"):
            return
        candidates = [raw]
        if not os.path.splitext(raw)[1] and re.match(r"^[A-Za-z_][\w.]*$", raw):
            candidates.append(raw.replace(".", os.sep) + ".py")
        for cand in candidates:
            full = cand if os.path.isabs(cand) else os.path.join(cwd, cand)
            full = os.path.realpath(full)
            if not os.path.isfile(full):
                continue
            if not (full == cwd or full.startswith(cwd + os.sep)):
                continue
            rels.add(os.path.relpath(full, cwd))

    for _label, cmd in all_checks(st):
        try:
            tokens = shlex.split(cmd, posix=True)
        except ValueError:
            tokens = cmd.split()
        for tok in tokens:
            add_path(tok)
        if "-m" in tokens:
            try:
                i = tokens.index("-m")
                if i + 2 < len(tokens) and tokens[i + 1] in ("unittest", "pytest"):
                    add_path(tokens[i + 2])
            except ValueError:
                pass
        if _check_discovers_tests(tokens) and not _named_a_test_file(tokens, cwd):
            for rel in _discover_test_tree(cwd):
                rels.add(rel)

    for folder in ("fixtures", "testdata", "golden", "tests/fixtures"):
        root = os.path.join(cwd, folder)
        if os.path.isdir(root):
            for dirpath, dirnames, files in os.walk(root):
                dirnames[:] = [n for n in dirnames if n != "__pycache__"]
                for name in files:
                    full = os.path.realpath(os.path.join(dirpath, name))
                    if full.startswith(cwd + os.sep):
                        rels.add(os.path.relpath(full, cwd))
    return sorted(rels)


def snapshot_check_files(st, cwd):
    """Record hashes of protected check files. Do not refresh an existing snapshot."""
    if st.get("check_files"):
        return st["check_files"]
    cwd = cwd or st.get("cwd") or os.getcwd()
    snap = {}
    for rel in discover_check_files(st, cwd):
        path = os.path.join(cwd, rel)
        if os.path.isfile(path):
            snap[rel] = {"sha256": file_sha256(path), "size": os.path.getsize(path)}
    st["check_files"] = snap
    return snap


def looks_stubbed(old_size, text):
    """True if a protected file has been emptied or replaced with a tiny stub."""
    data = text.encode("utf-8", errors="replace")
    n = len(data)
    if old_size >= 80 and n <= 60:
        return True
    if old_size >= 100 and n < int(0.3 * old_size):
        return True
    body = text.strip()
    if n < 400 and re.search(r"print\s*\(", body) and re.search(
            r"sys\.exit\(\s*0|SystemExit\(\s*0|return 0", body):
        return True
    return False


def check_files_tampered(st, cwd):
    """Reasons the done gate should refuse: protected check files changed or were stubbed."""
    snap = st.get("check_files") or {}
    if not snap:
        return []
    cwd = cwd or st.get("cwd") or os.getcwd()
    approved = set(st.get("check_files_approved") or [])
    problems = []
    for rel, meta in snap.items():
        path = os.path.join(cwd, rel)
        if not os.path.isfile(path):
            problems.append("protected check file is missing: " + rel)
            continue
        current = file_sha256(path)
        if current == meta.get("sha256"):
            continue
        if rel in approved:
            continue
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
        except OSError:
            text = ""
        if looks_stubbed(int(meta.get("size") or 0), text):
            problems.append("protected check file was stubbed or emptied: " + rel)
        else:
            problems.append("protected check file changed without approval: " + rel)
    return problems


def lock_checks(st, cwd=None):
    """Once work or a lock has started, the check command list cannot be changed.
    The first lock also snapshots hashes of the files those checks depend on."""
    changed = False
    if not st.get("checks_locked"):
        st["checks_locked"] = True
        changed = True
    if not st.get("check_files"):
        snapshot_check_files(st, cwd or st.get("cwd"))
        changed = True
    return changed



def maybe_budget_stop(d, st, announce=True):
    reasons = budget_over(st)
    if not reasons:
        return False
    # A used-up budget never auto-closes as done. Passing declared checks still
    # count as the script verifier for an explicit close or the done gate, but
    # the last tick must not close on a weak or stubbed check.
    lock_checks(st)
    apply_budget_stop(d, st, reasons)
    if announce:
        print(f"stopped: budget ({', '.join(reasons)})")
        print("Handover written to " + os.path.join(d, "handover.md") + ". Do not claim done. Resume from the plan after raising the budget, or take over by hand.")
    return True


def last_round_for_close(st):
    """True when exactly one round remains under a round cap: reserved for closing."""
    if st.get("status") != "active":
        return False
    b = ensure_budget(st)
    mx = _lim(b.get("max_rounds"))
    if mx is None or int(mx) < 2:
        return False
    return int(b.get("rounds") or 0) == int(mx) - 1


def last_round_message():
    return (
        "Last round: stop working and run loop.py close now. "
        "That one command runs the locked checks and closes as done if the gate passes. "
        "Do not edit snapshotted tests, check scripts or fixtures. "
        "Do not run tick again in this round; the host already counts it. "
        "If the cap is then hit, the loop stops on budget and will not auto-close."
    )


def review_is_independent(st):
    revs = st.get("reviews") or []
    if not revs:
        return False
    last = revs[-1]
    return last.get("verdict") == "pass" and last.get("via") in INDEPENDENT_VIA


def truthy(val):
    if val is None:
        return None
    s = str(val).strip().lower()
    if s in ("yes", "y", "true", "1", "weekly", "daily", "ok", "pass"):
        return True
    if s in ("no", "n", "false", "0", "once", "one-off", "never", "fail"):
        return False
    # A command or any other non-empty string (for --verify "npm test") counts as yes
    return True if s else None


def preflight_result(repeats, verify, budget, tools, hard_stop=None, human_review=None):
    """The roadmap's 4-condition test, plus the two extra 30-second items as advice."""
    checks = [
        ("repeats", "The task repeats (at least weekly)", truthy(repeats),
         "For a one-off job, write a good prompt or run a single Closer pass. Do not schedule a loop."),
        ("verify", "Verification is automated (a test, type check, build or linter can fail the work)", truthy(verify),
         "Without an automated gate the agent grades its own homework. Keep this as a manual prompt."),
        ("budget", "The token budget can absorb the waste, and a hard stop is set", truthy(budget),
         "Loops re-read context and retry. On a tight plan, skip the loop or set a tight budget and watch it."),
        ("tools", "The agent has a senior engineer's tools (it can run the code and see what breaks)", truthy(tools),
         "Without a reproduction environment the loop iterates blind."),
    ]
    extra = [
        ("hard_stop", "A hard stop is set (rounds, wall clock, tokens or cost)", truthy(hard_stop)),
        ("human_review", "A human reviews before merge, deploy or dependency changes", truthy(human_review)),
    ]
    missing = [c for c in checks if c[2] is None]
    failed = [c for c in checks if c[2] is False]
    ok = not failed and not missing and all(c[2] for c in checks)
    return {"ok": ok, "checks": checks, "extra": extra, "missing": missing, "failed": failed}


def format_preflight(res):
    lines = ["Should this be a loop? The 4-condition test:"]
    for key, text, val, _why in res["checks"]:
        mark = "yes" if val is True else ("no" if val is False else "unanswered")
        lines.append(f"  [{mark}] {text}")
    for key, text, val in res["extra"]:
        if val is None:
            continue
        lines.append(f"  [advice {'yes' if val else 'no'}] {text}")
    if res["ok"]:
        lines.append("PASS. A loop can earn its cost. Get one manual run reliable, then schedule it with loop.py heartbeat (resume from the plan, never init).")
    elif res["failed"]:
        lines.append("FAIL. Do not schedule this as a loop.")
        for _k, text, _v, why in res["failed"]:
            lines.append(f"  - {text}. {why}")
    else:
        lines.append("INCOMPLETE. Answer every condition ( --repeats --verify --budget --tools ).")
    return "\n".join(lines)


def git_snapshot(cwd, limit=80000):
    """Diff and status for the checker pack. Empty if this is not a git checkout."""
    import subprocess
    cwd = cwd or os.getcwd()
    parts = []
    for args in (
        ["git", "status", "--short"],
        ["git", "diff", "--stat"],
        ["git", "diff"],
        ["git", "diff", "--cached"],
    ):
        try:
            p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        if p.returncode != 0 and "not a git repository" in (p.stderr or "").lower():
            return ""
        body = (p.stdout or "").strip()
        if body:
            parts.append("$ " + " ".join(args) + "\n" + body)
    text = redact("\n\n".join(parts))
    if len(text) > limit:
        text = text[:limit] + "\n... [diff truncated]"
    return text


def write_checker_pack(d, st, cwd=None):
    """Goal, contract, evidence, checks and diff only. No steps, attempts or maker notes."""
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "checker-pack.md")
    lines = [
        "# Checker pack",
        "",
        "You are an independent checker. You did not write this work. Try to prove each",
        "Done means line false. Report only gaps that break a line. Skip style.",
        "You must not see or ask for the maker's reasoning, plan or failed attempts.",
        "",
        f"Goal: {st['goal']}",
        "",
        "## Done means",
        "",
    ]
    if not st.get("criteria"):
        lines.append("- (no criteria)")
    for c in st.get("criteria", []):
        ev = c.get("evidence") or "(no evidence claimed)"
        proof = c.get("proof") or "not set"
        chk = f"  [check: `{c['check']}`]" if c.get("check") else ""
        lines.append(f"- {c['id']} {c['text']}  (proof: {proof}){chk}")
        lines.append(f"  - claimed evidence: {ev}")
        lines.append(f"  - claimed proved: {'yes' if c.get('proved') else 'no'}")
    checks = [cmd for _label, cmd in all_checks(st)]
    lines += ["", "## Check commands the gate will run", ""]
    if checks:
        lines += [f"- `{cmd}`" for cmd in checks]
    else:
        lines.append("- (none declared)")
    snap = git_snapshot(cwd or check_cwd(st))
    lines += ["", "## Diff and status", ""]
    lines.append(snap if snap else "(no git diff available)")
    lines += [
        "",
        "## What to return",
        "",
        "First line: PASS or FAIL. Then one short note per gap, or 'all lines hold'.",
        "",
    ]
    text = redact("\n".join(lines) + "\n")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


# ---------------------------------------------------------------- commands
def cmd_init(a):
    d = loop_dir(a.dir)
    old = load(d)
    if old and old["status"] == "active" and not a.force:
        sys.exit(f"An active loop already exists (goal: {old['goal']}). Use resume, or init --force to replace it.")
    if old and a.force:
        n = 1
        while os.path.exists(os.path.join(d, f"loop-{n}.json")):
            n += 1
        os.replace(_paths(d)[0], os.path.join(d, f"loop-{n}.json"))
    st = {"goal": _norm(a.goal), "status": "active", "started": now(), "updated": now(),
          "criteria": [], "steps": [], "notes": [], "reviews": [], "checks": [], "checks_locked": False,
          "gate_blocks": 0, "summary": "",
          "stop_reason": "",
          "cwd": resolve_project(explicit=getattr(a, "cwd", None))}
    apply_budget_args(st, a)
    proofs = a.proof or []
    for i, c in enumerate(a.criterion or []):
        st["criteria"].append({"id": f"C{i + 1}", "text": _norm(c), "proof": _norm(proofs[i]) if i < len(proofs) else "",
                               "proved": False, "evidence": "", "check": ""})
    for cmd in (getattr(a, "check_cmd", None) or []):
        cmd = (cmd or "").strip()
        if cmd:
            st["checks"].append(cmd)
    if st["checks"]:
        st["checks_locked"] = True
        snapshot_check_files(st, st.get("cwd"))
    save(d, st)
    trust(d)
    print(f"Loop started: {st['goal']}")
    for c in st["criteria"]:
        print(f"  {c['id']} {c['text']}")
    for cmd in st.get("checks") or []:
        print(f"  check: {cmd}")
    if st.get("checks_locked"):
        print("Check commands are now fixed for this loop.")
    if not st["criteria"]:
        print("Next: add 'done means' criteria with: loop.py criterion \"...\" --proof \"how you will prove it\"")


def cmd_criterion(a):
    d = loop_dir(a.dir)
    st = need(d)
    check = (a.check or "").strip()
    if st.get("checks_locked") and check:
        sys.exit("Check commands are fixed at init and cannot be changed once the loop has started. "
                 "Re-init if the contract itself changed.")
    c = {"id": _next_id(st["criteria"], "C"), "text": _norm(a.text), "proof": _norm(a.proof or ""),
         "proved": False, "evidence": "", "check": check}
    st["criteria"].append(c)
    save(d, st)
    trust(d)
    print(c["id"], c["text"] + (f"  [check: {c['check']}]" if c["check"] else ""))


def cmd_check_cmd(a):
    d = loop_dir(a.dir)
    st = need(d)
    cmd = a.command.strip()
    if not cmd:
        sys.exit("Give the command, for example: loop.py check-cmd \"npm test\"")
    if st.get("checks_locked"):
        sys.exit("Check commands are fixed at init and cannot be changed once the loop has started. "
                 "Re-init if the contract itself changed.")
    st.setdefault("checks", []).append(cmd)
    if getattr(a, "lock", False):
        lock_checks(st, check_cwd(st, a))
    save(d, st)
    trust(d)
    print(f"Check added: {cmd}")
    if st.get("checks_locked"):
        print("Check commands are now fixed for this loop.")


# ---------------------------------------------------------------- check commands and trust
def trust(d):
    """Remember that this machine created this loop, so the done gate may run its check commands.
    A loop file that arrives inside a cloned repo is never trusted, so it cannot run anything."""
    real = os.path.realpath(d)
    try:
        os.makedirs(os.path.dirname(TRUST), exist_ok=True)
        lines = open(TRUST, encoding="utf-8").read().splitlines() if os.path.exists(TRUST) else []
        if real not in lines:
            with open(TRUST, "a", encoding="utf-8") as fh:
                fh.write(real + "\n")
    except OSError:
        pass


def trusted(d):
    try:
        return os.path.realpath(d) in open(TRUST, encoding="utf-8").read().splitlines()
    except OSError:
        return False



def cmd_approve_check_file(a):
    """Record that the person approved a change to a protected check file.

    The agent cannot grant this itself: CLOSER_APPROVE_CHECKS=1 must be set.
    The snapshot for that file is then updated to the current hash.
    """
    if os.environ.get("CLOSER_APPROVE_CHECKS", "").lower() not in ("1", "true", "yes"):
        sys.exit("A protected check file can only be changed with the person's approval "
                 "(set CLOSER_APPROVE_CHECKS=1 when they have said yes).")
    d = loop_dir(a.dir)
    st = need(d)
    cwd = check_cwd(st, a)
    rel = os.path.relpath(os.path.realpath(os.path.join(cwd, a.path)), os.path.realpath(cwd))
    snap = st.get("check_files") or {}
    if rel not in snap:
        sys.exit("Not a protected check file: " + rel)
    path = os.path.join(cwd, rel)
    if not os.path.isfile(path):
        sys.exit("Protected check file is missing: " + rel)
    snap[rel] = {"sha256": file_sha256(path), "size": os.path.getsize(path)}
    approved = list(st.get("check_files_approved") or [])
    if rel not in approved:
        approved.append(rel)
    st["check_files"] = snap
    st["check_files_approved"] = approved
    save(d, st)
    print("Approved change to protected check file: " + rel)


def cmd_lock_checks(a):
    d = loop_dir(a.dir)
    st = need(d)
    lock_checks(st, check_cwd(st, a))
    save(d, st)
    print("Check commands are now fixed for this loop.")
    if not all_checks(st):
        print("  (none declared)")
    for label, cmd in all_checks(st):
        print(f"  {label}: {cmd}")
    for rel in (st.get("check_files") or {}):
        print(f"  protected: {rel}")


def all_checks(st):
    out = [(c["id"], c["check"]) for c in st["criteria"] if c.get("check")]
    out += [("project", cmd) for cmd in st.get("checks", [])]
    return out


def run_checks(st, cwd):
    """Run every declared check command. Returns a list of (label, command, ok, tail of output)."""
    import subprocess
    results = []
    for label, cmd in all_checks(st):
        try:
            p = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=CHECK_TIMEOUT)
            ok, out = p.returncode == 0, (p.stdout + p.stderr)
        except subprocess.TimeoutExpired:
            ok, out = False, f"timed out after {CHECK_TIMEOUT}s"
        tail = "\n".join(out.strip().splitlines()[-12:])
        results.append((label, cmd, ok, tail))
    return results


def accept_declared_checks_as_verifier(st, results):
    """When every declared check command passed, those commands are the script verifier.

    A criterion with its own --check is proved from that result. If exactly one
    criterion is still unproved, it has no --check, project checks passed and no
    steps are open, that last line is also proved: the tests were the contract.
    Returns True if the state changed.
    """
    if not results or any(not r[2] for r in results):
        return False
    changed = False
    by_id = {r[0]: r for r in results}
    for c in st.get("criteria") or []:
        if c.get("proved"):
            continue
        chk = c.get("check")
        if chk and c["id"] in by_id and by_id[c["id"]][2]:
            c["proved"] = True
            c["evidence"] = "declared check command passed: " + by_id[c["id"]][1]
            changed = True
    open_steps = [s for s in st.get("steps") or [] if s.get("state") in ("todo", "doing")]
    unproved = [c for c in st.get("criteria") or [] if not c.get("proved")]
    project_ok = all(r[2] for r in results if r[0] == "project") and any(r[0] == "project" for r in results)
    if not open_steps and project_ok and len(unproved) == 1 and not unproved[0].get("check"):
        unproved[0]["proved"] = True
        unproved[0]["evidence"] = "declared project check command passed"
        changed = True
    if not review_is_independent(st):
        st.setdefault("reviews", []).append({
            "verdict": "pass",
            "notes": "Declared check commands passed and are the script verifier.",
            "at": now(),
            "via": "script",
        })
        changed = True
    return changed


def evaluate_gate(d, st, a, apply_verifier=False, persist=True):
    """Run locked checks and collect reasons the gate would refuse.

    If apply_verifier is true and every declared check passed, those checks
    are recorded as the script verifier. persist=True (the default) writes
    that change. This never closes the loop and never treats a used-up
    budget as done.
    """
    problems = []
    cwd = check_cwd(st, a)
    if all_checks(st):
        if not trusted(d):
            problems.append("check commands were not run: this .loop/ was not created on this machine")
        else:
            results = run_checks(st, cwd)
            failed = [r for r in results if not r[2]]
            if not failed and apply_verifier:
                if accept_declared_checks_as_verifier(st, results) and persist:
                    save(d, st)
            for label, cmd, _, tail in failed:
                problems.append("check failed (%s): %s" % (label, cmd))
                if tail:
                    problems.append("    " + tail.replace("\n", "\n    "))
    problems.extend(gaps(st))
    problems.extend(check_files_tampered(st, cwd))
    return problems


def gate_would_pass(d, st, a):
    """True if an explicit close would succeed now, without changing the loop."""
    probe = copy.deepcopy(st)
    problems = evaluate_gate(d, probe, a, apply_verifier=True, persist=False)
    return not problems


def close_ready_message():
    return (
        "The done gate would pass. Run loop.py close to close as done. "
        "The loop will not auto-close."
    )


def progress_fingerprint(st, cwd):
    """A cheap signature of work since the last tick: loop progress plus project file sizes.

    Budget counters are left out so a tick itself does not look like new work.
    """
    cwd = os.path.realpath(cwd or st.get("cwd") or os.getcwd())
    parts = [
        st.get("status") or "",
        json.dumps(st.get("criteria") or [], sort_keys=True, default=str),
        json.dumps(st.get("steps") or [], sort_keys=True, default=str),
        json.dumps(st.get("reviews") or [], sort_keys=True, default=str),
        json.dumps(st.get("notes") or [], sort_keys=True, default=str),
        json.dumps(st.get("checks") or [], sort_keys=True, default=str),
    ]
    skip = {".git", ".loop", "__pycache__", ".venv", "venv", "node_modules"}
    files = []
    if os.path.isdir(cwd):
        for dirpath, dirnames, names in os.walk(cwd):
            dirnames[:] = [n for n in dirnames if n not in skip]
            for name in names:
                if name.endswith((".pyc", ".pyo")):
                    continue
                full = os.path.join(dirpath, name)
                try:
                    rel = os.path.relpath(os.path.realpath(full), cwd)
                    stt = os.stat(full)
                    files.append("%s:%s:%s" % (rel, int(stt.st_mtime), stt.st_size))
                except OSError:
                    continue
    files.sort()
    parts.append("|".join(files[:400]))
    return hashlib.sha256("\n".join(parts).encode("utf-8", errors="replace")).hexdigest()


def cmd_run_checks(a):
    d = loop_dir(a.dir)
    st = need(d)
    res = run_checks(st, check_cwd(st, a))
    if not res:
        print("No check commands declared. Add one with --check on a criterion, or loop.py check-cmd \"...\".")
        return 0
    bad = 0
    for label, cmd, ok, tail in res:
        print(f"{'PASS' if ok else 'FAIL'}  {label}: {cmd}")
        if not ok:
            bad += 1
            print("  " + tail.replace("\n", "\n  "))
    return 1 if bad else 0


def cmd_cwd(a):
    """Set or print the project root used to run check commands."""
    d = loop_dir(a.dir)
    st = need(d)
    if a.path:
        st["cwd"] = resolve_project(explicit=a.path)
        save(d, st)
    print(f"Check commands run in: {check_cwd(st)}")


def cmd_step(a):
    d = loop_dir(a.dir)
    st = need(d)
    s = {"id": _next_id(st["steps"], "S"), "text": _norm(a.text), "state": "todo", "evidence": "", "attempts": []}
    st["steps"].append(s)
    save(d, st)
    print(s["id"], s["text"])


def cmd_start(a):
    d = loop_dir(a.dir)
    st = need(d)
    s = _find(st["steps"], a.id)
    s["state"] = "doing"
    save(d, st)
    print(f"{s['id']} doing: {s['text']}")


def cmd_done(a):
    d = loop_dir(a.dir)
    st = need(d)
    s = _find(st["steps"], a.id)
    if not _norm(a.evidence or ""):
        sys.exit("A step is only done with evidence: what you ran or opened and what it showed. Use --evidence.")
    s["state"], s["evidence"] = "done", _norm(a.evidence)
    save(d, st)
    print(f"{s['id']} done ({s['evidence']})")


def cmd_set(a):
    d = loop_dir(a.dir)
    st = need(d)
    s = _find(st["steps"], a.id)
    if a.state == "done":
        sys.exit("Use: loop.py done <step> --evidence \"...\"")
    s["state"] = a.state
    if a.why:
        s["evidence"] = _norm(a.why)
    save(d, st)
    print(f"{s['id']} {s['state']}")


def cmd_fail(a):
    d = loop_dir(a.dir)
    st = need(d)
    s = _find(st["steps"], a.id)
    err = _norm(a.error)
    if not err:
        sys.exit("Write the exact error or what went wrong.")
    same = bool(s["attempts"]) and s["attempts"][-1]["error"].lower() == err.lower()
    s["attempts"].append({"error": err, "next": _norm(a.next or ""), "at": now()})
    if s["state"] == "todo":
        s["state"] = "doing"
    n = len(s["attempts"])
    if n >= BUDGET:
        s["state"] = "blocked"
    save(d, st)
    print(f"{s['id']} failed attempt {n}/{BUDGET}: {err}")
    if same:
        print("Same error as last time: your last change did not touch the cause. Form a new hypothesis; do not retry the same thing.")
    if not a.next and n < BUDGET:
        print("Tip: add --next \"what you will try differently\" so the next attempt is a real change.")
    if n >= BUDGET:
        print("STOP: retry budget used for this step. Re-plan with a different approach, or report it as blocked "
              "with what you tried. Do not keep retrying.")
        sys.exit(3)


def cmd_prove(a):
    d = loop_dir(a.dir)
    st = need(d)
    c = _find(st["criteria"], a.id)
    ev = _norm(a.evidence)
    if len(ev) < 8:
        sys.exit("Evidence must say what you ran, opened or saw, and the result.")
    c["proved"], c["evidence"] = True, ev
    save(d, st)
    print(f"{c['id']} proved: {ev}")


def cmd_unprove(a):
    d = loop_dir(a.dir)
    st = need(d)
    c = _find(st["criteria"], a.id)
    c["proved"], c["evidence"] = False, ""
    save(d, st)
    print(f"{c['id']} back to unproved")


def cmd_note(a):
    d = loop_dir(a.dir)
    st = need(d)
    n = {"id": _next_id(st["notes"], "N"), "kind": a.kind, "text": _norm(a.text), "at": now(), "resolved": False}
    st["notes"].append(n)
    save(d, st)
    print(n["id"], a.kind, n["text"])


def cmd_resolve(a):
    d = loop_dir(a.dir)
    st = need(d)
    n = _find(st["notes"], a.id)
    n["resolved"] = True
    save(d, st)
    print(f"{n['id']} resolved")


def cmd_review(a):
    d = loop_dir(a.dir)
    st = need(d)
    notes = _norm(a.notes)
    if len(notes) < 8:
        sys.exit("Say what the verifier checked and found.")
    via = getattr(a, "via", None) or "self"
    if via == "script" and not all_checks(st):
        sys.exit("review --via script needs at least one check command (criterion --check or loop.py check-cmd). "
                 "Or use --via subagent or --via model after loop.py checker-pack.")
    st.setdefault("reviews", []).append({"verdict": a.verdict, "notes": notes, "at": now(), "via": via})
    save(d, st)
    print(f"Verifier pass recorded: {a.verdict} ({via})")
    if via == "self" and a.verdict == "pass":
        print("This is the maker grading itself, which is not enough to close the loop. "
              "Run loop.py checker-pack and record an independent pass (--via subagent, model or script).")
    if a.verdict == "fail":
        print("Fix what it found, prove the affected lines again, then run another verifier pass.")


def cmd_lesson(a):
    """Append a lesson to .loop/lessons.md, which is kept across loops (never archived by init --force)."""
    d = loop_dir(a.dir)
    os.makedirs(d, exist_ok=True)
    text = _norm(a.text)
    if not text:
        sys.exit("Write the lesson in one line.")
    path = os.path.join(d, "lessons.md")
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as fh:
        if new:
            fh.write("# Lessons for this project\n\nWritten by Closer after mistakes or surprises. Read before starting work here.\n\n")
        fh.write(f"- {now()[:10]} {text}\n")
    print(f"Lesson saved to {os.path.relpath(path)}. Consider adding it to CLAUDE.md or AGENTS.md too.")


def lessons(d):
    path = os.path.join(d, "lessons.md")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [l.strip()[2:] for l in fh if l.startswith("- ")]


def cmd_show(a):
    st = need(loop_dir(a.dir))
    print(render(st), end="")


def cmd_resume(a):
    st = need(loop_dir(a.dir))
    print(f"GOAL: {st['goal']}  (status: {st['status']})")
    proved = sum(c["proved"] for c in st["criteria"])
    print(f"DONE MEANS: {proved}/{len(st['criteria'])} proved")
    for c in st["criteria"]:
        print(f"  [{'x' if c['proved'] else ' '}] {c['id']} {c['text']}")
    done = [s for s in st["steps"] if s["state"] == "done"]
    doing = [s for s in st["steps"] if s["state"] == "doing"]
    todo = [s for s in st["steps"] if s["state"] == "todo"]
    if done:
        last = done[-1]
        print(f"LAST DONE: {last['id']} {last['text']} (evidence: {last['evidence']})")
        print("  Re-check it quickly before building on it: the last session may not have saved everything.")
    nxt = (doing or todo or [None])[0]
    if nxt:
        print(f"NEXT: {nxt['id']} {nxt['text']} ({nxt['state']})")
        for at in nxt.get("attempts", []):
            print(f"  already tried: {at['error']}" + (f" -> {at['next']}" if at.get('next') else ""))
    for s in st["steps"]:
        if s["state"] == "blocked":
            print(f"BLOCKED STEP: {s['id']} {s['text']} ({len(s.get('attempts', []))} failed attempts): needs a new approach or the person")
    for b in open_blockers(st):
        print(f"BLOCKER: {b['id']} {b['text']}")
    for l in lessons(loop_dir(a.dir))[-5:]:
        print(f"LESSON: {l}")
    g = gaps(st)
    if st.get("status") != "active":
        reason = f": {st['stop_reason']}" if st.get("stop_reason") else ""
        print(f"STATUS: {st['status']}{reason}")
        if st.get("stop_reason") == "budget":
            hp = os.path.join(loop_dir(a.dir), "handover.md")
            if os.path.exists(hp):
                print("HANDOVER: " + hp)
        print("This loop is not active. Do not run init. Read the plan (and handover, if any) before starting a new one.")
        return 0
    print("RESUME: carry on from the plan. Do not run loop.py init. Do not start over.")
    for line in budget_lines(st):
        print("BUDGET: " + line)
    over = budget_over(st)
    if over:
        maybe_budget_stop(loop_dir(a.dir), st)
        return BUDGET_EXIT
    print("REMAINING: " + ("nothing, run an independent verifier pass, then check and close done" if not g else f"{len(g)} item(s)"))


def cmd_session_start(a):
    """SessionStart hook (startup, resume, clear, compact). Whatever it prints is added to Claude's
    context, so an active loop is re-loaded word for word after compaction instead of from memory."""
    payload = {}
    try:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        payload = json.loads(raw) if raw.strip() else {}
    except (ValueError, OSError):
        payload = {}
    d = a.dir or os.environ.get("CLOSER_DIR") or os.path.join(payload.get("cwd") or os.getcwd(), ".loop")
    st = load(d)
    if not st or st["status"] != "active":
        return 0
    src = payload.get("source", "startup")
    print(f"[Closer] An unfinished task is in progress here (session {src}). Carry on from it; do not start over "
          "and do not ask what to do next. Re-check the last step marked done before building on it.")
    a.dir = d
    cmd_resume(a)
    return 0


def cmd_check(a):
    d = loop_dir(a.dir)
    st = need(d)
    if maybe_budget_stop(d, st):
        return BUDGET_EXIT
    failed = []
    if all_checks(st):
        if trusted(d):
            results = run_checks(st, check_cwd(st, a))
            failed = [r for r in results if not r[2]]
            if not failed:
                if accept_declared_checks_as_verifier(st, results):
                    save(d, st)
        else:
            print("NOT DONE:")
            print("  - check commands were not run: this .loop/ was not created on this machine")
            sys.exit(1)
    if failed:
        print("NOT DONE:")
        for label, cmd, _, tail in failed:
            print(f"  - check failed ({label}): {cmd}")
            print("    " + tail.replace("\n", "\n    "))
        sys.exit(1)
    g = gaps(st)
    if g:
        print("NOT DONE:")
        for x in g:
            print("  - " + x)
        sys.exit(1)
    tampers = check_files_tampered(st, check_cwd(st, a))
    if tampers:
        print("NOT DONE:")
        for x in tampers:
            print("  - " + x)
        print("Fix the work, never the check. If the person approved a change to a check file,")
        print("record it with: loop.py approve-check-file <path>")
        sys.exit(1)
    print(f"All {len(st['criteria'])} criteria proved, no open steps, independent verifier recorded"
          + (", checks passed" if all_checks(st) else "") + ". OK to report done.")


def cmd_close(a):
    d = loop_dir(a.dir)
    st = need(d)
    a.state = a.state or "done"
    if a.state == "done":
        if maybe_budget_stop(d, st):
            return BUDGET_EXIT
        st = need(d)
        if st.get("status") != "active":
            print("Cannot close as done: the loop is already %s" % (st.get("status"),)
                  + (": %s" % st.get("stop_reason") if st.get("stop_reason") else "") + ".")
            sys.exit(1)
        # One-step close: run locked checks, record them as the script verifier
        # if they pass, then refuse on any remaining gap or tamper. Never skips
        # tamper protection and never auto-closes from a budget cap.
        if not a.no_review:
            problems = evaluate_gate(d, st, a, apply_verifier=True)
            st = need(d)
        else:
            problems = list(gaps(st, need_review=False)) + check_files_tampered(st, check_cwd(st, a))
        if problems:
            print("Cannot close as done:")
            for x in problems:
                print("  - " + x)
            if any(("check file" in x) or ("stubbed" in x) for x in problems):
                print("Fix the work, never the check. If the person approved a change to a check file,")
                print("record it with: loop.py approve-check-file <path>")
            else:
                print("Prove the open lines, or close as blocked/stopped and say what is left. "
                      "If a verifier pass is truly impossible, use --no-review \"why\" and say so in your report.")
            sys.exit(1)
    if a.state == "blocked" and not open_blockers(st) and not a.summary:
        sys.exit("Say what you are blocked on: add a blocker note or --summary.")
    summary = _norm(a.summary or "")
    if a.state == "done" and a.no_review:
        summary = (summary + f" (no verifier pass: {_norm(a.no_review)})").strip()
    reason = (getattr(a, "reason", None) or st.get("stop_reason") or "").strip()
    if a.state == "stopped" and reason:
        st["stop_reason"] = reason
        if reason == "budget" and not summary:
            summary = "stopped: budget"
        if reason == "budget":
            over = budget_over(st) or [reason]
            apply_budget_stop(d, st, over)
            st = need(d)
            if summary:
                st["summary"] = summary
                save(d, st)
            print(f"Loop closed: stopped: budget")
            return 0
    elif a.state != "stopped":
        st["stop_reason"] = ""
    st["status"], st["summary"], st["gate_blocks"] = a.state, summary, 0
    save(d, st)
    print(f"Loop closed: {a.state}" + (f": {reason}" if a.state == "stopped" and reason else ""))


def cmd_gate(a):
    """Claude Code Stop hook: the done gate. Exit 2 (with a reason on stderr) sends Claude back to work.

    Blocks while the contract has unproved lines, open steps or no passing verifier pass, and runs every
    declared check command (tests, build) and blocks while any fails. Lets the session end when there is
    no loop here, the loop is closed, there is an open blocker for the person, or it has already blocked
    GATE_LIMIT times in a row, so it can never trap a session. Check commands only run for loops this
    machine created (see trust())."""
    payload = {}
    try:
        raw = sys.stdin.read() if not sys.stdin.isatty() else ""
        payload = json.loads(raw) if raw.strip() else {}
    except (ValueError, OSError):
        payload = {}
    if os.environ.get("CLOSER_GATE", "").lower() in ("off", "0", "false"):
        return 0
    d = a.dir or os.environ.get("CLOSER_DIR") or os.path.join(payload.get("cwd") or os.getcwd(), ".loop")
    st = load(d)
    if not st:
        return 0
    if st.get("status") != "active":
        if st.get("stop_reason") == "budget":
            print("Closer: loop already stopped: budget. See .loop/handover.md. Do not claim done.", file=sys.stderr)
        return 0

    over = budget_over(st)
    if over:
        maybe_budget_stop(d, st, announce=False)
        print("Closer: stopped: budget (" + ", ".join(over) + "). Handover is in .loop/handover.md. "
              "Do not claim done. Raise the budget and resume, or take over by hand.", file=sys.stderr)
        return 0

    def release(msg=None):
        if st.get("gate_blocks"):
            st["gate_blocks"] = 0
            save(d, st)
        if msg:
            print(msg, file=sys.stderr)
        return 0

    if open_blockers(st):
        return release()
    failed = []
    if all_checks(st):
        if trusted(d):
            results = run_checks(st, check_cwd(st, a))
            failed = [r for r in results if not r[2]]
            if not failed:
                if accept_declared_checks_as_verifier(st, results):
                    save(d, st)
        else:
            # Keep going; gaps() plus this line will block if needed.
            pass
    problems = [f"- {x}" for x in gaps(st)[:8]]
    for x in check_files_tampered(st, check_cwd(st, a)):
        problems.append("- " + x)
    if all_checks(st) and not trusted(d):
        problems.append("- check commands were not run: this .loop/ was not created on this machine "
                        "(run loop.py init or criterion here to trust it)")
    for label, cmd, _, tail in failed:
        problems.append(f"- check failed ({label}): {cmd}\n    " + tail.replace("\n", "\n    "))
    if not problems:
        return release()
    if st.get("gate_blocks", 0) >= GATE_LIMIT:
        st["gate_blocks"] = 0
        save(d, st)
        print(f"Closer: letting this stop through after {GATE_LIMIT} blocks in a row. Do not claim done: report "
              "what is not proved or failing, what you tried, and what is needed.", file=sys.stderr)
        return 0
    st["gate_blocks"] = st.get("gate_blocks", 0) + 1
    save(d, st)
    msg = [f"Closer done gate ({st['gate_blocks']}/{GATE_LIMIT}): the task is not finished."] + problems
    if last_round_for_close(st):
        msg.append(last_round_message())
    else:
        msg.append("Keep working: fix the work (never the check), prove each line (loop.py prove C<n> \"...\"), run a "
                   "verifier pass. If you truly need the person, add a blocker (loop.py note blocker \"...\") or close "
                   "the loop as blocked or stopped. Do not repeat the same reply.")
    print("\n".join(msg), file=sys.stderr)
    return 2



def apply_budget_args(st, a, creating=True):
    b = ensure_budget(st)
    mapping = (("rounds", "max_rounds", int), ("minutes", "max_minutes", int),
               ("tokens", "max_tokens", int), ("cost", "max_cost", float))
    changed = False
    for arg, key, typ in mapping:
        val = getattr(a, arg, None)
        if val is not None:
            b[key] = typ(val)
            changed = True
    if creating or not b.get("started_at"):
        b["started_at"] = parse_when(st.get("started")).isoformat()
    return changed


def cmd_budget(a):
    d = loop_dir(a.dir)
    st = need(d)
    if getattr(a, "clear", False):
        st["budget"] = {}
        ensure_budget(st)
        save(d, st)
        print("Budget cleared (no caps).")
        return 0
    apply_budget_args(st, a, creating=False)
    save(d, st)
    for line in budget_lines(st):
        print(line)
    if maybe_budget_stop(d, st):
        return BUDGET_EXIT
    return 0


def cmd_tick(a):
    d = loop_dir(a.dir)
    st = need(d)
    if st.get("status") != "active":
        print(f"Loop is {st['status']}" + (f": {st['stop_reason']}" if st.get("stop_reason") else "") + ".")
        if st.get("status") == "done" or st.get("stop_reason") == "budget":
            return 0
        return 1
    lock_checks(st, st.get("cwd"))
    b = ensure_budget(st)
    force = bool(getattr(a, "count", False)) or os.environ.get("CLOSER_TICK_ALWAYS", "").lower() in ("1", "true", "yes")
    dedup = bool(getattr(a, "dedup", False)) or os.environ.get("CLOSER_TICK_DEDUP", "").lower() in ("1", "true", "yes")
    host_owned = os.environ.get("CLOSER_TICK_HOST", "").lower() in ("1", "true", "yes")
    cwd = st.get("cwd") or check_cwd(st, a)
    fp = progress_fingerprint(st, cwd)
    if host_owned and not force:
        print(f"Round {b['rounds']}" + (f"/{b['max_rounds']}" if _lim(b.get("max_rounds")) is not None else "")
              + " (host already ticks this cycle)")
        if last_round_for_close(st):
            print(last_round_message())
        elif gate_would_pass(d, st, a):
            print(close_ready_message())
        return 0
    if dedup and not force and b.get("last_tick_fingerprint") == fp and int(b.get("rounds") or 0) > 0:
        print(f"Round {b['rounds']}" + (f"/{b['max_rounds']}" if _lim(b.get("max_rounds")) is not None else "")
              + " (already counted this cycle)")
        if last_round_for_close(st):
            print(last_round_message())
        elif gate_would_pass(d, st, a):
            print(close_ready_message())
        save(d, st)
        return 0
    b["rounds"] = int(b.get("rounds") or 0) + 1
    b["last_tick_fingerprint"] = fp
    save(d, st)
    print(f"Round {b['rounds']}" + (f"/{b['max_rounds']}" if _lim(b.get("max_rounds")) is not None else ""))
    if maybe_budget_stop(d, st):
        return BUDGET_EXIT
    if last_round_for_close(st):
        print(last_round_message())
        if gate_would_pass(d, st, a):
            print(close_ready_message())
        return 0
    if gate_would_pass(d, st, a):
        print(close_ready_message())
    return 0


def cmd_spend(a):
    d = loop_dir(a.dir)
    st = need(d)
    b = ensure_budget(st)
    if a.tokens:
        b["tokens"] = int(b.get("tokens") or 0) + int(a.tokens)
    if a.cost:
        b["cost"] = float(b.get("cost") or 0) + float(a.cost)
    save(d, st)
    print(f"Usage: tokens {int(b.get('tokens') or 0)}, cost {float(b.get('cost') or 0):.4g}")
    if maybe_budget_stop(d, st):
        return BUDGET_EXIT
    return 0


def cmd_preflight(a):
    res = preflight_result(a.repeats, a.verify, a.budget, a.tools, a.hard_stop, a.human_review)
    text = format_preflight(res)
    print(text)
    d = loop_dir(a.dir)
    # Save next to a loop when one exists (or when --dir points at a folder we can write).
    target = d if os.path.isdir(d) or load(d) is not None else None
    if target:
        os.makedirs(target, exist_ok=True)
        with open(os.path.join(target, "preflight.md"), "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        st = load(target)
        if st is not None:
            st["preflight"] = {"ok": res["ok"], "at": now(),
                               "answers": {"repeats": a.repeats, "verify": a.verify, "budget": a.budget, "tools": a.tools}}
            save(target, st)
    return 0 if res["ok"] else 1


def cmd_checker_pack(a):
    d = loop_dir(a.dir)
    st = need(d)
    path = write_checker_pack(d, st, check_cwd(st, a))
    print("Checker pack written to " + path)
    print("Hand this file (only) to a separate subagent or model. Do not include the plan, attempts or your reasoning.")
    print("When it returns, record: loop.py review pass --via subagent|model \"...\"")
    return 0


def cmd_checker(a):
    """Run an independent checker command on the pack, or print the pack if none is configured."""
    d = loop_dir(a.dir)
    st = need(d)
    path = write_checker_pack(d, st, check_cwd(st, a))
    cmd = (getattr(a, "cmd", None) or os.environ.get("CLOSER_CHECKER") or "").strip()
    if not cmd:
        print("No checker command set. Pack is at " + path)
        print("Set CLOSER_CHECKER or pass --cmd to run one. Offline fallback: run the declared check "
              "commands and record: loop.py review pass --via script \"checks passed\".")
        return cmd_checker_pack(a)
    import subprocess
    with open(path, encoding="utf-8") as fh:
        pack = fh.read()
    try:
        p = subprocess.run(cmd, shell=True, cwd=check_cwd(st, a), input=pack, capture_output=True,
                           text=True, timeout=CHECK_TIMEOUT)
    except subprocess.TimeoutExpired:
        sys.exit(f"Independent checker timed out after {CHECK_TIMEOUT}s")
    out = (p.stdout or "") + (p.stderr or "")
    tail = "\n".join(out.strip().splitlines()[-20:])
    first = (out.strip().splitlines() or [""])[0].strip().upper()
    ok = p.returncode == 0 and first.startswith("PASS")
    via = "model" if "model" in cmd.lower() or "python" in cmd.lower() else "script"
    # Prefer --via if the command looks like a model runner; otherwise script.
    if getattr(a, "via", None):
        via = a.via
    notes = _norm(tail or ("checker exit " + str(p.returncode)))
    if len(notes) < 8:
        notes = "independent checker returned " + (first or "no text")
    st.setdefault("reviews", []).append({
        "verdict": "pass" if ok else "fail", "notes": notes, "at": now(), "via": via if via in REVIEW_VIA else "model",
    })
    save(d, st)
    print(f"Independent checker: {'PASS' if ok else 'FAIL'} ({via})")
    if tail:
        print(tail)
    return 0 if ok else 1


def cmd_heartbeat(a):
    """For cron, CI, /loop and /goal: resume from the plan. Never start over."""
    d = loop_dir(a.dir)
    st = load(d)
    if st is None:
        print("STATUS: none")
        print("No progress file here. A scheduled run must not invent a new loop. "
              "Start one by hand with loop.py init, then point the schedule at this folder.")
        return 1
    status = st.get("status") or "unknown"
    reason = st.get("stop_reason") or ""
    label = f"{status}: {reason}" if reason else status
    print(f"STATUS: {label}")
    print("HEARTBEAT: resume from .loop/plan.md. Do not run loop.py init. Do not start over.")
    if status != "active":
        if reason == "budget":
            hp = os.path.join(d, "handover.md")
            if os.path.exists(hp):
                print("HANDOVER: " + hp)
                print(open(hp, encoding="utf-8").read())
        a.dir = d
        cmd_resume(a)
        return 0
    if budget_over(st):
        maybe_budget_stop(d, st)
        return BUDGET_EXIT
    if getattr(a, "tick", False):
        a.count = True
        rc = cmd_tick(a)
        if rc:
            return rc
        st = need(d)
        if st.get("status") != "active":
            return rc or 0
    a.dir = d
    return cmd_resume(a) or 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Closer progress file")
    ap.add_argument("--dir", help="folder for the progress file (default ./.loop)")
    ap.add_argument("--cwd", help="project root for check commands (default: git root, or where the loop started)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init"); p.add_argument("goal"); p.add_argument("-c", "--criterion", action="append")
    p.add_argument("-p", "--proof", action="append"); p.add_argument("--force", action="store_true")
    p.add_argument("--rounds", type=int); p.add_argument("--minutes", type=int)
    p.add_argument("--tokens", type=int); p.add_argument("--cost", type=float)
    p.add_argument("--check-cmd", action="append", dest="check_cmd",
                   help="a project check command, fixed at init")
    p.set_defaults(f=cmd_init)
    p = sub.add_parser("criterion"); p.add_argument("text"); p.add_argument("--proof")
    p.add_argument("--check", help="a command that must exit 0, run by the done gate"); p.set_defaults(f=cmd_criterion)
    p = sub.add_parser("check-cmd"); p.add_argument("command")
    p.add_argument("--lock", action="store_true", help="fix the check list after adding this command")
    p.set_defaults(f=cmd_check_cmd)
    p = sub.add_parser("lock-checks"); p.set_defaults(f=cmd_lock_checks)
    p = sub.add_parser("approve-check-file"); p.add_argument("path"); p.set_defaults(f=cmd_approve_check_file)
    p = sub.add_parser("cwd"); p.add_argument("path", nargs="?"); p.set_defaults(f=cmd_cwd)
    p = sub.add_parser("step"); p.add_argument("text"); p.set_defaults(f=cmd_step)
    p = sub.add_parser("start"); p.add_argument("id"); p.set_defaults(f=cmd_start)
    p = sub.add_parser("done"); p.add_argument("id"); p.add_argument("--evidence"); p.set_defaults(f=cmd_done)
    p = sub.add_parser("set"); p.add_argument("id"); p.add_argument("state", choices=STEP_STATES)
    p.add_argument("--why"); p.set_defaults(f=cmd_set)
    p = sub.add_parser("fail"); p.add_argument("id"); p.add_argument("error"); p.add_argument("--next"); p.set_defaults(f=cmd_fail)
    p = sub.add_parser("prove"); p.add_argument("id"); p.add_argument("evidence"); p.set_defaults(f=cmd_prove)
    p = sub.add_parser("unprove"); p.add_argument("id"); p.set_defaults(f=cmd_unprove)
    p = sub.add_parser("note"); p.add_argument("kind", choices=NOTE_KINDS); p.add_argument("text"); p.set_defaults(f=cmd_note)
    p = sub.add_parser("resolve"); p.add_argument("id"); p.set_defaults(f=cmd_resolve)
    for name, f in (("show", cmd_show), ("resume", cmd_resume), ("check", cmd_check), ("gate", cmd_gate),
                    ("run-checks", cmd_run_checks), ("session-start", cmd_session_start)):
        sub.add_parser(name).set_defaults(f=f)
    p = sub.add_parser("close"); p.add_argument("state", nargs="?", choices=("done", "blocked", "stopped"), default="done")
    p.add_argument("--summary"); p.add_argument("--no-review", metavar="WHY")
    p.add_argument("--reason", help="for stopped: budget, or a short reason")
    p.set_defaults(f=cmd_close)
    p = sub.add_parser("review"); p.add_argument("verdict", choices=("pass", "fail")); p.add_argument("notes")
    p.add_argument("--via", choices=REVIEW_VIA, default="self",
                   help="who graded the work. self is recorded but is not enough to close")
    p.set_defaults(f=cmd_review)
    p = sub.add_parser("lesson"); p.add_argument("text"); p.set_defaults(f=cmd_lesson)
    p = sub.add_parser("preflight")
    p.add_argument("--repeats", help="yes/weekly if the task recurs, no/once if it does not")
    p.add_argument("--verify", help="yes, or the check command (npm test, pytest, a build)")
    p.add_argument("--budget", help="yes if the token budget can absorb the waste and a hard stop is set")
    p.add_argument("--tools", help="yes if the agent can run the code and see what breaks")
    p.add_argument("--hard-stop", dest="hard_stop", help="yes if rounds, minutes, tokens or cost are capped")
    p.add_argument("--human-review", dest="human_review", help="yes if a human reviews before merge or deploy")
    p.set_defaults(f=cmd_preflight)
    p = sub.add_parser("budget")
    p.add_argument("--rounds", type=int, help="maximum work rounds (loop.py tick)")
    p.add_argument("--minutes", type=int, help="maximum wall-clock minutes since the budget started")
    p.add_argument("--tokens", type=int, help="maximum tokens (loop.py spend --tokens)")
    p.add_argument("--cost", type=float, help="maximum cost (loop.py spend --cost)")
    p.add_argument("--clear", action="store_true", help="remove all caps")
    p.set_defaults(f=cmd_budget)
    p = sub.add_parser("tick")
    p.add_argument("--dedup", action="store_true",
                   help="do not increment if there has been no progress since the last tick")
    p.add_argument("--count", action="store_true",
                   help="always increment, even if --dedup, CLOSER_TICK_DEDUP or CLOSER_TICK_HOST is set")
    p.set_defaults(f=cmd_tick)
    p = sub.add_parser("spend")
    p.add_argument("--tokens", type=int, default=0)
    p.add_argument("--cost", type=float, default=0)
    p.set_defaults(f=cmd_spend)
    p = sub.add_parser("checker-pack"); p.set_defaults(f=cmd_checker_pack)
    p = sub.add_parser("checker")
    p.add_argument("--cmd", help="command that reads the pack on stdin and prints PASS or FAIL first")
    p.add_argument("--via", choices=INDEPENDENT_VIA)
    p.set_defaults(f=cmd_checker)
    p = sub.add_parser("heartbeat")
    p.add_argument("--tick", action="store_true", help="count this wake as one work round")
    p.set_defaults(f=cmd_heartbeat)
    # optional budget caps on init
    # (added below on the init parser if we can find it)
    a = ap.parse_args(argv)
    rc = a.f(a)
    return rc or 0


if __name__ == "__main__":
    sys.exit(main())
