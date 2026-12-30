import hashlib
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from sweflip.e2e_worker import (assertion_policy_hash,corrected_assertion_files,
    apply_assertion_repairs,reset_verifier_output)


class AssertionRepairTests(unittest.TestCase):
    body='def test_contract():\n    assert retained() == 1\n    assert retired() == 2\n'

    def test_canvas_supplement_exposes_actual_diagnostics_without_granting_approval(self):
        from sweflip.bulk_review import supplemental_contract_evidence,save
        with TemporaryDirectory() as directory:
            root=Path(directory);folder=root/'audit';job=root/'e2e-canvas_editor'
            save(job/'contract-audit-source.json',{'audit_folder':str(folder)})
            controller={'actual_function':'delete stale verifier output','acceptance_granted':False}
            diagnostic={'isolated_diagnostic_only':True,'original_suite_executed':False,
                'report':{'numTotalTests':42,'numPassedTests':42}}
            save(folder/'controller-fresh-report-evidence-v1.json',controller)
            save(folder/'bold-html-variable-name-native-v1.json',diagnostic)
            evidence=supplemental_contract_evidence(job)
            self.assertEqual(evidence['controller-fresh-report-evidence-v1.json'],controller)
            self.assertEqual(evidence['bold-html-variable-name-native-v1.json'],diagnostic)
            self.assertNotIn('passed',evidence)
            unrelated=root/'unrelated'
            save(unrelated/'contract-audit-source.json',{'audit_folder':str(folder)})
            self.assertEqual(supplemental_contract_evidence(unrelated),{})

    def policy(self,**changes):
        row=dict(id='AR1',root='official_tests',path='test_contract.py',phases=[2],
            kind='retired_assertion',old='    assert retired() == 2\n',new='',
            public_quote='Retire retired(); retain retained().',reason='Only the retired assertion is removed')
        return dict(row,**changes)

    def test_approval_is_bound_to_spec_evidence_and_records_effective_phase_digests(self):
        from sweflip.assertion_repairs import configure_assertion_repairs
        from sweflip.bulk_review import save
        with TemporaryDirectory() as directory:
            folder=Path(directory)/'audit';job=Path(directory)/'job'
            save(job/'contract-audit-source.json',{'audit_folder':str(folder)})
            save(folder/'original/generation-source.json',{'original_task':'Retain retained; retire retired'})
            (folder/'original/instruction.md').write_text('Retire retired()',encoding='utf-8')
            save(job/'spec.json',{'version':1})
            save(job/'attempt-1/material.json',{'test_files':{'tests/generated.py':'assert [2, 1] == result\n'}})
            remote=SimpleNamespace(job=job,row={'kind':'e2e'},request={})
            policy=[self.policy()]
            verdict={'passed':True,'blockers':[],'repairs':[{'id':'AR1','approved':True,
                'retained_assertions_checked':['assert retained() == 1']}]}
            with patch('sweflip.requirements_audit.installed_native_evidence',return_value={
                    'selected':{'test_contract.py':self.body}}),patch(
                    'sweflip.requirements_audit.model_call',return_value=verdict) as model,patch(
                    'sweflip.bulk_review.supplemental_contract_evidence',return_value={'source_review':'first'}) as supplement:
                current={'assertion_repairs':policy,'test_files':{'tests/generated.py':'assert {2, 1} == set(result)\n'}}
                configure_assertion_repairs(remote,current)
                first=remote.request['assertion_repair_approval']
                evidence=model.call_args.args[3]
                self.assertNotIn('public_round2',evidence)
                self.assertEqual(evidence['proposed_round2_requirement_authority'],{'version':1})
                self.assertEqual(evidence['historical_round2_instruction'],'Retire retired()')
                provenance=evidence['generated_check_provenance']
                self.assertEqual(provenance['current_complete_files'],current['test_files'])
                difference=provenance['historical_differences']['attempt-1']['tests/generated.py']
                self.assertEqual(difference['before'],'assert [2, 1] == result\n')
                self.assertEqual(difference['after'],current['test_files']['tests/generated.py'])
                self.assertIn('-assert [2, 1]',difference['exact_unified_diff'])
                self.assertIn('not a published',evidence['proposed_contract_status'])
                self.assertEqual(model.call_args.args[3]['controller_review_policy'],
                    'minimal-semantic-corrections-v3-prospective-exact-artifacts')
                differences=evidence['mechanically_computed_phase_differences']
                self.assertTrue(differences['1']['official_tests/test_contract.py']['byte_identical'])
                self.assertEqual(differences['1']['official_tests/test_contract.py']['exact_unified_diff'],'')
                self.assertFalse(differences['2']['official_tests/test_contract.py']['byte_identical'])
                self.assertIn('-    assert retired() == 2',differences['2']['official_tests/test_contract.py']['exact_unified_diff'])
                instruction=model.call_args.args[2]
                self.assertIn('outcome-underchecking correction',instruction)
                self.assertIn('all fixture identities, inputs, order',instruction)
                self.assertEqual(model.call_args.args[3]['supplemental_contract_evidence'],{'source_review':'first'})
                configure_assertion_repairs(remote,current)
                self.assertEqual(model.call_count,1)
                save(job/'spec.json',{'version':2})
                configure_assertion_repairs(remote,current)
                self.assertEqual(model.call_count,2)
                self.assertEqual(model.call_args.args[3]['proposed_round2_requirement_authority'],{'version':2})
                self.assertEqual(model.call_args.args[3]['historical_round2_instruction'],'Retire retired()')
                supplement.return_value={'source_review':'new evidence'}
                configure_assertion_repairs(remote,current)
                self.assertEqual(model.call_count,3)
                self.assertEqual(model.call_args.args[3]['supplemental_contract_evidence'],{'source_review':'new evidence'})
            second=remote.request['assertion_repair_approval']
            self.assertNotEqual(first['evidence_sha256'],second['evidence_sha256'])
            self.assertGreater(second['approved_unix'],0)
            self.assertNotEqual(second['effective_source_sha256']['1'],second['effective_source_sha256']['2'])

    def test_mixed_parent_retains_actual_assertion_in_both_phases(self):
        files={('official_tests','test_contract.py'):self.body};policy=[self.policy()]
        before=corrected_assertion_files(files,policy,1)
        after=corrected_assertion_files(files,policy,2)
        self.assertEqual(before,files)
        code=after[('official_tests','test_contract.py')]
        self.assertIn('assert retained() == 1',code)
        for value,passes in [(1,True),(0,False)]:
            namespace={'retained':lambda:value}
            exec(code,namespace)
            if passes:namespace['test_contract']()
            else:
                with self.assertRaises(AssertionError):namespace['test_contract']()

    def portable_receipt(self,policy):
        files={('official_tests','test_contract.py'):self.body}
        return dict(passed=True,source_files_verified=True,policy_sha256=assertion_policy_hash(policy),
            original_task_and_start_image_unchanged=True,corrected_evaluation_is_versioned=True,
            canonical_test_files={'official_tests/test_contract.py':self.body},
            canonical_source_sha256={'official_tests/test_contract.py':hashlib.sha256(self.body.encode()).hexdigest()},
            effective_source_sha256={str(phase):{a+'/'+b:hashlib.sha256(body.encode()).hexdigest()
                for (a,b),body in corrected_assertion_files(files,policy,phase).items()} for phase in [1,2]},
            review=dict(passed=True,blockers=[],repairs=[dict(id='AR1',approved=True,
                retained_assertions_checked=['assert retained() == 1'])]))

    def test_exported_approval_is_offline_and_needs_no_construction_marker(self):
        from sweflip.assertion_repairs import bind_exported_assertion_approval,configure_assertion_repairs
        from sweflip.bulk_review import save
        with TemporaryDirectory() as directory:
            package=Path(directory)/'package';job=package/'grading-runs/run';job.mkdir(parents=True)
            material={'assertion_repairs':[self.policy()]};receipt=self.portable_receipt(material['assertion_repairs'])
            save(package/'assertion-repair-approval.json',receipt)
            remote=SimpleNamespace(job=job,row={'kind':'e2e'},request={'assertion_repair_approval':receipt})
            with patch('sweflip.requirements_audit.model_call',side_effect=AssertionError('must be offline')),patch(
                    'sweflip.requirements_audit.installed_native_evidence',side_effect=AssertionError('no construction paths')):
                bind_exported_assertion_approval(remote,package,material)
                configure_assertion_repairs(remote,material)
            self.assertEqual(json.loads((job/'assertion-repair-approval.json').read_text()),receipt)
            self.assertFalse((job/'contract-audit-source.json').exists())

    def test_exported_approval_rejects_missing_receipt_or_request_only_approval(self):
        from sweflip.assertion_repairs import bind_exported_assertion_approval,configure_assertion_repairs,AssertionRepairRejected
        with TemporaryDirectory() as directory:
            job=Path(directory)/'run';job.mkdir();material={'assertion_repairs':[self.policy()]}
            remote=SimpleNamespace(job=job,row={'kind':'e2e'},request={
                'assertion_repair_approval':self.portable_receipt(material['assertion_repairs'])})
            with self.assertRaises(AssertionRepairRejected):bind_exported_assertion_approval(remote,Path(directory),material)
            with self.assertRaises(AssertionRepairRejected):configure_assertion_repairs(remote,material)

    def test_exported_approval_rejects_policy_files_phases_decisions_and_split_receipt_tampering(self):
        from sweflip.assertion_repairs import bind_exported_assertion_approval,configure_assertion_repairs,AssertionRepairRejected
        from sweflip.bulk_review import save
        with TemporaryDirectory() as directory:
            package=Path(directory);job=package/'run';job.mkdir()
            material={'assertion_repairs':[self.policy()]};base=self.portable_receipt(material['assertion_repairs'])
            def change(label,operation):
                receipt=copy.deepcopy(base);operation(receipt)
                return label,receipt
            cases=[change('policy',lambda r:r.update(policy_sha256='wrong')),
                change('canonical bytes',lambda r:r['canonical_test_files'].update({'official_tests/test_contract.py':self.body+'# changed\n'})),
                change('canonical inventory',lambda r:r['canonical_test_files'].update({'official_tests/extra.py':'assert False\n'})),
                change('phase one',lambda r:r['effective_source_sha256']['1'].update({'official_tests/test_contract.py':'wrong'})),
                change('phase two',lambda r:r['effective_source_sha256']['2'].update({'official_tests/test_contract.py':'wrong'})),
                change('missing phase',lambda r:r['effective_source_sha256'].pop('1')),
                change('missing approval',lambda r:r['review'].update(repairs=[])),
                change('duplicate approval',lambda r:r['review']['repairs'].append(copy.deepcopy(r['review']['repairs'][0]))),
                change('negative decision',lambda r:r['review']['repairs'][0].update(approved=False)),
                change('unchecked retention',lambda r:r['review']['repairs'][0].update(retained_assertions_checked=[]))]
            for label,receipt in cases:
                with self.subTest(label=label):
                    save(package/'assertion-repair-approval.json',receipt)
                    remote=SimpleNamespace(job=job,row={'kind':'e2e'},request={'assertion_repair_approval':receipt})
                    with self.assertRaises(AssertionRepairRejected):bind_exported_assertion_approval(remote,package,material)
            save(package/'assertion-repair-approval.json',base)
            altered=copy.deepcopy(base);altered['approved_unix']=1
            remote=SimpleNamespace(job=job,row={'kind':'e2e'},request={'assertion_repair_approval':altered})
            with self.assertRaises(AssertionRepairRejected):bind_exported_assertion_approval(remote,package,material)
            remote.request['assertion_repair_approval']=base
            bind_exported_assertion_approval(remote,package,material)
            changed=copy.deepcopy(material);changed['assertion_repairs'][0]['reason']='different policy'
            with self.assertRaises(AssertionRepairRejected):configure_assertion_repairs(remote,changed)

    def test_cannot_skip_rename_or_modify_retirement_in_round_one(self):
        files={('official_tests','test_contract.py'):self.body}
        bad=[self.policy(phases=[1,2]),self.policy(old='def test_contract():',new='def test_other():'),
            self.policy(new='    pytest.skip("bypass")\n'),self.policy(path='grader.py'),
            self.policy(old='not present'),self.policy(path='../test_contract.py')]
        for policy in bad:
            with self.subTest(policy=policy),self.assertRaises((ValueError,KeyError)):
                corrected_assertion_files(files,[policy],2)

    def test_correction_restores_only_owned_test_and_requires_exact_approval(self):
        with TemporaryDirectory() as directory:
            root=Path(directory);official=root/'tests';official.mkdir();app=root/'app';app.mkdir()
            target=official/'test_contract.py';target.write_text(self.body+'# old image metadata\n')
            product=app/'product.py';product.write_text('production must remain intact')
            result=root/'results';result.mkdir();policy=[self.policy()]
            approved=dict(passed=True,source_files_verified=True,policy_sha256=assertion_policy_hash(policy),
                canonical_test_files={'official_tests/test_contract.py':self.body},
                canonical_source_sha256={'official_tests/test_contract.py':hashlib.sha256(self.body.encode()).hexdigest()})
            with self.assertRaisesRegex(ValueError,'approval'):
                apply_assertion_repairs({'assertion_repairs':policy},{},2,result,official,app)
            receipt=apply_assertion_repairs({'assertion_repairs':policy},{'assertion_repair_approval':approved},
                2,result,official,app)
            self.assertEqual(product.read_text(),'production must remain intact')
            self.assertIn('assert retained() == 1',target.read_text())
            self.assertNotIn('retired()',target.read_text())
            self.assertFalse(receipt['frozen_upstream_artifacts_modified'])
            changed=[self.policy(new='    assert retained() == 999\n')]
            with self.assertRaisesRegex(ValueError,'approval'):
                apply_assertion_repairs({'assertion_repairs':changed},{'assertion_repair_approval':approved},
                    2,result,official,app)

    def test_unsupported_serialization_correction_keeps_semantic_error_detection(self):
        body='def test_contract():\n    assert encode() == \'{"a": 1, "b": 2}\'\n'
        policy=self.policy(phases=[1,2],kind='unsupported_assumption',old=body.splitlines(True)[1],
            new='    assert json.loads(encode()) == {"a": 1, "b": 2}\n')
        code=corrected_assertion_files({('official_tests','test_contract.py'):body},[policy],1)[('official_tests','test_contract.py')]
        for encoded,passes in [('{"b":2,"a":1}',True),('{"a":99,"b":2}',False)]:
            namespace={'json':json,'encode':lambda:encoded};exec(code,namespace)
            if passes:namespace['test_contract']()
            else:
                with self.assertRaises(AssertionError):namespace['test_contract']()

    def test_stale_reports_are_removed_without_touching_product(self):
        with TemporaryDirectory() as directory:
            root=Path(directory);verifier=root/'verifier';(verifier/'reports').mkdir(parents=True)
            (verifier/'reports/old.json').write_text('{"passed":48}')
            (verifier/'reward.txt').write_text('1');product=root/'product.py';product.write_text('keep')
            reset_verifier_output(verifier)
            self.assertEqual(list(verifier.iterdir()),[])
            self.assertEqual(product.read_text(),'keep')
