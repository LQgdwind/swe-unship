import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from sweflip.e2e_worker import assertion_policy_hash, executed_assertion_attestation


class ExecutedAssertionAttestationTests(TestCase):
    def test_rejects_tampering_and_wrong_phase_after_real_file_execution(self):
        with TemporaryDirectory() as directory:
            root=Path(directory);app=root/'app';app.mkdir()
            path=app/'test_contract.py'
            canonical='assert 2 + 2 == 4\n'
            effective='assert 3 + 3 == 6\n'
            repair=dict(root='app',path=path.name,old=canonical,new=effective,phases=[2])
            material={'assertion_repairs':[repair]}
            digest=lambda text:hashlib.sha256(text.encode()).hexdigest()
            request={'assertion_repair_approval':dict(passed=True,
                policy_sha256=assertion_policy_hash([repair]),
                canonical_source_sha256={'app/'+path.name:digest(canonical)},
                effective_source_sha256={'1':{'app/'+path.name:digest(canonical)},
                    '2':{'app/'+path.name:digest(effective)}})}
            path.write_bytes(effective.encode())
            exec(path.read_text(),{})
            receipt=executed_assertion_attestation(material,request,2,root,app_root=app)
            self.assertTrue(receipt['verified_after_native_execution'])
            self.assertEqual(receipt['effective_source_sha256'],{'app/'+path.name:digest(effective)})
            with self.assertRaisesRegex(ValueError,'differ'):
                executed_assertion_attestation(material,request,1,root,app_root=app)
            path.write_text('assert True\n',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'differ'):
                executed_assertion_attestation(material,request,2,root,app_root=app)

    def test_unapproved_policy_cannot_get_attested(self):
        with self.assertRaisesRegex(ValueError,'matching approval'):
            executed_assertion_attestation({'assertion_repairs':[{'id':'x'}]}, {},1,'.')
