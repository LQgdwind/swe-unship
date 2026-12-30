"""Validate all 108 steps with the pinned official Harbor Task model."""
import argparse
import hashlib
import json
from pathlib import Path
import os
import subprocess
import tempfile


def validate(root):
    from harbor.models.task.task import Task
    from harbor.models.task.verifier_mode import resolve_step_verifier_mode
    manifest = json.loads((root / 'manifest.json').read_text())
    rows = []
    for entry in manifest['tasks']:
        path = root / entry['path']
        task = Task(path)
        native_task = root / 'native/tasks' / entry['repo']
        sequence = json.loads((native_task / 'sequence.json').read_text())
        workspace = native_task / 'milestone-data' / sequence['workspace']
        assert len(task.config.steps) == entry['total_stage_count']
        assert task.config.metadata['protocol'] == 'milestone-full-sequence-r1'
        assert task.config.metadata['requires_resume_trajectory'] is True
        assert not task.config.artifacts
        assert task.config.environment.workdir == '/testbed'
        for expected, step in zip(entry['steps'], task.config.steps, strict=True):
            assert step.name == expected['name']
            assert step.min_reward is None  # A failed original stage does not hide later requests.
            assert resolve_step_verifier_mode(task.config, step).value == 'separate'
            instruction = path / 'steps' / step.name / 'instruction.md'
            assert hashlib.sha256(instruction.read_bytes()).hexdigest() == expected['instruction_sha256']
            assert task.step_instruction(step.name).strip()
            stage = expected['milestone']
            baseline = workspace / 'test_results' / stage / (stage + '_classification.json')
            if not baseline.exists():
                baseline = workspace / 'test_data' / stage / (stage + '_classification.json')
            classification = json.loads(baseline.read_text())
            assert classification.get('classification')
            if stage == 'sweflip_final':
                raw_path = baseline.with_name('classification.json')
                expected_classification = json.loads(raw_path.read_text())
                policy = json.loads((native_task / 'contract-revision/manifest.json').read_text())
                retired = policy.get('retired_original_ids', [])
                if retired:
                    for key in ['classification', 'stable_classification']:
                        for names in expected_classification.get(key, {}).values():
                            if isinstance(names, list):
                                names[:] = [name for name in names if name not in retired]
                    expected_classification['summary'] = {key: len(names) for key, names in expected_classification['classification'].items()}
                assert classification == expected_classification
            prefix = '/tmp/sweflip-' + step.name + '/workspace.tar'
            assert step.artifacts == [prefix, prefix + '.sha256']
            assert len(step.verifier.collect) == 1
            assert step.verifier.collect[0].command == '/usr/local/bin/sweflip-collect ' + step.name
        public_files = [p.relative_to(path / 'environment').as_posix() for p in (path / 'environment').rglob('*') if p.is_file()]
        assert sorted(public_files) == ['Dockerfile', 'collect.sh', 'docker-compose.yaml']
        rows.append(dict(repo=entry['repo'], steps=len(task.config.steps), valid=True,
                         instruction_hashes_verified=True, separate_verifiers=True))
    assert len(rows) == manifest['total'] == 7
    assert sum(row['steps'] for row in rows) == manifest['total_stages'] == 108
    report = dict(passed=True, tasks=7, steps=108, trusted_stage_classifications_verified=108,
                  harbor_commit=manifest['harbor_commit'],
                  schema_version='1.4', results=rows, new_solver_rollouts=0)
    (root / 'FORMAT_VALIDATION.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def validate_compose(root):
    checks = []
    for path in sorted((root / 'tasks').rglob('docker-compose.yaml')):
        env = dict(os.environ, CONTEXT_DIR=str(path.parent), SWEFLIP_EVAL_SSH_DIR='/tmp/sweflip-ssh',
                   COMPOSE_PROJECT_NAME='sweflip-milestone-validation')
        with tempfile.TemporaryDirectory(prefix='milestone-compose-') as directory:
            base = Path(directory) / 'base.json'
            base.write_text(json.dumps(dict(services=dict(main=dict(build=dict(
                context=str(path.parent), dockerfile='Dockerfile'))))))
            response = subprocess.run(['docker-compose', '-f', str(base), '-f', str(path),
                'config', '--quiet'], env=env, capture_output=True, text=True, timeout=60)
        checks.append(dict(path=path.relative_to(root).as_posix(), passed=response.returncode == 0,
                           stderr=response.stderr if response.returncode else ''))
    assert len(checks) == 115
    report = dict(passed=all(row['passed'] for row in checks), count=len(checks), checks=checks)
    (root / 'COMPOSE_VALIDATION.json').write_text(json.dumps(report, indent=2) + '\n')
    assert report['passed'], [row for row in checks if not row['passed']]
    return dict(passed=True, compose_documents=len(checks))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--compose', action='store_true', help='Also run Docker Compose config validation')
    args = parser.parse_args()
    print(json.dumps(validate(args.release.resolve())))
    if args.compose:
        print(json.dumps(validate_compose(args.release.resolve())))


if __name__ == '__main__':
    main()
