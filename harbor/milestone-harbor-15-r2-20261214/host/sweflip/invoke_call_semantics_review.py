"""Review actual Invoke deferred invocation and clone semantics."""
import hashlib
import json
import os
import base64
import io
import tokenize
from pathlib import Path

POLICY = 'invoke_call_clone_semantics_v1'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def requires_invoke_call_semantics(material):
    return material.get('invoke_call_semantics_review', {}).get('policy') == POLICY


def collect_invoke_call_source(request, result, *, state, group, app=Path('/app')):
    if request.get('invoke_call_semantics_review_policy') != POLICY or group != 'p2p':
        return None
    app = Path(app).resolve()
    files, omitted = {}, []
    # Vendor, build, and test-like paths can contain publicly delegated code.
    # Retain their actual source for exact-path review expansion. Resolve links
    # while preventing directory cycles; directory names imply no semantics.
    visited = set()
    for directory, dirs, names in os.walk(app, followlinks=True):
        resolved = Path(directory).resolve()
        if resolved in visited:
            dirs[:] = []
            omitted.append(dict(path=Path(directory).relative_to(app).as_posix(),
                resolved_path=str(resolved),reason='already collected resolved directory; cycle prevented',not_assumed_irrelevant=True))
            continue
        visited.add(resolved)
        dirs[:] = [n for n in dirs if n != '.git']
        for name in names:
            p = Path(directory) / name
            if p.suffix != '.py':
                continue
            raw = p.read_bytes()
            encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
            text = raw.decode(encoding)
            files[p.relative_to(app).as_posix()] = dict(content=text, raw_sha256=digest(raw), bytes=len(raw),
                encoding=encoding, raw_base64=base64.b64encode(raw).decode('ascii'),resolved_path=str(p.resolve()))
    if not files:
        raise ValueError('No actual Invoke deferred-call clone production source collected')
    value = dict(policy=POLICY, state=state, group=group, files=files, omitted_inventory=omitted)
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    (Path(result) / 'invoke_call-semantics-source.json').write_bytes(raw)
    return dict(policy=POLICY, bundle_sha256=digest(raw), files=len(files))


def native_invoke_call_source(folder, material, state, *, require_passing_p2p=True):
    folder = Path(folder)
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    hashes = {p: digest(t.encode()) for p, t in material['test_files'].items()}
    if (not result.get('ok') or (require_passing_p2p and result.get('native_infrastructure_errors')) or result.get('state') != state
            or result.get('group') != 'p2p' or result.get('test_sha256') != hashes):
        raise ValueError('Invoke deferred-call clone semantics lacks current complete native P2P binding')
    raw = (folder / 'invoke_call-semantics-source.json').read_bytes()
    recorded = result.get('invoke_call_semantics_collection', {})
    if not isinstance(recorded,dict) or recorded.get('policy') != POLICY or recorded.get('bundle_sha256') != digest(raw):
        raise ValueError('Invoke deferred-call clone source collection differs from native result')
    bundle = json.loads(raw)
    if bundle.get('policy') != POLICY or bundle.get('state') != state or bundle.get('group') != 'p2p':
        raise ValueError('Invoke deferred-call clone source collection phase mismatch')
    if not bundle.get('files') or len(bundle['files']) != recorded.get('files'):
        raise ValueError('Invoke deferred-call clone source inventory missing')
    for name, row in bundle['files'].items():
        source = base64.b64decode(row['raw_base64'],validate=True) if 'raw_base64' in row else row['content'].encode()
        if (Path(name).is_absolute() or '..' in Path(name).parts or digest(source) != row['raw_sha256']
                or len(source)!=row.get('bytes') or source.decode(row.get('encoding','utf-8'))!=row['content']):
            raise ValueError('Invoke deferred-call clone source content/path changed')
    lineage = json.loads((folder / 'execution-lineage.json').read_text(encoding='utf-8'))
    identity = digest(json.dumps([lineage['payload_identity'], lineage['image'], lineage['action'], lineage['state'], lineage['group']]).encode())
    if (json.loads((folder / 'identity.json').read_text(encoding='utf-8')) != identity
            or lineage.get('invocation_identity') != identity or lineage.get('action') != 'test'
            or lineage.get('state') != state or lineage.get('group') != 'p2p'):
        raise ValueError('Invoke deferred-call clone semantics invocation lineage mismatch')
    statuses=result.get('statuses',{})
    required={test['id'] for test in material['groups']['p2p']['tests']}
    # The semantic pair phase, not the native runner's state label, determines
    # scoring: exported final checks also use native state='round1'.
    if require_passing_p2p and (not required or any(statuses.get(node)!='PASSED' for node in required)):
        raise ValueError('Paired source review requires all final native P2P identities passing')
    return dict(files=bundle['files'], omitted_inventory=bundle.get('omitted_inventory', []),
        historical_generated_outcomes_are_diagnostic=not require_passing_p2p,
        runtime_outcomes={node:statuses.get(node,'MISSING') for node in sorted(required)}, diagnostic_native_infrastructure_errors=result.get('native_infrastructure_errors',[]),
        binding=dict(execution_lineage=lineage, native_identity=identity,
            native_result_sha256=digest((folder / 'result.json').read_bytes()), bundle_sha256=digest(raw),
            stdout_sha256=digest((folder / 'stdout.txt').read_bytes()), reference_replacement_used=False))



