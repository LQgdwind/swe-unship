"""Persistent complete-workspace construction with evidence-driven retries."""
import json
from pathlib import Path
import shutil
import traceback
import re
import hashlib

from .bulk_generate import call, generate, COMMON, MATERIAL
from .bulk_review import review, save
from .bulk_remote import Remote
from .bulk_export import finish
from .full_milestone import prepare_full
from .milestone_sources import adapt_generated_framework
from .entangled import profile_for


def load(path, default=None):
    p = Path(path)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default


def logs(folder, limit=65000):
    result = {}
    native_reports = {}
    for path in sorted(Path(folder).glob('native-*.json')):
        if not re.fullmatch(r'native-\d+\.json', path.name):
            continue
        data = path.read_bytes()
        text = data.decode('utf-8', errors='replace')
        decoded = []
        for line in text.splitlines():
            try:
                event = json.loads(line)
                decoded.append(event.get('Output', line) if isinstance(event, dict) else line)
            except ValueError:
                decoded.append(line)
        lines = ''.join(line if line.endswith('\n') else line + '\n' for line in decoded).splitlines()
        indices = {j for i, line in enumerate(lines)
                   if re.search(r'error:|ERROR collecting|ImportError:|undefined|cannot use |not enough arguments|too many arguments|has no field or method|build failed|--- FAIL:', line)
                   for j in range(max(0, i - 2), min(len(lines), i + 12))}
        native_reports[path.name] = {'sha256': hashlib.sha256(data).hexdigest(),
            'size_bytes': len(data), 'diagnostic_excerpts': '\n'.join(lines[i] for i in sorted(indices))[:18000],
            'final_log': '\n'.join(lines[-25:])[-3500:], 'role': 'Exact execution report; not repository source'}
    if native_reports:
        result['native_plan_reports'] = native_reports
    baseline = load(Path(folder).parents[1] / 'baseline.json', {})
    failed_original = {node for issue in baseline.get('completed_baseline_issues', [])
                       for node, status in issue.get('original_contract_failures', {}).items()
                       if status != 'MISSING'}
    for name in ['result.json', 'stdout.txt', 'stderr.txt', 'failed-test-context.json', 'native-abort.json',
                 'milestone-rebuild.stderr.log', 'reference-rebuild.stderr.log', 'grading-rebuild.stderr.log']:
        path = Path(folder) / name
        if path.exists():
            if name == 'result.json':
                value = load(path, {})
                statuses = value.pop('statuses', {})
                failed = {n: s for n, s in statuses.items() if s not in {'PASSED', 'SKIPPED'}}
                value['status_count'] = len(statuses)
                value['failure_count'] = len(failed)
                value['failed_status_sample'] = dict(list(failed.items())[:150])
                result[name] = json.dumps(value, ensure_ascii=False)[-limit:]
            else:
                contents = path.read_text(encoding='utf-8', errors='replace')
                if name in {'stdout.txt', 'stderr.txt'}:
                    decoded = []
                    for line in contents.splitlines(keepends=True):
                        if line.startswith('{'):
                            try:
                                event = json.loads(line)
                                if isinstance(event.get('Output'), str):
                                    decoded.append(event['Output'])
                                    continue
                            except (ValueError, AttributeError):
                                pass
                        decoded.append(line)
                    contents = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', ''.join(decoded))
                    if name == 'stderr.txt':
                        # Jest reports useful assertion diffs ahead of its very
                        # long selected-path summary. Keep named evidence so
                        # completion repairs see the actual failures.
                        assertions = {}
                        for block in re.split(r'(?m)^  ● ', contents)[1:]:
                            title, _, body = block.partition('\n')
                            if title == 'Console' or title in assertions:
                                continue
                            assertions[title] = body.split('\nPASS ', 1)[0].split('\nFAIL ', 1)[0][:2500]
                            if len(assertions) >= 60:
                                break
                        if assertions:
                            result['named_original_jest_assertions'] = assertions
                    if name == 'stdout.txt' and failed_original:
                        # Cargo emits named assertion blocks well before its final
                        # summary; compiler-only excerpts otherwise lose them.
                        parts = re.split(r'(?m)^---- (.+?) stdout ----\n', contents)
                        assertions = {}
                        for node, body in zip(parts[1::2], parts[2::2]):
                            if node in failed_original and node not in assertions:
                                assertion = body.split('\nstack backtrace:', 1)[0]
                                assertion = assertion.split('\nfailures:', 1)[0]
                                assertions[node] = assertion[:5000]
                        if assertions:
                            result['named_original_rust_assertions'] = assertions
                    lines = contents.splitlines()
                    indices = {j for i, line in enumerate(lines)
                               if re.search(r'Failed to compile|(?:error|ERROR)(?:\[|:| collecting)|(?:ImportError|ModuleNotFoundError|AttributeError):|build failed|cannot find symbol|cannot use |undefined:|not enough arguments|too many arguments|no method named|testCompile|requires .*rustc|--- FAIL:|\[FAILED\]|Error Trace:|Not equal:|^_{3,} .* _{3,}', line)
                               for j in range(max(0, i - 3), min(len(lines), i + 35))}
                    excerpt = '\n'.join(lines[i] for i in sorted(indices))[:45000]
                    result[name] = 'COMPILER/ASSERTION EXCERPTS:\n' + excerpt + '\nFINAL LOG:\n' + contents[-20000:]
                else:
                    result[name] = contents[-limit:]
    return result


