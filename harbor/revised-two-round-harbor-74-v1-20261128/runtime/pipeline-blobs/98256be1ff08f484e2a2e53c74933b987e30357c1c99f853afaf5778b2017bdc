"""Review actual Mongita retired update lookup boundaries."""
import base64
import io
import tokenize
import hashlib
import json
import os
from pathlib import Path, PurePosixPath

POLICY = 'mongita_update_lookup_boundary_v1'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def requires_mongita_boundary_semantics(material):
    return material.get('mongita_boundary_semantics_review', {}).get('policy') == POLICY


def decode_source(raw):
    error=None
    try:
        encoding=tokenize.detect_encoding(io.BytesIO(raw).readline)[0]
        text=raw.decode(encoding)
    except (SyntaxError,UnicodeError,LookupError) as exception:
        encoding,text='latin-1',raw.decode('latin-1')
        error=str(exception)
    return encoding,text.replace('\r\n','\n').replace('\r','\n'),error


def collect_mongita_boundary_source(request, result, *, state, group, app=Path('/app')):
    if request.get('mongita_boundary_semantics_review_policy') != POLICY or group != 'p2p':
        return None
    app = Path(app).resolve()
    files, omitted = {}, []
    visited={}
    for directory, dirs, names in os.walk(app,followlinks=True):
        resolved=Path(directory).resolve()
        if resolved in visited:
            omitted.append(dict(path=Path(directory).relative_to(app).as_posix(),reason='already collected resolved source directory',collected_as=visited[resolved],resolved_source_directory=str(resolved),not_assumed_irrelevant=True))
            dirs[:]=[];continue
        visited[resolved]=Path(directory).relative_to(app).as_posix()
        for name in names:
            p = Path(directory) / name
            if not p.is_file():
                omitted.append(dict(path=p.relative_to(app).as_posix(),reason='nonregular filesystem entry; reachable provenance unresolved',not_assumed_irrelevant=True))
                continue
            raw = p.read_bytes()
            encoding,text,error=decode_source(raw)
            files[p.relative_to(app).as_posix()] = dict(content=text,encoding=encoding,
                python_encoding_error=error,raw_base64=base64.b64encode(raw).decode(),raw_sha256=digest(raw),bytes=len(raw))
    if not files:
        raise ValueError('No actual Mongita update-lookup boundary production source collected')
    value = dict(policy=POLICY, state=state, group=group, files=files, omitted_inventory=omitted)
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    (Path(result) / 'mongita_boundary-semantics-source.json').write_bytes(raw)
    return dict(policy=POLICY, bundle_sha256=digest(raw), files=len(files))


def native_mongita_boundary_source(folder, material, state, *, require_passing_tests=True):
    folder = Path(folder)
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    hashes = {p: digest(t.encode()) for p, t in material['test_files'].items()}
    if (not result.get('ok') or (require_passing_tests and result.get('native_infrastructure_errors')) or result.get('state') != state
            or result.get('group') != 'p2p' or result.get('test_sha256') != hashes):
        raise ValueError('Mongita update-lookup boundary semantics lacks current successful native P2P binding')
    raw = (folder / 'mongita_boundary-semantics-source.json').read_bytes()
    recorded = result.get('mongita_boundary_semantics_collection', {})
    if not isinstance(recorded,dict) or recorded.get('policy') != POLICY or recorded.get('bundle_sha256') != digest(raw):
        raise ValueError('Mongita update-lookup boundary source collection differs from native result')
    bundle = json.loads(raw)
    if bundle.get('policy') != POLICY or bundle.get('state') != state or bundle.get('group') != 'p2p':
        raise ValueError('Mongita update-lookup boundary source collection phase mismatch')
    if not bundle.get('files') or len(bundle['files']) != recorded.get('files'):
        raise ValueError('Mongita update-lookup boundary source inventory missing')
    for name, row in bundle['files'].items():
        if PurePosixPath(name).is_absolute() or '..' in PurePosixPath(name).parts or digest(base64.b64decode(row['raw_base64'],validate=True)) != row['raw_sha256']:
            raise ValueError('Mongita update-lookup boundary source content/path changed')
        raw_source=base64.b64decode(row['raw_base64'],validate=True)
        encoding,text,error=decode_source(raw_source)
        if text!=row['content'] or len(raw_source)!=row['bytes'] or ('encoding' in row and row['encoding']!=encoding):
            raise ValueError('Mongita boundary decoded source differs from actual native bytes')
    lineage = json.loads((folder / 'execution-lineage.json').read_text(encoding='utf-8'))
    identity = digest(json.dumps([lineage['payload_identity'], lineage['image'], lineage['action'], lineage['state'], lineage['group']]).encode())
    if (json.loads((folder / 'identity.json').read_text(encoding='utf-8')) != identity
            or lineage.get('invocation_identity') != identity or lineage.get('action') != 'test'
            or lineage.get('state') != state or lineage.get('group') != 'p2p'):
        raise ValueError('Mongita update-lookup boundary semantics invocation lineage mismatch')
    statuses=result.get('statuses',{})
    required={test['id'] for test in material['groups']['p2p']['tests']}
    if not required or (require_passing_tests and any(statuses.get(node)!='PASSED' for node in required)):
        raise ValueError('Mongita update-lookup boundary semantic review requires all actual native P2P identities passing')
    return dict(files=bundle['files'], omitted_inventory=bundle.get('omitted_inventory', []),
        runtime_outcomes={node:statuses.get(node,'NOT_RECORDED') for node in sorted(required)},
        generated_p2p_required_for_acceptance=require_passing_tests,
        diagnostic_native_infrastructure_errors=[] if require_passing_tests else result.get('native_infrastructure_errors',[]),
        binding=dict(execution_lineage=lineage, native_identity=identity,
            native_result_sha256=digest((folder / 'result.json').read_bytes()), bundle_sha256=digest(raw),
            stdout_sha256=digest((folder / 'stdout.txt').read_bytes()), reference_replacement_used=False))



