"""Bounded per-node cache of only the registry tags created by this campaign."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time


def active_tag(campaign, job, role='source'):
    identity = '/'.join([campaign, job, role])
    return 'niufang-sweflip-active:' + hashlib.sha256(identity.encode()).hexdigest()[:24]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('tag')
    parser.add_argument('pin')
    parser.add_argument('image_id')
    parser.add_argument('--relay-tag')
    args = parser.parse_args()
    if not args.tag.startswith('niufang-sweflip-cache:') or '@sha256:' not in args.pin:
        raise ValueError('Cache requires an owned tag and immutable public identity')
    args.directory.mkdir(parents=True, exist_ok=True)
    path = args.directory / (args.tag.split(':')[1] + '.json')
    record = {'tag': args.tag, 'pinned_image': args.pin, 'image_id': args.image_id, 'last_used': time.time()}
    if args.relay_tag:
        if not args.relay_tag.startswith('127.0.0.1:') or '/sweflip-image:' not in args.relay_tag:
            raise ValueError('Not an owned loopback relay tag')
        record['relay_tag'] = args.relay_tag
    elif path.exists():
        record['relay_tag'] = json.loads(path.read_text()).get('relay_tag')
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(record))
    temporary.replace(path)
    receipts = sorted(args.directory.glob('*.json'), key=lambda p: json.loads(p.read_text())['last_used'], reverse=True)
    for stale in receipts[4:]:
        old = json.loads(stale.read_text())
        if not old['tag'].startswith('niufang-sweflip-cache:'):
            continue
        tags = [old['tag']]
        relay = old.get('relay_tag')
        if relay and relay.startswith('127.0.0.1:') and '/sweflip-image:' in relay:
            tags.append(relay)
        # Never --force, prune, or remove a public/preexisting tag.
        try:
            result = subprocess.run(['docker', 'image', 'rm', *tags], stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=30)
        except subprocess.TimeoutExpired:
            # Cache maintenance must not prevent an already verified image
            # from starting; retain the receipt for a later bounded attempt.
            continue
        if result.returncode == 0:
            stale.unlink()


if __name__ == '__main__':
    main()
