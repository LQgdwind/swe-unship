"""Apply an operator-authored exact repair before the normal independent gates."""
import hashlib
import json
from pathlib import Path

from .contract_candidate import ContractCandidateRejected
from .contract_edits import apply_contract_edits


def contract_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def directed_repair(folder, job, spec, material):
    """A stale proposal never overwrites a newer candidate or resets its budget."""
    from .bulk_review import save
    path = Path(folder) / 'directed-repair-proposal.json'
    if not path.exists():
        return None
    request = json.loads(path.read_text(encoding='utf-8'))
    current = dict(spec_sha256=contract_digest(spec), material_sha256=contract_digest(material))
    if request.get('base') != current:
        save(Path(job) / 'directed-repair-not-applied.json', dict(
            reason='Exact proposal belongs to a different candidate; normal repair remains required',
            proposal_sha256=contract_digest(request), expected=request.get('base'), actual=current))
        return None
    proposal = request.get('proposal', {})
    if (not request.get('reason') or not isinstance(proposal, dict)
            or not proposal.get('edits') or not proposal.get('resolutions')
            or proposal.get('unresolved') != []):
        raise ContractCandidateRejected('Directed repair requires exact edits, resolutions, reason and explicit unresolved list')
    result = apply_contract_edits(spec, material, proposal)
    save(Path(job) / 'directed-repair-application.json', dict(
        proposal_path=str(path), proposal_sha256=contract_digest(request), base=current,
        result=dict(spec_sha256=contract_digest(result['spec']),
                    material_sha256=contract_digest(result['material'])),
        reason=request['reason'], independent_acceptance_granted=False,
        normal_assertion_approval_native_quality_critical_and_export_gates_required=True,
        applied_edit_receipts=result['applied_edit_receipts']))
    return result
