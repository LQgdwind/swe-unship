import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch

from sweflip.new_bench_trial import NewBenchTrial
from sweflip.two_round_trial import save


class NewBenchTrialTests(unittest.TestCase):
    def test_grading_uses_evaluation_runtime_and_exact_solver_snapshot(self):
        with TemporaryDirectory() as directory:
            trial=object.__new__(NewBenchTrial)
            trial.folder=Path(directory);trial.remote_root='/trial';trial.product='product'
            trial.alias='model';trial.task='task'
            trial.environment={'original_image_id':'official-evaluation-runtime',
                               'original_pinned_image':['official@digest']}
            trial.ensure_image=Mock();calls=[]
            def shell(argv,**kwargs):
                calls.append(argv)
                return Mock(stdout='frozen-evaluation-image' if argv[:2]==['docker','commit'] else '')
            trial.shell=shell
            self.assertEqual(trial.sweeper_evaluation_image(1,'actual-solver-snapshot'),'frozen-evaluation-image')
            create=next(c for c in calls if c[:2]==['docker','create'])
            self.assertIn('actual-solver-snapshot',create)
            run=next(c for c in calls if c[:2]==['docker','run'])
            self.assertIn('official-evaluation-runtime',run)
            self.assertIn(['docker','cp','product-eval-source-1:/workspace/product/.','/trial/round1-evaluation-source/'],calls)
            self.assertFalse(any('reference' in ' '.join(c) for c in calls))
            count=len(calls)
            self.assertEqual(trial.sweeper_evaluation_image(1,'actual-solver-snapshot'),'frozen-evaluation-image')
            self.assertEqual(len(calls),count)

    def test_truncated_tool_is_reported_without_execution_or_losing_original(self):
        from sweflip.two_round_trial import tool_arguments_for_receipt
        trial=object.__new__(NewBenchTrial);trial.shell=Mock()
        call={'name':'run_shell','arguments':'{"command":"truncated'}
        self.assertEqual(trial.tool(call)['exit_code'],2)
        trial.shell.assert_not_called()
        self.assertEqual(tool_arguments_for_receipt(call),{'invalid_arguments':call['arguments']})

    def test_long_pending_tool_uses_stdin_without_altering_script(self):
        import shlex
        trial=object.__new__(NewBenchTrial)
        trial.ssh=['ssh','-n','-T','host']
        argv=['docker','exec','solver','bash','-c',"printf '%s' '"+'x'*40000+"' " + '# literal $() `text`']
        with patch('sweflip.new_bench_trial.subprocess.run',return_value=Mock(returncode=0)) as run:
            trial.shell(argv)
        self.assertEqual(run.call_args.args[0],['ssh','-T','host','bash -s'])
        self.assertEqual(run.call_args.kwargs['input'],'exec '+shlex.join(argv)+'\n')

    def test_stopped_container_preserves_pending_tool_without_more_inference(self):
        with TemporaryDirectory() as directory:
            trial=object.__new__(NewBenchTrial)
            call={'type':'function_call','name':'run_shell','call_id':'pending-command',
                  'arguments':json.dumps({'command':'git status --short','timeout_seconds':30})}
            trial.folder=Path(directory);trial.workspace='/app';trial.container='solver'
            trial.state={'rounds':{'1':{'prompted':True,'calls':1}},'call_count':1,
                         'history':[call],'pending_tools':[call]}
            trial.checkpoint=Mock();trial.request_model=Mock()
            trial.shell=Mock(return_value=Mock(returncode=1,stdout='',
                stderr='Error response from daemon: container abc is not running\n'))
            with self.assertRaisesRegex(RuntimeError,'Solver container unavailable'):
                trial.solve(1)
            trial.request_model.assert_not_called()
            self.assertEqual(trial.state['pending_tools'],[call])
            self.assertEqual(trial.state['history'],[call])
            self.assertEqual(trial.state['rounds']['1']['calls'],1)
            self.assertFalse((trial.folder/'tools/pending-command.json').exists())

    def test_application_failure_stays_visible_to_solver(self):
        trial=object.__new__(NewBenchTrial);trial.workspace='/app';trial.container='solver'
        trial.shell=Mock(return_value=Mock(returncode=2,stdout='',stderr='invalid configuration\n'))
        result=trial.tool({'name':'run_shell','arguments':json.dumps({'command':'app','timeout_seconds':30})})
        self.assertEqual(result['exit_code'],2)
        self.assertIn('invalid configuration',result['output'])

    def test_sweeper_snapshot_copies_solver_workspace_including_deletions(self):
        with TemporaryDirectory() as directory:
            trial=object.__new__(NewBenchTrial)
            trial.folder=Path(directory)
            trial.state={'rounds':{'2':{}}}
            trial.alias='astra-high';trial.task='sweeper-test';trial.kind='sweeper'
            trial.campaign='sweeper-snapshot-test'
            trial.remote_root='/private-trial';trial.product='isolated-product'
            trial.environment={'prediction_image_id':'original-image'}
            trial.checkpoint=Mock()
            calls=[]
            def shell(argv,**kwargs):
                calls.append(argv)
                return Mock(stdout='sha256:solver' if argv[:2]==['docker','commit'] else '')
            trial.shell=shell
            self.assertEqual(trial.snapshot(2),'sha256:solver')
            self.assertIn(['docker','cp','isolated-product:/workspace/product/.','/private-trial/round2-source/'],calls)
            clear=next(i for i,c in enumerate(calls) if '-exec rm -rf' in ' '.join(c))
            copy=next(i for i,c in enumerate(calls) if c[:2]==['docker','cp'] and c[-1]=='isolated-product-snapshot-2:/workspace/product')
            self.assertLess(clear,copy)
            self.assertFalse(any('reference' in ' '.join(c) for c in calls))

    def test_evaluation_strips_reference_edits_and_retires_only_approved_upstream(self):
        with TemporaryDirectory() as directory:
            trial=object.__new__(NewBenchTrial)
            trial.folder=Path(directory)/'trial';trial.private=Path(directory)/'construction'
            trial.private.mkdir();trial.folder.mkdir()
            trial.state={'rounds':{'2':{}}};trial.request={};trial.environment={'original_image_id':'frozen-original'}
            trial.host='host';trial.row={'id':'e2e-test'};trial.kind='e2e'
            trial.campaign='campaign';trial.alias='kimi';trial.task='e2e-test'
            trial.checkpoint=Mock()
            groups={g:{'tests':[{'id':g+'-case'}]} for g in ['legacy_p2f','new_f2p','p2p']}
            material=dict(groups=groups,reference_edits=[{'path':'solution.py','old':'a','new':'b'}],
                          reference_create_files={'answer.py':'secret'},reference_delete_files=['old.py'])
            save(trial.private/'material.json',material)
            save(trial.private/'baseline.json',{'runs':{'round1':{'statuses':{'keep':'PASSED','retire':'PASSED'}}}})
            save(trial.private/'validated-review.json',{'retired_upstream':['retire']})
            remote=Mock()
            remote.request={}
            def execute(action,state,group,label):
                statuses={'keep':'PASSED','retire':'FAILED'} if group=='upstream' else {
                    group+'-case':'FAILED' if group=='legacy_p2f' else 'PASSED'}
                return dict(ok=True,statuses=statuses,native_infrastructure_errors=[])
            remote.execute.side_effect=execute
            with patch('sweflip.new_bench_trial.E2ERemote',return_value=remote):
                trial.evaluate(2,'solver-image')
            synced=remote.sync.call_args.args[0]
            self.assertEqual(synced['reference_edits'],[])
            self.assertEqual(synced['reference_create_files'],{})
            self.assertEqual(synced['reference_delete_files'],[])
            remote.prepare_reference.assert_not_called()
            self.assertTrue(trial.state['rounds']['2']['passed'])
            self.assertEqual(remote.reference_image,'solver-image')
            report=json.loads((trial.folder/'round2.evaluation.json').read_text())
            self.assertEqual(report['groups']['upstream']['expected'],1)
            self.assertTrue(report['groups']['legacy_p2f']['passed'])


