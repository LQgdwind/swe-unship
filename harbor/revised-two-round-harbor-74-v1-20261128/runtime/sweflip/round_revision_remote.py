"""Reference-only snapshots and fail-closed scoring for revised two-round tasks.

The reduced completion is construction evidence, never a solver start image.
Solvers still start from the immutable original image, then retain their own
first-round implementation for round two. This module does not change any
existing benchmark, native driver, or test body.
"""
from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import uuid

from .bulk_review import save


def restore_revision_runtime(remote, source_job, plan):
    """Restore pinned source/runtime prerequisites into a new campaign job.

    SWEeper's construction adapter reads frozen source archives independently
    of its Docker image. Revised snapshots must bind both paths to the same
    production bytes; original full/base archives remain immutable.
    """
    source_job = Path(source_job)
    remote.request.pop('enable_reviewed_subcase_retirements', None)
    remote.request.pop('assertion_repair_approval', None)
    if remote.request.get('kind') != 'sweeper':
        return dict(kind=remote.request.get('kind'), phase_flags_reset=True)
    mode = plan.get('mode')
    reduction = production_patch(plan.get('completion_reduction', {}))
    if mode not in {'expanded_delete', 'defer_and_delete'}:
        raise ValueError('Unsupported SWEeper round revision mode')
    if mode == 'defer_and_delete' and not any(reduction.values()):
        raise ValueError('SWEeper deferral needs an executable first-round reduction')
    if mode == 'expanded_delete' and any(reduction.values()):
        raise ValueError('A deletion-only task cannot change its first-round reference')
    environment_path = remote.job / 'environment.json'
    environment = json.loads(environment_path.read_text(encoding='utf-8'))
    if environment.get('host') != remote.host:
        raise ValueError('SWEeper revised runtime must stay on the original pinned host')
    for attribute, key in [('base_image', 'base_image_id'), ('browser_image', 'browser_image_id'),
                           ('reference_image', 'reference_image_id')]:
        value = environment.get(key)
        if not isinstance(value, str) or not re.fullmatch(r'sha256:[a-f0-9]{64}', value):
            raise ValueError('Missing immutable SWEeper runtime image: ' + key)
        setattr(remote, attribute, value)
    for state in ['base', 'reference']:
        source = source_job / (state + '-source.tar.gz')
        target = remote.job / source.name
        if not source.is_file():
            raise ValueError('Frozen SWEeper construction archive is absent: ' + str(source))
        if source.resolve() != target.resolve():
            if target.exists() and hashlib.sha256(target.read_bytes()).digest() != hashlib.sha256(source.read_bytes()).digest():
                raise ValueError('Revised SWEeper construction archive changed: ' + target.name)
            if not target.exists():
                shutil.copy2(source, target)
    # Reuse the complete Git-blob inventory. Never fetch a new checkout merely
    # because this is a new campaign directory.
    target_root = remote.job / 'git-source-snapshots'
    target_root.mkdir(parents=True, exist_ok=True)
    for name in ['manifest.json', 'base.tar.gz', 'reference.tar.gz']:
        source = source_job / 'git-source-snapshots' / name
        target = target_root / name
        if not source.is_file():
            raise ValueError('Frozen SWEeper complete-source evidence is absent: ' + str(source))
        if source.resolve() != target.resolve():
            if target.exists() and target.read_bytes() != source.read_bytes():
                raise ValueError('Revised SWEeper Git-source evidence changed: ' + name)
            if not target.exists():
                shutil.copy2(source, target)
    from .sweeper_sources import ensure_sources
    evidence = ensure_sources(remote)
    runtime_path = source_job / 'runtime-config.json'
    if runtime_path.exists():
        runtime = json.loads(runtime_path.read_text(encoding='utf-8'))
        if runtime.get('original_image_id') != environment.get('original_image_id'):
            raise ValueError('SWEeper product command belongs to a different original image')
        remote.original_runtime_config = {'Entrypoint': runtime.get('entrypoint'), 'Cmd': runtime.get('command')}
        if runtime_path.resolve() != (remote.job / 'runtime-config.json').resolve():
            shutil.copy2(runtime_path, remote.job / 'runtime-config.json')
    remote.shell(['mkdir', '-p', remote.remote])
    archives = {}
    for state in ['base', 'reference']:
        path = remote.job / (state + '-source.tar.gz')
        subprocess.run(['scp', '-q', str(path), remote.host + ':' + remote.remote + '/' + path.name],
            check=True, timeout=7200)
        expected = hashlib.sha256(path.read_bytes()).hexdigest()
        actual = remote.shell(['sha256sum', remote.remote + '/' + path.name]).split()[0]
        if actual != expected:
            raise ValueError('SWEeper construction archive upload differs: ' + path.name)
        archives[state] = dict(sha256=expected, complete_source_commit=evidence[state]['commit'])
    from .sweeper_revision_sources import initialize_bindings
    initialize_bindings(remote, archives)
    receipt = dict(kind='sweeper', mode=mode, phase_flags_reset=True,
        immutable_images_restored=True, archives=archives, source_job=str(source_job))
    save(remote.job / 'round-revision-runtime.json', receipt)
    return receipt


