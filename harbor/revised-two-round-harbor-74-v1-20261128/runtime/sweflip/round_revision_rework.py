"""Bounded exact rework proposals; no proposal can grant its own acceptance."""
from copy import deepcopy
import hashlib
import json

from .contract_candidate import ContractCandidateRejected
from .contract_edits import apply_contract_edits


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def deduplicate_evidence(context, minimum_bytes=8000):
    """Keep every evidence body once and explicitly reference identical repetitions."""
    seen, references = {}, []

    def walk(value, path):
        if isinstance(value, (dict, list, str)):
            encoded = json.dumps(value, sort_keys=True, ensure_ascii=False)
            if len(encoded.encode('utf-8')) >= minimum_bytes:
                identity = hashlib.sha256(encoded.encode('utf-8')).hexdigest()
                if identity in seen:
                    first = seen[identity]
                    references.append(dict(path=path, identical_to=first, sha256=identity))
                    return {'identical_evidence_at_context_path': first, 'sha256': identity,
                            'note': 'Exact duplicate; read the complete evidence at this path in the same CONTEXT.'}
                seen[identity] = list(path)
        if isinstance(value, dict):
            return {k: walk(v, path+[k]) for k,v in value.items()}
        if isinstance(value, list):
            return [walk(v, path+[i]) for i,v in enumerate(value)]
        return value
    result = walk(context, [])
    return result, references


REWORK_PROTOCOL = '''Return {edits:[{document:"plan"|"spec"|"material"|"public",
path:[exact object keys or integer array indexes],old:exact_existing_value,
new:replacement_value,text_replace:boolean}],
resolutions:[{issue_id:string,change:string,evidence:string}],
unresolved:[string],additional_source_paths:[string],pending_validation:[string]}.
All paths must exist in current_documents. public is a string: use path:[] and
text_replace:true with a unique exact substring, or exact old/new full values.
Prefer surgical edits; replace a parent array/object to add or remove an entry.
Do not return complete documents alongside edits. Each old value must match.
Address EVERY required issue ID once. Do not call a future mandatory controller
step unresolved; put native tests, critical, public review and export checks in
pending_validation. Actual unsupported assumptions, task contradictions and absent
source needed NOW belong in unresolved. Request only existing listed production
paths in additional_source_paths when missing bodies prevent a concrete fix.
Do not invent evidence, execution, approval or receipts. Reviewer findings must be
resolved by actual artifact changes or concrete original-source counterevidence.
Preserve all genuine original requirements, mandatory original deferral and valid deletion scope; do not expand it. Fix false
ancillary prose and overstrict generated assertions, not correct code to bad tests.
Keep original start images, original prompt/archive, canonical assertions and
controller/harness immutable. Only already-authorized exact phase projections
remain permitted; do not introduce unrelated assertion repairs or whole-test waivers.
Historical P2F assertion bytes must stay unchanged unless the finding concretely
identifies that GENERATED assertion as faulty. Add meaningful missing assertions.
Keep >=6 distinct P2F, >=6 F2P, >=3 P2P. Phase1 must remain coherent and solvable,
deferred original features must be restored in phase2, and tests must exercise
public behavior of equivalent compliant implementations. No gold-only fixtures.
No authoring-status prose in spec/public; public still has exactly four headings,
no hashes, JSONL, private filenames/selectors/assertions beyond public signatures.
Never add exact hidden test inputs to prose merely to justify an overstrict test.'''


def apply_rework(documents, proposal):
    """Use the same exact-old semantics for all four independently audited docs."""
    if set(documents) != {'plan', 'spec', 'material', 'public'}:
        raise ContractCandidateRejected('Rework requires all four document inputs')
    if any(key in proposal for key in documents):
        raise ContractCandidateRejected('Rework accepts exact edits only')
    edits = proposal.get('edits')
    if not isinstance(edits, list):
        raise ContractCandidateRejected('Rework edits must be an array')
    revised = deepcopy(documents)
    receipts = []
    for edit in edits:
        document = edit.get('document')
        if document not in revised:
            raise ContractCandidateRejected('Unknown rework document')
        mapped = dict(edit, document='spec', path=['value'] + edit.get('path', []))
        result = apply_contract_edits({'value': revised[document]}, {}, dict(edits=[mapped]))
        revised[document] = result['spec']['value']
        receipts += [dict(row, document=document, path=row['path'][1:])
                     for row in result['applied_edit_receipts']]
    return revised, receipts


