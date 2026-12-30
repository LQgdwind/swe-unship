"""Protocol 5: the corrected cohort uses exactly NewBenchTrial's evaluator.

The prior workspace is uploaded by the trusted host launcher, never recollected
from the second-round sandbox. Neither snapshot receives a reference solution.
"""
import argparse
import json
import os
from pathlib import Path
import uuid

from sweflip.harbor_support.grade import read, snapshot, read_image
from sweflip.new_bench_trial import NewBenchTrial
from sweflip.new_bench_remote import E2ERemote
from sweflip.deepswe_remote import DeepSWERemote
from sweflip.sweeper_php_compat import sweeper_adapter
from sweflip.bulk_review import save


class PackagedEvaluation(NewBenchTrial):
    def checkpoint(self):
        save(self.folder / 'state.json', self.state)

    def sweeper_evaluation_image(self, phase, image):
        # snapshot() already imports the exact workspace into the official
        # evaluation image, rather than the prediction image.
        return image


def grade(private, phase, source, output, host=None, previous=None):
    row = read(private / 'source.json')
    metadata = read(private / 'harbor.json')
    host = host or os.environ.get('SWEFLIP_EVAL_HOST') or metadata['evaluation_host']
    run_id = uuid.uuid4().hex
    folder = output / ('evaluation-' + run_id)
    folder.mkdir(parents=True)
    trial = object.__new__(PackagedEvaluation)
    trial.task, trial.row, trial.host, trial.kind = row['id'], row, host, row['kind']
    trial.alias, trial.campaign = 'harbor', 'harbor-aligned-' + run_id
    trial.folder, trial.private = folder, private
    trial.environment = read(private / 'reference-environment.json')
    trial.request = read(private / 'request.json')
    trial.runtime_config_path = private / 'runtime-config.json'
    trial.upstream = private / 'original-task'
    trial.state = dict(rounds={'1': {}, '2': {}})
    adapter = (sweeper_adapter(row) if row['kind'] == 'sweeper' else
               DeepSWERemote if row['kind'] == 'deepswe' else E2ERemote)
    remote = adapter(host, folder, row, trial.campaign)
    images = []
    try:
        if row['kind'] == 'sweeper':
            browser = trial.environment['browser_image_id']
            try:
                info = read_image(remote, browser)
            except RuntimeError:
                remote.pull(trial.environment['browser_pinned_image'][0])
                info = read_image(remote, browser)
            if info['Id'] != browser:
                raise RuntimeError('Frozen browser runtime identity mismatch')
        phases = [(1, previous), (2, source)] if phase == 2 else [(1, source)]
        for number, archive in phases:
            if archive is None or not archive.is_file():
                raise RuntimeError('Missing trusted round-one workspace' if number == 1 else
                                   'Missing collected workspace')
            image = snapshot(remote, private, archive, folder, run_id + '-r' + str(number),
                             compress_transport=True)
            images.append(image)
            trial.state['rounds'][str(number)]['snapshot'] = image
            trial.evaluate(number, image)
        summary = read(folder / f'round{phase}.evaluation.json')
        flip = all(summary['groups'][g]['passed'] for g in ['legacy_p2f', 'new_f2p', 'p2p'])
        rewards = dict(reward=int(summary['passed']), round_passed=int(summary['passed']),
                       flip_side_passed=int(flip))
        save(output / 'grade.json', dict(summary, rewards=rewards,
            harbor_evaluation_protocol_version=5, reference_installed=False,
            source='checksummed workspace; round1 from trusted Harbor step artifact'))
        save(output / 'reward.json', rewards)
        return rewards
    finally:
        for image in images:
            remote.shell(['docker', 'image', 'rm', image])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--private', type=Path, default=Path('/tests/private'))
    parser.add_argument('--phase', type=int, choices=[1, 2], required=True)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--previous', type=Path, default=Path('/trusted/round1/workspace.tar'))
    parser.add_argument('--output', type=Path, default=Path('/logs/verifier'))
    parser.add_argument('--host')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    save(args.output / 'reward.json', dict(reward=0, round_passed=0, flip_side_passed=0))
    source = args.source or Path(f'/tmp/sweflip-round{args.phase}/workspace.tar')
    print(json.dumps(grade(args.private, args.phase, source, args.output, args.host, args.previous)))


if __name__ == '__main__':
    main()
