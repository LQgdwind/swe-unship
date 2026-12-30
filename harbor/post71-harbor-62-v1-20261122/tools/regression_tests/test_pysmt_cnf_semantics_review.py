import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sweflip.pysmt_cnf_semantics_review import (POLICY, digest, collect_pysmt_cnf_source,
    native_pysmt_cnf_source, requires_pysmt_cnf_semantics, review_pysmt_cnf_sources)
from sweflip.bulk_review import save


class PysmtCnfSemanticsReview(unittest.TestCase):
    def fixture(self, root, state):
        app=root/('app-'+state);app.mkdir()
        (app/'main.py').write_text('def real(): return True\n',encoding='utf-8')
        (app/'main_test.py').write_text('// test source\n',encoding='utf-8')
        out=root/state;out.mkdir()
        receipt=collect_pysmt_cnf_source({'pysmt_cnf_semantics_review_policy':POLICY},out,state=state,group='p2p',app=app)
        material={'test_files':{'tests/test_sweflip_trace.py':'assert real()'},'groups':{'p2p':{'tests':[{'id':'actual-public-optimizer'}]}}}
        result=dict(ok=True,state=state,group='p2p',test_sha256={p:digest(t.encode()) for p,t in material['test_files'].items()},native_infrastructure_errors=[],statuses={'actual-public-optimizer':'PASSED'},pysmt_cnf_semantics_collection=receipt)
        save(out/'result.json',result)
        lineage=dict(payload_identity='actual-runtime',image='actual-'+state,action='test',state=state,group='p2p')
        identity=digest(json.dumps([lineage[k] for k in ['payload_identity','image','action','state','group']]).encode())
        lineage['invocation_identity']=identity
        save(out/'execution-lineage.json',lineage);save(out/'identity.json',identity)
        (out/'stdout.txt').write_text('Actual public optimizer comparison passed\n',encoding='utf-8')
        return out,material

    def test_inert_without_explicit_policy(self):
        self.assertFalse(requires_pysmt_cnf_semantics({}))
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(collect_pysmt_cnf_source({},Path(directory),state='round1',group='p2p'))
            self.assertEqual(list(Path(directory).iterdir()),[])

    def test_actual_source_and_runtime_are_bound_and_test_omissions_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            out,material=self.fixture(Path(directory),'round1')
            value=native_pysmt_cnf_source(out,material,'round1')
            self.assertEqual(set(value['files']),{'main.py','main_test.py'})
            self.assertEqual(value['omitted_inventory'],[])
            self.assertEqual(value['runtime_outcomes'],{'actual-public-optimizer':'PASSED'})
            self.assertFalse(value['binding']['reference_replacement_used'])
            lineage=json.loads((out/'execution-lineage.json').read_text());lineage['image']='substituted-reference'
            save(out/'execution-lineage.json',lineage)
            with self.assertRaisesRegex(ValueError,'lineage'):
                native_pysmt_cnf_source(out,material,'round1')

    def test_tampered_source_or_absent_real_trace_fails(self):
        for defect in ['source','outcome']:
            with self.subTest(defect=defect),tempfile.TemporaryDirectory() as directory:
                out,material=self.fixture(Path(directory),'round1')
                if defect=='source':
                    bundle=json.loads((out/'pysmt_cnf-semantics-source.json').read_text())
                    bundle['files']['main.py']['content']='package forged'
                    (out/'pysmt_cnf-semantics-source.json').write_text(json.dumps(bundle))
                else:
                    result=json.loads((out/'result.json').read_text());result['statuses']['actual-public-optimizer']='FAILED';save(out/'result.json',result)
                with self.assertRaises(ValueError):native_pysmt_cnf_source(out,material,'round1')

    def test_native_passes_alone_cannot_bypass_semantic_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            decision=dict(passed=False,evidence_sufficient=True,structural_polynomial_output_size=False,source_paths_reviewed=['main.py'],
                blockers=[dict(path='main.py',quote='class => None',reason='Existing class cannot qualify')],needed_paths=[])
            with patch('sweflip.requirements_audit.model_call',return_value=decision) as model:
                result=review_pysmt_cnf_sources(root/'job',{'original_task':'Preserve original polynomial structural Boolean CNF output'},
                    {'sections':{}},material,first,second)
            self.assertFalse(result['passed'])
            context=model.call_args.args[3]
            self.assertEqual(context['actual_native_source_by_phase']['round2']['binding']['execution_lineage']['image'],'actual-round2')
            self.assertIn('never demand a specific degree',model.call_args.args[2])

    def test_actual_inventory_requests_expand_source_closure_without_reference_substitution(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            pending=dict(passed=False,evidence_sufficient=False,structural_polynomial_output_size=False,source_paths_reviewed=[],blockers=[],needed_paths=['main.py'])
            passed=dict(passed=True,evidence_sufficient=True,structural_polynomial_output_size=True,source_paths_reviewed=['main.py'],blockers=[],needed_paths=[])
            with patch('sweflip.requirements_audit.model_call',side_effect=[pending,passed]) as model:
                outcome=review_pysmt_cnf_sources(root/'job',{'original_task':'Preserve original polynomial structural Boolean CNF output'},
                    {},material,first,second)
            self.assertTrue(outcome['passed']);self.assertEqual(model.call_count,2)
            self.assertEqual(model.call_args.args[3]['supplied_source_paths'],['main.py'])
            self.assertIn('def real()',next(iter(model.call_args.args[3]['supplied_source_contents'].values())))


class PysmtRoundScoringBoundary(PysmtCnfSemanticsReview):
    def test_initial_generated_failures_are_diagnostics_and_final_is_strict(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first,m=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            value=json.loads((first/'result.json').read_text());value['statuses']['actual-public-optimizer']='FAILED';value['native_infrastructure_errors']=['Generated diagnostic collection error'];save(first/'result.json',value)
            verdict=dict(passed=True,evidence_sufficient=True,structural_polynomial_output_size=True,source_paths_reviewed=['main.py'],blockers=[],needed_paths=[])
            with patch('sweflip.requirements_audit.model_call',return_value=verdict) as model:
                result=review_pysmt_cnf_sources(root/'job',{'original_task':'First round original scoring only'}, {},m,first,second,round1_semantics_required=False)
            self.assertTrue(result['passed']);data=model.call_args.args[3]
            self.assertEqual(data['actual_native_source_by_phase']['round1']['runtime_outcomes']['actual-public-optimizer'],'FAILED')
            self.assertFalse(data['actual_native_source_by_phase']['round1']['generated_p2p_required_for_acceptance'])
            self.assertIn('FINAL logical round2 source only',model.call_args.args[2])
            with self.assertRaises(ValueError):review_pysmt_cnf_sources(root/'job',{'original_task':'Author strict both'}, {},m,first,second)
            value=json.loads((second/'result.json').read_text());value['statuses']['actual-public-optimizer']='FAILED';save(second/'result.json',value)
            with self.assertRaises(ValueError):review_pysmt_cnf_sources(root/'job',{'original_task':'First round original scoring only'}, {},m,first,second,round1_semantics_required=False)

if __name__=='__main__':unittest.main()