def validate_rework(before, after, proposal, issue_ids):
    """Enforce boundaries before any proposed changes enter native execution."""
    issues = []
    resolutions = proposal.get('resolutions', [])
    ids = [r.get('issue_id') for r in resolutions if isinstance(r, dict)]
    if len(ids) != len(set(ids)) or set(ids) != set(issue_ids):
        issues.append('Every recorded issue needs exactly one resolution entry; missing IDs: '
            + json.dumps(sorted(set(issue_ids)-set(ids))) + '; unexpected IDs: '
            + json.dumps(sorted(set(ids)-set(issue_ids),key=str),default=str) + '; duplicate IDs: '
            + json.dumps(sorted({key for key in ids if ids.count(key)>1},key=str),default=str))
    if any(not r.get('change') or not r.get('evidence') for r in resolutions):
        issues.append('Resolution entries require an actual change and evidence')
    if set(after['spec'].get('sections', {})) != {'01_task', '02_changes', '03_preserved', '04_contract'}:
        issues.append('Four structured spec sections must remain')
    old_material, material = before['material'], after['material']
    protected = {k for k in old_material if k.endswith('_review') or k in {
        'original_typecheck_gate', 'assertion_repairs'}}
    for key in protected:
        if old_material.get(key) != material.get(key):
            issues.append('Inherited controller/assertion policy changed: ' + key)
    if material.get('assertion_repairs', []) != old_material.get('assertion_repairs', []):
        issues.append('New original assertion repair requires separate authorization and approval')
    for group, minimum in [('legacy_p2f', 6), ('new_f2p', 6), ('p2p', 3)]:
        if len(material.get('groups', {}).get(group, {}).get('tests', [])) < minimum:
            issues.append(group + ' minimum not met')
    return issues


def repair_quality(job, attempt, context, spec, material, review_context, quality, call, save):
    """Joint spec/generated-test correction inside the rework's three-round budget."""
    from pathlib import Path
    job = Path(job)
    if (job/'agent-repair-mode.json').exists():
        from .repair_agent import repair_quality_agent
        return repair_quality_agent(job,attempt,context,spec,material,review_context,quality)
    issue_rows = [dict(id='quality-' + str(i), finding=value)
                  for i, value in enumerate(quality.get('issues', []), 1)]
    docs = dict(plan=context['round_revision'], spec=spec, material=material, public='')
    instruction = REWORK_PROTOCOL + '''
This is the next native quality round of an explicitly authorized rejection rework.
Only spec/material may change at this stage. The independently approved phase plan
and public renderer input remain fixed. Resolve all current concrete quality findings
without undoing previously correct repairs. Report an actual phase-plan defect as
unresolved; do not silently change the plan or erase core requirements.'''
    correction = None
    for edit_attempt in range(1,4):
        proposal = call(job, f'07_repair_rework_{attempt}_edit_{edit_attempt}', instruction,
            dict(source=context, current_documents=docs, required_issues=issue_rows,
                 native_review=review_context, quality_review=quality, exact_edit_error=correction))
        save(job/f'attempt-{attempt}'/f'rework-repair-proposal-edit-{edit_attempt}.json', proposal)
        try:
            revised, receipts = apply_rework(docs, proposal)
            break
        except ContractCandidateRejected as error:
            correction = dict(error=str(error), failed_proposal=proposal,
                rule='Nothing was applied. Correct the exact anchors against current_documents; this is the same native attempt.')
    else:
        save(job/f'attempt-{attempt}'/'rework-repair-rejection.json',dict(issues=[correction['error']]))
        return None,None
    save(job/f'attempt-{attempt}'/'rework-repair-proposal.json', proposal)
    problems = validate_rework(docs, revised, proposal, [r['id'] for r in issue_rows])
    if revised['plan'] != docs['plan'] or revised['public'] != docs['public']:
        problems.append('Quality repair changed the approved plan or public document')
    if problems or proposal.get('unresolved') or proposal.get('additional_source_paths'):
        save(job/f'attempt-{attempt}'/'rework-repair-rejection.json',
             dict(issues=problems, unresolved=proposal.get('unresolved', [])))
        return None, None
    revised['spec']['round_revision'] = deepcopy(docs['plan'])
    save(job/f'attempt-{attempt}'/'rework-repair-receipt.json', dict(edits=receipts))
    for name in ['spec', 'material']:
        save(job/f'attempt-{attempt+1}'/(name+'.json'), revised[name])
        save(job/(name+'.json'), revised[name])
    return revised['spec'], revised['material']
