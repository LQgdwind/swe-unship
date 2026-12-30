"""Portable native task packages and actual no-op/oracle grading smoke runs."""
import json
from pathlib import Path
import shutil
import hashlib
import subprocess
import tarfile
from .bulk_review import save

ROOT = Path(__file__).resolve().parents[1]


def archive_task(job, target, remote, acceptance):
    """Deliver portable artifacts plus construction evidence to personal CFS."""
    save(job / 'acceptance.json', acceptance)
    artifact_dir = ROOT / 'artifacts'
    artifact_dir.mkdir(exist_ok=True)
    archive = artifact_dir / ('sweflip-' + job.name + '.tar.gz')
    with tarfile.open(archive, 'w:gz') as tf:
        tf.add(target, arcname=job.name + '/task')
        for path in job.rglob('*'):
            if (path.is_file() and path.suffix not in {'.gz', '.lock', '.pyc'}
                    and '__pycache__' not in path.parts):
                tf.add(path, arcname=job.name + '/construction/' + path.relative_to(job).as_posix())
        for folder in ['sweflip', 'scripts']:
            for path in (ROOT / folder).glob('*.py'):
                tf.add(path, arcname=job.name + '/pipeline/' + folder + '/' + path.name)
        for name in ['policy.json', 'sources.lock.json']:
            tf.add(ROOT / 'data' / name, arcname=job.name + '/pipeline/data/' + name)
    with archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    destination = remote.remote + '/' + archive.name
    subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', str(archive), remote.host + ':' + destination],
                   check=True, timeout=300)
    info = {'archive': archive.relative_to(ROOT).as_posix(), 'sha256': digest,
            'bytes': archive.stat().st_size, 'shared_path': destination}
    save(job / 'archive.json', info)
    return info


