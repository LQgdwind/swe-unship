"""Apply an exact reviewed reference proposal; stop before successor admission.

This does not author corrections, alter old jobs, or grant acceptance. A root
authority binds the plan, this executor, dependencies and a reserved worker slot.
"""
import ast
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import time

from .reference_completion_correction import digest
from .reference_correction_agent import (read, save, file_identity, verify_workspace,
                                        validate_agent_proposal)

ROOT = Path(__file__).resolve().parents[1]
EXECUTOR = Path(__file__).resolve()
DEPENDENCIES = ['sweflip/reference_correction_application.py',
    'sweflip/reference_correction_agent.py', 'sweflip/reference_completion_correction.py',
    'sweflip/new_bench_remote.py', 'sweflip/e2e_worker.py',
    'sweflip/capture_plugin.py', 'sweflip/shared_storage.py']
JFS = '/mnt/jfs/home/niufang/sweflip/active-20261127/'


def sha(body):
    return hashlib.sha256(body).hexdigest()


def bounded_upload_payloads(root, files):
    """One CAS file per argument; Linux limits each argv string to 128KiB."""
    payloads = []
    for name, item in files.items():
        payload = json.dumps(dict(root=root, files={name:item}))
        if len(payload.encode()) >= 96*1024:
            raise ValueError('CAS upload file exceeds reviewed single-argument bound: '+name)
        payloads.append(payload)
    return payloads


def authority_bindings(workspace):
    """Concrete bytes for root to review and authorize; performs no execution."""
    workspace = Path(workspace).resolve()
    return dict(plan_sha256=sha((workspace/'application-plan.json').read_bytes()),
        executor_sha256=sha(EXECUTOR.read_bytes()),
        dependency_sha256={p:sha((ROOT/p).read_bytes()) for p in DEPENDENCIES},
        dossier_sha256={p.name:sha(p.read_bytes()) for p in workspace.iterdir() if p.is_file()})


def validate_authority(workspace, authority, now=None):
    plan = read(Path(workspace)/'application-plan.json')
    bindings = authority_bindings(workspace)
    if authority.get('application_authorized') is not True:
        raise ValueError('Exact root image application authority is required')
    for key, value in bindings.items():
        if authority.get(key) != value:
            raise ValueError('Application authority byte binding differs: '+key)
    for key in ['task_id', 'proposal_sha256', 'manifest_sha256', 'original_image_id',
                'base_reference_image_id', 'host']:
        if authority.get(key) != plan[key]:
            raise ValueError('Application authority identity differs: '+key)
    slot = authority.get('reserved_capacity', {})
    now = time.time() if now is None else now
    if (slot.get('host') != plan['host'] or not slot.get('reservation_id')
            or slot.get('application_slots') != 1
            or not isinstance(slot.get('total_including_application'), int)
            or not 1 <= slot['total_including_application'] <= 24
            or not isinstance(slot.get('host_including_application'), int)
            or not 1 <= slot['host_including_application'] <= 3
            or not isinstance(slot.get('expires_unix'), (float, int))
            or slot['expires_unix'] <= now):
        raise ValueError('Missing current root worker reservation (total<=24, host<=3)')
    for phase in ['before', 'after']:
        checks = authority.get('required_'+phase+'_checks')
        if (not isinstance(checks, list) or len(checks) < 5
                or 'production_import' not in checks or len(checks) != len(set(checks))):
            raise ValueError('Root must bind the actual complete control inventory: '+phase)
    return plan


