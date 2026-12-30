"""Review generated OpenAPI runtime models for unknown-entry retention."""
import base64
import hashlib
import io
import json
import os
import tokenize
from pathlib import Path

POLICY = 'openapi_unknown_entry_retention_v1'
MARKER = 'SWEFLIP_OPENAPI_MODEL_EVIDENCE:'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def requires_openapi_unknown_semantics(material):
    return material.get('openapi_unknown_semantics_review', {}).get('policy') == POLICY


def validate_generated_record(record):
    if record.get('policy') != POLICY or not record.get('files') or not isinstance(record.get('observations'),dict) or not record['observations']:
        raise ValueError('Generated OpenAPI evidence missing models or runtime observations')
    # Model emission is a trusted probe artifact, not solver-authored approval.
    for name,row in record['files'].items():
        if Path(name).is_absolute() or '..' in Path(name).parts or '\\' in name or ':' in name:
            raise ValueError('Generated OpenAPI source path escapes root')
        raw=base64.b64decode(row['raw_base64'],validate=True)
        if digest(raw)!=row['raw_sha256'] or len(raw)!=row['bytes'] or raw.decode('utf-8')!=row['content']:
            raise ValueError('Generated OpenAPI source bytes differ')


def emit_generated_model_evidence(package_root, *, observations):
    """Private probes call before temporary output cleanup, after actual runtime calls."""
    root=Path(package_root).resolve();files={}
    for path in sorted(root.rglob('*.py')):
        if path.is_symlink():raise ValueError('Generated model source symlink is not inspectable')
        raw=path.read_bytes()
        files[path.relative_to(root).as_posix()]=dict(content=raw.decode('utf-8'),
            raw_base64=base64.b64encode(raw).decode(),raw_sha256=digest(raw),bytes=len(raw))
    record=dict(policy=POLICY,files=files,observations=observations)
    validate_generated_record(record)
    encoded=json.dumps(record,sort_keys=True,ensure_ascii=True)
    destination=os.environ.get('SWEFLIP_OPENAPI_EVIDENCE_DIR')
    if destination:
        import uuid
        folder=Path(destination);folder.mkdir(parents=True,exist_ok=True)
        (folder/(uuid.uuid4().hex+'.json')).write_text(encoded,encoding='utf-8')
    else:
        print(MARKER+encoded,flush=True)


def collect_openapi_unknown_source(request, result, *, state, group, app=Path('/app')):
    if request.get('openapi_unknown_semantics_review_policy') != POLICY or group != 'p2p':
        return None
    app = Path(app).resolve()
    files, omitted = {}, []
    excluded = {'.git', 'vendor', 'node_modules', '.venv', 'venv', 'build', 'dist', 'tests', 'target'}
    for directory, dirs, names in os.walk(app):
        for name in dirs:
            p = Path(directory) / name
            if name in excluded or p.is_symlink():
                omitted.append(dict(path=p.relative_to(app).as_posix(), reason='excluded dependency/test/build or symlink subtree',
                    uninspected_subtree=True, not_assumed_irrelevant=True))
        dirs[:] = [n for n in dirs if n not in excluded and not (Path(directory) / n).is_symlink()]
        for name in names:
            p = Path(directory) / name
            if p.suffix not in {'.py', '.jinja', '.jinja2', '.j2'}:
                continue
            if name.startswith('test_') or name.endswith('_test.py') or p.is_symlink():
                omitted.append(dict(path=p.relative_to(app).as_posix(), reason='test or symlink source', not_assumed_irrelevant=True))
                continue
            raw = p.read_bytes()
            if p.suffix == '.py':
                with tokenize.open(p) as stream:text=stream.read()
            else:text=raw.decode('utf-8')
            files[p.relative_to(app).as_posix()] = dict(content=text, raw_base64=base64.b64encode(raw).decode(), raw_sha256=digest(raw), bytes=len(raw))
    if not files:
        raise ValueError('No actual OpenAPI unknown-entry production source collected')
    value = dict(policy=POLICY, state=state, group=group, files=files, omitted_inventory=omitted)
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    (Path(result) / 'openapi_unknown-semantics-source.json').write_bytes(raw)
    generated=[]
    for evidence in sorted((Path(result)/'openapi-generated-evidence').glob('*.json')):
        record=json.loads(evidence.read_text(encoding='utf-8'))
        validate_generated_record(record);generated.append(record)
    generated_raw=json.dumps(generated,sort_keys=True,ensure_ascii=True).encode()
    (Path(result)/'openapi_unknown-generated-runtime.json').write_bytes(generated_raw)
    return dict(policy=POLICY, bundle_sha256=digest(raw), files=len(files),
        generated_runtime_sha256=digest(generated_raw),generated_runtime_records=len(generated))