def production_patch(patch):
    """Validate a bounded, exact production-file edit set before remote access."""
    if not isinstance(patch, dict):
        raise ValueError('Completion patch must be an object')
    result = {key: deepcopy(patch.get(key, default)) for key, default in [
        ('reference_edits', []), ('reference_create_files', {}),
        ('reference_delete_files', [])]}
    if not isinstance(result['reference_edits'], list) or not isinstance(result['reference_delete_files'], list):
        raise ValueError('Completion edits and deletions must be lists')
    paths = []
    for edit in result['reference_edits']:
        if not isinstance(edit, dict) or not all(isinstance(edit.get(k), str) for k in ['path', 'old', 'new']):
            raise ValueError('Completion edit needs path, old and new strings')
        if not edit['old'] or edit['old'] == edit['new']:
            raise ValueError('Completion edit must have a nonempty changed anchor')
        paths.append(edit['path'])
    if not isinstance(result['reference_create_files'], dict):
        raise ValueError('Created production files must be an object')
    if not all(isinstance(v, str) for v in result['reference_create_files'].values()):
        raise ValueError('Created production files must contain text')
    paths += list(result['reference_create_files']) + list(result['reference_delete_files'])
    for name in paths:
        if not isinstance(name, str) or not name or '\\' in name or ':' in name:
            raise ValueError('Invalid production path')
        path = PurePosixPath(name)
        if not path.parts or path.is_absolute() or str(path) != name or any(p in {'.', '..'} for p in path.parts):
            raise ValueError('Production paths must be normalized relative paths')
        if any(p.lower() in {'tests', 'test', '__tests__', '.git', 'solution', 'verifier'} for p in path.parts) or path.name.startswith('test_'):
            raise ValueError('Completion patch cannot alter tests or Git metadata: ' + name)
        if path.name in {'setup.sh', 'solve.sh', 'grader.py', 'test.sh', 'request.json', 'material.json'}:
            raise ValueError('Completion patch cannot alter evaluation/setup: ' + name)
    existing = {x['path'] for x in result['reference_edits']} | set(result['reference_delete_files'])
    if existing & set(result['reference_create_files']):
        raise ValueError('A production path cannot be created and edited/deleted')
    if set(result['reference_delete_files']) & {x['path'] for x in result['reference_edits']}:
        raise ValueError('A production path cannot be edited and deleted')
    if len(set(result['reference_delete_files'])) != len(result['reference_delete_files']):
        raise ValueError('Duplicate deleted production path')
    return result