def repair_reference(job, remote, extras, publish, max_repairs):
    """Finish original contracts before freezing the appended-stage baseline."""
    upstream = job / 'upstream'
    for revision in range(1, max_repairs + 1):
        remote.request.pop('context_source_paths', None)
        remote.sync()
        publish('assembling_complete_reference', reference_attempt=revision)
        try:
            raw = remote.execute('prepare', label='full-reference-prepare')
        except Exception:
            assembly = load(job / 'execution/full-reference-prepare/full-reference-assembly.json', {})
            blocked = assembly.get('blocked_at')
            conflict_record = next((r for r in assembly.get('stages', []) if r.get('stage') == blocked), {})
            conflicts = conflict_record.get('conflicts')
            if not conflicts:
                raise
            identity = {p['path']: p['input_sha256'] for p in conflicts}
            result = call(job, 'reference_merge_' + str(revision),
                'Reconcile ORIGINAL milestone reference deltas into a complete solution. This is not the Flip. '
                'Preserve the original task descriptions, all independent branch functionality and all original '
                'test assertions. HTML comments marked REMOVED or COMMENTED OUT are historical context, not active requirements. '
                'Resolve the listed three-way merge conflicts and necessary adjacent module wiring. Do not choose ours/theirs '
                'wholesale if that discards the other stage. Do not invent test passes. '
                'These conflicts contain SOURCE ONLY: original tests are projected out and their original '
                'versioned authorities will be restored separately. Do not invent compatibility test modules '
                'or retain an obsolete deleted module merely to preserve its old test IDs. Honor an original '
                'module migration while preserving genuine independent source behavior in the current module. '
                'Return {resolutions:[{stage,path,input_sha256,content:string|null,reason,'
                'additional_edits:[{path,old,new}]}],issues:[string]}. '
                'Every resolution must repeat the supplied input hashes exactly and give complete merged file content.',
                {'original_requirements': extras['original_task'], 'blocked_stage': blocked,
                 'conflicts': conflicts, 'diff': conflict_record.get('conflict_diff'),
                 'related_source_files': conflict_record.get('related_source_files'),
                 'prior_resolutions': load(upstream / 'reference-resolutions.json', [])})
            additions = result.get('resolutions', [])
            if not additions or any(r.get('input_sha256') != identity.get(r.get('path'))
                                    or r.get('stage') != blocked or 'content' not in r for r in additions):
                raise RuntimeError('Reference reconciliation did not provide bound file resolutions')
            previous = load(upstream / 'reference-resolutions.json', [])
            save(upstream / 'reference-resolutions.json', previous + [
                {**r, 'recipe_version': remote.request.get('reference_recipe_version')} for r in additions])
            continue
        raw.update(extras)
        raw.update(instance_id=load(job / 'source.json')['instance_id'],
                   repo=load(job / 'source.json')['repo'], kind='milestone')
        save(job / 'context.raw.json', raw)
        remote.request['source_paths'] = raw['source_paths']
        adapt_generated_framework(remote.request, raw, extras)
        remote.sync()
        publish('verifying_complete_original_contracts', reference_attempt=revision,
                required_original_tests=len(extras['original_tests']['p2p']))
        baseline = remote.execute('test', 'round1', 'upstream', 'full-completed-upstream')
        missing = {n: baseline.get('statuses', {}).get(n, 'MISSING')
                   for n in extras['original_tests']['p2p']
                   if baseline.get('statuses', {}).get(n) != 'PASSED'}
        problems = []
        if not baseline.get('ok') or baseline.get('native_infrastructure_errors'):
            problems.append({'execution': baseline.get('error'),
                             'native_errors': baseline.get('native_infrastructure_errors')})
        if missing:
            problems.append({'original_contract_failures': missing})
        record = {'runs': {'round1': baseline}, 'completed_baseline_issues': problems,
                  'comparison_for_flip': 'ALL original stages completed versus appended Flip stage',
                  'construction_scope': 'complete_workspace', 'reference_attempt': revision,
                  'original_stage_tests': extras['original_stage_tests'],
                  'solver_rollout_verified': False}
        save(job / 'reference-attempts' / f'{revision:03d}' / 'baseline.json', record)
        save(job / 'baseline.json', record)
        if not problems:
            save(job / 'request.json', remote.request)
            return raw, {'round1': baseline}
        diagnosis = call(job, 'reference_diagnosis_' + str(revision),
            'Diagnose failures while constructing a solution to ALL ORIGINAL milestone requirements. '
            'The appended Flip has NOT been generated. Original tasks/tests/assertions must stay unchanged. '
            'Only active SRS requirements apply: HTML comments marked REMOVED or COMMENTED OUT do not authorize behavior changes. '
            'The original stages EVOLVE the contract: a later original API migration supersedes the earlier '
            'signature/cache behavior. Do not demand mutually exclusive historical versions simultaneously. '
            'Frozen tests are versioned authorities; stale tests/fixtures are an integration issue requiring '
            'the matching original snapshot, not a reason to abandon this workspace. '
            'Distinguish runtime/selection/parser errors from incomplete production code. '
            'Return {kind:"infrastructure"|"production"|"needs_source",reason,focus_paths:[string],'
            'original_requirement_evidence:[string]}. Select at most 8 production/configuration paths '
            'from the original repository needed for an exact repair; do not propose waiving obligations. '
            'You may additionally return evidence_paths for unchanged original tests and search_terms '
            'for symbols whose definitions must be located. The controller can read these before authoring edits.',
            {'requirements': extras['original_task'],
             'construction_scope': raw.get('construction_scope'),
             'subdag_scope': raw.get('subdag_scope'),
             'original_tests': extras['original_tests'],
             'original_contract_supersessions': extras.get('original_contract_supersessions', []),
             'problems': [p for p in problems if 'original_contract_failures' not in p],
             'original_contract_failure_count': len(missing),
             'original_contract_failure_sample': dict(list(missing.items())[:200]),
             'full_failure_evidence': str(job / 'baseline.json'),
             'native_evidence': logs(job / 'execution/full-completed-upstream'),
             'source_paths': raw['source_paths'], 'neighbors': raw.get('neighbor_paths', [])})
        save(job / 'reference-attempts' / f'{revision:03d}' / 'diagnosis.json', diagnosis)
        if diagnosis.get('kind') == 'infrastructure' and not diagnosis.get('focus_paths'):
            raise RuntimeError('Original reference needs infrastructure repair: ' + diagnosis.get('reason', ''))
        focus = diagnosis.get('focus_paths', [])
        if not focus:
            raise RuntimeError('Need source evidence for original-contract repair: ' + str(diagnosis))
        focus = list(dict.fromkeys(focus + diagnosis.get('evidence_paths', []) + raw.get('official_mutable_helpers', [])))
        remote.request['context_source_paths'] = focus
        remote.request['context_search_terms'] = diagnosis.get('search_terms', [])
        remote.sync()
        focused = remote.execute('prepare', label='reference-repair-source-' + str(revision))
        completion_instruction = (
            'Repair ONLY production code to satisfy the supplied ORIGINAL requirements and unchanged frozen tests. '
            'This constructs the original completion, BEFORE the Flip baseline is frozen. '
            'Interpret original SRS in evolution order: later API changes supersede earlier signatures. '
            'HTML comments marked REMOVED or COMMENTED OUT are not active requirements and do not authorize behavior changes. '
            'Do not edit frozen tests, skip tests, fabricate results, remove capabilities, or add the eventual Flip. '
            'Files explicitly listed in metadata_modifiable_test_patterns are official mutable test helpers; '
            'they may be repaired to their required final API without weakening assertions. '
            'Use exact unique anchors present in supplied files. Return '
            '{reason,original_requirement_ids:[string],reference_edits:[{path,old,new}],'
            'reference_create_files:[{path,content}],needs_source_paths:[string],search_terms:[string]}. '
            'Use reference_create_files only for missing production files; never express creation as an empty old anchor. '
            'You have no live tools; the controller executes your proposed edits and tests after your response. '
            'If exact evidence is missing, return needs_source_paths and/or literal symbol search_terms. '
            'Read-only original tests may be requested for signatures and assertions but may not be edited.')
        source_requests = []
        seen_source_requests = set()
        accumulated_files = dict(focused.get('source_files', {}))
        accumulated_searches = dict(focused.get('source_search_results', {}))
        for source_round in range(8):
            repair = call(job, 'reference_completion_' + str(revision) +
                          ('' if source_round == 0 else '_source_' + str(source_round)),
                completion_instruction,
                {'requirements': extras['original_task'], 'diagnosis': diagnosis,
             'construction_scope': raw.get('construction_scope'),
             'subdag_scope': raw.get('subdag_scope'),
             'original_tests': extras['original_tests'],
             'original_contract_supersessions': extras.get('original_contract_supersessions', []),
             'current_source_files': accumulated_files,
             'current_project_config': focused.get('project_config', {}),
             'locked_dependency_api_sources': load(job / 'resolved-dependency-evidence.json', {}),
             'original_test_examples': focused.get('test_examples', {}),
             'source_search_results': accumulated_searches,
             'available_neighbor_paths': focused.get('neighbor_paths', []),
             'previous_source_requests': source_requests,
             'native_evidence': logs(job / 'execution/full-completed-upstream'),
             'metadata_modifiable_test_patterns': load(upstream / 'metadata.json').get('modifiable_test_patterns', [])})
            if repair.get('reference_edits') or repair.get('reference_create_files'):
                break
            paths = repair.get('needs_source_paths', [])
            terms = repair.get('search_terms', [])
            if not paths and not terms:
                break
            signature = json.dumps([sorted(paths), sorted(terms)])
            if signature in seen_source_requests:
                break
            seen_source_requests.add(signature)
            source_requests.append({'paths': paths, 'search_terms': terms, 'reason': repair.get('reason')})
            remote.request['context_source_paths'] = list(dict.fromkeys(paths + focus))
            remote.request['context_search_terms'] = terms
            remote.sync()
            focused = remote.execute('prepare', label=f'reference-repair-source-{revision}-extra-{source_round + 1}')
            accumulated_files.update(focused.get('source_files', {}))
            accumulated_searches.update(focused.get('source_search_results', {}))
        remote.request.pop('context_search_terms', None)
        if not repair.get('reference_edits') and not repair.get('reference_create_files'):
            save(job / 'reference-attempts' / f'{revision:03d}' / 'insufficient-source.json', repair)
            raise RuntimeError('No concrete original-contract completion repair produced')
        if remote.request.get('subdag_scope'):
            lock_paths = [entry['path'] for entry in [*repair.get('reference_edits', []),
                          *repair.get('reference_create_files', [])]
                          if Path(entry['path']).name in {'go.sum', 'Cargo.lock', 'yarn.lock', 'package-lock.json'}]
            if lock_paths:
                save(job / 'reference-attempts' / f'{revision:03d}' / 'unverified-model-lock-repair.json',
                     {'proposed_repair': repair, 'blocked_paths': lock_paths,
                      'applied': False, 'reason': 'Dependency checksums require native authenticated resolution or exact original snapshot authority; model-authored lock edits cannot establish that evidence.'})
                raise RuntimeError('Unverified model lock/checksum repair requires native dependency resolution: ' + ', '.join(lock_paths))
        repairs = load(upstream / 'original-completion-repairs.json', [])
        save(upstream / 'original-completion-repairs.json', repairs + [
            {**repair, 'revision': revision, 'recipe_version': remote.request.get('reference_recipe_version')}])
    raise RuntimeError('Original reference still needs work after ' + str(max_repairs) + ' documented repair rounds')