def validate_dossier(workspace, plan):
    workspace = Path(workspace).resolve()
    manifest = verify_workspace(plan['proposal_workspace'], plan['manifest_sha256'])
    proposal = read(workspace/'proposal.json')
    approval = read(workspace/'independent-approval.json')
    root_review = read(workspace/'root-proposal-review.json')
    before, after = validate_agent_proposal(Path(plan['proposal_workspace']), proposal, manifest)
    if (read(workspace/'source-manifest.json') != manifest
            or digest(proposal) != plan['proposal_sha256']
            or digest(dict(before=before, after=after)) != plan['proposed_source_sha256']
            or root_review.get('passed') is not True
            or root_review.get('proposal_approved') is not True
            or any(approval.get(k) is not True for k in
                   ['passed', 'original_requirement_grounded', 'patches_minimal', 'controls_meaningful'])
            or approval.get('blockers')):
        raise ValueError('Reviewed dossier changed')
    for record in [root_review, approval]:
        for k in ['proposal_sha256', 'manifest_sha256', 'proposed_source_sha256']:
            if record.get(k) != plan[k]:
                raise ValueError('Approval binding differs: '+k)
    exact_root = Path(plan['root_review']['path'])
    if (sha(exact_root.read_bytes()) != plan['root_review']['sha256']
            or exact_root.read_bytes() != (workspace/'root-proposal-review.json').read_bytes()):
        raise ValueError('Exact root proposal review changed')
    for name, identity in plan['build_inputs'].items():
        if Path(name).name != name or sha((workspace/name).read_bytes()) != identity['sha256']:
            raise ValueError('Reviewed build input changed: '+name)
    trees = read(workspace/'expected-source-trees.json')
    expected = dict(manifest['exports']['frozen-reference']['complete_source_tree'])
    if trees['before'] != expected:
        raise ValueError('Frozen complete source tree differs')
    expected.update({p:sha(body.encode()) for p, body in after.items()})
    if trees['after'] != expected or plan['production_paths'] != [p['path'] for p in proposal['patches']]:
        raise ValueError('Corrected complete source tree differs')
    for phase, key in [('before', 'before_python'), ('after', 'python')]:
        if (workspace/('controls-'+phase+'.py')).read_bytes() != proposal['controls'][key].encode():
            raise ValueError('Exact control program differs')
    for key in ['original_image_id', 'base_reference_image_id']:
        if plan[key] != proposal[key] or not re.fullmatch('sha256:[a-f0-9]{64}', plan[key]):
            raise ValueError('Immutable image binding differs')
    if plan['remote_persistent_directory'] != JFS+'reference-corrections/'+plan['task_id']+'/'+plan['proposal_sha256']:
        raise ValueError('Application persistent path must be exact JFS plan path')
    return manifest, trees


def validate_image_metadata(base, candidate):
    if candidate.get('Config') != base.get('Config'):
        raise ValueError('Corrected image runtime Config changed')
    old, new = base['RootFS']['Layers'], candidate['RootFS']['Layers']
    if len(new) != len(old)+1 or new[:-1] != old:
        raise ValueError('Corrected image must add exactly one layer to frozen image')


def validate_layer_members(members, paths, expected):
    """Accept only four reviewed regular files and their parent directories."""
    files = {'app/'+p for p in paths}
    dirs = {str(parent) for name in files for parent in PurePosixPath(name).parents if str(parent) != '.'}
    seen = set()
    for m in members:
        name = m['name']
        p = PurePosixPath(name)
        if (not name or p.is_absolute() or '..' in p.parts or '\\' in name
                or any(part.startswith('.wh.') for part in p.parts)
                or str(p) != name.rstrip('/') or name.rstrip('/') in seen):
            raise ValueError('Unsafe or duplicate layer member: '+name)
        seen.add(name.rstrip('/'))
        if m['type'] == 'dir' and str(p) in dirs:
            continue
        if m['type'] != 'file' or str(p) not in files or m['sha256'] != expected[str(p)[4:]]:
            raise ValueError('Unreviewed layer modification: '+name)
    if not files.issubset(seen):
        raise ValueError('Reviewed production files missing from layer')


def validate_control_record(result, checks):
    record = result.get('record', {})
    if (result.get('returncode') != 0 or record.get('passed') is not True
            or 'setup_error' in record or 'error' in record
            or set(record.get('checks', {})) != set(checks)
            or any(v is not True for v in record['checks'].values())):
        raise ValueError('Control failed, incomplete, or setup/import failure')


