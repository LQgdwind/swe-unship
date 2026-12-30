"""Attribute author-time status without changing the authored obligations."""
import copy
import hashlib
import json
import re

PREFIX='AUTHORING-STATUS PROVENANCE v1: '


def annotate(spec,material,current_identity,report,approval):
    """Annotate only status metadata after all six current test bodies ran.

    This never asserts quality, semantic validity, approval or publication. All
    original words remain literal and independent reviewers see both receipts
    and the complete original text. It is not a replacement for any gate.
    """
    if current_identity.get('passed') is not True:
        return spec,material,None
    required={f'{state}-{group}' for state in ['round1','round2']
              for group in ['legacy_p2f','new_f2p','p2p']}
    runs=report.get('runs',{})
    if not required<=set(runs) or any(not runs[key].get('ok') or
            runs[key].get('native_infrastructure_errors') for key in required):
        return spec,material,None
    ns,nm=copy.deepcopy(spec),copy.deepcopy(material)
    changes=[];existing_annotations=[]
    # The controller records reality only. A successful infrastructure call is
    # not necessarily a passing behavioral assertion or approved correction.
    current=dict(current_material_test_identity=current_identity,
        actual_native_outcomes={key:dict(ok=runs[key].get('ok'),
            outcome_counts={value:list(runs[key].get('statuses',{}).values()).count(value)
                            for value in sorted(set(runs[key].get('statuses',{}).values()))},
            test_sha256=runs[key].get('test_sha256',{})) for key in sorted(required)},
        actual_assertion_approval=dict(required=approval.get('required'),
            present=approval.get('present'),matches_current_policy=approval.get('matches_current_policy'),
            passed=approval.get('receipt',{}).get('passed'),
            policy_sha256=approval.get('receipt',{}).get('policy_sha256')),
        review_or_release_approval_inferred=False)
    identity=hashlib.sha256(json.dumps(current,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    introduction=(PREFIX+'The following literal authoring narrative was written before later controller '
        'stages. Its statements about execution/approval pending at author time describe that time, '
        'not the availability of the separately supplied current controller records. All embedded '
        'behavioral requirements remain binding. The attached authoring_status_execution_receipt '
        'records the actual completed six current-byte invocations and their real outcome counts; '
        'execution does not imply behavioral success, semantic coverage, assertion approval or release. '
        'Read the actual controller_assertion_approval receipt for approval, including absence/failure. '
        'Every independent quality/critical/scope/public/export gate remains mandatory. '
        'ORIGINAL AUTHORING TEXT (retained verbatim):\n')
    def status_text(value,path):
        if not isinstance(value,str):return value
        if value.startswith(PREFIX):
            existing_annotations.append(dict(document=path[0],path=path[1:],
                annotated_sha256=hashlib.sha256(value.encode()).hexdigest()))
            return value
        prospective=bool(re.search(r'pending|prospective|not yet|not been|remain.*execut|requires? fresh|'
            r'no execution|not executed|precede|pre-supplement|unexecuted|unmeasured|do not attest',value,re.I))
        native=bool(re.search(r'execut|measur|approval|attest|validation|native|preservation run',value,re.I))
        if not (prospective and native):return value
        revised=introduction+value
        changes.append(dict(document=path[0],path=path[1:],original_text=value,
            original_sha256=hashlib.sha256(value.encode()).hexdigest(),
            annotated_sha256=hashlib.sha256(revised.encode()).hexdigest()))
        return revised
    def metadata(value,path):
        if isinstance(value,dict):
            return {key:(status_text(child,path+[key]) if key in {
                'measurement_status','current_validation_status','validation_status'}
                else metadata(child,path+[key])) for key,child in value.items()}
        if isinstance(value,list):return [metadata(child,path+[i]) for i,child in enumerate(value)]
        return value
    contract=ns.get('sections',{}).get('04_contract',{})
    if isinstance(contract,dict) and 'test_protocol' in contract:
        contract['test_protocol']=metadata(contract['test_protocol'],['spec','sections','04_contract','test_protocol'])
    for document,value in [('spec',ns),('material',nm)]:
        for key in ['validation_notes','construction_history']:
            if isinstance(value.get(key),list):
                value[key]=[status_text(text,[document,key,i]) for i,text in enumerate(value[key])]
    if not changes and not existing_annotations:return spec,material,None
    return ns,nm,dict(protocol='authoring-status-execution-annotation-v1',current_receipt_sha256=identity,
        current_execution=current,changes=changes,previous_annotations_retained=existing_annotations,
        original_text_retained_verbatim=True,
        behavioral_and_executable_fields_changed=False,independent_review_still_required=True)
