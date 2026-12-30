import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sweflip.pest_semantics_review import (POLICY, digest, collect_pest_source,
    native_pest_source, requires_pest_semantics, review_pest_sources)
from sweflip.bulk_review import save


class PestSemanticsReview(unittest.TestCase):
    def fixture(self, root, state):
        app=root/('app-'+state);app.mkdir()
        (app/'main.rs').write_text('fn main() {}\n',encoding='utf-8')
        (app/'main_test.rs').write_text('// test source\n',encoding='utf-8')
        out=root/state;out.mkdir()
        receipt=collect_pest_source({'pest_semantics_review_policy':POLICY},out,state=state,group='p2p',app=app)
        material={'test_files':{'tests/test_sweflip_trace.py':'assert real()'},'groups':{'p2p':{'tests':[{'id':'actual-public-optimizer'}]}}}
        result=dict(ok=True,state=state,group='p2p',test_sha256={p:digest(t.encode()) for p,t in material['test_files'].items()},native_infrastructure_errors=[],statuses={'actual-public-optimizer':'PASSED'},pest_semantics_collection=receipt)
        save(out/'result.json',result)
        lineage=dict(payload_identity='actual-runtime',image='actual-'+state,action='test',state=state,group='p2p')
        identity=digest(json.dumps([lineage[k] for k in ['payload_identity','image','action','state','group']]).encode())
        lineage['invocation_identity']=identity
        save(out/'execution-lineage.json',lineage);save(out/'identity.json',identity)
        (out/'stdout.txt').write_text('Actual public optimizer comparison passed\n',encoding='utf-8')
        return out,material

    def test_inert_without_explicit_policy(self):
        self.assertFalse(requires_pest_semantics({}))
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(collect_pest_source({},Path(directory),state='round1',group='p2p'))
            self.assertEqual(list(Path(directory).iterdir()),[])

    def test_actual_source_and_runtime_are_bound_and_test_omissions_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            out,material=self.fixture(Path(directory),'round1')
            value=native_pest_source(out,material,'round1')
            self.assertEqual(set(value['files']),{'main.rs'})
            self.assertTrue(value['omitted_inventory'][0]['not_assumed_irrelevant'])
            self.assertEqual(value['runtime_outcomes'],{'actual-public-optimizer':'PASSED'})
            self.assertFalse(value['binding']['reference_replacement_used'])
            lineage=json.loads((out/'execution-lineage.json').read_text());lineage['image']='substituted-reference'
            save(out/'execution-lineage.json',lineage)
            with self.assertRaisesRegex(ValueError,'lineage'):
                native_pest_source(out,material,'round1')

    def test_tampered_source_or_absent_real_trace_fails(self):
        for defect in ['source','outcome']:
            with self.subTest(defect=defect),tempfile.TemporaryDirectory() as directory:
                out,material=self.fixture(Path(directory),'round2')
                if defect=='source':
                    bundle=json.loads((out/'pest-semantics-source.json').read_text())
                    bundle['files']['main.rs']['content']='package forged'
                    (out/'pest-semantics-source.json').write_text(json.dumps(bundle))
                else:
                    result=json.loads((out/'result.json').read_text());result['statuses']['actual-public-optimizer']='FAILED';save(out/'result.json',result)
                with self.assertRaises(ValueError):native_pest_source(out,material,'round2')

    def test_historical_diagnostics_are_not_scored_but_author_validation_is_strict(self):
        with tempfile.TemporaryDirectory() as directory:
            out,material=self.fixture(Path(directory),'round1')
            result=json.loads((out/'result.json').read_text())
            result['statuses']['actual-public-optimizer']='FAILED';save(out/'result.json',result)
            value=native_pest_source(out,material,'round1',require_passing_p2p=False)
            self.assertEqual(value['runtime_outcomes']['actual-public-optimizer'],'FAILED')
            self.assertTrue(value['historical_generated_outcomes_are_diagnostic'])
            result['native_infrastructure_errors']=['collection failed'];save(out/'result.json',result)
            value=native_pest_source(out,material,'round1',require_passing_p2p=False)
            self.assertEqual(value['diagnostic_native_infrastructure_errors'],['collection failed'])
            with self.assertRaisesRegex(ValueError,'native P2P binding'):
                native_pest_source(out,material,'round1')

    def test_native_passes_alone_cannot_bypass_semantic_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            decision=dict(passed=False,evidence_sufficient=True,existing_class_absorption=False,
                wrapped_qualifying_terminal_semantics=True,source_paths_reviewed=['main.rs'],
                blockers=[dict(path='main.rs',quote='class => None',reason='Existing class cannot qualify')],needed_paths=[])
            with patch('sweflip.requirements_audit.model_call',return_value=decision) as model:
                result=review_pest_sources(root/'job',{'original_task':'Retain class absorption and wrapped qualifying terminals'},
                    {'sections':{}},material,first,second)
            self.assertFalse(result['passed'])
            context=model.call_args.args[3]
            self.assertEqual(context['actual_native_source_by_phase']['round2']['binding']['execution_lineage']['image'],'actual-round2')
            self.assertIn('never reference architecture',model.call_args.args[2])

    def test_actual_inventory_requests_expand_source_closure_without_reference_substitution(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            pending=dict(passed=False,evidence_sufficient=False,existing_class_absorption=False,
                wrapped_qualifying_terminal_semantics=False,source_paths_reviewed=[],blockers=[],needed_paths=['main.rs'])
            passed=dict(passed=True,evidence_sufficient=True,existing_class_absorption=True,
                wrapped_qualifying_terminal_semantics=True,source_paths_reviewed=['main.rs'],blockers=[],needed_paths=[])
            with patch('sweflip.requirements_audit.model_call',side_effect=[pending,passed]) as model:
                outcome=review_pest_sources(root/'job',{'original_task':'Retain both original optimizer obligations'},
                    {},material,first,second)
            self.assertTrue(outcome['passed']);self.assertEqual(model.call_count,2)
            self.assertEqual(model.call_args.args[3]['supplied_source_paths'],['main.rs'])
            self.assertIn('fn main()',next(iter(model.call_args.args[3]['supplied_source_contents'].values())))


if __name__=='__main__':unittest.main()