class DeepSWESolverBoundary(unittest.TestCase):
    def test_deepswe_grades_only_solver_image_and_never_prepares_reference(self):
        with TemporaryDirectory() as directory:
            trial=object.__new__(NewBenchTrial)
            trial.folder=Path(directory)/'trial';trial.private=Path(directory)/'construction'
            trial.private.mkdir();trial.folder.mkdir()
            trial.state={'rounds':{'2':{}}};trial.request={};trial.environment={'original_image_id':'frozen-original'}
            trial.host='host';trial.row={'id':'deepswe-test'};trial.kind='deepswe'
            trial.campaign='serial-five';trial.alias='astra-high';trial.task='deepswe-test'
            trial.checkpoint=Mock()
            material=dict(groups={g:{'tests':[{'id':g+'-case'}]}
                for g in ['legacy_p2f','new_f2p','p2p']},
                reference_edits=[dict(path='production.py',old='old',new='gold')],
                reference_create_files={'secret.py':'gold'},reference_delete_files=['old.py'])
            save(trial.private/'material.json',material)
            save(trial.private/'baseline.json',{'runs':{'round1':{'statuses':{'keep':'PASSED','retire':'PASSED'}}}})
            save(trial.private/'validated-review.json',{'retired_upstream':['retire']})
            remote=Mock();remote.request={}
            def execute(action,state,group,label):
                outcomes={'keep':'PASSED','retire':'FAILED'} if group=='upstream' else {
                    group+'-case':'FAILED' if group=='legacy_p2f' else 'PASSED'}
                return dict(ok=True,statuses=outcomes,native_infrastructure_errors=[])
            remote.execute.side_effect=execute
            with patch('sweflip.new_bench_trial.DeepSWERemote',return_value=remote):
                trial.evaluate(2,'own-second-round-image')
            self.assertEqual(remote.reference_image,'own-second-round-image')
            remote.prepare_reference.assert_not_called()
            remote.original_image.assert_not_called()
            self.assertEqual(remote.sync.call_args.args[0]['reference_edits'],[])
            self.assertNotIn('trial_probe_setup_follow_official_driver',remote.request)
            self.assertTrue(trial.state['rounds']['2']['passed'])

    def test_deepswe_snapshots_solver_container_without_browser_source_replacement(self):
        with TemporaryDirectory() as directory:
            trial=object.__new__(NewBenchTrial)
            trial.kind='deepswe';trial.state={'rounds':{'1':{}}}
            trial.campaign='serial-five';trial.alias='astra-high';trial.task='deepswe-test'
            trial.container='actual-solver';trial.checkpoint=Mock()
            trial.shell=Mock(return_value=Mock(stdout='sha256:solver'))
            self.assertEqual(trial.snapshot(1),'sha256:solver')
            command=trial.shell.call_args.args[0]
            self.assertEqual(command[:3],['docker','commit','actual-solver'])
            self.assertEqual(trial.shell.call_count,1)


if __name__=='__main__':unittest.main()
