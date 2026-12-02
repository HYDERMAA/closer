"""Tests for Closer 1.4: metered spend and the hard stop on every tool, the before-action gate and
approval queue, a checker pass that goes stale and can run in an isolated copy, and scheduling."""
import datetime as dt
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "closer", "scripts")
SCRIPT = os.path.join(SCRIPTS, "loop.py")
GATE = os.path.join(SCRIPTS, "done_gate.py")
GUARD = os.path.join(SCRIPTS, "guard.py")
sys.path.insert(0, SCRIPTS)
loop = importlib.import_module("loop")
guard = importlib.import_module("guard")


def iso(minutes_from_now=0):
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=minutes_from_now)).isoformat().replace("+00:00", "Z")


def assistant(mid, inp=0, out=0, cw=0, cr=0, ts=None):
    return json.dumps({"type": "assistant", "timestamp": ts or iso(), "message": {"id": mid, "usage": {
        "input_tokens": inp, "output_tokens": out, "cache_creation_input_tokens": cw,
        "cache_read_input_tokens": cr}}}) + "\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="loop-v14-")
        self.dir = os.path.join(self.tmp, ".loop")
        self.base_env = {k: v for k, v in os.environ.items() if not k.startswith("CLOSER_")}
        self.base_env["CLOSER_TRUST_FILE"] = os.path.join(tempfile.gettempdir(), "closer-v14-trust-%d" % os.getpid())
        self.transcript = os.path.join(self.tmp, "session.jsonl")
        self._saved = {k: os.environ.get(k) for k in list(os.environ) if k.startswith("CLOSER_")}
        for k in self._saved:
            os.environ.pop(k, None)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        for k, v in self._saved.items():
            if v is not None:
                os.environ[k] = v

    def run_loop(self, *args, script=SCRIPT, stdin=None, **extra):
        env = dict(self.base_env, CLOSER_DIR=self.dir, **extra)
        return subprocess.run([sys.executable, script, *args], cwd=self.tmp, env=env, capture_output=True,
                              text=True, input=stdin if stdin is not None else "")

    def hook(self, payload, sub="pretool", **extra):
        payload = dict({"cwd": self.tmp, "session_id": "s1"}, **payload)
        r = self.run_loop(sub, stdin=json.dumps(payload), **extra)
        out = r.stdout.strip()
        return r, (json.loads(out)["hookSpecificOutput"] if out.startswith("{") else None)

    @staticmethod
    def read(path):
        with open(path, encoding="utf-8") as fh:
            return fh.read()

    def state(self):
        with open(os.path.join(self.dir, "loop.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def write_state(self, st):
        with open(os.path.join(self.dir, "loop.json"), "w", encoding="utf-8") as fh:
            json.dump(st, fh)

    def write(self, rel, text):
        p = os.path.join(self.tmp, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)

    def add_transcript(self, *lines):
        with open(self.transcript, "a", encoding="utf-8") as fh:
            for line in lines:
                fh.write(line)

    def guard_decide(self, cmd, mode=None, **env):
        old = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        os.environ["CLOSER_DIR"] = self.dir
        try:
            return guard.decide({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": self.tmp}, mode=mode)
        finally:
            os.environ.pop("CLOSER_DIR", None)
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


class Meter(Base):
    def test_meter_counts_real_usage_once_per_message(self):
        self.run_loop("init", "Job")
        self.add_transcript(
            json.dumps({"type": "user", "message": {"content": "hi"}}) + "\n",
            assistant("m1", inp=100, out=10, cw=5, cr=1000),
            assistant("m1", inp=100, out=40, cw=5, cr=1000),   # same message, later block: count the larger once
            assistant("m0", inp=999, out=999, ts="2000-01-01T00:00:00Z"),  # before the loop started
            "not json\n")
        r = self.run_loop("meter", "--transcript", self.transcript)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        m = self.state()["budget"]["meter"]
        self.assertEqual(m["usage"], {"input": 100, "output": 40, "cache_write": 5, "cache_read": 1000})
        self.assertEqual(m["tokens"], 145)  # cache reads are left out of the token cap by default
        self.assertIsNone(m["cost"])
        self.add_transcript(assistant("m2", inp=10, out=5))
        self.run_loop("meter", "--transcript", self.transcript)
        self.assertEqual(self.state()["budget"]["meter"]["tokens"], 160)
        r = self.run_loop("meter", "--transcript", self.transcript)  # nothing new: no double count
        self.assertEqual(self.state()["budget"]["meter"]["tokens"], 160)

    def test_cache_reads_can_count_toward_tokens(self):
        self.run_loop("init", "Job")
        self.add_transcript(assistant("m1", inp=1, out=1, cr=50))
        self.run_loop("meter", "--transcript", self.transcript, CLOSER_METER_CACHE_READS="1")
        self.assertEqual(self.state()["budget"]["meter"]["tokens"], 52)

    def test_priced_meter_hits_the_cost_cap(self):
        self.run_loop("init", "Job", "--cost", "1")
        self.run_loop("budget", "--price-in", "3", "--price-out", "15")
        self.add_transcript(assistant("m1", inp=100000, out=50000))  # 0.30 + 0.75 = 1.05
        r = self.run_loop("meter", "--transcript", self.transcript)
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        st = self.state()
        self.assertAlmostEqual(st["budget"]["meter"]["cost"], 1.05, places=6)
        self.assertEqual((st["status"], st["stop_reason"]), ("stopped", "budget"))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "handover.md")))

    def test_cache_prices_default_to_input_price_and_env_prices(self):
        b = {"prices": {"in": 2, "out": 10}}
        p = loop.price_table(b)
        self.assertEqual((p["cache_write"], p["cache_read"]), (2, 2))
        os.environ["CLOSER_PRICES"] = "1,5,1.25,0.1"
        try:
            p = loop.price_table({})
        finally:
            os.environ.pop("CLOSER_PRICES")
        self.assertEqual(p, {"in": 1.0, "out": 5.0, "cache_write": 1.25, "cache_read": 0.1})
        self.assertIsNone(loop.price_table({}))

    def test_caps_use_the_larger_of_metered_and_reported(self):
        self.run_loop("init", "Job", "--tokens", "1000")
        self.run_loop("spend", "--tokens", "100")
        self.add_transcript(assistant("m1", inp=600, out=500))
        r = self.run_loop("meter", "--transcript", self.transcript)
        self.assertEqual(r.returncode, 4, r.stdout)
        self.assertIn("tokens 1100/1000", self.state()["summary"])

    def test_done_gate_meters_the_session_transcript(self):
        self.run_loop("init", "Job", "-c", "Works", "--tokens", "500")
        self.add_transcript(assistant("m1", inp=400, out=200))
        r, _ = self.hook({"transcript_path": self.transcript}, sub="gate")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("stopped: budget", r.stderr)
        self.assertEqual(self.state()["stop_reason"], "budget")

    def test_plan_shows_the_meter(self):
        self.run_loop("init", "Job")
        self.add_transcript(assistant("m1", inp=10, out=10))
        self.run_loop("meter", "--transcript", self.transcript)
        plan = self.read(os.path.join(self.dir, "plan.md"))
        self.assertIn("metered from the host transcript", plan)


class HardStop(Base):
    def test_pretool_is_silent_without_a_loop(self):
        r, out = self.hook({"tool_name": "Bash", "tool_input": {"command": "ls"}})
        self.assertEqual(r.returncode, 0)
        self.assertIsNone(out)

    def test_pretool_denies_every_tool_after_the_cap_in_that_session(self):
        self.run_loop("init", "Job", "--tokens", "100")
        self.add_transcript(assistant("m1", inp=80, out=30))
        r, out = self.hook({"tool_name": "Edit", "tool_input": {"file_path": "a.py"}, "transcript_path": self.transcript})
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("hard stop", out["permissionDecisionReason"])
        self.assertEqual(self.state()["stop_reason"], "budget")
        _, out = self.hook({"tool_name": "Bash", "tool_input": {"command": "npm test"}})
        self.assertEqual(out["permissionDecision"], "deny")
        _, out = self.hook({"tool_name": "Read", "tool_input": {"file_path": "a.py"}})
        self.assertIsNone(out)  # reading to write the report is fine
        _, out = self.hook({"tool_name": "Bash", "tool_input": {"command": "python3 loop.py show"}})
        self.assertIsNone(out)
        _, out = self.hook({"tool_name": "Bash", "tool_input": {"command": "npm test"}, "session_id": "s2"})
        self.assertIsNone(out)  # a new session (the person taking over) is not locked
        _, out = self.hook({"tool_name": "Bash", "tool_input": {"command": "npm test"}}, CLOSER_BUDGET_LOCK="off")
        self.assertIsNone(out)

    def test_a_stop_from_tick_locks_the_next_session_that_touches_it(self):
        self.run_loop("init", "Job", "--rounds", "1")
        self.assertEqual(self.run_loop("tick").returncode, 4)
        _, out = self.hook({"tool_name": "Write", "tool_input": {"file_path": "b.py"}, "session_id": "s9"})
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertEqual(self.state()["budget_stop_session"], "s9")
        _, out = self.hook({"tool_name": "Write", "tool_input": {"file_path": "b.py"}, "session_id": "other"})
        self.assertIsNone(out)

    def test_reopen_is_the_persons_call_and_needs_room_in_the_budget(self):
        self.run_loop("init", "Job", "--rounds", "1")
        self.run_loop("tick")
        r = self.run_loop("reopen")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Only the person", r.stderr)
        r = self.run_loop("reopen", CLOSER_APPROVE_ACTIONS="1")
        self.assertIn("Still over budget", r.stderr)
        self.run_loop("budget", "--rounds", "5")
        r = self.run_loop("reopen", CLOSER_APPROVE_ACTIONS="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.state()["status"], "active")
        handover = self.read(os.path.join(self.dir, "handover.md"))
        self.assertIn("loop.py reopen", handover)

    def test_edit_tools_cannot_write_the_loop_file(self):
        self.run_loop("init", "Job")
        _, out = self.hook({"tool_name": "Write", "tool_input": {"file_path": os.path.join(self.dir, "loop.json")}})
        self.assertEqual(out["permissionDecision"], "deny")
        _, out = self.hook({"tool_name": "Edit", "tool_input": {"file_path": "src/app.py"}})
        self.assertIsNone(out)

    def test_pretool_survives_a_broken_loop_file(self):
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, "loop.json"), "w") as fh:
            fh.write("{not json")
        r, out = self.hook({"tool_name": "Bash", "tool_input": {"command": "ls"}})
        self.assertEqual(r.returncode, 0)
        self.assertIsNone(out)


