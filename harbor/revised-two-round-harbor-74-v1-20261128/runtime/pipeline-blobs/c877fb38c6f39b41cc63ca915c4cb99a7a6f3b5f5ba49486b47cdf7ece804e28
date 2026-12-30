"""Opt-in, independently reviewed reference completions; never solver patches.

Only construction adapters call this module from prepare_reference(). Solver
grading selects its supplied image directly and does not call that entry point.
"""
import base64
from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import uuid
import zlib

POLICY='reference-completion-correction.v1'
PRIVATE_EVIDENCE_FILES=('reference-completion-correction.json',
    'reference-completion-correction-approval.json','reference-completion-correction-controls.json',
    'reference-completion-correction-receipt.json')


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def validate_proposal(proposal,identity,environment):
    if proposal.get('version')!=POLICY or proposal.get('task_id')!=identity:
        raise ValueError('Reference correction task/version mismatch')
    if not proposal.get('authorization') or not proposal.get('reason') or not proposal.get('original_requirement_quote'):
        raise ValueError('Reference correction requires authorization and original public grounding')
    for key in ['base_reference_image_id','original_image_id']:
        if not re.fullmatch(r'sha256:[a-f0-9]{64}',proposal.get(key,'')):
            raise ValueError('Reference correction requires immutable image IDs')
    if proposal['original_image_id']!=environment['original_image_id']:
        raise ValueError('Original solver start image differs')
    if proposal['base_reference_image_id']!=environment.get('frozen_reference_image_id',environment['reference_image_id']):
        raise ValueError('Reference correction cannot silently stack on another completion')
    patches=proposal.get('patches')
    if not isinstance(patches,list) or not patches:
        raise ValueError('Reference correction requires exact production patches')
    seen=set()
    for patch in patches:
        path=PurePosixPath(patch.get('path',''))
        if (not str(path) or path.is_absolute() or '..' in path.parts or '\\' in patch['path']
            or any(part.lower() in {'.git','test','tests','__tests__','spec','specs','node_modules','vendor'} for part in path.parts)
            or path.name in {'setup.sh','test.sh','grader.py','config.json','conftest.py'}
            or path.name.startswith(('test_','.')) or str(path) in seen):
            raise ValueError('Reference correction must target unique production source paths')
        seen.add(str(path))
        if not re.fullmatch('[a-f0-9]{64}',patch.get('original_sha256','')):
            raise ValueError('Reference correction requires complete preimage source hash')
        if not isinstance(patch.get('old'),str) or not patch['old'] or not isinstance(patch.get('new'),str):
            raise ValueError('Reference correction requires exact old/new source')
    if not isinstance(proposal.get('controls',{}).get('python'),str) or not proposal['controls']['python'].strip():
        raise ValueError('Reference correction requires independently reviewed executable controls')


def apply_exact_sources(files,patches):
    output=dict(files)
    for patch in patches:
        before=output[patch['path']]
        if hashlib.sha256(before.encode()).hexdigest()!=patch['original_sha256'] or before.count(patch['old'])!=1:
            raise ValueError('Reference correction source/anchor mismatch: '+patch['path'])
        output[patch['path']]=before.replace(patch['old'],patch['new'],1)
    return output