def review_invoke_call_sources(job, context, spec, material, round1_folder, round2_folder, *, round2_native_state='round2', round1_semantics_required=True):
    from .requirements_audit import model_call
    from .bulk_review import save
    states = {phase: native_invoke_call_source(folder, material, state, require_passing_p2p=phase=='round2' or round1_semantics_required) for phase, folder, state in
        [('round1', round1_folder, 'round1'), ('round2', round2_folder, round2_native_state)]}
    contents, inventories = {}, {}
    # Keep the full native source bundle. Supply the actual deferred-invocation source closure
    # first, with every other collected path/hash explicitly inventoried.
    # Unrelated implementation bodies do not fit in the inference context and are not
    # silently considered reviewed. A reviewer can demand any collected path.
    selected={path for value in states.values() for path in value['files'] if path.startswith('invoke/')}
    for phase, data in states.items():
        inventories[phase] = {k: v for k, v in data.items() if k != 'files'}
        inventories[phase]['files'] = {}
        for path, row in data['files'].items():
            if path in selected:contents[row['raw_sha256']] = row['content']
            inventories[phase]['files'][path] = {k: v for k, v in row.items() if k not in {'content','raw_base64'}}
    data = dict(round1_semantics_required=round1_semantics_required,original_task=context['original_task'], final_spec=spec, actual_native_source_by_phase=inventories,
        supplied_source_contents=contents, supplied_source_paths=sorted(selected),
        collected_but_not_initially_supplied_paths=sorted({path for value in states.values()
            for path in value['files']} - selected), policy=POLICY,
        assessment_scope_version='clone-and-task-declaration-dataflow-v2')
    identity = digest(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())
    instruction='''Independently inspect ACTUAL paired solver Python production source bound to exact native preservation execution. Assess ONLY original Invoke call(task,*args,**kwargs) creating a deferred invocation and Call.clone() preserving its represented task and bound arguments. Read actual reachable construction and clone dataflow in both phases, including delegated implementation paths. Accept any correct representation, class architecture, copying/sharing policy, parameter storage, helper names, aliasing and public API consistent with the original requirement. No requirement for fields named task/args/kwargs, particular __dict__, class location, equality between Call instances, serializability, deep-copy semantics for arbitrary objects, or a newly invented direct Call execution API is authorized. The original pre/post execution retirement must remain effective; this gate never reinstates dependency execution to observe clone semantics. A clone that changes the represented task, drops bound positional arguments or replaces supplied keyword arguments must fail even when finite native P2P declarations still pass. A correct opaque callable representation must pass. Follow actual dataflow, not keywords or reference-source similarity. Never replace solver source with reference code. Complete actual source inventory is supplied with initial invoke closure bodies; request exact needed_paths for other collected delegated source, and do not presume omitted dependencies irrelevant. If evidence is insufficient, fail closed with needed_paths/qualified source quotes. This is a bounded source assessment, not a whole-program theorem or requirement to prove arbitrary user data semantics. Return {passed:boolean,evidence_sufficient:boolean,deferred_invocation_clone_preserved:boolean,source_paths_reviewed:[string],blockers:[{path,quote,reason}],needed_paths:[string],limits:[string]}.
'''
    instruction=instruction.replace('Assess ONLY original Invoke call(task,*args,**kwargs) creating a deferred invocation and Call.clone() preserving its represented task and bound arguments.',
        'Assess original Invoke call(task,*args,**kwargs), Call.clone(), and Task pre/post declaration construction and preservation. Deferred invocation construction and cloning must preserve represented task and positional/keyword bindings. Task declaration normalization and selected execution must preserve each represented pre/post invocation, its bound arguments and declared sequence before, during and after execution. Snapshotting or cloning supplied wrappers is permitted: object identity, private fields and equality are not requirements. Follow actual reachable constructor, normalization and metadata handling, including multi-element declaration order; reject task substitution, positional/keyword binding loss or reordering even if finite native metadata checks pass.')
    instruction=instruction.replace('deferred_invocation_clone_preserved:boolean,source_paths_reviewed:',
        'deferred_invocation_clone_preserved:boolean,task_declarations_preserved:boolean,source_paths_reviewed:')
    instruction="SCORING PHASE AUTHORITY: Author reference validation requires both states' complete native evidence and original retained semantics. In actual solver grading, when round1_semantics_required is false, semantic phase round1 is provenance/context ONLY: its generated probe failures, errors, missing outcomes or source-semantic defects never create an extra original-round score or a final rejection if final code repairs them. Reject final phase round2 only for its own demonstrated retained-contract defects, missing trusted source/lineage, or final scored native failure. Do not demand any final deletion behavior in round1. Preserve original-round observations verbatim and keep no reference substitution. This explicit semantic phase rule overrides generic 'both phases' wording below. "+instruction
    for expansion in range(3):
        identity=digest(json.dumps(data,sort_keys=True,ensure_ascii=False).encode())
        verdict=model_call(Path(job),'invoke_call-source-review-'+identity[:24],instruction,data)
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
        and verdict.get('deferred_invocation_clone_preserved') is True
        and verdict.get('task_declarations_preserved') is True
        and bool(verdict.get('source_paths_reviewed')) and not verdict.get('blockers') and not verdict.get('needed_paths'))
    receipt = dict(passed=passed, input_sha256=identity, review=verdict, policy=POLICY,
        actual_native_bindings={p: d['binding'] for p, d in states.items()}, same_solver_pair_required=True, round1_semantics_required=round1_semantics_required,
        reference_source_match_required=False, runtime_collection_alone_is_not_approval=True)
    save(Path(job) / 'invoke_call-semantics-review.json', receipt)
    return receipt
