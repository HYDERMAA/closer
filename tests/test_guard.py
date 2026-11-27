"""Unit tests for skills/closer/scripts/guard.py, the PreToolUse one-way-door guard."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "skills", "closer", "scripts"))
import guard  # noqa: E402

SCRIPT = os.path.join(ROOT, "skills", "closer", "scripts", "guard.py")
PROJ = tempfile.gettempdir() + "/loop-guard-proj"


def verdict(cmd):
    hit = guard.classify(cmd, PROJ)
    return hit[0] if hit else "ok"


class Guard(unittest.TestCase):
    def test_wrecking_commands_are_denied(self):
        for cmd in ("rm -rf /", "rm -rf /*", "sudo rm -rf ~", 'rm -rf "$HOME"', "rm -fr ${HOME}/*", "rm -rf ..",
                    "mkfs.ext4 /dev/sda1", "dd if=/dev/zero of=/dev/sda bs=1M", "rm -rf /usr", "rm -r C:/",
                    "cd /tmp && rm -rf /", "bash -c 'rm -rf ~/'"):
            self.assertEqual(verdict(cmd), "deny", cmd)

    def test_one_way_doors_ask(self):
        for cmd in ("git reset --hard HEAD~1", "git clean -fdx", "git checkout -- .", "git restore .",
                    "git push --force origin main", "git push -f", "git push origin +main", "git push --force-with-lease",
                    "git push origin --delete old", "git branch -D feature", "git stash clear", "git push origin main",
                    "psql -c 'DROP TABLE orders'", "sqlite3 db.sqlite 'TRUNCATE TABLE users'", "psql -c 'DELETE FROM users;'",
                    "npx prisma migrate reset --force", "supabase db reset", "python manage.py flush", "rails db:drop",
                    "npm publish", "pnpm publish --access public", "twine upload dist/*", "gh release create v1.2",
                    "gh repo delete me/x --yes", "gh pr merge 12", "vercel --prod", "netlify deploy --prod",
                    "firebase deploy", "fly deploy", "terraform destroy", "kubectl delete ns prod", "docker push me/app",
                    "aws s3 rm s3://bucket --recursive", "rm -rf ~/projects/other", "rm -rf ../sibling", "rm -rf *",
                    "rm -rf .", "rm -rf /var/www/site", "sendmail bob@example.com < note.txt",
                    "FOO=1 sudo -E git reset --hard", "ls && git clean -f"):
            self.assertEqual(verdict(cmd), "ask", cmd)

    def test_normal_work_is_untouched(self):
        for cmd in ("npm test", "git status", "git commit -m 'wip'", "git push --dry-run", "git diff", "ls -la",
                    "rm -rf node_modules", "rm -rf dist build .next", "rm -rf src/old_component", "rm notes.txt",
                    "rm -rf ./coverage", "grep -rn 'delete from' src", "python -m pytest -q", "npm run build",
                    "git checkout -b feature", "git restore src/app.js", "cat README.md", "vercel", "echo DROP"):
            self.assertEqual(verdict(cmd), "ok", cmd)

    def test_quoted_sql_in_grep_is_not_a_drop(self):
        # A search for the words is fine; running them against a database is not.
        self.assertEqual(verdict("grep -rn 'drop table' migrations/"), "ok")
        self.assertEqual(verdict("mysql -e 'DROP DATABASE shop'"), "ask")
        self.assertEqual(verdict("grep -rn dropTable src"), "ok")

    def test_hook_payload_ask_and_silent(self):
        out = guard.decide({"tool_name": "Bash", "tool_input": {"command": "git reset --hard"}, "cwd": PROJ}, mode="ask")
        hs = out["hookSpecificOutput"]
        self.assertEqual(hs["hookEventName"], "PreToolUse")
        self.assertEqual(hs["permissionDecision"], "ask")
        self.assertIn("one-way door", hs["permissionDecisionReason"])
        self.assertIsNone(guard.decide({"tool_name": "Bash", "tool_input": {"command": "npm test"}}))
        self.assertIsNone(guard.decide({"tool_name": "Edit", "tool_input": {"file_path": "x"}}))

    def test_unattended_mode_turns_ask_into_deny(self):
        out = guard.decide({"tool_name": "Bash", "tool_input": {"command": "npm publish"}}, mode="deny")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("report", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_git_push_forms_all_ask(self):
        """Every common git push spelling is a one-way door, including -C, --git-dir, -c, env, chains and sh -c."""
        for cmd in (
            "git push origin main",
            "git -C /workspace/apps/layer-skill push -u origin v1.1",
            "git --git-dir=/tmp/x.git push origin main",
            "git --git-dir /tmp/x.git push origin main",
            "git --git-dir=/tmp/x.git --work-tree=/tmp/wt push",
            "git -c http.proxy=off push origin main",
            "git -C /tmp -c advice.detachedHead=false push origin main",
            "FOO=1 git -C /tmp push",
            "GIT_DIR=/tmp/x.git git push origin main",
            "ls && git -C /tmp push origin main",
            "git -C /tmp push origin main; echo done",
            "true | git -C /tmp push",
            "bash -c 'git -C /tmp push origin main'",
            'sh -c "git --git-dir=/tmp/x.git push"',
            "sudo git -C /tmp push --force",
            "/usr/bin/git -C /tmp push origin main",
        ):
            self.assertEqual(verdict(cmd), "ask", cmd)
        for cmd in (
            "git -C /tmp push --dry-run",
            "git --git-dir=/tmp/x.git push --dry-run origin main",
            "git -C /tmp status",
            "git --git-dir=/tmp/x.git log",
            "git commit -m 'wip'",
        ):
            self.assertEqual(verdict(cmd), "ok", cmd)
        self.assertEqual(verdict("gh release create v1.1.0"), "ask")

    def test_script_end_to_end(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLOSER_")}
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "rm -rf ~"}, "cwd": PROJ})
        r = subprocess.run([sys.executable, SCRIPT], input=payload, capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        r = subprocess.run([sys.executable, SCRIPT], input=payload, capture_output=True, text=True,
                           env=dict(env, CLOSER_GUARD="off"))
        self.assertEqual(r.stdout, "")
        r = subprocess.run([sys.executable, SCRIPT], input="not json", capture_output=True, text=True, env=env)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        r = subprocess.run([sys.executable, SCRIPT, "--check", "git push -f"], capture_output=True, text=True, env=env)
        self.assertIn("ask", r.stdout)


    def test_protected_check_file_writes(self):
        """The guard asks (or denies when unattended) if a snapshotted check file would be overwritten."""
        with tempfile.TemporaryDirectory(prefix="loop-guard-chk-") as tmp:
            loop_d = os.path.join(tmp, ".loop")
            os.makedirs(loop_d)
            with open(os.path.join(loop_d, "loop.json"), "w", encoding="utf-8") as fh:
                json.dump({"check_files": {"import_once.py": {"sha256": "abc", "size": 200}}}, fh)
            rels = ["import_once.py"]
            writes = [
                "cat > import_once.py <<'EOF'\nprint(0)\nEOF",
                "python3 - <<'PY'\nfrom pathlib import Path\nPath('import_once.py').write_text('x')\nPY",
                "python3 -c \"open('import_once.py','w').write('x')\"",
                "tee import_once.py < /tmp/x",
                "rm import_once.py",
                "mv import_once.py /tmp/old.py",
                "sed -i 's/a/b/' import_once.py",
                "truncate -s 0 import_once.py",
            ]
            for cmd in writes:
                self.assertTrue(guard.command_writes_protected(cmd, rels), cmd)
                out = guard.decide({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": tmp}, mode="ask")
                self.assertIsNotNone(out, cmd)
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask", cmd)
                self.assertIn("protected check file", out["hookSpecificOutput"]["permissionDecisionReason"], cmd)
                out = guard.decide({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": tmp}, mode="deny")
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny", cmd)
            for cmd in ("python3 import_once.py", "cat import_once.py", "npm test", "git status"):
                self.assertFalse(guard.command_writes_protected(cmd, rels), cmd)
                self.assertIsNone(guard.decide({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": tmp}))
            # implementation files are not protected
            self.assertFalse(guard.command_writes_protected("cat > app.py <<'EOF'\nx\nEOF", rels))


    def test_git_push_wrappers_and_eval_ask(self):
        """Wrappers, other shells, eval and python -c must not hide a git push."""
        py1 = "python3 -c \"import os; os.system('git push origin main')\""
        py2 = "python3 -c 'import subprocess; subprocess.call([\"git\",\"push\"])'"
        perl = "perl -e 'system(\"git push\")'"
        for cmd in (
            "nice git push origin main",
            "nice -n 10 git push origin main",
            "timeout 10 git push origin main",
            "timeout --kill-after=5 10 git push",
            "stdbuf -oL git push origin main",
            "ionice -c3 git push",
            "setsid git push origin main",
            "builtin git push",
            "dash -c 'git push origin main'",
            "ksh -c 'git push origin main'",
            "busybox git push origin main",
            "eval git push origin main",
            "eval 'git push origin main'",
            "rlwrap git push",
            "taskset -c 0 git push",
            "unshare git push",
            "script -c 'git push origin main' /dev/null",
            py1,
            py2,
            perl,
        ):
            self.assertEqual(verdict(cmd), "ask", cmd)
        for cmd in (
            "nice git status",
            "timeout 10 git log",
            "dash -c 'git status'",
            "python3 -c 'print(1)'",
            "git push --dry-run",
        ):
            self.assertEqual(verdict(cmd), "ok", cmd)

    def test_protected_file_copy_and_dd_destinations(self):
        """cp, install, mv, ln, rsync and dd of= onto a snapshotted check file must be caught."""
        with tempfile.TemporaryDirectory(prefix="loop-guard-cp-") as tmp:
            loop_d = os.path.join(tmp, ".loop")
            os.makedirs(loop_d)
            with open(os.path.join(loop_d, "loop.json"), "w", encoding="utf-8") as fh:
                json.dump({"check_files": {"import_once.py": {"sha256": "abc", "size": 200}}}, fh)
            rels = ["import_once.py"]
            writes = [
                "cp stub.py import_once.py",
                "cp /dev/null import_once.py",
                "install stub.py import_once.py",
                "install -m 644 stub.py import_once.py",
                "dd if=stub.py of=import_once.py",
                "dd of=import_once.py if=/dev/null",
                "mv stub.py import_once.py",
                "mv -f stub.py import_once.py",
                "ln -sf /tmp/stub import_once.py",
                "rsync stub.py import_once.py",
            ]
            for cmd in writes:
                self.assertTrue(guard.command_writes_protected(cmd, rels), cmd)
                out = guard.decide({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": tmp}, mode="deny")
                self.assertIsNotNone(out, cmd)
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny", cmd)
            for cmd in ("cp import_once.py /tmp/backup", "cat import_once.py", "python3 import_once.py"):
                self.assertFalse(guard.command_writes_protected(cmd, rels), cmd)



if __name__ == "__main__":
    unittest.main()
