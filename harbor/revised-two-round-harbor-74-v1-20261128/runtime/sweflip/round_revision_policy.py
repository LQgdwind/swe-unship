"""Current campaign: defer original requirements with the accepted deletion fixed."""


POLICY_ID = 'accepted-deletion-fixed-original-deferral-v2'
INSTRUCTION = '''CURRENT USER REQUIREMENT (supersedes earlier expansion-only findings):
Every candidate MUST move a meaningful, separable requirement from the ORIGINAL
first-round task into round two. Use defer_and_delete. Round one omits that original
requirement and its implementation; round two explicitly requires and implements it.
Do not defer behavior already present in the original base repository, invent an
unrelated new requirement, or count retirement errors as the deferred functionality.
Round one must remain a coherent, nontrivial, independently solvable task.
Reuse the ORIGINAL ACCEPTED Flip task, not a rejected wider-deletion draft. Keep its
existing deletion scope and adjacent P2P; DO NOT expand deletion in this campaign.
Do not add new removal boundaries, stricter retirement behavior, internal-call bans or incidental guarantees
merely to increase test counts or claim difficulty. Original requirements and real
side-effect boundaries remain binding. Deferred and deleted requirements must differ.
F2P tests MUST actually exercise the delayed original functionality, and every delayed
requirement needs mapped functional assertions. Independently verify both phases,
dependencies, source/test correspondence and round-two conflicts. Earlier findings
that demand wider deletion alone are superseded, not original benchmark obligations.
Review the deferral, its dependencies and its interaction with the accepted deletion.
Do not redesign the accepted task or invent exhaustive new obligations for unaffected code.
'''


def campaign_plan_issues(plan, *, require_test_coverage=False, accepted_spec=None):
    """Campaign admission, separate from archival round-plan compatibility."""
    if not isinstance(plan, dict):
        return ['Deferral campaign requires a round plan']
    issues = []
    if plan.get('mode') != 'defer_and_delete':
        issues.append('Deferral is mandatory; deletion-only candidates cannot enter this campaign')
    requirements = plan.get('requirements', [])
    if not isinstance(requirements, list) or any(not isinstance(r, dict) for r in requirements):
        return issues + ['Deferral campaign requires original requirement records']
    delayed = [r for r in requirements if r.get('round1') is False and r.get('round2') is True
               and r.get('origin') != 'new']
    if not delayed:
        issues.append('Move at least one original first-round requirement into round two')
    if any(r.get('origin') != 'original' for r in delayed):
        issues.append('Only originally requested new functionality may be deferred')
    if accepted_spec is not None:
        baseline = accepted_spec.get('sections', {}).get('02_changes', {}).get('requirements', [])
        baseline_ids = {r.get('id') for r in baseline}
        inventory=accepted_spec.get('_reviewed_removal_inventory')
        if inventory is not None:
            from .repair_evidence import digest
            original={key:value for key,value in accepted_spec.items() if key!='_reviewed_removal_inventory'}
            deleted=inventory.get('removed_requirement_ids',[])
            retained=inventory.get('retained_requirement_ids',[])
            review=inventory.get('review',{})
            baseline_by_id={r.get('id'):r for r in baseline}
            if (inventory.get('format')!='sweflip.accepted-removal-inventory.v1'
                    or inventory.get('accepted_spec_sha256')!=digest(original)
                    or review.get('passed') is not True or review.get('issues')
                    or not deleted or len(deleted)!=len(set(deleted))
                    or len(retained)!=len(set(retained)) or set(deleted)&set(retained)
                    or set(deleted)|set(retained)!=baseline_ids
                    or set(review.get('removed_requirement_ids',[]))!=set(deleted)
                    or set(review.get('retained_requirement_ids',[]))!=set(retained)
                    or {r.get('id') for r in review.get('evidence',[])}!=baseline_ids
                    or any(not r.get('public_quote') or not r.get('reason')
                        or not any(r['public_quote'] in value for value in baseline_by_id.get(r.get('id'),{}).values()
                            if isinstance(value,str)) for r in review.get('evidence',[]))):
                issues.append('Accepted removal inventory lacks bound independent classification')
            else:
                baseline_ids=set(deleted)
                active={r.get('id') for r in requirements if r.get('round1') is True and r.get('round2') is True}
                if set(retained)-active:
                    issues.append('Accepted preservation requirements must remain active in both rounds: '+str(sorted(set(retained)-active)))
        removed_ids = {r.get('id') for r in requirements
                       if r.get('round1') is True and r.get('round2') is False}
        if not baseline_ids or None in baseline_ids:
            issues.append('Accepted deletion contract has no authoritative requirement IDs')
        elif removed_ids != baseline_ids:
            issues.append('Deletion scope must keep exactly the accepted removal requirement IDs; '
                          'extra=' + str(sorted(removed_ids-baseline_ids)) +
                          ', missing=' + str(sorted(baseline_ids-removed_ids)))
    if require_test_coverage:
        mapped = {rid for test in plan.get('generated_tests', [])
                  if test.get('group') == 'new_f2p' for rid in test.get('requirement_ids', [])}
        missing = {r.get('id') for r in delayed} - mapped
        if missing:
            issues.append('Deferred functionality lacks F2P coverage: ' + ', '.join(sorted(missing)))
    return issues


def accepted_scope_spec(job):
    """Frozen controller baseline; semantic equivalence is independently reviewed."""
    import json
    from pathlib import Path
    path=Path(job)/'accepted-baseline/spec.json'
    if not path.exists():return None
    spec=json.loads(path.read_text(encoding='utf-8'))
    inventory=path.with_name('removal-inventory.json')
    if inventory.exists():spec['_reviewed_removal_inventory']=json.loads(inventory.read_text(encoding='utf-8'))
    return spec
