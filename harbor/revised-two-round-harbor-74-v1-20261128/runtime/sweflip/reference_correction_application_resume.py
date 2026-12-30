"""Resume the single reviewed Claripy build after an exact metadata disposition.

The original strict executor is unchanged. Completed controls/build evidence is
frozen and reused; this entry point cannot build or rerun before controls.
"""
import json
from pathlib import Path

from . import reference_correction_application_executor as initial
from .reference_correction_agent import read,save
from .reference_completion_correction import digest

EXECUTOR=Path(__file__).resolve()
COMPLETED=['root-application-authority.json','shared-storage.json','controller-runtime.json',
    'environment.json','upload.json','source-before.json','controls-before.json','build.json',
    'failed-build-image-inspection.json']
ORIGINAL='sha256:573b95e284675157da31d3ed3e9162957b9a445c2c7d93531bd533e832df26d3'
FROZEN='sha256:b46919ec859099bd62d393bbfa2240aaa4abb9e2aeb25d32618db1b0687e53e8'
CANDIDATE='sha256:cf7815ecf1343258144fd5eab7967d1d0b9e0f97bb528bfbf3f2aa85d792b086'
DISPOSITION=dict(base_config_image=ORIGINAL,candidate_config_image=FROZEN,
    candidate_image_id=CANDIDATE,base_image_id=FROZEN,
    only_permitted_changed_field='Config.Image')


def validate_metadata(base,candidate,disposition=None):
    if disposition is None:
        return initial.validate_image_metadata(base,candidate)
    if (disposition!=DISPOSITION or base['Id']!=FROZEN or candidate['Id']!=CANDIDATE
            or base['Config'].get('Image')!=ORIGINAL
            or candidate['Config'].get('Image')!=FROZEN):
        raise ValueError('Wrong original/prior/parent metadata disposition')
    # Config.Image is Docker historical parent metadata, not a runtime option.
    # Every other Config member, including absent-vs-null, remains exact.
    old=dict(base,Config={k:v for k,v in base['Config'].items() if k!='Image'})
    new=dict(candidate,Config={k:v for k,v in candidate['Config'].items() if k!='Image'})
    initial.validate_image_metadata(old,new)


def resume_bindings(workspace,job,history):
    job=Path(job).resolve()
    return dict(**initial.authority_bindings(workspace),
        resume_executor_sha256=initial.sha(EXECUTOR.read_bytes()),
        initial_executor_history=dict(path=str(Path(history).resolve()),sha256=initial.sha(Path(history).read_bytes())),
        application_job=str(job),
        completed_evidence_sha256={name:initial.sha((job/name).read_bytes()) for name in COMPLETED},
        metadata_disposition=DISPOSITION)


def validate_resume_authority(workspace,authority,job):
    plan=initial.validate_authority(workspace,authority)
    if authority.get('resumption_authorized') is not True:
        raise ValueError('Exact root resumption authority required')
    history=authority['initial_executor_history']['path']
    expected=resume_bindings(workspace,job,history)
    for key,value in expected.items():
        if authority.get(key)!=value:
            raise ValueError('Reviewed resume binding differs: '+key)
    original=read(Path(job)/'root-application-authority.json')
    if original['executor_sha256']!=expected['initial_executor_history']['sha256']:
        raise ValueError('Initial executor history differs from actual original authority')
    if (plan['task_id']!='e2e-claripy' or plan['original_image_id']!=ORIGINAL
            or plan['base_reference_image_id']!=FROZEN
            or read(Path(job)/'build.json')['image_id']!=CANDIDATE):
        raise ValueError('Resume escaped the exact reviewed existing build')
    return plan


