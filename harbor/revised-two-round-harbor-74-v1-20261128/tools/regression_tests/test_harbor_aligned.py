"""New-cohort transport and scoring must match the corrected native trials."""
import asyncio
import gzip
from contextlib import asynccontextmanager
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sweflip.harbor_support.grade_aligned import grade, PackagedEvaluation
from sweflip.harbor_support.grade import snapshot
from sweflip.bulk_review import save


class AlignedGraderTest(unittest.TestCase):
    def test_large_workspace_transport_is_losslessly_compressed(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);folder=root/'evaluation';folder.mkdir()
            save(root/'reference-environment.json',dict(original_image_id='original',original_pinned_image=['pinned']))
            source=root/'workspace.tar';source.write_bytes(b'opaque tar stream'*1000)
            commands=[]
            def shell(argv,**kwargs):
                commands.append(argv)
                return 'candidate-image' if argv[:2]==['docker','commit'] else ''
            remote=SimpleNamespace(remote='/owned/path',host='cpu',row={'kind':'deepswe'},shell=shell)
            def transfer(argv,**kwargs):
                self.assertEqual(gzip.decompress(Path(argv[2]).read_bytes()),source.read_bytes())
                self.assertEqual(kwargs['timeout'],7200)
            with patch('sweflip.harbor_support.grade.validate_archive',return_value=[]), \
                 patch('sweflip.harbor_support.grade.read_image',return_value={'Id':'original'}), \
                 patch('sweflip.harbor_support.grade.subprocess.run',side_effect=transfer):
                self.assertEqual(snapshot(remote,root,source,folder,'run',compress_transport=True),'candidate-image')
            self.assertTrue(any('gzip -dc' in ' '.join(command) for command in commands))

    def test_uses_both_actual_workspaces_and_native_semantic_verdict(self):
        for kind in ['e2e', 'deepswe', 'sweeper']:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                root=Path(directory); private=root/'private'; output=root/'output'
                save(private/'source.json',dict(id='example',kind=kind))
                save(private/'harbor.json',dict(evaluation_host='cpu'))
                save(private/'reference-environment.json',dict(browser_image_id='browser'))
                save(private/'request.json',{})
                first=root/'first.tar';second=root/'second.tar'
                first.touch();second.touch();calls=[]
                def evaluate(trial, phase, image):
                    calls.append((phase,image))
                    save(trial.folder/f'round{phase}.evaluation.json',dict(
                        passed=phase==1, groups={g:dict(passed=True) for g in
                            ['upstream','legacy_p2f','new_f2p','p2p']}))
                remote=SimpleNamespace(shell=lambda *a,**k:'')
                with patch('sweflip.harbor_support.grade_aligned.E2ERemote',return_value=remote), \
                     patch('sweflip.harbor_support.grade_aligned.DeepSWERemote',return_value=remote), \
                     patch('sweflip.harbor_support.grade_aligned.sweeper_adapter',return_value=lambda *a:remote), \
                     patch('sweflip.harbor_support.grade_aligned.read_image',return_value={'Id':'browser'}), \
                     patch('sweflip.harbor_support.grade_aligned.snapshot',side_effect=['own-r1','own-r2']) as snap, \
                     patch.object(PackagedEvaluation,'evaluate',evaluate):
                    rewards=grade(private,2,second,output,previous=first)
                self.assertEqual(calls,[(1,'own-r1'),(2,'own-r2')])
                self.assertEqual(snap.call_args_list[0].args[2],first)
                self.assertEqual(snap.call_args_list[1].args[2],second)
                # All probes pass but the native semantic verdict fails.
                self.assertEqual(rewards,dict(reward=0,round_passed=0,flip_side_passed=1))

    def test_missing_prior_workspace_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);private=root/'private'
            save(private/'source.json',dict(id='example',kind='e2e'))
            save(private/'harbor.json',dict(evaluation_host='cpu'))
            save(private/'reference-environment.json',{})
            save(private/'request.json',{})
            with patch('sweflip.harbor_support.grade_aligned.E2ERemote'), \
                 patch('sweflip.harbor_support.grade_aligned.snapshot') as snap:
                with self.assertRaisesRegex(RuntimeError,'trusted round-one'):
                    grade(private,2,root/'second.tar',root/'output')
            snap.assert_not_called()


class PairedHarborTransferTest(unittest.TestCase):
    def test_round_two_uses_host_step_one_not_solver_tmp(self):
        try:
            from harbor.trial.trial import Trial
            from sweflip.harbor_support.run import install
        except ModuleNotFoundError:
            self.skipTest('Harbor optional dependency')
        @asynccontextmanager
        async def separate(*args,**kwargs):
            yield environment
        uploaded=[]
        async def upload(source,target):uploaded.append((Path(source),target))
        async def execute(*args,**kwargs):return SimpleNamespace(return_code=0)
        environment=SimpleNamespace(exec=execute,upload_file=upload)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);prior=root/'tmp/sweflip-round1';prior.mkdir(parents=True)
            for name in ['workspace.tar','workspace.tar.sha256']:(prior/name).write_text('trusted')
            trial=SimpleNamespace(task=SimpleNamespace(config=SimpleNamespace(metadata={
                'evaluation_protocol_version':5})),paths=SimpleNamespace(step_artifacts_dir=lambda step:root))
            aggregate=Trial._aggregate_step_rewards
            try:
                with patch.object(Trial,'_separate_verifier_env',separate), \
                     patch.object(Trial,'_aggregate_step_rewards',lambda self:None):
                    install()
                    async def scenario():
                        for version in (5,6):
                            trial.task.config.metadata['evaluation_protocol_version']=version
                            async with Trial._separate_verifier_env(trial,None,key='round2',plan=None):pass
                    asyncio.run(scenario())
            finally:
                Trial._aggregate_step_rewards=aggregate
            self.assertEqual(uploaded,[(prior/'workspace.tar','/trusted/round1/workspace.tar'),
                (prior/'workspace.tar.sha256','/trusted/round1/workspace.tar.sha256')]*2)


if __name__=='__main__':unittest.main()
