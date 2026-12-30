"""Task-scoped accepted-source application proof; Kafka's release hold remains."""
from copy import deepcopy
from pathlib import Path
from types import MethodType

from .reference_correction_agent import read
from .reference_completion_correction import digest,packaged_correction_metadata,PRIVATE_EVIDENCE_FILES
from .reference_correction_application_checkpoint import strict_read
from . import reference_correction_application_executor as common
from . import reference_correction_kafka_application as kafka

FORMAT='sweflip.reviewed-kafka-reference-application.v1'
CANDIDATE='sha256:b4c8e50ed8cc5e2d52c9a05a4d281cdf12b675fcb7008b5325eff41bf9b76401'
STATE=common.ROOT/'runs/round2-all-candidates-20261128'
SOURCE=common.ROOT/'runs/sweeper-e2e-two-round-repair-v1-20261119/e2e-kafka-python'
HELD=common.ROOT/'runs/round2-fixed-deletion-auto-d59e3f7366-20261127/e2e-kafka-python'
APPLICATION=common.ROOT/'runs/reference-application-kafka-original-sspi-scram-20261128-v1/e2e-kafka-python'
EVIDENCE=['application-receipt.json','root-application-authority.json','image-inspection.json','layer-audit.json',
    'source-before.json','source-after.json','source-after-canonical.json','controls-before.json','controls-after.json',
    'controls-mutations.json','checkpoint.json','request.json']
EVIDENCE+=['execution/unchanged-original-canonical/'+name for name in
    ['result.json','capture.json','ctrf.json','canonical-upstream-before-execution.json',
     'canonical-upstream-executed-attestation.json','execution-lineage.json','identity.json','native-runtime-profile.json',
     'official-reward.txt','stdout.txt','stderr.txt']]


def validate_native(job,trees):
    from .e2e_worker import capture_statuses
    from .kafka_runtime import require_receipt,contract
    output=Path(job)/'execution/unchanged-original-canonical'
    result=strict_read(output/'result.json');capture=strict_read(output/'capture.json')
    ctrf=strict_read(output/'ctrf.json')['results']['tests']
    expected=kafka.canonical_inventory();collected=capture.get('collected',[])
    names=[t['name'] for t in ctrf]
    if (capture.get('exitstatus')!=0 or len(collected)!=61 or len(set(collected))!=61
            or set(collected)!=expected or len(names)!=61 or len(set(names))!=61 or set(names)!=expected
            or any(t.get('status')!='passed' for t in ctrf)
            or capture_statuses(capture)!=result.get('statuses')):
        raise ValueError('Kafka complete canonical capture/CTRF identity or outcomes differ')
    request=strict_read(Path(job)/'request.json')
    original_hashes={name:common.sha((common.ROOT/'benchmarks/e2e-swe/tasks/kafka-python/tests'/name).read_bytes())
        for name in ['test.sh','test_kafka_python.py']}
    if request.get('original_test_sha256')!=original_hashes:
        raise ValueError('Kafka original complete harness bytes changed')
    common.validate_canonical(result,expected,original_hashes,{p:trees['after'][p] for p in kafka.PATHS})
    executed=strict_read(output/'canonical-upstream-executed-attestation.json')
    if (result.get('original_upstream_execution_attestation')!=executed
            or result.get('executed_assertion_attestation')!=executed
            or (output/'official-reward.txt').read_text().strip()!='1'):
        raise ValueError('Kafka executed original assertion attestation or native reward differs')
    require_receipt(result.get('native_runtime_profile'),contract())
    return result


def validate_historical_dependencies(records,authority):
    from .construction_reference_mapping import _bound
    if set(records)!=set(authority['dependency_sha256']):
        raise ValueError('Kafka complete historical execution dependency inventory changed')
    for name,expected in authority['dependency_sha256'].items():
        _bound(records[name])
        if records[name]['sha256']!=expected:
            raise ValueError('Kafka actual historical execution dependency bytes changed: '+name)