def resume_application(workspace,authority_path,job):
    from .new_bench_remote import E2ERemote
    from .shared_storage import ensure_shared_storage,IMAGE_CHECKPOINT,CACHE_ROOT
    workspace,job=Path(workspace).resolve(),Path(job).resolve()
    authority=read(authority_path)
    plan=validate_resume_authority(workspace,authority,job)
    manifest,trees=initial.validate_dossier(workspace,plan)
    if job.is_relative_to(Path(manifest['job']).resolve()):
        raise ValueError('Resume cannot modify historical live job')
    # Completed initial measurements are exact authority-bound evidence.
    initial.validate_control_record(read(job/'controls-before.json'),authority['required_before_checks'])
    if read(job/'source-before.json')['tree']!=trees['before']:
        raise ValueError('Original frozen source measurement differs')
    row=read(Path(plan['proposal_workspace'])/'inputs/source.json')['source_row']
    expected=initial.canonical_inventory(row['source_directory'])
    if len(expected)!=60 or row['original_test_case_count']!=60:
        raise ValueError('Complete original inventory changed')
    runtime=read(job/'controller-runtime.json')
    remote=E2ERemote(plan['host'],job,row,'reference-applications-20261128')
    remote.remote=plan['remote_persistent_directory']+'/canonical'
    ensure_shared_storage(remote)
    hashes={name:identity['sha256'] for name,identity in plan['build_inputs'].items()}
    def guard():
        validate_resume_authority(workspace,read(authority_path),job)
        initial.verify_workspace(plan['proposal_workspace'],plan['manifest_sha256'])
    def stage(name,image,label,**extra):
        if name not in {'tree','layer','control'} or (name=='control' and extra.get('phase')!='after'):
            raise ValueError('Resume cannot rebuild or rerun before controls')
        guard()
        payload=dict(root=plan['remote_persistent_directory'],stage=name,image=image,label=label,
            python=runtime['python_executable'],input_hashes=hashes,**extra)
        result=json.loads(remote.shell(['python3','-c',initial.REMOTE_STAGE,json.dumps(payload)],
            timeout=7320 if name=='layer' else 1920))
        save(job/(label+'.json'),result)
        return result

    images=json.loads(remote.shell(['docker','image','inspect',FROZEN,CANDIDATE]))
    base,candidate=images
    validate_metadata(base,candidate,authority['metadata_disposition'])
    # The immutable IDs are inspected again; no metadata field is rewritten.
    save(job/'resume-image-inspection.json',dict(base=base,candidate=candidate))
    if stage('tree',FROZEN,'resume-source-frozen')['tree']!=trees['before']:
        raise ValueError('Actual frozen source changed')
    if stage('tree',CANDIDATE,'resume-source-corrected')['tree']!=trees['after']:
        raise ValueError('Actual corrected complete source differs')
    layer=stage('layer',CANDIDATE,'resume-layer-audit')
    if layer['diff_id']!=candidate['RootFS']['Layers'][-1]:
        raise ValueError('Layer tar diff ID differs')
    initial.validate_layer_members(layer['members'],plan['production_paths'],trees['after'])
    after=stage('control',CANDIDATE,'resume-controls-after',phase='after',
                token=plan['proposal_sha256'][:16]+'-resume-after')
    initial.validate_control_record(after,authority['required_after_checks'])
    guard()
    remote.reference_image=CANDIDATE
    remote.request['source_paths']=plan['production_paths']
    remote.sync(None)
    result=remote.execute('test',state='round1',group='upstream',label='unchanged-original-canonical')
    initial.validate_canonical(result,expected,remote.request['original_test_sha256'],
        {p:trees['after'][p] for p in plan['production_paths']})
    if stage('tree',CANDIDATE,'resume-source-after-canonical')['tree']!=trees['after']:
        raise ValueError('Canonical execution changed immutable image')
    guard()
    checkpoint=json.loads(remote.shell(['python3','-c',IMAGE_CHECKPOINT,CANDIDATE,CACHE_ROOT+'/images'],timeout=7200))
    if (checkpoint.get('image_id')!=CANDIDATE or checkpoint.get('gzip_verified') is not True
            or not checkpoint.get('sha256') or checkpoint.get('bytes',0)<=0
            or not checkpoint.get('archive','').startswith(CACHE_ROOT+'/images/')):
        raise ValueError('Image checkpoint incomplete')
    verify=r"import sys,json,pathlib,hashlib,subprocess;p=pathlib.Path(sys.argv[1]);h=hashlib.sha256();f=p.open('rb');[(h.update(b)) for b in iter(lambda:f.read(8*1024**2),b'')];f.close();subprocess.run(['gzip','-t',str(p)],check=True,timeout=7200);print(json.dumps(dict(sha256=h.hexdigest(),bytes=p.stat().st_size,gzip_verified=True)))"
    measured=json.loads(remote.shell(['python3','-c',verify,checkpoint['archive']],timeout=7200))
    if any(measured[k]!=checkpoint[k] for k in ['sha256','bytes','gzip_verified']):
        raise ValueError('Actual image checkpoint bytes differ')
    save(job/'resume-checkpoint.json',checkpoint)
    guard()
    initial.validate_dossier(workspace,plan)
    receipt=dict(format='sweflip.reference-application-receipt.v1',passed=True,
        status='awaiting_root_successor_disposition',task_id=plan['task_id'],
        proposal_sha256=plan['proposal_sha256'],manifest_sha256=plan['manifest_sha256'],
        proposed_source_sha256=plan['proposed_source_sha256'],
        authority_sha256=initial.sha(Path(authority_path).read_bytes()),
        original_image_id=ORIGINAL,base_reference_image_id=FROZEN,
        corrected_reference_image_id=CANDIDATE,source_trees_sha256=digest(trees),
        metadata_disposition=authority['metadata_disposition'],
        completed_initial_evidence=authority['completed_evidence_sha256'],
        before_controls=read(job/'controls-before.json')['record'],after_controls=after['record'],
        canonical_inventory=sorted(expected),canonical_passed=True,checkpoint=checkpoint,
        live_job_modified=False,original_start_modified=False,acceptance_granted=False,
        successor_installed=False,before_controls_reexecuted=False,image_rebuilt=False,
        full_native_and_release_gates_still_required=True)
    save(job/'application-receipt.json',receipt)
    return receipt
