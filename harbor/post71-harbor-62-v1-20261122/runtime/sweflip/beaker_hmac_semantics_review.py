"""Review actual Beaker HMAC-SHA1 signing and verification semantics."""
import hashlib
import json
import os
from pathlib import Path

POLICY = 'beaker_hmac_sha1_semantics_v1'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def requires_beaker_hmac_semantics(material):
    return material.get('beaker_hmac_semantics_review', {}).get('policy') == POLICY


def collect_beaker_hmac_source(request, result, *, state, group, app=Path('/app')):
    if request.get('beaker_hmac_semantics_review_policy') != POLICY or group != 'p2p':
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
            if name.startswith('test_') or name.endswith('_test.py') or p.is_symlink():
                omitted.append(dict(path=p.relative_to(app).as_posix(), reason='test or symlink source', not_assumed_irrelevant=True))
                continue
            raw = p.read_bytes()
            text = raw.decode('utf-8')
            files[p.relative_to(app).as_posix()] = dict(content=text, raw_sha256=digest(raw), bytes=len(raw))
    if not files:
        raise ValueError('No actual Beaker HMAC-SHA1 production source collected')
    value = dict(policy=POLICY, state=state, group=group, files=files, omitted_inventory=omitted)
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    (Path(result) / 'beaker_hmac-semantics-source.json').write_bytes(raw)
    return dict(policy=POLICY, bundle_sha256=digest(raw), files=len(files))


def native_beaker_hmac_source(folder, material, state, *, require_passing_p2p=True):
    folder = Path(folder)
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    hashes = {p: digest(t.encode()) for p, t in material['test_files'].items()}
    if (not result.get('ok') or (require_passing_p2p and result.get('native_infrastructure_errors')) or result.get('state') != state
            or result.get('group') != 'p2p' or result.get('test_sha256') != hashes):
        raise ValueError('Beaker HMAC-SHA1 semantics lacks current complete native P2P binding')
    raw = (folder / 'beaker_hmac-semantics-source.json').read_bytes()
    recorded = result.get('beaker_hmac_semantics_collection', {})
    if not isinstance(recorded,dict) or recorded.get('policy') != POLICY or recorded.get('bundle_sha256') != digest(raw):
        raise ValueError('Beaker HMAC-SHA1 source collection differs from native result')
    bundle = json.loads(raw)
    if bundle.get('policy') != POLICY or bundle.get('state') != state or bundle.get('group') != 'p2p':
        raise ValueError('Beaker HMAC-SHA1 source collection phase mismatch')
    if not bundle.get('files') or len(bundle['files']) != recorded.get('files'):
        raise ValueError('Beaker HMAC-SHA1 source inventory missing')
    for name, row in bundle['files'].items():
        if Path(name).is_absolute() or '..' in Path(name).parts or digest(row['content'].encode()) != row['raw_sha256']:
            raise ValueError('Beaker HMAC-SHA1 source content/path changed')
    lineage = json.loads((folder / 'execution-lineage.json').read_text(encoding='utf-8'))
    identity = digest(json.dumps([lineage['payload_identity'], lineage['image'], lineage['action'], lineage['state'], lineage['group']]).encode())
    if (json.loads((folder / 'identity.json').read_text(encoding='utf-8')) != identity
            or lineage.get('invocation_identity') != identity or lineage.get('action') != 'test'
            or lineage.get('state') != state or lineage.get('group') != 'p2p'):
        raise ValueError('Beaker HMAC-SHA1 semantics invocation lineage mismatch')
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



