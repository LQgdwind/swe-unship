"""Separate solver-facing two-round tasks from private evaluation evidence."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile

from .bulk_review import save
from .public_instructions import instruction_issues

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def bundle_yaml_controller(pipeline):
    """Keep the offline grader's fallback import portable across controllers."""
    vendor = ROOT / 'work/new-bench-runtime/controller'
    destination = Path(pipeline) / 'work/new-bench-runtime/controller'
    shutil.copytree(vendor / 'yaml', destination / 'yaml', dirs_exist_ok=True,
        ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '*.pyd', '*.so', '*.dll'))
    license_path = vendor / 'pyyaml-6.0.3.dist-info/licenses/LICENSE'
    shutil.copyfile(license_path, destination / 'PyYAML-LICENSE.txt')
    save(destination / 'yaml-vendor.json', dict(version='6.0.3', implementation='pure Python',
        source_sha256={p.relative_to(vendor).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in sorted((vendor / 'yaml').rglob('*.py'))}))


def seed_verified_browser_receipt(job, pipeline, remote, env):
    """Reuse a measured same-host import of the exact frozen browser digest."""
    pinned = env['browser_pinned_image'][0]
    records = []
    for path in (Path(job) / 'registry-transport').glob('*/verified-import.json'):
        record = read(path)
        if (record.get('host') == remote.host and record.get('pinned_image') == pinned
                and record.get('image_id') == env['browser_image_id']
                and all(record.get(flag) is True for flag in [
                    'imported', 'config_digest_verified',
                    'all_compressed_and_uncompressed_layers_verified',
                    'transferred_archive_verified', 'host_configuration_digest_verified'])):
            records.append((path, record))
    if not records:
        return
    path, record = records[0]
    actual = json.loads(remote.shell(['docker', 'image', 'inspect', env['browser_image_id']]))[0]
    if actual['Id'] != record['image_id']:
        raise RuntimeError('Cached browser import differs from frozen image')
    host_key = hashlib.sha256(remote.host.encode()).hexdigest()[:16]
    image_key = hashlib.sha256(pinned.encode()).hexdigest()[:16]
    save(Path(pipeline) / 'work/registry-imports' / host_key / (image_key + '.json'),
         dict(record, image=pinned, original_import_image=record['image'],
              original_import_receipt_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
              cache_reuse='Same measured host, frozen registry digest and actual Docker image ID'))


