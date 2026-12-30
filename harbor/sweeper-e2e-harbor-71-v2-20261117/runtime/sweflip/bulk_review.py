"""Native execution gates and bounded independent review for the full campaign."""
import json
import hashlib
import uuid
import time
from pathlib import Path
from .bulk_generate import call as model_call, COMMON, MATERIAL
from .bulk_worker import unwaived_native_error_ids


def call(job, name, instruction, context):
    policy_path = Path(__file__).resolve().parents[1] / 'data/policy.json'
    policy = json.loads(policy_path.read_text(encoding='utf-8')) if policy_path.exists() else {}
    if policy.get('allow_upstream_p2p_to_p2f'):
        name += '_reclass_v1'
    instruction = instruction.replace('Original P2P cannot be retired.',
        'Original P2P may become P2F only under the user-approved explicit reclassification policy.')
    instruction += '''\nThe immutable baseline for this Flip comparison is the VERIFIED GOLD-COMPLETED SOURCE SNAPSHOT. Its Git HEAD may still name the original ancestry commit because gold is an uncommitted patch. Different source hashes between base and round1 are expected and NOT a baseline conflict; round1 hashes identify the actual completed baseline. Any wording confusing the ancestry SHA with the completed source identity is an ancillary provenance clarification, never grounds to modify baseline code.\nUser-approved reclassification policy supersedes blanket 'all original P2P' instructions: original assertions directly requiring an explicitly removed requirement may become P2F. Every mapping must be justified by actual unchanged assertions and measured PASSED->FAILED. All other original tests and specifically retained feature boundaries remain mandatory. No missing, error, collection or build outcome may be waived. The critical reviewer must explicitly approve every declared mapping.'''
    return model_call(job, name, instruction, context)


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
        # Windows can briefly deny replacement while another publisher closes
        # the destination. Retry the same complete temporary file atomically;
        # persistent permission failures must still propagate.
        for attempt in range(7):
            try:
                temporary.replace(path)
                break
            except PermissionError as error:
                if getattr(error, 'winerror', None) not in {5, 32, 33} or attempt == 6:
                    raise
                time.sleep(min(0.01 * 2 ** attempt, 0.2))
    finally:
        temporary.unlink(missing_ok=True)


def validation_snapshot(job, create=False):
    job = Path(job)
    names = ['spec.json', 'material.json', 'observations.json', 'baseline.json', 'critical_review.json']
    if not all((job / name).exists() for name in names):
        return False
    hashes = {name: hashlib.sha256((job / name).read_bytes()).hexdigest() for name in names}
    path = job / 'validation-snapshot.json'
    if create:
        save(path, hashes)
        return True
    return path.exists() and json.loads(path.read_text(encoding='utf-8')) == hashes


def material_issues(material):
    issues, ids = [], set()
    if any(audit != 'default' for audit in material.get('native_audits', [])):
        issues.append('Unsupported native audit; only the immutable Pro default wrapper is allowed')
    for group, minimum in [('legacy_p2f', 6), ('new_f2p', 6), ('p2p', 3)]:
        block = material.get('groups', {}).get(group, {})
        tests = block.get('tests', [])
        if len(tests) < minimum or not block.get('selectors'):
            issues.append(f'{group}: need >= {minimum} tests and native selectors')
        for test in tests:
            node = test.get('id')
            if not node or node in ids or not test.get('requirement_ids'):
                issues.append('Missing/duplicate ID or unmapped test: ' + str(node))
            ids.add(node)
    if not material.get('reference_edits') and not material.get('reference_delete_files'):
        issues.append('No concrete production removal')
    retired_ids = set()
    for row in material.get('upstream_reclassifications', []):
        node = row.get('test_id')
        if (not node or node in retired_ids or not row.get('removed_requirement_ids')
                or not row.get('reason') or not row.get('assertion_evidence')):
            issues.append('Reclassification lacks a unique test, removed requirement, or actual assertion evidence')
        retired_ids.add(node)
    return issues


