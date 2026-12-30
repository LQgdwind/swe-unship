"""Review flexible module diagnostics and path de-duplication on actual code."""
import hashlib
import json
import os
from pathlib import Path

POLICY = 'abs_module_trace_and_search_semantics_v1'
MARKER = 'SWEFLIP_MODULE_OBSERVATIONS:'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def requires_module_semantics(material):
    return material.get('module_semantics_review', {}).get('policy') == POLICY


def collect_module_source(request, result, *, state, group, app=Path('/app')):
    if request.get('module_semantics_review_policy') != POLICY or group not in {'p2p','upstream'}:
        return None
    app = Path(app).resolve()
    files, omitted = {}, []
    excluded = {'.git', 'vendor', 'node_modules', '.venv', 'venv'}
    for directory, dirs, names in os.walk(app):
        for name in dirs:
            p = Path(directory) / name
            if name in excluded or p.is_symlink():
                omitted.append(dict(path=p.relative_to(app).as_posix(), reason='excluded dependency/test/build or symlink subtree',
                    uninspected_subtree=True, not_assumed_irrelevant=True))
        dirs[:] = [n for n in dirs if n not in excluded and not (Path(directory) / n).is_symlink()]
        for name in names:
            p = Path(directory) / name
            if p.suffix != '.go':
                continue
            if name.endswith('_test.go') or p.is_symlink():
                omitted.append(dict(path=p.relative_to(app).as_posix(), reason='test or symlink source', not_assumed_irrelevant=True))
                continue
            raw = p.read_bytes()
            text = raw.decode('utf-8')
            files[p.relative_to(app).as_posix()] = dict(content=text, raw_sha256=digest(raw), bytes=len(raw))
    if not files:
        raise ValueError('No actual module production source collected')
    value = dict(policy=POLICY, state=state, group=group, files=files, omitted_inventory=omitted)
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    (Path(result) / 'module-semantics-source.json').write_bytes(raw)
    return dict(policy=POLICY, bundle_sha256=digest(raw), files=len(files))


def native_module_source(folder, material, state, *, require_passing_p2p=True):
    folder = Path(folder)
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    hashes = {p: digest(t.encode()) for p, t in material['test_files'].items()}
    if (not result.get('ok') or (require_passing_p2p and result.get('native_infrastructure_errors')) or result.get('state') != state
            or result.get('group') != 'p2p' or result.get('test_sha256') != hashes):
        raise ValueError('Module semantics lacks current complete native P2P binding')
    raw = (folder / 'module-semantics-source.json').read_bytes()
    recorded = result.get('module_semantics_collection', {})
    if not isinstance(recorded,dict) or recorded.get('policy') != POLICY or recorded.get('bundle_sha256') != digest(raw):
        raise ValueError('Module source collection differs from native result')
    bundle = json.loads(raw)
    if bundle.get('policy') != POLICY or bundle.get('state') != state or bundle.get('group') != 'p2p':
        raise ValueError('Module source collection phase mismatch')
    if not bundle.get('files') or len(bundle['files']) != recorded.get('files'):
        raise ValueError('Module source inventory missing')
    for name, row in bundle['files'].items():
        if Path(name).is_absolute() or '..' in Path(name).parts or digest(row['content'].encode()) != row['raw_sha256']:
            raise ValueError('Module source content/path changed')
    lineage = json.loads((folder / 'execution-lineage.json').read_text(encoding='utf-8'))
    identity = digest(json.dumps([lineage['payload_identity'], lineage['image'], lineage['action'], lineage['state'], lineage['group']]).encode())
    if (json.loads((folder / 'identity.json').read_text(encoding='utf-8')) != identity
            or lineage.get('invocation_identity') != identity or lineage.get('action') != 'test'
            or lineage.get('state') != state or lineage.get('group') != 'p2p'):
        raise ValueError('Module semantics invocation lineage mismatch')
    statuses=result.get('statuses',{})
    required={test['id'] for test in material['groups']['p2p']['tests']}
    # The semantic pair phase, not the native runner's state label, determines
    # scoring: exported final checks also use native state='round1'.
    if require_passing_p2p and (not required or any(statuses.get(node)!='PASSED' for node in required)):
        raise ValueError('Paired source review requires all final native P2P identities passing')
    stdout = (folder / 'stdout.txt').read_text(encoding='utf-8', errors='replace')
    observations = []
    for line in stdout.splitlines():
        if line.startswith(MARKER):
            observations.append(json.loads(line[len(MARKER):]))
    if require_passing_p2p and not observations:
        raise ValueError('No actual runtime module trace observation collected')
    return dict(files=bundle['files'], omitted_inventory=bundle.get('omitted_inventory', []),
        historical_generated_outcomes_are_diagnostic=not require_passing_p2p,
        runtime_observations=observations, runtime_outcomes={node:statuses.get(node,'MISSING') for node in sorted(required)}, diagnostic_native_infrastructure_errors=result.get('native_infrastructure_errors',[]), binding=dict(execution_lineage=lineage, native_identity=identity,
            native_result_sha256=digest((folder / 'result.json').read_bytes()), bundle_sha256=digest(raw),
            stdout_sha256=digest((folder / 'stdout.txt').read_bytes()), reference_replacement_used=False))


