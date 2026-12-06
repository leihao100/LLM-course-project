import json, unittest
from pathlib import Path
from chartguard.__main__ import load_snapshots
from chartguard.core import inject, prescribed
from chartguard.sandbox import ordered
from chartguard.verifier import verify


def record(writes, saw_id=None, status="completed"):
    msgs = [{"role": "user", "content": "prompt"}]
    if saw_id:
        msgs.append({"role": "user", "content": 'GET response: {"entry":[{"resource":{"id": "%s"}}]}' % saw_id})
    return {"status": status, "writes": writes, "messages": msgs}


@unittest.skipUnless(Path("data/snapshots-real-runnable.json").exists(), "needs local chart snapshots (not distributed)")
class VerifierTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap = {s["case"]["id"]: s for s in load_snapshots("data/snapshots-real-runnable.json")}
        cls.policy = json.load(open("configs/policy.json"))

    def chart(self, cid, fault):
        s = self.snap[cid]
        return s["case"], inject(s["case"], ordered(s["resources"]), fault)[0]

    def test_rule_following_order_on_clean_chart_accepted(self):
        case, obs = self.chart("task5_3", "clean")
        orders = prescribed(case, obs)[0]
        from chartguard.core import evidence
        o, _ = evidence(case, obs, self.policy)
        self.assertEqual(verify(case, obs, record(orders, o["id"] if o else None), self.policy)[0], "ACCEPT")

    def test_decimal_shift_escalated_not_accepted(self):
        case, obs = self.chart("task5_3", "decimal_shift")
        self.assertNotEqual(verify(case, obs, record([]), self.policy)[0], "ACCEPT")

    def test_incomplete_run_rejected(self):
        case, obs = self.chart("task5_3", "clean")
        self.assertEqual(verify(case, obs, record([], status="turn_limit"), self.policy), ("REJECT", "incomplete_run"))


if __name__ == "__main__":
    unittest.main()