_PATCH_PROGRAM = r'''
import hashlib,json,pathlib,sys
root=pathlib.Path(sys.argv[1])
patch=json.loads(pathlib.Path(sys.argv[2]).read_text(encoding='utf-8') if len(sys.argv)>3 and sys.argv[3]=='--patch-file' else sys.argv[2]); receipt={}
def file(name):
 p=root/name
 if p.is_symlink() or any(q.is_symlink() for q in p.parents if q!=root.parent):
  raise ValueError('Symlink production path: '+name)
 return p
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
for edit in patch['reference_edits']:
 p=file(edit['path']); before=p.read_bytes(); text=before.decode('utf-8')
 normalized=False
 if text.count(edit['old'])!=1 and '\r\n' in text:
  # Agent/native text readers normalize CRLF. Permit precisely that same
  # representation, never whitespace/content fuzzing or a nonunique anchor.
  canonical=text.replace('\r\n','\n')
  if canonical.count(edit['old'])==1:text=canonical;normalized=True
 if text.count(edit['old'])!=1:raise ValueError('Nonunique production anchor: '+edit['path'])
 receipt.setdefault(edit['path'],{'before':digest(p)})
 if normalized:receipt[edit['path']]['input_newline_normalization']='CRLF-to-LF exact anchor'
 p.write_bytes(text.replace(edit['old'],edit['new'],1).encode('utf-8'))
 receipt[edit['path']]['after']=digest(p)
for name,body in patch['reference_create_files'].items():
 p=file(name)
 if p.exists():raise ValueError('Production creation already exists: '+name)
 p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(body.encode('utf-8'))
 receipt[name]={'before':None,'after':digest(p)}
for name in patch['reference_delete_files']:
 p=file(name)
 if not p.is_file():raise ValueError('Missing production deletion: '+name)
 receipt[name]={'before':digest(p),'after':None};p.unlink()
print(json.dumps(receipt,sort_keys=True))
'''


