"""Finish the exact Claripy build using frozen, successful native execution.

Only the static inventory's leading tests/ is removed, once. Actual result
names are never transformed. No control, build or canonical test is rerun.
"""
import json
from pathlib import Path

from . import reference_correction_application_executor as initial
from . import reference_correction_application_resume as resumed
from .reference_correction_agent import read,save
from .reference_completion_correction import digest

EXECUTOR=Path(__file__).resolve()


def strict_read(path):
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('Duplicate JSON key: '+key)
            result[key]=value
        return result
    return json.loads(Path(path).read_text(encoding='utf-8'),object_pairs_hook=unique)


def root_relative_inventory(static):
    names=list(static)
    if len(names)!=60 or len(set(names))!=60 or any(not n.startswith('tests/test_claripy.py::test_') for n in names):
        raise ValueError('Static original inventory must contain exactly sixty unique known test names')
    relative=[n.removeprefix('tests/') for n in names]
    if len(set(relative))!=60:raise ValueError('Static inventory normalization collision')
    return set(relative)


def validate_native(job,plan,trees):
    out=Path(job)/'execution/unchanged-original-canonical'
    result=strict_read(out/'result.json')
    capture=strict_read(out/'capture.json')
    ctrf=strict_read(out/'ctrf.json')['results']['tests']
    request=strict_read(Path(job)/'request.json')
    expected=root_relative_inventory(initial.canonical_inventory('benchmarks/e2e-swe/tasks/claripy'))
    collected=capture.get('collected',[])
    ctrf_names=[t['name'] for t in ctrf]
    if (capture.get('exitstatus')!=0 or len(collected)!=60 or len(set(collected))!=60
            or set(collected)!=expected or len(ctrf_names)!=60 or len(set(ctrf_names))!=60
            or set(ctrf_names)!=expected or any(t.get('status')!='passed' for t in ctrf)):
        raise ValueError('Actual canonical collection/CTRF inventory differs or contains duplicate/nonpass')
    from .e2e_worker import capture_statuses
    if capture_statuses(capture)!=result['statuses']:
        raise ValueError('Actual capture events differ from complete native statuses')
    initial.validate_canonical(result,expected,request['original_test_sha256'],
        {p:trees['after'][p] for p in plan['production_paths']})
    if (out/'official-reward.txt').read_text().strip()!='1':
        raise ValueError('Canonical native reward did not pass')
    return result,expected


def completed_tree(job):
    job=Path(job)
    if any(p.is_symlink() for p in job.rglob('*')):
        raise ValueError('Application evidence cannot contain symlinks')
    return {p.relative_to(job).as_posix():initial.sha(p.read_bytes()) for p in job.rglob('*') if p.is_file()}


def continuation_bindings(workspace,job,history,prior_authority):
    return dict(**resumed.resume_bindings(workspace,job,history),
        checkpoint_executor_sha256=initial.sha(EXECUTOR.read_bytes()),
        completed_tree_sha256=completed_tree(job),
        prior_resume_authority=dict(path=str(Path(prior_authority).resolve()),
            sha256=initial.sha(Path(prior_authority).read_bytes())))


def validate_authority(workspace,authority,job):
    plan=resumed.validate_resume_authority(workspace,authority,job)
    if authority.get('checkpoint_continuation_authorized') is not True:
        raise ValueError('Exact root checkpoint continuation authority required')
    if authority.get('checkpoint_executor_sha256')!=initial.sha(EXECUTOR.read_bytes()):
        raise ValueError('Checkpoint continuation code drifted')
    for name,wanted in authority['completed_tree_sha256'].items():
        path=Path(job)/name
        if path.is_symlink() or not path.resolve().is_relative_to(Path(job).resolve()) or initial.sha(path.read_bytes())!=wanted:
            raise ValueError('Previously completed application evidence drifted: '+name)
    prior=authority['prior_resume_authority']
    if initial.sha(Path(prior['path']).read_bytes())!=prior['sha256']:
        raise ValueError('Prior actual resume authority changed')
    return plan


