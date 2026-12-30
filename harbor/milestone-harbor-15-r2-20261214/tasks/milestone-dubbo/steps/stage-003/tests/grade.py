"""Harbor separate-verifier transport to a prepared native evaluation host."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import tarfile
import uuid


def invoke(argv, **kwargs):
    return subprocess.run(argv, check=True, capture_output=True, **kwargs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path, default=Path('/tests/config.json'))
    parser.add_argument('--output', type=Path, default=Path('/logs/verifier'))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    reward = args.output / 'reward.json'
    reward.write_text(json.dumps(dict(reward=0, stage_passed=0)))
    config = json.loads(args.config.read_text())
    source = Path(config['artifact'])
    checksum = source.with_suffix(source.suffix + '.sha256')
    expected = checksum.read_text().split()
    with source.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if expected != [actual, source.name]:
        raise RuntimeError('Missing or corrupt Harbor collected artifact')
    host = os.environ.get('SWEFLIP_EVAL_HOST') or config['host']
    root = os.environ.get('SWEFLIP_MILESTONE_NATIVE_ROOT') or config['native_root']
    trial = root + '/evaluations/' + uuid.uuid4().hex
    ssh = ['ssh', '-T', '-o', 'BatchMode=yes', host]
    invoke([*ssh, shlex.join(['mkdir', '-p', trial])])
    invoke(['scp', '-q', str(source), str(checksum), host + ':' + trial + '/'])
    command = ['env', 'PYTHONPATH=' + root, 'python3', root + '/sweflip/harbor_support/milestone_native.py',
               'grade', '--root', root, '--repo', config['repo'], '--stage', config['stage'],
               '--source', trial + '/' + source.name, '--output', trial + '/result']
    execution = subprocess.run([*ssh, shlex.join(command)], capture_output=True, timeout=21600)
    (args.output / 'native-stdout.log').write_bytes(execution.stdout)
    (args.output / 'native-stderr.log').write_bytes(execution.stderr)
    # Fetch only evaluation files; no candidate archive is unpacked here.
    receipt = invoke([*ssh, shlex.join(['tar', '-czf', '-', '-C', trial + '/result', '.'])])
    import io
    target = args.output / 'native'
    target.mkdir()
    with tarfile.open(fileobj=io.BytesIO(receipt.stdout)) as archive:
        archive.extractall(target, filter='data')
    if execution.returncode:
        raise RuntimeError('Native evaluation failed; see native-stderr.log')
    values = json.loads((target / 'reward.json').read_text())
    if set(values) != {'reward', 'stage_passed'} or any(type(v) is not int or v not in [0, 1] for v in values.values()):
        raise RuntimeError('Invalid native reward')
    reward.write_text(json.dumps(values) + '\n')
    print(json.dumps(values))


if __name__ == '__main__':
    main()
