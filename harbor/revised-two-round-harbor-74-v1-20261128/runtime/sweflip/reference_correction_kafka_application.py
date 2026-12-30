"""Task-scoped Kafka reference construction; no successor/hold/acceptance writes."""
import ast
import base64
import json
from pathlib import Path
import re
import shlex
import time

from . import reference_correction_application_executor as common
from .reference_correction_agent import read,save
from .reference_completion_correction import digest

EXECUTOR=Path(__file__).resolve()
ORIGINAL='sha256:48ee9664e5a0145a37e77f87ad4221b620ff05fcd473f1f50e761de04eda1386'
FROZEN='sha256:5214897cb14ed81fe4050c656d2aedda58346bacc7ae7cedaff47bda86b5880a'
PATHS=['kafka/sasl/sspi.py','kafka/sasl/scram.py']
SETUP=['setup.real-source.'+name for name in ['abc','sspi','scram','plain','oauth','gssapi','msk']]
DISPOSITION=dict(base_config_image=ORIGINAL,candidate_config_image=FROZEN,
    base_image_id=FROZEN,only_permitted_changed_field='Config.Image')


def upload_inputs(remote,root,inputs):
    # Kafka's complete source manifest is84KiB before base64. Transfer the
    # exact CAS envelope over stdin, never as a Linux argv string.
    marker='p=json.loads(sys.argv[1])'
    if common.UPLOAD.count(marker)!=1:raise ValueError('Reviewed CAS uploader changed')
    script=common.UPLOAD.replace(marker,'p=json.load(sys.stdin)',1)
    argv=[arg for arg in remote.ssh if arg!='-n']+[shlex.join(['python3','-c',script])]
    result=remote._run_transport(argv,input=json.dumps(dict(root=root,files=inputs)),encoding='utf-8',timeout=180)
    if result.returncode:raise RuntimeError('Kafka CAS stdin upload failed: '+result.stderr)
    return json.loads(result.stdout)


def canonical_inventory():
    source=common.ROOT/'benchmarks/e2e-swe/tasks/kafka-python/tests/test_kafka_python.py'
    tree=ast.parse(source.read_bytes());names=[]
    for node in tree.body:
        if isinstance(node,ast.FunctionDef) and node.name.startswith('test_'):
            raise ValueError('Unexpected top-level Kafka test')
        if not isinstance(node,ast.ClassDef) or not node.name.startswith('Test'):continue
        if node.decorator_list:raise ValueError('Decorated canonical class needs explicit support')
        for method in node.body:
            if not isinstance(method,ast.FunctionDef) or not method.name.startswith('test_'):continue
            if method.decorator_list:raise ValueError('Parameterized canonical test needs explicit support')
            names.append('test_kafka_python.py::'+node.name+'::'+method.name)
    if len(names)!=61 or len(set(names))!=61:
        raise ValueError('Kafka must retain all sixty-one unique original test methods')
    return set(names)


def validate_controls(result,inventory):
    record=result.get('record',{})
    if (result.get('returncode')!=0 or record.get('passed') is not True
            or record.get('checks')!=inventory or inventory[:7]!=SETUP
            or 'error' in record or 'setup_error' in record):
        raise ValueError('Exact ordered Kafka controls failed or setup/import failure')


def validate_metadata(base,candidate,disposition=None):
    if disposition is None:return common.validate_image_metadata(base,candidate)
    if (disposition!=DISPOSITION or base['Id']!=FROZEN
            or not re.fullmatch('sha256:[a-f0-9]{64}',candidate['Id'])
            or base['Config'].get('Image')!=ORIGINAL or candidate['Config'].get('Image')!=FROZEN):
        raise ValueError('Kafka historical Config.Image disposition differs')
    common.validate_image_metadata(dict(base,Config={k:v for k,v in base['Config'].items() if k!='Image'}),
        dict(candidate,Config={k:v for k,v in candidate['Config'].items() if k!='Image'}))


def application_bindings(workspace):
    return dict(**common.authority_bindings(workspace),
        kafka_executor_sha256=common.sha(EXECUTOR.read_bytes()),
        kafka_runtime_sha256=common.sha((common.ROOT/'sweflip/kafka_runtime.py').read_bytes()),
        canonical_inventory=sorted(canonical_inventory()),metadata_disposition=DISPOSITION)


