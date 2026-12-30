"""Collect original blobs without conflating Git refs from different carriers."""
import hashlib
import json


def current_snapshot_blobs(job, paths=None):
    environment = json.loads((job / 'environment.json').read_text(encoding='utf-8'))
    image = environment['runtime_image_id']
    blobs, identities = {}, {}
    for inspection in sorted(job.glob('original-snapshot-inspection-*.json')):
        document = json.loads(inspection.read_text(encoding='utf-8'))
        if document['query'].get('runtime_image_id') != image:
            continue
        for original in document['blobs']:
            if paths is not None and original['path'] not in paths:
                continue
            if 'content' not in original:
                continue
            digest = hashlib.sha256(original['content'].encode('utf-8')).hexdigest()
            if digest != original['sha256']:
                raise ValueError('Original snapshot content hash mismatch: ' + str(inspection))
            for ref in original['refs']:
                identity = original['path'], ref
                if identity in identities and identities[identity] != digest:
                    raise ValueError('Conflicting original ref inside current carrier: ' + repr(identity))
                identities[identity] = digest
            key = original['path'], digest
            if key not in blobs:
                blobs[key] = {**original, 'refs': list(original['refs'])}
            else:
                blobs[key]['refs'] = sorted(set(blobs[key]['refs']) | set(original['refs']))
    return list(blobs.values())