def native_openapi_unknown_source(folder, material, state, *, require_passing_p2p=True):
    folder = Path(folder)
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    hashes = {p: digest(t.encode()) for p, t in material['test_files'].items()}
    if (not result.get('ok') or (require_passing_p2p and result.get('native_infrastructure_errors')) or result.get('state') != state
            or result.get('group') != 'p2p' or result.get('test_sha256') != hashes):
        raise ValueError('OpenAPI unknown-entry semantics lacks current complete native P2P binding')
    raw = (folder / 'openapi_unknown-semantics-source.json').read_bytes()
    recorded = result.get('openapi_unknown_semantics_collection', {})
    if not isinstance(recorded,dict) or recorded.get('policy') != POLICY or recorded.get('bundle_sha256') != digest(raw):
        raise ValueError('OpenAPI unknown-entry source collection differs from native result')
    bundle = json.loads(raw)
    if bundle.get('policy') != POLICY or bundle.get('state') != state or bundle.get('group') != 'p2p':
        raise ValueError('OpenAPI unknown-entry source collection phase mismatch')
    if not bundle.get('files') or len(bundle['files']) != recorded.get('files'):
        raise ValueError('OpenAPI unknown-entry source inventory missing')
    for name, row in bundle['files'].items():
        if Path(name).is_absolute() or '..' in Path(name).parts or '\\' in name or ':' in name or digest(base64.b64decode(row['raw_base64'],validate=True)) != row['raw_sha256']:
            raise ValueError('OpenAPI unknown-entry source content/path changed')
        raw_source=base64.b64decode(row['raw_base64'],validate=True)
        if name.endswith('.py'):
            encoding,_=tokenize.detect_encoding(io.BytesIO(raw_source).readline)
            decoded=raw_source.decode(encoding).replace('\r\n','\n').replace('\r','\n')
        else:decoded=raw_source.decode('utf-8')
        if decoded!=row['content'] or len(raw_source)!=row['bytes']:
            raise ValueError('OpenAPI unknown-entry decoded source differs from native bytes')
    lineage = json.loads((folder / 'execution-lineage.json').read_text(encoding='utf-8'))
    identity = digest(json.dumps([lineage['payload_identity'], lineage['image'], lineage['action'], lineage['state'], lineage['group']]).encode())
    if (json.loads((folder / 'identity.json').read_text(encoding='utf-8')) != identity
            or lineage.get('invocation_identity') != identity or lineage.get('action') != 'test'
            or lineage.get('state') != state or lineage.get('group') != 'p2p'):
        raise ValueError('OpenAPI unknown-entry semantics invocation lineage mismatch')
    statuses=result.get('statuses',{})
    required={test['id'] for test in material['groups']['p2p']['tests']}
    # The semantic pair phase, not the native runner's state label, determines
    # scoring: exported final checks also use native state='round1'.
    if require_passing_p2p and (not required or any(statuses.get(node)!='PASSED' for node in required)):
        raise ValueError('Paired source review requires all final native P2P identities passing')
    generated_raw=(folder/'openapi_unknown-generated-runtime.json').read_bytes()
    if digest(generated_raw)!=recorded.get('generated_runtime_sha256'):
        raise ValueError('Generated OpenAPI runtime bundle differs from native result')
    generated=json.loads(generated_raw)
    if len(generated)!=recorded.get('generated_runtime_records'):
        raise ValueError('Generated OpenAPI runtime record count differs')
    for value in generated:validate_generated_record(value)
    if require_passing_p2p and not generated:
        raise ValueError('No actual generated-model/runtime evidence collected')
    return dict(files=bundle['files'], generated_runtime_evidence=generated, omitted_inventory=bundle.get('omitted_inventory', []),
        historical_generated_outcomes_are_diagnostic=not require_passing_p2p,
        runtime_outcomes={node:statuses.get(node,'MISSING') for node in sorted(required)}, diagnostic_native_infrastructure_errors=result.get('native_infrastructure_errors',[]),
        binding=dict(execution_lineage=lineage, native_identity=identity,
            native_result_sha256=digest((folder / 'result.json').read_bytes()), bundle_sha256=digest(raw),
            generated_runtime_sha256=digest(generated_raw),
            stdout_sha256=digest((folder / 'stdout.txt').read_bytes()), reference_replacement_used=False))