def finish(job, remote, context, result):
    job = Path(job)
    material = json.loads((job / 'material.json').read_text(encoding='utf-8'))
    request = remote.request
    request['graded_original_tests'] = sorted(set(context['original_tests']['p2p'] + context['original_tests']['f2p']
                                                + context['original_tests'].get('completed_only', []))
                                               - set(result.get('retired_upstream', [])))
    save(job / 'request.json', request)
    remote.sync(material)
    # Execute the SAME final acceptance suites together, including retained original tests.
    smoke = {name: remote.execute('grade', state, label='grade-' + name)
             for name, state in [('noop', 'round1'), ('oracle', 'round2')]}
    save(job / 'grading_smoke.json', smoke)
    if smoke['noop'].get('reward') != 0 or smoke['oracle'].get('reward') != 1:
        return {**result, 'status': 'rejected_grading_smoke', 'smoke_rewards': {n: s.get('reward') for n, s in smoke.items()}}
    target = ROOT / 'tasks' / job.name
    target.mkdir(parents=True, exist_ok=True)
    for name in ['spec.json', 'critical_review.json', 'post_critical.json', 'grading_smoke.json', 'environment.json']:
        if (job / name).exists():
            shutil.copyfile(job / name, target / name)
    spec = json.loads((job / 'spec.json').read_text(encoding='utf-8'))
    (target / 'instruction.md').write_text('# SWE Flip\n\n' + json.dumps(spec, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    payload = target / 'tests' / 'payload'
    payload.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / 'sweflip/bulk_worker.py', payload / 'worker.py')
    shutil.copyfile(ROOT / 'sweflip/runtime_compat.py', payload / 'runtime_compat.py')
    shutil.copyfile(ROOT / 'sweflip/full_reference.py', payload / 'full_reference.py')
    if request['kind'] == 'milestone':
        shutil.copyfile(ROOT / 'sweflip/milestone_adapter.py', payload / 'milestone_adapter.py')
    shutil.copytree(remote.upstream, payload / 'upstream', dirs_exist_ok=True)
    hidden = {**material, 'reference_edits': [], 'reference_create_files': {}, 'reference_delete_files': []}
    save(payload / 'material.json', hidden)
    save(payload / 'request.json', {**request, 'prepared_baseline': True})
    environment = target / 'environment'
    environment.mkdir(exist_ok=True)
    if request['kind'] == 'pro':
        (environment / 'upstream').mkdir(exist_ok=True)
        shutil.copyfile(remote.upstream / 'solution/gold_patch.diff', environment / 'upstream/gold.patch')
        shutil.copyfile(remote.upstream / 'tests/test_patch.patch', environment / 'upstream/test.patch')
        setup = ('COPY upstream /tmp/sweflip-upstream\n'
                 'RUN git apply /tmp/sweflip-upstream/gold.patch && git apply /tmp/sweflip-upstream/test.patch\n')
    else:
        setup = 'RUN git checkout --detach ' + request['end_ref'] + '\n'
        if request.get('construction_scope') == 'complete_workspace':
            shutil.copyfile(ROOT / 'sweflip/full_reference.py', environment / 'full_reference.py')
            save(environment / 'full-reference-request.json', request)
            shutil.copyfile(remote.upstream / 'metadata.json', environment / 'full-reference-metadata.json')
            for name in ['reference-resolutions.json', 'original-completion-repairs.json']:
                path = remote.upstream / name
                save(environment / name, json.loads(path.read_text(encoding='utf-8')) if path.exists() else [])
            for name in ['harness', 'pathspec']:
                source = remote.upstream / name
                if source.is_dir():
                    shutil.copytree(source, environment / name, dirs_exist_ok=True,
                                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            shutil.copyfile(remote.upstream / 'ast-grep-linux', environment / 'ast-grep-linux')
            dependency_setup = ''
            for name in ['original-test-integration.json', 'original-test-snapshot-selection.json',
                         'original-prepared-source-selection.json',
                         'original-contract-supersessions.json', 'original-contract-evolutions.json',
                         'original-preservation-audits.json', 'original-contract-lifecycle-provenance.json']:
                if (remote.upstream / name).exists():
                    shutil.copyfile(remote.upstream / name, environment / name)
                    dependency_setup += 'COPY ' + name + ' /opt/sweflip-reference/\n'
            if (remote.upstream / 'full-reference-dependency-lock.json').exists():
                for name in ['full-reference-dependency-lock.json', 'full-reference-yarn.lock']:
                    shutil.copyfile(remote.upstream / name, environment / name)
                dependency_setup += 'COPY full-reference-dependency-lock.json full-reference-yarn.lock /opt/sweflip-reference/\n'
            if (remote.upstream / 'full-reference-completed-lock.json').exists():
                for name in ['full-reference-completed-lock.json', 'full-reference-completed-yarn.lock']:
                    shutil.copyfile(remote.upstream / name, environment / name)
                dependency_setup += 'COPY full-reference-completed-lock.json full-reference-completed-yarn.lock /opt/sweflip-reference/\n'
            if (remote.upstream / 'full-reference-completed-cargo-lock.json').exists():
                for name in ['full-reference-completed-cargo-lock.json', 'full-reference-completed-Cargo.lock']:
                    shutil.copyfile(remote.upstream / name, environment / name)
                dependency_setup += 'COPY full-reference-completed-cargo-lock.json full-reference-completed-Cargo.lock /opt/sweflip-reference/\n'
            setup = ('COPY full_reference.py full-reference-request.json full-reference-metadata.json reference-resolutions.json original-completion-repairs.json /opt/sweflip-reference/\n'
                     'COPY harness /opt/sweflip-reference/harness/\n'
                     'COPY pathspec /opt/sweflip-reference/pathspec/\n'
                     'COPY ast-grep-linux /opt/sweflip-reference/ast-grep-linux\n'
                     + dependency_setup +
                     'RUN python3 -c "import sys,json; from pathlib import Path; '
                     "sys.path.insert(0, '/opt/sweflip-reference'); from full_reference import assemble; "
                     "p=Path('/opt/sweflip-reference'); assemble(json.loads((p/'full-reference-request.json').read_text()), "
                     "Path.cwd(), p, json.loads((p/'full-reference-metadata.json').read_text()), inputs_dir=p)\"\n")
        if request.get('rebuild_argv'):
            import shlex
            setup += 'RUN ' + shlex.join(request['rebuild_argv']) + '\n'
        stage_dir = target / 'stages'
        stage_dir.mkdir(exist_ok=True)
        save(stage_dir / 'dag.json', {'original_stages': request['stage_chain'], 'final': {'id': 'sweflip-final',
              'parents': request.get('final_parents') or [request['stage_chain'][-1]['id']],
              'requirements': 'addition + removal'}})
        for path in (job / 'execution/prepare-round1-upstream').glob('stage-*.patch'):
            shutil.copyfile(path, stage_dir / path.name)
        for path in remote.upstream.glob('SRS-*.md'):
            shutil.copyfile(path, stage_dir / path.name)
    env_record = json.loads((job / 'environment.json').read_text(encoding='utf-8'))
    public_image = env_record['pinned_image']
    bootstrap = ('RUN http_proxy=http://10.0.0.4:3128 https_proxy=http://10.0.0.4:3128 sh -c '
                 + __import__('shlex').quote(env_record['runtime_bootstrap']) + '\n') if env_record.get('runtime_bootstrap') else ''
    if request.get('runtime_compatibility'):
        shutil.copyfile(ROOT / 'sweflip/runtime_compat.py', environment / 'runtime_compat.py')
        bootstrap += ('COPY runtime_compat.py /tmp/sweflip-runtime-compat.py\n'
                      'RUN python3 /tmp/sweflip-runtime-compat.py ' + request['runtime_compatibility'] + '\n')
    prefix = 'FROM ' + public_image + '\n'
    if request.get('runtime_compatibility') == 'element-playwright-1.51.1':
        from .runtime_compat import element_runtime_dockerfile
        prefix = element_runtime_dockerfile(public_image)
    (environment / 'Dockerfile').write_text(prefix + bootstrap + 'WORKDIR ' + context['repository_root'] + '\n' + setup,
                                          encoding='utf-8')
    solution = target / 'solution'
    solution.mkdir(exist_ok=True)
    source_only = {k: material[k] for k in ['reference_edits', 'reference_create_files', 'reference_delete_files']}
    save(solution / 'edits.json', source_only)
    (solution / 'apply.py').write_text('''import json
from pathlib import Path
edits = json.loads(Path(__file__).with_name('edits.json').read_text())
for edit in edits['reference_edits']:
    p = Path(edit['path'])
    text = p.read_text()
    if text.count(edit['old']) != 1: raise ValueError('Anchor mismatch: ' + str(p))
    p.write_text(text.replace(edit['old'], edit['new'], 1))
for name, text in edits['reference_create_files'].items():
    p = Path(name)
    if p.exists(): raise ValueError('Source already exists')
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
for name in edits['reference_delete_files']: Path(name).unlink()
''', encoding='utf-8')
    (target / 'tests/test.sh').write_text('#!/bin/bash\nset -euo pipefail\nmkdir -p /results /logs/verifier\n'
        'python3 /payload/worker.py grade --state round1\n'
        'python3 -c "import json; from pathlib import Path; Path(\'/logs/verifier/reward.txt\').write_text(str(json.load(open(\'/results/result.json\'))[\'reward\']))"\n', encoding='utf-8')
    (target / 'README.md').write_text('Build: `docker build -t sweflip-' + job.name + ' environment`\n\n'
        'Mount `tests/payload` at `/payload` read-only, a writable results directory at `/results`, and invoke '
        '`python3 /payload/worker.py grade --state round1`. The agent starts at the completed first-round state. '
        'Apply `solution/apply.py` from the repository directory for the oracle. Historical P2F probes are for '
        'transition auditing; final grading uses new-contract, preservation and retained upstream tests.\n', encoding='utf-8')
    if request['kind'] == 'milestone':
        from .milestone_overlay import export_overlay
        export_overlay(job, remote, target, context, material)
    acceptance = {**result, 'status': 'accepted', 'artifact': target.relative_to(ROOT).as_posix(),
                  'smoke_rewards': {'noop': 0, 'oracle': 1}}
    save(job / 'export_candidate.json', acceptance)
    if request['kind'] == 'milestone':
        from .milestone_overlay import audit_dependencies
        dependency_audit = audit_dependencies(job, target)
        if not dependency_audit['passed']:
            return {**acceptance, 'status': ('rejected_dependency_baseline'
                    if dependency_audit['unreproducible_ancestors'] else 'awaiting_dependency_validation'),
                    'dependency_audit': dependency_audit}
    archive_task(job, target, remote, acceptance)
    return acceptance