def review_module_sources(job, context, spec, material, round1_folder, round2_folder, *, round2_native_state='round2', round1_semantics_required=True):
    from .requirements_audit import model_call
    from .bulk_review import save
    states = {phase: native_module_source(folder, material, state, require_passing_p2p=phase=='round2' or round1_semantics_required) for phase, folder, state in
        [('round1', round1_folder, 'round1'), ('round2', round2_folder, round2_native_state)]}
    contents, inventories = {}, {}
    for phase, data in states.items():
        inventories[phase] = {k: v for k, v in data.items() if k != 'files'}
        inventories[phase]['files'] = {}
        for path, row in data['files'].items():
            contents[row['raw_sha256']] = row['content']
            inventories[phase]['files'][path] = {k: v for k, v in row.items() if k != 'content'}
    data = dict(round1_semantics_required=round1_semantics_required,original_task=context['original_task'], final_spec=spec, actual_native_source_by_phase=inventories,
        complete_source_contents=contents, policy=POLICY)
    identity = digest(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())
    verdict = model_call(Path(job), 'module-source-review-' + identity[:24], "SCORING PHASE AUTHORITY: Author reference validation requires both states' complete native evidence and original retained semantics. In actual solver grading, when round1_semantics_required is false, semantic phase round1 is provenance/context ONLY: its generated probe failures, errors, missing outcomes or source-semantic defects never create an extra original-round score or a final rejection if final code repairs them. Reject final phase round2 only for its own demonstrated retained-contract defects, missing trusted source/lineage, or final scored native failure. Do not demand any final deletion behavior in round1. Preserve original-round observations verbatim and keep no reference substitution. This explicit semantic phase rule overrides generic 'both phases' wording below. " + '''Independently inspect ACTUAL
paired solver production source and actual public-runner trace observations. Original public contracts are
authority; hashes bind evidence only, never reference architecture or helper names. Both phases retain
module diagnostics and path semantics. Verify each concrete production path for (1) tracing actual module
resolution, actual loading, and actual cache hits when debug is enabled, to runtime environment stderr,
with runtime-environment precedence and OS fallback / public CLI flag support; (2) canonical equivalent
ABS_MODULE_PATH DIRECTORY normalization and first-seen deduplication, preserving lookup order after base.
Module-cache reuse alone does NOT prove directory deduplication. Nonempty/different/timestamped resolve-only
messages do NOT prove load/cache-hit event reporting. Follow qualified actual calls and uses, accepting any
equivalent implementation, trace vocabulary, labels, layout, event packing, helper placement or architecture.
Runtime cold/reuse captures must be interpreted with actual traced code paths; don't require chosen words,
record counts, exact emission times, or private observability APIs. A public callable utility can demonstrate
normalization only if actual resolution uses it. Inspect actual code before claiming the operations happen.
Never substitute reference code, ancestry SHA or tests for actual solver production. The omitted inventory
lists uninspected paths, NOT proof of irrelevance; follow delegation and return exact needed_paths if relevant
implementation is unavailable. Every noncompliance must have a concrete qualified source quote and reason.
Passing native tests alone does not certify these semantics. No edits here.
Return {passed:boolean,evidence_sufficient:boolean,trace_semantics_complete:boolean,
canonical_directory_deduplication:boolean,source_paths_reviewed:[string],
blockers:[{path,quote,reason}],needed_paths:[string],limits:[string]}.
''', data)
    passed = (verdict.get('passed') is True and verdict.get('evidence_sufficient') is True
        and verdict.get('trace_semantics_complete') is True and verdict.get('canonical_directory_deduplication') is True
        and bool(verdict.get('source_paths_reviewed')) and not verdict.get('blockers') and not verdict.get('needed_paths'))
    receipt = dict(passed=passed, input_sha256=identity, review=verdict, policy=POLICY,
        actual_native_bindings={p: d['binding'] for p, d in states.items()}, same_solver_pair_required=True, round1_semantics_required=round1_semantics_required,
        reference_source_match_required=False, runtime_collection_alone_is_not_approval=True)
    save(Path(job) / 'module-semantics-review.json', receipt)
    return receipt


