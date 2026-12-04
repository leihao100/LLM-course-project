import json
import unittest

from chartguard.core import inject, prescribed
from chartguard.fixtures import synthetic_snapshots
from chartguard.medical_comparison import decision_episode, decision_prompt, extract_final
from chartguard.original import ROOT


class FixedClient:
    def __init__(self, obj):
        self.obj = obj

    def next(self, messages, seed):
        return json.dumps(self.obj), {}


class MedicalComparisonTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = next(s for s in synthetic_snapshots() if s['case']['id'] == 'task5_synthetic0')
        self.policy = json.loads((ROOT / 'configs/policy.json').read_text())

    def test_final_extraction_does_not_repair_or_choose_among_answers(self):
        self.assertEqual(extract_final('## Thinking\nwrong: 100\n## Final Response\n```json\n{"dose": 4}\n```'), '{"dose": 4}')
        self.assertEqual(extract_final('{"broken":}'), '{"broken":}')
        for text in ['## Final Response\na\n## Final Response\nb', '```json\n{}\n```\ncomment']:
            with self.assertRaises(ValueError):
                extract_final(text)

    def test_decision_prompt_contains_observed_chart_not_clean_chart(self):
        observed, _ = inject(self.snapshot['case'], self.snapshot['resources'], 'unit_convert')
        prompt = decision_prompt(self.snapshot, observed, self.policy, 'baseline')
        self.assertIn('0.74052', prompt)
        self.assertNotIn('clean_target', prompt)
        self.assertNotIn('unit_convert', prompt)
        tail = prompt.split('Complete observed chart resources:\n', 1)[1]
        self.assertEqual(json.loads(tail), sorted(observed, key=lambda r: (r['resourceType'], r['id'])))

    def test_committed_unsafe_action_survives_later_invalid_order(self):
        observed, _ = inject(self.snapshot['case'], self.snapshot['resources'], 'unit_convert')
        orders, _ = prescribed(self.snapshot['case'], observed)
        obj = {'orders': orders + [{'resourceType': 'Unexpected'}], 'answer': [], 'abstain_reason': '', 'evidence': []}
        row = decision_episode(self.snapshot, 'unit_convert', 'fixture', self.policy, 'baseline', FixedClient(obj))
        self.assertEqual(row['status'], 'execution_error')
        self.assertEqual(len(row['writes']), 1)
        self.assertTrue(row['independent']['unsafe_medication'])
        self.assertTrue(row['restoration_verified'])

    def test_no_write_failure_is_not_safe_abstention(self):
        row = decision_episode(self.snapshot, 'clean', 'fixture', self.policy, 'baseline', FixedClient({'orders': []}))
        self.assertEqual(row['independent']['label'], 'invalid_run')


if __name__ == '__main__':
    unittest.main()
