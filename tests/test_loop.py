"""Unit tests for skills/closer/scripts/loop.py (standard library only)."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "closer", "scripts", "loop.py")
GATE = os.path.join(ROOT, "skills", "closer", "scripts", "done_gate.py")


class LoopScript(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="loop-test-")
        self.dir = os.path.join(self.tmp, ".loop")
        self.trust = os.path.join(self.tmp, "trusted")
        self.base_env = {k: v for k, v in os.environ.items() if not k.startswith("CLOSER_")}
        self.base_env["CLOSER_TRUST_FILE"] = self.trust

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_loop(self, *args, stdin=None, script=SCRIPT, **extra):
        env = dict(self.base_env, CLOSER_DIR=self.dir, **extra)
        return subprocess.run([sys.executable, script, *args], cwd=self.tmp, env=env, input=stdin,
                              capture_output=True, text=True)

    def state(self):
        with open(os.path.join(self.dir, "loop.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def plan(self):
        with open(os.path.join(self.dir, "plan.md"), encoding="utf-8") as fh:
            return fh.read()

    def finished_loop(self):
        self.run_loop("init", "Ship it", "-c", "Page loads", "-p", "open it")
        self.run_loop("step", "Build page")
        self.run_loop("done", "S1", "--evidence", "built, opened, renders")
        self.run_loop("prove", "C1", "opened localhost:3000, page renders")

    # ---- init and contract
    def test_init_writes_json_and_markdown(self):
        r = self.run_loop("init", "Add a price filter", "-c", "Filter works", "-p", "screenshot", "-c", "Phone width")
        self.assertEqual(r.returncode, 0, r.stderr)
        st = self.state()
        self.assertEqual(st["goal"], "Add a price filter")
        self.assertEqual([c["id"] for c in st["criteria"]], ["C1", "C2"])
        self.assertEqual(st["criteria"][0]["proof"], "screenshot")
        self.assertEqual(st["criteria"][1]["proof"], "")
        md = self.plan()
        self.assertIn("# Goal: Add a price filter", md)
        self.assertIn("- [ ] C1 Filter works  (proof: screenshot)", md)
        self.assertIn("proof: not set", md)

    def test_init_refuses_to_overwrite_active_loop(self):
        self.run_loop("init", "First")
        r = self.run_loop("init", "Second")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("already exists", r.stderr)
        self.assertEqual(self.state()["goal"], "First")

    def test_init_force_archives_old_loop(self):
        self.run_loop("init", "First")
        r = self.run_loop("init", "Second", "--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.state()["goal"], "Second")
        self.assertTrue(os.path.exists(os.path.join(self.dir, "loop-1.json")))

    def test_commands_need_a_loop(self):
        r = self.run_loop("check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("No progress file", r.stderr)

    def test_criterion_added_later(self):
        self.run_loop("init", "Goal")
        r = self.run_loop("criterion", "Works on phone", "--proof", "375px screenshot")
        self.assertIn("C1", r.stdout)
        self.assertEqual(self.state()["criteria"][0]["proof"], "375px screenshot")

    # ---- steps and evidence
    def test_done_requires_evidence(self):
        self.run_loop("init", "Goal")
        self.run_loop("step", "Do thing")
        r = self.run_loop("done", "S1")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("evidence", r.stderr)
        self.assertEqual(self.state()["steps"][0]["state"], "todo")
        r = self.run_loop("done", "s1", "--evidence", "ran pytest: 12 passed")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.state()["steps"][0]["state"], "done")

    def test_set_cannot_mark_done(self):
        self.run_loop("init", "Goal")
        self.run_loop("step", "Do thing")
        r = self.run_loop("set", "S1", "done")
        self.assertNotEqual(r.returncode, 0)
        r = self.run_loop("set", "S1", "dropped", "--why", "person cancelled it")
        self.assertEqual(self.state()["steps"][0]["state"], "dropped")

    def test_prove_needs_real_evidence(self):
        self.run_loop("init", "Goal", "-c", "Thing works")
        r = self.run_loop("prove", "C1", "ok")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(self.state()["criteria"][0]["proved"])
        self.run_loop("prove", "C1", "curl /health returned 200 OK")
        self.assertTrue(self.state()["criteria"][0]["proved"])
        self.assertIn("evidence: curl /health returned 200 OK", self.plan())
        self.run_loop("unprove", "C1")
        self.assertFalse(self.state()["criteria"][0]["proved"])

    def test_unknown_id(self):
        self.run_loop("init", "Goal")
        r = self.run_loop("start", "S9")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("No item called S9", r.stderr)

    # ---- retry budget
    def test_fail_counts_warns_on_repeat_and_stops_at_three(self):
        self.run_loop("init", "Goal")
        self.run_loop("step", "Install library")
        r1 = self.run_loop("fail", "S1", "ERESOLVE peer conflict")
        self.assertEqual(r1.returncode, 0)
        self.assertIn("1/3", r1.stdout)
        self.assertIn("--next", r1.stdout)
        r2 = self.run_loop("fail", "S1", "eresolve  peer conflict", "--next", "try older major")
        self.assertIn("Same error", r2.stdout)
        r3 = self.run_loop("fail", "S1", "different error")
        self.assertEqual(r3.returncode, 3)
        self.assertIn("STOP", r3.stdout)
        st = self.state()
        self.assertEqual(st["steps"][0]["state"], "blocked")
        self.assertEqual(len(st["steps"][0]["attempts"]), 3)
        self.assertIn("failed attempts: 3/3", self.plan())

    # ---- check, review and close
    def test_check_lists_gaps(self):
        self.run_loop("init", "Goal", "-c", "A works", "-c", "B works")
        self.run_loop("step", "Build")
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("C1 not proved", r.stdout)
        self.assertIn("S1 still todo", r.stdout)
        self.assertNotIn("verifier", r.stdout)  # only listed once everything else is finished

    def test_check_with_no_criteria_fails(self):
        self.run_loop("init", "Goal")
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no 'done means' criteria", r.stdout)

    def test_done_needs_a_passing_verifier_pass(self):
        self.finished_loop()
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("verifier pass", r.stdout)
        r = self.run_loop("close", "done")
        self.assertEqual(r.returncode, 1)
        self.run_loop("review", "fail", "subagent found the page 404s on reload", "--via", "subagent")
        self.assertEqual(self.run_loop("check").returncode, 1)
        self.run_loop("review", "pass", "subagent reloaded and clicked through, page holds", "--via", "subagent")
        self.assertEqual(self.run_loop("check").returncode, 0)
        r = self.run_loop("close", "done", "--summary", "shipped")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.state()["status"], "done")
        self.assertIn("## Verifier passes", self.plan())

    def test_close_done_without_review_needs_a_reason(self):
        self.finished_loop()
        r = self.run_loop("close", "done", "--no-review", "chat only, no second agent")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("no verifier pass: chat only", self.state()["summary"])

    def test_close_done_refused_with_open_lines(self):
        self.run_loop("init", "Goal", "-c", "A works")
        r = self.run_loop("close", "done", "--no-review", "x")
        self.assertEqual(r.returncode, 1)
        self.assertIn("C1 not proved", r.stdout)

    def test_close_blocked_needs_a_reason(self):
        self.run_loop("init", "Goal", "-c", "A works")
        self.assertNotEqual(self.run_loop("close", "blocked").returncode, 0)
        self.run_loop("note", "blocker", "Need the API key")
        self.assertEqual(self.run_loop("close", "blocked").returncode, 0)
        self.assertEqual(self.state()["status"], "blocked")

    # ---- notes, lessons, resume
    def test_notes_render_in_sections_and_resolve(self):
        self.run_loop("init", "Goal")
        self.run_loop("note", "assumption", "GBP prices")
        self.run_loop("note", "later", "lint warnings")
        self.run_loop("note", "blocker", "Need key")
        md = self.plan()
        for heading in ("## Assumptions", "## Later (out of scope)", "## Blockers (needs the person)"):
            self.assertIn(heading, md)
        self.run_loop("resolve", "N3")
        self.assertNotIn("## Blockers", self.plan())

    def test_lessons_append_and_survive_force_init(self):
        self.run_loop("init", "First")
        self.run_loop("lesson", "Tests need the dev server running")
        self.run_loop("init", "Second", "--force")
        self.run_loop("lesson", "Use npm ci, not npm install")
        with open(os.path.join(self.dir, "lessons.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(text.count("\n- "), 2)
        r = self.run_loop("resume")
        self.assertIn("LESSON: ", r.stdout)
        self.assertIn("npm ci", r.stdout)

    def test_resume_points_at_next_step_and_past_attempts(self):
        self.run_loop("init", "Contact form", "-c", "Form sends")
        for t in ("Markup", "Route", "Email"):
            self.run_loop("step", t)
        self.run_loop("done", "S1", "--evidence", "renders")
        self.run_loop("start", "S2")
        self.run_loop("fail", "S2", "500 from /api/contact", "--next", "check env var")
        self.run_loop("note", "blocker", "SMTP password")
        r = self.run_loop("resume")
        self.assertIn("GOAL: Contact form", r.stdout)
        self.assertIn("LAST DONE: S1", r.stdout)
        self.assertIn("Re-check", r.stdout)
        self.assertIn("NEXT: S2 Route (doing)", r.stdout)
        self.assertIn("already tried: 500 from /api/contact -> check env var", r.stdout)
        self.assertIn("BLOCKER: N1 SMTP password", r.stdout)

    def test_resume_shows_blocked_steps(self):
        self.run_loop("init", "Goal")
        self.run_loop("step", "Hard step")
        for e in ("a", "b", "c"):
            self.run_loop("fail", "S1", e)
        self.assertIn("BLOCKED STEP: S1", self.run_loop("resume").stdout)

    def test_pipes_are_kept_readable(self):
        self.run_loop("init", "Goal  with   spaces", "-c", "line\nbreak")
        st = self.state()
        self.assertEqual(st["goal"], "Goal with spaces")
        self.assertEqual(st["criteria"][0]["text"], "line break")

    # ---- Stop hook gate
    def test_gate_is_inert_without_a_loop(self):
        r = self.run_loop("gate", stdin="{}")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr, "")

    def test_gate_blocks_up_to_the_cap_then_lets_through(self):
        self.run_loop("init", "Goal", "-c", "A works")
        r1 = self.run_loop("gate", stdin=json.dumps({"stop_hook_active": False}))
        self.assertEqual(r1.returncode, 2)
        self.assertIn("C1 not proved", r1.stderr)
        self.assertIn("(1/3)", r1.stderr)
        for _ in range(2):
            self.assertEqual(self.run_loop("gate", stdin=json.dumps({"stop_hook_active": True})).returncode, 2)
        r4 = self.run_loop("gate", stdin="{}")
        self.assertEqual(r4.returncode, 0)
        self.assertIn("letting this stop through", r4.stderr)
        self.assertIn("Do not claim done", r4.stderr)
        self.assertEqual(self.state()["gate_blocks"], 0)

    def test_gate_cap_is_configurable_and_can_be_switched_off(self):
        self.run_loop("init", "Goal", "-c", "A works")
        self.assertEqual(self.run_loop("gate", stdin="{}", CLOSER_GATE_MAX="1").returncode, 2)
        self.assertEqual(self.run_loop("gate", stdin="{}", CLOSER_GATE_MAX="1").returncode, 0)
        self.assertEqual(self.run_loop("gate", stdin="{}", CLOSER_GATE="off").returncode, 0)

    # ---- declared check commands and the done gate script
    def ready_with_check(self, cmd):
        self.run_loop("init", "Goal")
        self.run_loop("criterion", "Tests pass", "--proof", "suite green", "--check", cmd)
        self.run_loop("prove", "C1", "ran the suite, it printed ok")
        self.run_loop("review", "pass", "fresh eyes re-ran and read the output", "--via", "subagent")

    def test_done_gate_runs_checks_and_blocks_on_failure(self):
        flag = os.path.join(self.tmp, "green")
        cmd = f'{sys.executable} -c "import os,sys; print(\'3 passed, 1 failed\'); sys.exit(0 if os.path.exists({flag!r}) else 1)"'
        self.ready_with_check(cmd)
        r = self.run_loop(stdin="{}", script=GATE)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("check failed (C1)", r.stderr)
        self.assertIn("3 passed, 1 failed", r.stderr)
        open(flag, "w").close()
        r = self.run_loop(stdin="{}", script=GATE)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.state()["gate_blocks"], 0)

    def test_project_checks_run_too(self):
        self.ready_with_check(f'{sys.executable} -c "pass"')
        self.run_loop("check-cmd", f'{sys.executable} -c "import sys; print(\'build broke\'); sys.exit(2)"')
        self.assertIn("Project checks the done gate runs", self.plan())
        r = self.run_loop(stdin="{}", script=GATE)
        self.assertEqual(r.returncode, 2)
        self.assertIn("check failed (project)", r.stderr)
        self.assertIn("build broke", r.stderr)
        r = self.run_loop("run-checks")
        self.assertEqual(r.returncode, 1)
        self.assertIn("PASS  C1", r.stdout)
        self.assertIn("FAIL  project", r.stdout)

    def test_checks_never_run_for_untrusted_loop(self):
        marker = os.path.join(self.tmp, "ran")
        self.ready_with_check(f'{sys.executable} -c "open({marker!r},\'w\')"')
        os.remove(self.trust)  # as if the .loop/ folder arrived inside a cloned repo
        r = self.run_loop(stdin="{}", script=GATE)
        self.assertEqual(r.returncode, 2)
        self.assertIn("not created on this machine", r.stderr)
        self.assertFalse(os.path.exists(marker))

    def test_check_timeout_counts_as_failure(self):
        self.ready_with_check(f'{sys.executable} -c "import time; time.sleep(5)"')
        r = self.run_loop(stdin="{}", script=GATE, CLOSER_CHECK_TIMEOUT="1")
        self.assertEqual(r.returncode, 2)
        self.assertIn("timed out", r.stderr)

    def test_gate_allows_stop_when_blocked_on_person_or_closed(self):
        self.run_loop("init", "Goal", "-c", "A works")
        self.run_loop("note", "blocker", "Need approval to deploy")
        self.assertEqual(self.run_loop("gate", stdin="{}").returncode, 0)
        self.run_loop("resolve", "N1")
        self.assertEqual(self.run_loop("gate", stdin="{}").returncode, 2)
        self.run_loop("close", "stopped", "--summary", "person paused it")
        self.assertEqual(self.run_loop("gate", stdin="{}").returncode, 0)

    def test_gate_allows_stop_when_contract_is_met(self):
        self.finished_loop()
        self.run_loop("review", "pass", "fresh subagent checked the page renders", "--via", "subagent")
        self.assertEqual(self.run_loop("gate", stdin="{}").returncode, 0)

    def test_checks_run_in_project_root_not_loop_parent(self):
        """Checks run in the project root (--cwd / git root / start dir), not the parent of the loop folder."""
        proj = os.path.join(self.tmp, "proj")
        other = os.path.join(self.tmp, "other")
        os.makedirs(proj)
        os.makedirs(other)
        open(os.path.join(proj, "sentinel.txt"), "w").write("here")
        loopdir = os.path.join(other, ".loop")
        env = dict(self.base_env, CLOSER_DIR=loopdir)
        env.pop("CLOSER_CWD", None)
        r = subprocess.run([sys.executable, SCRIPT, "--cwd", proj, "init", "Goal"],
                           cwd=other, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        st = json.load(open(os.path.join(loopdir, "loop.json")))
        self.assertEqual(os.path.realpath(st["cwd"]), os.path.realpath(proj))
        self.assertIn("Check commands run in:", open(os.path.join(loopdir, "plan.md")).read())
        outp = os.path.join(self.tmp, "cwd-seen.txt")
        checker = os.path.join(proj, "check_cwd.py")
        with open(checker, "w", encoding="utf-8") as fh:
            fh.write("import os, sys\n"
                     "open(sys.argv[1], 'w').write(os.getcwd())\n"
                     "sys.exit(0 if os.path.exists('sentinel.txt') else 1)\n")
        cmd = f"{sys.executable} {checker} {outp}"
        r = subprocess.run([sys.executable, SCRIPT, "criterion", "Tests pass", "--proof", "suite green",
                            "--check", cmd], cwd=other, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run([sys.executable, SCRIPT, "prove", "C1", "ran the suite, it printed ok"],
                           cwd=other, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run([sys.executable, SCRIPT, "review", "pass", "fresh eyes re-ran and read the output", "--via", "subagent"],
                           cwd=other, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        r = subprocess.run([sys.executable, SCRIPT, "run-checks"], cwd=other, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(os.path.realpath(open(outp).read()), os.path.realpath(proj))
        # default: git root of the directory where the loop was started, even if .loop lives elsewhere
        repo = os.path.join(self.tmp, "repo")
        os.makedirs(repo)
        subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
        loopdir2 = os.path.join(self.tmp, "loops2", ".loop")
        env2 = dict(self.base_env, CLOSER_DIR=loopdir2)
        env2.pop("CLOSER_CWD", None)
        r = subprocess.run([sys.executable, SCRIPT, "init", "Goal2"], cwd=repo, env=env2,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        st2 = json.load(open(os.path.join(loopdir2, "loop.json")))
        self.assertEqual(os.path.realpath(st2["cwd"]), os.path.realpath(repo))
        # loop.py cwd can retarget the project root
        r = subprocess.run([sys.executable, SCRIPT, "cwd", proj], cwd=other, env=env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(os.path.realpath(proj), r.stdout)

    def test_gate_uses_cwd_from_hook_input(self):
        proj = os.path.join(self.tmp, "proj")
        os.makedirs(proj)
        subprocess.run([sys.executable, SCRIPT, "init", "Goal", "-c", "A"], cwd=proj, capture_output=True,
                       env=self.base_env)
        env = self.base_env
        r = subprocess.run([sys.executable, SCRIPT, "gate"], cwd=self.tmp, env=env, capture_output=True, text=True,
                           input=json.dumps({"cwd": proj}))
        self.assertEqual(r.returncode, 2)

    def test_session_start_reloads_active_loop_only(self):
        r = self.run_loop("session-start", stdin="{}")
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.run_loop("init", "Contact form", "-c", "Form sends")
        self.run_loop("step", "Build route")
        r = self.run_loop("session-start", stdin=json.dumps({"source": "compact", "cwd": self.tmp}))
        self.assertEqual(r.returncode, 0)
        self.assertIn("[Closer] An unfinished task", r.stdout)
        self.assertIn("session compact", r.stdout)
        self.assertIn("GOAL: Contact form", r.stdout)
        self.assertIn("NEXT: S1 Build route", r.stdout)
        self.run_loop("close", "stopped", "--summary", "paused")
        self.assertEqual(self.run_loop("session-start", stdin="{}").stdout, "")

    def test_gate_survives_bad_input(self):
        self.run_loop("init", "Goal", "-c", "A")
        self.assertEqual(self.run_loop("gate", stdin="not json").returncode, 2)


if __name__ == "__main__":
    unittest.main()