def finish_application(workspace,authority_path,job):
    from .new_bench_remote import E2ERemote
    from .shared_storage import IMAGE_CHECKPOINT,CACHE_ROOT
    workspace,job=Path(workspace).resolve(),Path(job).resolve()
    authority=read(authority_path)
    plan=validate_authority(workspace,authority,job)
    manifest,trees=initial.validate_dossier(workspace,plan)
    result,expected=validate_native(job,plan,trees)
    initial.validate_control_record(read(job/'controls-before.json'),authority['required_before_checks'])
    initial.validate_control_record(read(job/'resume-controls-after.json'),authority['required_after_checks'])
    inspected=read(job/'resume-image-inspection.json')
    resumed.validate_metadata(inspected['base'],inspected['candidate'],authority['metadata_disposition'])
    layer=read(job/'resume-layer-audit.json')
    if layer['diff_id']!=inspected['candidate']['RootFS']['Layers'][-1]:
        raise ValueError('Completed layer diff ID differs')
    initial.validate_layer_members(layer['members'],plan['production_paths'],trees['after'])
    row=read(Path(plan['proposal_workspace'])/'inputs/source.json')['source_row']
    remote=E2ERemote(plan['host'],job,row,'reference-applications-20261128')
    remote.remote=plan['remote_persistent_directory']+'/canonical'
    def guard():
        validate_authority(workspace,read(authority_path),job)
        initial.verify_workspace(plan['proposal_workspace'],plan['manifest_sha256'])
    guard()
    actual=json.loads(remote.shell(['docker','image','inspect',resumed.FROZEN,resumed.CANDIDATE]))
    resumed.validate_metadata(actual[0],actual[1],authority['metadata_disposition'])
    payload=dict(root=plan['remote_persistent_directory'],stage='tree',image=resumed.CANDIDATE,
        label='checkpoint-source-after-canonical',python=read(job/'controller-runtime.json')['python_executable'],
        input_hashes={n:r['sha256'] for n,r in plan['build_inputs'].items()})
    measured=json.loads(remote.shell(['python3','-c',initial.REMOTE_STAGE,json.dumps(payload)],timeout=1920))
    if measured['tree']!=trees['after']:
        raise ValueError('Actual complete corrected tree after canonical differs')
    save(job/'checkpoint-source-after-canonical.json',measured)
    guard()
    checkpoint=json.loads(remote.shell(['python3','-c',IMAGE_CHECKPOINT,resumed.CANDIDATE,CACHE_ROOT+'/images'],timeout=7200))
    if (checkpoint.get('image_id')!=resumed.CANDIDATE or checkpoint.get('gzip_verified') is not True
            or not checkpoint.get('sha256') or checkpoint.get('bytes',0)<=0
            or not checkpoint.get('archive','').startswith(CACHE_ROOT+'/images/')):
        raise ValueError('Image checkpoint incomplete')
    verify=r"import sys,json,pathlib,hashlib,subprocess;p=pathlib.Path(sys.argv[1]);h=hashlib.sha256();f=p.open('rb');[(h.update(b)) for b in iter(lambda:f.read(8*1024**2),b'')];f.close();subprocess.run(['gzip','-t',str(p)],check=True,timeout=7200);print(json.dumps(dict(sha256=h.hexdigest(),bytes=p.stat().st_size,gzip_verified=True)))"
    checked=json.loads(remote.shell(['python3','-c',verify,checkpoint['archive']],timeout=7200))
    if any(checked[k]!=checkpoint[k] for k in ['sha256','bytes','gzip_verified']):
        raise ValueError('Actual checkpoint bytes differ')
    save(job/'checkpoint.json',checkpoint)
    guard()
    initial.validate_dossier(workspace,plan)
    receipt=dict(format='sweflip.reference-application-receipt.v1',passed=True,
        status='awaiting_root_successor_disposition',task_id=plan['task_id'],
        proposal_sha256=plan['proposal_sha256'],manifest_sha256=plan['manifest_sha256'],
        proposed_source_sha256=plan['proposed_source_sha256'],
        authority_sha256=initial.sha(Path(authority_path).read_bytes()),
        original_image_id=resumed.ORIGINAL,base_reference_image_id=resumed.FROZEN,
        corrected_reference_image_id=resumed.CANDIDATE,source_trees_sha256=digest(trees),
        metadata_disposition=authority['metadata_disposition'],
        completed_evidence_sha256=authority['completed_tree_sha256'],
        before_controls=read(job/'controls-before.json')['record'],
        after_controls=read(job/'resume-controls-after.json')['record'],
        canonical_inventory=sorted(expected),canonical_passed=True,checkpoint=checkpoint,
        static_inventory_alignment='Exactly one leading tests/ removed from static expected only; actual names unchanged',
        live_job_modified=False,original_start_modified=False,acceptance_granted=False,
        successor_installed=False,before_controls_reexecuted=False,image_rebuilt=False,
        canonical_reexecuted=False,full_native_and_release_gates_still_required=True)
    save(job/'application-receipt.json',receipt)
    return receipt
