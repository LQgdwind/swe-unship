import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from sweflip.openapi_unknown_semantics_review import (POLICY, digest, collect_openapi_unknown_source,
    native_openapi_unknown_source, requires_openapi_unknown_semantics, review_openapi_unknown_sources,emit_generated_model_evidence)
from sweflip.bulk_review import save


class OpenapiUnknownSemanticsReview(unittest.TestCase):
    def fixture(self, root, state):
        app=root/('app-'+state);app.mkdir()
        (app/'main.py').write_text('def real(): return True\n',encoding='utf-8')
        (app/'main_test.py').write_text('// test source\n',encoding='utf-8')
        out=root/state;out.mkdir()
        generated=root/('generated-'+state);generated.mkdir()
        (generated/'model.py').write_text('class DTO: pass\n',encoding='utf-8')
        with patch.dict('os.environ',{'SWEFLIP_OPENAPI_EVIDENCE_DIR':str(out/'openapi-generated-evidence')}):
            emit_generated_model_evidence(generated,observations={'input':{'unknown':'value'},'serialized':{}})
        receipt=collect_openapi_unknown_source({'openapi_unknown_semantics_review_policy':POLICY},out,state=state,group='p2p',app=app)
        material={'test_files':{'tests/test_sweflip_trace.py':'assert real()'},'groups':{'p2p':{'tests':[{'id':'actual-public-optimizer'}]}}}
        result=dict(ok=True,state=state,group='p2p',test_sha256={p:digest(t.encode()) for p,t in material['test_files'].items()},native_infrastructure_errors=[],statuses={'actual-public-optimizer':'PASSED'},openapi_unknown_semantics_collection=receipt)
        save(out/'result.json',result)
        lineage=dict(payload_identity='actual-runtime',image='actual-'+state,action='test',state=state,group='p2p')
        identity=digest(json.dumps([lineage[k] for k in ['payload_identity','image','action','state','group']]).encode())
        lineage['invocation_identity']=identity
        save(out/'execution-lineage.json',lineage);save(out/'identity.json',identity)
        (out/'stdout.txt').write_text('Actual public optimizer comparison passed\n',encoding='utf-8')
        return out,material

    def test_inert_without_explicit_policy(self):
        self.assertFalse(requires_openapi_unknown_semantics({}))
        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(collect_openapi_unknown_source({},Path(directory),state='round1',group='p2p'))
            self.assertEqual(list(Path(directory).iterdir()),[])

    def test_actual_source_and_runtime_are_bound_and_test_omissions_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            out,material=self.fixture(Path(directory),'round1')
            value=native_openapi_unknown_source(out,material,'round1')
            self.assertEqual(set(value['files']),{'main.py'})
            self.assertTrue(value['omitted_inventory'][0]['not_assumed_irrelevant'])
            self.assertEqual(value['runtime_outcomes'],{'actual-public-optimizer':'PASSED'})
            self.assertFalse(value['binding']['reference_replacement_used'])
            lineage=json.loads((out/'execution-lineage.json').read_text());lineage['image']='substituted-reference'
            save(out/'execution-lineage.json',lineage)
            with self.assertRaisesRegex(ValueError,'lineage'):
                native_openapi_unknown_source(out,material,'round1')

    def test_tampered_source_or_absent_real_trace_fails(self):
        for defect in ['source','outcome']:
            with self.subTest(defect=defect),tempfile.TemporaryDirectory() as directory:
                out,material=self.fixture(Path(directory),'round1')
                if defect=='source':
                    bundle=json.loads((out/'openapi_unknown-semantics-source.json').read_text())
                    bundle['files']['main.py']['content']='package forged'
                    (out/'openapi_unknown-semantics-source.json').write_text(json.dumps(bundle))
                else:
                    result=json.loads((out/'result.json').read_text());result['statuses']['actual-public-optimizer']='FAILED';save(out/'result.json',result)
                with self.assertRaises(ValueError):native_openapi_unknown_source(out,material,'round1')

    def test_native_passes_alone_cannot_bypass_semantic_rejection(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            decision=dict(passed=False,evidence_sufficient=True,round2_unknown_entries_not_retained=False,round2_retired_mapping_absent=False,generated_runtime_evidence_reviewed=True,source_paths_reviewed=['main.py'],
                blockers=[dict(path='main.py',quote='class => None',reason='Existing class cannot qualify')],needed_paths=[])
            with patch('sweflip.requirements_audit.model_call',return_value=decision) as model:
                result=review_openapi_unknown_sources(root/'job',{'original_task':'Preserve original polynomial structural Boolean CNF output'},
                    {'sections':{}},material,first,second)
            self.assertFalse(result['passed'])
            context=model.call_args.args[3]
            self.assertEqual(context['actual_native_source_by_phase']['round2']['binding']['execution_lineage']['image'],'actual-round2')
            self.assertIn('harmless unused names/import aliases',model.call_args.args[2])

    def test_generated_runtime_evidence_and_hidden_state_review_are_mandatory(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            passed=dict(passed=True,evidence_sufficient=True,round2_unknown_entries_not_retained=True,
                round2_retired_mapping_absent=True,generated_runtime_evidence_reviewed=False,
                source_paths_reviewed=['main.py'],blockers=[],needed_paths=[])
            with patch('sweflip.requirements_audit.model_call',return_value=passed) as model:
                outcome=review_openapi_unknown_sources(root/'job',{'original_task':'Public DTO generation'},
                    {},material,first,second)
            self.assertFalse(outcome['passed'])
            payload=model.call_args.args[3]
            runtime=payload['actual_native_source_by_phase']['round2']['generated_runtime_evidence'][0]
            self.assertIn('model.py',runtime['files'])
            self.assertEqual(runtime['observations']['input'],{'unknown':'value'})
            self.assertEqual(payload['trusted_probe_sources'],material['test_files'])

    def test_missing_or_forged_generated_runtime_bundle_fails_closed(self):
        for defect in ['missing','forged']:
            with self.subTest(defect=defect),tempfile.TemporaryDirectory() as directory:
                out,material=self.fixture(Path(directory),'round1')
                target=out/'openapi_unknown-generated-runtime.json'
                if defect=='missing':target.unlink()
                else:target.write_text('[]')
                with self.assertRaises((ValueError,OSError)):
                    native_openapi_unknown_source(out,material,'round1')

    def test_actual_both_images_and_all_semantic_fields_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);first,material=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
            passed=dict(passed=True,evidence_sufficient=True,round2_unknown_entries_not_retained=True,
                round2_retired_mapping_absent=True,generated_runtime_evidence_reviewed=True,
                source_paths_reviewed=['main.py','model.py'],blockers=[],needed_paths=[])
            with patch('sweflip.requirements_audit.model_call',return_value=passed) as model:
                result=review_openapi_unknown_sources(root/'job',{'original_task':'Public DTO generation'},
                    {},material,first,second)
            self.assertTrue(result['passed'])
            self.assertEqual(result['actual_native_bindings']['round2']['execution_lineage']['image'],'actual-round2')
            self.assertFalse(result['reference_source_match_required'])
            self.assertIn('Round1 may retain',model.call_args.args[2])


    def test_transport_enables_exact_material_policy_and_never_silently_drops_it(self):
        from sweflip.new_bench_remote import E2ERemote
        from unittest.mock import Mock
        remote=object.__new__(E2ERemote)
        remote.job=Path('.')
        remote.request={'openapi_unknown_semantics_review_policy':POLICY}
        remote.row={'id':'arbitrary'}
        remote.bind_controller_runtime=Mock(return_value={})
        with self.assertRaisesRegex(ValueError,'removed'):
            remote.sync({})

    def test_exported_grade_requires_gate_and_actual_paired_images(self):
        import contextlib,io,sys
        import scripts.grade_new_bench as grader
        from sweflip.openapi_unknown_semantics_review import POLICY
        for semantic_pass,with_first,expected in [(True,True,1),(False,True,0),(True,False,0)]:
            with self.subTest(semantic_pass=semantic_pass,with_first=with_first),tempfile.TemporaryDirectory() as directory:
                root=Path(directory);package=root/'package';package.mkdir()
                row={'id':'e2e-openapi_python_client','kind':'e2e','original_image':'unused',
                    'original_test_case_count':1,'original_task':'original.md'}
                material={'openapi_unknown_semantics_review':{'policy':POLICY},'test_files':{},
                    'groups':{'p2p':{'tests':[{'id':'preserved'}]}}}
                for name,value in {'source.json':row,'request.json':{},'material.json':material,
                    'reference-environment.json':{'original_image_id':'sha256:'+'a'*64},'spec.json':{},
                    'expected.json':{'groups':{'p2p':['preserved'],'new_f2p':['retired']},'original_tests':['original']}}.items():
                    save(package/name,value)
                (root/'original.md').write_text('Original DTO generation')
                remotes=[]
                class ActualSolverAdapter:
                    def __init__(self,host,job,row,campaign):
                        self.request={};self.job=job;self.reference_image=None;remotes.append(self)
                    def sync(self,material):pass
                    def execute(self,action,state,group,label):
                        ids={'p2p':['preserved'],'new_f2p':['retired'],'upstream':['original']}[group]
                        return {'ok':True,'statuses':{node:'PASSED' for node in ids}}
                args=['grade','--package',str(package),'--host','actual-host','--image','actual-final']
                if with_first:args+=['--round1-image','actual-first']
                with patch.object(grader,'E2ERemote',ActualSolverAdapter),patch.object(grader,'PIPELINE',root),\
                     patch.object(sys,'argv',args),patch('sweflip.openapi_unknown_semantics_review.review_openapi_unknown_sources',return_value={'passed':semantic_pass}) as review,\
                     contextlib.redirect_stdout(io.StringIO()) as stdout:
                    grader.main()
                result=json.loads(stdout.getvalue().splitlines()[-1]);self.assertEqual(result['reward'],expected)
                self.assertEqual(remotes[0].reference_image,'actual-final')
                if with_first:
                    self.assertEqual(remotes[1].reference_image,'actual-first')
                    self.assertEqual(review.call_args.kwargs['round2_native_state'],'round1')
                else:review.assert_not_called()


if __name__=='__main__':unittest.main()
