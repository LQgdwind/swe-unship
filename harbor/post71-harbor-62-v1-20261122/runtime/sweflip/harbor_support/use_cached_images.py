"""Use local official-image tags only after checking frozen configuration IDs.

For CPU hosts whose registry access is blocked. Run on the Docker host against
an extracted release. Original pins remain recorded in provenance/manifest.
"""
import argparse
import json
from pathlib import Path
import subprocess


def inspect(image):
    run = subprocess.run(['docker', 'image', 'inspect', image], capture_output=True, text=True)
    return json.loads(run.stdout)[0] if run.returncode == 0 else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--release', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--task', action='append', help='Task ID; repeat to select multiple tasks')
    args = parser.parse_args()
    root = args.release.resolve()
    manifest = json.loads((root / 'manifest.json').read_text())
    changes, unavailable = [], []
    for task in manifest['tasks']:
        if args.task and task['id'] not in args.task:
            continue
        directory = root / task['path']
        env = json.loads((directory / 'steps/round1/tests/private/reference-environment.json').read_text())
        public = json.loads((directory / 'provenance/original-environment.json').read_text())
        inputs = [(directory / 'environment/Dockerfile', env['original_image_id'], public['image'])]
        if task['source'] == 'sweeper':
            inputs = [(directory / 'environment/Dockerfile', env['agent_image_id'], public['agent_image']),
                      (directory / 'environment/product.Dockerfile', env['prediction_image_id'], public['product_image'])]
        for path, image_id, pinned in inputs:
            actual = inspect(image_id)
            if not actual:
                unavailable.append(dict(task=task['id'], image=pinned, image_id=image_id))
                continue
            if actual['Id'] != image_id:
                raise RuntimeError('Local image identity mismatch')
            tag = 'sweflip-harbor-input:' + image_id.removeprefix('sha256:')
            subprocess.run(['docker', 'tag', image_id, tag], check=True)
            lines = path.read_text().splitlines()
            if not lines[0].startswith('FROM '):
                raise RuntimeError('Unexpected environment Dockerfile')
            lines[0] = 'FROM ' + tag
            path.write_text('\n'.join(lines) + '\n')
            if path.name == 'Dockerfile' and task['source'] == 'sweeper':
                compose = directory / 'environment/docker-compose.yaml'
                document = json.loads(compose.read_text())
                document['services']['relay']['image'] = tag
                compose.write_text(json.dumps(document, indent=2) + '\n')
            changes.append(dict(task=task['id'], file=str(path.relative_to(root)),
                                original_pin=pinned, verified_image_id=image_id, local_tag=tag))
    result = dict(changes=changes, unavailable=unavailable,
                  note='Expected local infrastructure substitutions; FILES.sha256 describes the original archive')
    (root / 'CACHED_IMAGES.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(changed=len(changes), unavailable=len(unavailable))))
    if unavailable:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
