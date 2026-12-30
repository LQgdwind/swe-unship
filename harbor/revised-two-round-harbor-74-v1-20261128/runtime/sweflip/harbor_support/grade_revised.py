"""Harbor transport for the sealed original-requirement-deferral graders.

Each task retains its exact previously verified native grader. Content-addressed
files deduplicate the frozen pipelines without replacing them with current code.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import uuid

from sweflip.bulk_review import save
from sweflip.harbor_support.archive import validate_archive
from sweflip.harbor_support.grade import snapshot
from sweflip.round_revision_export import _adapter, _entrypoint_call


def materialize_pipeline(private, store):
    private, store = Path(private), Path(store)
    manifest = json.loads((private / 'pipeline-files.json').read_text('utf-8'))
    root = private / 'pipeline'
    root.mkdir(exist_ok=True)
    if root.resolve() != root.absolute():
        raise ValueError('Pipeline root must not be a symlink')
    for name, digest in manifest.items():
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name:
            raise ValueError('Unsafe frozen pipeline path')
        if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
            raise ValueError('Invalid frozen pipeline digest')
        source = store / digest
        if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
            raise ValueError('Corrupt frozen pipeline blob: ' + digest)
        target = root / name
        if target.is_symlink() or not target.resolve().is_relative_to(root.resolve()):
            raise ValueError('Frozen pipeline target escapes root')
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_symlink() or not target.resolve().is_relative_to(root.resolve()):
            raise ValueError('Frozen pipeline target escapes root')
        shutil.copyfile(source, target)
    return root


def grade(private, phase, source, output, *, host=None, previous=None, store=None):
    private, source, output = Path(private), Path(source), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    zero = dict(reward=0, round_passed=0, flip_side_passed=0)
    save(output / 'reward.json', zero)
    if phase not in (1, 2):
        raise ValueError('Expected phase 1 or 2')
    # Validate both artifacts before any backend activity. The first artifact is
    # supplied by the trusted Harbor host launcher, never the round-two sandbox.
    if phase == 2:
        if previous is None or not Path(previous).is_file():
            raise RuntimeError('Missing trusted round-one workspace')
        validate_archive(Path(previous))
    validate_archive(source)
    store = Path(store or os.environ.get('SWEFLIP_PIPELINE_STORE', '/opt/sweflip/pipeline-blobs'))
    materialize_pipeline(private, store)
    row = json.loads((private / 'source.json').read_text('utf-8'))
    metadata = json.loads((private / 'harbor.json').read_text('utf-8'))
    host = host or os.environ.get('SWEFLIP_EVAL_HOST') or metadata['evaluation_host']
    run_id = uuid.uuid4().hex
    folder = output / ('transport-' + run_id)
    folder.mkdir()
    remote = _adapter(row)(host, folder, row, 'harbor-revised-' + run_id)
    images = []
    try:
        previous_image = None
        if phase == 2:
            previous_image = snapshot(remote, private, Path(previous), folder, run_id + '-r1',
                                      compress_transport=True)
            images.append(previous_image)
        image = snapshot(remote, private, source, folder, run_id + '-r' + str(phase),
                         compress_transport=True)
        images.append(image)
        native = _entrypoint_call(private, phase, image, host, output / 'native-result.json',
                                  round1_image=previous_image, timeout=21000)
        if (native.get('phase') != phase or native.get('solver_image') != image
                or native.get('reference_installed') is not False):
            raise RuntimeError('Frozen grader returned a different solver identity')
        passed = native.get('passed') is True and native.get('reward') == 1
        rewards = {k: int(passed) for k in zero}
        save(output / 'grade.json', dict(native, rewards=rewards,
             harbor_evaluation_protocol_version=6,
             frozen_native_grader=True, trusted_round1_artifact=phase == 2))
        save(output / 'reward.json', rewards)
        return rewards
    finally:
        cleanup_errors = []
        for image in images:
            try:
                remote.shell(['docker', 'image', 'rm', image])
            except Exception as error:
                cleanup_errors.append(dict(image=image, error=str(error)))
        save(output / 'image-cleanup.json', dict(images=images, errors=cleanup_errors))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--private', type=Path, default=Path('/tests/private'))
    parser.add_argument('--phase', type=int, choices=[1, 2], required=True)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--previous', type=Path, default=Path('/trusted/round1/workspace.tar'))
    parser.add_argument('--output', type=Path, default=Path('/logs/verifier'))
    parser.add_argument('--store', type=Path)
    parser.add_argument('--host')
    args = parser.parse_args()
    source = args.source or Path(f'/tmp/sweflip-round{args.phase}/workspace.tar')
    print(json.dumps(grade(args.private, args.phase, source, args.output,
                           host=args.host, previous=args.previous, store=args.store)))


if __name__ == '__main__':
    main()