def validate_application_evidence(row,original,mapping):
    from .construction_reference_mapping import _bound
    required={'id','host','source_job','previous_held_job','source_evidence','old_held_evidence',
        'existing_acceptance_hold','existing_acceptance_hold_digest','application_job','application_plan',
        'application_evidence','complete_source_tree','reviewed_proposal','independent_approval','root_proposal_review',
        'literal_scope_verdict','boundary_audit','independent_native','compatibility_files','checkpoint','consumer_code',
        'historical_application_dependencies'}
    if required-set(mapping):raise ValueError('Kafka application mapping evidence incomplete')
    if (row.get('id')!='e2e-kafka-python' or row.get('kind')!='e2e' or row.get('host')!='einsia-gpu192-6'
            or Path(row['source_job']).resolve()!=SOURCE or mapping.get('id')!=row['id']
            or mapping.get('host')!=row['host'] or Path(mapping['source_job']).resolve()!=SOURCE
            or Path(mapping['previous_held_job']).resolve()!=HELD
            or Path(mapping['application_job']).resolve()!=APPLICATION or row.get('source_repair_admission') is not None
            or original!=read(SOURCE/'environment.json') or original.get('host')!=row['host']
            or original.get('original_image_id')!=kafka.ORIGINAL or original.get('reference_image_id')!=kafka.FROZEN
            or mapping.get('original_image_id')!=kafka.ORIGINAL
            or mapping.get('frozen_full_completion_image_id')!=kafka.FROZEN
            or mapping.get('historical_reference_image_id')!=kafka.FROZEN
            or mapping.get('new_reference_image_id')!=CANDIDATE):
        raise ValueError('Kafka exact accepted source, host, solver start or reference identity changed')
    for key,folder,names in [('source_evidence',SOURCE,{'environment.json','status.json','baseline.json','generation-source.json'}),
        ('old_held_evidence',HELD,{'environment.json','status.json','rework-result.json','round-plan.json','spec.json','material.json','instruction.md','rework-feedback.json'})]:
        if set(mapping[key])!=names:raise ValueError('Kafka source/held history inventory changed')
        for name,record in mapping[key].items():
            if _bound(record)!=(folder/name).resolve():raise ValueError('Kafka source/held evidence belongs elsewhere')
    if read(SOURCE/'status.json').get('status')!='accepted' or read(HELD/'status.json').get('status')!='accepted':
        raise ValueError('Kafka mapping cannot grant acceptance to another source or rewrite held history')
    baseline=read(SOURCE/'baseline.json').get('runs',{}).get('round1',{}).get('statuses',{})
    if set(baseline)!=kafka.canonical_inventory() or any(v!='PASSED' for v in baseline.values()):
        raise ValueError('Kafka accepted source lacks complete unchanged original baseline')
    hold=read(STATE/'acceptance-holds.json').get('tasks',{}).get(row['id'])
    if (hold!=mapping['existing_acceptance_hold'] or digest(hold)!=mapping['existing_acceptance_hold_digest']
            or hold.get('resolved') is not False or hold.get('root_reviewed') is not True
            or Path(hold['original_accepted_job']).resolve()!=HELD):
        raise ValueError('Kafka external release hold changed or was prematurely resolved')
    if _bound(mapping['consumer_code'])!=Path(__file__).resolve():raise ValueError('Kafka application consumer code changed')
    plan_path=_bound(mapping['application_plan']);plan=read(plan_path)
    workspace=Path(plan['application_workspace']).resolve()
    if plan_path!=workspace/'application-plan.json':raise ValueError('Kafka application workspace changed')
    _,trees=common.validate_dossier(workspace,plan)
    for key,name in [('complete_source_tree','expected-source-trees.json'),('reviewed_proposal','proposal.json'),
        ('independent_approval','independent-approval.json')]:
        if _bound(mapping[key])!=workspace/name:raise ValueError('Kafka application dossier path changed')
    if _bound(mapping['root_proposal_review'])!=(STATE/'kafka-reference-proposal-root-review.json').resolve():
        raise ValueError('Kafka root proposal review belongs elsewhere')
    for key,name in [('literal_scope_verdict','kafka-nonscram-literal-scope-result.json'),
        ('boundary_audit','support-evidence/kafka-retained-sasl-boundary-audit.json'),
        ('independent_native','support-evidence/kafka-retained-sasl-independent-native.json')]:
        if _bound(mapping[key])!=(STATE/name).resolve():raise ValueError('Kafka literal scope evidence changed')
    if set(mapping['application_evidence'])!=set(EVIDENCE):raise ValueError('Kafka actual23 application receipts required')
    for name,record in mapping['application_evidence'].items():
        if _bound(record)!=(APPLICATION/name).resolve():raise ValueError('Kafka actual application receipt path changed')
    receipt=strict_read(APPLICATION/'application-receipt.json');authority=strict_read(APPLICATION/'root-application-authority.json')
    if (receipt.get('passed') is not True or receipt.get('status')!='awaiting_root_successor_disposition'
            or receipt.get('task_id')!=row['id'] or receipt.get('original_image_id')!=kafka.ORIGINAL
            or receipt.get('base_reference_image_id')!=kafka.FROZEN or receipt.get('corrected_reference_image_id')!=CANDIDATE
            or any(receipt.get(k) is not False for k in ['live_job_modified','original_start_modified','acceptance_granted','successor_installed'])
            or receipt.get('full_native_and_release_gates_still_required') is not True
            or receipt.get('source_trees_sha256')!=digest(trees)
            or receipt.get('authority_sha256')!=common.sha((APPLICATION/'root-application-authority.json').read_bytes())
            or any(receipt.get(k)!=plan[k] for k in ['proposal_sha256','manifest_sha256','proposed_source_sha256'])):
        raise ValueError('Kafka completed application scope or authority differs')
    # Historical execution authority remains byte-bound; its old reservation is
    # evidence of that completed execution, never authority for a new launch.
    validate_historical_dependencies(mapping['historical_application_dependencies'],authority)
    for key,value in kafka.application_bindings(workspace).items():
        if key=='dependency_sha256':continue  # separately verify frozen execution bytes above
        if authority.get(key)!=value:raise ValueError('Kafka actual approved application code/dossier changed: '+key)
    images=strict_read(APPLICATION/'image-inspection.json')
    kafka.validate_metadata(images['base'],images['candidate'],authority['metadata_disposition'])
    if images['candidate']['Id']!=CANDIDATE:raise ValueError('Kafka actual candidate image changed')
    layer=strict_read(APPLICATION/'layer-audit.json')
    if layer['diff_id']!=images['candidate']['RootFS']['Layers'][-1]:raise ValueError('Kafka production layer differs')
    common.validate_layer_members(layer['members'],kafka.PATHS,trees['after'])
    for name,phase in [('source-before.json','before'),('source-after.json','after'),('source-after-canonical.json','after')]:
        measured=strict_read(APPLICATION/name)
        if measured.get('tree')!=trees[phase] or measured.get('returncode')!=0:raise ValueError('Kafka complete actual source differs')
    for phase in ['before','after']:
        result=strict_read(APPLICATION/('controls-'+phase+'.json'))
        kafka.validate_controls(result,authority['required_'+phase+'_checks'])
        if receipt[phase+'_controls']!=result['record']:raise ValueError('Kafka ordered actual controls differ from receipt')
    negative=strict_read(APPLICATION/'controls-mutations.json')
    common.validate_control_record(negative,authority['required_mutation_checks'])
    if receipt['negative_mutation_controls']!=negative['record']:raise ValueError('Kafka real-source negative mutations differ')
    native=validate_native(APPLICATION,trees)
    if receipt.get('canonical_inventory')!=sorted(kafka.canonical_inventory()) or receipt.get('canonical_passed') is not True:
        raise ValueError('Kafka complete canonical receipt inventory differs')
    if receipt.get('native_runtime_profile')!=native['native_runtime_profile']:
        raise ValueError('Kafka actual tmpfs runtime proof differs')
    image_checkpoint=strict_read(APPLICATION/'checkpoint.json')
    if (mapping['checkpoint']!=receipt['checkpoint'] or image_checkpoint!=receipt['checkpoint']
            or image_checkpoint['image_id']!=CANDIDATE
            or image_checkpoint['archive']!='/mnt/jfs/home/niufang/sweflip/runtime-cache/images/'+CANDIDATE[7:]+'.tar.gz'
            or image_checkpoint.get('gzip_verified') is not True or image_checkpoint.get('bytes')!=327064237
            or image_checkpoint.get('sha256')!='06283741d168d50cd2e592b1c170e27c471b09160be57e4623d06640d5559348'):
        raise ValueError('Kafka exact immutable JFS checkpoint differs')
    if set(mapping['compatibility_files'])!=set(PRIVATE_EVIDENCE_FILES):raise ValueError('Kafka exact four provenance files required')
    roots={_bound(record).parent for record in mapping['compatibility_files'].values()}
    if len(roots)!=1:raise ValueError('Kafka provenance belongs to different staging roots')
    staged=roots.pop()
    for name,record in mapping['compatibility_files'].items():
        if _bound(record)!=(staged/name).resolve():raise ValueError('Kafka provenance filename differs')
    effective=deepcopy(original)
    effective.update(reference_image_id=CANDIDATE,historical_reference_image_id=kafka.FROZEN,frozen_reference_image_id=kafka.FROZEN,
        reference_completion_correction=read(staged/'reference-completion-correction-receipt.json'),
        reference_implementation='Separately reviewed original SSPI/SCRAM reference application; external release hold remains')
    packaged_correction_metadata(staged,effective)
    if (read(staged/'reference-completion-correction.json')!=read(workspace/'proposal.json')
            or read(staged/'reference-completion-correction-approval.json')!=read(workspace/'independent-approval.json')
            or read(staged/'reference-completion-correction-receipt.json')['control_results']!=receipt['after_controls']):
        raise ValueError('Kafka compatible provenance differs from actual approved application')
    return effective