def export(job, row, remote, result):
    job = Path(job)
    material = read(job / 'material.json')
    markdown = (job / 'instruction.md').read_text(encoding='utf-8')
    if instruction_issues(markdown, 'two_round', material):
        raise ValueError('Public instruction failed export checks')
    smoke = read(job / 'grading_smoke.json')
    if (smoke['noop']['reward'], smoke['oracle']['reward']) != (0, 1):
        raise ValueError('Native grading smoke is incomplete')
    if not read(job / 'publication.json').get('passed') or not read(job / 'original-scope-review.json').get('passed'):
        raise ValueError('Publication/original scope not accepted')
    if row['kind'] == 'sweeper':
        from .sweeper_sources import ensure_sources
        ensure_sources(remote)
    env = read(job / 'environment.json')
    if row['kind'] == 'sweeper' and not env.get('prediction_image_id'):
        remote.pull(row['original_prediction_image'])
        from .registry_transport import inspect
        prediction = inspect(remote, row['original_prediction_image'])
        env.update(prediction_image_id=prediction['Id'], prediction_pinned_image=prediction.get('RepoDigests', []))
        save(job / 'environment.json', env)
    if row['kind'] == 'sweeper' and not env.get('agent_image_id'):
        agent_tag = 'ghcr.io/evigbyen/prediction-codex:alpha'
        remote.pull(agent_tag)
        from .registry_transport import inspect
        agent = inspect(remote, agent_tag)
        env.update(agent_image_id=agent['Id'], agent_pinned_image=agent.get('RepoDigests', []))
        save(job / 'environment.json', env)
    if row['kind'] == 'sweeper' and not (job / 'original-checkout.tar.gz').exists():
        # Preserve the real original base commit with shallow Git history,
        # never reconstruct history using a synthetic commit or expose gold.
        checkout = remote.remote + '/original-checkout'
        remote.shell(['mkdir', '-p', checkout])
        remote.shell(['git', '-C', checkout, 'init'])
        remote.shell(['git', '-C', checkout, '-c', 'http.proxy=http://10.0.0.4:3128',
            'fetch', '--depth', '1', row['repo'], row['source_row']['base_commit']], timeout=900)
        remote.shell(['git', '-C', checkout, 'checkout', '--force', '--detach', 'FETCH_HEAD'])
        if remote.shell(['git', '-C', checkout, 'rev-parse', 'HEAD']).strip() != row['source_row']['base_commit']:
            raise RuntimeError('Round-one checkout does not match original base')
        if remote.shell(['git', '-C', checkout, 'rev-list', '--count', '--all']).strip() != '1':
            raise RuntimeError('Round-one checkout contains extra history')
        probe = subprocess.run(remote.ssh + [__import__('shlex').join(['git', '-C', checkout,
            'cat-file', '-e', row['source_row']['reference_commit'] + '^{commit}'])], capture_output=True, timeout=30)
        if probe.returncode == 0:
            raise RuntimeError('Round-one checkout can see reference completion')
        remote.shell(['tar', '-czf', remote.remote + '/original-checkout.tar.gz', '-C', checkout, '.'], timeout=300)
        subprocess.run(['scp', '-q', remote.host + ':' + remote.remote + '/original-checkout.tar.gz',
                        str(job / 'original-checkout.tar.gz')], check=True, timeout=300)
    public = ROOT / 'agent_tasks/new_benches' / job.name
    target = ROOT / 'tasks/new_benches' / job.name
    pipeline = target / 'evaluator/pipeline'
    for directory in [public / 'round1', public / 'round2', pipeline]:
        directory.mkdir(parents=True, exist_ok=True)
    if row['kind'] == 'e2e':
        original = (ROOT / row['original_task']).read_text(encoding='utf-8')
        start = dict(image=env['original_pinned_image'][0], workspace='/app', start='empty', network='none')
        if row['id'] == 'e2e-pipelinedp':
            start['hostname'] = 'localhost'
        if row['id'] == 'e2e-polygon-clipping':
            start['cpuset_cpus'] = '0-5'
        if row['id'] == 'e2e-pinyin_pro':
            start['environment'] = dict(VITEST_MAX_THREADS='6', VITEST_MIN_THREADS='1',
                VITEST_MAX_FORKS='6', VITEST_MIN_FORKS='1')
    else:
        template = (ROOT / 'benchmarks/sweeper-bench/src/runtime/prompts/task-templates-browser.md').read_text(encoding='utf-8')
        original = template.replace('{{TASK_DESCRIPTION}}', row['original_task'].strip() + '\n')
        start = dict(agent_image=env['agent_pinned_image'][0],
            product_image=env['prediction_pinned_image'][0], workspace='/workspace/product',
            source_repository=row['repo'], source_revision=row['source_row']['base_commit'],
            start='original buggy checkout, original product and prediction images', network='none',
            bootstrap='Use the frozen official source runtime; only the original base revision is visible to solver.')
        if remote.request.get('product_network_transport') == 'official-docker-bridge-dns':
            start['network'] = 'official Docker bridge; original runtime connectivity retained'
        if remote.request.get('product_proxy_transport'):
            start['required_host_environment'] = dict(PRED_EGRESS_PROXY_URL='Execution host egress HTTP proxy URL')
        if remote.request.get('browser_asset_transport'):
            start['browser_configuration'] = dict(
                proxy='Execution host egress HTTP proxy URL',
                bypass=['127.0.0.1', 'localhost', '::1'],
                purpose='Load original external stylesheets and scripts through the host network')
        shutil.copyfile(job / 'original-checkout.tar.gz', public / 'round1/original-checkout.tar.gz')
        shutil.copytree(ROOT / 'benchmarks/sweeper-bench/src/runtime', public / 'round1/original-runtime',
                        dirs_exist_ok=True, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        from .sweeper_php_compat import applicable, PHP_PREFIX, PROFILE
        if applicable(row):
            runtime_script = public / 'round1/original-runtime/product.sh'
            body = runtime_script.read_text(encoding='utf-8')
            anchor = 'cd /workspace/product && HOST=0.0.0.0'
            if body.count(anchor) != 1:
                raise RuntimeError('Official PHP product startup anchor differs')
            # product.sh embeds this command in double quotes; preserve the
            # runtime printf as shell text instead of expanding it on the host.
            prefix = PHP_PREFIX.replace('"', '\\"')
            runtime_script.write_text(body.replace(anchor, prefix + anchor), encoding='utf-8')
            start['runtime_compatibility'] = dict(profile=PROFILE,
                purpose='PHP diagnostics go to logs so HTTP session headers are preserved; application source and dependencies unchanged')
        from .sweeper_meteor_cache import applicable as meteor_cache, CACHE_SETUP, PROFILE as METEOR_PROFILE
        if meteor_cache(row):
            runtime_script = public / 'round1/original-runtime/product.sh'
            body = runtime_script.read_text(encoding='utf-8')
            anchor = 'docker exec -d "$PRODUCT_CONTAINER" bash -lc'
            if body.count(anchor) != 1:
                raise RuntimeError('Official Meteor product startup anchor differs')
            import shlex
            initialization = 'docker exec "$PRODUCT_CONTAINER" bash -lc ' + shlex.quote(CACHE_SETUP) + '\n\n'
            runtime_script.write_text(body.replace(anchor, initialization + anchor), encoding='utf-8')
            start['runtime_compatibility'] = dict(profile=METEOR_PROFILE,
                purpose='Reuse only original-image ignored dependency caches when package declarations match; tracked application source unchanged')
        (public / 'round1/START.md').write_text('Extract original-checkout.tar.gz into a new empty workspace. '
            'It contains exactly the original base checkout and one shallow commit, with no reference commit. '
            'Use original-runtime/product.sh and original-runtime/pred_container.sh with the pinned product/agent '
            'images from environment.json and this instruction.md as TASK_PROMPT_FILE. Preserve the source '
            'workspace and runtime for round two, supplying ../round2/instruction.md as the next task. '
            'The official runtime expects a dedicated local product port; allocate one before starting. '
            'Do not run the official batch worker cleanup against a shared Docker host.\n', encoding='utf-8')
    (public / 'round1/instruction.md').write_text(original, encoding='utf-8')
    (public / 'round2/instruction.md').write_text(markdown, encoding='utf-8')
    save(public / 'round1/environment.json', start)
    save(public / 'round2/environment.json', dict(start='solver_round1_completion',
        rule='Continue the SAME solver workspace and runtime after its own first round; never replace with reference source.',
        evaluator_visible=False))
    (public / 'README.md').write_text('Run round1/instruction.md in its original starting environment. '
        'Then continue that solver workspace with round2/instruction.md. Reference solutions and private evaluation '
        'remain outside both solver workspaces.\n', encoding='utf-8')
    shutil.copytree(public, target / 'solver', dirs_exist_ok=True)
    private = target / 'evaluator'
    frozen_row = dict(row)
    if row['kind'] == 'e2e':
        upstream = ROOT / row['source_directory']
        shutil.copytree(upstream, pipeline / row['source_directory'], dirs_exist_ok=True)
    else:
        official = pipeline / 'benchmarks/sweeper-bench/src/runtime'
        official.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / 'benchmarks/sweeper-bench/src/runtime/browser.py', official / 'browser.py')
        for name in ['base-source.tar.gz', 'reference-source.tar.gz']:
            shutil.copyfile(job / name, private / name)
        bundle_yaml_controller(pipeline)
    for source in (ROOT / 'sweflip').glob('*.py'):
        dest = pipeline / 'sweflip' / source.name
        dest.parent.mkdir(exist_ok=True)
        shutil.copyfile(source, dest)
    shutil.copytree(ROOT / 'work/new-bench-runtime/wheels', pipeline / 'work/new-bench-runtime/wheels', dirs_exist_ok=True)
    mode = ROOT / 'work/new-bench-runtime/registry-transport.json'
    if mode.exists():
        save(pipeline / 'work/new-bench-runtime/registry-transport.json', read(mode))
    if row['kind'] == 'sweeper':
        seed_verified_browser_receipt(job, pipeline, remote, env)
    save(pipeline / 'data/policy.json', read(ROOT / 'data/policy.json'))
    save(private / 'source.json', frozen_row)
    save(private / 'request.json', remote.request)
    hidden = {**material, 'reference_edits': [], 'reference_create_files': {}, 'reference_delete_files': []}
    save(private / 'material.json', hidden)
    save(private / 'expected.json', dict(groups={k: [t['id'] for t in material['groups'][k]['tests']]
        for k in ['new_f2p', 'p2p']}, original_tests=sorted(set(read(job / 'baseline.json')['runs']['round1']['statuses'])
        - set(result.get('retired_upstream', [])))))
    save(private / 'reference-edits.json', {k: material.get(k, {} if 'files' in k else [])
        for k in ['reference_edits', 'reference_create_files', 'reference_delete_files']})
    save(private / 'reference-environment.json', env)
    if row['kind'] == 'sweeper':
        shutil.copyfile(job / 'runtime-config.json', private / 'runtime-config.json')
    shutil.copyfile(ROOT / 'scripts/grade_new_bench.py', private / 'grade.py')
    for name in ['spec.json', 'critical_review.json', 'post_critical.json', 'original-scope-review.json',
                 'grading_smoke.json', 'publication.json', 'validated-review.json', 'export-grading-smoke.json']:
        if (job / name).exists():
            shutil.copyfile(job / name, private / name)
    (private / 'README.md').write_text('Evaluation only; never mount this directory into the solver.\n\n'
        'Grade the solver completion saved as a Docker image on the chosen CPU host:\n'
        '`python grade.py --image IMAGE_ID --host HOST`\n\n'
        'The evaluator clones that exact solver image for new-contract, preservation and unchanged original suites. '
        'Reference edits are never applied during solver grading. SWEeper uses the frozen official workflow prompts '
        'through the documented local CPU/browser adapter and requires the controller model configuration. '
        'SWEeper includes the pure-Python PyYAML==6.0.3 controller dependency. '
        'The optional verified registry transport uses Python 3.14+ on the controller for zstd layers. '
        'No model key is sent to product or browser containers. Historical tests remain construction evidence.\n', encoding='utf-8')
    archive = ROOT / 'artifacts' / ('sweflip-new-' + job.name + '.tar.gz')
    archive.parent.mkdir(exist_ok=True)
    def archive_filter(member):
        # Download caches are regenerable transport state, often gigabytes.
        # Keep the verified-import receipts and all actual grading evidence.
        parts = Path(member.name).parts
        if ('__pycache__' in parts or member.name.endswith(('.pyc', '.partial'))
                or '/evaluator/pipeline/work/registry-cache' in member.name
                or '/evaluator/pipeline/work/registry-blobs' in member.name):
            return None
        return member
    with tarfile.open(archive, 'w:gz') as tf:
        tf.add(target, arcname=job.name + '/task', filter=archive_filter)
        for path in job.rglob('*'):
            if path.is_file() and path.suffix not in {'.gz', '.lock', '.pyc'} and '__pycache__' not in path.parts:
                tf.add(path, arcname=job.name + '/construction/' + path.relative_to(job).as_posix())
    with archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    destination = remote.remote + '/' + archive.name
    subprocess.run(['scp', '-q', str(archive), remote.host + ':' + destination], check=True, timeout=300)
    remote_digest = remote.shell(['sha256sum', destination]).split()[0]
    if remote_digest != digest:
        raise RuntimeError('Delivered archive hash mismatch')
    receipt = dict(archive=str(archive.relative_to(ROOT)), sha256=digest, bytes=archive.stat().st_size,
        host=remote.host, shared_path=destination, delivery_hash_verified=True,
        public_task=str(public.relative_to(ROOT)), private_evaluator=str(private.relative_to(ROOT)),
        original_round1_start_preserved=True, round2_uses_solver_completion=True,
        solver_rollout_verified=False)
    save(job / 'archive.json', receipt)
    return receipt
