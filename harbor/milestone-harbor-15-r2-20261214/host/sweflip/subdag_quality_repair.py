"""Repair a new sub-DAG Flip specification without changing original contracts."""
from pathlib import Path

from .contract_candidate import ContractCandidateRejected
from .contract_edits import EDIT_PROTOCOL, apply_contract_edits


def applicable(context):
    scope = context.get('subdag_scope', {})
    return (scope.get('construction_unit') == 'endpoint_ancestor_closure'
            and scope.get('total_stage_count', 0) >= scope.get('minimum_total_stages', 5)
            and scope.get('minimum_total_stages', 0) >= 5)


def validate_proposal(spec, material, proposal):
    result = apply_contract_edits(spec, material, proposal)
    updated, generated = result.get('spec'), result.get('material')
    if not isinstance(updated, dict) or not isinstance(generated, dict):
        raise ContractCandidateRejected('Sub-DAG repair requires complete spec and material')
    if generated.get('assertion_repairs') or material.get('assertion_repairs'):
        raise ContractCandidateRejected('Sub-DAG joint repair cannot authorize original assertion edits')
    if updated.keys() != spec.keys():
        raise ContractCandidateRejected('Sub-DAG repair changed specification metadata keys')
    if any(updated[key] != value for key, value in spec.items() if key != 'sections'):
        raise ContractCandidateRejected('Sub-DAG repair changed original source identity or format')
    before, after = spec.get('sections', {}), updated.get('sections', {})
    if before.keys() != after.keys() or not all(isinstance(v, dict) for v in after.values()):
        raise ContractCandidateRejected('Sub-DAG repair must retain its four structured sections')
    for section, block in before.items():
        for field, rows in block.items():
            if isinstance(rows, list) and any(isinstance(r, dict) and 'id' in r for r in rows):
                old_ids = [r.get('id') for r in rows if isinstance(r, dict) and 'id' in r]
                new_rows = after[section].get(field, [])
                new_ids = [r.get('id') for r in new_rows if isinstance(r, dict) and 'id' in r]
                if old_ids != new_ids:
                    raise ContractCandidateRejected('Sub-DAG repair lost/reordered requirement IDs: ' + section + '.' + field)
    if result.get('unresolved'):
        raise ContractCandidateRejected('Sub-DAG repair leaves unresolved defects: ' + str(result['unresolved']))
    return result


def repair(job, attempt, context, spec, material, review_context, quality, call, save):
    job = Path(job)
    proposal = call(job, f'07_subdag_joint_repair_{attempt}', EDIT_PROTOCOL + '''
Repair this newly authored sub-DAG Flip's inconsistent specification and/or generated material using the
concrete quality findings. This is a proposal for the NEXT native round, never acceptance. Return exact edits
or {spec:complete_spec,material:complete_material}, plus resolutions, unresolved, pending_validation.
Keep all section names and existing requirement/scenario IDs. Reconcile contradictory NEW interface prose
across every section, using the original source and coherent intended addition/retirement as authority.
An earlier new API promise may be replaced with a coherent equivalent interface for the SAME core added
capability, with explicit consistent acceptance criteria. Cover the retained interface with actual assertions.
Preserve the core added feature, core removed capability, retirement-adjacent preservation boundaries,
meaningful scenario diversity and every effective original obligation. Do not drop a feature to fit weak tests.
Never change original task text, baseline source, frozen original tests, manifests, controller configuration,
or dependency scope. No assertion_repairs are authorized by this branch. Unchanged original assertions that
directly require the removal still need measured reclassification and explicit independent critical approval.
Only generated tests and the proposed final-stage reference edits may change. Keep native error/build/skip
outcomes distinct from behavioral failures. Pending independent review, fresh native runs, no-op/oracle and
real export gates belong in pending_validation; a real remaining defect belongs in unresolved.
''', {**review_context, 'quality_review': quality, 'current_spec': spec, 'current_material': material})
    save(job / f'attempt-{attempt}' / 'subdag-joint-repair-response.json', proposal)
    result = validate_proposal(spec, material, proposal)
    save(job / f'attempt-{attempt}' / 'subdag-joint-repair-resolved.json', result)
    audit = call(job, f'07_subdag_joint_repair_scope_{attempt}', '''Independently review this proposed repair
for entry into the next native round. Return {can_enter_validation:boolean,semantic_blockers:[string],
pending_validation:[string]}. Compare both complete versions against the quality findings and original source.
Reject loss of any core added or retired capability, genuine original obligations, retirement-adjacent
preservation, meaningful independent scenarios, or hidden test/runner weakening. Verify all NEW normative
sections now describe one coherent covered contract. This branch grants no permission to alter original
assertions, baseline, dependency scope or controller. Entry is not acceptance: all ordinary native, original
preservation, independent critical, no-op/oracle and export gates remain mandatory. Their pending execution
alone is not a semantic blocker. Report any missing source evidence needed NOW as a blocker.''',
        {'source': context, 'previous_spec': spec, 'previous_material': material,
         'quality_findings': quality, 'proposal': result})
    save(job / f'attempt-{attempt}' / 'subdag-joint-repair-scope.json', audit)
    if audit.get('can_enter_validation') is not True or audit.get('semantic_blockers'):
        return None, None
    next_spec, next_material = result['spec'], result['material']
    step = job / f'attempt-{attempt + 1}'
    save(step / 'spec.json', next_spec)
    save(step / 'material.json', next_material)
    save(job / 'spec.json', next_spec)
    save(job / 'material.json', next_material)
    return next_spec, next_material
