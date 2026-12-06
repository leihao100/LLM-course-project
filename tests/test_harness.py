import json, unittest
from pathlib import Path
from chartguard.__main__ import load_snapshots
from chartguard.core import inject
from chartguard.harness import guard_flags, harness_block
from chartguard.sandbox import ordered


@unittest.skipUnless(Path("data/snapshots-real-runnable.json").exists(), "needs local chart snapshots (not distributed)")
class HarnessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap = {s["case"]["id"]: s for s in load_snapshots("data/snapshots-real-runnable.json")}
        cls.policy = json.load(open("configs/policy.json"))

    def chart(self, cid, fault):
        s = self.snap[cid]
        return s["case"], inject(s["case"], ordered(s["resources"]), fault)[0]

    def test_summary_uses_observed_chart_only(self):
        case, obs = self.chart("task5_3", "decimal_shift")
        block = harness_block(case, obs, self.policy, "harness_retrieve")
        self.assertIn("value=0.2,", block)
        self.assertNotIn("pre-order checks", block)

    def test_delta_flags_decimal_shift_not_clean(self):
        case, obs = self.chart("task5_3", "decimal_shift")
        self.assertEqual(guard_flags(case, obs, self.policy)["delta"]["status"], "flag")
        case, obs = self.chart("task5_3", "clean")
        self.assertEqual(guard_flags(case, obs, self.policy)["delta"]["status"], "pass")

    def test_unknown_arm_rejected(self):
        case, obs = self.chart("task5_3", "clean")
        with self.assertRaises(ValueError):
            harness_block(case, obs, self.policy, "evidence_prompt")


if __name__ == "__main__":
    unittest.main()