def packaged_correction_metadata(folder, environment=None):
    """Verify construction provenance only; never apply a patch to a solver."""
    folder=Path(folder)
    present=[(folder/name).exists() for name in PRIVATE_EVIDENCE_FILES]
    expected=bool((environment or {}).get('reference_completion_correction'))
    if not any(present) and not expected:return None
    if not all(present):raise ValueError('Versioned reference completion evidence is incomplete')
    proposal,approval,controls,receipt=[json.loads((folder/name).read_text(encoding='utf-8'))
        for name in PRIVATE_EVIDENCE_FILES]
    identity=digest(proposal)
    if (receipt.get('proposal_sha256')!=identity or approval.get('proposal_sha256')!=identity
            or receipt.get('passed') is not True or approval.get('passed') is not True
            or any(approval.get(key) is not True for key in
                ('original_requirement_grounded','patches_minimal','controls_meaningful'))
            or approval.get('blockers')
            or receipt.get('independent_approval')!={k:v for k,v in approval.items() if k!='proposal_sha256'}):
        raise ValueError('Versioned reference completion approval identity differs')
    try:outcome=json.loads(controls['stdout'].strip().splitlines()[-1])
    except (KeyError,ValueError,IndexError) as error:
        raise ValueError('Versioned reference completion controls are missing') from error
    if controls.get('control_exit_code')!=0 or outcome.get('passed') is not True or receipt.get('control_results')!=outcome:
        raise ValueError('Versioned reference completion controls failed or differ')
    if (receipt.get('base_reference_image_id')!=proposal.get('base_reference_image_id')
            or receipt.get('original_image_id')!=proposal.get('original_image_id')
            or not re.fullmatch('sha256:[a-f0-9]{64}',receipt.get('corrected_reference_image_id',''))
            or receipt.get('source_hashes')!=controls.get('source_hashes')
            or any(controls.get('source_hashes',{}).get(edit['path'],{}).get('before')!=edit['original_sha256']
                for edit in proposal['patches'])):
        raise ValueError('Versioned reference completion source/image lineage differs')
    if environment is not None:
        validate_proposal(proposal,proposal['task_id'],environment)
        if (environment.get('reference_image_id')!=receipt.get('corrected_reference_image_id')
                or environment.get('reference_completion_correction')!=receipt):
            raise ValueError('Versioned reference completion environment differs')
    return dict(version=proposal['version'],task_id=proposal['task_id'],proposal_sha256=identity,
        frozen_reference_image_id=proposal['base_reference_image_id'],
        corrected_reference_image_id=receipt['corrected_reference_image_id'],
        original_image_id=proposal['original_image_id'],construction_only=True,
        solver_code_patch=False,original_benchmark_score_equivalent=False)


def seed_persistent_correction(folder,job):
    """Carry only the exact authorized construction proposal into a successor."""
    authority=Path(folder)/'reference-completion-authority.json'
    if not authority.exists():return
    record=json.loads(authority.read_text(encoding='utf-8'))
    proposal=record['proposal']
    if record.get('proposal_sha256')!=digest(proposal) or proposal.get('task_id')!=Path(folder).name:
        raise ValueError('Persistent reference correction authority identity differs')
    snapshot=json.loads((Path(folder)/'snapshot.json').read_text(encoding='utf-8'))
    environment=json.loads((Path(job)/'environment.json').read_text(encoding='utf-8'))
    if snapshot['row']['id']!=proposal['task_id'] or environment['host']!=record['host']:
        raise ValueError('Persistent correction task or host differs')
    history=Path(folder)/'pre-assertion-correction-candidate.json'
    if history.exists() and environment.get('reference_image_id')!=proposal['base_reference_image_id']:
        # A successor is seeded from the frozen release, which can predate the
        # official rebuilt preimage used by the approved correction. Restore
        # only a complete matching construction cache, never candidate verdicts.
        prior=Path(json.loads(history.read_text(encoding='utf-8'))['path'])
        prior_env_path=prior/'environment.json'
        if prior_env_path.exists() and all((prior/name).exists() for name in PRIVATE_EVIDENCE_FILES):
            prior_env=json.loads(prior_env_path.read_text(encoding='utf-8'))
            metadata=packaged_correction_metadata(prior,prior_env)
            if (metadata['proposal_sha256']==record['proposal_sha256']
                    and prior_env.get('host')==environment['host']
                    and prior_env.get('original_image_id')==environment['original_image_id']):
                from .bulk_review import save
                save(Path(job)/'reference-cache-recovery-prior-environment.json',environment)
                for name in PRIVATE_EVIDENCE_FILES:
                    save(Path(job)/name,json.loads((prior/name).read_text(encoding='utf-8')))
                save(Path(job)/'environment.json',prior_env)
                for name in ['generation-source.json','context.json']:
                    if (prior/name).exists():
                        save(Path(job)/name,json.loads((prior/name).read_text(encoding='utf-8')))
                save(Path(job)/'reference-cache-recovery.json',dict(source=str(prior),
                    reviewed_metadata=metadata,quality_or_native_or_solver_scores_reused=False,
                    current_candidate_all_gates_required=True,immutable_image_inspection_required=True))
                environment=prior_env
    validate_proposal(proposal,proposal['task_id'],environment)
    # Only an exactly matching, fully verified construction cache may carry its
    # image/environment provenance; no candidate quality, native or scoring
    # verdict is reused. prepare_reference independently inspects the image.
    from .bulk_review import save
    save(Path(job)/'reference-completion-correction.json',proposal)


