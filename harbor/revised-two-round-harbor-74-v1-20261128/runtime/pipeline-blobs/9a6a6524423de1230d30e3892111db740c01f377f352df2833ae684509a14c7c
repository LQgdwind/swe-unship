"""Review flexible module diagnostics and path de-duplication on actual code."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tarfile

POLICY = 'abs_module_trace_and_search_semantics_v1'
MARKER = 'SWEFLIP_MODULE_OBSERVATIONS:'
SOURCE_ARCHIVE = 'module-semantics-actual-source.tar.gz'
SOURCE_BUDGET = 32 * 1024 * 1024
SOURCE_FILE_BUDGET = 4 * 1024 * 1024
ORIGINAL_TRACE_NODES = ['TestChallengeRequireDebugTraceOutput','TestChallengeRequireOSEnvFallback',
    'TestChallengeBeginReplScriptModeWithOSEnvFallback',
    'TestChallengeBeginReplScriptModeWithModuleDebugFlag',
    'TestChallengeBeginReplScriptModeWithDoubleDashScriptPath']


def digest(data):
    return hashlib.sha256(data).hexdigest()


def requires_module_semantics(material):
    return material.get('module_semantics_review', {}).get('policy') == POLICY


def original_module_trace_outcomes(native):
    statuses=native.get('statuses') or {}
    return {name:next((value for node,value in statuses.items()
        if node==name or node.endswith('.'+name)),None) for name in ORIGINAL_TRACE_NODES}


def original_module_trace_score(material, native, *, image):
    """Original trace meaning is independent of final generated-pair duties."""
    required=(requires_module_semantics(material)
        and material['module_semantics_review'].get('original_scored_capture') is True)
    receipt=native.get('original_module_trace_meaning_review') if required else None
    issues=[]
    outcomes=original_module_trace_outcomes(native)
    if required and any(value is not None and value!='PASSED' for value in outcomes.values()):
        # No semantic review is needed to establish an existing native failure.
        # In particular the unchanged base snapshot is expected to fail F2P.
        return dict(required=True,passed=False,issues=[],receipt=receipt,
            native_trace_outcomes=outcomes,scope='Original native trace fixture already failed')
    if required:
        if not isinstance(receipt,dict):
            issues.append('Original module trace semantic decision is missing')
        else:
            from .e2e_worker import assertion_policy_hash
            binding=receipt.get('actual_binding')
            binding=binding if isinstance(binding,dict) else {}
            lineage=binding.get('execution_lineage')
            lineage=lineage if isinstance(lineage,dict) else {}
            if (receipt.get('original_score_only') is not True
                    or receipt.get('generated_round1_obligation_added') is not False
                    or not isinstance(receipt.get('passed'),bool)
                    or lineage.get('image')!=image or lineage.get('action')!='test'
                    or lineage.get('group')!='upstream'
                    or binding.get('assertion_policy_sha256')!=assertion_policy_hash(material.get('assertion_repairs',[]))
                    or not binding.get('raw_result_sha256') or not binding.get('source_bundle_sha256')
                    or not binding.get('source_archive_sha256')):
                issues.append('Original module trace decision differs from the actual evaluated solver or policy')
            collection=native.get('module_semantics_collection')
            if isinstance(collection,dict) and (collection.get('bundle_sha256')!=binding.get('source_bundle_sha256')
                    or collection.get('source_archive_sha256')!=binding.get('source_archive_sha256')):
                issues.append('Original module trace receipt differs from this native source collection')
    return dict(required=required,passed=not required or (not issues and receipt.get('passed') is True),
        issues=issues,receipt=receipt,scope='Retained original trace semantics only; no generated round1 duty')


def _file_digest(path):
    value=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            value.update(block)
    return value.hexdigest()


def collect_module_source(request, result, *, state, group, app=Path('/app')):
    if request.get('module_semantics_review_policy') != POLICY or group not in {'p2p','upstream'}:
        return None
    app = Path(app).resolve()
    files, omitted, captured_bytes = {}, [], 0
    archive=Path(result)/SOURCE_ARCHIVE
    # Only this explicitly activated policy captures closure evidence. The
    # bounded artifact comes from the running native container, never gold or
    # a reconstructed image. Budgets are explicit missing-evidence causes.
    with tarfile.open(archive,'w:gz') as captured:
        for directory, dirs, names in os.walk(app):
            for name in dirs:
                p=Path(directory)/name
                if name=='.git' or p.is_symlink():
                    omitted.append(dict(path=p.relative_to(app).as_posix(),reason='Git metadata or symlink subtree',
                        uninspected_subtree=True,not_assumed_irrelevant=True))
            dirs[:]=sorted(n for n in dirs if n!='.git' and not (Path(directory)/n).is_symlink())
            for name in sorted(names):
                p=Path(directory)/name;relative=p.relative_to(app).as_posix()
                if p.is_symlink() or not p.is_file():
                    omitted.append(dict(path=relative,reason='symlink or nonregular file',not_assumed_irrelevant=True));continue
                size=p.stat().st_size
                if size>SOURCE_FILE_BUDGET or captured_bytes+size>SOURCE_BUDGET:
                    omitted.append(dict(path=relative,reason='actual-source capture budget exceeded',bytes=size,
                        not_assumed_irrelevant=True));continue
                raw=p.read_bytes()
                info=tarfile.TarInfo(relative);info.size=len(raw)
                import io
                captured.addfile(info,io.BytesIO(raw));captured_bytes+=len(raw)
                if p.suffix!='.go':
                    omitted.append(dict(path=relative,reason='non-Go file archived for needed_paths',not_assumed_irrelevant=True));continue
                if name.endswith('_test.go'):
                    omitted.append(dict(path=relative,reason='test source archived for needed_paths',not_assumed_irrelevant=True));continue
                try:text=raw.decode('utf8')
                except UnicodeError:
                    omitted.append(dict(path=relative,reason='unreadable UTF-8 source',not_assumed_irrelevant=True));continue
                files[relative]=dict(content=text,raw_sha256=digest(raw),bytes=len(raw))
    if not files:
        raise ValueError('No actual module production source collected')
    value = dict(policy=POLICY,state=state,group=group,files=files,omitted_inventory=omitted,
        collector_protocol='actual-native-source-archive-v1')
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    (Path(result) / 'module-semantics-source.json').write_bytes(raw)
    return dict(policy=POLICY,bundle_sha256=digest(raw),files=len(files),source_archive=SOURCE_ARCHIVE,
        source_archive_sha256=_file_digest(archive),source_archive_bytes=captured_bytes,
        capture_budget_bytes=SOURCE_BUDGET,capture_file_budget_bytes=SOURCE_FILE_BUDGET)


def expand_module_source(folder, needed_paths, *, state, group):
    """Read exact requested bodies from this native invocation's artifact."""
    folder=Path(folder);native=json.loads((folder/'result.json').read_text(encoding='utf8'))
    collection=native.get('module_semantics_collection',{})
    raw=(folder/'module-semantics-source.json').read_bytes()
    if (native.get('state')!=state or native.get('group')!=group or collection.get('policy')!=POLICY
            or collection.get('bundle_sha256')!=digest(raw) or collection.get('source_archive')!=SOURCE_ARCHIVE):
        raise ValueError('Requested module paths lack actual-native archive/result binding')
    archive=folder/SOURCE_ARCHIVE
    if not archive.is_file() or collection.get('source_archive_sha256')!=_file_digest(archive):
        raise ValueError('Actual-native module source archive is missing or changed')
    lineage=json.loads((folder/'execution-lineage.json').read_text(encoding='utf8'))
    identity=digest(json.dumps([lineage[key] for key in ['payload_identity','image','action','state','group']]).encode())
    if (lineage.get('invocation_identity')!=identity or json.loads((folder/'identity.json').read_text(encoding='utf8'))!=identity
            or lineage.get('action')!='test' or lineage.get('state')!=state or lineage.get('group')!=group):
        raise ValueError('Actual-native module archive phase lineage differs')
    requested=[]
    for name in needed_paths:
        if not isinstance(name,str):raise ValueError('Requested module path must be a literal relative name')
        path=PurePosixPath(name)
        if (not path.parts or path.is_absolute() or str(path)!=name or '..' in path.parts
                or '\\' in name or ':' in name or '.git' in path.parts):
            raise ValueError('Unsafe requested module source path: '+name)
        requested.append(name)
    files={}
    with tarfile.open(archive,'r:gz') as source:
        members={}
        for member in source:
            path=PurePosixPath(member.name)
            if (path.is_absolute() or '..' in path.parts or '\\' in member.name
                    or str(path)!=member.name or member.name in members):
                raise ValueError('Unsafe or duplicate actual-native source archive path')
            members[member.name]=member
        for name in requested:
            matches=[(target,member) for target,member in members.items() if target==name or target.startswith(name+'/')]
            if not matches:
                omissions=json.loads(raw).get('omitted_inventory',[])
                reasons=[item for item in omissions if item['path']==name or name.startswith(item['path']+'/')]
                raise ValueError('Required actual-native module source unavailable: '+name+'; '+json.dumps(reasons))
            for target,member in matches:
                if not member.isfile():raise ValueError('Required module source is not regular: '+target)
                body=source.extractfile(member).read()
                try:text=body.decode('utf8')
                except UnicodeError as error:raise ValueError('Required module source is unreadable UTF-8: '+target) from error
                files[target]=dict(content=text,raw_sha256=digest(body),bytes=len(body),
                    collected_from_same_native_archive=True)
    return files


