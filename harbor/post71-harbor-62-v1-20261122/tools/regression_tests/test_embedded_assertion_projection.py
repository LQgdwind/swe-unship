import copy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sweflip.e2e_worker import (assertion_policy_hash,corrected_assertion_files,
    apply_assertion_repairs,executed_assertion_attestation,embedded_rust_unit)
from sweflip.assertion_repairs import embedded_unit_approval,validate_portable_assertion_approval


class EmbeddedAssertionProjection(unittest.TestCase):
    canonical='pub fn optimize() { gold(); }\n#[cfg(test)]\nmod tests {\n    #[test]\n    fn rotate() { assert_eq!(optimize(), "old { text }"); }\n    #[test]\n    fn retained() { assert!(real()); }\n}\n'
    def policy(self):
        return dict(id='pest-rotate',root='app',path='meta/src/optimizer/mod.rs',phases=[1,2],
            kind='unsupported_assumption',old='"old { text }"',new='"new { text }"',
            public_quote='Positive adjacent character alternatives become a range.',reason='Conflicting original expectation',
            projection=dict(policy='pest_rotate_embedded_test_v1',function='rotate'))

    def approval(self,repair):
        key=('app',repair['path']);selected={key:self.canonical}
        return dict(passed=True,source_files_verified=True,policy_sha256=assertion_policy_hash([repair]),
            original_task_and_start_image_unchanged=True,corrected_evaluation_is_versioned=True,
            canonical_test_files={'/'.join(key):self.canonical},canonical_source_sha256={'/'.join(key):hashlib.sha256(self.canonical.encode()).hexdigest()},
            effective_source_sha256={str(phase):{'/'.join(key):hashlib.sha256(corrected_assertion_files(selected,[repair],phase)[key].encode()).hexdigest()} for phase in [1,2]},
            embedded_unit_approval=embedded_unit_approval(selected,[repair]),
            review=dict(passed=True,blockers=[],repairs=[dict(id=repair['id'],approved=True,retained_assertions_checked=['retained'])]))

    def test_unknown_solver_production_survives_and_actual_unit_is_attested(self):
        repair=self.policy();material={'assertion_repairs':[repair]};approval=self.approval(repair)
        validate_portable_assertion_approval(material,approval,'deepswe')
        with TemporaryDirectory() as directory:
            app=Path(directory)/'app';target=app/repair['path'];target.parent.mkdir(parents=True)
            actual=self.canonical.replace('gold();','equivalent_unknown_solver();').replace('"old { text }"','"solver edited test"')
            target.write_bytes(actual.encode());result=Path(directory)/'result';result.mkdir()
            receipt=apply_assertion_repairs(material,{'assertion_repair_approval':approval},2,result,app_root=app)
            after=target.read_text();self.assertIn('equivalent_unknown_solver();',after);self.assertNotIn('gold();',after)
            self.assertIn('"new { text }"',after);self.assertIn('fn retained()',after)
            self.assertTrue(receipt['files'][0]['surrounding_production_bytes_preserved'])
            attestation=executed_assertion_attestation(material,{'assertion_repair_approval':approval},2,result,app_root=app)
            self.assertEqual(attestation['embedded_unit_projections']['app/'+repair['path']]['phase'],2)
            target.write_text(after.replace('equivalent_unknown_solver();','changed_after_install();'))
            with self.assertRaisesRegex(ValueError,'production context changed'):
                executed_assertion_attestation(material,{'assertion_repair_approval':approval},2,result,app_root=app)

    def test_embedded_changes_cannot_escape_unit_or_expand_whitelist(self):
        repair=self.policy();files={('app',repair['path']):self.canonical}
        for changes in [dict(old='gold();',new='injected();'),dict(path='meta/src/other.rs'),
                        dict(projection={'policy':'pest_rotate_embedded_test_v1','function':'retained'}),
                        dict(projection=None)]:
            current=dict(repair,**changes)
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                corrected_assertion_files({('app',current['path']):self.canonical},[current],2)
        with self.assertRaises(ValueError):embedded_rust_unit(self.canonical.replace('#[cfg(test)]',''),repair)
        fake='// #[test]\n// fn rotate() { panic!(); }\n'+self.canonical
        self.assertIn('old { text }',embedded_rust_unit(fake,repair)[2])
        doubled=self.canonical.replace('    #[test]\n    fn retained()', '    #[test]\n    fn rotate()')
        with self.assertRaises(ValueError):embedded_rust_unit(doubled,repair)

    def test_portable_unit_binding_cannot_be_removed_or_changed(self):
        repair=self.policy();material={'assertion_repairs':[repair]};receipt=self.approval(repair)
        for mutate in [lambda r:r.pop('embedded_unit_approval'),
                       lambda r:r['embedded_unit_approval']['app/'+repair['path']]['effective_units']['2'].update(sha256='wrong')]:
            changed=copy.deepcopy(receipt);mutate(changed)
            with self.assertRaises(ValueError):validate_portable_assertion_approval(material,changed,'deepswe')


if __name__=='__main__':unittest.main()
