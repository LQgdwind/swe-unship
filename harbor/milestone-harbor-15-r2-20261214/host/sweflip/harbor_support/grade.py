"""Harbor separate verifier, using the frozen native CPU evaluation adapters.

Only artifacts from this Harbor step enter the candidate image. This entry point
never prepares/applies a reference implementation. Credentials stay in this
trusted verifier; they are not uploaded to candidate/browser containers.
"""
import argparse
import gzip
import shutil
from collections import Counter
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import uuid

ROOT = Path(os.environ.get('SWEFLIP_RUNTIME_ROOT', '/opt/sweflip'))
sys.path.insert(0, str(ROOT))
from sweflip.bulk_review import save
from sweflip.new_bench_remote import E2ERemote
from sweflip.sweeper_php_compat import sweeper_adapter
from sweflip.harbor_support.archive import validate_archive


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def assess(checks, expected, phase):
    records = {}
    for group, names in expected.items():
        record = checks[group]
        desired = 'FAILED' if ((group == 'legacy_p2f' and phase == 2) or
                              (group == 'new_f2p' and phase == 1)) else 'PASSED'
        wrong = {name: record.get('statuses', {}).get(name, 'MISSING')
                 for name in names if record.get('statuses', {}).get(name) != desired}
        infra = record.get('native_infrastructure_errors') or record.get('error')
        records[group] = dict(passed=record.get('ok') is True and not infra and not wrong,
            expected=len(names), desired=desired, failures=wrong,
            counts=dict(Counter(record.get('statuses', {}).get(n, 'MISSING') for n in names)),
            infrastructure_errors=infra)
    required = ['upstream'] if phase == 1 else ['upstream', 'new_f2p', 'p2p']
    round_passed = all(records[g]['passed'] for g in required)
    flip_side = all(records[g]['passed'] for g in ['legacy_p2f', 'new_f2p', 'p2p'])
    return dict(reward=int(round_passed and flip_side), round_passed=int(round_passed),
                flip_side_passed=int(flip_side)), records


def snapshot(remote, private, source, folder, run_id, *, compress_transport=False):
    """Place exact collected output into a fresh frozen official runtime."""
    env = read(private / 'reference-environment.json')
    image_id = env['original_image_id']
    pinned = env.get('original_pinned_image', [])
    if not pinned:
        raise RuntimeError('Missing immutable original image reference')
    try:
        actual = read_image(remote, image_id)
    except RuntimeError:
        remote.pull(pinned[0])
        actual = read_image(remote, pinned[0])
    if actual['Id'] != image_id:
        raise RuntimeError('Frozen original runtime identity mismatch')
    external_links = validate_archive(source)
    archive = folder / 'candidate.tar'
    shutil.copyfile(source, archive)
    transport = archive
    if compress_transport:
        transport = folder / 'candidate.tar.gz'
        with archive.open('rb') as original, gzip.open(transport, 'wb', compresslevel=1) as encoded:
            shutil.copyfileobj(original, encoded)
    target = remote.remote + ('/candidate.tar.gz' if compress_transport else '/candidate.tar')
    remote.shell(['mkdir', '-p', remote.remote])
    subprocess.run(['scp', '-q', str(transport), remote.host + ':' + target], check=True,
                   timeout=7200 if compress_transport else 600)
    name = 'niufang-sweflip-harbor-' + run_id
    workspace = '/workspace/product' if remote.row['kind'] == 'sweeper' else '/app'
    try:
        remote.shell(['docker', 'run', '-d', '--name', name, '--network', 'none',
            '--label', 'sweflip.owner=niufang', '--entrypoint', 'bash', image_id,
            '-c', 'exec sleep infinity'])
        for target_path in external_links:
            remote.shell(['docker', 'exec', name, 'test', '-e', target_path])
        remote.shell(['docker', 'exec', name, 'bash', '-c',
            'mkdir -p "$1" && find "$1" -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +',
            'sweflip-snapshot', workspace])
        # Docker extracts a tar stream without relying on product-image tar.
        reader = 'gzip -dc' if compress_transport else 'cat'
        remote.shell(['bash', '-c', 'set -o pipefail; ' + reader + ' "$2" | docker cp - "$1"',
                      'sweflip-copy', name + ':' + workspace + '/', target],
                      timeout=7200 if compress_transport else 600)
        return remote.shell(['docker', 'commit', name], timeout=600).strip()
    finally:
        remote.shell(['docker', 'rm', '-f', name])


def read_image(remote, image):
    return json.loads(remote.shell(['docker', 'image', 'inspect', image]))[0]


def grade(private, phase, source, output, host=None):
    row = read(private / 'source.json')
    metadata = read(private / 'harbor.json')
    host = host or os.environ.get('SWEFLIP_EVAL_HOST') or metadata['evaluation_host']
    run_id = uuid.uuid4().hex
    folder = output / ('evaluation-' + run_id)
    folder.mkdir(parents=True)
    request = read(private / 'request.json')
    request.update(trial_probe_setup_follow_official_driver=True,
                   trial_solver_snapshot=True)
    save(folder / 'request.json', request)
    adapter = sweeper_adapter(row) if row['kind'] == 'sweeper' else E2ERemote
    remote = adapter(host, folder, row, 'harbor-evaluation')
    image = snapshot(remote, private, source, folder, run_id)
    remote.reference_image = image
    remote.base_image = image
    if row['kind'] == 'sweeper':
        runtime = read(private / 'runtime-config.json')
        remote.original_runtime_config = dict(Entrypoint=runtime['entrypoint'], Cmd=runtime['command'])
        env = read(private / 'reference-environment.json')
        browser = env['browser_image_id']
        try:
            read_image(remote, browser)
        except RuntimeError:
            remote.pull(env['browser_pinned_image'][0])
        remote.browser_image = browser
    material = read(private / 'material.json')
    if material.get('reference_edits') or material.get('reference_create_files') or material.get('reference_delete_files'):
        raise RuntimeError('Verifier material must not contain reference edits')
    expected = read(private / 'expected-rounds.json')[str(phase)]
    checks = {}
    try:
        remote.sync(material)
        for group in ['upstream', 'legacy_p2f', 'new_f2p', 'p2p']:
            checks[group] = remote.execute('test', 'round1', group, 'harbor-' + group)
            save(folder / 'partial.json', checks)
        rewards, records = assess(checks, expected, phase)
        save(output / 'grade.json', dict(phase=phase, rewards=rewards, groups=records,
            candidate_image=image, host=host, reference_installed=False,
            trial_evaluation_protocol_version=4, source='Harbor checksummed opaque workspace archive'))
        save(output / 'reward.json', rewards)
        return rewards
    finally:
        # Only the one anonymous image created by this invocation is removed.
        remote.shell(['docker', 'image', 'rm', image])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--private', type=Path, default=Path('/tests/private'))
    parser.add_argument('--phase', type=int, choices=[1, 2], required=True)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--output', type=Path, default=Path('/logs/verifier'))
    parser.add_argument('--host')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    # Fail closed even if SSH, image transport or a native verifier crashes.
    save(args.output / 'reward.json', dict(reward=0, round_passed=0, flip_side_passed=0))
    source = args.source or Path('/tmp/sweflip-round' + str(args.phase) + '/workspace.tar')
    if not source.is_file():
        raise RuntimeError('Missing collected solver workspace archive: ' + str(source))
    print(json.dumps(grade(args.private, args.phase, source, args.output, args.host)))


if __name__ == '__main__':
    main()