def expand_review_closure(states, folders, needed_paths, *, native_states, group):
    """Merge only same-phase bound bytes; no progress is an explicit ERROR."""
    requests={phase:[] for phase in states}
    for name in needed_paths:
        if not isinstance(name,str):raise ValueError('needed_paths must contain literal names')
        if '::' in name:
            phase,path=name.split('::',1)
            if phase not in states:raise ValueError('Unknown module source phase: '+phase)
            requests[phase].append(path)
        else:
            for phase in states:requests[phase].append(name)
    added={}
    for phase,paths in requests.items():
        if not paths:continue
        folder=Path(folders[phase]);binding=states[phase].get('binding',{})
        lineage=json.loads((folder/'execution-lineage.json').read_text(encoding='utf8'))
        if (binding.get('execution_lineage')!=lineage
                or binding.get('native_result_sha256')!=_file_digest(folder/'result.json')
                or binding.get('bundle_sha256')!=_file_digest(folder/'module-semantics-source.json')):
            raise ValueError('Requested module closure belongs to another native phase or invocation')
        files=expand_module_source(folders[phase],paths,state=native_states[phase],group=group)
        for name,row in files.items():
            previous=states[phase]['files'].get(name)
            if previous and previous['raw_sha256']!=row['raw_sha256']:
                raise ValueError('Expanded module source differs from this phase actual source: '+name)
            if previous is None:
                states[phase]['files'][name]=row
                added.setdefault(phase,{})[name]=row['raw_sha256']
    if not added:raise ValueError('Required module closure cannot progress: requested paths already supplied')
    return dict(requested_paths=list(needed_paths),new_source_sha256=added,
        source='Same actual native invocation archive only; no reference or other-phase substitution')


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