def validate_authority(workspace,authority):
    plan=read(Path(workspace)/'application-plan.json')
    if authority.get('application_authorized') is not True:
        raise ValueError('Exact root Kafka image application authority required')
    for key,value in application_bindings(workspace).items():
        if authority.get(key)!=value:raise ValueError('Kafka authority byte binding differs: '+key)
    for key in ['task_id','proposal_sha256','manifest_sha256','original_image_id','base_reference_image_id','host']:
        if authority.get(key)!=plan[key]:raise ValueError('Kafka authority identity differs: '+key)
    if (plan['task_id']!='e2e-kafka-python' or plan['original_image_id']!=ORIGINAL
            or plan['base_reference_image_id']!=FROZEN or plan['production_paths']!=PATHS):
        raise ValueError('Kafka application escaped exact task/images/paths')
    slot=authority.get('reserved_capacity',{})
    if (slot.get('host')!=plan['host'] or not slot.get('reservation_id') or slot.get('application_slots')!=1
            or not 1<=slot.get('total_including_application',25)<=24
            or not 1<=slot.get('host_including_application',4)<=3 or slot.get('expires_unix',0)<=time.time()):
        raise ValueError('Kafka application needs a current reserved global/host slot')
    for phase,count in [('before',61),('after',301)]:
        inventory=authority.get('required_'+phase+'_checks')
        if not isinstance(inventory,list) or len(inventory)!=count or inventory[:7]!=SETUP:
            raise ValueError('Exact Kafka positive control list differs: '+phase)
    expected_mutations=['production_import']+['negative_'+name for name in
        ['sspi-initial-step','sspi-context-completion','sspi-layer','sspi-maxbuffer','sspi-qop-marker','scram-helper','scram-wrapper']]
    if authority.get('required_mutation_checks')!=expected_mutations:
        raise ValueError('All seven real-source negative controls required')
    return plan