def review_openapi_unknown_sources(job, context, spec, material, round1_folder, round2_folder, *, round2_native_state='round2', round1_semantics_required=True):
    from .requirements_audit import model_call
    from .bulk_review import save
    states = {phase: native_openapi_unknown_source(folder, material, state, require_passing_p2p=phase=='round2' or round1_semantics_required) for phase, folder, state in
        [('round1', round1_folder, 'round1'), ('round2', round2_folder, round2_native_state)]}
    contents, inventories = {}, {}
    # Supply actual generator/template source with the generated models, runtime
    # observations and native image lineage. Never substitute reference source.
    selected=set(path for value in states.values() for path in value['files'])
    for phase, data in states.items():
        inventories[phase] = {k: v for k, v in data.items() if k != 'files'}
        inventories[phase]['files'] = {}
        for path, row in data['files'].items():
            if path in selected:contents[row['raw_sha256']] = row['content']
            inventories[phase]['files'][path] = {k: v for k, v in row.items() if k not in {'content','raw_base64'}}
    data = dict(round1_semantics_required=round1_semantics_required,original_task=context['original_task'], final_spec=spec, actual_native_source_by_phase=inventories,
        supplied_source_contents=contents, supplied_source_paths=sorted(selected),
        trusted_probe_sources=material['test_files'],
        collected_but_not_initially_supplied_paths=sorted({path for value in states.values()
            for path in value['files']} - selected), policy=POLICY)
    identity = digest(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())
    instruction='''Independently inspect ACTUAL paired solver generator Python/templates, actual generated
Python models and actual runtime observations bound to the same native invocation. Assess ONLY the final
round2 unknown-entry retirement requirement. Follow from_dict construction, instance initialization,
serialization and mapping operations through actual generated reachable code and generator/template dataflow.
Round1 may retain the original unknown-entry behavior; do not penalize it for lacking the new retirement.
Round2 must not keep unknown input entries in hidden instance/class/external state, retransmit them, or
retain the retired mapping operations. A renamed hidden dictionary must fail even when public names disappear
and to_dict filters it. Follow reachable entry values, aliases, closures, class state and delegated helpers.
Accept unrelated metadata, helper methods, optional private helpers, harmless unused names/import aliases,
annotation text and compatibility declarations which do not implement retired runtime storage/capabilities.
Do not impose a class namespace/name ban, reference source equality, mandatory field layout or architecture.
A name alone is neither violation nor compliance. Actual generated source and runtime observations must be
inspected; native finite checks alone do not establish hidden-state absence. The original and final public
requirements are authority; hash identities bind bytes only. No edits or reference source substitution.
The supplied test source is a trusted private producer of runtime evidence; verify its actual generation,
imports, input and observation paths. If it merely fabricates evidence, report insufficient actual execution.
Inventory omissions are uninspected, not proof of irrelevance. Request exact needed_paths for relevant
unavailable delegation; do not approve missing generated models or runtime observations. State finite-source
review limits without inventing a general machine-checked whole-program proof obligation.
Return {passed:boolean,evidence_sufficient:boolean,round2_unknown_entries_not_retained:boolean,
round2_retired_mapping_absent:boolean,generated_runtime_evidence_reviewed:boolean,
source_paths_reviewed:[string],blockers:[{path,quote,reason}],needed_paths:[string],limits:[string]}.
'''
    instruction="SCORING PHASE AUTHORITY: Author reference validation requires both states' complete native evidence and original retained semantics. In actual solver grading, when round1_semantics_required is false, semantic phase round1 is provenance/context ONLY: its generated probe failures, errors, missing outcomes or source-semantic defects never create an extra original-round score or a final rejection if final code repairs them. Reject final phase round2 only for its own demonstrated retained-contract defects, missing trusted source/lineage, or final scored native failure. Do not demand any final deletion behavior in round1. Preserve original-round observations verbatim and keep no reference substitution. This explicit semantic phase rule overrides generic 'both phases' wording below. "+instruction
    for expansion in range(3):
        identity=digest(json.dumps(data,sort_keys=True,ensure_ascii=False).encode())
        verdict=model_call(Path(job),'openapi_unknown-source-review-'+identity[:24],instruction,data)
        needed=verdict.get('needed_paths',[])
        available={path for value in states.values() for path in value['files']}
        additions=set(needed)-selected if isinstance(needed,list) else set()
        if not additions or not additions<=available or expansion==2:break
        selected.update(additions)
        data['supplied_source_contents']={row['raw_sha256']:row['content']
            for value in states.values() for path,row in value['files'].items() if path in selected}
        data['supplied_source_paths']=sorted(selected)
        data['collected_but_not_initially_supplied_paths']=sorted(available-selected)
    passed = (verdict.get('passed') is True and verdict.get('evidence_sufficient') is True
        and verdict.get('round2_unknown_entries_not_retained') is True
        and verdict.get('round2_retired_mapping_absent') is True
        and verdict.get('generated_runtime_evidence_reviewed') is True
        and bool(verdict.get('source_paths_reviewed')) and not verdict.get('blockers') and not verdict.get('needed_paths'))
    receipt = dict(passed=passed, input_sha256=identity, review=verdict, policy=POLICY,
        actual_native_bindings={p: d['binding'] for p, d in states.items()}, same_solver_pair_required=True, round1_semantics_required=round1_semantics_required,
        reference_source_match_required=False, runtime_collection_alone_is_not_approval=True)
    save(Path(job) / 'openapi_unknown-semantics-review.json', receipt)
    return receipt