def _review_module_sources_once(job, context, spec, material, round1_folder, round2_folder, *, round2_native_state='round2', round1_semantics_required=True, _expanded_states=None):
    from .requirements_audit import model_call
    from .bulk_review import save
    states = _expanded_states if _expanded_states is not None else {phase: native_module_source(folder, material, state, require_passing_p2p=phase=='round2' or round1_semantics_required) for phase, folder, state in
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
needed_paths are serviced from that same native invocation's captured source. Use round1::path or
round2::path for phase-specific requests; an unqualified path requests both actual snapshots.
Directory names such as vendor, build, dist and tests never prove irrelevance or justify refusing a path.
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


def review_module_sources(job, context, spec, material, round1_folder, round2_folder, *, round2_native_state='round2', round1_semantics_required=True):
    from .bulk_review import save
    folders={'round1':Path(round1_folder),'round2':Path(round2_folder)}
    native_states={'round1':'round1','round2':round2_native_state}
    states={phase:native_module_source(folder,material,native_states[phase],
        require_passing_p2p=phase=='round2' or round1_semantics_required) for phase,folder in folders.items()}
    history=[]
    while True:
        receipt=_review_module_sources_once(job,context,spec,material,round1_folder,round2_folder,
            round2_native_state=round2_native_state,round1_semantics_required=round1_semantics_required,
            _expanded_states=states)
        needed=receipt.get('review',{}).get('needed_paths',[])
        if not needed:break
        save(Path(job)/('module-semantics-review-attempt-'+str(len(history)+1)+'.json'),receipt)
        try:
            history.append(expand_review_closure(states,folders,needed,native_states=native_states,group='p2p'))
        except (ValueError,OSError,tarfile.TarError) as error:
            receipt.update(passed=False,infrastructure_error=str(error),missing_required_paths=needed)
            break
    receipt['source_expansions']=history
    save(Path(job)/'module-semantics-review.json',receipt)
    return receipt


def _review_original_module_traces_once(job, folder, material, state, approval, *, _expanded_files=None):
    """Enforce corrected original trace meaning in the original score itself."""
    from .requirements_audit import model_call
    from .bulk_review import save
    folder=Path(folder);raw=(folder/'result.json').read_bytes();native=json.loads(raw)
    nodes=ORIGINAL_TRACE_NODES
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
        expected=approval.get('effective_source_sha256',{}).get(phase,{}).get(path)
        if not expected or att.get('effective_source_sha256',{}).get(path)!=expected:
            raise ValueError('Original ABS trace effective source changed')
    lineage=json.loads((folder/'execution-lineage.json').read_bytes())
    identity=digest(json.dumps([lineage[k] for k in ['payload_identity','image','action','state','group']]).encode())
    if lineage.get('invocation_identity')!=identity or json.loads((folder/'identity.json').read_bytes())!=identity or lineage.get('action')!='test' or lineage.get('group')!='upstream' or lineage.get('state')!=state:
        raise ValueError('Original ABS trace invocation lineage changed')
    source_raw=(folder/'module-semantics-source.json').read_bytes();collection=native.get('module_semantics_collection',{})
    if collection.get('policy')!=POLICY or collection.get('bundle_sha256')!=digest(source_raw):
        raise ValueError('Original ABS trace source collection differs')
    if (collection.get('source_archive')!=SOURCE_ARCHIVE or not (folder/SOURCE_ARCHIVE).is_file()
            or collection.get('source_archive_sha256')!=_file_digest(folder/SOURCE_ARCHIVE)):
        raise ValueError('Original ABS trace actual source archive is missing or changed')
    bundle=json.loads(source_raw)
    if bundle.get('state')!=state or bundle.get('group')!='upstream' or not bundle.get('files'):
        raise ValueError('Original ABS trace actual source missing')
    for path,row in bundle['files'].items():
        if Path(path).is_absolute() or '..' in Path(path).parts or digest(row['content'].encode())!=row['raw_sha256']:
            raise ValueError('Original ABS trace source changed')
    if _expanded_files is not None:
        bundle=dict(bundle,files=_expanded_files)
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
    verdict=model_call(Path(job),'original-abs-trace-meaning-'+key[:24],"""Assess ONLY the existing original ABS module trace obligation using actual native original-fixture diagnostics and complete actual production source. Each original fixture cold-loads and reuses a module within one invocation; exact value/statistic assertions already passed. For each of five captured fixtures, verify actual resolution/loading/cache-hit reporting to runtime-environment stderr and appropriate runtime debug, OS fallback, CLI flag/double-dash routing. Cache statistics and nonempty resolve-only noise alone do not establish loading/cache-hit reporting. Trace labels, language, packing, count, timing and helper layout are unrestricted. Follow actual production paths and logs; reject concrete absent events or wrong stream/config precedence, never insist on English words or guessed formatting. No directory-deduplication or generated P2P duty is added to original round scoring. If delegated implementation is missing, request literal needed_paths from this same evaluated native snapshot; vendor/build/dist/tests names never prove irrelevance. Return {passed:boolean,evidence_sufficient:boolean,fixtures:[{test:string,resolution_reported:boolean,loading_reported:boolean,cache_hit_reported:boolean,runtime_stderr_and_configuration_preserved:boolean,reason:string}],blockers:[string],needed_paths:[string]}.""",evidence)
    rows=verdict.get('fixtures',[])
    passed=verdict.get('passed')is True and verdict.get('evidence_sufficient')is True and not verdict.get('blockers') and not verdict.get('needed_paths') and len(rows)==len(nodes) and {r.get('test')for r in rows}==set(nodes) and all(all(r.get(k)is True for k in ['resolution_reported','loading_reported','cache_hit_reported','runtime_stderr_and_configuration_preserved']) for r in rows)
    receipt=dict(passed=passed,review=verdict,input_sha256=key,actual_binding=dict(execution_lineage=lineage,raw_result_sha256=digest(raw),source_bundle_sha256=digest(source_raw),assertion_policy_sha256=policy,
        source_archive_sha256=collection.get('source_archive_sha256')),original_score_only=True,generated_round1_obligation_added=False)
    save(folder/'original-module-trace-meaning-review.json',receipt)
    result=dict(native);result['original_module_trace_meaning_review']=receipt;result['native_statuses_before_original_semantic_adjudication']=statuses;result['statuses']=dict(statuses)
    if not passed:
        for node in selected.values():result['statuses'][node]='FAILED'
    save(folder/'original-module-adjudicated-result.json',result)
    return result


def review_original_module_traces(job, folder, material, state, approval):
    from .bulk_review import save
    folder=Path(folder)
    states={'evaluated':{'files':json.loads((folder/'module-semantics-source.json').read_text(encoding='utf8'))['files'],
        'binding':dict(execution_lineage=json.loads((folder/'execution-lineage.json').read_text(encoding='utf8')),
            native_result_sha256=_file_digest(folder/'result.json'),bundle_sha256=_file_digest(folder/'module-semantics-source.json'))}}
    history=[]
    while True:
        result=_review_original_module_traces_once(job,folder,material,state,approval,
            _expanded_files=states['evaluated']['files'])
        receipt=result['original_module_trace_meaning_review']
        needed=receipt.get('review',{}).get('needed_paths',[])
        if not needed:break
        save(folder/('original-module-trace-meaning-review-attempt-'+str(len(history)+1)+'.json'),receipt)
        try:
            history.append(expand_review_closure(states,{'evaluated':folder},needed,
                native_states={'evaluated':state},group='upstream'))
        except (ValueError,OSError,tarfile.TarError) as error:
            message='Original module semantic source collection ERROR: '+str(error)
            receipt.update(passed=False,infrastructure_error=message,missing_required_paths=needed)
            result['native_infrastructure_errors']=list(result.get('native_infrastructure_errors') or [])+[message]
            for node in result.get('statuses',{}):
                if any(node==name or node.endswith('.'+name) for name in ORIGINAL_TRACE_NODES):
                    result['statuses'][node]='ERROR'
            break
    receipt['source_expansions']=history
    save(folder/'original-module-trace-meaning-review.json',receipt)
    save(folder/'original-module-adjudicated-result.json',result)
    return result
