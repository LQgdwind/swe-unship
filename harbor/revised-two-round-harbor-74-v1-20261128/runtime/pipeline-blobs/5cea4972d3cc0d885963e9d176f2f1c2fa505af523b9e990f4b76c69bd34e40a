"""Bind approved in-memory workflow evaluation copies to frozen canonical YAML."""
import hashlib
from .e2e_worker import corrected_assertion_files,assertion_policy_hash


def check_workflow_copies(canonical,repairs):
    from .sweeper_remote import yaml
    if not isinstance(canonical,str):raise ValueError('Missing canonical workflow YAML')
    if any(r.get('root')!='official_tests' or r.get('path')!='workflows.yaml' for r in repairs):
        raise ValueError('Workflow correction may target only frozen workflows.yaml')
    original=yaml.safe_load(canonical)
    def structure(value):
        if not isinstance(value,dict) or set(value)!={'workflows'} or not isinstance(value['workflows'],list):
            raise ValueError('Invalid official workflow structure')
        rows=value['workflows'];ids=[r.get('id') for r in rows]
        if not all(isinstance(n,str) and n for n in ids) or len(ids)!=len(set(ids)):
            raise ValueError('Invalid or duplicate workflow identity')
        for row in rows:
            if not isinstance(row.get('steps'),list) or not row['steps']:
                raise ValueError('Workflow must retain executable steps')
        return [{k:v for k,v in row.items() if k!='steps'} for row in rows]
    before=structure(original);files={('official_tests','workflows.yaml'):canonical};copies={}
    for phase in [1,2]:
        text=corrected_assertion_files(files,repairs,phase)[('official_tests','workflows.yaml')]
        if structure(yaml.safe_load(text))!=before:
            raise ValueError('Workflow correction changed identities/order or metadata')
        copies[phase]=text
    return copies


def effective_workflow_source(row,material,request,state):
    canonical=row['source_row']['workflows'];repairs=(material or {}).get('assertion_repairs',[])
    if not repairs:return canonical,{}
    from .assertion_repairs import validate_portable_assertion_approval
    receipt=validate_portable_assertion_approval(material,request.get('assertion_repair_approval'),'sweeper')
    if receipt['canonical_test_files']!={'official_tests/workflows.yaml':canonical}:
        raise ValueError('Approved workflow canonical differs from frozen benchmark row')
    phase=2 if state=='round2' or request.get('enable_reviewed_subcase_retirements') else 1
    text=check_workflow_copies(canonical,repairs)[phase];key='official_tests/workflows.yaml';digest=hashlib.sha256(text.encode()).hexdigest()
    if receipt['effective_source_sha256'][str(phase)]!={key:digest}:
        raise ValueError('Effective workflow source does not match approved bytes')
    return text,dict(phase=phase,policy_sha256=assertion_policy_hash(repairs),canonical_source_sha256=receipt['canonical_source_sha256'],effective_source_sha256={key:digest},frozen_upstream_artifacts_modified=False,evaluation_assertions_corrected=True)
