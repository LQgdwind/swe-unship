import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from sweflip.bulk_review import save
from sweflip.actionlint_diagnostic_semantics_review import (
    NODE, PROPERTY, digest, native_actionlint_diagnostics, review_actionlint_diagnostics,
    review_original_actionlint_diagnostics)


class DiagnosticObservationBinding(unittest.TestCase):
    def fixture(self,root,state):
        out=root/state;out.mkdir()
        material={'test_files':{'tests/test_cli.py':'trusted actual CLI probe'},
            'groups':{'p2p':{'tests':[{'id':NODE}]}}}
        save(out/'result.json',dict(ok=True,state=state,group='p2p',statuses={NODE:'PASSED'},
            test_sha256={n:digest(b.encode()) for n,b in material['test_files'].items()}))
        lineage=dict(payload_identity='actual-probe',image='actual-'+state,action='test',state=state,group='p2p')
        identity=digest(json.dumps([lineage[k] for k in ('payload_identity','image','action','state','group')]).encode())
        lineage['invocation_identity']=identity;save(out/'execution-lineage.json',lineage);save(out/'identity.json',identity)
        properties=[(PROPERTY,json.dumps(dict(category=c,source='literal name@${{ variable }}',kind='action-pinning',message=c+' dynamic expression: pinning cannot be confirmed'))) for c in ('action','workflow')]
        save(out/'capture.json',dict(events=[dict(nodeid=NODE,when='call',outcome='passed',user_properties=properties)]))
        return out,material

    def verdict(self,phases=('round1','round2')):
        return dict(passed=True,evidence_sufficient=True,blockers=[],required_observations=[dict(phase=p,category=c,dynamic_indication=True,pinning_inability_explained=True,workflow_category_distinguished=True) for p in phases for c in ('action','workflow')])

    def test_wrong_invocation_or_current_test_fails(self):
        for issue in ('image','tests'):
            with self.subTest(issue=issue),tempfile.TemporaryDirectory() as d:
                out,material=self.fixture(Path(d),'round1')
                if issue=='image':
                    v=json.loads((out/'execution-lineage.json').read_bytes());v['image']='substituted';save(out/'execution-lineage.json',v)
                else:material['test_files']['tests/test_cli.py']='different probe'
                with self.assertRaises(ValueError):native_actionlint_diagnostics(out,material,'round1')

    def test_other_node_or_missing_category_cannot_supply_messages(self):
        for issue in ('node','category'):
            with self.subTest(issue=issue),tempfile.TemporaryDirectory() as d:
                out,material=self.fixture(Path(d),'round1');v=json.loads((out/'capture.json').read_bytes())
                if issue=='node':v['events'][0]['nodeid']='untrusted::other'
                else:v['events'][0]['user_properties'].pop()
                save(out/'capture.json',v)
                with self.assertRaises(ValueError):native_actionlint_diagnostics(out,material,'round1')

    def test_aggregate_approval_cannot_hide_one_unexplained_diagnostic(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            verdict=self.verdict();verdict['required_observations'][-1]['pinning_inability_explained']=False
            with patch('sweflip.requirements_audit.model_call',return_value=verdict):
                result=review_actionlint_diagnostics(root/'job',{'original_task':'explain unverifiability'},{},material,first,second)
            self.assertFalse(result['passed'])

    def test_cli_messages_cannot_substitute_for_required_api_observations(self):
        with tempfile.TemporaryDirectory() as d:
            out,material=self.fixture(Path(d),'round1')
            material['actionlint_diagnostic_semantics_review']={'routes':['cli','api']}
            with self.assertRaises(ValueError):native_actionlint_diagnostics(out,material,'round1')
            capture=json.loads((out/'capture.json').read_bytes())
            for _,value in list(capture['events'][0]['user_properties']):
                row=json.loads(value);row['route']='api'
                capture['events'][0]['user_properties'].append([PROPERTY,json.dumps(row)])
            save(out/'capture.json',capture)
            result=native_actionlint_diagnostics(out,material,'round1')
            self.assertEqual(len(result['records']),4)

    def test_round1_generated_failures_are_diagnostic_final_is_strict(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            r=json.loads((first/'result.json').read_bytes());r['statuses'][NODE]='ERROR';r['native_infrastructure_errors']=['diagnostic failure'];save(first/'result.json',r);save(first/'capture.json',dict(events=[]))
            with patch('sweflip.requirements_audit.model_call',return_value=self.verdict(('round2',))) as model:
                result=review_actionlint_diagnostics(root/'job',{'original_task':'only original first-round tests'},{},material,first,second,round1_semantics_required=False)
            self.assertTrue(result['passed']);self.assertFalse(model.call_args.args[3]['round1_semantics_required'])
            r=json.loads((second/'result.json').read_bytes());r['statuses'][NODE]='FAILED';save(second/'result.json',r)
            with self.assertRaises(ValueError):review_actionlint_diagnostics(root/'job',{'original_task':'original'},{},material,first,second,round1_semantics_required=False)

    def test_mutable_workflow_category_cannot_be_lost_or_replaced_by_dynamic_capture(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            material['actionlint_diagnostic_semantics_review']={'mutable_denied_categories':True}
            with self.assertRaises(ValueError):native_actionlint_diagnostics(first,material,'round1')
            for folder in [first,second]:
                capture=json.loads((folder/'capture.json').read_bytes())
                for category in ('action','workflow'):
                    capture['events'][0]['user_properties'].append([PROPERTY,json.dumps(dict(
                        scenario='mutable_denied',route='cli',category=category,kind='action-pinning',
                        source='literal mutable version',message='pinning policy: target category'))])
                save(folder/'capture.json',capture)
            verdict=self.verdict()
            verdict['required_observations'] += [dict(phase=p,route='cli',scenario='mutable_denied',
                category=c,workflow_category_distinguished=(c!='workflow'))
                for p in ('round1','round2')for c in ('action','workflow')]
            with patch('sweflip.requirements_audit.model_call',return_value=verdict):
                result=review_actionlint_diagnostics(root/'job',{'original_task':'distinguish categories'},
                    {},material,first,second)
            self.assertFalse(result['passed'])
            for row in verdict['required_observations']:
                if row.get('scenario')=='mutable_denied':row['workflow_category_distinguished']=True
            with patch('sweflip.requirements_audit.model_call',return_value=verdict):
                result=review_actionlint_diagnostics(root/'job',{'original_task':'distinguish categories'},
                    {},material,first,second)
            self.assertTrue(result['passed'])

    def test_original_semantics_remain_scored_in_first_phase(self):
        with tempfile.TemporaryDirectory() as d:
            out,material=self.fixture(Path(d),'round1')
            nodes={c:'github.com/rhysd/actionlint.'+name for c,name in [
                ('action','TestActionPinningDynamicRefMessageContent'),
                ('workflow','TestActionPinningReusableWorkflowDynamicRefMentionsWorkflow')]}
            native=json.loads((out/'result.json').read_bytes());native.update(group='upstream',assertion_repair_policy_sha256='approved',statuses={n:'PASSED'for n in nodes.values()})
            native['executed_assertion_attestation']=dict(phase=1,policy_sha256='approved',verified_after_native_execution=True,effective_source_sha256={'app/rule_action_pinning_test.go':'actual-approved-test'})
            save(out/'result.json',native)
            lineage=json.loads((out/'execution-lineage.json').read_bytes());lineage['group']='upstream'
            identity=digest(json.dumps([lineage[k]for k in ('payload_identity','image','action','state','group')]).encode())
            lineage['invocation_identity']=identity;save(out/'identity.json',identity);save(out/'execution-lineage.json',lineage)
            for category in nodes:save(out/('actionlint-original-meaning-'+category+'.json'),dict(category=category,kind='action-pinning',message='dynamic expression',source='original exact fixture'))
            verdict=dict(passed=False,evidence_sufficient=True,blockers=['bare label'],observations=[dict(category=c,dynamic_indication=True,pinning_inability_explained=False,workflow_category_distinguished=True)for c in nodes])
            with patch('sweflip.requirements_audit.model_call',return_value=verdict):
                result=review_original_actionlint_diagnostics(out/'job',out,material,'round1',{'policy_sha256':'approved','effective_source_sha256':{'1':{'app/rule_action_pinning_test.go':'actual-approved-test'}}})
            self.assertEqual(set(result['statuses'].values()),{'FAILED'})
            self.assertEqual(set(result['native_statuses_before_original_semantic_adjudication'].values()),{'PASSED'})
            self.assertFalse(result['original_actionlint_diagnostic_meaning_review']['new_generated_round1_obligation'])

    def test_effective_remote_dispatch_applies_original_meaning_in_round1(self):
        from sweflip.deepswe_remote import DeepSWERemote
        remote=DeepSWERemote.__new__(DeepSWERemote)
        remote.job=Path('/actual-job');remote.reference_image='actual-solver'
        remote.material={'assertion_repairs':[{'id':'actual'}],
            'actionlint_diagnostic_semantics_review':{'original_scored_capture':True}}
        remote.request={'assertion_repair_approval':{'passed':True}}
        native={'ok':True,'statuses':{'github.com/rhysd/actionlint.'+name:'PASSED'for name in ['TestActionPinningDynamicRefMessageContent','TestActionPinningReusableWorkflowDynamicRefMentionsWorkflow']}}
        with patch('sweflip.new_bench_remote.E2ERemote.execute',return_value=native),patch(
                'sweflip.actionlint_diagnostic_semantics_review.review_original_actionlint_diagnostics',
                return_value={'ok':True,'statuses':{'original':'FAILED'}}) as judge:
            result=remote.execute('test','round1','upstream','solver-upstream')
        self.assertEqual(result['statuses'],{'original':'FAILED'})
        self.assertEqual(judge.call_args.args[3],'round1')
        self.assertEqual(remote.reference_image,'actual-solver')


if __name__=='__main__':unittest.main()