def canonical_inventory(source_directory):
    path = ROOT/source_directory/'tests/test_claripy.py'
    tree = ast.parse(path.read_bytes())
    if any((isinstance(n, ast.ClassDef) and (n.name.startswith('Test') or any(
                isinstance(m, ast.FunctionDef) and m.name.startswith('test_') for m in n.body)))
           or (isinstance(n, ast.FunctionDef) and n.name.startswith('test_') and n.decorator_list)
           for n in tree.body):
        raise ValueError('Canonical AST inventory needs explicit class/parameterization support')
    return {'tests/test_claripy.py::'+n.name for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')}


def validate_canonical(result, expected, original_hashes, source_hashes):
    receipt = result.get('original_upstream_execution_attestation') or {}
    assertions = {name:value for name,value in original_hashes.items() if Path(name).suffix == '.py'}
    full_manifest = sha(json.dumps(original_hashes, sort_keys=True).encode())
    if (result.get('ok') is not True or result.get('state') != 'round1'
            or result.get('group') != 'upstream'
            or result.get('native_returncode') != 0 or result.get('native_infrastructure_errors')
            or set(result.get('statuses', {})) != set(expected)
            or any(v != 'PASSED' for v in result['statuses'].values())
            or result.get('source_sha256') != source_hashes
            or result.get('original_test_manifest_sha256') != full_manifest
            or result.get('original_source_artifacts_preserved') is not True
            or receipt.get('verified_after_native_execution') is not True
            or receipt.get('canonical_source_sha256') != assertions
            or receipt.get('effective_source_sha256') != assertions
            or receipt.get('actual_executed_source_sha256') != assertions):
        raise ValueError('Unchanged complete canonical harness did not pass with attestations')


UPLOAD = r'''
import pathlib,sys,json,hashlib,base64,os
p=json.loads(sys.argv[1]);root=pathlib.Path(p['root'])
assert str(root).startswith('/mnt/jfs/home/niufang/sweflip/active-20261127/reference-corrections/')
assert root.resolve()==root
root.mkdir(parents=True,exist_ok=True)
for name,item in p['files'].items():
 assert pathlib.PurePosixPath(name).name==name
 target=root/name;body=base64.b64decode(item['body']);assert hashlib.sha256(body).hexdigest()==item['sha256']
 assert not target.is_symlink()
 if target.exists():assert target.read_bytes()==body,'CAS application input drift: '+name
 else:
  with target.open('xb') as f:f.write(body)
 assert target.resolve().parent==root
print(json.dumps(dict(passed=True,root=str(root),inputs={k:v['sha256'] for k,v in p['files'].items()})))
'''

# Heavy stages retain complete stdout/stderr/exit codes in JFS. They never
# install dependencies or execute setup in the committed construction layer.
REMOTE_STAGE = r'''
import pathlib,sys,json,subprocess,hashlib,tarfile,os,shutil
p=json.loads(sys.argv[1]);root=pathlib.Path(p['root']);stage=p['stage']
assert root.resolve()==root and str(root).startswith('/mnt/jfs/home/niufang/sweflip/active-20261127/reference-corrections/')
for name,wanted in p['input_hashes'].items():
 target=root/name;assert not target.is_symlink() and hashlib.sha256(target.read_bytes()).hexdigest()==wanted,name
def save(name,value):(root/name).write_text(json.dumps(value,indent=2)+'\n')
def run(args,label,timeout=1800):
 with (root/(label+'.stdout')).open('wb') as out,(root/(label+'.stderr')).open('wb') as err:
  proc=subprocess.Popen(args,stdout=out,stderr=err)
  try:code=proc.wait(timeout=timeout)
  except BaseException:proc.kill();proc.wait();raise
 return dict(returncode=code,stdout=(root/(label+'.stdout')).read_text(errors='replace'),stderr=(root/(label+'.stderr')).read_text(errors='replace'),argv=args)
def docker(args):return ['docker']+args
image=p['image']
if stage=='tree':
 code="import pathlib,hashlib,json;root=pathlib.Path('/app');print(json.dumps({p.relative_to(root).as_posix():('symlink:'+p.readlink().as_posix() if p.is_symlink() else hashlib.sha256(p.read_bytes()).hexdigest()) for p in root.rglob('*') if p.is_symlink() or p.is_file()}))"
 r=run(docker(['run','--rm','--network','none','--read-only','--log-driver=none','--entrypoint',p['python'],image,'-B','-c',code]),p['label'])
 assert r['returncode']==0,r
 r['tree']=json.loads(r['stdout']);save(p['label']+'.json',r)
elif stage=='control':
 name='sweflip-reference-control-'+p['token']
 args=docker(['run','--rm','--name',name,'--label','sweflip.owner=niufang','--network','none','--read-only','--log-driver=none','--cpus','6','--memory','8g','--pids-limit','1024','--tmpfs','/tmp:rw,nosuid,size=1g','--mount','type=bind,src='+str(root)+',dst=/correction,readonly','-e','PYTHONDONTWRITEBYTECODE=1','-e','PYTHONPATH=/app','-w','/app','--entrypoint',p['python'],image,'-B','/correction/controls-'+p['phase']+'.py'])
 try:r=run(args,p['label'])
 finally:subprocess.run(['docker','rm','-f',name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:r['record']=json.loads(r['stdout'].strip().splitlines()[-1])
 except Exception:r['record']={}
 save(p['label']+'.json',r)
elif stage=='build':
 context=root/'build-context';context.mkdir(exist_ok=True);assert not context.is_symlink() and context.resolve().parent==root
 target=context/'Dockerfile';assert not target.is_symlink()
 target.write_bytes((root/'Dockerfile').read_bytes())
 assert list(context.iterdir())==[target]
 iid=root/'build-image-id.txt'
 r=run(docker(['build','--network=none','--pull=false','--no-cache','--iidfile',str(iid),str(context)]),'build',7200)
 assert r['returncode']==0,r
 r['image_id']=iid.read_text().strip();save('build.json',r)
elif stage=='layer':
 archive=root/'layer-audit-image.tar'
 r=run(docker(['save','--output',str(archive),image]),'layer-save',7200);assert r['returncode']==0,r
 with tarfile.open(archive) as outer:
  manifests=json.load(outer.extractfile('manifest.json'));assert len(manifests)==1
  manifest=manifests[0];config=outer.extractfile(manifest['Config']).read()
  assert 'sha256:'+hashlib.sha256(config).hexdigest()==image
  layer=manifest['Layers'][-1];members=[];h=hashlib.sha256()
  with outer.extractfile(layer) as data:
   for block in iter(lambda:data.read(8*1024**2),b''):h.update(block)
  with tarfile.open(fileobj=outer.extractfile(layer),mode='r|') as tf:
   for m in tf:
    members.append(dict(name=m.name,type='dir' if m.isdir() else 'file' if m.isfile() else 'other',sha256=hashlib.sha256(tf.extractfile(m).read()).hexdigest() if m.isfile() else None))
 r=dict(passed=True,image_id=image,layer=layer,diff_id='sha256:'+h.hexdigest(),members=members);save('layer-audit.json',r)
 archive.unlink()
else:raise RuntimeError('Unknown application stage')
print(json.dumps(r))
'''


def execute_application(workspace, authority_path, application_job):
    """Root-authorized construction only; all acceptance/successor gates remain."""
    from .new_bench_remote import E2ERemote
    from .shared_storage import ensure_shared_storage, IMAGE_CHECKPOINT, CACHE_ROOT
    workspace = Path(workspace).resolve()
    authority = read(authority_path)
    plan = validate_authority(workspace, authority)
    manifest, trees = validate_dossier(workspace, plan)
    job = Path(application_job).resolve()
    live = Path(manifest['job']).resolve()
    if (job.exists() or job.is_relative_to(live) or job.is_relative_to(workspace)
            or job.is_relative_to(Path(plan['proposal_workspace']).resolve())):
        raise ValueError('Application requires a fresh separate local job')
    row = read(Path(plan['proposal_workspace'])/'inputs/source.json')['source_row']
    if row['id'] != 'e2e-claripy' or plan['task_id'] != row['id']:
        raise ValueError('This reviewed executor supports Claripy only')
    expected = canonical_inventory(row['source_directory'])
    if len(expected) != row['original_test_case_count'] or len(expected) != 60:
        raise ValueError('Original complete 60-case inventory changed')
    job.mkdir(parents=True)
    save(job/'root-application-authority.json', authority)
    remote = E2ERemote(plan['host'], job, row, 'reference-applications-20261128')
    remote.remote = plan['remote_persistent_directory']+'/canonical'
    ensure_shared_storage(remote)
    save(job/'environment.json', dict(host=plan['host'], original_image_id=plan['original_image_id'],
        frozen_reference_image_id=plan['base_reference_image_id'],
        reference_image_id=plan['base_reference_image_id'], construction_application_only=True))
    runtime = remote.controller_runtime()
    inputs = {name:dict(body=base64.b64encode((workspace/name).read_bytes()).decode(),
                       sha256=sha((workspace/name).read_bytes())) for name in plan['build_inputs']}
    uploads = [json.loads(remote.shell(['python3','-c',UPLOAD,payload]))
               for payload in bounded_upload_payloads(plan['remote_persistent_directory'], inputs)]
    save(job/'upload.json', dict(files=uploads, single_argument_max_bytes=96*1024))
    hashes = {name:item['sha256'] for name,item in inputs.items()}

    def guard():
        validate_authority(workspace, read(authority_path))
        verify_workspace(plan['proposal_workspace'], plan['manifest_sha256'])

    def stage(stage_name, image, label, **extra):
        guard()
        payload = dict(root=plan['remote_persistent_directory'], stage=stage_name,
            image=image, label=label, python=runtime['python_executable'], input_hashes=hashes, **extra)
        result = json.loads(remote.shell(['python3','-c',REMOTE_STAGE,json.dumps(payload)],
                                         timeout=7320 if stage_name in {'build','layer'} else 1920))
        save(job/(label+'.json'), result)
        return result

    base = json.loads(remote.shell(['docker','image','inspect',plan['base_reference_image_id']]))[0]
    if base['Id'] != plan['base_reference_image_id']:
        raise ValueError('Frozen image identity changed')
    if stage('tree', base['Id'], 'source-before')['tree'] != trees['before']:
        raise ValueError('Actual complete frozen source tree differs')
    before = stage('control', base['Id'], 'controls-before', phase='before', token=plan['proposal_sha256'][:16]+'-before')
    validate_control_record(before, authority['required_before_checks'])
    built = stage('build', base['Id'], 'build')
    candidate_id = built['image_id']
    if not re.fullmatch('sha256:[a-f0-9]{64}', candidate_id):
        raise ValueError('Build did not produce an immutable image')
    candidate = json.loads(remote.shell(['docker','image','inspect',candidate_id]))[0]
    if candidate['Id'] != candidate_id:
        raise ValueError('Corrected image identity changed')
    validate_image_metadata(base, candidate)
    save(job/'image-inspection.json',dict(base=base,candidate=candidate))
    layer = stage('layer', candidate_id, 'layer-audit')
    if layer['diff_id'] != candidate['RootFS']['Layers'][-1]:
        raise ValueError('Actual layer tar differs from corrected image diff ID')
    validate_layer_members(layer['members'], plan['production_paths'], trees['after'])
    if stage('tree', candidate_id, 'source-after')['tree'] != trees['after']:
        raise ValueError('Actual complete corrected source tree differs')
    after = stage('control', candidate_id, 'controls-after', phase='after', token=plan['proposal_sha256'][:16]+'-after')
    validate_control_record(after, authority['required_after_checks'])
    guard()
    remote.reference_image = candidate_id
    remote.request['source_paths'] = plan['production_paths']
    remote.sync(None)
    result = remote.execute('test', state='round1', group='upstream', label='unchanged-original-canonical')
    original_hashes = remote.request['original_test_sha256']
    validate_canonical(result, expected, original_hashes,
        {p:trees['after'][p] for p in plan['production_paths']})
    # Canonical setup writes only to its disposable container. The original
    # image source is measured again, and that container is never committed.
    if stage('tree', candidate_id, 'source-after-canonical')['tree'] != trees['after']:
        raise ValueError('Canonical execution changed corrected image')
    guard()
    checkpoint = json.loads(remote.shell(['python3','-c',IMAGE_CHECKPOINT,candidate_id,CACHE_ROOT+'/images'],timeout=7200))
    if (checkpoint.get('image_id') != candidate_id or checkpoint.get('gzip_verified') is not True
            or not checkpoint.get('sha256') or checkpoint.get('bytes',0) <= 0
            or not checkpoint.get('archive','').startswith(CACHE_ROOT+'/images/')):
        raise ValueError('Corrected image checkpoint incomplete')
    # Existing checkpoint receipts are also rehashed and gzip checked.
    verify = r"import sys,json,pathlib,hashlib,subprocess; p=pathlib.Path(sys.argv[1]);h=hashlib.sha256();f=p.open('rb');[(h.update(b)) for b in iter(lambda:f.read(8*1024**2),b'')];f.close();subprocess.run(['gzip','-t',str(p)],check=True,timeout=7200);print(json.dumps(dict(sha256=h.hexdigest(),bytes=p.stat().st_size,gzip_verified=True)))"
    measured = json.loads(remote.shell(['python3','-c',verify,checkpoint['archive']],timeout=7200))
    if any(measured[k] != checkpoint[k] for k in ['sha256','bytes','gzip_verified']):
        raise ValueError('Actual checkpoint bytes differ from receipt')
    save(job/'checkpoint.json', checkpoint)
    guard()
    validate_dossier(workspace, plan)
    receipt = dict(format='sweflip.reference-application-receipt.v1', passed=True,
        status='awaiting_root_successor_disposition', task_id=plan['task_id'],
        proposal_sha256=plan['proposal_sha256'], manifest_sha256=plan['manifest_sha256'],
        proposed_source_sha256=plan['proposed_source_sha256'],
        authority_sha256=sha(Path(authority_path).read_bytes()),
        original_image_id=plan['original_image_id'], base_reference_image_id=base['Id'],
        corrected_reference_image_id=candidate_id, source_trees_sha256=digest(trees),
        before_controls=before['record'], after_controls=after['record'],
        canonical_inventory=sorted(expected), canonical_passed=True, checkpoint=checkpoint,
        live_job_modified=False, original_start_modified=False, acceptance_granted=False,
        successor_installed=False, full_native_and_release_gates_still_required=True)
    save(job/'application-receipt.json', receipt)
    return receipt