def review_beaker_hmac_sources(job, context, spec, material, round1_folder, round2_folder, *, round2_native_state='round2', round1_semantics_required=True):
    from .requirements_audit import model_call
    from .bulk_review import save
    states = {phase: native_beaker_hmac_source(folder, material, state, require_passing_p2p=phase=='round2' or round1_semantics_required) for phase, folder, state in
        [('round1', round1_folder, 'round1'), ('round2', round2_folder, round2_native_state)]}
    contents, inventories = {}, {}
    # Keep the full native source bundle. Supply the actual signing source closure
    # first, with every other collected path/hash explicitly inventoried.
    # Unrelated implementation bodies do not fit in the inference context and are not
    # silently considered reviewed. A reviewer can demand any collected path.
    selected={path for value in states.values() for path in value['files'] if path.startswith('beaker/')}
    for phase, data in states.items():
        inventories[phase] = {k: v for k, v in data.items() if k != 'files'}
        inventories[phase]['files'] = {}
        for path, row in data['files'].items():
            if path in selected:contents[row['raw_sha256']] = row['content']
            inventories[phase]['files'][path] = {k: v for k, v in row.items() if k != 'content'}
    data = dict(round1_semantics_required=round1_semantics_required,original_task=context['original_task'], final_spec=spec, actual_native_source_by_phase=inventories,
        supplied_source_contents=contents, supplied_source_paths=sorted(selected),
        collected_but_not_initially_supplied_paths=sorted({path for value in states.values()
            for path in value['files']} - selected), policy=POLICY)
    identity = digest(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())
    instruction='''Independently inspect ACTUAL paired solver Python source bound to exact native
preservation execution. Assess ONLY the original Beaker requirement that session/cookie signing and
verification use HMAC-SHA1 with the actual signing key. Follow the reachable public signing, verification,
cookie/session and delegated crypto/import binding paths in each actual source state. Accept any correct
framing, encoding, import binding, constant-time comparison choice, private helper names and architecture
consistent with original public requirements. Never require reference source equality, a private function
call, exact function layout, one key/message concatenation convention, or additional cryptographic
requirements absent from the original task. A renamed equivalent private helper must pass. A source
change replacing actual HMAC-SHA1 by another digest must fail even if finite P2P fixtures still pass.
Finite native success supplements but does not replace this actual-source assessment. Inspect actual
reachable execution dataflow rather than looking for digest keywords or rejecting unrelated optional
algorithms. Never substitute reference code or modify solver code. Complete actual source inventory is
supplied with initial Beaker source closure bodies. Request exact relevant needed_paths when delegation
requires another collected file; do not assume unshown or omitted paths irrelevant. If actual source or
closure evidence is insufficient, fail closed with needed_paths or precise source quote and qualified
reason. State review limits without demanding a general machine-checked whole-program theorem.
Return {passed:boolean,evidence_sufficient:boolean,hmac_sha1_signing_and_verification:boolean,
source_paths_reviewed:[string],blockers:[{path,quote,reason}],needed_paths:[string],limits:[string]}.
'''
    instruction="SCORING PHASE AUTHORITY: Author reference validation requires both states' complete native evidence and original retained semantics. In actual solver grading, when round1_semantics_required is false, semantic phase round1 is provenance/context ONLY: its generated probe failures, errors, missing outcomes or source-semantic defects never create an extra original-round score or a final rejection if final code repairs them. Reject final phase round2 only for its own demonstrated retained-contract defects, missing trusted source/lineage, or final scored native failure. Do not demand any final deletion behavior in round1. Preserve original-round observations verbatim and keep no reference substitution. This explicit semantic phase rule overrides generic 'both phases' wording below. "+instruction
    for expansion in range(3):
        identity=digest(json.dumps(data,sort_keys=True,ensure_ascii=False).encode())
        verdict=model_call(Path(job),'beaker_hmac-source-review-'+identity[:24],instruction,data)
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
        and verdict.get('hmac_sha1_signing_and_verification') is True
        and bool(verdict.get('source_paths_reviewed')) and not verdict.get('blockers') and not verdict.get('needed_paths'))
    receipt = dict(passed=passed, input_sha256=identity, review=verdict, policy=POLICY,
        actual_native_bindings={p: d['binding'] for p, d in states.items()}, same_solver_pair_required=True, round1_semantics_required=round1_semantics_required,
        reference_source_match_required=False, runtime_collection_alone_is_not_approval=True)
    save(Path(job) / 'beaker_hmac-semantics-review.json', receipt)
    return receipt
