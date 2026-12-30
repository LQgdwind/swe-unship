"""Native execution gates and bounded independent review for the full campaign."""
import json
import hashlib
import uuid
import time
from pathlib import Path
from .bulk_generate import call as model_call, COMMON, MATERIAL
from .bulk_worker import unwaived_native_error_ids
from .contract_candidate import ContractCandidateRejected


def call(job, name, instruction, context):
    from .repair_prompt_context import select_quality_source_files, select_classification_source_files, reference_semantic_review_images
    context=reference_semantic_review_images(job,context)
    if isinstance(context,dict) and context.get('semantic_review_image_reference_manifest'):
        name+='_image_refs_v1'
        instruction+='\nBINARY SCREENSHOT REFERENCES: Exact screenshot_base64/before_screenshot_base64 PNG/JPEG payloads are archived unchanged with encoded and decoded SHA256 in semantic_review_image_reference_manifest. This changes only the textual review representation, not native captures, DOM/context prose, assertions, source or actual semantic verdicts. Plain base64 was not rendered visual input. Do not claim a new pixel inspection; request a particular referenced artifact if its pixels are material to a finding. All acceptance gates remain mandatory.'
    context=select_classification_source_files(job,name,context)
    if isinstance(context,dict) and context.get('classification_only_source_selection'):
        name+='_whole_source_selection_v1'
        instruction+='\nCLASSIFICATION SOURCE SELECTION: Consult classification_only_source_selection. Only whole changed/referenced source files are supplied; omitted complete files are inventoried, not reviewed or waived. Actual failed assertion source and original public requirements remain complete. Insufficient evidence must be reported as an unjustified mapping; this proposal never replaces independent critical or complete release audits.'
    context=select_quality_source_files(job,name,context)
    if isinstance(context,dict) and len(json.dumps(context,ensure_ascii=False))>1500000:
        from .reference_completion_correction import compact_correction_diagnostics
        from .repair_prompt_context import (deduplicate_evidence_text,
            deduplicate_evidence_values,reference_serialized_diagnostic_duplicates)
        from copy import deepcopy
        context=deepcopy(context)
        # The source snapshot carries the same construction receipt separately
        # from supplemental evidence. Apply the identical labelled diagnostic
        # view; retain every source pre/postimage, executable control and result.
        for key in ['source','context']:
            section=context.get(key,{})
            if isinstance(section,dict) and section.get('reference_completion_correction'):
                section['reference_completion_correction']=compact_correction_diagnostics(section['reference_completion_correction'])
        context=deduplicate_evidence_text(deduplicate_evidence_values(
            reference_serialized_diagnostic_duplicates(context)))
        instruction+='\nLARGE EVIDENCE REPRESENTATION: evidence_text_ref and evidence_value_ref are exact paths to complete identical earlier values in THIS input; resolve recursively, including references encountered along the path. serialized_json_evidence_ref points to an exactly equal COMPLETE parsed diagnostic output. These references omit no assertion, source or event. Separately labelled reference construction log samples/JUnit summaries retain raw artifact hashes and do not establish a native pass or waive obligations. All source pre/postimages and control programs remain complete; native and release gates are unchanged.'
    if isinstance(context,dict) and context.get('quality_only_source_selection'):
        name+='_whole_source_selection_v1'
        instruction+='\nQUALITY SOURCE SELECTION: Consult quality_only_source_selection. Its inventoried whole generated data files are not supplied or reviewed by this call; request concrete needed paths if relevant. Every optimizer, assertion and fixture body remains complete. This source selection does not change mandatory full independent original assertion and release audits.'
    policy_path = Path(__file__).resolve().parents[1] / 'data/policy.json'
    policy = json.loads(policy_path.read_text(encoding='utf-8')) if policy_path.exists() else {}
    if policy.get('allow_upstream_p2p_to_p2f'):
        name += '_reclass_v1'
    if isinstance(context, dict) and context.get('current_material_test_identity') is not None:
        # New mechanical evidence or corrected prose must get its own retained
        # decision, not collide with a paid pre-attestation prompt on resume.
        identity = hashlib.sha256(json.dumps(context, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
        name += '_identity_v1_' + identity
        instruction += '''\nCURRENT GENERATED-BYTE IDENTITY: The trusted controller supplies
current_material_test_identity, mechanically comparing every current material.test_files UTF-8 hash with
each of the six actual native state/group records. Missing/mismatched identities fail closed. Matching
current-byte records are actual execution evidence even when authoring prose still says a test is pending;
such stale prose must be corrected as an ancillary documentary discrepancy, not misreported as absent
execution. A current identity match does not approve semantics, coverage, outcomes, original assertions,
or later publication/export gates. Never substitute old matching runs for a mismatched current body.'''
    instruction = instruction.replace('Original P2P cannot be retired.',
        'Original P2P may become P2F only under the user-approved explicit reclassification policy.')
    instruction += '''\nThe immutable baseline for this Flip comparison is the VERIFIED GOLD-COMPLETED SOURCE SNAPSHOT. Its Git HEAD may still name the original ancestry commit because gold is an uncommitted patch. Different source hashes between base and round1 are expected and NOT a baseline conflict; round1 hashes identify the actual completed baseline. Any wording confusing the ancestry SHA with the completed source identity is an ancillary provenance clarification, never grounds to modify baseline code.\nUser-approved reclassification policy supersedes blanket 'all original P2P' instructions: original assertions directly requiring an explicitly removed requirement may become P2F. Every mapping must be justified by actual unchanged assertions and measured PASSED->FAILED. All other original tests and specifically retained feature boundaries remain mandatory. No missing, error, collection or build outcome may be waived. The critical reviewer must explicitly approve every declared mapping.'''
    instruction+='''\nPRESERVATION SCOPE: Preserve every unretired official assertion and the genuine retirement-adjacent
boundaries. Added P2P scenarios must actually PASS on the completed before-state. Do not demand new exhaustive
tests or restate every unrelated original feature as a new explicit Flip preservation promise. An ancillary
promise added by construction for an unrelated, previously untested feature can be removed from the Flip spec
without changing the ORIGINAL task or declaring a violation of its original contract permissible. Keep original
instructions and assertions intact, meaningful >=3 P2P, and all core deletion/new behavior. Distinguish this
scope correction from waiving a failed official assertion or removing a genuine core preservation boundary.'''
    instruction+='''\nCONTROLLER STAGE ORDER: This call executes before release publication and exported no-op/oracle
smoke tests. Those subsequent gates remain mandatory and the controller must withhold release until they
actually pass. Their absence at this earlier stage is pending work, not an executable spec/test defect or
missing functional coverage. Likewise, the quality budget is AT MOST three correction attempts, not a
requirement for three passing reviews of identical artifacts. Evaluate the actual current assertions and
executed evidence; do not fabricate future receipts or demand that a model author run later controller stages.
Missing evidence of a native execution that SHOULD already have occurred, such as current phase-effective
assertion identity or an actual negative-control requirement, remains a real issue and must be reported.'''
    instruction+='''
APPROVAL PROVENANCE WRITING: In explanatory current-status spec/notes, refer to the supplied
controller_assertion_approval receipt and its matching policy/canonical/phase-effective identities by field
reference. Do not hardcode a current approval-artifact hash or policy digest into prose: exact approval is
bound to the proposed spec, so rewriting the prose can legitimately produce a new receipt artifact. Preserve
all executable policy fields, exact canonical/effective source identity bindings and original source hashes.
Historical literal receipt identifiers may remain only when explicitly labeled historical, never as the
current approval authority. This is a provenance-writing rule, not permission to bypass fresh exact approval,
native attestation, independent critical, or any release gate.'''
    return model_call(job, name, instruction, context)


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # A long logical call filename still needs an atomic write on Windows;
    # appending a UUID to that name can exceed MAX_PATH before replacement.
    temporary = path.with_name('.write-' + uuid.uuid4().hex + '.tmp')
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


def current_material_test_identity(material, results):
    """Bind all six native executions to the exact current generated UTF-8 bytes."""
    expected = {}
    issues = []
    files = material.get('test_files')
    if not isinstance(files, dict) or not files:
        issues.append('Current generated test-file identity is absent')
    else:
        for path, body in files.items():
            if not isinstance(path, str) or not isinstance(body, str):
                issues.append('Current generated test-file identity has a non-text path or body')
                continue
            expected[path] = hashlib.sha256(body.encode('utf-8')).hexdigest()
    runs = {}
    for state in ['round1', 'round2']:
        for group in ['legacy_p2f', 'new_f2p', 'p2p']:
            label = state + '-' + group
            record = results.get(label, {})
            observed = record.get('test_sha256')
            if not isinstance(observed, dict):
                observed = {}
            missing = sorted(path for path in expected if path not in observed)
            mismatched = {path: dict(expected=digest, actual=observed[path])
                          for path, digest in expected.items()
                          if path in observed and observed[path] != digest}
            valid = bool(expected) and record.get('ok') is True and not missing and not mismatched
            runs[label] = dict(passed=valid, current_file_count=len(expected),
                               missing=missing, mismatched=mismatched,
                               native_record_ok=record.get('ok') is True)
            if not valid:
                issues.append(dict(current_material_test_identity=label,
                                   missing=missing, mismatched=mismatched,
                                   native_record_ok=record.get('ok') is True))
    return dict(passed=not issues, encoding='utf-8',
                expected_test_sha256=expected, runs=runs, issues=issues,
                evidence='Each actual native record is compared with the current material.test_files bytes; '
                         'matching old runs alone or stale prose cannot establish current execution.')


def execution_gate(material, results, p2p, baseline=None, original_tests=None):
    issues = material_issues(material)
    identity = current_material_test_identity(material, results)
    issues.extend(identity['issues'])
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
            'current_material_test_identity': identity,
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


def assertion_approval_evidence(job,material):
    """Expose the real controller decision without allowing material to invent it."""
    if not material.get('assertion_repairs'):
        return dict(required=False,present=False,reason='no_assertion_repairs',
            evidence='No evaluation-copy assertion correction is requested; an approval receipt and '
                     'phase-effective correction attestation are not applicable. Actual unchanged '
                     'canonical manifests and every native outcome remain mandatory.')
    from .e2e_worker import assertion_policy_hash
    path=Path(job)/'assertion-repair-approval.json'
    if not path.exists():return dict(required=True,present=False)
    receipt=json.loads(path.read_text(encoding='utf-8'))
    return dict(required=True,present=True,artifact_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        matches_current_policy=receipt.get('policy_sha256')==assertion_policy_hash(material['assertion_repairs']),
        receipt=receipt)


def semantic_policy_activation_evidence(job):
    """Expose real candidate/export policy fields, without claiming activation."""
    from .module_semantics_review import requires_module_semantics
    from .pest_semantics_review import requires_pest_semantics
    from .mongita_boundary_semantics_review import requires_mongita_boundary_semantics
    from .invoke_call_semantics_review import requires_invoke_call_semantics
    from .new_bench_export import export_paths
    from .actionlint_diagnostic_semantics_review import requires_actionlint_diagnostic_semantics
    from .mobly_barrier_semantics_review import requires_mobly_barrier_semantics
    job=Path(job)
    predicates={'module_semantics_review':requires_module_semantics,
                'pest_semantics_review':requires_pest_semantics,
                'invoke_call_semantics_review':requires_invoke_call_semantics,
                'mobly_barrier_semantics_review':requires_mobly_barrier_semantics,
                'actionlint_diagnostic_semantics_review':requires_actionlint_diagnostic_semantics,
                'mongita_boundary_semantics_review':requires_mongita_boundary_semantics,
                # Match enforce_original_typecheck's actual entry condition.
                # An invalid nonempty value enters and is rejected, never
                # silently treated as a disabled policy.
                'original_typecheck_gate':lambda body:bool(body.get('original_typecheck_gate'))}
    def inspect(path):
        if not path.exists():return dict(path=str(path),present=False)
        raw=path.read_bytes();body=json.loads(raw)
        return dict(path=str(path),present=True,material_sha256=hashlib.sha256(raw).hexdigest(),
            fields={key:dict(present=key in body,value=body.get(key),
                            enabled_by_actual_predicate=predicate(body))
                    for key,predicate in predicates.items()})
    current=inspect(job/'material.json')
    _,target,_=export_paths(job)
    exported=inspect(target/'evaluator/material.json')
    binding=dict(current_candidate=current,existing_export=exported,
        existing_export_is_not_assumed_current=True,
        export_transformation='Only reference_edits/reference_create_files/reference_delete_files are cleared; policy fields are copied unchanged.')
    if current['present']:
        body=json.loads((job/'material.json').read_bytes())
        hidden={**body,'reference_edits':[],'reference_create_files':{},'reference_delete_files':[]}
        binding['projected_export_material_semantic_sha256']=hashlib.sha256(
            json.dumps(hidden,sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest()
        if exported['present']:
            actual=json.loads((target/'evaluator/material.json').read_bytes())
            binding['existing_export_matches_current_projection']=actual==hidden
            binding['policy_fields_match_current_candidate']=current['fields']==exported['fields']
    return binding


def supplemental_contract_evidence(job,source_context=None):
    """Read real task-specific investigations; they are evidence, not acceptance."""
    marker=Path(job)/'contract-audit-source.json'
    if not marker.exists():return {}
    folder=Path(json.loads(marker.read_text(encoding='utf-8'))['audit_folder'])
    from .reference_completion_correction import correction_evidence
    names=['baseline-contract-diagnosis-v1.json','evaluator-correction-proposal-v1.json',
        'controller-evaluation-scope-v1.json','go-probe-prerequisite-controls-v1.json',
        'original-stream-contract-native-diagnostics-v1.json',
        'private-helper-independent-native-control-v1.json',
        'retained-registry-native-controls-v1.json','native-protocol-control-evidence-v1.json',
        'offline-setup-native-controls-v1.json','retained-native-fixture-evidence-v1.json']
    if Path(job).name=='e2e-pysmt':
        names+=['cnf-complexity-source-review-v1.json','serializer-string-assertion-proposal-v1.json',
            'cnf-serializer-native-diagnostics-v1.json','cnf-serializer-repair-recommendation-v1.json',
            'approval-disagreement-context-v1.json','rejection-probe-mutant-diagnostic-v5.json','rejection-probe-mutant-diagnostic-v6.json','rejection-probe-mutant-diagnostic-v7.json','pysmt-hr-semantic-native-controls-v1.json','unicode-encoding-scope-resolution-v1.json','cnf-generated-iterative-search-native-controls-v1.json',
            'cnf-negative-projection-native-controls-v1.json']
        names+=['pysmt-cnf-semantic-policy-implementation-v1.json','pysmt-cnf-semantic-native-controls-v1.json',
            'cnf-auxiliary-search-native-controls-v1.json','source-inventory-layout-controls.json',
            'output-observation-adapter-clarification-v1.json','source-encoding-layout-controls-v1.json',
            'unrestricted-file-inventory-native-controls-v1.json',
            'nonterminal-checksat-actual-native-controls-v1.json',
            'pysmt-bound-substitution-and-child-order-native-controls-v1.json',
            'pysmt-bound-substitution-and-order-approved-native-control-v1.json',
            'pysmt-default-dag-sharing-native-controls-v1.json',
            'pysmt-dag-comments-actual-native-controls-v1.json']
    if Path(job).name=='e2e-mongita':
        names+=['mongita-boundary-semantic-policy-implementation-v1.json','mongita-boundary-semantic-native-controls-v1.json','mongita-exact19-preapproval-native-controls-v1.json',
            'mongita-unrestricted-layout-native-control-v1.json',
            'mongita-current-controller-reference-source-review-v1.json',
            'mongita-copy-and-count-positive-native-control-v1.json',
            'mongita-update-one-multiple-match-native-control-v1.json']
    if Path(job).name=='e2e-apscheduler':
        names+=['preservation-scope-clarification-v1.json',
            'preservation-scope-spec-proposal-v1.json','numeric-weekday-native-diagnostic-v1.json',
            'task-identity-optional-api-diagnostic-v1.json','offline-setup-native-controls-v1.json',
            'offline-setup-correction-policy-v1.json','offline-setup-exactly-once-native-v2.json',
            'git-preparation-before-setup-native-controls-v1.json',
            'scheduled-error-actual-native-control-v1.json']
    if Path(job).name=='e2e-dnspython':
        names+=['actual-infrastructure-negative-controls-v1.json',
            'optional-source-symlink-native-controls-v1.json',
            'dnspython-bytes-return-actual-native-controls-v1.json',
            'dnspython-txt-separator-actual-native-controls-v1.json']
    if Path(job).name=='deepswe-actionlint-action-pinning-lint':
        names+=['public-config-attribution-native-controls-v1.json',
            'public-boundary-native-controls-v1.json',
            'actionlint-diagnostic-semantic-policy-implementation-v1.json',
            'actionlint-diagnostic-semantic-native-controls-v1.json',
            'actionlint-location-meaning-actual-native-controls-v2.json']
    if Path(job).name=='e2e-cement':
        names+=['offline-setup-redis-native-controls-v1.json',
            'baseline-adjudication/controller-environment-native-controls-v1.json',
            'baseline-adjudication/controller-environment-native-controls-v2.json',
            'baseline-adjudication/json-yaml-environment-scope-v1.json']
    if Path(job).name=='e2e-packcc':
        names+=['baseline-adjudication/closed-comment-independent-native-evidence-v1.json',
                'absolute-controller-path-native-controls-v1.json']
    if Path(job).name=='e2e-invoke':
        names+=['invoke-f1-actual-native-controls-v1.json']
    if Path(job).name=='e2e-openapi_python_client':
        names+=['generated-diagnostic-selector-native-controls-v1.json']
    if Path(job).name=='e2e-canvas_editor':
        names+=['controller-fresh-report-evidence-v1.json',
            'bold-html-variable-name-native-v1.json',
            'canvas-dom-source-and-standard-evidence-v1.json',
            'innertext-fixture-and-full-list-native-v1.json',
            'native-chromium-resource-evidence-v1.json',
            'independent-search-coordinate-native-controls-v1.json',
            'canvas-phase-observation-native-controls-v1.json']
    if Path(job).name=='sweeper-137':
        names+=['actual-disposable-ui-counterexample-controls-v1.json']
    if Path(job).name=='sweeper-185':
        names+=['actual-ui-product-variant-controls-v1.json']
    if Path(job).name=='deepswe-narwhals-rolling-window-suite':
        names+=['cleanup-source-policy-implementation-v1.json']
    if Path(job).name=='deepswe-abs-stepped-slices':
        names+=['baseline-adjudication/abs-slice-nested-native-controls-v1.json']
    if Path(job).name=='deepswe-abs-module-cache-flags':
        names+=['baseline-adjudication/module-semantic-policy-implementation-v1.json',
            'baseline-adjudication/module-semantic-native-controls-v1.json',
            'baseline-adjudication/repl-capture-public-write-path-native-v1.json']
    if Path(job).name=='deepswe-vulture-persistent-analysis-cache':
        names+=['baseline-adjudication/empty-checksum-certification-scope-v1.json',
            'baseline-adjudication/interruption-fixture-native-controls-v1.json']
    if Path(job).name=='deepswe-pest-character-class-coalescing':
        names+=['baseline-adjudication/pest-semantic-policy-implementation-v1.json',
            'baseline-adjudication/pest-semantic-native-controls-v1.json',
            'baseline-adjudication/pest-prerequisite-native-controls-v1.json',
            'baseline-adjudication/pest-completion-receipt-native-controls-v1.json',
            'baseline-adjudication/pest-embedded-unit-native-controls-v1.json',
            'baseline-adjudication/pest-caller-stale-native-controls-v1.json']
    if Path(job).name=='deepswe-anko-default-function-arguments':
        names+=['baseline-adjudication/anko-actual-continuation-protocol-v1.json',
            'baseline-adjudication/anko-repaired-checker-native-controls-v1.json']
    if Path(job).name=='deepswe-go-git-worktree-merge-conflicts':
        names+=['baseline-adjudication/go-git-nested-native-controls-v1.json',
            'baseline-adjudication/go-git-actual-accounting-receipt-v1.json']
    if Path(job).name=='e2e-dnspython':
        names+=['optional-source-symlink-native-controls-v1.json']
    evidence={name:json.loads((folder/name).read_text(encoding='utf-8')) for name in names if (folder/name).exists()}
    # A real shared controller control is evidence about deployment/capture,
    # never a Formulaic-specific production promise or an acceptance verdict.
    shared_probe_control=folder.parent/'e2e-formulaic/readonly-generated-probe-native-controls-v1.json'
    if shared_probe_control.exists():
        evidence['shared_readonly_generated_probe_controller_native_controls']=dict(
            source_path=str(shared_probe_control),
            artifact_sha256=hashlib.sha256(shared_probe_control.read_bytes()).hexdigest(),
            receipt=json.loads(shared_probe_control.read_text(encoding='utf-8')),
            scope='Actual shared controller readonly deployment, source preservation, canonical identity and import classification controls; not a task production requirement and not current-task acceptance.')
    shared_upstream_control=folder.parent/'deepswe-tengo-destructuring-bindings/canonical-upstream-assertion-native-controls-v1.json'
    if shared_upstream_control.exists():
        evidence['shared_canonical_upstream_assertion_controller_native_controls']=dict(
            source_path=str(shared_upstream_control),artifact_sha256=hashlib.sha256(shared_upstream_control.read_bytes()).hexdigest(),
            receipt=json.loads(shared_upstream_control.read_text(encoding='utf-8')),
            scope='Actual independent-original prepared standalone test-byte manifest and execution/tamper controls, including no-repair scoring. This is shared controller evidence, not current-task acceptance or proof of embedded-unit semantics.')
    if Path(job).name in {'deepswe-abs-module-cache-flags','deepswe-pest-character-class-coalescing',
                          'deepswe-dynamodb-toolbox-lazy-recursive-schemas','deepswe-mobly-grouped-test-barriers',
                          'deepswe-actionlint-action-pinning-lint','e2e-invoke'}:
        evidence['actual_semantic_policy_material_activation']=semantic_policy_activation_evidence(job)
    if Path(job).name=='deepswe-dynamodb-toolbox-lazy-recursive-schemas':
        evidence['actual_original_typecheck_controller_sources']={name:
            (Path(__file__).parent/name).read_text(encoding='utf8') for name in
            ['deepswe_worker.py','deepswe_remote.py','new_bench_export.py']}
    if Path(job).name in {'deepswe-optique-conditional-option-dependencies','deepswe-koota-deferred-mutation-buffer'}:
        material_path=Path(job)/'material.json'
        if material_path.exists():
            from .native_protocol_evidence import retained_protocol_evidence
            evidence['actual_current_native_protocol_receipts']=retained_protocol_evidence(
                job,json.loads(material_path.read_text(encoding='utf-8')))
    correction=correction_evidence(job)
    if correction:
        evidence['versioned_reference_completion_correction']=correction
        evidence['reference_identity_rule']='Historical official completion remains archived unchanged. The current comparison uses an independently approved separately versioned corrected completion for the proven ORIGINAL obligation. First-round original instruction/start image and all old scores stay unchanged; never waive the original requirement or attribute the correction to the historical gold image. Solver scoring never patches solver code.'
    if Path(job).name=='deepswe-abs-module-cache-flags':
        evidence['actual_module_semantic_controller_source']=(Path(__file__).parent/'module_semantics_review.py').read_text(encoding='utf-8')
    if Path(job).name=='e2e-packcc':
        evidence['actual_absolute_controller_runtime_sources']={name:
            (Path(__file__).parent.parent/name).read_text(encoding='utf8') for name in
            ['sweflip/new_bench_remote.py','sweflip/deepswe_remote.py','scripts/grade_new_bench.py','sweflip/new_bench_trial.py']}
        evidence['absolute_controller_runtime_control_scope']='The actual disposable candidate PATH python3 wrapper intercepted old worker startup and falsely returned all PASSED. The new entry resolves Python in the immutable original image and launches /bin/bash plus its absolute Python path: the same invalid PackCC implementation executes and fails with exit73, while an ordinary product CLI on candidate PATH remains usable. This proves only the concrete PATH startup interception is blocked; no arbitrary root process or absolute interpreter replacement sandbox theorem is claimed. No current task acceptance follows.'
    if Path(job).name=='deepswe-pest-character-class-coalescing':
        evidence['actual_pest_semantic_controller_source']=(Path(__file__).parent/'pest_semantics_review.py').read_text(encoding='utf-8')
        evidence['actual_pest_native_scoring_caller_sources']={name:
            dict(source=(Path(__file__).parent/name).read_text(encoding='utf-8'),
                sha256=hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest())
            for name in ['deepswe_worker.py','deepswe_remote.py','bulk_review.py','new_bench_export.py','e2e_worker.py']}
        evidence['pest_caller_scope']='The literal active controller sources establish native individual status extraction, agreement of the frozen binary reward with raw statuses before exact retirement filtering, original-preservation audit, explicit five-ID filtering, actual pair semantic obligations and exported final_expected. The stale-artifact native receipt exercises the actual cleanup and unchanged frozen driver under injected stale success and actual failed cargo execution. No new task requirement or acceptance is inferred.'
    if Path(job).name=='deepswe-go-git-worktree-merge-conflicts':
        evidence['actual_aggregate_accounting_controller_source']=(Path(__file__).parent/'deepswe_worker.py').read_text(encoding='utf-8')
        rows=[]
        for receipt_path in sorted((Path(job)/'execution').glob('a*-round2-upstream/reviewed-subcase-accounting.json')):
            result_path=receipt_path.parent/'result.json'
            if not result_path.exists():continue
            result=json.loads(result_path.read_text(encoding='utf-8'))
            if not result.get('ok') or result.get('native_infrastructure_errors'):continue
            rows.append(dict(source_path=str(receipt_path),artifact_sha256=hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
                actual_receipt=json.loads(receipt_path.read_text(encoding='utf-8')),
                actual_executed_assertion_attestation=result.get('executed_assertion_attestation'),
                actual_native_original_manifest=result.get('original_test_manifest_sha256'),
                actual_result_statuses=result.get('statuses')))
        evidence['actual_source_verified_aggregate_accounting_receipts']=rows
    if Path(job).name=='e2e-pysmt':
        evidence['actual_pysmt_cnf_semantic_controller_source']=(Path(__file__).parent/'pysmt_cnf_semantics_review.py').read_text(encoding='utf-8')
    if Path(job).name=='e2e-mongita':
        evidence['actual_mongita_boundary_semantic_controller_source']=(Path(__file__).parent/'mongita_boundary_semantics_review.py').read_text(encoding='utf-8')
    if Path(job).name=='deepswe-actionlint-action-pinning-lint':
        evidence['actual_actionlint_diagnostic_semantic_controller_source']=(Path(__file__).parent/'actionlint_diagnostic_semantics_review.py').read_text(encoding='utf-8')
        evidence['actual_actionlint_trusted_diagnostic_capture_source']=(Path(__file__).parent/'capture_plugin.py').read_text(encoding='utf-8')
    if Path(job).name=='e2e-beaker':
        evidence['actual_beaker_hmac_semantic_controller_source']=(Path(__file__).parent/'beaker_hmac_semantics_review.py').read_text(encoding='utf-8')
    if Path(job).name=='e2e-invoke':
        evidence['actual_invoke_call_semantic_controller_source']=(Path(__file__).parent/'invoke_call_semantics_review.py').read_text(encoding='utf-8')
        for name in ['invoke-call-semantic-policy-implementation-v1.json','invoke-call-semantic-native-controls-v1.json','invoke-call-semantic-native-controls-v2.json']:
            if (folder/name).exists():evidence[name]=json.loads((folder/name).read_text(encoding='utf-8'))
    if Path(job).name=='deepswe-mobly-grouped-test-barriers':
        evidence['actual_mobly_barrier_semantic_controller_source']=(Path(__file__).parent/'mobly_barrier_semantics_review.py').read_text(encoding='utf-8')
        for name in ['baseline-adjudication/mobly-barrier-semantic-policy-implementation-v1.json',
                     'baseline-adjudication/mobly-barrier-semantic-native-controls-v1.json',
                     'baseline-adjudication/mobly-solver-phase-native-controls-v1.json']:
            if (folder/name).exists():evidence[name]=json.loads((folder/name).read_text(encoding='utf-8'))
    if Path(job).name=='e2e-openapi_python_client':
        evidence['actual_openapi_unknown_semantic_controller_source']=(Path(__file__).parent/'openapi_unknown_semantics_review.py').read_text(encoding='utf-8')
        for name in ['beaker-hmac-semantic-policy-implementation-v1.json','beaker-hmac-semantic-native-controls-v1.json']:
            if (folder/name).exists():evidence[name]=json.loads((folder/name).read_text(encoding='utf-8'))
    if Path(job).name=='e2e-pysmt' and 'cnf-complexity-source-review-v1.json' in evidence:
        from .pysmt_contract_evidence import reviewed_source_supplement,reference_identical_reviewed_source
        source=reviewed_source_supplement(folder,evidence['cnf-complexity-source-review-v1.json'])
        if source and source_context is not None:
            source=reference_identical_reviewed_source(source,source_context)
        if source:evidence['cnf-reviewed-completed-source']=source
    if Path(job).name=='e2e-feral':
        from .artifact_contract_evidence import verified_historical_feral_evidence
        evidence['verified_historical_artifact_reviews']=verified_historical_feral_evidence(Path(job))
    if Path(job).name=='deepswe-narwhals-rolling-window-suite':
        root=Path(__file__).resolve().parents[1]
        native_layout=folder/'cleanup-source-layout-native-controls-v1.json'
        if native_layout.exists():evidence['actual_cleanup_source_layout_controls']=json.loads(native_layout.read_text(encoding='utf8'))
        evidence['actual_cleanup_controller_code']={name:(root/name).read_text(encoding='utf-8')
            for name in ['sweflip/source_cleanup_review.py','scripts/grade_new_bench.py',
                'sweflip/new_bench_trial.py','scripts/smoke_new_bench_export.py']}
        receipt=Path(job)/'source-cleanup-review.json'
        if receipt.exists():evidence['current_source_cleanup_receipt']=json.loads(receipt.read_text(encoding='utf-8'))
    return evidence


def earlier_quality_findings(job,through_attempt):
    """Paid call records survive when a resumed review replaces quality.json."""
    findings=[]
    for attempt in range(1,through_attempt+1):
        paths=[Path(job)/f'attempt-{attempt}'/'quality.json']
        paths+=sorted((Path(job)/'calls').glob(f'06_quality_{attempt}*.json'))
        seen=set()
        for path in paths:
            if not path.exists():continue
            result=json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(result,dict) or not result.get('issues'):continue
            identity=hashlib.sha256(json.dumps(result,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            if identity in seen:continue
            seen.add(identity);findings.append(dict(attempt=attempt,artifact=str(path),quality=result))
    return findings


def repair_quality_candidate(job,attempt,context,spec,material,review_context,quality,max_quality_rounds):
    """Joint spec/evaluator repairs are restricted to the authorized repaired release."""
    job=Path(job);next_step=job/f'attempt-{attempt+1}'
    if not 1<=attempt<max_quality_rounds:
        raise ValueError('Repair cannot extend the existing quality-round budget')
    if (next_step/'material.json').exists():
        next_material=json.loads((next_step/'material.json').read_text(encoding='utf-8'))
        next_spec=json.loads((next_step/'spec.json').read_text(encoding='utf-8')) if (next_step/'spec.json').exists() else spec
        return next_spec,next_material
    if (job/'rejection-rework-authority.json').exists():
        from .round_revision_rework import repair_quality
        return repair_quality(job,attempt,context,spec,material,review_context,quality,call,save)
    if not (job/'contract-audit-source.json').exists():
        from .subdag_quality_repair import applicable, repair as repair_subdag
        if applicable(context):
            return repair_subdag(job,attempt,context,spec,material,review_context,quality,call,save)
        next_material=call(job,f'07_repair_{attempt}',COMMON+'\nRepair material against the FROZEN spec and immutable baseline. Correct defective tests or offending reference edits; do not weaken assertions to match incorrect code. Return the COMPLETE material JSON, all paths, groups and files. Quality round budget: '+str(max_quality_rounds)+'.\n'+MATERIAL,
            {**review_context,'quality_review':quality})
        return spec,next_material
    from .contract_edits import EDIT_PROTOCOL,apply_contract_edits
    result=call(job,f'07_contract_repair_{attempt}',COMMON+'\n'+EDIT_PROTOCOL+'''\nApply the supplied concrete failed-validation
findings to this LATEST candidate. Return {spec:complete_spec,material:complete_material,
resolutions:[{issue,target,path_or_section,change,verification}],unresolved:[string],pending_validation:[string]}.
For a test defect fix executable evaluation. For an unsupported NON-CORE ancillary spec promise, correct
that exact promise using the original task/proven BASE source as authority. Do not freeze known bad prose.
Preserve every genuine original obligation and core retirement; never add gold-only requirements or reveal
test details in public prose. A baseline_contract_conflict label alone does not distinguish an overstrict
fixture from a genuine original baseline bug: use actual trace/source evidence, do not assume either.
Never edit immutable baseline production or frozen original artifacts. Exact authorized assertion_repairs
on evaluation copies still need controller approval. Do not invent approval records or controller stages.

Use pending_validation for every authorized future controller step: exact assertion approval of this proposed
candidate, native runs/attestations, independent critical, public alignment, export and no-op/oracle checks.
A proposed exact correction can be complete even while these later checks have not run. Example:
"unresolved":[], "pending_validation":["Controller must approve the proposed exact assertion repairs",
"Execute both native states, independent critical and exported no-op/oracle gates"].
Use unresolved ONLY for an actual defect that remains in the proposed spec/test/source/accounting, an
unsupported required assumption, a genuine unfixable original conflict, or specific evidence missing NOW
that prevents writing an honest correction. Never invent receipts or suppress such real defects. Do not
repeat later controller checks as unresolved merely because this is an authoring call. pending_validation
is recorded with the proposal and does not grant acceptance or bypass any mandatory gate.

Existing controller approval evidence is supplied separately; material.approval_records is not authority.
Do not repeatedly alter tests to address missing controller evidence: report the precise missing artifact.
Keep all four structured spec sections and requirement IDs, preserve already correct fixes, and map EVERY
quality issue to an actual change or unresolved. Genuine baseline violations that cannot honestly be fixed
through spec/evaluator correction must remain unresolved. Independent final scope/coverage/publication and
no-op/oracle gates remain mandatory. This uses the NEXT round of the existing three-round budget.
COMPLETE MATERIAL SCHEMA:\n'''+MATERIAL,
        {**review_context,'quality_review':quality,
            'original_source_authority':{'source_context_field':'source',
                'original_task':context.get('original_task'),
                'note':'The complete source authority is already supplied once in source; do not infer missing evidence from this nonduplicating reference.'}})
    save(job/f'attempt-{attempt}'/'repair-response.json',result)
    try:
        result=apply_contract_edits(spec,material,result)
    except ContractCandidateRejected as error:
        save(job/f'attempt-{attempt}'/'controller-edit-rejection.json',dict(error=str(error),
            proposal_artifact='repair-response.json',base_artifacts=['spec.json','material.json'],
            candidate_applied=False,acceptance_granted=False))
        raise
    save(job/f'attempt-{attempt}'/'resolved-repair-response.json',result)
    if result.get('unresolved'):
        supplement=review_context.get('supplemental_contract_evidence',{})
        routing_name=f'07_contract_routing_{attempt}'
        if supplement:
            # Retain paid decisions; materially new controller evidence requires
            # an independent entry review of the same next-round candidate.
            identity=hashlib.sha256(json.dumps(supplement,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
            routing_name+='_evidence_'+identity
        routing=call(job,routing_name, '''Determine whether this exact proposed correction may ENTER
the NEXT native quality round, not whether it has passed. Return {can_enter_validation:boolean,
semantic_blockers:[string],pending_validation:[string],nonblocking_notes:[string]}.
Separate an actual remaining contract defect from an honest statement that controller assertion approval,
native runs, independent critical or publication checks still need to execute. Those mandatory future stages
are pending validation, not semantic blockers. Inspect the actual complete proposed artifacts and previous
quality findings; a promise to fix a still-broken test is not a correction. False preserved promises, core
scope loss, unsupported fixture assumptions and genuine unresolved original assertion conflicts must block.
Do not edit anything or claim approval. Set can_enter_validation only with no semantic blockers.
The controller will run every normal gate within the SAME candidate's remaining three-round budget.''',
            dict(proposed_candidate=result,prior_quality=quality,source=context,
                controller_assertion_approval=review_context.get('controller_assertion_approval',{}),
                current_scoring=review_context.get('scoring_evidence',{}),
                supplemental_contract_evidence=supplement))
        save(job/f'attempt-{attempt}'/'repair-routing.json',routing)
        if routing.get('can_enter_validation') is not True or routing.get('semantic_blockers'):
            return None,None
    next_spec,next_material=result.get('spec'),result.get('material')
    if not isinstance(next_spec,dict) or not isinstance(next_material,dict):
        raise ContractCandidateRejected('Joint contract repair lacks structured spec/material')
    from scripts.post71_contract_campaign import repair_spec_structure_issues
    issues=repair_spec_structure_issues(next_spec)
    if issues:raise ContractCandidateRejected('Joint contract repair returned malformed spec: '+str(issues))
    save(next_step/'spec.json',next_spec);save(next_step/'material.json',next_material)
    save(job/'spec.json',next_spec);save(job/'material.json',next_material)
    return next_spec,next_material


def require_canonical_upstream_controller(record, step, label):
    """Retain the current quality attempt when an old sync omitted new metadata."""
    if not record or record.get('ok'):
        return
    detail='\n'.join(str(record.get(key,'')) for key in ['error','traceback'])
    metadata_missing=('Missing independent original-image upstream assertion manifest' in detail
        or ('canonical-upstream-before-execution.json' in detail and
            ('No such file or directory' in detail or 'FileNotFoundError' in detail)))
    if metadata_missing:
        save(Path(step)/'canonical-controller-infrastructure-retry.json',dict(
            run=label,record=record,quality_attempt_consumed=False,
            recovery='Fresh process sync and resume this unchanged candidate and current attempt; retain all prior paid decisions.'))
        raise RuntimeError('Canonical upstream controller metadata is missing; fresh sync/resume is required without consuming a quality attempt: '+label)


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
        if (step/'spec.json').exists():
            spec=json.loads((step/'spec.json').read_text(encoding='utf-8'))
        else:save(step/'spec.json',spec)
        save(job/'spec.json',spec)
        sync_issue=None
        try:remote.sync(material)
        except ValueError as error:
            from .assertion_repairs import AssertionRepairRejected
            if not isinstance(error,AssertionRepairRejected):raise
            sync_issue=str(error)
        approval_evidence=assertion_approval_evidence(job,material)
        if approval_evidence:
            save(step/'controller-assertion-approval.json',dict(approval_evidence,
                captured_before_native_execution_unix=time.time()))
        runs = {}
        static = material_issues({**material, 'upstream_reclassifications': []})
        if job.name=='deepswe-narwhals-rolling-window-suite' and (job/'contract-audit-source.json').exists():
            from .source_cleanup_review import requires_cleanup_review
            marker=json.loads((job/'contract-audit-source.json').read_text(encoding='utf-8'))
            if (Path(marker['audit_folder'])/'cleanup-source-policy-implementation-v1.json').exists() and not requires_cleanup_review(material):
                static.append('Required actual-source cleanup review policy was removed; runtime collection alone cannot satisfy C17')
        if job.name=='deepswe-abs-module-cache-flags' and (job/'contract-audit-source.json').exists():
            from .module_semantics_review import requires_module_semantics
            marker=json.loads((job/'contract-audit-source.json').read_text(encoding='utf-8'))
            if (Path(marker['audit_folder'])/'baseline-adjudication/module-semantic-policy-implementation-v1.json').exists() and not requires_module_semantics(material):
                static.append('Required actual-source module event/directory review policy was removed; differential traces and cache reuse alone do not satisfy the original semantics')
        if job.name=='e2e-mongita' and (job/'contract-audit-source.json').exists():
            from .mongita_boundary_semantics_review import requires_mongita_boundary_semantics
            marker=json.loads((job/'contract-audit-source.json').read_text(encoding='utf-8'))
            if (Path(marker['audit_folder'])/'mongita-boundary-semantic-policy-implementation-v1.json').exists() and not requires_mongita_boundary_semantics(material):
                static.append('Required actual-source Mongita lookup boundary review policy removed')
        if sync_issue:static.append('Assertion correction not approved: '+sync_issue)
        if job.name=='e2e-beaker' and (job/'contract-audit-source.json').exists():
            from .beaker_hmac_semantics_review import requires_beaker_hmac_semantics
            marker=json.loads((job/'contract-audit-source.json').read_text(encoding='utf-8'))
            if (Path(marker['audit_folder'])/'beaker-hmac-semantic-policy-implementation-v1.json').exists() and not requires_beaker_hmac_semantics(material):
                static.append('Required actual-source Beaker HMAC-SHA1 signing review policy was removed; finite fixtures alone do not certify original digest semantics')
        if job.name=='e2e-pysmt' and (job/'contract-audit-source.json').exists():
            from .pysmt_cnf_semantics_review import requires_pysmt_cnf_semantics
            marker=json.loads((job/'contract-audit-source.json').read_text(encoding='utf-8'))
            if (Path(marker['audit_folder'])/'pysmt-cnf-semantic-policy-implementation-v1.json').exists() and not requires_pysmt_cnf_semantics(material):
                static.append('Required actual-source pySMT structural CNF output review was removed; finite semantic fixtures alone cannot certify original polynomial output requirement')
        if job.name=='deepswe-pest-character-class-coalescing' and (job/'contract-audit-source.json').exists():
            from .pest_semantics_review import requires_pest_semantics
            marker=json.loads((job/'contract-audit-source.json').read_text(encoding='utf-8'))
            if (Path(marker['audit_folder'])/'baseline-adjudication/pest-semantic-policy-implementation-v1.json').exists() and not requires_pest_semantics(material):
                static.append('Required actual-source Pest internal semantic review policy was removed; public constructor fixtures alone cannot certify the retained original obligations')
        if job.name=='deepswe-mobly-grouped-test-barriers' and (job/'contract-audit-source.json').exists():
            from .mobly_barrier_semantics_review import requires_mobly_barrier_semantics
            marker=json.loads((job/'contract-audit-source.json').read_text(encoding='utf-8'))
            if (Path(marker['audit_folder'])/'baseline-adjudication/mobly-barrier-semantic-policy-implementation-v1.json').exists() and not requires_mobly_barrier_semantics(material):
                static.append('Required actual-source Mobly barrier identity isolation review policy was removed')
        if job.name=='deepswe-actionlint-action-pinning-lint' and (job/'contract-audit-source.json').exists():
            from .actionlint_diagnostic_semantics_review import requires_actionlint_diagnostic_semantics
            marker=json.loads((job/'contract-audit-source.json').read_text(encoding='utf-8'))
            if (Path(marker['audit_folder'])/'actionlint-diagnostic-semantic-policy-implementation-v1.json').exists() and not requires_actionlint_diagnostic_semantics(material):
                static.append('Required actual runtime Actionlint diagnostic semantics policy removed')
        corrected_baseline=None
        if material.get('assertion_repairs') and not sync_issue:
            corrected_baseline=remote.execute('test','round1','upstream',f'a{attempt}-corrected-round1-upstream')
            require_canonical_upstream_controller(corrected_baseline,step,'corrected-round1-upstream')
            if (corrected_baseline.get('ok') and not corrected_baseline.get('native_infrastructure_errors')
                    and set(corrected_baseline.get('statuses',{}))==set(baseline['round1'].get('statuses',{}))
                    and all(s=='PASSED' for s in corrected_baseline.get('statuses',{}).values())):
                baseline=dict(baseline,round1=corrected_baseline)
                save(job/'baseline.json',dict(runs=baseline,completed_baseline_issues=[],
                    assertion_contract_corrected=True,original_baseline_preserved='original-baseline.json'))
            else:
                static.append({'corrected_round1_baseline_failed':corrected_baseline})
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
                require_canonical_upstream_controller(runs['round2-upstream'],step,'round2-upstream')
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
        from .source_cleanup_review import requires_cleanup_review,review_cleanup_sources
        if requires_cleanup_review(material) and all(runs.get(state+'-p2p',{}).get('ok') for state in ['round1','round2']):
            try:
                cleanup=review_cleanup_sources(job,context,spec,material,
                    job/'execution'/f'a{attempt}-round1-p2p',job/'execution'/f'a{attempt}-round2-p2p')
            except (ValueError,OSError) as error:
                raise RuntimeError('Actual source-cleanup evidence needs a fresh controller-native run: '+str(error)) from error
            report['source_cleanup_review']=cleanup
            if not cleanup.get('passed'):
                report['issues'].append(dict(source_cleanup_review_failed=cleanup));report['passed']=False
        from .module_semantics_review import requires_module_semantics,review_module_sources
        if requires_module_semantics(material) and all(runs.get(state+'-p2p',{}).get('ok') for state in ['round1','round2']):
            try:
                module_review=review_module_sources(job,context,spec,material,
                    job/'execution'/f'a{attempt}-round1-p2p',job/'execution'/f'a{attempt}-round2-p2p')
            except (ValueError,OSError) as error:
                raise RuntimeError('Actual module semantics needs a fresh controller-native run: '+str(error)) from error
            report['module_semantics_review']=module_review
            if not module_review.get('passed'):
                report['issues'].append(dict(module_semantics_review_failed=module_review));report['passed']=False
        from .pest_semantics_review import requires_pest_semantics,review_pest_sources
        if requires_pest_semantics(material) and all(runs.get(state+'-p2p',{}).get('ok') for state in ['round1','round2']):
            try:
                pest_review=review_pest_sources(job,context,spec,material,
                    job/'execution'/f'a{attempt}-round1-p2p',job/'execution'/f'a{attempt}-round2-p2p')
            except (ValueError,OSError) as error:
                raise RuntimeError('Actual Pest semantics needs a fresh controller-native run: '+str(error)) from error
            report['pest_semantics_review']=pest_review
            if not pest_review.get('passed'):
                report['issues'].append(dict(pest_semantics_review_failed=pest_review));report['passed']=False
        from .pysmt_cnf_semantics_review import requires_pysmt_cnf_semantics,review_pysmt_cnf_sources
        if requires_pysmt_cnf_semantics(material) and all(runs.get(state+'-p2p',{}).get('ok') for state in ['round1','round2']):
            try:
                cnf_review=review_pysmt_cnf_sources(job,context,spec,material,
                    job/'execution'/f'a{attempt}-round1-p2p',job/'execution'/f'a{attempt}-round2-p2p')
            except (ValueError,OSError) as error:
                raise RuntimeError('Actual CNF structural output review needs a fresh controller-native run: '+str(error)) from error
            report['pysmt_cnf_semantics_review']=cnf_review
            if not cnf_review.get('passed'):
                report['issues'].append(dict(pysmt_cnf_semantics_review_failed=cnf_review));report['passed']=False
        from .mongita_boundary_semantics_review import requires_mongita_boundary_semantics,review_mongita_boundary_sources
        if requires_mongita_boundary_semantics(material) and all(runs.get(state+'-p2p',{}).get('ok') for state in ['round1','round2']):
            try:
                mongita_review=review_mongita_boundary_sources(job,context,spec,material,
                    job/'execution'/f'a{attempt}-round1-p2p',job/'execution'/f'a{attempt}-round2-p2p')
            except (ValueError,OSError) as error:
                raise RuntimeError('Actual Mongita update-lookup boundary review needs a fresh controller-native run: '+str(error)) from error
            report['mongita_boundary_semantics_review']=mongita_review
            if not mongita_review.get('passed'):
                report['issues'].append(dict(mongita_boundary_semantics_review_failed=mongita_review));report['passed']=False
        from .invoke_call_semantics_review import requires_invoke_call_semantics,review_invoke_call_sources
        if requires_invoke_call_semantics(material) and all(runs.get(state+'-p2p',{}).get('ok') for state in ['round1','round2']):
            try:
                invoke_review=review_invoke_call_sources(job,context,spec,material,
                    job/'execution'/f'a{attempt}-round1-p2p',job/'execution'/f'a{attempt}-round2-p2p')
            except (ValueError,OSError) as error:
                raise RuntimeError('Actual Invoke deferred-call review needs a fresh controller-native run: '+str(error)) from error
            report['invoke_call_semantics_review']=invoke_review
            if not invoke_review.get('passed'):
                report['issues'].append(dict(invoke_call_semantics_review_failed=invoke_review));report['passed']=False
        from .mobly_barrier_semantics_review import requires_mobly_barrier_semantics,review_mobly_barrier_sources
        if requires_mobly_barrier_semantics(material) and all(runs.get(state+'-p2p',{}).get('ok') for state in ['round1','round2']):
            try:
                mobly_review=review_mobly_barrier_sources(job,context,spec,material,
                    job/'execution'/f'a{attempt}-round1-p2p',job/'execution'/f'a{attempt}-round2-p2p')
            except (ValueError,OSError) as error:
                raise RuntimeError('Actual Mobly barrier isolation review needs a fresh controller-native run: '+str(error)) from error
            report['mobly_barrier_semantics_review']=mobly_review
            if not mobly_review.get('passed'):
                report['issues'].append(dict(mobly_barrier_semantics_review_failed=mobly_review));report['passed']=False
        from .actionlint_diagnostic_semantics_review import requires_actionlint_diagnostic_semantics,review_actionlint_diagnostics
        if requires_actionlint_diagnostic_semantics(material) and all(runs.get(state+'-p2p',{}).get('ok') for state in ['round1','round2']):
            try:
                actionlint_review=review_actionlint_diagnostics(job,context,spec,material,
                    job/'execution'/f'a{attempt}-round1-p2p',job/'execution'/f'a{attempt}-round2-p2p')
            except (ValueError,OSError) as error:
                raise RuntimeError('Actual Actionlint dynamic diagnostic review needs a fresh controller-native run: '+str(error)) from error
            report['actionlint_diagnostic_semantics_review']=actionlint_review
            if not actionlint_review.get('passed'):
                report['issues'].append(dict(actionlint_diagnostic_semantics_review_failed=actionlint_review));report['passed']=False
        from .beaker_hmac_semantics_review import requires_beaker_hmac_semantics,review_beaker_hmac_sources
        if requires_beaker_hmac_semantics(material) and all(runs.get(state+'-p2p',{}).get('ok') for state in ['round1','round2']):
            try:
                beaker_review=review_beaker_hmac_sources(job,context,spec,material,
                    job/'execution'/f'a{attempt}-round1-p2p',job/'execution'/f'a{attempt}-round2-p2p')
            except (ValueError,OSError) as error:
                raise RuntimeError('Actual Beaker HMAC-SHA1 review needs a fresh controller-native run: '+str(error)) from error
            report['beaker_hmac_semantics_review']=beaker_review
            if not beaker_review.get('passed'):
                report['issues'].append(dict(beaker_hmac_semantics_review_failed=beaker_review));report['passed']=False
        from .openapi_unknown_semantics_review import requires_openapi_unknown_semantics,review_openapi_unknown_sources
        if requires_openapi_unknown_semantics(material) and all(runs.get(state+'-p2p',{}).get('ok') for state in ['round1','round2']):
            try:
                openapi_review=review_openapi_unknown_sources(job,context,spec,material,
                    job/'execution'/f'a{attempt}-round1-p2p',job/'execution'/f'a{attempt}-round2-p2p')
            except (ValueError,OSError) as error:
                raise RuntimeError('Actual OpenAPI unknown-entry review needs a fresh controller-native run: '+str(error)) from error
            report['openapi_unknown_semantics_review']=openapi_review
            if not openapi_review.get('passed'):
                report['issues'].append(dict(openapi_unknown_semantics_review_failed=openapi_review));report['passed']=False
        if job.name=='e2e-feral' and any('test_collect_actual_prelude_artifacts' in text
                for text in material.get('test_files',{}).values()):
            if all(runs.get(state+'-p2p',{}).get('ok') for state in ['round1','round2']):
                from .artifact_contract_evidence import review_feral_artifacts
                try:
                    artifact_review=review_feral_artifacts(job,context,spec,material,attempt)
                except ValueError as error:
                    artifact_review=dict(passed=False,error=str(error))
                report['artifact_contract_review']=artifact_review
                if not artifact_review.get('passed'):
                    report['issues'].append(dict(artifact_contract_review_failed=artifact_review))
                    report['passed']=False
        if static:
            report['issues'].extend(static)
            report['passed']=False
        report['generated_execution_protocol'] = (
            'Each generated group executes separately on each code state using its own native selectors. '
            'Each group checks only its declared named tests against its version-specific outcomes. '
            'Build/collection errors invalidate the entire shared execution.')
        if not static:
            report['upstream_assertion_evidence'] = assertion_evidence
        save(step / 'observations.json', report)
        from .authoring_status_evidence import annotate as annotate_authoring_status
        spec,material,authoring_receipt=annotate_authoring_status(spec,material,
            report.get('current_material_test_identity',{}),report,approval_evidence)
        if authoring_receipt:
            save(step/'authoring-status-execution-annotation.json',authoring_receipt)
            save(job/'authoring-status-execution-annotation.json',authoring_receipt)
        # Classification mutates scoring accounting after the pre-execution input
        # snapshot. Preserve the actual candidate reviewed below even on failure.
        save(step / 'effective-material.json', material)
        save(step / 'effective-spec.json', spec)
        # Root artifacts must describe the last reviewed candidate even when this
        # attempt is rejected; resume tools must not silently rereview attempt one.
        save(job / 'material.json', material)
        save(job / 'spec.json', spec)
        review_context = {'source': context, 'spec': spec, 'material': material, 'observations': report,
                          'baseline_evidence': baseline}
        review_context['current_material_test_identity'] = report.get('current_material_test_identity')
        review_context['controller_assertion_approval']=approval_evidence
        if authoring_receipt:
            review_context['authoring_status_execution_receipt']=authoring_receipt
        earlier_failures=earlier_quality_findings(job,attempt)
        if earlier_failures:
            review_context['earlier_quality_findings_same_candidate']=earlier_failures
            review_context['previous_findings_rule']='Independently resolve every previously recorded defect against the current executable artifacts; rerunning a review or pending later stages alone does not fix it. Explain any concrete evidence for rejecting a prior finding.'
        review_context['supplemental_contract_evidence']=supplemental_contract_evidence(job,context)
        if corrected_baseline is not None:
            corrected_out=job/'execution'/f'a{attempt}-corrected-round1-upstream'
            review_context['corrected_baseline_diagnostics']=dict(
                result=corrected_baseline,
                **{name:(corrected_out/name).read_text(encoding='utf-8',errors='replace')[-60000:]
                    for name in ['stdout.txt','stderr.txt','setup.stdout.txt','setup.stderr.txt','transport.log']
                    if (corrected_out/name).exists()})
        checklist=job/'required-repair-issues.json'
        if checklist.exists():
            review_context['required_repair_issues']=json.loads(checklist.read_text(encoding='utf-8'))
            review_context['prior_issue_closure_rule']='Independently verify each prior issue against current actual artifacts; claimed resolutions alone are not evidence. Flag any unresolved or reintroduced issue.'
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
        if quality.get('baseline_contract_conflict') and not (job/'contract-audit-source.json').exists():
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
        spec,material=repair_quality_candidate(job,attempt,context,spec,material,review_context,quality,max_quality_rounds)
        if spec is None:
            return dict(status='rejected_contract_unresolved',reason=quality,attempts=attempt,
                repair_response=str(step/'repair-response.json'))
    save(job / 'material.json', material)
    save(job / 'observations.json', report)
    return finalize_review(job, context, spec, material, report, baseline, attempt, status)


def apply_ancillary_material_edits(material, edits):
    """Apply exact prose corrections without changing any executed input."""
    from .contract_edits import apply_contract_edits
    allowed = {'validation_notes', 'construction_history'}
    if not isinstance(edits, list):
        raise ContractCandidateRejected('Ancillary material edits must be an array')
    for edit in edits:
        path = edit.get('path', [])
        if (edit.get('document', 'material') != 'material' or not path
                or path[0] not in allowed or path[0] not in material
                or len(path) > 2 or (len(path) == 2 and type(path[1]) is not int)):
            raise ContractCandidateRejected('Post-critical material edit is outside the prose whitelist')
        current = material[path[0]]
        if not isinstance(current, list) or not all(isinstance(v, str) for v in current):
            raise ContractCandidateRejected('Ancillary history must contain prose strings only')
        new = edit.get('new')
        if ((len(path) == 1 and (not isinstance(new, list) or not all(isinstance(v, str) for v in new)))
                or (len(path) == 2 and not isinstance(new, str))):
            raise ContractCandidateRejected('Ancillary edits cannot introduce executable or structured policy')
    exact = [dict(edit, document='material') for edit in edits]
    changed = apply_contract_edits({}, material, dict(edits=exact, resolutions=[], unresolved=[]))
    revised = changed['material']
    before_native = {k: v for k, v in material.items() if k not in allowed}
    after_native = {k: v for k, v in revised.items() if k not in allowed}
    if before_native != after_native:
        raise ContractCandidateRejected('Ancillary correction changed executed material')
    identity = hashlib.sha256(json.dumps(before_native, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return revised, dict(native_material_identity_before=identity,
        native_material_identity_after=identity, applied_edit_receipts=changed['applied_edit_receipts'],
        native_quality_budget_unchanged=True, normal_independent_postcritical_review_required=True)


def upstream_reclassification_chronology(material, report, baseline, critical=None):
    """Keep pre-critical proposals distinct from the actual later decision."""
    before=baseline.get('round1',{}).get('statuses',{})
    after=report.get('runs',{}).get('round2-upstream',{}).get('statuses',{})
    proposals=material.get('upstream_reclassifications',[])
    evidence=dict(protocol='upstream-classification-chronology-v1',
        classification_stage='after native execution, before independent critical review',
        original_proposals_unchanged=proposals,
        measured_transitions={row['test_id']:dict(before=before.get(row['test_id'],'MISSING'),
            after=after.get(row['test_id'],'MISSING')) for row in proposals},
        proposal_reasons_are_not_approval=True,
        interpretation_rule='The upstream_reclassifications reason fields are frozen execution-stage proposals written BEFORE the independent critical review. A reason saying it awaits subsequent review is historical provenance, not a current-status assertion that a later supplied review is absent. Do not rewrite those reasons to invent earlier approval or flag the chronology alone as contradictory. Inspect the current independent critical decision separately. Actual unsupported retirement, mismatched mapping, missing/invalid transition, semantic coverage gaps and genuinely false current prose still fail normally; this adds no approval or waiver.')
    if critical is not None:
        evidence['current_independent_critical_record']=dict(
            complete_record_sha256=hashlib.sha256(json.dumps(critical,sort_keys=True,ensure_ascii=False).encode()).hexdigest(),
            returned_retirement_decisions=critical.get('retired_upstream_tests',[]),
            coverage_complete=critical.get('coverage_complete'),conflicts=critical.get('conflicts',[]),
            core_requirement_missing=critical.get('core_requirement_missing'),
            undeclared_tests=critical.get('undeclared_tests',[]),
            final_acceptance_requires_all_existing_gates=True)
    else:
        evidence['current_independent_critical_record']=None
    return evidence


def complete_critical_mapping(job,critical,context):
    """Require an explicit independent decision for every proposed retirement."""
    declared={r['test_id'] for r in context['material'].get('upstream_reclassifications',[])}
    actual={r.get('test_id') for r in critical.get('retired_upstream_tests',[]) if r.get('reason')}
    if (declared==actual or critical.get('coverage_complete') is not True
            or critical.get('conflicts') or critical.get('uncovered_requirements')
            or critical.get('undeclared_tests') or critical.get('core_requirement_missing')
            or critical.get('spec_revision') is not None):
        return critical
    identity=hashlib.sha256(json.dumps(critical,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    save(Path(job)/('critical-incomplete-mapping-'+identity[:20]+'.json'),critical)
    return call(job,'08_critical_mapping_completion_'+identity[:20],'''Independently recheck this
otherwise affirmative critical report against the COMPLETE actual source, original
requirements, unchanged canonical assertion bodies and both measured states. The
machine-readable retired_upstream_tests array disagrees with the proposed mappings.
For EACH proposed literal test ID, approve with its actual assertion-based reason in
retired_upstream_tests or reject with concrete conflicts. Do not infer approval from
earlier narrative, waive failures, or automatically copy declarations. No edits or
native reruns are requested. Preserve all other critical coverage and scope checks.
Return the complete critical schema: coverage_complete, conflicts, uncovered_requirements,
undeclared_tests, core_requirement_missing, spec_revision, coverage_map,
retired_upstream_tests:[{test_id,reason}], verdict.''',
        {**context,'earlier_incomplete_critical':critical,'proposed_literal_retirement_ids':sorted(declared)})


def finalize_review(job, context, spec, material, report, baseline, attempt, status):
    """Complete the independent/spec-alignment gates without new test rounds."""
    job = Path(job)
    p2p = context['original_tests']['p2p']
    identity = current_material_test_identity(material, report.get('runs', {}))
    if not identity['passed']:
        return dict(status='rejected_current_test_identity',attempts=attempt,
                    current_material_test_identity=identity,execution_issues=identity['issues'])
    report = dict(report, current_material_test_identity=identity)
    from .authoring_status_evidence import annotate as annotate_authoring_status
    approval_evidence=assertion_approval_evidence(job,material)
    spec,material,authoring_receipt=annotate_authoring_status(spec,material,identity,report,approval_evidence)
    if authoring_receipt:
        save(job/'authoring-status-execution-annotation.json',authoring_receipt)
        save(job/'spec.json',spec);save(job/'material.json',material)
    save(job / 'observations.json', report)
    status('critical_review', attempt=attempt)
    critical_context = {'source': context, 'spec': spec, 'material': material,
                        'observations': report, 'baseline_evidence': baseline}
    critical_context['current_material_test_identity'] = identity
    critical_context['controller_assertion_approval']=approval_evidence
    annotation_path=job/'authoring-status-execution-annotation.json'
    if annotation_path.exists():
        critical_context['authoring_status_execution_receipt']=json.loads(annotation_path.read_text(encoding='utf8'))
    critical_context['supplemental_contract_evidence']=supplemental_contract_evidence(job,context)
    critical_context['upstream_reclassification_chronology']=upstream_reclassification_chronology(
        material,report,baseline)
    checklist=job/'required-repair-issues.json'
    if checklist.exists():
        critical_context['required_repair_issues']=json.loads(checklist.read_text(encoding='utf-8'))
    critical = call(job, '08_critical', '''You are the independent critical model in a fresh API call. Read executable assertions and spec to verify coverage IN BOTH DIRECTIONS including API Contract, omissions and conflicts. Keep all core removal/addition and preservation requirements. May narrow an overbroad NON-CORE ancillary promise by revising ONLY corresponding spec portions, never erase core scope to manufacture acceptance. No test changes now. Original P2P cannot be retired. Original F2P tests can be retired ONLY if their assertions directly require the expressly removed capability. Check every other original test still passes and test labels correspond to actual assertions. Return {coverage_complete:boolean,conflicts:[string],uncovered_requirements:[{id,detail}],undeclared_tests:[string],core_requirement_missing:boolean,spec_revision:null OR complete_spec_object,coverage_map:[{requirement_id,test_ids,evidence}],retired_upstream_tests:[{test_id,reason}],verdict:string}. Historical and new suites assert different versions and are not a mutual contradiction.''', critical_context)
    critical=complete_critical_mapping(job,critical,critical_context)
    save(job / 'critical_review.json', critical)
    critical_context['upstream_reclassification_chronology']=upstream_reclassification_chronology(
        material,report,baseline,critical)
    critical_ok = critical.get('coverage_complete') is True
    final_conflicts = critical.get('conflicts', [])
    if ((not critical_ok or final_conflicts) and critical.get('spec_revision') is None
            and not critical.get('core_requirement_missing') and not critical.get('undeclared_tests')):
        revision = call(job, '08b_spec_revision', '''Revise ONLY exact ancillary spec portions identified by the critical reviewer as overbroad, incorrectly named, or unsupported. Keep ALL core deletion, addition and required P2P scope. No test or source changes. Do not replace executable evidence with an untested assurance. You may also correct stale material prose using material_notes_edits:[{document:"material",path:["validation_notes",index] OR ["construction_history",index],old:exact_old_string,new:corrected_string}]. Only those existing prose arrays are allowed; no assertion-repair reasons, test files, groups, accounting, source policies or reference edits may change. Historical narratives must be explicitly historical, and approval/execution claims must match actual supplied receipts. If a missing test covers core scope, return {revisable:false,reason:string,spec_revision:null}; otherwise return {revisable:true,changes:[{section,old_claim,new_claim,why_noncore}],spec_revision:complete_revised_four_section_spec,material_notes_edits:[]}. This alignment preserves actual native identities and the existing attempt budget; a later independent review must still certify full coverage and unchanged core scope.''',
                        {**critical_context, 'critical': critical})
        save(job / 'spec_revision_review.json', revision)
        if revision.get('revisable') is True:
            critical['spec_revision'] = revision.get('spec_revision')
    else:
        revision = {}
    if critical.get('spec_revision') is not None:
        from .spec_revision_contract import require_complete_spec_revision
        try:
            require_complete_spec_revision(critical['spec_revision'],spec)
        except ContractCandidateRejected as error:
            rejected_identity=hashlib.sha256(json.dumps(critical['spec_revision'],sort_keys=True,
                ensure_ascii=False).encode()).hexdigest()[:20]
            save(job/('spec-revision-rejection-'+rejected_identity+'.json'),dict(
                error=str(error),proposed_spec=critical['spec_revision'],
                current_spec_preserved=True,material_preserved=True,
                critical_record='critical_review.json',acceptance_granted=False))
            raise
    notes_edits = revision.get('material_notes_edits', [])
    # Cached pre-policy 08b answers may revise the spec but have no mechanism
    # for the material notes called out by that same critical reviewer.
    # A first critical may return a sound spec revision but overlook stale
    # material notes subsequently identified by the mandatory postcheck. Keep
    # that real finding and correct only the whitelisted prose before recheck.
    prior_postcheck = json.loads((job/'post_critical.json').read_text(encoding='utf-8')) if (job/'post_critical.json').exists() else {}
    prose_findings = list(final_conflicts) + list(prior_postcheck.get('conflicts', []))
    material_prose_conflict = any('material' in str(item).lower() and any(
        word in str(item).lower() for word in ('prose', 'narrative', 'notes', 'history'))
        for item in prose_findings)
    if critical.get('spec_revision') is not None and material_prose_conflict and not notes_edits:
        notes_call_identity=hashlib.sha256(json.dumps([material,prose_findings],sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
        notes = call(job, '08c_material_notes_alignment_'+notes_call_identity, '''Return {material_notes_edits:[{document:"material",path:["validation_notes",index] OR ["construction_history",index],old:exact_old_string,new:corrected_string}],unresolved:[string]}. Correct ONLY stale ancillary material prose identified by the critical reviewer using current actual receipts. Existing string arrays validation_notes and construction_history are the complete whitelist. No tests, assertion-repair reasons, source, groups, accounting, policies or reference edits may change. Keep prior measurements clearly historical and distinguish current receipts from pending later stages. An old assertion reason is historical provenance, not current approval; explain that in notes rather than changing an approved correction. This does not resolve functional gaps; retain those as unresolved. Do not invent execution or approval.''',
            {**critical_context, 'spec': critical['spec_revision'], 'critical': critical,
                'prior_actual_postcheck_conflicts_to_resolve':prose_findings})
        save(job / 'material_notes_revision_review.json', notes)
        notes_edits = notes.get('material_notes_edits', [])
    notes_identity = None
    if notes_edits:
        revised_material, receipt = apply_ancillary_material_edits(material, notes_edits)
        save(job / 'material.before-critical-notes.json', material)
        save(job / 'material-notes-alignment.json', receipt)
        material = revised_material
        save(job / 'material.json', material)
        notes_identity = hashlib.sha256(json.dumps(material, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    if critical.get('spec_revision') is not None:
        save(job / 'spec.before-critical.json', spec)
        spec = critical['spec_revision']
        save(job / 'spec.json', spec)
        current_material_identity=hashlib.sha256(json.dumps(material,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16]
        recheck_name = '09_post_critical_material_' + current_material_identity
        recheck = call(job, recheck_name, '''Recheck revised spec and CURRENT material against actual tests in both directions and original core scope. Do not modify anything. All four original sections and all core removal/addition/preservation scenarios must remain. Any remaining conflict or untested core behavior fails. Ancillary material notes were allowed exact prose corrections only; the unchanged native identity receipt does not itself certify semantic alignment. Historical reasons in approved correction entries remain historical, and actual controller/execution receipts govern current approval and measurements. Return {coverage_complete:boolean,core_scope_preserved:boolean,conflicts:[string],issues:[string]}.''',
                       {**critical_context, 'spec': spec, 'material': material, 'revised_spec': spec, 'critical': critical,
                        'ancillary_material_alignment': receipt if notes_identity else None})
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
