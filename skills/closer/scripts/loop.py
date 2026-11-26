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
    loop.py close done|blocked|stopped --summary "..."   # done needs a passing review
    loop.py run-checks                   # run every declared check command now
    loop.py gate                         # Claude Code Stop hook (same as scripts/done_gate.py)
    loop.py session-start                # Claude Code SessionStart hook: re-load the loop after compaction

Exit codes: 0 ok, 1 check failed or bad input, 3 retry budget used (stop and change course).
"""
import argparse
import datetime as _dt
import json
import os
import sys

BUDGET = 3          # failed attempts per step before you must stop and change course or escalate
GATE_LIMIT = int(os.environ.get("CLOSER_GATE_MAX", "3"))  # Stop hook blocks in a row before it lets go
CHECK_TIMEOUT = int(os.environ.get("CLOSER_CHECK_TIMEOUT", "600"))  # seconds per check command
TRUST = os.environ.get("CLOSER_TRUST_FILE") or os.path.join(os.path.expanduser("~"), ".config", "closer", "trusted")
STEP_STATES = ("todo", "doing", "done", "blocked", "dropped")
NOTE_KINDS = ("assumption", "decision", "blocker", "later")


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
    out = [f"# Goal: {st['goal']}", "",
           f"Status: **{st['status']}**  |  started {st['started']}  |  updated {st['updated']}", "",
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
        out += ["", "## Verifier passes", ""] + [f"- {r['verdict']}: {r['notes']} ({r['at']})" for r in st["reviews"]]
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
    if need_review and not g and (not revs or revs[-1]["verdict"] != "pass"):
        g.append("no passing verifier pass: check the work against the contract with fresh eyes, then loop.py review pass \"...\"")
    return g


def open_blockers(st):
    return [n for n in st["notes"] if n["kind"] == "blocker" and not n.get("resolved")]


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
          "criteria": [], "steps": [], "notes": [], "reviews": [], "checks": [], "gate_blocks": 0, "summary": "",
          "cwd": resolve_project(explicit=getattr(a, "cwd", None))}
    proofs = a.proof or []
    for i, c in enumerate(a.criterion or []):
        st["criteria"].append({"id": f"C{i + 1}", "text": _norm(c), "proof": _norm(proofs[i]) if i < len(proofs) else "",
                               "proved": False, "evidence": "", "check": ""})
    save(d, st)
    trust(d)
    print(f"Loop started: {st['goal']}")
    for c in st["criteria"]:
        print(f"  {c['id']} {c['text']}")
    if not st["criteria"]:
        print("Next: add 'done means' criteria with: loop.py criterion \"...\" --proof \"how you will prove it\"")


def cmd_criterion(a):
    d = loop_dir(a.dir)
    st = need(d)
    c = {"id": _next_id(st["criteria"], "C"), "text": _norm(a.text), "proof": _norm(a.proof or ""),
         "proved": False, "evidence": "", "check": (a.check or "").strip()}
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
    st.setdefault("checks", []).append(cmd)
    save(d, st)
    trust(d)
    print(f"Check added: {cmd}")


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
    st.setdefault("reviews", []).append({"verdict": a.verdict, "notes": notes, "at": now()})
    save(d, st)
    print(f"Verifier pass recorded: {a.verdict}")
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
    print("REMAINING: " + ("nothing, run a verifier pass, then check and close done" if not g else f"{len(g)} item(s)"))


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
    st = need(loop_dir(a.dir))
    g = gaps(st)
    if g:
        print("NOT DONE:")
        for x in g:
            print("  - " + x)
        sys.exit(1)
    print(f"All {len(st['criteria'])} criteria proved, no open steps, verifier pass recorded. OK to report done.")


def cmd_close(a):
    d = loop_dir(a.dir)
    st = need(d)
    if a.state == "done":
        g = gaps(st, need_review=not a.no_review)
        if g:
            print("Cannot close as done:")
            for x in g:
                print("  - " + x)
            print("Prove the open lines, or close as blocked/stopped and say what is left. "
                  "If a verifier pass is truly impossible, use --no-review \"why\" and say so in your report.")
            sys.exit(1)
    if a.state == "blocked" and not open_blockers(st) and not a.summary:
        sys.exit("Say what you are blocked on: add a blocker note or --summary.")
    summary = _norm(a.summary or "")
    if a.state == "done" and a.no_review:
        summary = (summary + f" (no verifier pass: {_norm(a.no_review)})").strip()
    st["status"], st["summary"], st["gate_blocks"] = a.state, summary, 0
    save(d, st)
    print(f"Loop closed: {a.state}")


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
    if not st or st["status"] != "active":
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
    problems = [f"- {x}" for x in gaps(st)[:8]]
    failed = []
    if not problems and all_checks(st):
        if trusted(d):
            failed = [r for r in run_checks(st, check_cwd(st, a)) if not r[2]]
        else:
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
    msg.append("Keep working: fix the work (never the check), prove each line (loop.py prove C<n> \"...\"), run a "
               "verifier pass. If you truly need the person, add a blocker (loop.py note blocker \"...\") or close "
               "the loop as blocked or stopped. Do not repeat the same reply.")
    print("\n".join(msg), file=sys.stderr)
    return 2


def main(argv=None):
    ap = argparse.ArgumentParser(description="Closer progress file")
    ap.add_argument("--dir", help="folder for the progress file (default ./.loop)")
    ap.add_argument("--cwd", help="project root for check commands (default: git root, or where the loop started)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init"); p.add_argument("goal"); p.add_argument("-c", "--criterion", action="append")
    p.add_argument("-p", "--proof", action="append"); p.add_argument("--force", action="store_true"); p.set_defaults(f=cmd_init)
    p = sub.add_parser("criterion"); p.add_argument("text"); p.add_argument("--proof")
    p.add_argument("--check", help="a command that must exit 0, run by the done gate"); p.set_defaults(f=cmd_criterion)
    p = sub.add_parser("check-cmd"); p.add_argument("command"); p.set_defaults(f=cmd_check_cmd)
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
    p = sub.add_parser("close"); p.add_argument("state", choices=("done", "blocked", "stopped"))
    p.add_argument("--summary"); p.add_argument("--no-review", metavar="WHY"); p.set_defaults(f=cmd_close)
    p = sub.add_parser("review"); p.add_argument("verdict", choices=("pass", "fail")); p.add_argument("notes"); p.set_defaults(f=cmd_review)
    p = sub.add_parser("lesson"); p.add_argument("text"); p.set_defaults(f=cmd_lesson)
    a = ap.parse_args(argv)
    rc = a.f(a)
    return rc or 0


if __name__ == "__main__":
    sys.exit(main())
