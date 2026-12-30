"""Trusted SWE-Milestone adapter for Harbor; never runs model inference.

Run on the evaluation Docker host. Candidate archives are opaque until copied
into a disposable container. Snapshot filtering and scoring use the pinned
upstream harness, with the separately versioned final-stage fixture adapter.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import uuid


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def run(argv, **kwargs):
    return subprocess.run(argv, check=True, capture_output=True, text=True, **kwargs).stdout.strip()


def strict_reward(evaluation):
    """Keep the official 100% rule, including all fail-closed locks."""
    from harness.e2e.orchestrator import derive_resolution
    _, passed = derive_resolution(evaluation, fail_to_pass_threshold=1.0,
                                 pass_to_pass_threshold=1.0, none_to_pass_threshold=1.0)
    return int(passed)


def activate(root, repo, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest = read(root / 'manifest.json')
    deployment = root / 'deployment.json'
    if deployment.exists() and not os.environ.get('SWEFLIP_BOOTSTRAP_PROXY'):
        proxy = read(deployment).get('bootstrap_proxy')
        if proxy:
            os.environ['SWEFLIP_BOOTSTRAP_PROXY'] = proxy
    entry = next(row for row in manifest['tasks'] if row['repo'] == repo)
    task = root / 'tasks' / repo
    harness = root / 'harness'
    actual = run(['git', '-C', str(harness), 'rev-parse', 'HEAD'])
    if actual != manifest['harness_commit']:
        raise RuntimeError('Pinned SWE-Milestone harness identity mismatch')
    sys.path[:0] = [str(root / 'deps'), str(root), str(harness)]
    os.environ['PATH'] = str(root / 'deps/ast_grep_cli-0.51.3.data/scripts') + os.pathsep + os.environ['PATH']
    for binary in (root / 'deps/ast_grep_cli-0.51.3.data/scripts').glob('*'):
        binary.chmod(0o755)
    sequence = read(task / 'sequence.json')
    baked = read(task / 'milestone-overlay-image.json')
    os.environ['SWE_MILESTONE_IMAGE_TAG'] = baked['version']
    os.environ['SWE_MILESTONE_DATA_ROOT'] = str(task / 'milestone-data')
    os.environ['SWE_MILESTONE_RESIDUE_PRUNE'] = '1'
    from harness.e2e.repo_config_binding import resolve_repo_config, freeze_repo_config
    from harness.e2e.runtime_policy_binding import resolve_runtime_policy, freeze_runtime_policy
    from harness.e2e.run_milestone import _activate_runtime_policy
    workspace = task / 'milestone-data' / sequence['workspace']
    repo_binding = freeze_repo_config(output, resolve_repo_config(sequence['workspace'], workspace))
    runtime_binding = freeze_runtime_policy(output, resolve_runtime_policy(sequence['workspace'], harness))
    if runtime_binding.mode != 'protected':
        raise RuntimeError('Expected frozen protected runtime policy')
    _activate_runtime_policy(runtime_binding)
    aliases = read(task / 'inherited-image-pins.json')
    alias = next(name for name in aliases if '__base-offline:' in name)
    base_id = json.loads(run(['docker', 'image', 'inspect', alias]))[0]['Id']
    return entry, task, workspace, sequence, repo_binding, runtime_binding, base_id


def start_capture(root, repo, output):
    from_name = 'sweflip-harbor-capture-' + uuid.uuid4().hex
    values = activate(root, repo, output)
    entry, task, workspace, sequence, repo_binding, runtime_binding, base_id = values
    from harness.e2e.container_setup import ContainerSetup
    setup = ContainerSetup(container_name=from_name, image_name=base_id,
                           agent_name='codex', agent_framework_name='codex',
                           repo_name=sequence['workspace'], runtime_policy_binding=runtime_binding)
    environment = [v for key, value in runtime_binding.env.items() for v in ['-e', key + '=' + value]]
    run(['docker', 'run', '-d', '--name', from_name, '--network', 'bridge', '--cpus', '16',
         '--memory', '96g', *environment, '--entrypoint', 'bash', base_id,
         '-c', 'exec sleep infinity'])
    try:
        # Some official Rust/Java bases do not contain system Python. This
        # bootstrap changes tools only, never the task source or dependency lock.
        present = subprocess.run(['docker', 'exec', from_name, 'python3', '--version'], capture_output=True)
        if present.returncode:
            proxy = os.environ.get('SWEFLIP_BOOTSTRAP_PROXY')
            env = [v for key in ['http_proxy', 'https_proxy'] for v in ['-e', key + '=' + proxy]] if proxy else []
            run(['docker', 'exec', *env, from_name, 'bash', '-lc',
                 'apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3-minimal sudo'], timeout=900)
        run(['docker', 'network', 'disconnect', 'bridge', from_name])
        run(['docker', 'exec', from_name, 'python3', '-c', setup._get_base_init_script()], timeout=900)
        metadata = read(workspace / 'metadata.json')
        setup.truncate_git_history(metadata.get('main_branch', 'main'))
        base = setup.docker_exec_git('rev-parse', 'HEAD')
        if base.returncode:
            raise RuntimeError(base.stderr)
        return values, setup, base.stdout.strip()
    except BaseException:
        run(['docker', 'rm', '-f', from_name])
        raise


def seed(root, repo, output):
    values, setup, baseline = start_capture(root, repo, output)
    entry, task, workspace, sequence, repo_binding, runtime_binding, base_id = values
    try:
        # A public seed contains the official base tree, never a reference end
        # state, native tests, solutions, or any previous model submission.
        run(['docker', 'exec', setup.container_name, 'rm', '-f', '/etc/sudoers.d/fakeroot'])
        config = json.loads(run(['docker', 'image', 'inspect', base_id]))[0]['Config']
        changes = ['USER fakeroot', 'WORKDIR /testbed', 'ENV HOME=/home/fakeroot',
                   'ENTRYPOINT []', 'CMD ["bash", "-c", "exec sleep infinity"]']
        changes += ['ENV ' + key + '=' + value for key, value in runtime_binding.env.items()]
        commit = ['docker', 'commit']
        for value in changes:
            commit += ['--change', value]
        image_id = run([*commit, setup.container_name, entry['agent_image']])
        refs = setup.docker_exec_git('for-each-ref', '--format=%(refname)').stdout.splitlines()
        if refs != ['refs/heads/' + read(workspace / 'metadata.json').get('main_branch', 'main')]:
            raise RuntimeError('Unexpected refs remain in the public seed: ' + repr(refs))
        receipt = dict(repo=repo, agent_image=entry['agent_image'], image_id=image_id,
                       official_base_image_id=base_id, baseline=baseline,
                       reference_code_installed=False, source='official base-offline', refs=refs,
                       inherited_env_keys=sorted((config.get('Env') or [])))
        # Image Env values are public policy/toolchain data from the frozen image.
        save(Path(output) / 'seed.json', receipt)
        print(json.dumps(receipt))
        return receipt
    finally:
        run(['docker', 'rm', '-f', setup.container_name])


def validate_candidate(source):
    from sweflip.harbor_support.archive import validate_archive
    links = validate_archive(source)
    with tarfile.open(source) as archive:
        for member in archive:
            if '.git' in Path(member.name).parts:
                raise RuntimeError('Candidate must contain a tree, not a Git database')
    return links


def capture(root, repo, stage, source, output):
    source, output = Path(source).resolve(), Path(output).resolve()
    links = validate_candidate(source)
    values, setup, baseline = start_capture(root, repo, output)
    entry, task, workspace, sequence, repo_binding, runtime_binding, base_id = values
    if stage not in sequence['selected_original_stages'] + [sequence['final_stage']]:
        run(['docker', 'rm', '-f', setup.container_name])
        raise ValueError('Unknown selected stage: ' + stage)
    try:
        for link in links:
            run(['docker', 'exec', setup.container_name, 'test', '-e', link])
        # Remove tracked base paths, preserving .git and frozen ignored caches.
        # Extraction happens only in this anonymous, network-disabled container.
        run(['docker', 'exec', '-w', '/testbed', setup.container_name, 'bash', '-lc',
             "git -c safe.directory=/testbed ls-files -z | xargs -0 -r rm -f --"])
        with source.open('rb') as stream:
            subprocess.run(['docker', 'cp', '-', setup.container_name + ':/testbed/'],
                           stdin=stream, check=True, capture_output=True)
        run(['docker', 'exec', setup.container_name, 'chown', '-R', 'fakeroot:0', '/testbed'])
        for argv in [('add', '-A'), ('-c', 'user.name=SWEFlip Harbor', '-c', 'user.email=harbor@localhost',
                                    'commit', '--allow-empty', '-m', 'Harbor submitted tree'),
                     ('tag', 'agent-impl-' + stage)]:
            result = setup.docker_exec_git(*argv)
            if result.returncode:
                raise RuntimeError(result.stderr)
        from harness.e2e.run_milestone import MilestoneRunner
        runner = MilestoneRunner(workspace_root=workspace, milestone_id=stage,
                                 srs_path=task / 'stages' / ('SRS-' + stage + '.md'),
                                 output_dir=output / 'capture', image_name=base_id,
                                 repo_config_binding=repo_binding, runtime_policy_binding=runtime_binding)
        runner.container_name = setup.container_name
        runner.container_setup = setup
        runner._snapshot_baseline_commit = baseline
        snapshot = runner._extract_snapshot()
        save(output / 'transport.json', dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
             official_base_image_id=base_id, manifest_base=baseline, reference_code_installed=False,
             official_capture_filter=True, runtime_policy_sha256=runtime_binding.sha256,
             repo_config_sha256=repo_binding.sha256))
        return values, snapshot
    finally:
        run(['docker', 'rm', '-f', setup.container_name])


def grade(root, repo, stage, source, output, capture_only=False):
    output = Path(output).resolve()
    save(output / 'reward.json', dict(reward=0, stage_passed=0))
    values, snapshot = capture(root, repo, stage, source, output)
    if capture_only:
        return dict(snapshot=str(snapshot), capture_passed=True)
    entry, task, workspace, sequence, repo_binding, runtime_binding, base_id = values
    from harness.e2e import evaluator
    sys.path.insert(0, str(task / 'tools'))
    import contract_revision_runtime
    import full_milestone_final_runtime_supplement
    if sequence['workspace'].startswith(('BurntSushi_ripgrep_', 'nushell_nushell_')):
        from sweflip.full_milestone_eval_supplement import install_cargo_cache_parity
        install_cargo_cache_parity(evaluator, output / 'cargo-cache-parity', sequence['workspace'], base_id)
    full_milestone_final_runtime_supplement.install(evaluator, output / 'final-runtime')
    contract_revision_runtime.install(evaluator, task, output / 'fixture-receipts')
    baseline = workspace / 'test_results' / stage / (stage + '_classification.json')
    if not baseline.exists():
        baseline = workspace / 'test_data' / stage / (stage + '_classification.json')
    if not baseline.is_file():
        raise FileNotFoundError('Missing trusted stage classification: ' + str(baseline))
    # The upstream default container name is shared by stage ID. Keep parallel
    # Harbor trials isolated without changing any source or scoring behavior.
    original_init = evaluator.PatchEvaluator.__init__
    def initialize(instance, *args, **kwargs):
        original_init(instance, *args, **kwargs)
        instance.container_name = 'sweflip-harbor-eval-' + uuid.uuid4().hex
    evaluator.PatchEvaluator.__init__ = initialize
    # Use the official CLI's exception serialization too. Deterministic
    # compilation failures are scored zero and do not abort subsequent steps;
    # missing/infrastructure-invalid evaluation remains an error.
    result_path = output / 'native/evaluation.json'
    arguments = ['evaluator', '--workspace-root', str(workspace), '--milestone-id', stage,
        '--patch-file', str(snapshot), '--baseline-classification', str(baseline),
        '--output', str(result_path), '--fail-closed-build-reports',
        '--repo-config', str(repo_binding.path), '--repo-config-sha256', repo_binding.sha256,
        '--runtime-policy', str(runtime_binding.path), '--runtime-policy-sha256', runtime_binding.sha256,
        '--runtime-policy-mode', runtime_binding.mode]
    previous = sys.argv
    code = 0
    try:
        sys.argv = arguments
        try:
            evaluator.main()
        except SystemExit as error:
            code = error.code or 0
    finally:
        sys.argv = previous
    record = read(result_path)
    evaluation = evaluator.EvaluationResult.from_result_dict(record)
    save(output / 'evaluation.json', record)
    if evaluation.infrastructure_failure or evaluation.infra_invalid_reason:
        raise evaluator.InfrastructureFailureError(evaluation.infrastructure_failure or evaluation.infra_invalid_reason)
    if code == 2 and not evaluation.scored_failure_reason:
        raise RuntimeError('Official evaluator could not score this run: ' + record.get('error_message', 'unknown error'))
    passed = strict_reward(evaluation) if code == 0 else 0
    rewards = dict(reward=passed, stage_passed=passed)
    save(output / 'reward.json', rewards)
    save(output / 'grade.json', dict(repo=repo, stage=stage, rewards=rewards,
         reference_code_installed=False, strict_build_failure_policy=True,
         historical_p2f_transition_measured=False, official_cli_exit=code,
         source='Harbor tree -> official capture -> official evaluator CLI'))
    return rewards


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['seed', 'grade', 'capture'])
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--stage')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.mode == 'seed':
        seed(args.root, args.repo, args.output)
    else:
        if not args.stage or not args.source:
            parser.error('--stage and --source are required for grading/capture')
        print(json.dumps(grade(args.root, args.repo, args.stage, args.source, args.output,
                               capture_only=args.mode == 'capture')))


if __name__ == '__main__':
    main()
