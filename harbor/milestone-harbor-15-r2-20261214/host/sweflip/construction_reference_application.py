"""Consume a separately applied original-reference correction in a new job.

This mapping neither repairs missing images nor admits rejected sources. Existing
source-repair admission and all later construction/release gates still apply.
"""
from copy import deepcopy
from pathlib import Path
from types import MethodType

from .reference_correction_agent import read
from .reference_completion_correction import digest,packaged_correction_metadata,PRIVATE_EVIDENCE_FILES
from . import reference_correction_application_executor as application
from . import reference_correction_application_resume as resumed
from . import reference_correction_application_checkpoint as checkpoint

FORMAT='sweflip.reviewed-reference-application.v1'
REQUIRED={'id','host','source_job','source_repair_admission','source_repair_authorization_binding',
    'original_image_id','frozen_full_completion_image_id','historical_reference_image_id','new_reference_image_id',
    'source_environment','source_status','previous_rejected_job','previous_status','previous_rework_result',
    'application_plan','application_job','application_receipt','reviewed_proposal','independent_approval',
    'complete_source_tree','root_proposal_review','checkpoint_authority','application_code','consumer_code',
    'actual_source_after_canonical','actual_layer','canonical_result','canonical_capture',
    'canonical_assertion_attestation','checkpoint','compatibility_files'}


