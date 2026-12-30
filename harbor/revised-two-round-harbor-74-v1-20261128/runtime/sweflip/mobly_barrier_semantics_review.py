"""Review actual Mobly grouped barrier identity semantics."""
import hashlib
import json
import os
import base64
import io
import tokenize
from pathlib import Path

POLICY = 'mobly_barrier_identity_isolation_v1'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def requires_mobly_barrier_semantics(material):
    return material.get('mobly_barrier_semantics_review', {}).get('policy') == POLICY


def collect_mobly_barrier_source(request, result, *, state, group, app=Path('/app')):
    if request.get('mobly_barrier_semantics_review_policy') != POLICY or group != 'p2p':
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
            if p.suffix != '.py':
                continue
            if p.is_symlink():
                omitted.append(dict(path=p.relative_to(app).as_posix(), reason='symlink source', not_assumed_irrelevant=True))
                continue
            raw = p.read_bytes()
            encoding=tokenize.detect_encoding(io.BytesIO(raw).readline)[0]
            text=raw.decode(encoding)
            files[p.relative_to(app).as_posix()] = dict(content=text,encoding=encoding,raw_bytes_base64=base64.b64encode(raw).decode(), raw_sha256=digest(raw), bytes=len(raw))
    if not files:
        raise ValueError('No actual Mobly barrier identity production source collected')
    value = dict(policy=POLICY, state=state, group=group, files=files, omitted_inventory=omitted)
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    (Path(result) / 'mobly_barrier-semantics-source.json').write_bytes(raw)
    return dict(policy=POLICY, bundle_sha256=digest(raw), files=len(files))


def native_mobly_barrier_source(folder, material, state, *, require_passing_p2p=True):
    folder = Path(folder)
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    hashes = {p: digest(t.encode()) for p, t in material['test_files'].items()}
    if (not result.get('ok') or (require_passing_p2p and result.get('native_infrastructure_errors')) or result.get('state') != state
            or result.get('group') != 'p2p' or result.get('test_sha256') != hashes):
        raise ValueError('Mobly barrier identity semantics lacks current complete native P2P binding')
    raw = (folder / 'mobly_barrier-semantics-source.json').read_bytes()
    recorded = result.get('mobly_barrier_semantics_collection', {})
    if not isinstance(recorded,dict) or recorded.get('policy') != POLICY or recorded.get('bundle_sha256') != digest(raw):
        raise ValueError('Mobly barrier identity source collection differs from native result')
    bundle = json.loads(raw)
    if bundle.get('policy') != POLICY or bundle.get('state') != state or bundle.get('group') != 'p2p':
        raise ValueError('Mobly barrier identity source collection phase mismatch')
    if not bundle.get('files') or len(bundle['files']) != recorded.get('files'):
        raise ValueError('Mobly barrier identity source inventory missing')
    for name, row in bundle['files'].items():
        if (Path(name).is_absolute() or '..' in Path(name).parts or digest(base64.b64decode(row['raw_bytes_base64'],validate=True)) != row['raw_sha256']
                or base64.b64decode(row['raw_bytes_base64']).decode(row['encoding']) != row['content']):
            raise ValueError('Mobly barrier identity source content/path changed')
    lineage = json.loads((folder / 'execution-lineage.json').read_text(encoding='utf-8'))
    identity = digest(json.dumps([lineage['payload_identity'], lineage['image'], lineage['action'], lineage['state'], lineage['group']]).encode())
    if (json.loads((folder / 'identity.json').read_text(encoding='utf-8')) != identity
            or lineage.get('invocation_identity') != identity or lineage.get('action') != 'test'
            or lineage.get('state') != state or lineage.get('group') != 'p2p'):
        raise ValueError('Mobly barrier identity semantics invocation lineage mismatch')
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



