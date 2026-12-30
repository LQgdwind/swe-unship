"""Reviewed new full references for explicitly enrolled rejected drafts."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import tarfile

FORMAT='sweflip.reviewed-source-repair-construction-reference.v1'
RUNTIME_FIELDS=('Entrypoint','Cmd','Env','WorkingDir','User','Volumes','ExposedPorts','Labels','StopSignal','Shell','Healthcheck')
CORRECTION_FILES=('reference-completion-correction.json','reference-completion-correction-approval.json',
                  'reference-completion-correction-controls.json','reference-completion-correction-receipt.json')

def _archive_tree(path):
    from .construction_base_mapping import _tree
    entries=[]
    with tarfile.open(path,'r:gz') as stream:
        for member in stream:
            name=member.name.removeprefix('./').rstrip('/')
            if name in {'','.'}:continue
            entry=dict(path=name,mode=member.mode)
            if member.isfile():entry.update(kind='file',bytes=member.size,sha256=hashlib.sha256(stream.extractfile(member).read()).hexdigest())
            elif member.isdir():entry['kind']='directory'
            elif member.issym():entry.update(kind='symlink',target=member.linkname)
            else:raise ValueError('Unsupported full-completion source archive member')
            entries.append(entry)
    return _tree(entries)

def _validate_source(row,original,mapping,proof,correction,source):
    from .construction_reference_mapping import _bound,_read
    from .construction_base_mapping import _tree
    trees=proof.get('complete_tree_comparison',{})
    if any(trees.get(key) is not True for key in ('passed','paths_bytes_modes_links_exact','all_other_members_unchanged')):
        raise ValueError('Full-completion replay lacks complete exact source proof')
    frozen_tree=_tree(trees['frozen_full_completion_members']);actual=_tree(trees['new_reference_members'])
    for field,role,tree in [('frozen_full_completion_source_archive','frozen',frozen_tree),('complete_source_archive','corrected',actual)]:
        archive=_bound(mapping[field]);record=mapping[field]
        if {k:record[k] for k in ('sha256','bytes')}!=proof['source_archives'][role] or _archive_tree(archive)!=tree:
            raise ValueError('Full-completion complete archive source tree differs')
    expected=deepcopy(frozen_tree);changes=[]
    for patch in correction['patches']:
        before=patch['old'].encode();after=patch['new'].encode();name=patch['path']
        if (expected[name].get('kind')!='file' or expected[name].get('sha256')!=hashlib.sha256(before).hexdigest()
                or hashlib.sha256(before).hexdigest()!=patch['original_sha256']):
            raise ValueError('Full-completion correction is not its exact complete preimage')
        expected[name].update(bytes=len(after),sha256=hashlib.sha256(after).hexdigest())
        changes.append(dict(path=name,before=patch['original_sha256'],after=expected[name]['sha256'],unchanged_mode=expected[name]['mode']))
    if expected!=actual or changes!=trees.get('exact_full_file_corrections'):
        raise ValueError('Full-completion source includes retirement, deferral or unrelated changes')
    supplement=_read(source/'generation-source.json')['completed_source_supplement_provenance']['source_sha256']
    if inputs_supplement:=proof['inputs'].get('completed_source_supplement_sha256'):
        if inputs_supplement!=supplement:raise ValueError('Full-completion current draft source supplement changed')
    if not proof['inputs'].get('completed_source_supplement_sha256') or any(frozen_tree[name].get('sha256')!=sha for name,sha in supplement.items()):
        raise ValueError('Full-completion current draft source supplement changed')
    runtime=proof.get('unchanged_runtime_proof',{})
    if (runtime.get('passed') is not True or runtime.get('toolchain_and_dependencies_identical') is not True
            or runtime.get('only_app_changed') is not True
            or runtime.get('original_toolchain')!=runtime.get('new_reference_toolchain')
            or {k:runtime.get('original_runtime_config',{}).get(k) for k in RUNTIME_FIELDS}
                !={k:runtime.get('new_reference_runtime_config',{}).get(k) for k in RUNTIME_FIELDS}
            or any(not (line[2:]=='/app' or line[2:].startswith('/app/')) for line in runtime.get('docker_filesystem_diff',[]))):
        raise ValueError('Full-completion replay changed original runtime/dependencies')
    canonical_files=mapping.get('canonical_test_files',{})
    frozen_tests={k:v for k,v in row['source_row']['frozen_files'].items() if k.startswith('tests/')}
    if set(canonical_files)!=set(frozen_tests):raise ValueError('Full-completion frozen canonical test inventory differs')
    for name,bound in canonical_files.items():
        if _bound(bound)!=(Path(row['upstream'])/name).resolve() or bound['sha256']!=frozen_tests[name]:
            raise ValueError('Full-completion original canonical test bytes changed')

def _validate_native(row,mapping,proof,source,image):
    from .construction_reference_mapping import _bound,_read
    from .assertion_repairs import validate_portable_assertion_approval
    from .new_bench_remote import payload_identity
    material=_read(source/'material.json');approval=_read(source/'assertion-repair-approval.json')
    validate_portable_assertion_approval(material,approval,row['kind'])
    native=proof['native_canonical'];result=_read(_bound(native['result_file']))
    for evidence in native['evidence']:_bound(evidence)
    controllers=[_bound(record) for record in native['controller_files']]
    required={'deepswe_remote.py','new_bench_remote.py'} if row['kind']=='deepswe' else {'new_bench_remote.py','kafka_runtime.py'}
    if len(controllers)!=len(required) or {p.name for p in controllers}!=required:
        raise ValueError('Full-completion measured native controller inventory changed')
    payload=payload_identity(_bound(native['payload_archive']),controllers,row['source_row'])
    invocation=hashlib.sha256(json.dumps([payload,image,'test','round1','upstream']).encode()).hexdigest()
    lineage=_read(_bound(native['lineage_file']))
    baseline=_read(source/'baseline.json')['runs']['round1']['statuses']
    attestation=result.get('executed_assertion_attestation',{})
    if (len(baseline)!=row['source_row']['original_test_case_count'] or any(s!='PASSED' for s in baseline.values())
            or native.get('payload_identity')!=payload or _read(_bound(native['identity_file']))!=invocation
            or lineage.get('image')!=image or lineage.get('payload_identity')!=payload
            or lineage.get('invocation_identity')!=invocation or lineage.get('action')!='test'
            or lineage.get('state')!='round1' or lineage.get('group')!='upstream'
            or result.get('ok') is not True or result.get('state')!='round1' or result.get('group')!='upstream'
            or result.get('native_infrastructure_errors') or result.get('statuses')!=baseline or native.get('statuses')!=baseline
            or result.get('original_test_manifest_sha256')!=_read(source/'generation-source.json')['original_test_manifest_sha256']
            or result.get('original_source_artifacts_preserved') is not True
            or attestation.get('verified_after_native_execution') is not True or attestation.get('phase')!=1
            or attestation.get('policy_sha256')!=approval['policy_sha256']
            or attestation.get('canonical_source_sha256')!=approval['canonical_source_sha256']
            or attestation.get('effective_source_sha256')!=approval['effective_source_sha256']['1']):
        raise ValueError('Full-completion actual original canonical identities/bytes/native execution changed')
    checkpoint=mapping['checkpoint']
    if (checkpoint!=proof.get('checkpoint') or checkpoint.get('image_id')!=image
            or checkpoint.get('archive')!='/mnt/jfs/home/niufang/sweflip/runtime-cache/images/'+image.split(':')[1]+'.tar.gz'
            or checkpoint.get('gzip_verified') is not True or not isinstance(checkpoint.get('bytes'),int)
            or checkpoint['bytes']<=0 or not re.fullmatch(r'[a-f0-9]{64}',str(checkpoint.get('sha256','')))):
        raise ValueError('Full-completion NEW reference checkpoint differs')

def apply_reviewed_source_repair_reference(row,original,mapping,binding):
    from .construction_reference_mapping import _bound,_read
    from .source_repair_admission import verify_construction_admission
    from .reference_completion_correction import packaged_correction_metadata,digest
    if (mapping.get('format')!=FORMAT or mapping.get('root_reviewed') is not True
            or mapping.get('status')!='approved_new_source_repair_reference'
            or mapping.get('scope')!='source_repair_construction_reference_only'):
        raise ValueError('Source-repair reference lacks explicit independent root mapping review')
    config=row.get('source_repair_admission')
    if not config or config!=mapping.get('source_repair_admission'):
        raise ValueError('Source-repair reference requires its exact explicit draft enrollment')
    admission=verify_construction_admission(row)
    if admission is None or admission.get('accepted') is not False:
        raise ValueError('Source-repair reference cannot grant source acceptance')
    authority=admission['authorization_binding']
    if authority!=mapping.get('source_repair_authorization_binding'):
        raise ValueError('Source-repair reference authority is stale or belongs to another draft')
    for field,key in [('source_repair_enrollment','enrollment_path'),('source_repair_authorization','authorization_path')]:
        if _bound(mapping[field])!=Path(config[key]).resolve():raise ValueError('Source-repair reference authority file differs')
    source=Path(row['source_job']).resolve()
    if (mapping.get('id')!=row['id'] or mapping.get('host')!=row['host'] or mapping.get('kind')!=row['kind']
            or row['kind'] not in {'e2e','deepswe'} or original.get('host')!=row['host'] or authority.get('source_job')!=str(source)):
        raise ValueError('Source-repair reference changed exact source/task/host/kind')
    for field,name in [('frozen_source_environment','environment.json'),('current_source_status','status.json'),
                       ('canonical_baseline','baseline.json'),('canonical_source_approval','assertion-repair-approval.json')]:
        if _bound(mapping[field])!=(source/name).resolve():raise ValueError('Source-repair evidence belongs to another source')
    if _read(source/'status.json').get('status')=='accepted':
        raise ValueError('Rejected-source mapping cannot replace the accepted-source admission route')
    if (mapping.get('original_image_id')!=original['original_image_id']
            or mapping.get('historical_reference_image_id')!=original['reference_image_id']
            or mapping.get('source_status_accepted') is not False or mapping.get('recovered_historical_image') is not False
            or mapping.get('full_original_first_round_completion') is not True
            or mapping.get('round2_retirement_or_deferral_applied') is not False):
        raise ValueError('Source-repair reference changed original/history/acceptance/full-completion scope')
    image=mapping.get('new_reference_image_id','')
    if not re.fullmatch(r'sha256:[a-f0-9]{64}',image) or image in {original.get(k) for k in
            ('original_image_id','reference_image_id','base_image_id','browser_image_id','frozen_reference_image_id')}:
        raise ValueError('Source-repair full reference must be an explicitly NEW image')
    files=mapping.get('completion_correction_files',{})
    if set(files)!=set(CORRECTION_FILES):raise ValueError('Full-completion correction evidence inventory differs')
    for name in CORRECTION_FILES:
        if _bound(files[name])!=(source/name).resolve():raise ValueError('Full-completion correction belongs to another draft')
    correction=_read(source/CORRECTION_FILES[0]);metadata=packaged_correction_metadata(source,original)
    frozen=metadata['frozen_reference_image_id']
    if mapping.get('frozen_full_completion_image_id')!=frozen or metadata['corrected_reference_image_id']!=original['reference_image_id']:
        raise ValueError('Full-completion correction changed immutable image lineage')
    replay_auth=_read(_bound(mapping['root_replay_authorization']));_bound(replay_auth['proposal'])
    records=[record for record in replay_auth['records'] if record.get('id')==row['id']]
    if (len(records)!=1 or records[0].get('authorized') is not True or records[0].get('accepted') is not False
            or records[0].get('original_image_must_remain_exact') is not True or records[0].get('source_job')!=str(source)
            or records[0].get('source_repair_authorization_binding')!=authority
            or records[0].get('frozen_full_completion_image_id')!=frozen
            or records[0].get('missing_corrected_reference_image_id')!=original['reference_image_id']
            or records[0].get('approved_correction_proposal_sha256')!=digest(correction)):
        raise ValueError('Full-completion replay lacks its exact root source-repair authorization')
    proof=_read(_bound(mapping['source_replay_proof']));inputs=proof.get('inputs',{})
    if (proof.get('stage')!='canonical_passed' or proof.get('new_reference_image_id')!=image
            or proof.get('frozen_metadata_modified') is not False or proof.get('source_metadata_untouched') is not True
            or proof.get('full_original_first_round_completion') is not True
            or proof.get('round2_retirement_or_deferral_applied') is not False
            or inputs.get('frozen_environment')!=original or inputs.get('original_image_id')!=original['original_image_id']
            or inputs.get('frozen_full_completion_image_id')!=frozen
            or inputs.get('historical_missing_reference_image_id')!=original['reference_image_id']
            or inputs.get('full_completion_correction')!=correction or inputs.get('source_repair_authorization_binding')!=authority
            or inputs.get('root_replay_authorization')!=mapping['root_replay_authorization']
            or inputs.get('full_first_round_completion_only') is not True or inputs.get('round2_reference_edits_applied') is not False):
        raise ValueError('Full-completion replay proof changed source/authority/stage identity')
    _validate_source(row,original,mapping,proof,correction,source)
    _validate_native(row,mapping,proof,source,image)
    if verify_construction_admission(row)['authorization_binding']!=authority:
        raise ValueError('Source-repair reference authority changed during validation')
    effective=deepcopy(original);effective['reference_image_id']=image
    effective['historical_reference_image_id']=original['reference_image_id']
    effective['construction_reference_mapping']=dict(mapping_file=deepcopy(binding),source_replay_proof=deepcopy(mapping['source_replay_proof']),
        original_image_id=original['original_image_id'],historical_reference_image_id=original['reference_image_id'],
        new_reference_image_id=image,host=row['host'],construction_only=True,recovered_historical_image=False,
        source_repair_admission=deepcopy(config),source_repair_authorization_snapshot_sha256=digest(authority),
        source_status_accepted=False,full_original_first_round_completion=True,checkpoint=deepcopy(mapping['checkpoint']))
    return effective