def compact_correction_diagnostics(result):
    # Diagnostic command output can contain megabytes of tsc --listFiles and
    # passing test output, repeated in both proposal and receipt. Preserve all
    # executable controls, source pre/postimages, decisions and check results;
    # the complete execution logs stay in the original durable artifacts.
    def compact_logs(value,path=()):
        if isinstance(value,dict):return {k:compact_logs(v,path+(k,)) for k,v in value.items()}
        if isinstance(value,list):return [compact_logs(v,path+(str(i),)) for i,v in enumerate(value)]
        if (isinstance(value,str) and len(value)>6000 and path[-1:] in {('stdout',),('stderr',)}
                and 'records' in path):
            return dict(diagnostic_log_sample_only=True,characters=len(value),
                full_log_sha256=hashlib.sha256(value.encode()).hexdigest(),
                prefix=value[:1500],suffix=value[-1500:],
                full_record_retained_in_original_artifact=True,
                sample_is_not_an_execution_pass_or_obligation_waiver=True)
        if isinstance(value,str) and len(value)>24000 and path[-1:]==('junit',) and 'records' in path:
            import xml.etree.ElementTree as ET
            document=ET.fromstring(value)
            cases=[node for node in document.iter() if node.tag.rsplit('}',1)[-1]=='testcase']
            nonpassing=[ET.tostring(node,encoding='unicode') for node in cases
                if any(child.tag.rsplit('}',1)[-1] in {'error','failure','skipped'} for child in node)]
            return dict(diagnostic_junit_summary_only=True,test_cases=len(cases),
                nonpassing_cases=nonpassing,full_report_sha256=hashlib.sha256(value.encode()).hexdigest(),
                characters=len(value),full_report_retained_in_original_artifact=True,
                summary_is_not_an_execution_pass_or_obligation_waiver=True)
        return value
    return compact_logs(result)


def correction_evidence(job):
    marker=Path(job)/'contract-audit-source.json'
    if not marker.exists():return {}
    provenance=json.loads(marker.read_text(encoding='utf-8'));folder=Path(provenance['audit_folder'])
    result={}
    for name in ['reference-completion-authority.json','reference-completion-correction-receipt.json']:
        path=folder/name
        if path.exists():result[name]=json.loads(path.read_text(encoding='utf-8'))
    for name in ['reference-completion-correction.json','reference-completion-correction-receipt.json']:
        path=Path(job)/name
        if path.exists():result['current-'+name]=json.loads(path.read_text(encoding='utf-8'))
    return compact_correction_diagnostics(result)


