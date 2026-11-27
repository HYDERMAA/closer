"""Tests for Closer 1.2: preflight, budgets, independent checker, heartbeat."""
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


class V12(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="loop-v12-")
        self.dir = os.path.join(self.tmp, ".loop")
        self.trust = os.path.join(self.tmp, "trusted")
        self.base_env = {k: v for k, v in os.environ.items() if not k.startswith("CLOSER_")}
        self.base_env["CLOSER_TRUST_FILE"] = self.trust

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_loop(self, *args, script=SCRIPT, **extra):
        env = dict(self.base_env, CLOSER_DIR=self.dir, **extra)
        return subprocess.run([sys.executable, script, *args], cwd=self.tmp, env=env,
                              capture_output=True, text=True)

    def state(self):
        with open(os.path.join(self.dir, "loop.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def finished(self, via=None):
        self.run_loop("init", "Ship it", "-c", "Page loads", "-p", "open it")
        self.run_loop("step", "Build page")
        self.run_loop("done", "S1", "--evidence", "built, opened, renders")
        self.run_loop("prove", "C1", "opened localhost:3000, page renders")
        if via:
            self.run_loop("review", "pass", "independent check: page renders", "--via", via)

    # ---- preflight
    def test_preflight_pass(self):
        r = self.run_loop("preflight", "--repeats", "weekly", "--verify", "npm test",
                          "--budget", "yes", "--tools", "yes", "--hard-stop", "yes",
                          "--human-review", "yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PASS", r.stdout)
        self.assertIn("Should this be a loop?", r.stdout)

    def test_preflight_fails_one_off_and_no_gate(self):
        r = self.run_loop("preflight", "--repeats", "once", "--verify", "no",
                          "--budget", "yes", "--tools", "yes")
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL", r.stdout)
        self.assertIn("Do not schedule this as a loop", r.stdout)
        self.assertIn("one-off", r.stdout.lower())

    def test_preflight_incomplete_without_answers(self):
        r = self.run_loop("preflight")
        self.assertEqual(r.returncode, 1)
        self.assertIn("INCOMPLETE", r.stdout)

    def test_preflight_saves_beside_a_loop(self):
        self.run_loop("init", "Nightly lint")
        r = self.run_loop("preflight", "--repeats", "daily", "--verify", "yes",
                          "--budget", "yes", "--tools", "yes")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "preflight.md")))
        self.assertTrue(self.state()["preflight"]["ok"])

    # ---- independent checker
    def test_self_review_is_not_enough_to_close(self):
        self.finished()
        r = self.run_loop("review", "pass", "I looked at it and it looks good")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("maker grading itself", r.stdout)
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("maker cannot grade itself", r.stderr + r.stdout)
        r = self.run_loop("close", "done")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.state()["status"], "active")

    def test_via_script_needs_a_check_command(self):
        self.finished()
        r = self.run_loop("review", "pass", "tests passed on my machine", "--via", "script")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("check command", r.stderr)

    def test_via_script_after_check_cmd_closes(self):
        self.finished()
        self.run_loop("check-cmd", "true")
        r = self.run_loop("review", "pass", "declared checks all exited 0", "--via", "script")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.run_loop("close", "done", "--summary", "shipped")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.state()["status"], "done")

    def test_via_subagent_closes_without_checks(self):
        self.finished(via="subagent")
        r = self.run_loop("close", "done", "--summary", "ok")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.state()["reviews"][-1]["via"], "subagent")

    def test_gate_blocks_self_graded_review(self):
        self.finished()
        self.run_loop("review", "pass", "looks fine to me, I wrote it")
        r = self.run_loop("gate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("maker cannot grade itself", r.stderr)

    def test_checker_pack_hides_maker_reasoning(self):
        self.run_loop("init", "Fix the typo")
        self.run_loop("step", "Read the file")
        self.run_loop("fail", "S1", "NameError: oops", "--next", "import the module first")
        self.run_loop("criterion", "Typo gone", "--proof", "file read")
        self.run_loop("prove", "C1", "opened typo.txt, word is now correctly spelled")
        r = self.run_loop("checker-pack")
        self.assertEqual(r.returncode, 0, r.stderr)
        pack = open(os.path.join(self.dir, "checker-pack.md"), encoding="utf-8").read()
        self.assertIn("Fix the typo", pack)
        self.assertIn("Typo gone", pack)
        self.assertIn("opened typo.txt", pack)
        self.assertNotIn("NameError", pack)
        self.assertNotIn("import the module first", pack)
        self.assertNotIn("Read the file", pack)
        self.assertIn("You are an independent checker", pack)

    def test_checker_pack_redacts_secret_like_strings(self):
        # evidence with a fake key shape must not reach the checker
        self.run_loop("init", "Hide the key", "-c", "Key gone", "-p", "file")
        self.run_loop("step", "Edit")
        self.run_loop("done", "S1", "--evidence", "removed token")
        fake = "sk" + "_live_" + "abcd" + "efghijklmnopqrstuv"
        self.run_loop("prove", "C1", "file no longer contains " + fake)
        self.run_loop("checker-pack")
        pack = open(os.path.join(self.dir, "checker-pack.md"), encoding="utf-8").read()
        self.assertNotIn(fake, pack)
        self.assertIn("sk_REDACTED", pack)

    def test_checker_command_pass_and_fail(self):
        self.finished()
        sh = os.path.join(self.tmp, "chk.sh")
        open(sh, "w").write("#!/bin/sh\necho PASS\necho all lines hold\n")
        os.chmod(sh, 0o755)
        r = self.run_loop("checker", "--cmd", sh, "--via", "model")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["reviews"][-1]["via"], "model")
        self.assertEqual(self.state()["reviews"][-1]["verdict"], "pass")
        open(sh, "w").write("#!/bin/sh\necho FAIL\necho C1 still broken\nexit 1\n")
        r = self.run_loop("checker", "--cmd", sh, "--via", "model")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.state()["reviews"][-1]["verdict"], "fail")

    # ---- budget / hard stop
    def test_tick_stops_at_round_cap(self):
        self.run_loop("init", "Long job", "--rounds", "2")
        r = self.run_loop("tick")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Round 1/2", r.stdout)
        r = self.run_loop("tick")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("stopped: budget", r.stdout)
        st = self.state()
        self.assertEqual(st["status"], "stopped")
        self.assertEqual(st["stop_reason"], "budget")
        self.assertIn("stopped: budget", self.plan_status())
        handover = open(os.path.join(self.dir, "handover.md"), encoding="utf-8").read()
        self.assertIn("stopped: budget", handover.lower())
        self.assertIn("Do not run `loop.py init`", handover)
        self.assertIn("rounds 2/2", handover)

    def plan_status(self):
        return open(os.path.join(self.dir, "plan.md"), encoding="utf-8").read()

    def test_spend_hits_token_and_cost_caps(self):
        self.run_loop("init", "Job", "--tokens", "100", "--cost", "1.5")
        r = self.run_loop("spend", "--tokens", "40", "--cost", "0.4")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_loop("spend", "--tokens", "70")
        self.assertEqual(r.returncode, 4)
        self.assertEqual(self.state()["stop_reason"], "budget")
        self.assertIn("tokens", self.state()["summary"])

    def test_wall_clock_budget_uses_started_at(self):
        self.run_loop("init", "Job", "--minutes", "5")
        st = self.state()
        st["budget"]["started_at"] = "2000-01-01T00:00:00+00:00"
        with open(os.path.join(self.dir, "loop.json"), "w", encoding="utf-8") as fh:
            json.dump(st, fh)
        r = self.run_loop("budget")  # re-read caps, should notice the clock
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("wall clock", r.stdout.lower() + self.state()["summary"].lower())

    def test_gate_releases_cleanly_on_budget(self):
        self.run_loop("init", "Job", "--rounds", "1")
        self.run_loop("tick")  # hits the cap, already stopped
        r = self.run_loop("gate")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("stopped: budget", r.stderr)

    def test_close_stopped_reason_budget_writes_handover(self):
        self.run_loop("init", "Job", "--rounds", "9")
        r = self.run_loop("close", "stopped", "--reason", "budget", "--summary", "out of rounds")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.state()["stop_reason"], "budget")
        self.assertTrue(os.path.exists(os.path.join(self.dir, "handover.md")))


    def test_passing_checks_count_as_the_script_verifier(self):
        """Declared check commands that pass are the script verifier; no leftover review round."""
        self.finished()  # criteria proved, steps done, no review
        self.run_loop("check-cmd", "true")
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.state()["reviews"][-1]["via"], "script")
        r = self.run_loop("gate", stdin="{}")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.run_loop("close", "done", "--summary", "checks were the verifier")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.state()["status"], "done")

    def test_failing_checks_are_not_a_script_verifier(self):
        self.finished()
        self.run_loop("check-cmd", "false")
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertFalse(self.state().get("reviews"))

    def test_tick_stops_on_budget_even_when_checks_already_pass(self):
        """A budget cap never auto-closes as done, even if declared checks already pass."""
        self.finished()
        self.run_loop("check-cmd", "true")
        self.run_loop("budget", "--rounds", "1")
        r = self.run_loop("tick")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("stopped: budget", r.stdout)
        self.assertNotIn("Loop closed: done", r.stdout)
        self.assertEqual(self.state()["status"], "stopped")
        self.assertEqual(self.state()["stop_reason"], "budget")
        self.assertTrue(os.path.exists(os.path.join(self.dir, "handover.md")))

    def test_check_cmd_is_rejected_once_locked(self):
        self.run_loop("init", "Ship it", "-c", "Tests pass", "-p", "the test command exits 0")
        r = self.run_loop("check-cmd", "true", "--lock")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.state()["checks_locked"])
        r = self.run_loop("check-cmd", "false")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("fixed at init", r.stderr)
        self.assertEqual(self.state()["checks"], ["true"])

    def test_check_cmd_is_rejected_after_the_first_tick(self):
        self.run_loop("init", "Ship it", "--rounds", "5")
        self.run_loop("check-cmd", "true")
        r = self.run_loop("tick")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.state()["checks_locked"])
        r = self.run_loop("check-cmd", "false")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("fixed at init", r.stderr)
        self.assertEqual(self.state()["checks"], ["true"])

    def test_init_check_cmd_is_locked_immediately(self):
        r = self.run_loop("init", "Ship it", "--check-cmd", "true")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.state()["checks_locked"])
        self.assertEqual(self.state()["checks"], ["true"])
        r = self.run_loop("check-cmd", "false")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.state()["checks"], ["true"])

    # ---- heartbeat
    def test_heartbeat_with_no_loop(self):
        r = self.run_loop("heartbeat")
        self.assertEqual(r.returncode, 1)
        self.assertIn("STATUS: none", r.stdout)
        self.assertIn("must not invent a new loop", r.stdout)

    def test_heartbeat_resumes_and_refuses_to_restart(self):
        self.run_loop("init", "Keep going")
        self.run_loop("step", "First cut")
        self.run_loop("start", "S1")
        r = self.run_loop("heartbeat")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("STATUS: active", r.stdout)
        self.assertIn("Do not run loop.py init", r.stdout)
        self.assertIn("NEXT: S1", r.stdout)
        self.assertNotIn("Loop started:", r.stdout)

    def test_heartbeat_tick_can_stop_the_loop(self):
        self.run_loop("init", "Keep going", "--rounds", "1")
        r = self.run_loop("heartbeat", "--tick")
        self.assertEqual(r.returncode, 4)
        self.assertIn("stopped: budget", r.stdout)
        self.assertIn("HANDOVER", r.stdout.upper() + open(os.path.join(self.dir, "handover.md")).read().upper())

    def test_check_runs_declared_commands(self):
        self.finished(via="script")  # will fail: no check cmd yet when via script
        # redo properly
        shutil.rmtree(self.dir, ignore_errors=True)
        self.finished()
        fail = os.path.join(self.tmp, "fail.sh")
        open(fail, "w").write("#!/bin/sh\necho tests failed\nexit 1\n")
        os.chmod(fail, 0o755)
        self.run_loop("check-cmd", fail)
        self.run_loop("review", "pass", "scripted checks were run", "--via", "script")
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("tests failed", r.stdout)

        ok = os.path.join(self.tmp, "ok.sh")
        open(ok, "w").write("#!/bin/sh\nexit 0\n")
        os.chmod(ok, 0o755)
        # replace the failing check
        st = self.state()
        st["checks"] = [ok]
        with open(os.path.join(self.dir, "loop.json"), "w", encoding="utf-8") as fh:
            json.dump(st, fh)
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("checks passed", r.stdout)


if __name__ == "__main__":
    unittest.main()