def apply_host_patch(remote, work, patch, folder, *, timeout=7200):
    """Transport full-file patches without Windows or Linux argument limits."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    payload = folder / 'production-patch.json'
    save(payload, patch)
    target = work + '/.sweflip-production-patch-' + uuid.uuid4().hex + '.json'
    subprocess.run(['scp', '-q', str(payload), remote.host + ':' + target],
        check=True, timeout=timeout)
    expected = hashlib.sha256(payload.read_bytes()).hexdigest()
    actual = remote.shell(['sha256sum', target], timeout=timeout).split()[0]
    if actual != expected:
        raise ValueError('Production patch upload differs from exact local bytes')
    return json.loads(remote.shell(['python3', '-c', _PATCH_PROGRAM, work,
        target, '--patch-file'], timeout=timeout))


def build_reference_snapshot(remote, source_image, patch, *, label='reduced-round1', timeout=7200):
    """Apply exact production changes in a fresh reference clone and freeze it.

    Copies only changed files through the trusted host, so SWEeper images need
    no added Python runtime. Frozen original images and source snapshots stay
    untouched. The local receipt binds every changed file's before/after bytes.
    """
    patch = production_patch(patch)
    identity = hashlib.sha256(json.dumps(dict(source_image=source_image, patch=patch,
        protocol='round-revision-reference-v1'), sort_keys=True).encode()).hexdigest()
    folder = remote.job / 'round-revision' / label
    receipt_path = folder / 'snapshot.json'
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        if receipt.get('identity') != identity:
            raise ValueError('Snapshot label already binds different production changes')
        try:
            image = json.loads(remote.shell(['docker', 'image', 'inspect', receipt['image_id']]))[0]
        except RuntimeError as error:
            if 'No such image' not in str(error):
                raise
            receipt_path.rename(receipt_path.with_name('snapshot-missing-image-' + uuid.uuid4().hex + '.json'))
        else:
            if image['Id'] != receipt['image_id']:
                raise ValueError('Snapshot image identity differs')
            if remote.request.get('kind') == 'sweeper':
                from .sweeper_revision_sources import bind_snapshot_archive
                bind_snapshot_archive(remote, source_image, patch, receipt, folder, timeout=timeout)
                save(receipt_path, receipt)
            return receipt
    actual = json.loads(remote.shell(['docker', 'image', 'inspect', source_image]))[0]['Id']
    if source_image != actual:
        raise ValueError('Reference snapshot source must use an immutable image ID')
    if remote.request.get('kind') == 'sweeper':
        from .sweeper_revision_sources import image_binding
        # Refuse creating an unpaired image, even before touching Docker source.
        image_binding(remote, source_image)
    root = '/workspace/product' if remote.request.get('kind') == 'sweeper' else '/app'
    token = uuid.uuid4().hex[:12]
    container = 'niufang-sweflip-revision-' + token
    work = remote.remote + '/round-revision/' + token
    remote.shell(['mkdir', '-p', work])
    touched = sorted({e['path'] for e in patch['reference_edits']} |
        set(patch['reference_create_files']) | set(patch['reference_delete_files']))
    started = False
    try:
        remote.shell(['docker', 'run', '-d', '--network', 'none', '--name', container,
            '--label', 'sweflip.owner=niufang', '--entrypoint', '/bin/sh', actual,
            '-c', 'exec sleep 2147483647'])
        started = True
        for name in touched:
            parts = PurePosixPath(name).parts
            for count in range(1, len(parts) + 1):
                component = root + '/' + '/'.join(parts[:count])
                remote.shell(['docker', 'exec', container, '/bin/sh', '-c',
                    'test ! -L "$1"', 'sweflip-revision', component])
            target = work + '/' + name
            remote.shell(['mkdir', '-p', str(PurePosixPath(target).parent)])
            if name in patch['reference_create_files']:
                remote.shell(['docker', 'exec', container, '/bin/sh', '-c',
                    'test ! -e "$1"', 'sweflip-revision', root + '/' + name])
            else:
                remote.shell(['docker', 'cp', container + ':' + root + '/' + name, target], timeout=timeout)
        changes = apply_host_patch(remote, work, patch, folder, timeout=timeout)
        for name in touched:
            if name in patch['reference_delete_files']:
                remote.shell(['docker', 'exec', container, 'rm', '--', root + '/' + name])
            else:
                remote.shell(['docker', 'exec', container, 'mkdir', '-p',
                    str(PurePosixPath(root + '/' + name).parent)])
                remote.shell(['docker', 'cp', work + '/' + name,
                    container + ':' + root + '/' + name], timeout=timeout)
        image = remote.shell(['docker', 'commit', container], timeout=timeout).strip()
        actual_output = json.loads(remote.shell(['docker', 'image', 'inspect', image]))[0]['Id']
        receipt = dict(identity=identity, image_id=actual_output, source_image_id=actual,
            production_changes=changes, purpose='construction_reference_only',
            solver_start='immutable_original_image', solver_round2='own_round1_snapshot',
            original_images_unchanged=True, network='none')
        if remote.request.get('kind') == 'sweeper':
            from .sweeper_revision_sources import bind_snapshot_archive
            bind_snapshot_archive(remote, source_image, patch, receipt, folder, timeout=timeout)
        save(receipt_path, receipt)
        return receipt
    finally:
        if started:
            remote.shell(['docker', 'rm', '-f', container])


@contextmanager
def reference_snapshot(remote, image_id):
    """Temporarily evaluate a reference or solver snapshot without applying it."""
    previous = remote.reference_image
    remote.reference_image = image_id
    try:
        yield remote
    finally:
        remote.reference_image = previous


def prepare_reduced_reference(remote, plan, *, source_image=None):
    """Create a private first-round witness, leaving the remote's image intact."""
    source_image = source_image or remote.reference_image
    patch = production_patch(plan.get('completion_reduction', {}))
    has_patch = any(patch.values())
    if plan.get('mode') == 'defer_and_delete' and not has_patch:
        raise ValueError('Deferral needs an executable first-round reduction')
    if plan.get('mode') == 'expanded_delete' and has_patch:
        raise ValueError('A deletion-only task cannot change its first-round reference')
    if plan.get('mode') not in {'defer_and_delete', 'expanded_delete'}:
        raise ValueError('Unsupported round revision mode')
    if not has_patch:
        return dict(image_id=source_image, source_image_id=source_image,
            production_changes={}, purpose='construction_reference_only',
            solver_start='immutable_original_image', solver_round2='own_round1_snapshot',
            original_images_unchanged=True)
    identity = hashlib.sha256(json.dumps(dict(source_image=source_image, patch=patch,
        protocol='round-revision-reference-v1'), sort_keys=True).encode()).hexdigest()
    # Keep the original receipt reusable, but never overwrite it when an agent
    # changes the reduction after receiving review feedback.
    label='reduced-round1'
    existing=remote.job/'round-revision'/label/'snapshot.json'
    if existing.exists() and json.loads(existing.read_text(encoding='utf-8')).get('identity')!=identity:
        label+='-'+identity[:20]
    return build_reference_snapshot(remote, source_image, patch, label=label)