class ActionGate(Base):
    def test_classify_tool(self):
        ask = ["mcp__slack__send_message", "mcp__gmail__sendEmail", "mcp__github__create_issue",
               "mcp__github__merge_pull_request", "mcp__stripe__create_refund", "mcp__vercel__deploy",
               "mcp__drive__delete_file", "mcp__x__post_tweet", "mcp__github__push_files"]
        quiet = ["mcp__slack__list_messages", "mcp__gmail__get_thread", "mcp__gmail__create_draft",
                 "mcp__github__search_issues", "Bash", "Edit", "mcp__notes__create_note"]
        for t in ask:
            self.assertTrue(loop.classify_tool(t), t)
        for t in quiet:
            self.assertIsNone(loop.classify_tool(t), t)
        os.environ["CLOSER_ACTION_ALLOW"] = r"^mcp__slack__"
        os.environ["CLOSER_ACTION_ASK"] = r"__create_note$"
        try:
            self.assertIsNone(loop.classify_tool("mcp__slack__send_message"))
            self.assertTrue(loop.classify_tool("mcp__notes__create_note"))
        finally:
            os.environ.pop("CLOSER_ACTION_ALLOW")
            os.environ.pop("CLOSER_ACTION_ASK")

    def test_mcp_send_is_asked_then_queued_unattended_then_approved_once(self):
        self.run_loop("init", "Nightly digest")
        call = {"tool_name": "mcp__slack__send_message", "tool_input": {"channel": "#team", "text": "done"}}
        _, out = self.hook(call)
        self.assertEqual(out["permissionDecision"], "ask")
        _, out = self.hook(call, CLOSER_GUARD_MODE="deny")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("A1", out["permissionDecisionReason"])
        _, out = self.hook(call, CLOSER_GUARD_MODE="deny")  # asked again: same queue entry
        self.assertEqual(len(self.state()["approvals"]), 1)
        plan = self.read(os.path.join(self.dir, "plan.md"))
        self.assertIn("Waiting for your yes", plan)
        self.assertIn("WAITING FOR YES: A1", self.run_loop("heartbeat").stdout)
        self.assertNotEqual(self.run_loop("approve", "A1").returncode, 0)  # not the person
        r = self.run_loop("approve", "A1", CLOSER_APPROVE_ACTIONS="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        _, out = self.hook(call, CLOSER_GUARD_MODE="deny")
        self.assertIsNone(out)  # used once
        _, out = self.hook(call, CLOSER_GUARD_MODE="deny")
        self.assertEqual(out["permissionDecision"], "deny")  # a second send needs a second yes
        other = dict(call, tool_input={"channel": "#everyone", "text": "done"})
        _, out = self.hook(other, CLOSER_GUARD_MODE="deny")
        self.assertEqual(out["permissionDecision"], "deny")

    def test_decline_and_expiry(self):
        self.run_loop("init", "Job")
        self.guard_decide("git push origin main", mode="deny")
        self.assertEqual(self.state()["approvals"][0]["status"], "pending")
        self.run_loop("decline", "A1")
        self.assertEqual(self.state()["approvals"][0]["status"], "declined")
        self.run_loop("approve", "--action", "git push origin main", CLOSER_APPROVE_ACTIONS="1")
        st = self.state()
        st["approvals"][-1]["expires_at"] = "2000-01-01T00:00:00+00:00"
        self.write_state(st)
        out = self.guard_decide("git push origin main", mode="deny")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("expired", self.run_loop("approvals").stdout)

    def test_guard_queues_a_push_and_lets_an_approved_one_through_once(self):
        self.run_loop("init", "Job")
        out = self.guard_decide("git push origin main", mode="deny")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("Queued as A1", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.run_loop("approve", "A1", CLOSER_APPROVE_ACTIONS="1")
        self.assertIsNone(self.guard_decide("git  push   origin main", mode="deny"))
        out = self.guard_decide("git push origin main", mode="deny")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_pre_approved_command_for_an_unattended_run(self):
        self.run_loop("init", "Job")
        r = self.run_loop("approve", "--action", "git push origin loop/lint", "--uses", "2", CLOSER_APPROVE_ACTIONS="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIsNone(self.guard_decide("git push origin loop/lint", mode="deny"))
        self.assertIsNone(self.guard_decide("git push origin loop/lint"))
        out = self.guard_decide("git push origin loop/lint", mode="deny")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        out = self.guard_decide("git push --force origin loop/lint", mode="deny")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_agent_cannot_approve_reopen_or_loosen_its_own_loop(self):
        self.run_loop("init", "Job", "--rounds", "10", "--cost", "2")
        asked = ["python3 skills/closer/scripts/loop.py approve A1",
                 "CLOSER_APPROVE_ACTIONS=1 python3 loop.py approve A1",
                 "python3 loop.py reopen",
                 "python3 loop.py --dir .loop budget --rounds 50",
                 "python3 loop.py budget --cost 0",
                 "python3 loop.py budget --clear",
                 "CLOSER_GATE=off claude -p 'carry on'",
                 "export CLOSER_GUARD=off",
                 "python3 loop.py approve-check-file tests/test_a.py",
                 "echo '{}' > .loop/loop.json",
                 "sed -i s/stopped/active/ .loop/loop.json",
                 "python3 -c \"open('.loop/loop.json','w').write('{}')\""]
        for cmd in asked:
            out = self.guard_decide(cmd)
            self.assertIsNotNone(out, cmd)
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask", cmd)
        for cmd in ("python3 loop.py budget --rounds 5", "python3 loop.py tick", "python3 loop.py show",
                    "CLOSER_GUARD_MODE=deny python3 loop.py heartbeat --tick", "python3 loop.py decline A1", "cat .loop/loop.json"):
            self.assertIsNone(self.guard_decide(cmd), cmd)
        self.assertEqual(self.state()["approvals"] if "approvals" in self.state() else [], [])

    def test_first_caps_are_free_to_set(self):
        self.run_loop("init", "Job")
        self.assertIsNone(self.guard_decide("python3 loop.py budget --rounds 20 --tokens 200000"))
        self.assertIsNone(self.guard_decide("python3 loop.py schedule --every 30m --until 2030-01-01"))

    def test_schedule_end_moved_later_is_asked(self):
        self.run_loop("init", "Job")
        self.run_loop("schedule", "--until", "2030-01-01 09:00", "--max-wakes", "10")
        self.assertIsNotNone(self.guard_decide("python3 loop.py schedule --until 2031-01-01"))
        self.assertIsNotNone(self.guard_decide("python3 loop.py schedule --max-wakes 99"))
        self.assertIsNotNone(self.guard_decide("python3 loop.py schedule --clear"))
        self.assertIsNone(self.guard_decide("python3 loop.py schedule --until 2029-06-01"))

    def test_guard_hook_end_to_end(self):
        self.run_loop("init", "Job")
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "npm publish"}, "cwd": self.tmp})
        r = self.run_loop(stdin=payload, script=GUARD, CLOSER_GUARD_MODE="deny")
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertEqual(self.state()["approvals"][0]["kind"], "bash")

    def test_guard_survives_a_partial_loop_file(self):
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, "loop.json"), "w") as fh:
            json.dump({"check_files": {}}, fh)
        out = self.guard_decide("git push origin main", mode="deny")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


