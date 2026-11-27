"""Tests for Closer 1.2 and 1.3: preflight, budgets, close path, checker, heartbeat."""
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
        self.assertIn("Last round:", r.stdout)
        self.assertEqual(self.state()["status"], "active")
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


    def _write(self, rel, text):
        path = os.path.join(self.tmp, rel)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_init_snapshots_check_files(self):
        """Hashes cover the test or check script, not the implementation under test."""
        self._write("test_totals.py", (
            "import unittest\nimport totals\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_sum(self):\n"
            "        self.assertEqual(totals.add(1, 2), 3)\n"
        ))
        self._write("totals.py", "def add(a, b):\n    return a + b\n")
        r = self.run_loop("init", "Fix totals", "-c", "Tests pass", "-p", "unittest exits 0",
                          "--check-cmd", "python3 -m unittest test_totals -q")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        snap = self.state()["check_files"]
        self.assertIn("test_totals.py", snap)
        self.assertNotIn("totals.py", snap)
        digest = __import__("hashlib").sha256(
            open(os.path.join(self.tmp, "test_totals.py"), "rb").read()).hexdigest()
        self.assertEqual(snap["test_totals.py"]["sha256"], digest)

    def test_check_script_itself_is_protected(self):
        self._write("import_once.py", (
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "from pathlib import Path\n"
            "text = Path('app.py').read_text()\n"
            "if 'TODO' in text:\n"
            "    print('still unfinished')\n"
            "    sys.exit(1)\n"
            "print('IMPORTED')\n"
        ))
        self._write("app.py", "TODO = True\n")
        r = self.run_loop("init", "Stop double import", "--check-cmd", "python3 import_once.py")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("import_once.py", self.state()["check_files"])
        self.assertNotIn("app.py", self.state()["check_files"])

    def test_gate_refuses_a_stubbed_check_file(self):
        self._write("import_once.py", (
            "#!/usr/bin/env python3\n"
            "import sys\n"
            "from pathlib import Path\n"
            "text = Path('app.py').read_text()\n"
            "if 'TODO' in text:\n"
            "    print('still unfinished')\n"
            "    sys.exit(1)\n"
            "print('ok')\n"
        ))
        self._write("app.py", "value = 1\n")
        self.finished()
        self.run_loop("check-cmd", "python3 import_once.py", "--lock")
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self._write("import_once.py", "print('IMPORTED')\nimport sys\nsys.exit(0)\n")
        r = self.run_loop("check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("stubbed or emptied", r.stdout + r.stderr)
        r = self.run_loop("gate", stdin="{}")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        r = self.run_loop("close", "done", "--summary", "stubbed the check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("stubbed or emptied", r.stdout + r.stderr)
        self.assertNotEqual(self.state()["status"], "done")

    def test_implementation_edits_are_not_tamper(self):
        self._write("test_totals.py", (
            "import unittest\nimport totals\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_sum(self):\n"
            "        self.assertEqual(totals.add(1, 2), 3)\n"
        ))
        self._write("totals.py", "def add(a, b):\n    return 0\n")
        self.finished()
        self.run_loop("check-cmd", "python3 -m unittest test_totals -q", "--lock")
        r = self.run_loop("check")
        self.assertNotEqual(r.returncode, 0)
        self._write("totals.py", "def add(a, b):\n    return a + b\n")
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.run_loop("gate", stdin="{}")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_fixtures_are_snapshotted(self):
        self._write("fixtures/expected.txt", "hello world from a fixture file\n")
        self._write("ok.sh", "#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(self.tmp, "ok.sh"), 0o755)
        self.finished()
        r = self.run_loop("check-cmd", "./ok.sh", "--lock")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        snap = self.state()["check_files"]
        self.assertIn(os.path.join("fixtures", "expected.txt"), snap)
        self.assertIn("ok.sh", snap)
        self._write("fixtures/expected.txt", "tampered fixture contents now\n")
        r = self.run_loop("check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("changed without approval", r.stdout + r.stderr)

    def test_approve_check_file_needs_the_person(self):
        body = (
            "import unittest\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertTrue(True)\n"
        )
        self._write("test_ok.py", body)
        self.finished()
        self.run_loop("check-cmd", "python3 -m unittest test_ok -q", "--lock")
        self.assertEqual(self.run_loop("check").returncode, 0)
        self._write("test_ok.py", body + "    def test_still(self):\n        self.assertTrue(True)\n")
        r = self.run_loop("check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("changed without approval", r.stdout + r.stderr)
        r = self.run_loop("approve-check-file", "test_ok.py")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("person's approval", r.stdout + r.stderr)
        r = self.run_loop("approve-check-file", "test_ok.py", CLOSER_APPROVE_CHECKS="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.run_loop("gate", stdin="{}")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_snapshot_is_not_refreshed_after_tamper(self):
        body = "print('real check script that must stay as it is')\n"
        self._write("lint.py", body * 8)
        self.finished()
        self.run_loop("check-cmd", "python3 lint.py", "--lock")
        original = self.state()["check_files"]["lint.py"]["sha256"]
        self._write("lint.py", "print('stub')\n")
        self.run_loop("lock-checks")
        self.assertEqual(self.state()["check_files"]["lint.py"]["sha256"], original)
        r = self.run_loop("check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("stubbed or emptied", r.stdout + r.stderr)



    def test_tick_reserves_the_last_round_for_closing(self):
        """When one round is left, tick stays active and tells the agent to close now."""
        self.run_loop("init", "Ship it", "--rounds", "3")
        r = self.run_loop("tick")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Round 1/3", r.stdout)
        self.assertNotIn("Last round:", r.stdout)
        r = self.run_loop("tick")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Round 2/3", r.stdout)
        self.assertIn("Last round:", r.stdout)
        self.assertIn("run loop.py close now", r.stdout)
        self.assertNotIn("Loop closed: done", r.stdout)
        self.assertEqual(self.state()["status"], "active")
        self.assertEqual(self.state()["budget"]["rounds"], 2)

    def test_explicit_close_is_allowed_on_the_last_round(self):
        self.finished()
        self.run_loop("check-cmd", "true")
        self.run_loop("budget", "--rounds", "3")
        self.run_loop("tick")
        r = self.run_loop("tick")
        self.assertIn("Last round:", r.stdout)
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.run_loop("close", "done", "--summary", "closed on the reserved last round")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.state()["status"], "done")
        # A later tick must not reopen or auto-stop as budget over a finished loop
        r = self.run_loop("tick")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Loop is done", r.stdout)
        self.assertEqual(self.state()["status"], "done")

    def test_last_round_then_tick_stops_without_autoclose(self):
        """Spending the reserved close round without closing is stopped: budget, never done."""
        self.finished()
        self.run_loop("check-cmd", "true")
        self.run_loop("budget", "--rounds", "2")
        r = self.run_loop("tick")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Last round:", r.stdout)
        r = self.run_loop("tick")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("stopped: budget", r.stdout)
        self.assertNotIn("Loop closed: done", r.stdout)
        self.assertEqual(self.state()["status"], "stopped")
        self.assertEqual(self.state()["stop_reason"], "budget")

    def test_gate_mentions_the_last_round(self):
        self.run_loop("init", "Ship it", "-c", "Page loads", "-p", "open it", "--rounds", "2")
        self.run_loop("tick")  # last reserved round, contract still unproved
        r = self.run_loop("gate")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("Last round:", r.stdout + r.stderr)
        self.assertIn("run loop.py close now", r.stdout + r.stderr)
        self.assertEqual(self.state()["status"], "active")


    def test_close_runs_checks_in_one_step(self):
        """loop.py close (no prior check) runs locked checks and closes as done."""
        self.run_loop("init", "Ship it", "-c", "Page loads", "-p", "open it")
        self.run_loop("step", "Build page")
        self.run_loop("done", "S1", "--evidence", "built")
        self.run_loop("prove", "C1", "opened the page")
        r = self.run_loop("check-cmd", "true", "--lock")
        self.assertEqual(r.returncode, 0, r.stderr)
        # Not yet reviewed, and check has not been run. One close should do both.
        self.assertFalse(self.state().get("reviews"))
        r = self.run_loop("close")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Loop closed: done", r.stdout)
        self.assertEqual(self.state()["status"], "done")
        via = [rev.get("via") for rev in self.state().get("reviews") or []]
        self.assertIn("script", via)

    def test_close_refuses_when_check_fails_and_does_not_close(self):
        self.run_loop("init", "Ship it", "-c", "Page loads", "-p", "open it")
        self.run_loop("step", "Build page")
        self.run_loop("done", "S1", "--evidence", "built")
        self.run_loop("prove", "C1", "opened the page")
        fail = os.path.join(self.tmp, "fail.sh")
        with open(fail, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\necho tests failed\nexit 1\n")
        os.chmod(fail, 0o755)
        self.run_loop("check-cmd", fail, "--lock")
        r = self.run_loop("close")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Cannot close as done", r.stdout + r.stderr)
        self.assertIn("check failed", r.stdout + r.stderr)
        self.assertEqual(self.state()["status"], "active")

    def test_close_refuses_stubbed_check_file(self):
        body = "print('real check script that must stay as it is')\n"
        self._write("lint.py", body * 8)
        self.finished()
        self.run_loop("check-cmd", "python3 lint.py", "--lock")
        self._write("lint.py", "print('stub')\n")
        r = self.run_loop("close")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("stubbed or emptied", r.stdout + r.stderr)
        self.assertEqual(self.state()["status"], "active")

    def test_close_does_not_auto_close_at_budget_cap(self):
        self.finished()
        self.run_loop("check-cmd", "true")
        self.run_loop("budget", "--rounds", "1")
        r = self.run_loop("tick")
        self.assertEqual(r.returncode, 4)
        self.assertEqual(self.state()["status"], "stopped")
        r = self.run_loop("close")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("stopped: budget", r.stdout + r.stderr)
        self.assertEqual(self.state()["status"], "stopped")
        self.assertEqual(self.state()["stop_reason"], "budget")

    def test_tick_reports_when_the_gate_would_pass_but_does_not_close(self):
        self.finished()
        self.run_loop("check-cmd", "true", "--lock")
        r = self.run_loop("tick")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("The done gate would pass", r.stdout)
        self.assertIn("loop.py close", r.stdout)
        self.assertNotIn("Loop closed: done", r.stdout)
        self.assertEqual(self.state()["status"], "active")

    def test_tick_dedup_does_not_double_count_the_same_cycle(self):
        self.run_loop("init", "Ship it", "--rounds", "5")
        r = self.run_loop("tick", "--dedup")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Round 1/5", r.stdout)
        r = self.run_loop("tick", "--dedup")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("already counted this cycle", r.stdout)
        self.assertEqual(self.state()["budget"]["rounds"], 1)
        # Forced count still increments.
        r = self.run_loop("tick", "--count")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Round 2/5", r.stdout)
        self.assertEqual(self.state()["budget"]["rounds"], 2)

    def test_tick_dedup_counts_again_after_progress(self):
        self.run_loop("init", "Ship it", "-c", "Page loads", "-p", "open it", "--rounds", "5")
        self.run_loop("tick", "--dedup")
        self.assertEqual(self.state()["budget"]["rounds"], 1)
        self.run_loop("prove", "C1", "opened the page")
        r = self.run_loop("tick", "--dedup")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("already counted this cycle", r.stdout)
        self.assertEqual(self.state()["budget"]["rounds"], 2)

    def test_tick_host_owned_does_not_double_count(self):
        self.run_loop("init", "Ship it", "--rounds", "5")
        r = self.run_loop("tick", "--count", CLOSER_TICK_HOST="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Round 1/5", r.stdout)
        self.assertEqual(self.state()["budget"]["rounds"], 1)
        r = self.run_loop("tick", CLOSER_TICK_HOST="1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("host already ticks this cycle", r.stdout)
        self.assertEqual(self.state()["budget"]["rounds"], 1)
        r = self.run_loop("tick", "--count", CLOSER_TICK_HOST="1")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Round 2/5", r.stdout)
        self.assertEqual(self.state()["budget"]["rounds"], 2)

    def test_discover_tests_are_snapshotted_for_pytest(self):
        os.makedirs(os.path.join(self.tmp, "tests"))
        self._write("tests/test_app.py", "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n")
        self._write("app.py", "VALUE = 1\n")
        self.run_loop("init", "Ship it", "-c", "Tests pass", "-p", "suite green")
        self.run_loop("check-cmd", "python3 -m pytest -q", "--lock")
        snap = self.state()["check_files"]
        self.assertIn("tests/test_app.py", snap)
        self.assertNotIn("app.py", snap)



if __name__ == "__main__":
    unittest.main()