def execute_application(workspace,authority_path,job):
    from .new_bench_remote import E2ERemote
    from .shared_storage import ensure_shared_storage,IMAGE_CHECKPOINT,CACHE_ROOT
    from .kafka_runtime import PROFILE,contract,require_receipt
    workspace,job=Path(workspace).resolve(),Path(job).resolve()
    authority=read(authority_path);plan=validate_authority(workspace,authority)
    manifest,trees=common.validate_dossier(workspace,plan)
    if (job.exists() or job.is_relative_to(Path(manifest['job']).resolve())
            or job.is_relative_to(workspace) or job.is_relative_to(Path(plan['proposal_workspace']).resolve())):
        raise ValueError('Kafka application requires a fresh separate local job')
    job.mkdir(parents=True)
    save(job/'root-application-authority.json',authority)
    row=read(Path(plan['proposal_workspace'])/'inputs/source.json')['source_row']
    if row['original_test_case_count']!=61:raise ValueError('Original Kafka inventory changed')
    remote=E2ERemote(plan['host'],job,row,'reference-applications-20261128')
    remote.remote=plan['remote_persistent_directory']+'/canonical'
    ensure_shared_storage(remote)
    save(job/'environment.json',dict(host=plan['host'],original_image_id=ORIGINAL,
        frozen_reference_image_id=FROZEN,reference_image_id=FROZEN,construction_application_only=True))
    runtime=remote.controller_runtime()
    inputs={name:dict(body=base64.b64encode((workspace/name).read_bytes()).decode(),
        sha256=common.sha((workspace/name).read_bytes())) for name in plan['build_inputs']}
    save(job/'upload.json',upload_inputs(remote,plan['remote_persistent_directory'],inputs))
    hashes={n:v['sha256'] for n,v in inputs.items()}
    def guard():
        validate_authority(workspace,read(authority_path))
        common.verify_workspace(plan['proposal_workspace'],plan['manifest_sha256'])
    def stage(name,image,label,**extra):
        guard()
        payload=dict(root=plan['remote_persistent_directory'],stage=name,image=image,label=label,
            python=runtime['python_executable'],input_hashes=hashes,**extra)
        result=json.loads(remote.shell(['python3','-c',common.REMOTE_STAGE,json.dumps(payload)],
            timeout=7320 if name in {'build','layer'} else 1920))
        save(job/(label+'.json'),result)
        return result
    base=json.loads(remote.shell(['docker','image','inspect',FROZEN]))[0]
    if base['Id']!=FROZEN or stage('tree',FROZEN,'source-before')['tree']!=trees['before']:
        raise ValueError('Actual complete frozen Kafka source changed')
    before=stage('control',FROZEN,'controls-before',phase='before',token=plan['proposal_sha256'][:16]+'-before')
    validate_controls(before,authority['required_before_checks'])
    built=stage('build',FROZEN,'build');candidate_id=built['image_id']
    if not re.fullmatch('sha256:[a-f0-9]{64}',candidate_id):raise ValueError('Build image not immutable')
    candidate=json.loads(remote.shell(['docker','image','inspect',candidate_id]))[0]
    if candidate['Id']!=candidate_id:raise ValueError('Build image identity changed')
    validate_metadata(base,candidate,authority['metadata_disposition'])
    save(job/'image-inspection.json',dict(base=base,candidate=candidate))
    layer=stage('layer',candidate_id,'layer-audit')
    if layer['diff_id']!=candidate['RootFS']['Layers'][-1]:raise ValueError('Layer tar diff ID differs')
    common.validate_layer_members(layer['members'],PATHS,trees['after'])
    if stage('tree',candidate_id,'source-after')['tree']!=trees['after']:
        raise ValueError('Actual corrected Kafka complete source differs')
    after=stage('control',candidate_id,'controls-after',phase='after',token=plan['proposal_sha256'][:16]+'-after')
    validate_controls(after,authority['required_after_checks'])
    negative=stage('control',candidate_id,'controls-mutations',phase='mutations',token=plan['proposal_sha256'][:16]+'-negative')
    common.validate_control_record(negative,authority['required_mutation_checks'])
    guard()
    remote.reference_image=candidate_id
    remote.request.update(source_paths=PATHS,native_runtime_profile=PROFILE)
    remote.sync(None)
    result=remote.execute('test',state='round1',group='upstream',label='unchanged-original-canonical')
    common.validate_canonical(result,canonical_inventory(),remote.request['original_test_sha256'],
        {p:trees['after'][p] for p in PATHS})
    require_receipt(result.get('native_runtime_profile'),contract())
    if stage('tree',candidate_id,'source-after-canonical')['tree']!=trees['after']:
        raise ValueError('Canonical changed immutable Kafka source')
    guard()
    checkpoint=json.loads(remote.shell(['python3','-c',IMAGE_CHECKPOINT,candidate_id,CACHE_ROOT+'/images'],timeout=7200))
    if (checkpoint.get('image_id')!=candidate_id or checkpoint.get('gzip_verified') is not True
            or not checkpoint.get('archive','').startswith(CACHE_ROOT+'/images/') or checkpoint.get('bytes',0)<=0):
        raise ValueError('Kafka checkpoint incomplete')
    verify=r"import sys,json,pathlib,hashlib,subprocess;p=pathlib.Path(sys.argv[1]);h=hashlib.sha256();f=p.open('rb');[(h.update(b)) for b in iter(lambda:f.read(8*1024**2),b'')];f.close();subprocess.run(['gzip','-t',str(p)],check=True,timeout=7200);print(json.dumps(dict(sha256=h.hexdigest(),bytes=p.stat().st_size,gzip_verified=True)))"
    measured=json.loads(remote.shell(['python3','-c',verify,checkpoint['archive']],timeout=7200))
    if any(measured[k]!=checkpoint[k] for k in ['sha256','bytes','gzip_verified']):raise ValueError('Checkpoint bytes differ')
    save(job/'checkpoint.json',checkpoint)
    guard();common.validate_dossier(workspace,plan)
    receipt=dict(format='sweflip.reference-application-receipt.v1',passed=True,status='awaiting_root_successor_disposition',
        task_id=plan['task_id'],proposal_sha256=plan['proposal_sha256'],manifest_sha256=plan['manifest_sha256'],
        proposed_source_sha256=plan['proposed_source_sha256'],authority_sha256=common.sha(Path(authority_path).read_bytes()),
        original_image_id=ORIGINAL,base_reference_image_id=FROZEN,corrected_reference_image_id=candidate_id,
        source_trees_sha256=digest(trees),before_controls=before['record'],after_controls=after['record'],
        negative_mutation_controls=negative['record'],canonical_inventory=sorted(canonical_inventory()),
        canonical_passed=True,native_runtime_profile=result['native_runtime_profile'],checkpoint=checkpoint,
        live_job_modified=False,original_start_modified=False,acceptance_granted=False,successor_installed=False,
        full_native_and_release_gates_still_required=True)
    save(job/'application-receipt.json',receipt)
    return receipt
