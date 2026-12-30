"""Audited, finite revisions of rejected SWEeper/E2E construction candidates."""
import hashlib
import json
from pathlib import Path
import shutil

from .bulk_review import save


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def snapshot_rejection(source, job, authorization=None):
    """Preserve evidence without reusing calls, verdicts, or repair budgets."""
    source, job = Path(source), Path(job)
    if (job / 'revision.json').exists():
        return revision_feedback(job)
    status = read(source / 'status.json')
    if not status['status'].startswith('rejected_'):
        raise ValueError('Only rejected candidates may enter this revision campaign')
    job.mkdir(parents=True, exist_ok=True)
    paths = [source / name for name in ['status.json', 'spec.json', 'material.json',
        'critical_review.json', 'post_critical.json', 'original-scope-review.json',
        'grading_smoke.json', 'publication.json', 'source-selection-effective.json',
        'calls/source_selection.json', 'calls/01_task.json']]
    paths += list(source.glob('attempt-*/quality.json'))
    paths += list(source.glob('calls/public_review_*.json'))
    paths = [p for p in paths if p.is_file() and not p.name.endswith(('.audit.json', '.revision.json'))]
    frozen = {}
    for path in paths:
        name = path.relative_to(source).as_posix()
        destination = job / 'prior' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)
        frozen[name] = digest(destination)
    save(job / 'revision.json', dict(version=1, source_job=str(source.resolve()),
        original_status=status['status'], evidence_sha256=frozen,
        max_quality_rounds=3, max_semantic_revisions=1,
        original_baseline_and_tests_unchanged=True,
        user_authorization=authorization or 'User requested reworking rejected SWEeper/E2E tasks on 2026-11-19'))
    return revision_feedback(job)


def revision_feedback(job):
    job = Path(job)
    record = job / 'revision.json'
    if not record.exists():
        return None
    revision = read(record)
    source = Path(revision['source_job'])
    documents = {}
    for name, expected in revision['evidence_sha256'].items():
        for path in [source / name, job / 'prior' / name]:
            if digest(path) != expected:
                raise RuntimeError('Revision provenance changed: ' + str(path))
        documents[name] = read(job / 'prior' / name)
    return dict(revision=revision, previous_status=documents.pop('status.json'),
        previous_spec=documents.pop('spec.json', None),
        previous_material=documents.pop('material.json', None), rejection_evidence=documents,
        instruction='Prior artifacts are rejected proposals, never ground truth or approved obligations. '
        'Resolve every applicable finding, preserve real public obligations, and use only current measured evidence. '
        'Original baseline and official tests cannot change. One explicit revision is allowed; this is not '
        'an unbounded retry of a terminated quality budget.')


def plan_revision(job, context):
    from .bulk_generate import call
    result = call(job, 'candidate_plan_revision_v1', '''Plan one user-authorized revision of a rejected benchmark task.
Read all prior findings and current original/source evidence. Return
{strategy:"repair_material"|"revise_spec"|"revalidate_unchanged"|"ineligible",
reason:string,findings:[{finding:string,resolution:string}],remaining_risks:[string]}.
Use repair_material only if the entire old spec is sound and test/production patch repairs suffice.
Use revise_spec if any requirement, retained guarantee, API/default/error promise or capability choice needs correction;
four fresh section calls will then define a coherent new spec. Those calls may correct defective scope, not invent
gold-only obligations or drop genuine required boundaries merely to pass tests. Use revalidate_unchanged only for
publication-only failures with sound complete material. Use ineligible if six genuinely distinct supported retirement
scenarios and meaningful preservation cannot be grounded in the original contract (or proven preexisting SWEeper APIs).
Never count missing/error/timeout outcomes as transitions, weaken unchanged original assertions, or edit the immutable
baseline. All executable candidates must pass fresh three-round quality, independent critical, scope and export smoke gates.
Historical verdicts are diagnostic evidence and cannot certify this revision.''', dict(source=context))
    if result.get('strategy') not in {'repair_material', 'revise_spec', 'revalidate_unchanged', 'ineligible'}:
        raise ValueError('Invalid revision strategy')
    feedback = context['revision_feedback']
    if result['strategy'] in {'repair_material', 'revalidate_unchanged'}:
        if not feedback.get('previous_spec') or not feedback.get('previous_material'):
            raise ValueError('Cannot retain missing prior spec/material')
    if result['strategy'] == 'revalidate_unchanged' and feedback['revision']['original_status'] != 'rejected_publication':
        raise ValueError('Only publication-only rejection may revalidate unchanged material')
    save(Path(job) / 'revision-plan.json', result)
    return result


def seed_reference(source, job):
    """Copy immutable reference caches only; all behavioral verdicts run again."""
    source, job = Path(source), Path(job)
    if (job / 'reference-seeded.json').exists():
        return
    copied = {}
    request_path = source / 'request.json'
    browser_task = request_path.exists() and read(request_path).get('kind') == 'sweeper'
    for name in ['environment.json', 'request.json', 'runtime-config.json',
                 'base-source.tar.gz', 'reference-source.tar.gz', 'original-checkout.tar.gz']:
        # A new browser campaign needs source archives staged in its own remote
        # directory. Rebuild its containers from the SAME pinned commits and
        # official image rather than carrying an environment whose archive
        # paths refer to the historical campaign. Full Git snapshot validation
        # also corrects filtered transport without changing the pinned source.
        if browser_task and name in {'environment.json', 'runtime-config.json'}:
            continue
        path = source / name
        if not path.exists():
            continue
        target = job / name
        if target.exists():
            continue
        if name == 'request.json':
            request = read(path)
            for key in ['source_paths', 'context_source_paths', 'exploration_workflow']:
                request.pop(key, None)
            save(target, request)
        else:
            shutil.copyfile(path, target)
        copied[name] = digest(target)
    if (source / 'git-source-snapshots').exists():
        shutil.copytree(source / 'git-source-snapshots', job / 'git-source-snapshots', dirs_exist_ok=True)
    for path in (source / 'registry-transport').glob('*/verified-import.json'):
        target = job / path.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    save(job / 'reference-seeded.json', dict(source_job=str(source.resolve()), copied_sha256=copied,
        copied_verdicts=False, copied_quality_attempts=False, copied_paid_calls=False,
        browser_reference_rebuilt_from_unchanged_official_pins=browser_task))
