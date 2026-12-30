"""Review retained internal optimizer semantics on actual paired Rust source."""
import hashlib
import json
import os
from pathlib import Path

POLICY = 'pest_optimizer_internal_semantics_v1'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def requires_pest_semantics(material):
    return material.get('pest_semantics_review', {}).get('policy') == POLICY


def collect_pest_source(request, result, *, state, group, app=Path('/app')):
    if request.get('pest_semantics_review_policy') != POLICY or group != 'p2p':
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
            if p.suffix not in {'.rs', '.toml'}:
                continue
            if name.endswith('_test.rs') or p.is_symlink():
                omitted.append(dict(path=p.relative_to(app).as_posix(), reason='test or symlink source', not_assumed_irrelevant=True))
                continue
            raw = p.read_bytes()
            text = raw.decode('utf-8')
            files[p.relative_to(app).as_posix()] = dict(content=text, raw_sha256=digest(raw), bytes=len(raw))
    if not files:
        raise ValueError('No actual Pest production source collected')
    value = dict(policy=POLICY, state=state, group=group, files=files, omitted_inventory=omitted)
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    (Path(result) / 'pest-semantics-source.json').write_bytes(raw)
    return dict(policy=POLICY, bundle_sha256=digest(raw), files=len(files))


def native_pest_source(folder, material, state, *, require_passing_p2p=True):
    folder = Path(folder)
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    hashes = {p: digest(t.encode()) for p, t in material['test_files'].items()}
    if (not result.get('ok') or (require_passing_p2p and result.get('native_infrastructure_errors')) or result.get('state') != state
            or result.get('group') != 'p2p' or result.get('test_sha256') != hashes):
        raise ValueError('Pest semantics lacks current complete native P2P binding')
    raw = (folder / 'pest-semantics-source.json').read_bytes()
    recorded = result.get('pest_semantics_collection', {})
    if not isinstance(recorded,dict) or recorded.get('policy') != POLICY or recorded.get('bundle_sha256') != digest(raw):
        raise ValueError('Pest source collection differs from native result')
    bundle = json.loads(raw)
    if bundle.get('policy') != POLICY or bundle.get('state') != state or bundle.get('group') != 'p2p':
        raise ValueError('Pest source collection phase mismatch')
    if not bundle.get('files') or len(bundle['files']) != recorded.get('files'):
        raise ValueError('Pest source inventory missing')
    for name, row in bundle['files'].items():
        if Path(name).is_absolute() or '..' in Path(name).parts or digest(row['content'].encode()) != row['raw_sha256']:
            raise ValueError('Pest source content/path changed')
    lineage = json.loads((folder / 'execution-lineage.json').read_text(encoding='utf-8'))
    identity = digest(json.dumps([lineage['payload_identity'], lineage['image'], lineage['action'], lineage['state'], lineage['group']]).encode())
    if (json.loads((folder / 'identity.json').read_text(encoding='utf-8')) != identity
            or lineage.get('invocation_identity') != identity or lineage.get('action') != 'test'
            or lineage.get('state') != state or lineage.get('group') != 'p2p'):
        raise ValueError('Pest semantics invocation lineage mismatch')
    statuses=result.get('statuses',{})
    required={test['id'] for test in material['groups']['p2p']['tests']}
    # The semantic pair phase, not the native runner's state label, determines
    # scoring: exported final checks also use native state='round1'.
    if require_passing_p2p and (not required or any(statuses.get(node)!='PASSED' for node in required)):
        raise ValueError('Paired source review requires all final native P2P identities passing')
    return dict(files=bundle['files'], omitted_inventory=bundle.get('omitted_inventory', []),
        runtime_outcomes={node:statuses.get(node,'MISSING') for node in sorted(required)},
        diagnostic_native_infrastructure_errors=result.get('native_infrastructure_errors',[]),
        historical_generated_outcomes_are_diagnostic=not require_passing_p2p,
        binding=dict(execution_lineage=lineage, native_identity=identity,
            native_result_sha256=digest((folder / 'result.json').read_bytes()), bundle_sha256=digest(raw),
            stdout_sha256=digest((folder / 'stdout.txt').read_bytes()), reference_replacement_used=False))



