"""Opt-in construction policy for retirements intertwined with retained behavior."""
import json
from pathlib import Path

PROFILE = {
    'name': 'entangled-retirement-v1',
    'min_entrypoints': 2,
    'min_mechanisms': 3,
    'min_historical_paths': 6,
    'instruction': '''This NEW campaign targets incomplete retirement, not general implementation failure.
Choose a real historical capability intertwined with retained requirements through at least TWO
observable entrypoints and THREE concrete mechanisms (for example shared helper/state, indirect
call, fallback, inherited configuration, cache/lifecycle, serialization). Ground every mechanism
in actual source, not plausible architecture. Avoid a one-constructor switch or six input variants.
Identify SIX independent historical execution paths/contexts, each paired with a P2F behavioral
assertion. Cover retained neighbors on the SAME shared nodes with P2P to prevent deleting the
whole helper. At least three P2P witnesses must protect those shared nodes. Keep the full original
DAG; append one coherent stage with both retirement and a useful addition. Preserve the original
baseline and original assertions. Retirement must have a clear product rationale and an exact
public contract; do not invent contradictions or gold-only requirements to create difficulty.
Show why a naive single-entrypoint edit leaves residual old behavior and why deleting the shared
implementation damages retained behavior. Difficulty is a hypothesis until independently solved.
During material authoring, implement the complete correct oracle; never deliberately leave a path
behind. You are authoring candidate artifacts for a trusted controller to run AFTER this response;
you have no live tools in this API call. Return complete concrete production edits and runnable
tests. Lack of live tools or future measurements is NEVER a reason to return empty material.
Do not return the schema populated with empty collections. Required measurements and independent
approval are performed later by the controller, not by you. Respect the requested section schema:
03_added specifies ONLY the small added capability; do not rewrite the removal and test protocols.
P2F must pass before retirement and fail as named assertions after it; compile/import/setup
errors never count. New behavior and required preservation still need native execution evidence.
During independent quality/critical review, reject cosmetic parameter diversity and unsupported
coupling claims. Return the requested schema; include coupling evidence in existing explanations.'''
}

EDITORIAL_PHASE_RULE = '''The four authored spec sections are frozen during MATERIAL repair.
Pure section-placement or duplicate-prose issues, without conflicting behavioral claims, belong
to the subsequent independent critical/spec-alignment and public editorial gates. Do not block
test-quality solely on those editorial issues or ask a material-only response to rewrite the spec.
Real contradictions, missing behavior coverage, baseline conflicts, and core-scope omissions
remain blocking. All normative claims still require coverage; no claim may be silently waived.'''
PROFILE['instruction'] += '\n' + EDITORIAL_PHASE_RULE

DISTRIBUTED_RETIREMENT_RULE = '''A large fan-out from one dominating parser/configuration
branch is insufficient for this campaign: a precise edit there may completely retire the feature.
Require at least TWO concrete behavioral retirement sites (separate branches/fallbacks/state paths
or modules), with source evidence and a historical witness showing the old capability survives
an edit limited to either site. Six historical paths need not be six copied implementations.
Shared-node preservation must still constrain broad deletion. If the selected plan has only one
dominating gate and no residual mechanism, reject/replan early rather than expanding input cases.
Do not claim that an oracle's cosmetic multi-file cleanup proves distributed retirement.'''
PROFILE['instruction'] += '\n' + DISTRIBUTED_RETIREMENT_RULE


def profile_for(job):
    """Only an explicit marker on the job or its candidate root enables the policy."""
    job = Path(job)
    roots = [job]
    if job.parent.name == 'candidates':
        roots.append(job.parent.parent)
    for root in roots:
        marker = root / 'construction-profile.json'
        if marker.exists():
            value = json.loads(marker.read_text(encoding='utf-8'))
            if value.get('name') != PROFILE['name']:
                raise ValueError('Unknown explicit construction profile')
            return value
    return None


def coupling_issues(audit, material):
    issues = []
    if audit.get('passed') is not True:
        issues.append('Independent coupling reviewer did not approve')
    for key, minimum in [('entrypoints', 2), ('mechanisms', 3)]:
        rows = audit.get(key, [])
        if len({r.get('name') for r in rows if r.get('name') and r.get('source_evidence')}) < minimum:
            issues.append('Insufficient source-grounded ' + key)
    paths = audit.get('historical_paths', [])
    ids = {t['id'] for t in material['groups']['legacy_p2f']['tests']}
    witnessed = {r.get('test_id') for r in paths
                 if r.get('path') and r.get('source_evidence') and r.get('distinct_reason')}
    distinct = {r.get('path') for r in paths if r.get('test_id') in ids and r.get('distinct_reason')}
    if len(witnessed & ids) < 6 or len(distinct) < 6 or not ids.issubset(witnessed):
        issues.append('Historical path matrix must cover every actual P2F test and six distinct paths')
    preserved = {t['id'] for t in material['groups']['p2p']['tests']}
    neighbors = {r.get('test_id') for r in audit.get('shared_node_preservation', [])
                 if r.get('shared_node') and r.get('source_evidence')}
    if len(neighbors & preserved) < 3:
        issues.append('Need three actual P2P witnesses on shared implementation nodes')
    if not audit.get('single_entrypoint_residual') or not audit.get('blanket_delete_regression'):
        issues.append('Missing concrete incomplete-deletion explanations')
    return issues
