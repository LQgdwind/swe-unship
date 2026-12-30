import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sweflip.module_semantics_review import (POLICY, MARKER, digest, collect_module_source,
    native_module_source, requires_module_semantics, review_module_sources)
from sweflip.bulk_review import save


class ModuleSemanticsReview(unittest.TestCase):
    def fixture(self, root, state):
        app=root/('app-'+state);app.mkdir()
        (app/'main.go').write_text('package main\nfunc main() {}\n',encoding='utf-8')
        (app/'main_test.go').write_text('package main\n',encoding='utf-8')
        out=root/state;out.mkdir()
        receipt=collect_module_source({'module_semantics_review_policy':POLICY},out,state=state,group='p2p',app=app)
        material={'test_files':{'tests/test_sweflip_trace.py':'assert real()'},'groups':{'p2p':{'tests':[{'id':'trace'}]}}}
        result=dict(ok=True,state=state,group='p2p',test_sha256={p:digest(t.encode()) for p,t in material['test_files'].items()},statuses={'trace':'PASSED'},native_infrastructure_errors=[],module_semantics_collection=receipt)
        save(out/'result.json',result)
        lineage=dict(payload_identity='actual-runtime',image='actual-'+state,action='test',state=state,group='p2p')
        identity=digest(json.dumps([lineage[k] for k in ['payload_identity','image','action','state','group']]).encode())
        lineage['invocation_identity']=identity
        save(out/'execution-lineage.json',lineage);save(out/'identity.json',identity)
        (out/'stdout.txt').write_text(MARKER+json.dumps([{'stderr':'arbitrary diagnostics','value':'7|0|1|1'}])+'\n',encoding='utf-8')
        return out,material

    def test_inert_without_explicit_policy(self):
        self.assertFalse(requires_module_semantics({}))
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(collect_module_source({},Path(directory),state='round1',group='p2p'))
            self.assertEqual(list(Path(directory).iterdir()),[])

    def test_actual_source_and_runtime_are_bound_and_test_omissions_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            out,material=self.fixture(Path(directory),'round1')
            value=native_module_source(out,material,'round1')
            self.assertEqual(set(value['files']),{'main.go'})
            self.assertTrue(value['omitted_inventory'][0]['not_assumed_irrelevant'])
            self.assertEqual(value['runtime_observations'][0][0]['stderr'],'arbitrary diagnostics')
            self.assertFalse(value['binding']['reference_replacement_used'])
            lineage=json.loads((out/'execution-lineage.json').read_text());lineage['image']='substituted-reference'
            save(out/'execution-lineage.json',lineage)
            with self.assertRaisesRegex(ValueError,'lineage'):
                native_module_source(out,material,'round1')

    def test_tampered_source_or_absent_real_trace_fails(self):
        for defect in ['source','trace']:
            with self.subTest(defect=defect),tempfile.TemporaryDirectory() as directory:
                out,material=self.fixture(Path(directory),'round1')
                if defect=='source':
                    bundle=json.loads((out/'module-semantics-source.json').read_text())
                    bundle['files']['main.go']['content']='package forged'
                    (out/'module-semantics-source.json').write_text(json.dumps(bundle))
                else:(out/'stdout.txt').write_text('No actual trace observations\n')
                with self.assertRaises(ValueError):native_module_source(out,material,'round1')

    def test_native_passes_alone_cannot_bypass_semantic_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            decision=dict(passed=False,evidence_sufficient=True,trace_semantics_complete=False,
                canonical_directory_deduplication=True,source_paths_reviewed=['main.go'],
                blockers=[dict(path='main.go',quote='resolve only',reason='No load or cache-hit tracing')],needed_paths=[])
            with patch('sweflip.requirements_audit.model_call',return_value=decision) as model:
                result=review_module_sources(root/'job',{'original_task':'Trace events and deduplicate directories'},
                    {'sections':{}},material,first,second)
            self.assertFalse(result['passed'])
            context=model.call_args.args[3]
            self.assertEqual(context['actual_native_source_by_phase']['round2']['binding']['execution_lineage']['image'],'actual-round2')
            self.assertIn('never reference architecture',model.call_args.args[2])


if __name__=='__main__':unittest.main()