def review_mongita_boundary_sources(job, context, spec, material, round1_folder, round2_folder, *, round2_native_state='round2', round1_semantics_required=True):
    from .requirements_audit import model_call
    from .bulk_review import save
    states = {phase: native_mongita_boundary_source(folder, material, state, require_passing_tests=phase=='round2' or round1_semantics_required) for phase, folder, state in
        [('round1', round1_folder, 'round1'), ('round2', round2_folder, round2_native_state)]}
    contents, inventories = {}, {}
    # Keep the full native source bundle. Supply the actual deferred-invocation source closure
    # first, with every other collected path/hash explicitly inventoried.
    # Unrelated implementation bodies do not fit in the inference context and are not
    # silently considered reviewed. A reviewer can demand any collected path.
    selected={path for value in states.values() for path in value['files'] if path.endswith('.py')}
    for phase, data in states.items():
        inventories[phase] = {k: v for k, v in data.items() if k != 'files'}
        inventories[phase]['files'] = {}
        for path, row in data['files'].items():
            if path in selected:contents[row['raw_sha256']] = row['content']
            inventories[phase]['files'][path] = {k: v for k, v in row.items() if k not in {'content','raw_base64'}}
    data = dict(original_task=context['original_task'], final_spec=spec, actual_native_source_by_phase=inventories,
        supplied_source_contents=contents, supplied_source_paths=sorted(selected),
        collected_but_not_initially_supplied_paths=sorted({path for value in states.values()
            for path in value['files']} - selected), policy=POLICY,
        assessment_scope_version='actual-retired-lookup-versus-named-subcollection-v1',
        round1_semantics_required=round1_semantics_required)
    identity = digest(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())
    instruction='''Independently inspect ACTUAL paired solver Python production source bound to exact native preservation execution. Assess ONLY final round2 lookup of update_one and update_many: both attributes are retrievable callable invocation-time rejection boundaries, not ordinary dynamic named-subcollection fallback. Follow actual class/instance lookup, __getattribute__/__getattr__, descriptors, explicit methods, proxies and delegated objects; inspect reachable dataflow rather than matching names. Round1 may implement original updating behavior. A correct explicit method, descriptor or callable proxy is acceptable, INCLUDING a legitimate Collection-derived proxy. Do not require specific private helpers, layout, messages, exact signature spelling or isinstance exclusions. Ordinary dynamic subcollection fallback must fail even when collections happen to be callable and __call__ raises MongitaNotImplementedError. The public contract explicitly excludes it; finite exception probes alone do not establish actual boundary semantics. Do not reject unrelated named-subcollection functionality or impose unsupported storage, copying or architectural requirements. This bounded semantic gate does not substitute reference source, patch solver code, or assert a whole-program theorem. Supplied inventory omissions are uninspected, not automatically irrelevant. Request exact needed_paths when reachable source is unavailable. Return {passed:boolean,evidence_sufficient:boolean,retired_update_lookup_boundaries_present:boolean,source_paths_reviewed:[string],blockers:[{path,quote,reason}],needed_paths:[string],limits:[string]}.'''
    if not round1_semantics_required:instruction+='''
ROUND SCORING BOUNDARY: Round1 is scored ONLY on its original benchmark tests. Its generated
P2P outcomes, including failed/missing/import/collection outcomes, are diagnostics and never an added
round1 duty or delayed round2 failure. The actual round1 source/lineage is supplied only as paired
provenance and context. Assess semantic acceptance on actual FINAL logical round2 source only, even
when round2_native_state is 'round1' in exported grading. A first implementation's semantic defect that
is repaired in final code does not fail this gate. Final generated P2P, all unretired originals and all
final source-semantic obligations remain mandatory. Missing/tampered actual source or invocation
identity is still insufficient evidence; diagnostic outcomes never excuse source substitution.
'''
    if round1_semantics_required:instruction+='\nREFERENCE AUTHORING: Require the original source semantics in both verified reference comparison states, with every generated P2P identity passing. The final retirement rule applies only to round2. This construction validation is separate from solver grading.\n'
    for expansion in range(3):
        identity=digest(json.dumps(data,sort_keys=True,ensure_ascii=False).encode())
        verdict=model_call(Path(job),'mongita_boundary-source-review-'+identity[:24],instruction,data)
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
        and verdict.get('retired_update_lookup_boundaries_present') is True
        and bool(verdict.get('source_paths_reviewed')) and not verdict.get('blockers') and not verdict.get('needed_paths'))
    receipt = dict(passed=passed, input_sha256=identity, review=verdict, policy=POLICY,
        actual_native_bindings={p: d['binding'] for p, d in states.items()}, same_solver_pair_required=True,
        round1_semantics_required=round1_semantics_required,
        reference_source_match_required=False, runtime_collection_alone_is_not_approval=True)
    save(Path(job) / 'mongita_boundary-semantics-review.json', receipt)
    return receipt
