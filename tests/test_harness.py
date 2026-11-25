import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "evals", "real"))
import harness  # noqa: E402


class HarnessTests(unittest.TestCase):
    def test_redact_hides_secret_like_strings(self):
        fake = "sk_" + "live_" + "abcdefgh12345678"
        out = harness.redact(f"key is {fake} ok")
        self.assertNotIn(fake, out)
        self.assertIn("REDACTED", out)

    def test_bootstrap_gain_brackets_the_true_gain(self):
        per = {f"S{i}": {"none": [4, 8], "closer": [7, 8]} for i in range(10)}
        per["S9"] = {"none": [8, 8], "closer": [6, 8]}
        lo, hi = harness.bootstrap_gain(per, "none", "closer", n=2000)
        gain = 100 * (61 / 80 - 44 / 80)
        self.assertLess(lo, gain)
        self.assertGreater(hi, gain)
        self.assertGreater(lo, 0)

    def test_bootstrap_identical_conditions_is_zero(self):
        per = {f"S{i}": {"none": [3, 8], "closer": [3, 8]} for i in range(5)}
        self.assertEqual(harness.bootstrap_gain(per, "none", "closer", n=500), [0.0, 0.0])


if __name__ == "__main__":
    unittest.main()


class FrozenSkillTest(unittest.TestCase):
    def test_final_version_matches_shipped_skill(self):
        root = os.path.join(os.path.dirname(__file__), "..")
        a = open(os.path.join(root, "skills", "closer", "SKILL.md")).read()
        b = open(os.path.join(root, "evals", "real", "skill-versions", "final.md")).read()
        self.assertEqual(a, b, "the held-out run used skill-versions/final.md; keep SKILL.md identical")