def candidate_context(root, remote, context, number, failures):
    """Select a bounded source surface; retain complete original task provenance."""
    preferred = None
    from .entangled import profile_for
    profile = profile_for(root)
    if number == 1 and context['repo'] == 'BurntSushi/ripgrep' and not profile and not context.get('subdag_scope'):
        preferred = {
            'scope': 'globset::Candidate::from_bytes',
            'retirement': 'Reject malformed UTF-8 at this constructor boundary',
            'addition': 'Accept one terminal NUL as a UTF-8 path interoperability marker',
            'preservation': 'Candidate::new byte behavior, ordinary valid UTF-8 matching and unrelated original stage requirements',
            'focus_paths': ['crates/globset/src/lib.rs'],
            'historical_evidence': 'The analogous two-stage candidate passed 6 P2F / 9 F2P / 7 P2P, but this COMPLETE DAG needs fresh source grounding and native revalidation.',
            'source': 'tasks/milestone-efbb02b7914de774'}
    plan = call(root, 'candidate_plan_' + str(number),
        ('Plan ONE final addition-and-retirement stage after the endpoint of this dependency-closed SUB-DAG. '
         if context.get('subdag_scope') else
         'Plan ONE final addition-and-retirement stage after the ENTIRE original software evolution DAG. ') +
        'Choose a coherent supported capability with at least SIX distinct observable historical scenarios, '
        'plus a genuinely useful added capability, and 4-8 adjacent preservation boundaries. '
        'Ground removals in original requirements or pre-existing behavior, not accidental gold-only extras. '
        'Use past failures to fix a promising candidate or choose a different supported scope. ' +
        ('Prefer source-grounded intertwined execution paths and deterministic tests. ' if profile else
         'Prefer narrowly scoped public interfaces and deterministic tests. ') +
        'Return {title,product_motivation,removed_capability,added_capability,original_requirement_evidence,'
        'focus_paths:[string],test_example_paths:[string],repair_previous:boolean,why_this_attempt}. '
        'Select at most 8 production files from available paths or their real repository neighbors. '
        'test_example_paths must name existing original test files or fixture helpers, never future generated '
        'test filenames. Select at most 12 examples needed for real datastore setup, public interfaces and native '
        'test registration. Their actual contents will be supplied to the material author.',
        {'original_requirements': context['original_task'],
         'available_source_paths': context['source_paths'], 'neighbors': context.get('neighbor_paths', []),
         'available_original_test_paths': context.get('available_test_paths', list(context.get('test_examples', {}))),
         'stage_diffs': context.get('stage_diffs', {}), 'previous_failures': failures[-4:],
         'preferred_initial_design_if_still_supported': preferred,
         **({'subdag_scope': context['subdag_scope'], 'construction_protocol': context['construction_protocol']}
            if context.get('subdag_scope') else {})})
    paths = plan.get('focus_paths', [])
    if not paths or any(Path(p).is_absolute() or '..' in Path(p).parts for p in paths):
        raise RuntimeError('Candidate planner did not select safe source paths')
    remote.request['context_source_paths'] = paths
    examples = plan.get('test_example_paths', [])
    if (not isinstance(examples, list) or len(examples) > 12
            or any(not isinstance(p, str) or Path(p).is_absolute() or '..' in Path(p).parts for p in examples)):
        raise RuntimeError('Candidate planner did not select safe original test example paths')
    remote.request['context_test_example_paths'] = examples
    remote.sync()
    focused = remote.execute('prepare', label='candidate-source-' + str(number))
    from scripts.bulk_campaign import compact_context
    # The worker already bounds source and explicitly requested fixture views.
    # A second greedy truncation used to discard requested fixture bodies.
    if not context.get('subdag_scope'):
        focused = compact_context(focused)
    if focused.get('available_test_paths'):
        context['available_test_paths'] = focused['available_test_paths']
    for key in ['original_task', 'original_tests', 'original_stage_tests', 'native_runner',
                'native_parser', 'native_framework', 'stage_chain', 'construction_scope',
                'final_parents', 'construction_protocol', 'instance_id', 'repo', 'kind',
                'original_contract_supersessions', 'original_official_filters', 'subdag_scope']:
        if key in context:
            focused[key] = context[key]
    focused['candidate_plan'] = plan
    if profile:
        focused['construction_profile'] = profile
    remote.request['generated_framework'] = ('go_test' if remote.request['native_configs'][0]['framework'] == 'ginkgo'
                                             else remote.request['native_configs'][0]['framework'])
    remote.request.pop('generated_workdir', None)
    adapt_generated_framework(remote.request, focused, focused)
    focused['previous_candidate_failures'] = failures[-3:]
    # The complete DAG diff is unrelated to a selected API surface and can
    # crowd out exact source anchors. Full diffs remain in root evidence.
    focused['patch_context'] = '\n'.join(
        'Selected source: ' + p for p in focused.get('source_files', {}))
    if set(paths) - set(focused.get('source_files', {})):
        focused['unavailable_or_truncated_plan_paths'] = sorted(set(paths) - set(focused.get('source_files', {})))
    return focused