def validate_application_evidence(row,original,mapping):
    """Read-only complete proof validation, also usable for unpaid preflight."""
    from .construction_reference_mapping import _bound,file_binding
    from .source_repair_admission import verify_construction_admission
    if REQUIRED-set(mapping):raise ValueError('Application mapping missing required evidence: '+str(sorted(REQUIRED-set(mapping))))
    source=Path(row['source_job']).resolve()
    if read(source/'environment.json')!=original:
        raise ValueError('Frozen source environment changed')
    if (row['id']!='e2e-claripy' or row['kind']!='e2e' or row['host']!='einsia-gpu192-4'
            or mapping.get('id')!=row['id'] or mapping.get('host')!=row['host']
            or mapping.get('source_job')!=str(source)
            or mapping.get('source_repair_admission')!=row.get('source_repair_admission')
            or original.get('host')!=row['host']
            or original.get('original_image_id')!=resumed.ORIGINAL
            or original.get('reference_image_id')!='sha256:51f3c9ae111da666961eabfc6eb561c066e62937f23bdc1fd696cb23ab4fa986'
            or original.get('frozen_reference_image_id')!=resumed.FROZEN
            or mapping.get('original_image_id')!=resumed.ORIGINAL
            or mapping.get('frozen_full_completion_image_id')!=resumed.FROZEN
            or mapping.get('historical_reference_image_id')!=original['reference_image_id']
            or mapping.get('new_reference_image_id')!=resumed.CANDIDATE):
        raise ValueError('Application mapping changed exact task/host/source/solver start/history/images')
    admission=verify_construction_admission(row)
    if (not admission or admission.get('accepted') is not False
            or admission['authorization_binding']!=mapping.get('source_repair_authorization_binding')):
        raise ValueError('Application mapping changed rejected-source enrollment or granted source acceptance')
    for name,record in [('environment.json',mapping['source_environment']),('status.json',mapping['source_status'])]:
        if _bound(record)!=(source/name).resolve():
            raise ValueError('Application source evidence belongs to another job')
    previous=Path(mapping['previous_rejected_job']).resolve()
    if previous==source or previous.name!=row['id']:
        raise ValueError('Application mapping omitted the distinct previous failed job')
    for name,record in [('status.json',mapping['previous_status']),('rework-result.json',mapping['previous_rework_result'])]:
        if _bound(record)!=(previous/name).resolve():
            raise ValueError('Application mapping changed prior finding/history evidence')
    plan_path=_bound(mapping['application_plan']);plan=read(plan_path)
    work=Path(plan['application_workspace']).resolve()
    if plan_path!=(work/'application-plan.json'):
        raise ValueError('Application plan workspace changed')
    manifest,trees=application.validate_dossier(work,plan)
    job=Path(mapping['application_job']).resolve()
    if (job in {source,previous} or job.is_relative_to(source) or job.is_relative_to(previous)
            or _bound(mapping['application_receipt'])!=(job/'application-receipt.json')):
        raise ValueError('Application receipt belongs to a historical source job')
    receipt=read(job/'application-receipt.json')
    if (receipt.get('passed') is not True or receipt.get('status')!='awaiting_root_successor_disposition'
            or receipt.get('task_id')!=row['id'] or receipt.get('original_image_id')!=resumed.ORIGINAL
            or receipt.get('base_reference_image_id')!=resumed.FROZEN
            or receipt.get('corrected_reference_image_id')!=resumed.CANDIDATE
            or any(receipt.get(k) is not False for k in ['live_job_modified','original_start_modified','acceptance_granted','successor_installed'])
            or receipt.get('full_native_and_release_gates_still_required') is not True
            or receipt.get('proposal_sha256')!=plan['proposal_sha256']
            or receipt.get('manifest_sha256')!=plan['manifest_sha256']
            or receipt.get('proposed_source_sha256')!=plan['proposed_source_sha256']
            or receipt.get('source_trees_sha256')!=digest(trees)):
        raise ValueError('Application completion receipt has wrong scope or incomplete identity')
    for field,name in [('reviewed_proposal','proposal.json'),('independent_approval','independent-approval.json'),
                       ('complete_source_tree','expected-source-trees.json')]:
        if _bound(mapping[field])!=(work/name).resolve():
            raise ValueError('Application dossier evidence changed: '+field)
    root_review=_bound(mapping['root_proposal_review'])
    if application.sha(root_review.read_bytes())!=plan['root_review']['sha256']:
        raise ValueError('Actual root proposal review changed')
    authority_path=_bound(mapping['checkpoint_authority']);authority=read(authority_path)
    if application.sha(authority_path.read_bytes())!=receipt['authority_sha256']:
        raise ValueError('Actual completed application authority changed')
    codes={'reference_correction_application_executor.py':'executor_sha256',
           'reference_correction_application_resume.py':'resume_executor_sha256',
           'reference_correction_application_checkpoint.py':'checkpoint_executor_sha256'}
    if set(mapping['application_code'])!=set(codes):raise ValueError('Application code inventory changed')
    for name,key in codes.items():
        code=_bound(mapping['application_code'][name])
        if code!=(application.ROOT/'sweflip'/name).resolve() or mapping['application_code'][name]['sha256']!=authority[key]:
            raise ValueError('Actual approved application code changed')
    if _bound(mapping['consumer_code'])!=Path(__file__).resolve():
        raise ValueError('Application reference consumer code changed')
    for name,wanted in receipt['completed_evidence_sha256'].items():
        path=job/name
        if (path.is_symlink() or not path.resolve().is_relative_to(job)
                or application.sha(path.read_bytes())!=wanted):
            raise ValueError('Completed native/application evidence changed: '+name)
    expected_files={'actual_source_after_canonical':'checkpoint-source-after-canonical.json',
        'actual_layer':'resume-layer-audit.json',
        'canonical_result':'execution/unchanged-original-canonical/result.json',
        'canonical_capture':'execution/unchanged-original-canonical/capture.json',
        'canonical_assertion_attestation':'execution/unchanged-original-canonical/canonical-upstream-executed-attestation.json'}
    for field,name in expected_files.items():
        if _bound(mapping[field])!=(job/name).resolve():raise ValueError('Actual application evidence path changed')
    measured=read(job/'checkpoint-source-after-canonical.json')
    if measured.get('tree')!=trees['after'] or measured.get('returncode')!=0:
        raise ValueError('Actual complete corrected source tree differs')
    inspected=read(job/'resume-image-inspection.json')
    resumed.validate_metadata(inspected['base'],inspected['candidate'],receipt['metadata_disposition'])
    layer=read(job/'resume-layer-audit.json')
    if layer['diff_id']!=inspected['candidate']['RootFS']['Layers'][-1]:
        raise ValueError('Actual corrected production-only layer changed')
    application.validate_layer_members(layer['members'],plan['production_paths'],trees['after'])
    before,after=read(job/'controls-before.json'),read(job/'resume-controls-after.json')
    application.validate_control_record(before,authority['required_before_checks'])
    application.validate_control_record(after,authority['required_after_checks'])
    if receipt['before_controls']!=before['record'] or receipt['after_controls']!=after['record']:
        raise ValueError('Actual control evidence differs from application receipt')
    native,inventory=checkpoint.validate_native(job,plan,trees)
    if receipt['canonical_inventory']!=sorted(inventory) or receipt['canonical_passed'] is not True:
        raise ValueError('Actual complete canonical identity changed')
    image_checkpoint=mapping['checkpoint']
    if (image_checkpoint!=receipt['checkpoint'] or image_checkpoint['image_id']!=resumed.CANDIDATE
            or image_checkpoint['archive']!='/mnt/jfs/home/niufang/sweflip/runtime-cache/images/'+resumed.CANDIDATE[7:]+'.tar.gz'
            or image_checkpoint.get('gzip_verified') is not True or image_checkpoint.get('bytes',0)<=0):
        raise ValueError('Actual immutable image checkpoint changed')
    compatibility=mapping['compatibility_files']
    if set(compatibility)!=set(PRIVATE_EVIDENCE_FILES):raise ValueError('Four provenance files required')
    roots={_bound(record).parent for record in compatibility.values()}
    if len(roots)!=1:raise ValueError('Provenance files belong to different staging directories')
    staged=roots.pop()
    for name,record in compatibility.items():
        if _bound(record)!=(staged/name).resolve():raise ValueError('Provenance filename changed')
    effective=deepcopy(original)
    effective.update(reference_image_id=resumed.CANDIDATE,historical_reference_image_id=original['reference_image_id'],
        frozen_reference_image_id=resumed.FROZEN,
        reference_completion_correction=read(staged/'reference-completion-correction-receipt.json'),
        reference_implementation='Separately reviewed original-reference application; historical completion preserved')
    packaged_correction_metadata(staged,effective)
    if (read(staged/'reference-completion-correction.json')!=read(work/'proposal.json')
            or read(staged/'reference-completion-correction-approval.json')!=read(work/'independent-approval.json')):
        raise ValueError('Compatible provenance differs from actual approved application')
    controls=read(staged/'reference-completion-correction-controls.json')
    if any(controls[k]!=after[k] for k in ['stdout','stderr']) or controls['control_exit_code']!=after['returncode']:
        raise ValueError('Compatible provenance fabricated actual control output')
    hashes={p['path']:dict(before=p['original_sha256'],after=trees['after'][p['path']])
        for p in read(work/'proposal.json')['patches']}
    compatible_receipt=read(staged/'reference-completion-correction-receipt.json')
    if (controls.get('source_hashes')!=hashes or compatible_receipt.get('source_hashes')!=hashes
            or compatible_receipt.get('actual_application_receipt')!=mapping['application_receipt']):
        raise ValueError('Compatible provenance changed actual source/application binding')
    if verify_construction_admission(row)['authorization_binding']!=admission['authorization_binding']:
        raise ValueError('Source enrollment changed during validation')
    return effective