def review_original_module_traces(job, folder, material, state, approval):
    """Enforce corrected original trace meaning in the original score itself."""
    from .requirements_audit import model_call
    from .bulk_review import save
    folder=Path(folder);raw=(folder/'result.json').read_bytes();native=json.loads(raw)
    nodes=['TestChallengeRequireDebugTraceOutput','TestChallengeRequireOSEnvFallback',
        'TestChallengeBeginReplScriptModeWithOSEnvFallback',
        'TestChallengeBeginReplScriptModeWithModuleDebugFlag',
        'TestChallengeBeginReplScriptModeWithDoubleDashScriptPath']
    statuses=native.get('statuses',{});selected={n:next((k for k in statuses if k.endswith('.'+n) or k==n),None) for n in nodes}
    # Fixture names are bound to complete independently approved original bodies.
    canonical=approval.get('canonical_test_files',{})
    if any(not any('func '+n+'(' in text for text in canonical.values()) for n in nodes):
        raise ValueError('Original ABS trace canonical fixture closure missing')
    if (not native.get('ok') or native.get('group')!='upstream' or native.get('state')!=state
        or native.get('native_infrastructure_errors') or any(k is None or statuses.get(k)!='PASSED' for k in selected.values())):
        raise ValueError('Original ABS trace fixtures lack complete passing native binding')
    att=native.get('executed_assertion_attestation',{});phase=str(att.get('phase'));policy=approval.get('policy_sha256')
    if att.get('verified_after_native_execution')is not True or att.get('policy_sha256')!=policy:
        raise ValueError('Original ABS trace policy attestation missing')
    for path in ['app/evaluator/builtin_functions_test.go','app/repl/repl_test.go']:
        if att.get('effective_source_sha256',{}).get(path)!=approval.get('effective_source_sha256',{}).get(phase,{}).get(path):
            raise ValueError('Original ABS trace effective source changed')
    lineage=json.loads((folder/'execution-lineage.json').read_bytes())
    identity=digest(json.dumps([lineage[k] for k in ['payload_identity','image','action','state','group']]).encode())
    if lineage.get('invocation_identity')!=identity or json.loads((folder/'identity.json').read_bytes())!=identity or lineage.get('group')!='upstream' or lineage.get('state')!=state:
        raise ValueError('Original ABS trace invocation lineage changed')
    source_raw=(folder/'module-semantics-source.json').read_bytes();collection=native.get('module_semantics_collection',{})
    if collection.get('policy')!=POLICY or collection.get('bundle_sha256')!=digest(source_raw):
        raise ValueError('Original ABS trace source collection differs')
    bundle=json.loads(source_raw)
    if bundle.get('state')!=state or bundle.get('group')!='upstream' or not bundle.get('files'):
        raise ValueError('Original ABS trace actual source missing')
    for path,row in bundle['files'].items():
        if Path(path).is_absolute() or '..' in Path(path).parts or digest(row['content'].encode())!=row['raw_sha256']:
            raise ValueError('Original ABS trace source changed')
    observations={n:[] for n in nodes}
    for line in (folder/'stdout.txt').read_text(encoding='utf8',errors='replace').splitlines():
        try:row=json.loads(line)
        except ValueError:continue
        if row.get('Test') in observations:observations[row['Test']].append(row)
    if any(not any('completed ' in row.get('Output','') and 'diagnostics:' in row.get('Output','') for row in rows) for rows in observations.values()):
        raise ValueError('Original ABS actual completed trace captures missing')
    evidence=dict(policy=POLICY,state=state,scope='Only retained original trace diagnostic semantics. No generated test is an original-round duty.',
        original_test_observations=observations,actual_production_source=bundle,execution_lineage=lineage,
        raw_result_sha256=digest(raw),source_bundle_sha256=digest(source_raw),executed_assertion_attestation=att)
    key=digest(json.dumps(evidence,sort_keys=True,ensure_ascii=False).encode())
    verdict=model_call(Path(job),'original-abs-trace-meaning-'+key[:24],"""Assess ONLY the existing original ABS module trace obligation using actual native original-fixture diagnostics and complete actual production source. Each original fixture cold-loads and reuses a module within one invocation; exact value/statistic assertions already passed. For each of five captured fixtures, verify actual resolution/loading/cache-hit reporting to runtime-environment stderr and appropriate runtime debug, OS fallback, CLI flag/double-dash routing. Cache statistics and nonempty resolve-only noise alone do not establish loading/cache-hit reporting. Trace labels, language, packing, count, timing and helper layout are unrestricted. Follow actual production paths and logs; reject concrete absent events or wrong stream/config precedence, never insist on English words or guessed formatting. No directory-deduplication or generated P2P duty is added to original round scoring. Return {passed:boolean,evidence_sufficient:boolean,fixtures:[{test:string,resolution_reported:boolean,loading_reported:boolean,cache_hit_reported:boolean,runtime_stderr_and_configuration_preserved:boolean,reason:string}],blockers:[string]}.""",evidence)
    rows=verdict.get('fixtures',[])
    passed=verdict.get('passed')is True and verdict.get('evidence_sufficient')is True and not verdict.get('blockers') and len(rows)==len(nodes) and {r.get('test')for r in rows}==set(nodes) and all(all(r.get(k)is True for k in ['resolution_reported','loading_reported','cache_hit_reported','runtime_stderr_and_configuration_preserved']) for r in rows)
    receipt=dict(passed=passed,review=verdict,input_sha256=key,actual_binding=dict(execution_lineage=lineage,raw_result_sha256=digest(raw),source_bundle_sha256=digest(source_raw),assertion_policy_sha256=policy),original_score_only=True,generated_round1_obligation_added=False)
    save(folder/'original-module-trace-meaning-review.json',receipt)
    result=dict(native);result['original_module_trace_meaning_review']=receipt;result['native_statuses_before_original_semantic_adjudication']=statuses;result['statuses']=dict(statuses)
    if not passed:
        for node in selected.values():result['statuses'][node]='FAILED'
    save(folder/'original-module-adjudicated-result.json',result)
    return result