def construct(row, host, campaign, publish, max_candidates=16, quality_rounds=6, reference_repairs=16,
              prepared_runtime_image=None, prepare_unit=None):
    root = Path(campaign) / row['id']
    request, upstream, extras = (prepare_unit or prepare_full)(row, root)
    # Reuse paid reference reconciliations; prepare_full does not overwrite them.
    save(root / 'source.json', row)
    save(root / 'request.json', request)
    remote = Remote(host, root, request, upstream, Path(campaign).name)
    remote.sync()
    if prepared_runtime_image is None:
        remote.image_ready()
    else:
        environment = load(root / 'environment.json')
        if (environment.get('host') != host
                or environment.get('runtime_image_id') != prepared_runtime_image):
            raise ValueError('Prepared runtime differs from recorded environment')
        image = json.loads(remote.shell('docker image inspect ' + prepared_runtime_image))[0]
        if image['Id'] != prepared_runtime_image:
            raise ValueError('Prepared runtime identity changed')
        remote.image = prepared_runtime_image
    context, baseline = repair_reference(root, remote, extras, publish, reference_repairs)
    save(root / 'context.json', context)
    failures = load(root / 'candidate-history.json', [])
    for number in range(1, max_candidates + 1):
        candidate = root / 'candidates' / (row['id'] + f'-c{number:03d}')
        candidate.mkdir(parents=True, exist_ok=True)
        previous = load(candidate / 'status.json', {})
        if previous.get('status') == 'accepted':
            return publish('accepted', candidate=number, artifact=previous.get('artifact'))
        if previous.get('candidate_finished'):
            continue
        publish('constructing_final_stage', candidate=number, quality_rounds=quality_rounds)
        def update(value, **extra):
            save(candidate / 'status.json', {'status': value, **extra})
            publish(value, candidate=number, **extra)
        try:
            focused = candidate_context(root, remote, context, number, failures)
            save(candidate / 'context.json', focused)
            save(candidate / 'baseline.json', load(root / 'baseline.json'))
            shutil.copyfile(root / 'environment.json', candidate / 'environment.json')
            child = Remote(host, candidate, dict(remote.request), upstream, Path(campaign).name)
            child.image = remote.image
            spec, material = generate(candidate, focused, 'milestone')
            if material is None:
                result = {'status': 'rejected_source_scope', 'reason': spec}
            else:
                result = review(candidate, child, focused, spec, material, baseline, update,
                                max_quality_rounds=quality_rounds)
                if result['status'] == 'validated' and profile_for(root):
                    from .entangled import coupling_issues
                    audit = call(candidate, '08_entanglement',
                        'Independently audit whether this measured candidate meets the explicit coupling profile. '
                        'Read actual source and executable tests, not just planner labels. Return '
                        '{passed:boolean,entrypoints:[{name,source_evidence}],mechanisms:[{name,source_evidence}],'
                        'historical_paths:[{test_id,path,source_evidence,distinct_reason}],'
                        'shared_node_preservation:[{test_id,shared_node,source_evidence}],'
                        'single_entrypoint_residual:string,blanket_delete_regression:string,issues:[string]}. '
                        'Do not claim observed solver failures; this is a structural difficulty audit.',
                        {'source': focused, 'spec': load(candidate / 'spec.json'),
                         'material': load(candidate / 'material.json'),
                         'observations': load(candidate / 'observations.json')})
                    issues = coupling_issues(audit, load(candidate / 'material.json'))
                    save(candidate / 'entanglement-review.json', {**audit, 'gate_issues': issues})
                    if issues:
                        result = {**result, 'status': 'rejected_entanglement', 'coupling_issues': issues,
                                  'coupling_diagnosis': {key: audit.get(key) for key in
                                      ['issues', 'single_entrypoint_residual', 'blanket_delete_regression']}}
                if result['status'] == 'validated':
                    result = finish(candidate, child, focused, result)
        except Exception as error:
            if profile_for(root) and any(word in str(error).lower() for word in ['quota', 'provider-block']):
                raise
            result = {'status': 'candidate_execution_or_export_error', 'reason': str(error)}
            save(candidate / 'error.json', {'error': str(error), 'traceback': traceback.format_exc()})
        save(candidate / 'status.json', {**result, 'candidate_finished': True})
        if result['status'] == 'accepted':
            return publish('accepted', candidate=number, artifact=result['artifact'],
                           validation_scope='complete_original_reference_and_appended_stage',
                           solver_rollout_verified=False)
        evidence = {**result, 'candidate': number,
                    'critical': load(candidate / 'critical_review.json'),
                    'post_critical': load(candidate / 'post_critical.json')}
        failures.append(evidence)
        save(root / 'candidate-history.json', failures)
        publish('repairing_or_replanning_final_stage', previous_candidate=number,
                previous_result=result['status'])
    return publish('needs_more_final_stage_iterations', candidates_attempted=max_candidates,
                   reason='Iteration batch exhausted; not a source rejection. Resume with a larger --max-candidates.')