def apply_reviewed_application_reference(row,original,mapping,binding):
    if (mapping.get('format')!=FORMAT or mapping.get('root_reviewed') is not True
            or mapping.get('status')!='approved_application_reference'
            or mapping.get('scope')!='construction_reference_only'):
        raise ValueError('Application reference needs explicit root mapping review')
    effective=validate_application_evidence(row,original,mapping)
    effective['construction_reference_mapping']=dict(mapping_file=deepcopy(binding),
        application_receipt=deepcopy(mapping['application_receipt']),construction_only=True,
        original_image_id=resumed.ORIGINAL,historical_reference_image_id=original['reference_image_id'],
        new_reference_image_id=resumed.CANDIDATE,source_status_accepted=False,
        source_repair_admission=deepcopy(row['source_repair_admission']),checkpoint=deepcopy(mapping['checkpoint']))
    return effective


def install_provenance(row,job,mapping,effective):
    """Only an explicitly NEW successor may receive validated provenance bytes."""
    from .construction_reference_mapping import _bound
    job=Path(job)
    absolute=job.absolute();resolved=job.resolve()
    forbidden=[Path(row['source_job']).resolve(),Path(mapping['previous_rejected_job']).resolve(),
               Path(mapping['application_job']).resolve()]
    if (absolute!=resolved or any(resolved==p or resolved.is_relative_to(p) for p in forbidden)):
        raise ValueError('Cannot write application provenance into historical/source/application jobs')
    pending=[]
    for name,record in mapping['compatibility_files'].items():
        source=_bound(record);target=job/name
        if target.is_symlink() or (target.exists() and target.read_bytes()!=source.read_bytes()):
            raise ValueError('Existing successor provenance conflicts: '+name)
        if not target.exists():pending.append((target,source.read_bytes()))
    if pending and any((job/name).exists() for name in
        ['execution','baseline.json','observations.json','generation-source.json','validation-snapshot.json']):
        raise ValueError('Cannot retrofit application provenance into an already executed historical job')
    job.mkdir(parents=True,exist_ok=True)
    for target,body in pending:
        with target.open('xb') as output:output.write(body)
    packaged_correction_metadata(job,effective)


def bind_application_reference(remote,row):
    """Bind only this explicitly mapped remote to the already-applied reference.

    No shared corrector method, class or old audit folder is modified. Every
    prepare call independently revalidates the complete application proof.
    """
    from .construction_reference_mapping import _bound,construction_environment
    binding=row.get('construction_reference_mapping')
    if not binding or read(_bound(binding)).get('format')!=FORMAT:
        raise ValueError('Application prepare override requires its exact explicit mapping format')
    frozen_row=deepcopy(row)
    def prepare_applied(self):
        expected=construction_environment(frozen_row)
        actual=read(Path(self.job)/'environment.json')
        if actual!=expected:
            raise ValueError('Application successor environment drifted before prepare')
        metadata=packaged_correction_metadata(self.job,expected)
        if (not metadata or metadata['corrected_reference_image_id']!=resumed.CANDIDATE
                or metadata['original_image_id']!=resumed.ORIGINAL
                or metadata['frozen_reference_image_id']!=resumed.FROZEN):
            raise ValueError('Applied reference provenance differs before prepare')
        image=self.shell(['docker','image','inspect','--format','{{.Id}}',expected['reference_image_id']],timeout=30).strip()
        if image!=resumed.CANDIDATE:
            raise ValueError('Applied immutable reference image differs before prepare')
        self.reference_image=image
        return expected
    remote.prepare_reference=MethodType(prepare_applied,remote)
