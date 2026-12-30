import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from sweflip.mongita_boundary_semantics_review import (POLICY,digest,collect_mongita_boundary_source,native_mongita_boundary_source,review_mongita_boundary_sources)
from sweflip.bulk_review import save

class MongitaBoundarySemantics(unittest.TestCase):
 def fixture(self,root,state):
  app=root/('app-'+state);app.mkdir();(app/'boundary.py').write_bytes(b'# coding: latin-1\r\n# caf\xe9\r\nclass Boundary: pass\r\n')
  out=root/state;out.mkdir();receipt=collect_mongita_boundary_source({'mongita_boundary_semantics_review_policy':POLICY},out,state=state,group='p2p',app=app)
  material={'test_files':{'tests/test_boundary.py':'pass'},'groups':{'p2p':{'tests':[{'id':'boundary'}]}}}
  save(out/'result.json',dict(ok=True,state=state,group='p2p',test_sha256={'tests/test_boundary.py':digest(b'pass')},statuses={'boundary':'PASSED'},mongita_boundary_semantics_collection=receipt))
  lineage=dict(payload_identity='actual',image='actual-'+state,action='test',state=state,group='p2p');identity=digest(json.dumps([lineage[k]for k in ['payload_identity','image','action','state','group']]).encode());lineage['invocation_identity']=identity;save(out/'execution-lineage.json',lineage);save(out/'identity.json',identity);(out/'stdout.txt').write_text('actual native outcomes')
  return out,material
 def test_original_source_encoding_and_lineage_are_bound(self):
  with tempfile.TemporaryDirectory()as d:
   out,m=self.fixture(Path(d),'round1');value=native_mongita_boundary_source(out,m,'round1');self.assertIn('café',value['files']['boundary.py']['content'])
   lineage=json.loads((out/'execution-lineage.json').read_text());lineage['image']='substituted';save(out/'execution-lineage.json',lineage)
   with self.assertRaisesRegex(ValueError,'lineage'):native_mongita_boundary_source(out,m,'round1')
 def test_tampered_decoded_source_and_missing_outcome_fail(self):
  for defect in ['content','outcome']:
   with self.subTest(defect=defect),tempfile.TemporaryDirectory()as d:
    out,m=self.fixture(Path(d),'round1')
    if defect=='content':
     p=out/'mongita_boundary-semantics-source.json';v=json.loads(p.read_text());v['files']['boundary.py']['content']='forged';p.write_text(json.dumps(v));result=json.loads((out/'result.json').read_text());result['mongita_boundary_semantics_collection']['bundle_sha256']=digest(p.read_bytes());save(out/'result.json',result)
    else:
     v=json.loads((out/'result.json').read_text());v['statuses']['boundary']='FAILED';save(out/'result.json',v)
    with self.assertRaises(ValueError):native_mongita_boundary_source(out,m,'round1')
 def test_vendor_testnamed_hidden_and_resource_files_are_not_excluded(self):
  import base64
  with tempfile.TemporaryDirectory()as d:
   root=Path(d);app=root/'app';app.mkdir();out=root/'result';out.mkdir()
   raw_by_name={'vendor/mongita/test_boundary.py':b'def update_one(): raise RuntimeError("retired")\n',
    'tests/mongita/runtime.pyw':b'def update_many(): raise RuntimeError("retired")\n',
    '.implementation/runtime':b'# coding: latin-1\nlabel="caf\xe9"\n',
    'build/resources.bin':bytes(range(256))}
   for name,raw in raw_by_name.items():
    p=app/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
   collect_mongita_boundary_source({'mongita_boundary_semantics_review_policy':POLICY},out,state='round2',group='p2p',app=app)
   value=json.loads((out/'mongita_boundary-semantics-source.json').read_bytes())
   self.assertEqual(set(value['files']),set(raw_by_name))
   for name,raw in raw_by_name.items():self.assertEqual(base64.b64decode(value['files'][name]['raw_base64']),raw)
 def test_semantic_gate_requires_actual_boundary_and_accepts_proxy_assessment(self):
  for valid in [True,False]:
   with self.subTest(valid=valid),tempfile.TemporaryDirectory()as d:
    root=Path(d);first,m=self.fixture(root,'round1');second,_=self.fixture(root,'round2');verdict=dict(passed=valid,evidence_sufficient=True,retired_update_lookup_boundaries_present=valid,source_paths_reviewed=['boundary.py'],blockers=[]if valid else[{'path':'boundary.py','quote':'class Boundary: pass','reason':'Ordinary callable fallback, not boundary'}],needed_paths=[])
    with patch('sweflip.requirements_audit.model_call',return_value=verdict)as model:r=review_mongita_boundary_sources(root/'job',{'original_task':'Attribute access nests subcollections.'},{},m,first,second)
    self.assertEqual(r['passed'],valid);self.assertIn('INCLUDING a legitimate Collection-derived proxy',model.call_args.args[2]);self.assertFalse(r['reference_source_match_required'])
 def test_round1_generated_failure_is_diagnostic_but_final_failure_still_rejects(self):
  with tempfile.TemporaryDirectory()as d:
   root=Path(d);first,m=self.fixture(root,'round1');second,_=self.fixture(root,'round2')
   value=json.loads((first/'result.json').read_text());value['statuses']['boundary']='FAILED';value['native_infrastructure_errors']=['diagnostic fixture import error'];save(first/'result.json',value)
   decision=dict(passed=True,evidence_sufficient=True,retired_update_lookup_boundaries_present=True,source_paths_reviewed=['boundary.py'],blockers=[],needed_paths=[])
   with patch('sweflip.requirements_audit.model_call',return_value=decision)as model:r=review_mongita_boundary_sources(root/'job',{'original_task':'original tests score round1'},{},m,first,second,round1_semantics_required=False)
   self.assertTrue(r['passed']);data=model.call_args.args[3];self.assertFalse(data['actual_native_source_by_phase']['round1']['generated_p2p_required_for_acceptance']);self.assertEqual(data['actual_native_source_by_phase']['round1']['runtime_outcomes']['boundary'],'FAILED')
   value=json.loads((second/'result.json').read_text());value['statuses']['boundary']='FAILED';save(second/'result.json',value)
   with self.assertRaises(ValueError):review_mongita_boundary_sources(root/'job',{'original_task':'original tests score round1'},{},m,first,second,round1_semantics_required=False)

 def test_export_logical_final_stays_strict_when_native_state_is_round1(self):
  with tempfile.TemporaryDirectory()as d:
   root=Path(d);left=root/'initial';left.mkdir();right=root/'final';right.mkdir();first,m=self.fixture(left,'round1');second,_=self.fixture(right,'round1')
   value=json.loads((first/'result.json').read_text());value['statuses']['boundary']='FAILED';save(first/'result.json',value)
   verdict=dict(passed=True,evidence_sufficient=True,retired_update_lookup_boundaries_present=True,source_paths_reviewed=['boundary.py'],blockers=[],needed_paths=[])
   with patch('sweflip.requirements_audit.model_call',return_value=verdict):result=review_mongita_boundary_sources(root/'job',{'original_task':'Original-only first score'},{},m,first,second,round2_native_state='round1',round1_semantics_required=False)
   self.assertTrue(result['passed'])
   value=json.loads((second/'result.json').read_text());value['statuses']['boundary']='FAILED';save(second/'result.json',value)
   with self.assertRaises(ValueError):review_mongita_boundary_sources(root/'job',{'original_task':'Original-only first score'},{},m,first,second,round2_native_state='round1',round1_semantics_required=False)

if __name__=='__main__':unittest.main()