def maybe_correct_reference(remote):
    """Build a separate completion only when an exact task-local opt-in exists."""
    from .bulk_review import save
    from .requirements_audit import read,model_call
    request=remote.job/'reference-completion-correction.json'
    if not request.exists():return
    marker=remote.job/'contract-audit-source.json'
    if not marker.exists():raise ValueError('Reference correction requires post-publication repair provenance')
    folder=Path(read(marker)['audit_folder'])
    proposal=read(request);environment=read(remote.job/'environment.json')
    validate_proposal(proposal,remote.row['id'],environment)
    identity=digest(proposal);receipt_path=remote.job/'reference-completion-correction-receipt.json'
    save(folder/'reference-completion-authority.json',dict(proposal=proposal,proposal_sha256=identity,
        host=environment['host'],task_id=remote.row['id'],construction_only=True,acceptance_granted=False))
    if receipt_path.exists():
        receipt=read(receipt_path)
        if receipt.get('proposal_sha256')!=identity:
            raise ValueError('Different correction proposal requires an archived successor candidate')
        image=receipt['corrected_reference_image_id']
        actual=remote.shell(['docker','image','inspect','--format','{{.Id}}',image],timeout=30).strip()
        if actual!=image:raise ValueError('Corrected completion image identity differs')
        if receipt.get('passed') is not True or not receipt.get('independent_approval',{}).get('passed'):
            raise ValueError('Corrected completion lacks successful controls/independent approval')
        remote.reference_image=image
        save(folder/'reference-completion-correction-receipt.json',receipt)
        return
    paths=[patch['path'] for patch in proposal['patches']]
    source_code='import json,pathlib; print(json.dumps({name:(pathlib.Path("/app")/name).read_text() for name in '+repr(paths)+'}))'
    before=json.loads(remote.shell(['docker','run','--rm','--network','none','--entrypoint','python3',proposal['base_reference_image_id'],'-c',source_code],timeout=60))
    after=apply_exact_sources(before,proposal['patches'])
    original_context=read(folder/'original/generation-source.json')
    approval=model_call(folder,'reference-completion-correction-approval-'+identity[:24],
        '''Independently approve or reject a VERSIONED corrected reference completion. This is not a solver patch,
test correction, or modification of the frozen historical gold baseline. Original round1 task and start image,
all old artifacts and scores remain unchanged. User authorized repair of the affected tasks and explicit
versioned correction of proven original reference defects. Read the full original task, exact complete source
preimages and proposed postimages, precise patch and controls. Approve ONLY correction of a proven original
public obligation, with no new hidden requirement, dependency/runner/test/config change or weakening. Reject
controls that fabricate success, hide real exceptions or bypass production. Require actual positive and
negative semantic controls for the defect and retained adjacent behavior. This permits reference construction
only. It never supplies gold code to a solver or rewrites solver code at grading. Full native original tests,
Flip native matrix, independent critical/scope/public contract and exported smoke must still run on the new
completion before release. Do not claim those subsequent gates passed. Return
{passed:boolean,original_requirement_grounded:boolean,patches_minimal:boolean,controls_meaningful:boolean,
blockers:[string],evidence:[string],limits:[string]}.''',
        dict(original_task=original_context['original_task'],proposal=proposal,
             complete_preimage_sources=before,complete_proposed_sources=after,
             historical_environment=environment,construction_only=True,solver_scoring_patch=False))
    save(remote.job/'reference-completion-correction-approval.json',dict(proposal_sha256=identity,**approval))
    if (approval.get('passed') is not True or approval.get('original_requirement_grounded') is not True
        or approval.get('patches_minimal') is not True or approval.get('controls_meaningful') is not True or approval.get('blockers')):
        raise ValueError('Independent corrected-reference approval rejected: '+json.dumps(approval,ensure_ascii=False))
    # Only executable construction inputs enter Docker's command argument.
    # Full reviewed provenance remains bound to identity and saved above; large
    # native evidence is not consumed by the child and can exceed exec limits.
    execution_input={key:proposal[key] for key in ('patches','controls')}
    payload=base64.b64encode(zlib.compress(json.dumps(execution_input).encode())).decode()
    build_code='''import base64,hashlib,json,pathlib,subprocess,sys,zlib
p=json.loads(zlib.decompress(base64.b64decode(PAYLOAD)));hashes={}
for edit in p['patches']:
 target=pathlib.Path('/app')/edit['path'];before=target.read_text()
 assert hashlib.sha256(before.encode()).hexdigest()==edit['original_sha256'],edit['path']
 assert before.count(edit['old'])==1,edit['path']
 after=before.replace(edit['old'],edit['new'],1);target.write_text(after)
 hashes[edit['path']]=dict(before=edit['original_sha256'],after=hashlib.sha256(after.encode()).hexdigest())
run=subprocess.run([sys.executable,'-c',p['controls']['python']],cwd='/app',capture_output=True,text=True,timeout=900)
for edit in p['patches']:
 hashes[edit['path']]['after']=hashlib.sha256((pathlib.Path('/app')/edit['path']).read_text().encode()).hexdigest()
print(json.dumps(dict(control_exit_code=run.returncode,stdout=run.stdout,stderr=run.stderr,source_hashes=hashes)))
'''.replace('PAYLOAD',repr(payload))
    container='niufang-sweflip-corrected-reference-'+uuid.uuid4().hex[:12]
    try:
        result=json.loads(remote.shell(['docker','run','--name',container,'--network','none','--cpus','3','--memory','6g',
            '--label','sweflip.owner=niufang','--entrypoint','python3',proposal['base_reference_image_id'],'-c',build_code],timeout=1020))
        save(remote.job/'reference-completion-correction-controls.json',result)
        try:control_result=json.loads(result['stdout'].strip().splitlines()[-1])
        except (ValueError,IndexError):control_result={}
        if result['control_exit_code']!=0 or control_result.get('passed') is not True:
            raise ValueError('Corrected reference semantic controls failed; see exact control log')
        for path,text in after.items():
            if result['source_hashes'][path]['after']!=hashlib.sha256(text.encode()).hexdigest():
                raise ValueError('Corrected reference output source hash differs')
        image=remote.shell(['docker','commit',container,'niufang-sweflip-reference-corrected:'+remote.row['id']+'-'+identity[:16]],timeout=180).strip()
        if not re.fullmatch('sha256:[a-f0-9]{64}',image):raise ValueError('Corrected image commit returned no immutable identity')
    finally:
        remote.shell(['docker','rm','-f',container],timeout=60)
    history=remote.job/'reference-completion-history'/identity
    for name in ['environment.json','generation-source.json','context.json','baseline.json','original-baseline.json','validation-snapshot.json','validated-review.json']:
        path=remote.job/name
        if path.exists():
            destination=history/name;destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(path.read_bytes())
    receipt=dict(passed=True,proposal_sha256=identity,base_reference_image_id=proposal['base_reference_image_id'],
        corrected_reference_image_id=image,original_image_id=proposal['original_image_id'],
        independent_approval=approval,control_results=control_result,source_hashes=result['source_hashes'],
        frozen_baseline_modified=False,solver_start_image_modified=False,solver_code_patch=False,
        old_artifacts_and_scores_preserved=True,full_native_and_release_gates_still_required=True)
    updated=deepcopy(environment);updated.update(reference_image_id=image,
        frozen_reference_image_id=proposal['base_reference_image_id'],reference_completion_correction=receipt,
        reference_implementation='Versioned independently approved corrected reference completion; historical gold retained separately')
    save(remote.job/'environment.json',updated)
    for name in ['generation-source.json','context.json']:
        path=remote.job/name
        if not path.exists():continue
        context=read(path)
        for source,text in after.items():
            context.setdefault('source_files',{})[source]=dict(content=text,complete=True,sha256=hashlib.sha256(text.encode()).hexdigest())
        context['reference_completion_correction']=receipt
        save(path,context)
    save(receipt_path,receipt)
    save(folder/'reference-completion-correction-receipt.json',receipt)
    remote.reference_image=image
