import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sweflip.invoke_call_semantics_review import (POLICY, digest, collect_invoke_call_source,
    native_invoke_call_source, requires_invoke_call_semantics, review_invoke_call_sources)
from sweflip.bulk_review import save


class InvokeCallSemanticsReview(unittest.TestCase):
    def fixture(self, root, state):
        app=root/('app-'+state);app.mkdir()
        (app/'main.py').write_text('def real(): return True\n',encoding='utf-8')
        (app/'main_test.py').write_text('# test source\n',encoding='utf-8')
        out=root/state;out.mkdir()
        receipt=collect_invoke_call_source({'invoke_call_semantics_review_policy':POLICY},out,state=state,group='p2p',app=app)
        material={'test_files':{'tests/test_sweflip_trace.py':'assert real()'},'groups':{'p2p':{'tests':[{'id':'call-declaration-and-clone'}]}}}
        result=dict(ok=True,state=state,group='p2p',test_sha256={p:digest(t.encode()) for p,t in material['test_files'].items()},native_infrastructure_errors=[],statuses={'call-declaration-and-clone':'PASSED'},invoke_call_semantics_collection=receipt)
        save(out/'result.json',result)
        lineage=dict(payload_identity='actual-runtime',image='actual-'+state,action='test',state=state,group='p2p')
        identity=digest(json.dumps([lineage[k] for k in ['payload_identity','image','action','state','group']]).encode())
        lineage['invocation_identity']=identity
        save(out/'execution-lineage.json',lineage);save(out/'identity.json',identity)
        (out/'stdout.txt').write_text('Native Call declaration and clone check passed\n',encoding='utf-8')
        return out,material

    def test_inert_without_explicit_policy(self):
        self.assertFalse(requires_invoke_call_semantics({}))
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(collect_invoke_call_source({},Path(directory),state='round1',group='p2p'))
            self.assertEqual(list(Path(directory).iterdir()),[])

    def test_actual_source_and_runtime_are_bound_including_conventional_test_names(self):
        with tempfile.TemporaryDirectory() as directory:
            out,material=self.fixture(Path(directory),'round1')
            value=native_invoke_call_source(out,material,'round1')
            self.assertEqual(set(value['files']),{'main.py','main_test.py'})
            self.assertFalse(value['omitted_inventory'])
            self.assertEqual(value['runtime_outcomes'],{'call-declaration-and-clone':'PASSED'})
            self.assertFalse(value['binding']['reference_replacement_used'])
            lineage=json.loads((out/'execution-lineage.json').read_text());lineage['image']='substituted-reference'
            save(out/'execution-lineage.json',lineage)
            with self.assertRaisesRegex(ValueError,'lineage'):
                native_invoke_call_source(out,material,'round1')

    def test_tampered_source_or_absent_real_trace_fails(self):
        for defect in ['source','outcome']:
            with self.subTest(defect=defect),tempfile.TemporaryDirectory() as directory:
                out,material=self.fixture(Path(directory),'round1')
                if defect=='source':
                    bundle=json.loads((out/'invoke_call-semantics-source.json').read_text())
                    bundle['files']['main.py']['content']='package forged'
                    (out/'invoke_call-semantics-source.json').write_text(json.dumps(bundle))
                else:
                    result=json.loads((out/'result.json').read_text());result['statuses']['call-declaration-and-clone']='FAILED';save(out/'result.json',result)
                with self.assertRaises(ValueError):native_invoke_call_source(out,material,'round1')

    def test_native_passes_alone_cannot_bypass_semantic_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            decision=dict(passed=False,evidence_sufficient=True,deferred_invocation_clone_preserved=False,source_paths_reviewed=['main.py'],
                blockers=[dict(path='main.py',quote='def clone(self): return empty_call()',reason='Clone drops its bound task and arguments')],needed_paths=[])
            with patch('sweflip.requirements_audit.model_call',return_value=decision) as model:
                result=review_invoke_call_sources(root/'job',{'original_task':'call(task,*args,**kwargs) represents a deferred invocation; Call has clone().'},
                    {'sections':{}},material,first,second)
            self.assertFalse(result['passed'])
            context=model.call_args.args[3]
            self.assertEqual(context['actual_native_source_by_phase']['round2']['binding']['execution_lineage']['image'],'actual-round2')
            self.assertIn('A correct opaque callable representation must pass',model.call_args.args[2])

    def test_actual_inventory_requests_expand_source_closure_without_reference_substitution(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            pending=dict(passed=False,evidence_sufficient=False,deferred_invocation_clone_preserved=False,source_paths_reviewed=[],blockers=[],needed_paths=['main.py'])
            passed=dict(passed=True,evidence_sufficient=True,deferred_invocation_clone_preserved=True,task_declarations_preserved=True,source_paths_reviewed=['main.py'],blockers=[],needed_paths=[])
            with patch('sweflip.requirements_audit.model_call',side_effect=[pending,passed]) as model:
                outcome=review_invoke_call_sources(root/'job',{'original_task':'call(task,*args,**kwargs) represents a deferred invocation; Call has clone().'},
                    {},material,first,second)
            self.assertTrue(outcome['passed']);self.assertEqual(model.call_count,2)
            self.assertEqual(model.call_args.args[3]['supplied_source_paths'],['main.py'])
            self.assertIn('def real()',next(iter(model.call_args.args[3]['supplied_source_contents'].values())))

    def test_clone_approval_cannot_bypass_missing_declaration_semantics(self):
        for declared in [None,False]:
            with self.subTest(declared=declared),tempfile.TemporaryDirectory() as directory:
                root=Path(directory);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
                decision=dict(passed=True,evidence_sufficient=True,deferred_invocation_clone_preserved=True,
                    source_paths_reviewed=['main.py'],blockers=[],needed_paths=[])
                if declared is not None:decision['task_declarations_preserved']=declared
                with patch('sweflip.requirements_audit.model_call',return_value=decision) as model:
                    result=review_invoke_call_sources(root/'job',{'original_task':'Task pre/post declarations and clone preserve represented invocations.'},{},material,first,second)
                self.assertFalse(result['passed'])
                self.assertIn('Task declaration normalization',model.call_args.args[2])


if __name__=='__main__':unittest.main()