class FreshChecker(Base):
    def finished(self):
        self.write("app.py", "x = 1\n")
        self.run_loop("init", "Ship it", "-c", "Page loads", "-p", "open it")
        self.run_loop("step", "Build page")
        self.run_loop("done", "S1", "--evidence", "built and opened")
        self.run_loop("prove", "C1", "opened it, renders")

    def test_a_checker_pass_goes_stale_when_files_change(self):
        self.finished()
        self.run_loop("review", "pass", "subagent checked every line", "--via", "subagent")
        self.assertEqual(self.run_loop("check").returncode, 0)
        self.write("app.py", "x = 2  # changed after the checker looked\n")
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("stale", r.stdout)
        r, _ = self.hook({}, sub="gate")
        self.assertEqual(r.returncode, 2)
        self.assertIn("stale", r.stderr)
        self.run_loop("review", "pass", "subagent checked the new version", "--via", "subagent")
        self.assertEqual(self.run_loop("check").returncode, 0)

    def test_passing_declared_checks_refresh_a_stale_pass(self):
        self.write("app.py", "x = 1\n")
        self.run_loop("init", "Ship it", "-c", "Works", "--check-cmd", "true")
        self.run_loop("prove", "C1", "ran it")
        self.run_loop("review", "pass", "subagent checked every line", "--via", "subagent")
        self.write("app.py", "x = 3\n")
        r = self.run_loop("check")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.state()["reviews"][-1]["via"], "script")

    def test_isolated_checker_cannot_touch_the_makers_tree(self):
        self.finished()
        cmd = "%s -c \"import os; open('touched.txt','w').write(os.getcwd()); print('PASS all lines hold')\"" % sys.executable
        r = self.run_loop("checker", "--isolated", "--cmd", cmd, "--via", "model")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("isolated copy", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "touched.txt")))
        rev = self.state()["reviews"][-1]
        self.assertTrue(rev["isolated"])
        self.assertEqual(len(rev["pack"]), 16)
        self.assertEqual(self.run_loop("check").returncode, 0)

    def test_isolated_checks_ignore_stale_ignored_outputs(self):
        if shutil.which("git") is None:
            self.skipTest("git not installed")
        subprocess.run(["git", "init", "-q"], cwd=self.tmp, check=True)
        self.write(".gitignore", "artifact.txt\n.loop/\n")
        self.write("artifact.txt", "left over from an old build\n")
        self.run_loop("init", "Build", "-c", "Artifact is built", "--check-cmd", "test -f artifact.txt")
        self.assertEqual(self.run_loop("run-checks").returncode, 0)
        r = self.run_loop("run-checks", CLOSER_CHECKS_ISOLATED="1")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "artifact.txt")))


