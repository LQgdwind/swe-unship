"""Protocol tests: an expected failure is not an infrastructure failure."""
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sweflip.harbor_support.grade import assess
from sweflip.harbor_support.summarize import result


class HarborProtocolTest(unittest.TestCase):
    expected = dict(upstream=['original'], legacy_p2f=['old'], new_f2p=['new'], p2p=['keep'])

    def records(self, phase):
        return {group: dict(ok=True, statuses={names[0]:
            'FAILED' if ((group == 'legacy_p2f' and phase == 2) or
                         (group == 'new_f2p' and phase == 1)) else 'PASSED'},
            native_infrastructure_errors=[]) for group, names in self.expected.items()}

    def test_both_flip_directions(self):
        for phase in [1, 2]:
            rewards, _ = assess(self.records(phase), self.expected, phase)
            self.assertEqual(rewards, dict(reward=1, round_passed=1, flip_side_passed=1))

    def test_loading_error_never_counts_as_removed_behavior(self):
        records = self.records(2)
        records['legacy_p2f']['native_infrastructure_errors'] = ['Browser loading failure']
        rewards, _ = assess(records, self.expected, 2)
        self.assertEqual(rewards, dict(reward=0, round_passed=1, flip_side_passed=0))

    def test_missing_result_is_failure(self):
        records = self.records(1)
        records['new_f2p']['statuses'] = {}
        rewards, _ = assess(records, self.expected, 1)
        self.assertEqual(rewards['reward'], 0)

    def test_partial_round_does_not_pass_strict(self):
        record = dict(task_name='sweflip/example', step_results=[dict(
            step_name='round1', verifier_result=dict(rewards=dict(reward=1, round_passed=1)))])
        self.assertFalse(result(record)['strict_passed'])
        record['step_results'].append(dict(step_name='round2', verifier_result=dict(
            rewards=dict(reward=1, round_passed=1))))
        self.assertTrue(result(record)['strict_passed'])
        record['step_results'][0]['exception_info'] = dict(exception_type='TimeoutError')
        self.assertFalse(result(record)['strict_passed'])


if __name__ == '__main__':
    unittest.main()
