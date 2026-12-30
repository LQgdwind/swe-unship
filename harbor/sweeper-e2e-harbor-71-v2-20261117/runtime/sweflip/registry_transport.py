"""Download official images on the reachable controller and verify host import."""
import hashlib
import json
from pathlib import Path
import subprocess

from .api_capacity import api_slot
from .bulk_review import save
from .registry_fetch import fetch

ROOT = Path(__file__).resolve().parents[1]


def key(image):
    return hashlib.sha256(image.encode()).hexdigest()[:16]


def receipt_path(remote, image):
    return remote.job / 'registry-transport' / key(image) / 'verified-import.json'


def host_receipt_path(remote, image):
    host_key = hashlib.sha256(remote.host.encode()).hexdigest()[:16]
    return ROOT / 'work/registry-imports' / host_key / (key(image) + '.json')


def imported_tag(image):
    return image.split('@', 1)[0] + ':sweflip-pinned' if '@' in image else image


def verified_import(remote, image):
    cache = ROOT / 'work/registry-cache' / key(image)
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / 'docker-image.tar.gz'
    with api_slot(cache / 'leases', slots=1):
        receipt = cache / 'receipt.json'
        if not receipt.exists() or not archive.exists():
            with api_slot(ROOT / 'work/registry-download-admission', slots=2):
                data = fetch(image, cache, '', load=False, blob_cache=ROOT / 'work/registry-blobs')
        else:
            data = json.loads(receipt.read_text(encoding='utf-8'))
        if data['image'] != image or not data.get('all_compressed_and_uncompressed_layers_verified'):
            raise RuntimeError('Registry cache has no matching verified image')
        with archive.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        destination = remote.remote + '/registry/' + key(image)
        remote.shell(['mkdir', '-p', destination])
        target = destination + '/docker-image.tar.gz'
        subprocess.run(['scp', '-q', str(archive), remote.host + ':' + target], check=True, timeout=1800)
        remote_digest = remote.shell(['sha256sum', target], timeout=180).split()[0]
        if remote_digest != digest:
            raise RuntimeError('Transferred original Docker archive failed digest verification')
        output = remote.shell(['docker', 'load', '-i', target], timeout=1800)
        actual = json.loads(remote.shell(['docker', 'image', 'inspect', imported_tag(image)]))[0]
        if actual['Id'] != data['image_id']:
            raise RuntimeError('Host Docker imported a different image configuration')
        result = dict(data, imported=True, host=remote.host, archive_sha256=digest,
            archive_bytes=archive.stat().st_size, transferred_archive_verified=True,
            host_configuration_digest_verified=True, remote_archive=target,
            transport='Controller direct anonymous GHCR HTTPS; checked layers/config; checked SCP; docker load')
        save(receipt_path(remote, image), result)
        save(host_receipt_path(remote, image), result)
        return output


def inspect(remote, image):
    paths = [receipt_path(remote, image), host_receipt_path(remote, image)]
    try:
        actual = json.loads(remote.shell(['docker', 'image', 'inspect', image]))[0]
    except RuntimeError:
        # docker load cannot attach RepoDigests; a digest-addressed input can
        # still be resolved through its verified host/configuration receipt.
        record = next((json.loads(p.read_text(encoding='utf-8')) for p in paths
                       if p.exists()), None)
        if (not record or record.get('host') != remote.host or record.get('image') != image
                or not record.get('host_configuration_digest_verified')):
            raise
        actual = json.loads(remote.shell(['docker', 'image', 'inspect', record['image_id']]))[0]
    if not actual.get('RepoDigests'):
        for path in paths:
            if not path.exists():
                continue
            record = json.loads(path.read_text(encoding='utf-8'))
            if (record.get('host') != remote.host or record.get('image') != image or
                    actual['Id'] != record['image_id'] or not record.get('host_configuration_digest_verified')):
                continue
            actual['RepoDigests'] = [record['pinned_image']]
            actual['sweflip_verified_registry_transport'] = record
            save(receipt_path(remote, image), record)
            save(host_receipt_path(remote, image), record)
            break
    return actual