def original_preservation_audit(groups, before, after, retired):
    """Certify every frozen original ID, even when model prompts are sampled."""
    checks = {}
    for group, nodes in groups.items():
        rows = [{'id': node, 'before': before.get(node, 'MISSING'),
                 'after': after.get(node, 'MISSING'),
                 'expected_after': 'FAILED' if node in retired else 'PASSED'}
                for node in sorted(set(nodes))]
        violations = [row for row in rows
                      if row['before'] != 'PASSED' or row['after'] != row['expected_after']]
        checks[group] = {'required_count': len(rows),
                         'retained_passed': sum(row['after'] == 'PASSED' for row in rows),
                         'reclassified_failed': sum(row['id'] in retired and row['after'] == 'FAILED'
                                                   for row in rows),
                         'all_checked': True, 'passed': not violations,
                         'measured_rows_sha256': hashlib.sha256(json.dumps(
                             rows, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest(),
                         'violations': violations}
    return {'passed': all(check['passed'] for check in checks.values()),
            'groups': checks,
            'evidence': 'Every original ID checked against full on-disk baseline and round2-upstream statuses; no sampling in this audit. Reclassifications additionally require individual critical approval.'}


def execution_gate(material, results, p2p, baseline=None, original_tests=None):
    issues = material_issues(material)
    hashes, snapshots = {}, {}
    counts = {}
    for group, expected in [('legacy_p2f', ['PASSED', 'FAILED']), ('new_f2p', ['FAILED', 'PASSED']), ('p2p', ['PASSED', 'PASSED'])]:
        tests = material.get('groups', {}).get(group, {}).get('tests', [])
        good = 0
        for state, wanted in zip(['round1', 'round2'], expected):
            record = results.get(state + '-' + group, {})
            if not record.get('ok'):
                issues.append(state + '-' + group + ': worker error ' + record.get('error', 'missing record'))
            else:
                hashes[state + '-' + group] = record.get('test_sha256')
                snapshots.setdefault(state, []).append(record.get('source_sha256'))
            status = record.get('statuses', {})
            bad = {t['id']: status.get(t['id'], 'MISSING') for t in tests if status.get(t['id']) != wanted}
            if bad:
                issues.append({'run': state + '-' + group, 'expected': wanted, 'wrong': bad})
            # Any collection/build error is a defect, even if some selected tests ran.
            if record.get('native_infrastructure_errors') or any(v == 'ERROR' for v in status.values()):
                issues.append(state + '-' + group + ': native errors')
        for test in tests:
            if all(results.get(s + '-' + group, {}).get('statuses', {}).get(test['id']) == e
                   for s, e in zip(['round1', 'round2'], expected)):
                good += 1
        counts[group] = good
    if hashes and any(h != next(iter(hashes.values())) for h in hashes.values()):
        issues.append('Generated tests changed between states/groups')
    for state, values in snapshots.items():
        if any(v != values[0] for v in values):
            issues.append('Source snapshots differ across groups: ' + state)
    for label, audit in results.items():
        if not label.endswith('-default_audit'):
            continue
        if (not audit.get('ok') or audit.get('native_infrastructure_errors')
                or any(s == 'ERROR' for s in audit.get('statuses', {}).values())):
            issues.append(label + ': default wrapper audit has execution errors')
    after = results.get('round2-upstream', {})
    if not after.get('ok'):
        issues.append('Round2 upstream execution failed')
    if unwaived_native_error_ids(after) or after.get('native_infrastructure_errors'):
        issues.append('Round2 upstream has native infrastructure errors')
    original_hash = (baseline or {}).get('original_test_manifest_sha256')
    if original_hash and after.get('ok') and after.get('original_test_manifest_sha256') != original_hash:
        issues.append('Original upstream test source manifest changed')
    retired = {r['test_id'] for r in material.get('upstream_reclassifications', [])}
    wrong_p2p = {n: after.get('statuses', {}).get(n, 'MISSING') for n in p2p if n not in retired
                 if after.get('statuses', {}).get(n) != 'PASSED'}
    if wrong_p2p:
        issues.append({'original_p2p_regressions': wrong_p2p})
    for node in retired:
        if after.get('statuses', {}).get(node) != 'FAILED':
            issues.append('Reclassified original case must fail as a named test: ' + node)
        if baseline is not None and baseline.get('statuses', {}).get(node) != 'PASSED':
            issues.append('Reclassified original case did not pass on the completed baseline: ' + node)
    audit = None
    if original_tests is not None and baseline is not None:
        audit = original_preservation_audit(original_tests, baseline.get('statuses', {}),
                                            after.get('statuses', {}), retired)
        if not audit['passed']:
            issues.append({'original_preservation_violations': {
                group: check['violations'] for group, check in audit['groups'].items()
                if check['violations']}})
    return {'passed': not issues, 'issues': issues, 'counts': counts, 'runs': results,
            'original_preservation_audit': audit}


def measure_generated_groups(remote, attempt, material=None):
    # Use the same selectors as final grading. A union can accidentally supply
    # a prerequisite that an individual group omitted from its native selection.
    results = {}
    for state in ['round1', 'round2']:
        for group in ['legacy_p2f', 'new_f2p', 'p2p']:
            record = remote.execute('test', state, group, f'a{attempt}-{state}-{group}')
            results[state + '-' + group] = record
            if not record.get('ok') or record.get('native_infrastructure_errors'):
                # A setup/build failure already invalidates the attempt. Leave
                # later groups missing and repair; never imply they executed.
                return results
            if material is not None:
                wanted = ({'legacy_p2f': 'PASSED', 'new_f2p': 'FAILED', 'p2p': 'PASSED'}
                          if state == 'round1' else
                          {'legacy_p2f': 'FAILED', 'new_f2p': 'PASSED', 'p2p': 'PASSED'})[group]
                if any(record.get('statuses', {}).get(test['id']) != wanted
                       for test in material['groups'][group]['tests']):
                    # Repair an already-invalid candidate before spending more
                    # full workspace rebuilds. Later groups remain MISSING;
                    # execution_gate still requires all six actual runs.
                    return results
    return results


def generated_runs_ready_for_upstream(material, runs):
    """Spend the full original-suite audit only after native Flip probes work.

    This schedules work only; execution_gate still independently requires all
    source/test hashes, declared outcomes and the exhaustive original audit.
    """
    if any(not r.get('ok') or r.get('native_infrastructure_errors') for r in runs.values()):
        return False
    for group, expected in [('legacy_p2f', ['PASSED', 'FAILED']),
                            ('new_f2p', ['FAILED', 'PASSED']), ('p2p', ['PASSED', 'PASSED'])]:
        for state, wanted in zip(['round1', 'round2'], expected):
            record = runs.get(state + '-' + group, {})
            if not record.get('ok') or any(record.get('statuses', {}).get(t['id']) != wanted
                    for t in material['groups'][group]['tests']):
                return False
    return True


def verified_original_assertion_supplement(supplement_path, original_out, upstream_executed):
    """Bind extra original source only to an upstream run that actually happened."""
    supplement_path, original_out = Path(supplement_path), Path(original_out)
    if not upstream_executed or not supplement_path.exists():
        return []
    manifest = json.loads((original_out / 'original-test-sha256.json').read_text(encoding='utf-8'))
    verified = []
    for entry in json.loads(supplement_path.read_text(encoding='utf-8')):
        digest = hashlib.sha256(entry['content'].encode()).hexdigest()
        if digest != entry['content_sha256'] or manifest.get(entry['path']) != digest:
            raise ValueError('Original assertion supplement differs from executed frozen tests: ' + entry['path'])
        verified.append(entry)
    return verified


def review(job, remote, context, spec, material, baseline, status, max_quality_rounds=3,
           start_attempt=1):
    job = Path(job)
    p2p = context['original_tests']['p2p']
    if not 1 <= start_attempt <= max_quality_rounds:
        raise ValueError('Resume attempt must stay within the original quality budget')
    for attempt in range(start_attempt, max_quality_rounds + 1):
        status('checking_tests', attempt=attempt)
        step = job / f'attempt-{attempt}'
        step.mkdir(exist_ok=True)
        # Snapshot actual material for deterministic resume, not the repaired next attempt.
        if (step / 'material.json').exists():
            material = json.loads((step / 'material.json').read_text(encoding='utf-8'))
        else:
            save(step / 'material.json', material)
        remote.sync(material)
        runs = {}
        static = material_issues({**material, 'upstream_reclassifications': []})
        if not static:
            runs.update(measure_generated_groups(remote, attempt, material))
            if material.get('native_audits'):
                if context.get('kind', remote.request.get('kind')) != 'pro':
                    return {'status': 'rejected_test_quality', 'reason': 'Default-wrapper audits are Pro-only', 'attempts': attempt}
                for state in ['round1', 'round2']:
                    runs[state + '-default_audit'] = remote.execute('test', state, 'default_audit',
                                                                   f'a{attempt}-{state}-default_audit')
            upstream_executed = generated_runs_ready_for_upstream(material, runs)
            if upstream_executed:
                runs['round2-upstream'] = remote.execute('test', 'round2', 'upstream', f'a{attempt}-round2-upstream')
            else:
                runs['round2-upstream'] = {'ok': False,
                    'error': 'Not run: generated native transitions have not passed before the full original audit',
                    'statuses': {}}
            before = baseline['round1'].get('statuses', {})
            after = runs['round2-upstream'].get('statuses', {})
            original_out = job / 'execution' / f'a{attempt}-round2-upstream'
            assertion_path = original_out / 'failed-test-context.json'
            assertion_evidence = json.loads(assertion_path.read_text(encoding='utf-8')) if assertion_path.exists() else {}
            supplement_path=job/'original-assertion-source-supplement.json'
            verified = verified_original_assertion_supplement(supplement_path, original_out, upstream_executed)
            if verified:
                assertion_evidence['__verified_complete_original_files__']=verified
            failure_text = '\n'.join((original_out / name).read_text(encoding='utf-8', errors='replace')[-60000:]
                                     for name in ['stdout.txt', 'stderr.txt'] if (original_out / name).exists())
            known = set(p2p + context['original_tests']['f2p'] + context['original_tests'].get('completed_only', []))
            failures = {n: after.get(n, 'MISSING') for n in known
                        if runs['round2-upstream'].get('ok')
                        if before.get(n) == 'PASSED' and after.get(n) != 'PASSED'}
            material['upstream_reclassifications'] = []
            if failures:
                removal_ids = {r['id'] for r in spec['sections']['02_changes']['requirements']}
                classification = call(job, f'05b_upstream_classification_{attempt}', '''Classify actual original-test regressions against the ALREADY FROZEN removal requirements. You are only the classifier: every mapping is a measured proposal awaiting the subsequent independent critical review. Never state or imply that you, this call, or the current critical review has already approved a mapping; do not copy historical approval claims from input material. Do not add removal scope, change source/tests, or waive a specific required preservation feature. The user permits an original P2P assertion to become P2F only if that unchanged assertion directly requires the expressly retired capability. Read the real assertions and native failure evidence: names and labels alone are insufficient. Return {reclassifications:[{test_id,removed_requirement_ids:[string],reason,assertion_evidence}],unjustified_regressions:[{test_id,reason}]}. Include only measured PASSED->FAILED cases; missing/error/build/collection outcomes cannot qualify. Blanket preservation of all original IDs is superseded by user policy, but specific retained behavior is binding.''',
                    {'spec': spec, 'source': context, 'material': material, 'original_regressions': failures,
                     'allowed_removed_requirement_ids': sorted(removal_ids),
                     'before': baseline['round1'], 'after': runs['round2-upstream'],
                     'failed_test_source': assertion_evidence, 'native_failure_text': failure_text})
                material['upstream_reclassifications'] = [r for r in classification.get('reclassifications', [])
                    if r.get('test_id') in failures and after.get(r['test_id']) == 'FAILED'
                    and r.get('removed_requirement_ids') and set(r['removed_requirement_ids']) <= removal_ids
                    and r.get('assertion_evidence') and r.get('reason')]
            policy_path = Path(__file__).resolve().parents[1] / 'data/policy.json'
            spec['user_approved_upstream_policy'] = json.loads(policy_path.read_text(encoding='utf-8'))
            spec['sections']['02_changes']['measured_upstream_reclassifications'] = material['upstream_reclassifications']
            save(job / 'spec.json', spec)
        report = execution_gate(material, runs, p2p, baseline['round1'], context['original_tests'])
        report['generated_execution_protocol'] = (
            'Each generated group executes separately on each code state using its own native selectors. '
            'Each group checks only its declared named tests against its version-specific outcomes. '
            'Build/collection errors invalidate the entire shared execution.')
        if not static:
            report['upstream_assertion_evidence'] = assertion_evidence
        save(step / 'observations.json', report)
        review_context = {'source': context, 'spec': spec, 'material': material, 'observations': report,
                          'baseline_evidence': baseline}
        review_context['mandatory_formatting_receipts'] = {
            label: {name: json.loads(path.read_text(encoding='utf-8'))
                    for name in ['original-spotless.json', 'mandatory-spotless-check.json']
                    if (path := job / 'execution' / f'a{attempt}-{label}' / name).exists()}
            for label in runs}
        if not report['passed']:
            review_context['generated_execution_diagnostics'] = {
                label: {name: path.read_text(encoding='utf-8', errors='replace')[-8000:]
                        for name in ['original-spotless-apply.log',
                                     'mandatory-spotless-check-process.stdout.log',
                                     'mandatory-spotless-check-process.stderr.log',
                                     'milestone-rebuild.stderr.log', 'stderr.txt']
                        if (path := job / 'execution' / f'a{attempt}-{label}' / name).exists()}
                for label, record in runs.items() if not record.get('ok')}
            if context.get('native_adapter_contract'):
                # Named assertion failures still have ok=True. Provide their
                # actual traces to the bounded repair, not only transport errors.
                review_context['adapter_failure_evidence'] = {
                    label: {name: path.read_text(encoding='utf-8', errors='replace')[-16000:]
                            for name in ['stdout.txt', 'stderr.txt', 'setup.stdout.txt', 'setup.stderr.txt', 'transport.log']
                            if (path := job / 'execution' / f'a{attempt}-{label}' / name).exists()}
                    for label, record in runs.items()
                    if (not record.get('ok') or record.get('native_infrastructure_errors') or
                        any(s != 'PASSED' for s in record.get('statuses', {}).values()))}
                review_context['execution_scheduling_note'] = (
                    'Later groups may be deliberately unexecuted after an earlier mismatch; '
                    'MISSING is neither a product failure nor a successful transition. '
                    'Use actual earlier failure traces to repair the candidate. Full acceptance still needs all six runs.')
        quality = call(job, f'06_quality_{attempt}', '''You are a fresh independent test-quality reviewer. Check real assertions and native outcomes for meaningful distinct behavior, determinism, contradictions WITHIN each version, and setup/build/collection errors. Historical P2F and new F2P suites intentionally assert different versioned contracts. Check >=6 DISTINCT P2F scenarios, meaningful P2P and >=6 F2P. Immutable baseline cannot be changed. Check source/test patch boundaries and no runner bypasses. API labels alone do not prove coverage: flag obvious untested normative details now, especially fine-grained preservation/identity/default/error guarantees and impossible protocol promises. The subsequent critical call independently audits exhaustive bidirectional coverage. Return {passed:boolean,baseline_contract_conflict:boolean,issues:[string],repair_instructions:string}. You may pass only when observations.passed is true. A false baseline promise is baseline_contract_conflict; never repair immutable baseline to fit it.''', review_context)
        save(step / 'quality.json', quality)
        if quality.get('passed') is True and report['passed']:
            break
        if quality.get('baseline_contract_conflict'):
            return {'status': 'rejected_baseline_contract', 'reason': quality, 'attempts': attempt}
        if attempt == max_quality_rounds:
            return {'status': 'rejected_test_quality', 'reason': quality, 'execution_issues': report['issues'], 'attempts': attempt}
        administrative = job / 'qt-runtime-reassessment' / 'reason.json'
        if (administrative.exists() and json.loads(administrative.read_text(encoding='utf-8')).get(
                'new_candidate_generation_allowed') is False):
            return {'status': 'rejected_test_quality', 'reason': quality,
                    'execution_issues': report['issues'], 'attempts': attempt,
                    'frozen_material_reassessment': True,
                    'repair_prohibited_by': str(administrative)}
        next_snapshot = job / f'attempt-{attempt + 1}' / 'material.json'
        if next_snapshot.exists():
            # Resume the same bounded attempts after a trusted-runner repair.
            # Do not generate extra candidates from revised runtime evidence.
            material = json.loads(next_snapshot.read_text(encoding='utf-8'))
        else:
            material = call(job, f'07_repair_{attempt}', COMMON + '\nRepair material against the FROZEN spec and immutable baseline. Correct defective tests or offending reference edits; do not weaken assertions to match incorrect code. Return the COMPLETE material JSON, all paths, groups and files. Quality round budget: ' + str(max_quality_rounds) + '.\n' + MATERIAL,
                            {**review_context, 'quality_review': quality})
    save(job / 'material.json', material)
    save(job / 'observations.json', report)
    return finalize_review(job, context, spec, material, report, baseline, attempt, status)


def finalize_review(job, context, spec, material, report, baseline, attempt, status):
    """Complete the independent/spec-alignment gates without new test rounds."""
    job = Path(job)
    p2p = context['original_tests']['p2p']
    status('critical_review', attempt=attempt)
    critical_context = {'source': context, 'spec': spec, 'material': material,
                        'observations': report, 'baseline_evidence': baseline}
    critical = call(job, '08_critical', '''You are the independent critical model in a fresh API call. Read executable assertions and spec to verify coverage IN BOTH DIRECTIONS including API Contract, omissions and conflicts. Keep all core removal/addition and preservation requirements. May narrow an overbroad NON-CORE ancillary promise by revising ONLY corresponding spec portions, never erase core scope to manufacture acceptance. No test changes now. Original P2P cannot be retired. Original F2P tests can be retired ONLY if their assertions directly require the expressly removed capability. Check every other original test still passes and test labels correspond to actual assertions. Return {coverage_complete:boolean,conflicts:[string],uncovered_requirements:[{id,detail}],undeclared_tests:[string],core_requirement_missing:boolean,spec_revision:null OR complete_spec_object,coverage_map:[{requirement_id,test_ids,evidence}],retired_upstream_tests:[{test_id,reason}],verdict:string}. Historical and new suites assert different versions and are not a mutual contradiction.''', critical_context)
    save(job / 'critical_review.json', critical)
    critical_ok = critical.get('coverage_complete') is True
    final_conflicts = critical.get('conflicts', [])
    if ((not critical_ok or final_conflicts) and critical.get('spec_revision') is None
            and not critical.get('core_requirement_missing') and not critical.get('undeclared_tests')):
        revision = call(job, '08b_spec_revision', '''Revise ONLY exact ancillary spec portions identified by the critical reviewer as overbroad, incorrectly named, or unsupported. Keep ALL core deletion, addition and required P2P scope. No test or source changes. Do not replace executable evidence with an untested assurance. If a missing test covers core scope, return {revisable:false,reason:string,spec_revision:null}; otherwise return {revisable:true,changes:[{section,old_claim,new_claim,why_noncore}],spec_revision:complete_revised_four_section_spec}. This is the user's required spec-alignment step after a coverage gap; a later independent review must still certify full coverage and unchanged core scope.''',
                        {**critical_context, 'critical': critical})
        save(job / 'spec_revision_review.json', revision)
        if revision.get('revisable') is True:
            critical['spec_revision'] = revision.get('spec_revision')
    if critical.get('spec_revision') is not None:
        save(job / 'spec.before-critical.json', spec)
        spec = critical['spec_revision']
        save(job / 'spec.json', spec)
        recheck = call(job, '09_post_critical', '''Recheck revised spec against tests in both directions and original core scope. Do not modify anything. All four original sections and all core removal/addition/preservation scenarios must remain. Any remaining conflict or untested core behavior fails. Return {coverage_complete:boolean,core_scope_preserved:boolean,conflicts:[string],issues:[string]}.''',
                       {**critical_context, 'spec': spec, 'revised_spec': spec, 'critical': critical})
        save(job / 'post_critical.json', recheck)
        critical_ok = (recheck.get('coverage_complete') is True and recheck.get('core_scope_preserved') is True
                       and not recheck.get('conflicts') and not recheck.get('issues'))
        final_conflicts = recheck.get('conflicts', [])
    original_f2p = set(context['original_tests']['f2p'] + context['original_tests'].get('completed_only', []))
    retired = {r['test_id'] for r in critical.get('retired_upstream_tests', []) if r.get('reason')}
    declared = {r['test_id'] for r in material.get('upstream_reclassifications', [])}
    reclassification_ok = declared == retired
    after = report['runs']['round2-upstream'].get('statuses', {})
    unexplained = {n: after.get(n, 'MISSING') for n in original_f2p | set(p2p)
                   if after.get(n) != 'PASSED' and n not in retired}
    measured_retirements = {n for n in retired if baseline['round1'].get('statuses', {}).get(n) == 'PASSED'
                           and after.get(n) == 'FAILED'}
    ok = (critical_ok and not final_conflicts and not critical.get('core_requirement_missing')
          and not critical.get('undeclared_tests') and not unexplained and reclassification_ok
          and retired <= original_f2p | set(p2p) and retired == measured_retirements)
    result = {'status': 'validated' if ok else 'rejected_critical', 'counts': report['counts'], 'attempts': attempt,
            'unexplained_upstream': unexplained, 'retired_upstream': sorted(retired),
            'critical_independence': 'fresh API call; same gpt-6.1-sol model; no shared conversation state'}
    if ok:
        save(job / 'validated-review.json', result)
        validation_snapshot(job, create=True)
    return result