def review_mobly_barrier_sources(job, context, spec, material, round1_folder, round2_folder, *, round2_native_state='round2', round1_semantics_required=True):
    from .requirements_audit import model_call
    from .bulk_review import save
    states = {phase: native_mobly_barrier_source(folder, material, state, require_passing_p2p=phase=='round2' or round1_semantics_required) for phase, folder, state in
        [('round1', round1_folder, 'round1'), ('round2', round2_folder, round2_native_state)]}
    contents, inventories = {}, {}
    # Keep the full native source bundle. Supply the actual Mobly barrier source closure
    # first, with every other collected path/hash explicitly inventoried.
    # Unrelated implementation bodies do not fit in the inference context and are not
    # silently considered reviewed. A reviewer can demand any collected path.
    selected={path for value in states.values() for path in value['files'] if path.startswith('mobly/')}
    for phase, data in states.items():
        inventories[phase] = {k: v for k, v in data.items() if k != 'files'}
        inventories[phase]['files'] = {}
        for path, row in data['files'].items():
            if path in selected:contents[row['raw_sha256']] = row['content']
            inventories[phase]['files'][path] = {k: v for k, v in row.items() if k not in {'content','raw_bytes_base64'}}
    data = dict(round1_semantics_required=round1_semantics_required,original_task=context['original_task'], final_spec=spec, actual_native_source_by_phase=inventories,
        supplied_source_contents=contents, supplied_source_paths=sorted(selected),
        collected_but_not_initially_supplied_paths=sorted({path for value in states.values()
            for path in value['files']} - selected), policy=POLICY,
        assessment_scope_version='original-barrier-identity-and-noncoupling-v1')
    identity = digest(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())
    instruction='Independently inspect ACTUAL paired solver production source bound to exact native preservation executions. Assess ONLY the original synchronization identity obligation: barriers for synchronized_step(name, timeout=None) and synchronized_context(name, timeout=None) are independently identified by (test instance, group, current hook/test method name, synchronization name). Follow actual reachable barrier construction, lookup, reuse and cleanup dataflow in BOTH phases. Accept any equivalent key tuple, nested dictionaries, objects, closures, helper names, representation, storage order or implicit instance isolation through per-instance self-owned storage. There is no required literal tuple layout, field name, exact class, private attribute, or source similarity. A method-by-method scheduler is explicitly permitted: never require different test methods to overlap, invent cross-method runtime scheduling, or reinstall the retired synchronized_context exit barrier. synchronized_context synchronizes on entry only. Finite runtime fixtures may not overlap distinct methods; this review checks the actual identity dimensions and independence in reachable storage/dataflow. Reject omission of current hook/test name, group or synchronization name from the effective identity, or unsafe global/shared storage omitting instance distinction. Reusing the same named barrier after completion must have a fresh generation; the lookup/cleanup must not couple independent identities. A dimension can be implicit in distinct scoped storage or a provably non-overlapping ownership lifetime; accept such equivalent correct isolation, including method-by-method scheduling with correctly scoped storage. Do not require unconditional inclusion of dimensions whose scope already guarantees separation; identify actual coupling risk before rejecting. Respect the original timeout/cleanup contract without adding new timing or scheduling promises. Never replace solver source with reference code. Complete actual source inventory is supplied with initial mobly closure bodies; request exact needed_paths for other collected delegated source. Omitted dependencies are not presumed irrelevant or reviewed. Fail closed if evidence is insufficient, with concrete needed_paths and qualified source quotes. This is a bounded source assessment, not a whole-program theorem or an excuse to waive original synchronization requirements. Return {passed:boolean,evidence_sufficient:boolean,barrier_identity_dimensions_preserved:boolean,independent_barriers_not_coupled:boolean,source_paths_reviewed:[string],blockers:[{path,quote,reason}],needed_paths:[string],limits:[string]}.\n'
    instruction="SCORING PHASE AUTHORITY: Author reference validation requires both states' complete native evidence and original retained semantics. In actual solver grading, when round1_semantics_required is false, semantic phase round1 is provenance/context ONLY: its generated probe failures, errors, missing outcomes or source-semantic defects never create an extra original-round score or a final rejection if final code repairs them. Reject final phase round2 only for its own demonstrated retained-contract defects, missing trusted source/lineage, or final scored native failure. Do not demand any final deletion behavior in round1. Preserve original-round observations verbatim and keep no reference substitution. This explicit semantic phase rule overrides generic 'both phases' wording below. "+instruction
    for expansion in range(3):
        identity=digest(json.dumps(data,sort_keys=True,ensure_ascii=False).encode())
        verdict=model_call(Path(job),'mobly_barrier-source-review-'+identity[:24],instruction,data)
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
        and verdict.get('barrier_identity_dimensions_preserved') is True
        and verdict.get('independent_barriers_not_coupled') is True
        and bool(verdict.get('source_paths_reviewed')) and not verdict.get('blockers') and not verdict.get('needed_paths'))
    receipt = dict(passed=passed, input_sha256=identity, review=verdict, policy=POLICY,
        actual_native_bindings={p: d['binding'] for p, d in states.items()}, same_solver_pair_required=True, round1_semantics_required=round1_semantics_required,
        reference_source_match_required=False, runtime_collection_alone_is_not_approval=True)
    save(Path(job) / 'mobly_barrier-semantics-review.json', receipt)
    return receipt
