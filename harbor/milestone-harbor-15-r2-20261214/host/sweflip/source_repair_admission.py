"""Explicit read-only enrollment of rejected source drafts, never acceptance."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
FORMAT = 'sweflip.source-repair-authorization.v1'
AUTHORITY = 'root_reviewed_source_repair'
POLICY = 'repair-known-source-defects-and-defer-original-with-fixed-deletion-v1'
CURRENT_NAMES = ('spec.json', 'material.json', 'instruction.md', 'status.json',
                 'generation-source.json', 'environment.json', 'baseline.json')
HISTORICAL_NAMES = ('spec.json', 'material.json', 'instruction.md', 'status.json',
                    'validated-review.json')
_SHA = re.compile(r'[a-f0-9]{64}\Z')
_IMAGE = re.compile(r'sha256:[a-f0-9]{64}\Z')


class SourceRepairAdmissionError(ValueError):
    """An explicit reviewed enrollment is absent, incomplete or stale."""


def _fail(message):
    raise SourceRepairAdmissionError(message)


def _json(path):
    try:
        value = json.loads(path.read_text(encoding='utf8'))
    except (OSError, ValueError) as exc:
        _fail(f'Missing or invalid JSON: {path}: {exc}')
    if not isinstance(value, dict):
        _fail(f'Expected a JSON object: {path}')
    return value


def _path(value, workspace):
    path = Path(value)
    if not path.is_absolute():
        _fail(f'An absolute evidence path is required: {value}')
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        _fail(f'Missing evidence: {value}: {exc}')
    if not resolved.is_relative_to(workspace) or resolved != path.absolute():
        _fail(f'Evidence escapes its workspace or uses a link: {value}')
    if not resolved.is_file():
        _fail(f'Evidence must be a regular file: {value}')
    return resolved


def _file(path, workspace):
    path = _path(str(path), workspace)
    with path.open('rb') as stream:
        identity = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), sha256=identity, bytes=path.stat().st_size)


def _verify_file(binding, workspace):
    if not isinstance(binding, dict) or not _SHA.fullmatch(str(binding.get('sha256', ''))):
        _fail('A full path and SHA256 binding are required; summaries are not evidence')
    actual = _file(binding.get('path', ''), workspace)
    if binding != actual:
        _fail(f'Stale reviewed file binding: {actual["path"]}')
    return Path(actual['path'])


def _enrolled(identity, enrollment_path, workspace):
    if not isinstance(identity, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', identity):
        _fail('Invalid candidate ID')
    path = _path(str(enrollment_path), workspace)
    document = _json(path)
    if document.get('format') != 'sweflip.source-repair-enrollment.proposal.v1':
        _fail('Unknown source repair enrollment format')
    rows = document.get('rows')
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        _fail('Invalid enrollment rows')
    names = [row.get('id') for row in rows]
    if len(names) != len(set(names)):
        _fail('Duplicate enrollment IDs')
    matches = [row for row in rows if row.get('id') == identity]
    if len(matches) != 1:
        _fail(f'Candidate is not explicitly enrolled: {identity}')
    row = matches[0]
    source = Path(row['source_job'])
    baseline = Path(row['historical_fixed_deletion_baseline']['directory'])
    for folder in [source, baseline]:
        if (not folder.is_absolute() or not folder.is_dir()
                or folder.resolve() != folder.absolute()
                or not folder.resolve().is_relative_to(workspace/'runs')
                or folder.name != identity):
            _fail(f'Invalid enrolled source/baseline directory: {folder}')
    return path, row, source, baseline


def _observed_json_files(source, audit):
    """Freeze new/unknown JSON as well as completed nested review outputs."""
    files = set()
    for folder in [source, audit]:
        if not folder.is_dir():
            continue
        files.update(folder.glob('*.json'))
        for child in folder.iterdir():
            if child.is_dir() and (child.name.startswith('attempt-')
                    or child.name in {'calls', 'scoped-release'}):
                files.update(child.rglob('*.json'))
    return sorted(files, key=lambda p: str(p))


def _canonical_statuses(baseline):
    statuses = baseline.get('statuses')
    if not statuses:
        statuses = baseline.get('runs', {}).get('round1', {}).get('statuses')
    return statuses


def _issue_fragments(value):
    """Yield literal issue strings and JSON pointers from authoritative documents.

    Review inventories are deliberately broader than defect inputs. Never infer a
    defect from arbitrary configuration, successful evidence or an unknown file.
    """
    containers = {'findings', 'issues', 'required_issues', 'pending_findings',
                  'blockers', 'errors', 'conflicts',
                  'coverage_gaps', 'needed_paths', 'uncovered_requirements',
                  'undeclared_tests'}
    text_keys = {'finding', 'finding_verbatim', 'reason', 'issue', 'message',
                 'description', 'detail', 'error'}

    def pointer(parent, key):
        return parent+'/'+str(key).replace('~', '~0').replace('/', '~1')

    def issue(node, location):
        if isinstance(node, str):
            if node.strip():
                yield location, node
        elif isinstance(node, list):
            for index, child in enumerate(node):
                yield from issue(child, pointer(location, index))
        elif isinstance(node, dict):
            for key, child in node.items():
                if key in text_keys and isinstance(child, str):
                    yield from issue(child, pointer(location, key))
                elif key in containers or key == 'detail':
                    yield from issue(child, pointer(location, key))

    def walk(node, location=''):
        if isinstance(node, list):
            for index, child in enumerate(node):
                yield from walk(child, pointer(location, index))
        elif isinstance(node, dict):
            for key, child in node.items():
                target = pointer(location, key)
                if (key in containers or key == 'error'
                        or key == 'detail' and ('id' in node or 'source' in node)):
                    yield from issue(child, target)
                else:
                    yield from walk(child, target)
    yield from walk(value)


def _feedback_issues(reviews):
    issues = {}
    for path, review in reviews.items():
        for pointer, text in _issue_fragments(json.loads(review['text'])):
            reference = dict(source=path, json_pointer=pointer,
                             file_sha256=review['file_sha256'])
            if text in issues:
                issues[text]['source_references'].append(reference)
                continue
            identity = hashlib.sha256(text.encode('utf8')).hexdigest()
            issues[text] = dict(id='original-source-audit-'+identity,
                **reference, finding=text, finding_verbatim=text,
                source_references=[reference])
    return list(issues.values())


def _parallel_reads(read, values):
    # map yields in input order, independent of completion order. Keep every
    # full file hash and path check; only the independent reads are parallel.
    with ThreadPoolExecutor(max_workers=8) as readers:
        return list(readers.map(read, values))


def _snapshot(identity, enrollment_path, workspace):
    path, row, source, historical = _enrolled(identity, enrollment_path, workspace)
    def files(paths):
        return _parallel_reads(lambda evidence: _file(evidence, workspace), paths)

    initial = files([source/name for name in CURRENT_NAMES]
                    + [historical/name for name in HISTORICAL_NAMES])
    current = dict(zip(CURRENT_NAMES, initial[:len(CURRENT_NAMES)]))
    baseline = dict(zip(HISTORICAL_NAMES, initial[len(CURRENT_NAMES):]))
    old_status = _json(historical/'status.json')
    approval = _json(historical/'validated-review.json')
    if old_status.get('status') != 'accepted' or approval.get('status') != 'validated':
        _fail('Historical fixed-scope documents lack their old approval proof')
    delivery = old_status.get('delivery', {})
    if not delivery.get('delivery_hash_verified') or not _SHA.fullmatch(str(delivery.get('sha256', ''))):
        _fail('Historical delivery lacks its original verified SHA256')
    archive = _file(workspace/delivery.get('archive', '_missing'), workspace)
    if archive['sha256'] != delivery['sha256']:
        _fail('Historical delivery archive differs from the old approved delivery')
    spec = _json(historical/'spec.json')
    requirements = spec.get('sections', {}).get('02_changes', {}).get('requirements', [])
    requirement_ids = [r.get('id') for r in requirements if isinstance(r, dict)]
    if (len(requirement_ids) != len(requirements) or not requirement_ids
            or any(not isinstance(i, str) or not i for i in requirement_ids)
            or len(requirement_ids) != len(set(requirement_ids))):
        _fail('Historical deletion scope has no unambiguous fixed requirement IDs')
    environment = _json(source/'environment.json')
    for name in ['original_image_id', 'reference_image_id']:
        if not _IMAGE.fullmatch(str(environment.get(name, ''))):
            _fail(f'Current draft lacks pinned environment metadata: {name}')
    canonical = _canonical_statuses(_json(source/'baseline.json'))
    if not isinstance(canonical, dict) or not canonical:
        _fail('Current draft lacks a canonical baseline identity inventory')
    for name in ['generation-source.json', 'spec.json', 'material.json', 'status.json']:
        _json(source/name)
    audit = workspace/'runs/post71-contract-audit-20261120'/identity
    observed = files(_observed_json_files(source, audit))
    declared = row.get('authoritative_rejection_and_resolution_files', [])
    opinion_paths = {Path(r['path']) for r in declared}
    if not opinion_paths or source/'status.json' not in opinion_paths:
        _fail('Enrollment omits complete original rejection evidence')
    def opinion(binding):
        evidence = _verify_file(binding, workspace)
        if not (evidence.is_relative_to(source) or evidence.is_relative_to(audit)):
            _fail('An opinion is outside its enrolled source/audit directory')
        return _file(evidence, workspace)

    opinions = _parallel_reads(opinion, declared)
    return dict(id=identity, policy_id=POLICY, enrollment_file=_file(path, workspace),
        source_job=str(source), historical_baseline_directory=str(historical),
        current_draft_files=current, historical_fixed_baseline_files=baseline,
        historical_delivery_archive=archive, fixed_requirement_ids=requirement_ids,
        rejection_opinion_files=sorted(opinions, key=lambda r: r['path']),
        observed_review_files=observed)


def review_request(candidate_id, enrollment_path, *, workspace_root=ROOT):
    """Create a concrete review snapshot; it does not authorize admission."""
    workspace = Path(workspace_root).resolve()
    return dict(format=FORMAT, authority=AUTHORITY, explicitly_reviewed=False,
                binding=_snapshot(candidate_id, enrollment_path, workspace))


def load_source_repair_admission(candidate_id, enrollment_path, authorization_path, *, workspace_root=ROOT):
    """Return complete read-only inputs for one explicitly reviewed enrollment."""
    workspace = Path(workspace_root).resolve()
    if authorization_path is None:
        _fail('Explicit root-reviewed source repair authorization is required')
    authorization = _json(_path(str(authorization_path), workspace))
    if authorization.get('format') != FORMAT or authorization.get('authority') != AUTHORITY:
        _fail('Unrecognized root source repair authorization')
    records = authorization.get('records')
    if not isinstance(records, list) or any(not isinstance(r, dict) for r in records):
        _fail('Authorization must explicitly enumerate reviewed records')
    ids = [r.get('binding', {}).get('id') for r in records]
    if len(ids) != len(set(ids)):
        _fail('Duplicate authorization IDs')
    matches = [r for r in records if r.get('binding', {}).get('id') == candidate_id]
    if len(matches) != 1 or matches[0].get('explicitly_reviewed') is not True:
        _fail(f'Candidate has no explicit root-reviewed record: {candidate_id}')
    record = matches[0]
    if record.get('authority') != AUTHORITY or record.get('format') != FORMAT:
        _fail('Reviewed record has an invalid authority or format')
    actual = _snapshot(candidate_id, enrollment_path, workspace)
    if record.get('binding') != actual:
        _fail('Stale source repair authorization: metadata, baseline or complete review inventory changed')
    reviews = {}
    for binding in actual['rejection_opinion_files']:
        path = _verify_file(binding, workspace)
        reviews[str(path)] = dict(file_sha256=binding['sha256'], text=path.read_bytes().decode('utf8'))
    # Close the read/check interval before returning any purportedly reviewed text.
    if _snapshot(candidate_id, enrollment_path, workspace) != actual:
        _fail('Stale source repair authorization: evidence changed during loading')
    return dict(candidate_id=candidate_id, policy_id=POLICY,
        frozen_fixed_baseline_paths={k:v['path'] for k,v in actual['historical_fixed_baseline_files'].items()},
        current_draft_paths={k:v['path'] for k,v in actual['current_draft_files'].items()},
        complete_feedback=dict(original_job=actual['source_job'],
            original_status=_json(Path(actual['current_draft_files']['status.json']['path']))['status'],
            historical_baseline_is_current_acceptance=False,
            source_defects_remain_unresolved_until_new_independent_verification=True,
            published_alignment_and_portable_approval_are_proposal_evidence_only=True,
            required_issues=_feedback_issues(reviews),
            exact_reviews=reviews,
            supporting_evidence=[binding for binding in actual['observed_review_files']
                                 if binding['path'] not in reviews],
            rule='Repair every real original audit defect and defer original functionality while keeping historical deletion intent fixed. Historical baseline/delivery constrain intent only. Run all current independent semantic, assertion, native, critical, public, final, export and image-checkpoint gates; no prior source acceptance is inferred.'),
        authorization_binding=actual, accepted=False)


def verify_construction_admission(row, job=None):
    """Recheck explicit draft authority when starting/resuming construction."""
    configuration=row.get('source_repair_admission')
    if configuration is None:
        source=Path(row['source_job'])
        if _json(source/'status.json').get('status')!='accepted':
            _fail('Source task is not accepted: '+str(source))
        return None
    proposal=load_source_repair_admission(row['id'],configuration['enrollment_path'],
        configuration['authorization_path'])
    if Path(proposal['authorization_binding']['source_job']).resolve()!=Path(row['source_job']).resolve():
        _fail('Source repair admission is bound to another source directory')
    if job is not None and _json(Path(job)/'source-repair-admission.json')!=proposal:
        _fail('Staged source repair admission is missing or stale')
    return proposal
