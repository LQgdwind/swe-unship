"""Publication adapter must retain frozen grading and trusted own-state pairing."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sweflip.bulk_review import save
from sweflip.harbor_support.grade_revised import grade, materialize_pipeline


class RevisedHarborTest(unittest.TestCase):
    def fixture(self, root, kind='e2e'):
        private, output, store = root/'private', root/'output', root/'blobs'
        private.mkdir();store.mkdir()
        save(private/'source.json',dict(id='example',kind=kind))
        save(private/'harbor.json',dict(evaluation_host='cpu'))
        body=b'# frozen native evaluator\n'
        digest=hashlib.sha256(body).hexdigest();(store/digest).write_bytes(body)
        save(private/'pipeline-files.json',{'sweflip/round_revision_export.py':digest})
        archives=[]
        for number in (1,2):
            path=root/f'round{number}.tar'
            with tarfile.open(path,'w') as tf:
                payload=f'own round {number}'.encode();entry=tarfile.TarInfo('code.py')
                entry.size=len(payload);tf.addfile(entry,io.BytesIO(payload))
            path.with_suffix('.tar.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+path.name+'\n')
            archives.append(path)
        return private,output,store,*archives

    def test_all_sources_use_exact_paired_solver_states_and_frozen_entrypoint(self):
        for kind in ('e2e','deepswe','sweeper'):
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as directory:
                private,out,store,first,second=self.fixture(Path(directory),kind)
                commands=[];remote=SimpleNamespace(shell=lambda args:commands.append(args))
                native=dict(phase=2,solver_image='own-r2',reference_installed=False,passed=True,reward=1)
                with patch('sweflip.harbor_support.grade_revised._adapter',return_value=lambda *a:remote), \
                     patch('sweflip.harbor_support.grade_revised.snapshot',side_effect=['own-r1','own-r2']) as snap, \
                     patch('sweflip.harbor_support.grade_revised._entrypoint_call',return_value=native) as call:
                    result=grade(private,2,second,out,previous=first,store=store)
                self.assertEqual(result['reward'],1)
                self.assertEqual([x.args[2] for x in snap.call_args_list],[first,second])
                self.assertEqual(call.call_args.args[:4],(private,2,'own-r2','cpu'))
                self.assertEqual(call.call_args.kwargs['round1_image'],'own-r1')
                self.assertEqual((private/'pipeline/sweflip/round_revision_export.py').read_bytes(),b'# frozen native evaluator\n')
                self.assertEqual(commands,[['docker','image','rm','own-r1'],['docker','image','rm','own-r2']])

    def test_native_semantic_rejection_cannot_be_overridden_by_successful_transport(self):
        with tempfile.TemporaryDirectory() as directory:
            private,out,store,first,second=self.fixture(Path(directory))
            remote=SimpleNamespace(shell=lambda args:None)
            native=dict(phase=2,solver_image='own-r2',reference_installed=False,passed=False,reward=0,
                        semantic_reviews={'gate':{'passed':False}})
            with patch('sweflip.harbor_support.grade_revised._adapter',return_value=lambda *a:remote), \
                 patch('sweflip.harbor_support.grade_revised.snapshot',side_effect=['own-r1','own-r2']), \
                 patch('sweflip.harbor_support.grade_revised._entrypoint_call',return_value=native):
                self.assertEqual(grade(private,2,second,out,previous=first,store=store)['reward'],0)

    def test_round_one_does_not_substitute_a_reference_or_require_previous(self):
        with tempfile.TemporaryDirectory() as directory:
            private,out,store,first,second=self.fixture(Path(directory))
            native=dict(phase=1,solver_image='own-r1',reference_installed=False,passed=True,reward=1)
            with patch('sweflip.harbor_support.grade_revised._adapter',return_value=lambda *a:SimpleNamespace(shell=lambda a:None)), \
                 patch('sweflip.harbor_support.grade_revised.snapshot',return_value='own-r1') as snap, \
                 patch('sweflip.harbor_support.grade_revised._entrypoint_call',return_value=native) as call:
                self.assertEqual(grade(private,1,first,out,store=store)['reward'],1)
            self.assertEqual(snap.call_count,1)
            self.assertIsNone(call.call_args.kwargs['round1_image'])

    def test_missing_or_corrupt_trusted_prior_fails_before_backend_activity(self):
        for missing in (True,False):
            with self.subTest(missing=missing),tempfile.TemporaryDirectory() as directory:
                private,out,store,first,second=self.fixture(Path(directory))
                if missing:first.unlink()
                else:first.write_bytes(b'tampered')
                with patch('sweflip.harbor_support.grade_revised._adapter') as adapter:
                    with self.assertRaisesRegex(RuntimeError,'trusted round-one|corrupt collected'):
                        grade(private,2,second,out,previous=first,store=store)
                adapter.assert_not_called()
                self.assertEqual(json.loads((out/'reward.json').read_text())['reward'],0)

    def test_corrupt_pipeline_and_path_escape_are_rejected(self):
        for corrupt in (True,False):
            with self.subTest(corrupt=corrupt),tempfile.TemporaryDirectory() as directory:
                private,out,store,first,second=self.fixture(Path(directory))
                if corrupt:next(store.iterdir()).write_bytes(b'changed')
                else:save(private/'pipeline-files.json',{'../outside.py':'0'*64})
                with self.assertRaisesRegex(ValueError,'Corrupt frozen|Unsafe frozen'):
                    materialize_pipeline(private,store)

    def test_frozen_grader_failure_still_cleans_both_owned_images(self):
        with tempfile.TemporaryDirectory() as directory:
            private,out,store,first,second=self.fixture(Path(directory));commands=[]
            def cleanup(args):
                commands.append(args)
                if args[-1]=='own-r1':raise RuntimeError('busy first image')
            with patch('sweflip.harbor_support.grade_revised._adapter',return_value=lambda *a:SimpleNamespace(shell=cleanup)), \
                 patch('sweflip.harbor_support.grade_revised.snapshot',side_effect=['own-r1','own-r2']), \
                 patch('sweflip.harbor_support.grade_revised._entrypoint_call',side_effect=RuntimeError('native failure')):
                with self.assertRaisesRegex(RuntimeError,'native failure'):
                    grade(private,2,second,out,previous=first,store=store)
            self.assertEqual([c[-1] for c in commands],['own-r1','own-r2'])
            self.assertEqual(json.loads((out/'reward.json').read_text())['reward'],0)


if __name__=='__main__':unittest.main()