def review_pest_sources(job, context, spec, material, round1_folder, round2_folder, *, round2_native_state='round2', round1_semantics_required=True):
    from .requirements_audit import model_call
    from .bulk_review import save
    states = {phase: native_pest_source(folder, material, state, require_passing_p2p=phase=='round2' or round1_semantics_required) for phase, folder, state in
        [('round1', round1_folder, 'round1'), ('round2', round2_folder, round2_native_state)]}
    contents, inventories = {}, {}
    # Keep the full native source bundle. Supply the actual optimizer closure
    # first, with every other collected path/hash explicitly inventoried.
    # Generated Unicode tables do not fit in the inference context and are not
    # silently considered reviewed. A reviewer can demand any collected path.
    selected={path for value in states.values() for path in value['files']
        if path.startswith('meta/src/optimizer/') or path in
        {'meta/src/ast.rs','meta/src/lib.rs','meta/Cargo.toml','Cargo.toml'}}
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
    instruction='''Independently inspect ACTUAL
paired solver production Rust source, bound to the exact native public-optimizer P2P execution. Original
public contracts are authority; hashes bind evidence only, never reference architecture or helper names.
Both phases retain two original obligations: (1) an existing positive character-class expression is a
qualifying terminal and its intervals participate in positive coalescing/absorption and normal profitable
normalization; (2) restoration-on-error wrappers around otherwise qualifying terminals are eligible and
stripped for qualifying positive coalescing, while a wrapped nonqualifying stack-operation remains a
barrier. Trace actual final optimization entry and reachable pass/representation paths implementing each
obligation, including any interaction with prior passes. Accept any equivalent architecture, naming,
representation, helper placement or whole-pipeline transformation; do NOT require private helper invocation,
a chosen internal expression enum, source equality to reference, or a testing API. These are genuinely
retained internal intermediate-state semantics that the public input constructor cannot directly supply;
passing finite native public fixtures alone therefore cannot certify them. Source review supplements and
never replaces any genuine executable original assertion or generated group. Do not mistake ordinary class
production/nested-choice flattening for existing-class absorption, or restored nonqualifying Push branches
for wrapper eligibility/stripping of qualifying terminals. A proof that a representation is eliminated by
an equivalent architecture is acceptable only with actual qualified code paths preserving its semantics.
Inspect actual code before claiming operations happen. The full native collector inventory is supplied,
with optimizer/AST/manifest closure contents initially included. collected_but_not_initially_supplied_paths
are actual collected files whose bodies are not yet shown; request any exact relevant needed_paths rather
than assuming those bodies are irrelevant. Do not demand unrelated generated Unicode table bodies for
these concrete optimizer behaviors. The omitted inventory separately lists uncollected paths,
NOT proof of irrelevance; follow delegation and return exact needed_paths if relevant implementation is
unavailable. Every noncompliance needs concrete qualified source quote and reason. Never substitute
reference source, ancestry SHA, fixtures or operator claims for actual solver code. No edits here.
Return {passed:boolean,evidence_sufficient:boolean,existing_class_absorption:boolean,
wrapped_qualifying_terminal_semantics:boolean,source_paths_reviewed:[string],
blockers:[{path,quote,reason}],needed_paths:[string],limits:[string]}.
'''
    instruction="SCORING PHASE AUTHORITY: Author reference validation requires both states' complete native evidence and original retained semantics. In actual solver grading, when round1_semantics_required is false, semantic phase round1 is provenance/context ONLY: its generated probe failures, errors, missing outcomes or source-semantic defects never create an extra original-round score or a final rejection if final code repairs them. Reject final phase round2 only for its own demonstrated retained-contract defects, missing trusted source/lineage, or final scored native failure. Do not demand any final deletion behavior in round1. Preserve original-round observations verbatim and keep no reference substitution. This explicit semantic phase rule overrides generic 'both phases' wording below. "+instruction
    for expansion in range(3):
        identity=digest(json.dumps(data,sort_keys=True,ensure_ascii=False).encode())
        verdict=model_call(Path(job),'pest-source-review-'+identity[:24],instruction,data)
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
        and verdict.get('existing_class_absorption') is True and verdict.get('wrapped_qualifying_terminal_semantics') is True
        and bool(verdict.get('source_paths_reviewed')) and not verdict.get('blockers') and not verdict.get('needed_paths'))
    receipt = dict(passed=passed, input_sha256=identity, review=verdict, policy=POLICY,
        actual_native_bindings={p: d['binding'] for p, d in states.items()}, same_solver_pair_required=True, round1_semantics_required=round1_semantics_required,
        reference_source_match_required=False, runtime_collection_alone_is_not_approval=True)
    save(Path(job) / 'pest-semantics-review.json', receipt)
    return receipt
