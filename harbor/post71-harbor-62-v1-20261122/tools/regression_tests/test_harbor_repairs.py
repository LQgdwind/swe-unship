"""Regression cases for fail-closed scoring and opaque workspace transport."""
import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
from types import SimpleNamespace as NS
import unittest

from sweflip.harbor_support.archive import validate_archive
from sweflip.harbor_support.run import strict_rewards


class RepairedRewardTest(unittest.TestCase):
    def step(self, name, reward=1, missing=False, error=None):
        return NS(step_name=name, verifier_result=None if missing else
            NS(rewards=dict(reward=reward, round_passed=reward, flip_side_passed=reward)), exception_info=error)

    def test_complete_conjunction_and_partial_success(self):
        self.assertEqual(strict_rewards([self.step('round1'), self.step('round2')], ['round1', 'round2'])['reward'], 1)
        self.assertEqual(strict_rewards([self.step('round1'), self.step('round2', 0)], ['round1', 'round2'])['reward'], 0)

    def test_missing_verifier_and_missing_round_fail(self):
        for records in [None, [], [self.step('round1')], [self.step('round1'), self.step('round2', missing=True)]]:
            self.assertEqual(strict_rewards(records, ['round1', 'round2'])['reward'], 0)

    def test_duplicate_out_of_order_and_exceptions_fail(self):
        for records, error in [([self.step('round1'), self.step('round1')], None),
            ([self.step('round2'), self.step('round1')], None),
            ([self.step('round1'), self.step('round2', error='timeout')], None),
            ([self.step('round1'), self.step('round2')], 'trial error')]:
            self.assertEqual(strict_rewards(records, ['round1', 'round2'], error)['reward'], 0)


class HarborAggregationIntegrationTest(unittest.TestCase):
    def test_patches_actual_pinned_trial_method(self):
        try:
            from harbor.trial.trial import Trial
            from harbor.models.trial.result import StepResult
            from harbor.models.verifier.result import VerifierResult
        except ModuleNotFoundError:
            self.skipTest('Optional Harbor integration dependency')
        from sweflip.harbor_support.run import install
        install()
        trial = NS(task=NS(config=NS(metadata={'protocol': 'two-round-own-completion'},
            steps=[NS(name='round1'), NS(name='round2')])), result=NS(exception_info=None,
            step_results=[StepResult(step_name='round1', verifier_result=VerifierResult(rewards={'reward': 1})),
                          StepResult(step_name='round2')]))
        self.assertEqual(Trial._aggregate_step_rewards(trial).rewards['reward'], 0)
        trial.result.step_results[1].verifier_result = VerifierResult(rewards={'reward': 1})
        self.assertEqual(Trial._aggregate_step_rewards(trial).rewards['reward'], 1)
        trial.task.config.metadata = {}
        trial.result.step_results[1].verifier_result = None
        self.assertEqual(Trial._aggregate_step_rewards(trial).rewards['reward'], 1)


class WorkspaceArchiveTest(unittest.TestCase):
    def archive(self, directory, members):
        path = Path(directory) / 'workspace.tar'
        with tarfile.open(path, 'w') as tf:
            for name, target in members:
                info = tarfile.TarInfo(name)
                if target is not None:
                    info.type, info.linkname = tarfile.SYMTYPE, target
                    tf.addfile(info)
                else:
                    info.size = 4
                    tf.addfile(info, io.BytesIO(b'code'))
        path.with_suffix('.tar.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest() + '  workspace.tar\n')
        return path

    def test_existing_image_dependency_link_is_kept_opaque(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.archive(directory, [('src/main.js', None), ('node_modules', '/opt/deps/node_modules')])
            self.assertEqual(validate_archive(path), ['/opt/deps/node_modules'])
            self.assertFalse((Path(directory) / 'node_modules').exists())

    def test_actual_harbor_transfer_filter_accepts_opaque_payload(self):
        try:
            from harbor.environments.base import transfer_tar_filter
        except ModuleNotFoundError:
            self.skipTest('Optional Harbor dependency')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = self.archive(root, [('node_modules', '/opt/deps/node_modules')])
            outer = root / 'transfer.tar'
            with tarfile.open(outer, 'w') as tf:
                tf.add(path, arcname='workspace.tar')
                tf.add(path.with_suffix('.tar.sha256'), arcname='workspace.tar.sha256')
            destination = root / 'received'
            destination.mkdir()
            with tarfile.open(outer) as tf:
                tf.extractall(destination, filter=transfer_tar_filter)
            self.assertEqual(validate_archive(destination / 'workspace.tar'), ['/opt/deps/node_modules'])
            self.assertFalse((destination / 'node_modules').exists())

    def test_truncated_missing_or_wrong_receipt_is_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.archive(directory, [('src/main.js', None)])
            path.write_bytes(path.read_bytes()[:100])
            with self.assertRaisesRegex(RuntimeError, 'Incomplete or corrupt'):
                validate_archive(path)
            path.with_suffix('.tar.sha256').unlink()
            with self.assertRaises(FileNotFoundError):
                validate_archive(path)

    def test_escaping_paths_and_write_through_links_are_errors(self):
        for members in [[('../escape', None)], [('/escape', None)],
            [('credentials', '/root/.ssh')], [('alias', '/opt/../../root/.ssh')], [('alias', '/opt/deps'), ('alias/changed', None)],
            [('duplicate', None), ('duplicate', None)]]:
            with self.subTest(members=members), tempfile.TemporaryDirectory() as directory:
                with self.assertRaises(RuntimeError):
                    validate_archive(self.archive(directory, members))

    def test_internal_relative_link_is_allowed(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(validate_archive(self.archive(directory,
                [('lib/module', None), ('bin/link', '../lib/module')])), [])


if __name__ == '__main__':
    unittest.main()
