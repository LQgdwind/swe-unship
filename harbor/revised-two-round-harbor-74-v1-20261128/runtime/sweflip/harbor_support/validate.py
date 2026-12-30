"""Validate every package with Harbor's own config-aware Task model."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--release', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--harbor-source', type=Path)
    args = parser.parse_args()
    if args.harbor_source:
        sys.path.insert(0, str(args.harbor_source / 'src'))
    from harbor.models.task.task import Task
    from harbor.models.task.verifier_mode import resolve_step_verifier_mode
    root = args.release.resolve()
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    checks = []
    for entry in manifest['tasks']:
        path = root / entry['path']
        task = Task(path)
        assert [s.name for s in task.config.steps] == ['round1', 'round2']
        assert task.config.multi_step_reward_strategy.value == 'mean'
        if manifest.get('evaluation_protocol_version', 3) >= 4:
            assert task.config.metadata['evaluation_protocol_version'] == manifest['evaluation_protocol_version']
            assert not task.config.artifacts
            for number, step in enumerate(task.config.steps, 1):
                prefix = '/tmp/sweflip-round' + str(number) + '/workspace.tar'
                assert step.artifacts == [prefix, prefix + '.sha256']
                assert len(step.verifier.collect) == 1
                assert 'sha256sum workspace.tar' in step.verifier.collect[0].command
        for step in task.config.steps:
            assert resolve_step_verifier_mode(task.config, step).value == 'separate'
            assert step.min_reward is None
            assert step.verifier.timeout_sec >= 21600
            private = path / 'steps' / step.name / 'tests/private'
            material = json.loads((private / 'material.json').read_text(encoding='utf-8'))
            assert not material['reference_edits'] and not material['reference_create_files'] and not material['reference_delete_files']
            assert not (path / 'steps' / step.name / 'workdir').exists()
        instruction = task.step_instruction('round2')
        assert re.findall(r'^## (.*)$', instruction, re.M) == [
            'Task Description', 'Requirement Changes', 'Features to Preserve', 'API Contract']
        revised = manifest.get('evaluation_protocol_version', 3) >= 6
        if revised:
            # Reviewed cryptographic requirements can legitimately name SHA256;
            # this cohort binds the exact accepted prose instead of applying
            # legacy blanket keyword exclusions to a different task contract.
            for number in (1, 2):
                public = path / f'steps/round{number}/instruction.md'
                assert hashlib.sha256(public.read_bytes()).hexdigest() == entry[f'round{number}_instruction_sha256']
        else:
            assert not re.search(r'(?i)sha[ _-]*256|jsonl|\b[0-9a-f]{40,64}\b', instruction)
        # Public API parameters such as run(self, test_names=None) are valid.
        # Use the same material-aware leakage check as the native exporter.
        sys.path.insert(0, str(root / 'runtime'))
        from sweflip.public_instructions import instruction_issues
        if not revised:
            assert not instruction_issues(instruction, 'two_round', material)
        assert not any(p.suffix in {'.jsonl'} for p in path.rglob('*'))
        assert not any(p.name in {'material.json', 'reference-edits.json', 'expected-rounds.json'}
                       for p in (path / 'environment').rglob('*'))
        checks.append(dict(id=entry['id'], harbor_task_valid=True,
                           two_steps=True, separate_verifiers=True, public_spec_valid=True))
    counts = Counter(e['source'] for e in manifest['tasks'])
    assert len(checks) == manifest['total']
    assert counts == manifest['source_counts']
    result = dict(passed=True, count=len(checks), source_counts=dict(counts),
                  harbor_commit=manifest['harbor_commit'], tasks=checks)
    (root / 'FORMAT_VALIDATION.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, count=len(checks), source_counts=dict(counts))))


if __name__ == '__main__':
    main()
