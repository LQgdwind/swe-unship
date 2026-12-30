"""Migrate accepted exports with preserved decisions and actual current grading."""
import hashlib
import json
from pathlib import Path
import shutil
import time

from .bulk_review import execution_gate, original_preservation_audit, save

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def fingerprint(job):
    kind = read(job / 'request.json').get('kind')
    names = ['bulk_worker.py', 'runtime_compat.py', 'bulk_export.py', 'bulk_acceptance.py']
    if kind == 'milestone':
        names += ['milestone_adapter.py', 'milestone_overlay.py']
    paths = [ROOT / 'sweflip' / name for name in
             names]
    paths += [job / name for name in ['request.json', 'spec.json', 'material.json', 'context.json',
                                     'baseline.json', 'observations.json', 'critical_review.json']]
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in paths if p.exists()}


def needed(job):
    receipt = job / 'acceptance-audit' / 'receipt.json'
    return not receipt.exists() or read(receipt).get('inputs') != fingerprint(job)


def migrate(job, remote, status):
    from .bulk_export import finish
    audit = job / 'acceptance-audit'
    pending = audit / 'pending.json'
    if not pending.exists():
        prior = read(job / 'status.json')
        if prior['status'] != 'accepted':
            raise ValueError('Only an accepted source can start an export migration')
        history = audit / time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
        history.mkdir(parents=True)
        for name in ['status.json', 'archive.json', 'request.json', 'grading_smoke.json',
                     'baseline.json', 'observations.json']:
            if (job / name).exists():
                shutil.copyfile(job / name, history / name)
        target = ROOT / prior['artifact']
        shutil.copytree(target, history / 'task')
        if (job / 'archive.json').exists():
            old_archive = ROOT / read(job / 'archive.json')['archive']
            if old_archive.exists():
                shutil.copyfile(old_archive, history / old_archive.name)
        save(pending, {'original_acceptance': prior,
                       'history': history.relative_to(job).as_posix(),
                       'reason': 'Preserve the prior acceptance and archive; audit full existing evidence, rerun actual no-op/oracle with the current worker, and regenerate the portable export. No material or spec generation.'})
    saved = read(pending)
    prior = saved['original_acceptance']
    status('auditing_acceptance', history=saved['history'])
    context, material, observations = [read(job / name) for name in
                                      ['context.json', 'material.json', 'observations.json']]
    baseline = read(job / 'baseline.json')['runs']['round1']
    critical = read(job / 'critical_review.json')
    if (context.get('repo') == 'qutebrowser/qutebrowser'
            and 'QT_QPA_PLATFORM=offscreen' in context.get('native_runner', '')
            and 'Xvfb :99' in context.get('native_runner', '')):
        # Old Qt evidence may contain fatal display teardown errors. Measure
        # the SAME frozen probes again under the verified runtime correction;
        # no new material, spec, or model calls are made during migration.
        remote.request['runtime_compatibility'] = 'qutebrowser-2020'
        save(job / 'request.json', remote.request)
        remote.sync(material)
        remote.image_ready()
        baseline = remote.execute('test', 'round1', 'upstream', 'acceptance-audit-round1-upstream')
        runs = {}
        for state in ['round1', 'round2']:
            measured = remote.execute('test', state, 'generated_all', 'acceptance-audit-' + state + '-generated-all')
            runs[state + '-generated_batch_audit'] = measured
            named = [t['id'] for block in material['groups'].values() for t in block['tests']]
            complete = measured.get('ok') and all(n in measured.get('statuses', {}) for n in named)
            for group in ['legacy_p2f', 'new_f2p', 'p2p']:
                runs[state + '-' + group] = measured if complete else remote.execute(
                    'test', state, group, 'acceptance-audit-' + state + '-' + group)
        runs['round2-upstream'] = remote.execute('test', 'round2', 'upstream', 'acceptance-audit-round2-upstream')
        observations = execution_gate(material, runs, context['original_tests']['p2p'], baseline)
        observations['runtime_reaudit'] = 'Same frozen probes; corrected offscreen Qt runtime and exact repository dependency pin'
        saved_baseline = read(job / 'baseline.json')
        saved_baseline['runs']['round1'] = baseline
        required = {n for nodes in context['original_tests'].values() for n in nodes}
        missing = {n: baseline.get('statuses', {}).get(n, 'MISSING') for n in required
                   if baseline.get('statuses', {}).get(n) != 'PASSED'}
        saved_baseline['completed_baseline_issues'] = ([{'state': 'round1', 'required': missing,
            'native_infrastructure_errors': baseline.get('native_infrastructure_errors'),
            'error': baseline.get('error')}]
            if missing or not baseline.get('ok') or baseline.get('native_infrastructure_errors')
            or 'ERROR' in baseline.get('statuses', {}).values() else [])
        save(job / 'baseline.json', saved_baseline)
        save(job / 'observations.json', observations)
    retired = set(prior.get('retired_upstream', []))
    approved = {row['test_id'] for row in critical.get('retired_upstream_tests', [])
                if row.get('reason')}
    declared = {row['test_id'] for row in material.get('upstream_reclassifications', [])}
    gate = execution_gate(material, observations['runs'], context['original_tests']['p2p'], baseline)
    original = original_preservation_audit(context['original_tests'], baseline.get('statuses', {}),
                                           observations['runs']['round2-upstream'].get('statuses', {}), retired)
    # Early exports already allowed critical-approved original F2P retirement.
    # Original P2P retirement still requires the later explicit material mapping.
    mappings_ok = (retired == approved and declared <= retired
                   and retired.intersection(context['original_tests']['p2p']) <= declared)
    clean_baseline = (baseline.get('ok') and not baseline.get('native_infrastructure_errors')
                      and 'ERROR' not in baseline.get('statuses', {}).values())
    passed = gate['passed'] and original['passed'] and mappings_ok and clean_baseline
    save(audit / 'evidence.json', {'passed': bool(passed), 'gate': gate,
                                 'original_preservation_audit': original,
                                 'critical_retirements_match': mappings_ok,
                                 'clean_completed_baseline': bool(clean_baseline),
                                 'legacy_f2p_retirements': sorted(retired - declared)})
    if not passed:
        pending.unlink()
        return {'status': 'rejected_acceptance_audit', 'reason': 'Existing frozen evidence does not satisfy the current acceptance gates',
                'audit': 'acceptance-audit/evidence.json', 'prior_acceptance': saved['history']}
    remote.sync(material)
    remote.image_ready()
    result = {k: prior[k] for k in ['counts', 'attempts', 'unexplained_upstream',
                                   'retired_upstream', 'critical_independence'] if k in prior}
    result['status'] = 'validated'
    result = finish(job, remote, context, result)
    save(audit / 'receipt.json', {'inputs': fingerprint(job), 'status': result['status'],
                                'prior_acceptance': saved['history'],
                                'smoke_rewards': result.get('smoke_rewards'),
                                'new_archive': read(job / 'archive.json') if (job / 'archive.json').exists() else None})
    pending.unlink()
    return result
