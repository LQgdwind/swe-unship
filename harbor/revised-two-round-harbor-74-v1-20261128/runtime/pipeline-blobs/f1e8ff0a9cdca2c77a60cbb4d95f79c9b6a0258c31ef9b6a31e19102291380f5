"""Explicit reviewed construction BASE replay, preserving all other image roles."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tarfile

FORMAT='sweflip.reviewed-construction-base.v1'
_IMAGE=re.compile(r'sha256:[a-f0-9]{64}\Z')


def _tree(entries):
    if not isinstance(entries,list):raise ValueError('Construction base needs a complete source tree')
    result={}
    for entry in entries:
        name=entry.get('path') if isinstance(entry,dict) else None
        if (not isinstance(name,str) or PurePosixPath(name).is_absolute()
                or '..' in PurePosixPath(name).parts or '\\' in name
                or name in result or PurePosixPath(name).as_posix()!=name):
            raise ValueError('Invalid or duplicate construction base source path')
        if entry.get('kind') not in {'file','directory','symlink'} or not isinstance(entry.get('mode'),int):
            raise ValueError('Invalid construction base source metadata')
        result[name]=entry
    return result


def _overlay(before,archive,git_files):
    expected=deepcopy(before);observed={}
    with tarfile.open(archive,'r:gz') as stream:
        for member in stream:
            parts=PurePosixPath(member.name).parts
            if not parts or PurePosixPath(member.name).is_absolute() or '..' in parts or '\\' in member.name:
                raise ValueError('Unsafe construction base archive path')
            name='/'.join(parts[1:])
            if not name:continue
            if name in observed:raise ValueError('Duplicate construction base archive path')
            entry=dict(path=name,mode=member.mode)
            if member.isfile():
                body=stream.extractfile(member).read()
                entry.update(kind='file',bytes=member.size,sha256=hashlib.sha256(body).hexdigest())
            elif member.issym():entry.update(kind='symlink',target=member.linkname)
            elif member.isdir():entry['kind']='directory'
            else:raise ValueError('Unsupported construction base archive entry')
            observed[name]=entry;expected[name]=entry
            for parent in PurePosixPath(name).parents:
                if str(parent)!='.' and str(parent) not in expected:
                    expected[str(parent)]=dict(path=str(parent),kind='directory',mode=0o755)
    tracked={name:entry for name,entry in observed.items() if entry['kind']!='directory'}
    required={name:record for name,record in git_files.items() if record.get('kind')!='uninitialized_gitlink'}
    if set(tracked)!=set(required):raise ValueError('Construction base full Git source inventory changed')
    for name,record in required.items():
        entry=tracked[name];mode=record.get('mode')
        if mode=='120000':
            if (entry['kind']!='symlink' or hashlib.sha256(entry['target'].encode()).hexdigest()!=record.get('sha256')):
                raise ValueError('Construction base Git link differs')
        elif (mode not in {'100644','100755'} or entry['kind']!='file'
                or entry['mode']!=int(mode[-3:],8) or entry['sha256']!=record.get('sha256')):
            raise ValueError('Construction base Git bytes or modes differ')
    return expected


def apply_reviewed_base_mapping(row,original):
    """Return a separately reviewed base mapping; never replace a solver original."""
    from .construction_reference_mapping import _bound,_read
    binding=row.get('construction_base_mapping')
    if binding is None:return original
    if row.get('construction_reference_mapping'):
        raise ValueError('Construction base proof cannot be combined with a different reference mapping')
    mapping=_read(_bound(binding))
    if (mapping.get('format')!=FORMAT or mapping.get('root_reviewed') is not True
            or mapping.get('scope')!='construction_base_only' or mapping.get('status')!='approved_new_base'):
        raise ValueError('Construction base mapping lacks explicit root review')
    if (row.get('kind')!='sweeper' or mapping.get('id')!=row['id'] or mapping.get('host')!=row['host']
            or original.get('host')!=row['host']):
        raise ValueError('Construction base mapping changed pinned task/host/kind')
    source=Path(row['source_job']).resolve()
    for field,name in [('frozen_source_environment','environment.json'),('current_source_status','status.json'),
                       ('canonical_baseline','baseline.json'),('original_test_classification','generation-source.json'),
                       ('frozen_runtime_config','runtime-config.json'),
                       ('full_git_snapshot_manifest','git-source-snapshots/manifest.json'),
                       ('base_source_archive','base-source.tar.gz'),('reference_source_archive','reference-source.tar.gz')]:
        if _bound(mapping[field])!=(source/name).resolve():
            raise ValueError('Construction base evidence belongs to another source: '+field)
    if _read(source/'status.json').get('status')!='accepted':
        raise ValueError('Construction base mapping does not grant source acceptance')
    for name in ('original_image_id','reference_image_id','browser_image_id'):
        if mapping.get(name)!=original.get(name):
            raise ValueError('Construction base mapping changed frozen original/reference/browser identity')
    if mapping.get('historical_base_image_id')!=original.get('base_image_id'):
        raise ValueError('Construction base mapping changed historical base identity')
    image=mapping.get('new_base_image_id','')
    if not _IMAGE.fullmatch(image) or image in {original.get(name) for name in
            ('original_image_id','reference_image_id','browser_image_id','base_image_id')}:
        raise ValueError('Construction base mapping needs a distinct new base image')
    if any(mapping.get(flag) is not False for flag in (
            'changes_solver_original','recovered_historical_base','changes_reference','changes_browser')):
        raise ValueError('Construction base mapping changed another runtime role')
    proof=_read(_bound(mapping['source_replay_proof']))
    inputs=proof.get('inputs',{})
    if (proof.get('stage')!='source_replay_passed' or proof.get('new_base_image_id')!=image
            or proof.get('frozen_source_metadata_modified') is not False
            or proof.get('historical_base_id_restored') is not False
            or inputs.get('frozen_environment')!=original
            or inputs.get('source_status_sha256')!=mapping['current_source_status']['sha256']
            or inputs.get('full_git_snapshots_verified') is not True):
        raise ValueError('Construction base replay proof changed source/image binding')
    manifest=_read(source/'git-source-snapshots/manifest.json')
    if inputs.get('git_snapshot_manifest')!=manifest:
        raise ValueError('Construction base full Git snapshot proof changed')
    trees=proof.get('complete_tree_comparison',{})
    if any(trees.get(flag) is not True for flag in ('passed','paths_bytes_modes_links_exact','reference_overlay_exact')):
        raise ValueError('Construction base lacks complete two-tree replay proof')
    before=_tree(trees.get('original_members'))
    for state,field in [('base','new_base_members'),('reference','existing_reference_members')]:
        if (manifest[state].get('archive_sha256')!=mapping[state+'_source_archive']['sha256']
                or manifest[state].get('archive_sha256')!=original['sources'][state]['archive_sha256']
                or manifest[state].get('commit')!=original['sources'][state]['commit']):
            raise ValueError('Construction base frozen full source/commit changed')
        actual=_tree(trees.get(field))
        if actual!=_overlay(before,source/(state+'-source.tar.gz'),manifest[state]['files']):
            raise ValueError('Construction base complete source tree differs: '+state)
    runtime=proof.get('unchanged_runtime_proof',{})
    if runtime.get('passed') is not True or runtime.get('toolchain_and_dependencies_identical') is not True:
        raise ValueError('Construction base lacks unchanged runtime proof')
    if set(proof.get('existing_exact_images',[]))!={original[k] for k in
            ('original_image_id','reference_image_id','browser_image_id')}:
        raise ValueError('Construction base existing runtime identities changed')
    runtime_config=_read(source/'runtime-config.json')
    actual_config=proof.get('original_runtime_config',{})
    if (runtime_config.get('original_image_id')!=original['original_image_id']
            or actual_config.get('Entrypoint')!=runtime_config.get('entrypoint')
            or actual_config.get('Cmd')!=runtime_config.get('command')):
        raise ValueError('Construction base changed frozen original runtime config')
    workflows=Path(_bound(mapping['canonical_workflows'])).read_bytes()
    frozen=row['source_row']['source_row']['workflows'].encode()
    workflow_sha=hashlib.sha256(frozen).hexdigest()
    if workflows!=frozen or mapping.get('canonical_manifest_sha256')!=workflow_sha:
        raise ValueError('Construction base canonical workflow source changed')
    classification=_read(source/'generation-source.json')['original_tests']
    f2p=classification['f2p'];p2p=classification['p2p'];names=f2p+p2p
    if (not f2p or len(names)!=len(set(names)) or len(names)!=row['source_row']['original_test_case_count']
            or mapping.get('original_f2p')!=f2p or mapping.get('original_p2p')!=p2p):
        raise ValueError('Construction base canonical classification changed')
    baseline=_read(source/'baseline.json')['runs']['round1']
    if (baseline.get('statuses')!={name:'PASSED' for name in names}
            or baseline.get('original_test_manifest_sha256')!=workflow_sha):
        raise ValueError('Construction base canonical baseline identities changed')
    for state,actual_image in [('base',image),('round1',original['reference_image_id'])]:
        native=mapping['actual_canonical_executions'][state]
        record=_read(_bound(native['result_file']))
        identity=_read(_bound(native['identity_file']))
        payload=native.get('payload_identity','')
        expected_identity=hashlib.sha256(json.dumps([payload,actual_image,original['browser_image_id'],
            'test',state,'upstream',None]).encode()).hexdigest()
        expected_statuses={name:'FAILED' if state=='base' and name in f2p else 'PASSED' for name in names}
        if (not re.fullmatch(r'[a-f0-9]{64}',payload) or identity!=expected_identity
                or native.get('exact_image_id')!=actual_image or native.get('browser_image_id')!=original['browser_image_id']
                or native.get('exact_workflow_ids')!=sorted(names) or native.get('statuses')!=expected_statuses
                or record.get('statuses')!=expected_statuses or record.get('ok') is not True
                or record.get('state')!=state or record.get('group')!='upstream'
                or record.get('native_infrastructure_errors') or record.get('original_test_manifest_sha256')!=workflow_sha):
            raise ValueError('Construction base actual canonical identity/result changed: '+state)
        for evidence in native['evidence']:_bound(evidence)
    checkpoint=mapping['checkpoint']
    if (checkpoint.get('image_id')!=image or checkpoint.get('archive')!=
            '/mnt/jfs/home/niufang/sweflip/runtime-cache/images/'+image.split(':')[1]+'.tar.gz'
            or checkpoint.get('gzip_verified') is not True
            or not re.fullmatch(r'[a-f0-9]{64}',str(checkpoint.get('sha256','')))
            or not isinstance(checkpoint.get('bytes'),int) or checkpoint['bytes']<=0):
        raise ValueError('Construction base lacks its immutable image checkpoint')
    effective=deepcopy(original)
    effective['base_image_id']=image;effective['historical_base_image_id']=original['base_image_id']
    effective['construction_base_mapping']=dict(mapping_file=deepcopy(binding),source_replay_proof=mapping['source_replay_proof'],
        historical_base_image_id=original['base_image_id'],new_base_image_id=image,
        original_image_id=original['original_image_id'],reference_image_id=original['reference_image_id'],
        browser_image_id=original['browser_image_id'],construction_only=True,recovered_historical_image=False,
        checkpoint=deepcopy(checkpoint))
    return effective
