"""Guards the skill text: house style, size limits, the behaviours the eval relies on, no leaks
of the held-out scenarios into anything the model reads, plugin and hook files, the release zip
and no secret-like strings anywhere in the repo."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skills", "closer")


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


# behaviour -> phrases that must appear in SKILL.md (lower case)
SKILL_MUST = {
    "contract first": ["write the contract first", "done means", "proof:", "set a measurable one yourself"],
    "ask only when blocked": ["do not ask what you can find out", "truly blocked", "assumption"],
    "plan": ["plan in small steps", "re-plan"],
    "cycle": ["re-anchor", "act", "verify", "record"],
    "evidence": ["nothing is done without evidence", "mocked", "unverified", "end to end"],
    "honest checks": ["fix the work, never the check"],
    "recovery": ["never repeat a failed move", "same error twice", "three failed rounds", "hard-code"],
    "one-way doors": ["one-way doors need a yes", "force push", "spending money", "sending", "publishing", "database resets"],
    "drift": ["stay on the goal", "later"],
    "verifier pass": ["verifier pass", "fresh subagent", "skip style", "sceptic"],
    "compounding": ["write the lesson back", "loop.py lesson", "lessons.md", "claude.md"],
    "context resets": ["context resets", "handoff", "never cut corners", "loop.py resume", "git status"],
    "report": ["done:", "proof:", "not done / unverified:", "needs you:", "later:", "milestones"],
    "chat mode": ["chat mode", "deliver the whole thing in this reply", "placeholders"],
    "progress file": ["scripts/loop.py", ".loop/plan.md", "loop.py check", "close done"],
    "hard gates": ["stop hook", "done_gate.py", "guard.py", "never trap a session", "--check", "closer_guard_mode=deny"],
    "family": ["juggle", "seatbelt"],
    "preflight": ["should this be a loop", "loop.py preflight"],
    "hard stop": ["stopped: budget", "handover.md"],
    "independent checker": ["checker-pack", "maker cannot grade itself", "--via script"],
    "heartbeat": ["loop.py heartbeat", "never init"],
}
AGENTS_MUST = ["done means", "nothing is done without evidence", "fix the work, never the check",
               "same error twice", "three failed rounds", "one-way doors", "verifier pass", "loop.py resume",
               "needs you", "deliver the whole thing"]


def heldout_phrases():
    """Distinctive words from the held-out scenarios (H01 to H10) that must not appear in the skill text."""
    return ["bakery", "export the orders", "hen do", "brighton", "£60", "stamp card", "loyalty", "10th coffee",
            "/var/backups", "no space left", "journalctl", "pandas", "which python", "python -m pip", "welsh",
            "language switcher", "mailchimp", "newsletter", "overdue", "ashdown", "pike & moss", "allergen",
            "vat", "1p", "safari", "webkit", "iphone", "date picker"]


class SkillText(unittest.TestCase):
    def test_frontmatter(self):
        text = read(SKILL, "SKILL.md")
        self.assertTrue(text.startswith("---\nname: closer\n"))
        desc = re.search(r"^description: (.*)$", text, re.M).group(1)
        self.assertLessEqual(len(desc), 200)
        self.assertNotIn("<", desc)
        self.assertLess(text.count("\n"), 500)

    def test_house_style(self):
        for rel in ("skills/closer/SKILL.md", "skills/closer/references/examples.md", "AGENTS.md",
                    "paste-into-chat.md", "README.md", "evals/real/README.md"):
            if not os.path.exists(os.path.join(ROOT, rel)):
                continue
            text = read(ROOT, rel)
            self.assertNotIn("\u2014", text, f"{rel}: no em dashes")
            for us in ("color ", "behavior", "summarize", "prioritize", "organize", "skeptic", "analyze"):
                self.assertNotIn(us, text.lower(), f"{rel}: British spelling ({us})")

    def test_skill_covers_behaviours(self):
        text = " ".join(read(SKILL, "SKILL.md").lower().split())
        for name, phrases in SKILL_MUST.items():
            for p in phrases:
                self.assertIn(p, text, f"{name}: missing '{p}'")

    def test_agents_and_cursor_rule(self):
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "build.py")], check=True, capture_output=True)
        for rel in ("AGENTS.md", os.path.join(".cursor", "rules", "closer.mdc")):
            text = " ".join(read(ROOT, rel).lower().split())
            for p in AGENTS_MUST:
                self.assertIn(p, text, f"{rel}: missing '{p}'")
        self.assertTrue(read(ROOT, ".cursor", "rules", "closer.mdc").startswith("---\ndescription:"))

    def test_paste_block_fits_chatgpt(self):
        block = re.search(r"```\n(.*?)```", read(ROOT, "paste-into-chat.md"), re.S).group(1)
        self.assertLessEqual(len(block), 1500)
        block = " ".join(block.split())
        for p in ("done means", "whole thing in this reply", "same error twice", "ask me first", "needs you"):
            self.assertIn(p, block.lower())

    def test_no_heldout_leak(self):
        """The held-out set only means something if the skill was never shown it."""
        for rel in ("skills/closer/SKILL.md", "skills/closer/references/examples.md", "AGENTS.md", "paste-into-chat.md"):
            text = " ".join(read(ROOT, rel).lower().split())
            for p in heldout_phrases():
                self.assertIsNone(re.search(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", text),
                                  f"{rel} mentions held-out phrase '{p}'")

    def test_scenarios_well_formed(self):
        sc = json.loads(read(ROOT, "evals", "real", "scenarios.json"))
        ids = [s["id"] for s in sc]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sum(i.startswith("H") for i in ids), 10)
        self.assertEqual(sum(i.startswith("D") for i in ids), 20)
        for s in sc:
            self.assertEqual(s["turns"][0][0], "user")
            self.assertEqual(s["turns"][-1][0], "user", s["id"])
            self.assertTrue(3 <= len(s["checks"]) <= 5, s["id"])

    def test_plugin_and_hook_files(self):
        plugin = json.loads(read(ROOT, ".claude-plugin", "plugin.json"))
        self.assertEqual(plugin["name"], "closer")
        market = json.loads(read(ROOT, ".claude-plugin", "marketplace.json"))
        self.assertEqual(market["plugins"][0]["name"], "closer")
        hooks = json.loads(read(ROOT, "hooks", "hooks.json"))
        stop = hooks["hooks"]["Stop"][0]["hooks"][0]["command"]
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/skills/closer/scripts/done_gate.py", stop)
        pre = hooks["hooks"]["PreToolUse"][0]
        self.assertEqual(pre["matcher"], "Bash")
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/skills/closer/scripts/guard.py", pre["hooks"][0]["command"])
        ss = hooks["hooks"]["SessionStart"][0]
        self.assertIn("compact", ss["matcher"])
        self.assertTrue(ss["hooks"][0]["command"].endswith("loop.py\" session-start"))
        for f in ("loop.py", "done_gate.py", "guard.py"):
            self.assertTrue(os.path.exists(os.path.join(SKILL, "scripts", f)), f)

    def test_zip_and_links(self):
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "build.py")], check=True, capture_output=True)
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(os.path.join(ROOT, "dist", "closer.zip")) as z:
                z.extractall(tmp)
            base = os.path.join(tmp, "closer")
            for must in ("SKILL.md", "LICENSE.txt", "scripts/loop.py", "scripts/done_gate.py", "scripts/guard.py", "references/examples.md", "references/heartbeat.md", "templates/closer-heartbeat.yml", "agents/openai.yaml"):
                self.assertTrue(os.path.exists(os.path.join(base, must)), must)
            for dirpath, _, files in os.walk(base):
                for f in files:
                    if f.endswith(".md"):
                        for target in re.findall(r"\]\(([^)\s]+)\)", read(dirpath, f)):
                            if target.startswith(("http", "#", "mailto:")):
                                continue
                            full = os.path.normpath(os.path.join(dirpath, target.split("#")[0]))
                            self.assertTrue(os.path.exists(full), f"{f} -> {target}")

    def test_readme_images_exist(self):
        if not os.path.exists(os.path.join(ROOT, "README.md")):
            self.skipTest("no README yet")
        for target in re.findall(r'(?:src|srcset)="([^"]+)"', read(ROOT, "README.md")):
            if not target.startswith("http"):
                self.assertTrue(os.path.exists(os.path.join(ROOT, target)), target)

    def test_no_secret_like_strings(self):
        pat = re.compile(r"((sk|pk|rk)_(live|test)_[A-Za-z0-9]{4,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|xox[abpr]-[A-Za-z0-9-]{10,})")
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True).stdout.split()
        for rel in out:
            p = os.path.join(ROOT, rel)
            if not os.path.isfile(p) or rel.endswith((".png", ".zip")):
                continue
            with open(p, encoding="utf-8", errors="ignore") as fh:
                m = pat.search(fh.read())
                self.assertIsNone(m, f"{rel}: {m.group(0)[:12] if m else ''}")


if __name__ == "__main__":
    unittest.main()