def apply_reviewed_application_reference(row,original,mapping,binding):
    if (mapping.get('format')!=FORMAT or mapping.get('root_reviewed') is not True
            or mapping.get('status')!='approved_application_reference' or mapping.get('scope')!='construction_reference_only'):
        raise ValueError('Kafka application mapping requires explicit root review')
    effective=validate_application_evidence(row,original,mapping)
    effective['construction_reference_mapping']=dict(mapping_file=deepcopy(binding),construction_only=True,
        original_image_id=kafka.ORIGINAL,historical_reference_image_id=kafka.FROZEN,new_reference_image_id=CANDIDATE,
        source_status_accepted=True,release_hold_required=True,checkpoint=deepcopy(mapping['checkpoint']))
    return effective


def install_provenance(row,job,mapping,effective):
    from .construction_reference_mapping import _bound
    job=Path(job);resolved=job.resolve()
    if job.absolute()!=resolved or any(resolved==p or resolved.is_relative_to(p) for p in [SOURCE,HELD,APPLICATION]):
        raise ValueError('Cannot write Kafka application provenance into historical jobs')
    pending=[]
    for name,record in mapping['compatibility_files'].items():
        source=_bound(record);target=job/name
        if target.is_symlink() or (target.exists() and target.read_bytes()!=source.read_bytes()):
            raise ValueError('Kafka existing successor provenance conflicts')
        if not target.exists():pending.append((target,source.read_bytes()))
    if pending and any((job/n).exists() for n in ['execution','baseline.json','observations.json','generation-source.json','validation-snapshot.json']):
        raise ValueError('Cannot retrofit Kafka provenance into executed history')
    job.mkdir(parents=True,exist_ok=True)
    for target,data in pending:
        with target.open('xb') as stream:stream.write(data)
    packaged_correction_metadata(job,effective)


def bind_application_reference(remote,row):
    from .construction_reference_mapping import _bound,construction_environment
    binding=row.get('construction_reference_mapping')
    if not binding or read(_bound(binding)).get('format')!=FORMAT:
        raise ValueError('Kafka prepare requires explicit task-scoped application mapping')
    frozen_row=deepcopy(row)
    def prepare_applied(self):
        expected=construction_environment(frozen_row)
        if read(Path(self.job)/'environment.json')!=expected:raise ValueError('Kafka application environment drifted')
        metadata=packaged_correction_metadata(self.job,expected)
        if (not metadata or metadata['corrected_reference_image_id']!=CANDIDATE
                or metadata['original_image_id']!=kafka.ORIGINAL or metadata['frozen_reference_image_id']!=kafka.FROZEN):
            raise ValueError('Kafka applied reference provenance differs')
        image=self.shell(['docker','image','inspect','--format','{{.Id}}',CANDIDATE],timeout=30).strip()
        if image!=CANDIDATE:raise ValueError('Kafka actual applied image differs')
        self.reference_image=image
        return expected
    remote.prepare_reference=MethodType(prepare_applied,remote)