class Schedule(Base):
    def test_schedule_prints_install_lines(self):
        self.run_loop("init", "Nightly lint")
        r = self.run_loop("schedule", "--every", "30m", "--print", "all")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("*/30 * * * *", r.stdout)
        self.assertIn("heartbeat --tick", r.stdout)
        self.assertIn("cron: \"*/30 * * * *\"", r.stdout)
        self.assertEqual(loop.cron_for(120), "0 */2 * * *")
        self.assertEqual(loop.cron_for(60), "0 * * * *")
        self.assertIsNone(loop.cron_for(7))
        self.assertIn("does not divide", self.run_loop("schedule", "--every", "7m").stdout)
        self.assertNotEqual(self.run_loop("schedule", "--window", "25:00-26:00").returncode, 0)
        self.assertNotEqual(self.run_loop("schedule", "--every", "soon").returncode, 0)

    def test_one_wake_at_a_time_and_too_soon(self):
        self.run_loop("init", "Nightly lint")
        self.run_loop("schedule", "--every", "30m")
        r = self.run_loop("heartbeat")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(r.stdout.startswith("STATUS: active"))
        self.assertTrue(os.path.exists(os.path.join(self.dir, "heartbeat.lock")))
        r = self.run_loop("heartbeat")
        self.assertEqual(r.returncode, 5)
        self.assertTrue(r.stdout.startswith("STATUS: waiting: too soon"), r.stdout)
        st = self.state()
        st["schedule"]["last_wake"] = "2000-01-01T00:00:00+00:00"
        self.write_state(st)
        r = self.run_loop("heartbeat")
        self.assertEqual(r.returncode, 5)
        self.assertTrue(r.stdout.startswith("STATUS: busy"), r.stdout)
        self.run_loop("note", "blocker", "Need the staging password from the person")
        r, _ = self.hook({}, sub="gate")  # the turn ends: the lock goes
        self.assertFalse(os.path.exists(os.path.join(self.dir, "heartbeat.lock")))
        self.assertEqual(self.run_loop("heartbeat").returncode, 0)
        self.assertEqual(self.state()["schedule"]["wakes"], 2)

    def test_stale_lock_is_taken_over(self):
        self.run_loop("init", "Job")
        self.run_loop("schedule", "--lock", "5")
        with open(os.path.join(self.dir, "heartbeat.lock"), "w") as fh:
            json.dump({"at": "2000-01-01T00:00:00+00:00", "pid": 1}, fh)
        self.assertEqual(self.run_loop("heartbeat").returncode, 0)
        self.assertIn("released", self.run_loop("release").stdout)

    def test_outside_the_window_skips(self):
        self.run_loop("init", "Job")
        now = dt.datetime.now()
        start = (now + dt.timedelta(hours=2)).strftime("%H:%M")
        end = (now + dt.timedelta(hours=3)).strftime("%H:%M")
        self.run_loop("schedule", "--window", f"{start}-{end}")
        r = self.run_loop("heartbeat", "--tick")
        self.assertEqual(r.returncode, 5)
        self.assertIn("outside window", r.stdout)
        self.assertEqual(self.state()["budget"]["rounds"], 0)
        self.assertTrue(loop.in_window("22:00-06:00", dt.datetime(2026, 1, 1, 23, 30)))
        self.assertTrue(loop.in_window("22:00-06:00", dt.datetime(2026, 1, 1, 5, 59)))
        self.assertFalse(loop.in_window("22:00-06:00", dt.datetime(2026, 1, 1, 12, 0)))
        self.assertTrue(loop.in_window("09:00-17:00", dt.datetime(2026, 1, 1, 9, 0)))
        self.assertFalse(loop.in_window("09:00-17:00", dt.datetime(2026, 1, 1, 17, 0)))
        self.assertTrue(loop.in_window("00:00-23:59", dt.datetime(2026, 1, 1, 23, 59)))

    def test_schedule_end_stops_the_loop_and_reopen_needs_a_new_end(self):
        self.run_loop("init", "Job", "-c", "Works")
        self.run_loop("schedule", "--until", "2001-01-01T00:00:00Z")
        r = self.run_loop("heartbeat", "--tick")
        self.assertEqual(r.returncode, 4, r.stdout)
        self.assertTrue(r.stdout.startswith("STATUS: stopped: schedule"))
        st = self.state()
        self.assertEqual((st["status"], st["stop_reason"]), ("stopped", "schedule"))
        handover = self.read(os.path.join(self.dir, "handover.md"))
        self.assertIn("stopped: schedule", handover)
        self.assertEqual(self.run_loop("tick").returncode, 0)
        self.assertTrue(self.run_loop("heartbeat").stdout.startswith("STATUS: stopped: schedule"))
        r = self.run_loop("reopen", CLOSER_APPROVE_ACTIONS="1")
        self.assertIn("still ended", r.stderr)
        self.run_loop("schedule", "--until", "2099-01-01 09:00")
        self.assertEqual(self.run_loop("reopen", CLOSER_APPROVE_ACTIONS="1").returncode, 0)
        self.assertEqual(self.run_loop("heartbeat").returncode, 0)

    def test_max_wakes(self):
        self.run_loop("init", "Job")
        self.run_loop("schedule", "--max-wakes", "1")
        self.assertEqual(self.run_loop("heartbeat").returncode, 0)
        self.run_loop("release")
        r = self.run_loop("heartbeat")
        self.assertEqual(r.returncode, 4)
        self.assertIn("wakes 1/1", self.state()["summary"])

    def test_without_a_schedule_heartbeat_is_unchanged(self):
        self.run_loop("init", "Job")
        self.assertEqual(self.run_loop("heartbeat").returncode, 0)
        self.assertEqual(self.run_loop("heartbeat").returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "heartbeat.lock")))
        self.assertEqual(self.run_loop("heartbeat", "--lock").returncode, 0)
        self.assertEqual(self.run_loop("heartbeat", "--lock").returncode, 5)
        self.run_loop("close", "stopped", "--summary", "handing over")
        self.assertFalse(os.path.exists(os.path.join(self.dir, "heartbeat.lock")))


class Wiring(Base):
    def test_hooks_json_wires_the_every_tool_hook(self):
        hooks = json.loads(self.read(os.path.join(ROOT, "hooks", "hooks.json")))["hooks"]
        pre = hooks["PreToolUse"]
        self.assertEqual(pre[0]["matcher"], "Bash")
        every = [h for h in pre if h["matcher"] == "*"]
        self.assertEqual(len(every), 1)
        self.assertTrue(every[0]["hooks"][0]["command"].endswith("loop.py\" pretool"))

    def test_skill_and_docs_mention_the_new_parts(self):
        skill = " ".join(self.read(os.path.join(ROOT, "skills", "closer", "SKILL.md")).lower().split())
        for p in ("loop.py schedule", "loop.py meter", "loop.py approve", "waiting for your yes", "stale", "--isolated",
                  "loop.py reopen"):
            self.assertIn(p, skill, p)
        hb = self.read(os.path.join(ROOT, "skills", "closer", "references", "heartbeat.md"))
        for p in ("loop.py schedule", "STATUS: busy", "Exit 5"):
            self.assertIn(p, hb, p)


if __name__ == "__main__":
    unittest.main()