def project_upstream_result(result, plan, phase, *, include_retired=True, receipt_path=None):
    """Expose phase-applicable IDs with complete, unmodified raw evidence.

    Round two includes retired IDs by default so construction can verify their
    pass-to-fail transitions. Scoring uses only the required IDs. No actual
    outcome or adapter ``ok`` value is changed by this projection.
    """
    if phase not in {1, 2}:
        raise ValueError('Phase must be 1 or 2')
    field = 'round' + str(phase)
    allowed = {'required'} | ({'retired'} if phase == 2 and include_retired else set())
    rows = plan.get('upstream_tests', [])
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError('Plan lacks an upstream test inventory')
    ids = [row['id'] for row in rows if row.get(field) in allowed]
    if len({row.get('id') for row in rows}) != len(rows):
        raise ValueError('Duplicate upstream inventory identity')
    raw = deepcopy(result)
    statuses = result.get('statuses', {})
    projected = deepcopy(result)
    projected['statuses'] = {name: statuses.get(name, 'MISSING') for name in ids}
    structural = {name: state for name, state in statuses.items()
        if state not in {'PASSED', 'FAILED'}}
    if structural:
        errors = list(projected.get('native_infrastructure_errors') or [])
        errors.append('Invalid native outcomes in full unfiltered phase observations: ' +
            json.dumps(structural, sort_keys=True))
        projected['native_infrastructure_errors'] = errors
    projected['round_revision_projection'] = dict(phase=phase, selected_ids=ids,
        full_native_result=raw,
        excluded_statuses={name: state for name, state in statuses.items() if name not in set(ids)},
        actual_outcomes_unchanged=True,
        reason='Explicit phase obligation inventory; complete native evidence retained')
    if receipt_path is not None:
        save(receipt_path, projected)
    return projected


def score_required(result, required_ids, *, expected='PASSED'):
    """Select contractual obligations without hiding any harness/native error."""
    if expected not in {'PASSED', 'FAILED'}:
        raise ValueError('Expected outcome must be PASSED or FAILED')
    required_ids = list(required_ids)
    if len(set(required_ids)) != len(required_ids):
        raise ValueError('Duplicate required test identity')
    statuses = result.get('statuses', {})
    wrong = {name: statuses.get(name, 'MISSING') for name in required_ids
        if statuses.get(name) != expected}
    # Even deferred IDs cannot hide ERROR/MISSING or malformed native statuses.
    structural = {name: state for name, state in statuses.items()
        if state not in {'PASSED', 'FAILED'}}
    infrastructure = result.get('native_infrastructure_errors') or result.get('error')
    return dict(passed=result.get('ok') is True and not infrastructure and not structural and not wrong,
        expected=len(required_ids), desired=expected,
        counts=dict(Counter(statuses.get(name, 'MISSING') for name in required_ids)),
        failures=wrong, infrastructure_errors=infrastructure,
        unexpected_native_statuses=structural,
        excluded_observation_count=len(set(statuses) - set(required_ids)))
