"""Fail-closed contracts for versioned two-round requirement revisions.

This module only checks bookkeeping.  A valid plan is not a finding that a
reduced task is solvable: the independent scope/conflict reviews and native
before/after reference runs remain mandatory.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import PurePosixPath
from typing import Any, Mapping


SCHEMA = 'sweflip.round-plan.v1'
MODES = {'expanded_delete', 'defer_and_delete'}
GROUPS = {'legacy_p2f', 'new_f2p', 'p2p', 'round1_retained'}
PHASE_EDIT_FIELDS = ['id', 'root', 'path', 'phases', 'test_ids', 'requirement_ids',
    'old', 'new', 'public_quote', 'reason', 'retained_requirements',
    'retained_assertions', 'dependency_review']


class RoundPlanError(ValueError):
    pass


def plan_digest(plan: Mapping[str, Any]) -> str:
    """Bind reviews/executions to the complete private plan, not a task name."""
    return hashlib.sha256(json.dumps(plan, ensure_ascii=False, sort_keys=True,
        separators=(',', ':')).encode('utf-8')).hexdigest()


def apply_round1_omissions(original_task: str, omissions: list[dict]) -> str:
    """Apply explicit unique original-prompt spans; preserve everything else."""
    text = original_task
    for omission in omissions:
        old, new = omission.get('old'), omission.get('new')
        if not isinstance(old, str) or not old or not isinstance(new, str) or old == new:
            raise RoundPlanError('omission requires a nonempty old span and changed new text')
        if text.count(old) != 1:
            raise RoundPlanError('omission old span is not unique in current original prompt')
        text = text.replace(old, new, 1)
    if not text.strip():
        raise RoundPlanError('omissions removed the entire first-round task')
    return text


def requirement_partitions(plan: Mapping[str, Any]) -> dict[str, list[str]]:
    result = {key: [] for key in ['retained', 'removed', 'deferred', 'new']}
    for row in plan.get('requirements', []):
        before, after = row.get('round1'), row.get('round2')
        if before is True and after is True:
            result['retained'].append(row['id'])
        elif before is True and after is False:
            result['removed'].append(row['id'])
        elif before is False and after is True:
            result['new' if row.get('origin') == 'new' else 'deferred'].append(row['id'])
    return {key: sorted(values) for key, values in result.items()}


def _rows(value: Any, label: str, issues: list[str]) -> list[dict]:
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        issues.append(label + ' must be a list of objects')
        return []
    return value


def _ids(value: Any, label: str, issues: list[str]) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
        issues.append(label + ' must be a list of nonempty IDs')
        return []
    if len(value) != len(set(value)):
        issues.append(label + ' contains duplicate IDs')
    return value


def _id_set(value: Any) -> set[str]:
    """Use malformed IDs only as diagnostics, never as hashable policy input."""
    return {item for item in value if isinstance(item, str)} if isinstance(value, list) else set()


def _safe_production_path(path: Any) -> bool:
    if not isinstance(path, str) or not path or '\\' in path or ':' in path:
        return False
    parts = PurePosixPath(path).parts
    if not parts or path.startswith('/') or any(p in {'.', '..'} for p in parts):
        return False
    # The reduction may only change product source, never trusted evaluation.
    return not any(p.lower() in {'tests', 'test', '.git', 'solution', 'verifier'}
        or p.lower().startswith('test_') for p in parts)


def _safe_assertion_path(path: Any) -> bool:
    if not isinstance(path, str) or not path or '\\' in path or ':' in path:
        return False
    parsed = PurePosixPath(path)
    if parsed.is_absolute() or parsed.as_posix() != path or '..' in parsed.parts:
        return False
    if any(part in {'.git', '__pycache__', 'node_modules'} for part in parsed.parts):
        return False
    return parsed.name.lower() not in {'setup.sh', 'solve.sh', 'test.sh', 'grader.py',
        'conftest.py', 'pytest.ini', 'pyproject.toml', 'package.json', 'package-lock.json',
        'requirements.txt', 'cargo.toml', 'cargo.lock', 'go.mod', 'go.sum',
        'request.json', 'material.json', 'dockerfile'}


def _phase_edit_inventory(plan, requirements, parts, issues):
    """Check authoring metadata; actual byte/semantic approval is separate."""
    edits = _rows(plan.get('phase_assertion_edits', []), 'phase_assertion_edits', issues)
    by_id = {}
    for edit in edits:
        eid = edit.get('id')
        if not isinstance(eid, str) or not eid or eid in by_id:
            issues.append('missing or duplicate phase assertion edit ID')
            continue
        by_id[eid] = edit
        purpose = edit.get('purpose')
        phase = 1 if purpose == 'deferred_assertion' else 2 if purpose == 'retired_assertion' else None
        if phase is None or edit.get('phases') != [phase]:
            issues.append(eid + ': purpose requires deferred phase [1] or retired phase [2]')
        refs = _ids(edit.get('requirement_ids'), eid + ' edited requirements', issues)
        expected = parts['deferred'] if phase == 1 else parts['removed'] if phase == 2 else []
        if not refs or set(refs) - set(expected):
            issues.append(eid + ': assertion edit must concern only declared same-phase inactive requirements')
        tests = _ids(edit.get('test_ids'), eid + ' parent tests', issues)
        if not tests:
            issues.append(eid + ': assertion edit has no canonical parent test')
        if edit.get('root') not in {'official_tests', 'app'} or not _safe_assertion_path(edit.get('path')):
            issues.append(eid + ': unsafe assertion edit target or driver/configuration edit')
        if (not isinstance(edit.get('old'), str) or not edit['old']
                or not isinstance(edit.get('new'), str) or edit['old'] == edit['new']):
            issues.append(eid + ': assertion edit needs exact nonempty old and changed new text')
        for field in ['public_quote', 'reason']:
            if not isinstance(edit.get(field), str) or not edit[field].strip():
                issues.append(eid + ': missing ' + field)
        retained = _ids(edit.get('retained_requirements'), eid + ' retained requirements', issues)
        if not retained or set(retained) - set(requirements):
            issues.append(eid + ': assertion edit needs known retained requirements')
        if phase and any(requirements.get(rid, {}).get('round' + str(phase)) is not True for rid in retained):
            issues.append(eid + ': retained requirements include a same-phase inactive requirement')
        if set(retained) & set(refs):
            issues.append(eid + ': edited and retained requirements overlap')
        assertions = _rows(edit.get('retained_assertions'), eid + ' retained assertions', issues)
        covered = set()
        retained_literals = []
        for assertion in assertions:
            rid = assertion.get('requirement_id')
            if not isinstance(rid, str) or rid not in retained:
                issues.append(eid + ': retained assertion maps to an undeclared retained requirement')
                continue
            covered.add(rid)
            before, after = assertion.get('original_quote'), assertion.get('effective_quote')
            if not isinstance(before, str) or not before.strip() or before != after:
                issues.append(eid + ': retained assertion must preserve identical nonempty literal text')
                continue
            retained_literals.append(before)
            old, new = edit.get('old'), edit.get('new')
            if isinstance(old, str) and isinstance(new, str) and old.count(before) != new.count(before):
                issues.append(eid + ': edited span changes a retained assertion occurrence')
        if set(retained) - covered:
            issues.append(eid + ': retained requirements lack surviving literal assertions')
        if isinstance(edit.get('old'), str) and isinstance(edit.get('new'), str):
            def literal_order(text):
                positions = []
                for index, literal in enumerate(retained_literals):
                    offset = 0
                    while True:
                        offset = text.find(literal, offset)
                        if offset < 0:
                            break
                        positions.append((offset, index))
                        offset += len(literal)
                return [index for _, index in sorted(positions)]
            if literal_order(edit['old']) != literal_order(edit['new']):
                issues.append(eid + ': edited span reorders retained assertions')
        dependency = edit.get('dependency_review')
        if not isinstance(dependency, dict):
            issues.append(eid + ': missing dependency review')
        else:
            exclusive = _ids(dependency.get('exclusive_to'), eid + ' exclusive dependencies', issues)
            producers = dependency.get('producer_statements')
            if set(exclusive) != set(refs):
                issues.append(eid + ': dependency removal is not exclusive to edited requirements')
            if not isinstance(producers, list) or any(not isinstance(value, str) or not value for value in producers):
                issues.append(eid + ': producer statements must be literal text strings')
            if dependency.get('later_uses_checked') is not True or dependency.get('retained_order_preserved') is not True:
                issues.append(eid + ': dependency closure and retained order must be checked')
    return by_id


def round_plan_issues(plan: Any, *, upstream_ids=None, material=None,
                      original_task: str | None = None) -> list[str]:
    """Validate lifecycle, dependency closure, and per-case phase assignments.

    ``upstream_ids`` should come from the frozen canonical native inventory.
    ``material`` binds generated-case assignments to the actual executable
    groups.  Supplying both is required before a plan is used for scoring.
    """
    if not isinstance(plan, dict):
        return ['round plan must be an object']
    issues: list[str] = []
    if plan.get('schema') != SCHEMA:
        issues.append('unsupported round plan schema')
    if plan.get('mode') not in MODES:
        issues.append('unsupported round plan mode')
    for key in ['round1_instruction', 'round1_deliverable']:
        if not isinstance(plan.get(key), str) or not plan[key].strip():
            issues.append(key + ' must describe a concrete remaining task')
    rows = _rows(plan.get('requirements'), 'requirements', issues)
    requirements: dict[str, dict] = {}
    for row in rows:
        rid = row.get('id')
        if not isinstance(rid, str) or not rid.strip():
            issues.append('requirement has no ID')
            continue
        if rid in requirements:
            issues.append('duplicate requirement: ' + rid)
        requirements[rid] = row
        if row.get('origin') not in {'original', 'preexisting', 'new'}:
            issues.append(rid + ': unsupported origin')
        if type(row.get('round1')) is not bool or type(row.get('round2')) is not bool:
            issues.append(rid + ': phase presence must be boolean')
        elif not row['round1'] and not row['round2']:
            issues.append(rid + ': requirement absent from both rounds')
        if row.get('origin') == 'new' and (row.get('round1') is not False or row.get('round2') is not True):
            issues.append(rid + ': a new requirement belongs only to round two')
        if row.get('origin') == 'preexisting' and row.get('round1') is not True:
            issues.append(rid + ': preexisting capability cannot be deferred out of the original image')
        if row.get('origin') == 'original':
            quote = row.get('original_quote')
            if not isinstance(quote, str) or not quote.strip():
                issues.append(rid + ': original requirement needs a literal original quote')
            elif original_task is not None and quote not in original_task:
                issues.append(rid + ': quote is absent from original task')
        if row.get('origin') == 'preexisting' and not row.get('source_evidence'):
            issues.append(rid + ': preexisting capability lacks source evidence')
    for phase in (1, 2):
        active = {rid for rid, row in requirements.items() if row.get('round' + str(phase)) is True}
        graph = {}
        for rid, row in requirements.items():
            deps = _ids(row.get('round' + str(phase) + '_dependencies', []),
                rid + ' dependencies', issues)
            if set(deps) - set(requirements):
                issues.append(rid + ': dependencies name unknown requirements')
            if rid in active and set(deps) - active:
                issues.append(rid + ': round ' + str(phase) + ' depends on absent requirements')
            graph[rid] = deps if rid in active else []
        visiting, visited = set(), set()
        def visit(rid):
            if rid in visiting:
                issues.append('cyclic round ' + str(phase) + ' dependencies at ' + rid)
                return
            if rid in visited or rid not in active:
                return
            visiting.add(rid)
            for dep in graph.get(rid, []):
                visit(dep)
            visiting.remove(rid)
            visited.add(rid)
        for rid in sorted(active):
            visit(rid)
    parts = requirement_partitions({'requirements': list(requirements.values())})
    if not parts['removed']:
        issues.append('revision has no actual deletion obligation')
    if not any(row.get('origin') == 'original' and row.get('round1') is True for row in rows):
        issues.append('round one has no remaining original requirement')
    if plan.get('mode') == 'defer_and_delete' and not parts['deferred']:
        issues.append('defer mode has no deferred original requirement')
    if plan.get('mode') == 'expanded_delete' and parts['deferred']:
        issues.append('expanded-delete mode cannot silently defer original requirements')
    omissions = _rows(plan.get('round1_omissions', []), 'round1_omissions', issues)
    omission_ids = set()
    for omission in omissions:
        rid = omission.get('requirement_id')
        omission_ids.add(str(rid))
        if rid not in parts['deferred']:
            issues.append('omission does not map to a deferred original requirement')
        elif requirements[rid].get('original_quote', '') not in str(omission.get('old', '')):
            issues.append(rid + ': omission span does not contain its original requirement quote')
    if omission_ids != set(parts['deferred']):
        issues.append('each deferred requirement needs an explicit original-prompt omission')
    if original_task is not None:
        try:
            effective_prompt = apply_round1_omissions(original_task, omissions)
            if effective_prompt != plan.get('round1_instruction'):
                issues.append('round1_instruction differs from the explicit original-prompt omissions')
        except RoundPlanError as error:
            issues.append(str(error))
    scope = plan.get('deletion_scope', {})
    if not isinstance(scope, dict):
        issues.append('deletion_scope must be an object')
        scope = {}
    for field in ['previous_scope', 'expanded_scope']:
        if not isinstance(scope.get(field), str) or not scope[field].strip():
            issues.append('deletion_scope needs ' + field)
    capabilities = _rows(scope.get('capabilities'), 'deletion capabilities', issues)
    capids = []
    for cap in capabilities:
        capids.append(cap.get('id'))
        refs = _ids(cap.get('requirement_ids'), 'deletion capability requirements', issues)
        if not refs or set(refs) - set(parts['removed']):
            issues.append('deletion capability must map only to removed requirements')
        if not isinstance(cap.get('description'), str) or not cap['description'].strip():
            issues.append('deletion capability lacks a behavioral description')
    minimum = 2 if plan.get('mode') == 'expanded_delete' else 1
    if len(capabilities) < minimum or any(not isinstance(x, str) or not x for x in capids) or len(set(str(x) for x in capids)) != len(capids):
        issues.append('deletion needs at least ' + str(minimum) + ' uniquely named capability boundaries')
    reduction = plan.get('completion_reduction', {})
    if not isinstance(reduction, dict):
        issues.append('completion_reduction must be an object')
        reduction = {}
    edits = _rows(reduction.get('reference_edits', []), 'completion reduction edits', issues)
    creates = reduction.get('reference_create_files', {})
    deletes = _ids(reduction.get('reference_delete_files', []), 'completion reduction deletions', issues)
    if not isinstance(creates, dict) or any(not isinstance(v, str) for v in creates.values()):
        issues.append('completion reduction creates must map paths to complete text')
        creates = {}
    touched = list(creates) + deletes
    for edit in edits:
        touched.append(edit.get('path'))
        if not isinstance(edit.get('old'), str) or not edit['old'] or not isinstance(edit.get('new'), str) or edit['old'] == edit['new']:
            issues.append('completion reduction requires nonempty unique old text and a real edit')
    for path in touched:
        if not _safe_production_path(path):
            issues.append('unsafe or evaluation path in completion reduction: ' + str(path))
    if parts['deferred'] and not touched:
        issues.append('deferred requirement needs a concrete reduced reference implementation')
    if not parts['deferred'] and touched:
        issues.append('no deferral was declared for completion reduction')
    generated = _rows(plan.get('generated_tests'), 'generated_tests', issues)
    by_generated = {}
    for case in generated:
        cid, group = case.get('id'), case.get('group')
        if not isinstance(cid, str) or not cid or cid in by_generated:
            issues.append('missing or duplicate generated test ID')
            continue
        by_generated[cid] = case
        refs = _ids(case.get('requirement_ids'), cid + ' requirements', issues)
        if not refs or set(refs) - set(requirements):
            issues.append(cid + ': generated test has unknown or empty requirement mapping')
        if group not in GROUPS:
            issues.append(cid + ': unsupported generated test group')
        mapped = [requirements[rid] for rid in refs if rid in requirements]
        if group == 'legacy_p2f' and any(row['id'] not in parts['removed'] for row in mapped):
            issues.append(cid + ': deletion probe cannot contain deferred or retained requirements')
        if group == 'p2p' and any(row['id'] not in parts['retained'] for row in mapped):
            issues.append(cid + ': P2P must hold in both rounds')
        if group == 'new_f2p' and any(row.get('round2') is not True for row in mapped):
            issues.append(cid + ': final-state probe maps to absent round-two requirements')
        if group == 'round1_retained' and any(row.get('round1') is not True for row in mapped):
            issues.append(cid + ': first-round replacement maps to deferred requirements')
    if material is not None:
        actual = {}
        for group, value in material.get('groups', {}).items():
            for case in value.get('tests', []):
                cid = case.get('id')
                if cid in actual:
                    issues.append('duplicate executable generated test ID: ' + str(cid))
                actual[cid] = group
        if set(actual) != set(by_generated):
            issues.append('generated plan inventory differs from executable material')
        for cid in set(actual) & set(by_generated):
            if actual[cid] != by_generated[cid].get('group'):
                issues.append(cid + ': executable group differs from plan')
    phase_edits = _phase_edit_inventory(plan, requirements, parts, issues)
    used_phase_edits = set()
    upstream = _rows(plan.get('upstream_tests'), 'upstream_tests', issues)
    seen = set()
    for case in upstream:
        cid = case.get('id')
        if not isinstance(cid, str) or not cid or cid in seen:
            issues.append('missing or duplicate upstream test ID')
            continue
        seen.add(cid)
        refs = _ids(case.get('requirement_ids'), cid + ' requirements', issues)
        if not refs or set(refs) - set(requirements):
            issues.append(cid + ': upstream test has unknown or empty requirement mapping')
        if any(requirements[rid].get('origin') == 'new' for rid in refs if rid in requirements):
            issues.append(cid + ': original test cannot establish a newly invented requirement')
        association = case.get('phase_assertion_edit_ids', {})
        if not isinstance(association, dict) or set(association) - {'1', '2'}:
            issues.append(cid + ': phase assertion edit mapping must use only phase keys 1 and 2')
            association = {}
        for phase in (1, 2):
            field = 'round' + str(phase)
            active = [rid for rid in refs if requirements.get(rid, {}).get(field) is True]
            inactive = set(refs) - set(active)
            associated = _ids(association.get(str(phase), []), cid + ' phase assertion edit IDs', issues)
            if active and len(active) != len(refs):
                covered = set()
                for eid in associated:
                    edit = phase_edits.get(eid)
                    if edit is None:
                        issues.append(cid + ': mixed parent names an unknown phase assertion edit')
                        continue
                    if edit.get('phases') != [phase] or cid not in _id_set(edit.get('test_ids')):
                        issues.append(cid + ': mixed parent edit has different phase or canonical test ID')
                        continue
                    used_phase_edits.add((eid, cid, phase))
                    edit_refs = _id_set(edit.get('requirement_ids'))
                    if edit_refs - inactive:
                        issues.append(cid + ': mixed parent edit changes active or unrelated requirements')
                    covered |= edit_refs
                    if set(active) - _id_set(edit.get('retained_requirements')):
                        issues.append(cid + ': mixed parent edit does not preserve every active requirement')
                if inactive - covered:
                    issues.append(cid + ': mixed inactive requirements lack exact phase assertion edits')
            elif associated:
                issues.append(cid + ': phase assertion edits require a mixed parent with retained obligations')
            expected = 'required' if active else ('deferred' if phase == 1 else 'retired')
            if case.get(field) != expected:
                issues.append(cid + ': ' + field + ' assignment must be ' + expected)
            if case.get(field + '_replacements'):
                issues.append(cid + ': replacement assertions are not supported')
    for eid, edit in phase_edits.items():
        if not isinstance(edit.get('test_ids'), list) or edit.get('phases') not in ([1], [2]):
            continue
        phase = edit['phases'][0]
        allowed_retained = set()
        for cid in _id_set(edit['test_ids']):
            if (eid, cid, phase) not in used_phase_edits:
                issues.append(eid + ': edit target is not bound by the canonical mixed parent')
            for case in upstream:
                if case.get('id') == cid:
                    allowed_retained.update(rid for rid in case.get('requirement_ids', [])
                        if requirements.get(rid, {}).get('round' + str(phase)) is True)
        if _id_set(edit.get('retained_requirements')) - allowed_retained:
            issues.append(eid + ': retained evidence names unrelated parent obligations')
    if material is not None:
        compiled_rows = _rows(material.get('assertion_repairs', []), 'assertion_repairs', issues)
        compiled = {}
        for repair in compiled_rows:
            eid = repair.get('id')
            if not isinstance(eid, str) or not eid:
                if repair.get('kind') == 'deferred_assertion' or repair.get('round_plan_sha256'):
                    issues.append('compiled phase assertion repair requires a nonempty ID')
                continue
            if eid in compiled:
                issues.append('duplicate compiled assertion repair ID: ' + str(eid))
            compiled[eid] = repair
            if repair.get('kind') == 'deferred_assertion' and eid not in phase_edits:
                issues.append('compiled deferred assertion is absent from the round plan')
        for eid, edit in phase_edits.items():
            repair = compiled.get(eid)
            if repair is None:
                issues.append(eid + ': phase edit missing from the single executable assertion policy')
                continue
            if any(repair.get(field) != edit.get(field) for field in PHASE_EDIT_FIELDS):
                issues.append(eid + ': compiled assertion policy differs from exact plan edit')
            if repair.get('kind') != edit.get('purpose') or repair.get('round_plan_sha256') != plan_digest(plan):
                issues.append(eid + ': compiled assertion policy has different purpose or plan binding')
        mixed_parents = {cid for _, cid, _ in used_phase_edits}
        for reclassification in material.get('upstream_reclassifications', []):
            # Current records use test_id; accept legacy id only to reject it
            # equally if someone tries to retire a mixed canonical parent.
            if isinstance(reclassification, dict) and (reclassification.get('test_id') or reclassification.get('id')) in mixed_parents:
                issues.append('mixed canonical parent cannot be wholly reclassified')
    if upstream_ids is not None and seen != set(upstream_ids):
        issues.append('upstream inventory differs from frozen canonical inventory')
    return sorted(set(issues))


def require_round_plan(plan, **kwargs):
    issues = round_plan_issues(plan, **kwargs)
    if issues:
        raise RoundPlanError('; '.join(issues))
    return plan


def phase_expected(plan, material, phase: int, *, upstream_ids=None) -> dict[str, list[str]]:
    """Return score obligations; this never rewrites native result statuses."""
    if phase not in (1, 2):
        raise RoundPlanError('phase must be 1 or 2')
    require_round_plan(plan, upstream_ids=upstream_ids, material=material)
    field = 'round' + str(phase)
    expected = {'upstream': []}
    groups = {'round1_retained'} if phase == 1 else {'new_f2p', 'p2p'}
    for group in sorted(groups):
        expected[group] = [row['id'] for row in plan['generated_tests'] if row['group'] == group]
    for row in plan['upstream_tests']:
        if row[field] == 'required':
            expected['upstream'].append(row['id'])
    return {group: sorted(set(ids)) for group, ids in expected.items() if ids or group == 'upstream'}


def upstream_partition(plan, phase: int) -> dict[str, list[str]]:
    """Keep excluded identities available for raw native evidence and review."""
    if phase not in (1, 2):
        raise RoundPlanError('phase must be 1 or 2')
    require_round_plan(plan)
    field = 'round' + str(phase)
    return {action: sorted(row['id'] for row in plan['upstream_tests'] if row[field] == action)
            for action in ['required', 'deferred', 'retired']}


def phase_result(expected, results) -> dict:
    """Evaluate selected obligations without laundering infrastructure failures."""
    failures, infrastructure = {}, {}
    for group, ids in expected.items():
        result = results.get(group)
        if not isinstance(result, dict):
            infrastructure[group] = 'missing native group result'
            failures[group] = {cid: 'MISSING' for cid in ids}
            continue
        error = result.get('native_infrastructure_errors') or result.get('error')
        if result.get('ok') is not True or error:
            infrastructure[group] = error or 'native result did not complete successfully'
        statuses = result.get('statuses', {})
        invalid = {cid: status for cid, status in statuses.items() if status not in {'PASSED', 'FAILED'}}
        if invalid:
            infrastructure[group] = {'non_product_outcomes': invalid, 'native_error': error}
        failures[group] = {cid: statuses.get(cid, 'MISSING') for cid in ids if statuses.get(cid) != 'PASSED'}
    return {'passed': not infrastructure and not any(failures.values()),
            'failures': failures, 'infrastructure_errors': infrastructure}
