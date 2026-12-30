"""Anonymous, digest-checked public registry fetch for slow proxy transports.

Runs on a CPU host without changing its shared Docker daemon. No model keys,
registry passwords, image source edits or rebuilt dependencies are involved.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request


ACCEPT = ', '.join(['application/vnd.oci.image.index.v1+json',
    'application/vnd.docker.distribution.manifest.list.v2+json',
    'application/vnd.oci.image.manifest.v1+json',
    'application/vnd.docker.distribution.manifest.v2+json'])


def expand_layer(blob, expanded, expected_digest):
    with blob.open('rb') as stream:
        magic = stream.read(4)
    if magic[:2] == b'\x1f\x8b':
        opener = gzip.open
    elif magic == b'\x28\xb5\x2f\xfd':
        try:
            from compression import zstd
        except ImportError as error:
            raise RuntimeError('Official layer uses zstd; registry controller requires Python 3.14+') from error
        opener = zstd.open
    else:
        opener = open
    with opener(blob, 'rb') as stream, expanded.open('wb') as output:
        shutil.copyfileobj(stream, output, 1024 * 1024)
    with expanded.open('rb') as stream:
        actual = 'sha256:' + hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected_digest:
        raise RuntimeError('Uncompressed rootfs layer digest mismatch')


class Registry:
    def __init__(self, registry, repo, proxy):
        self.registry, self.repo = registry, repo
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({'http': proxy, 'https': proxy} if proxy else {}))
        self.token = None

    def open(self, url, accept=None):
        headers = {'User-Agent': 'sweflip-public-registry/1', 'Accept': accept or 'application/octet-stream'}
        if self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        for attempt in range(4):
            try:
                return self.opener.open(urllib.request.Request(url, headers=headers), timeout=180)
            except urllib.error.HTTPError as error:
                if error.code == 401 and not self.token:
                    challenge = error.headers.get('WWW-Authenticate', '')
                    fields = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
                    realm = fields.pop('realm')
                    if urllib.parse.urlparse(realm).scheme != 'https':
                        raise RuntimeError('Registry authentication endpoint is not HTTPS')
                    fields.setdefault('scope', 'repository:' + self.repo + ':pull')
                    with self.opener.open(realm + '?' + urllib.parse.urlencode(fields), timeout=180) as response:
                        auth = json.load(response)
                    self.token = auth.get('token') or auth['access_token']
                    headers['Authorization'] = 'Bearer ' + self.token
                    continue
                if error.code not in {429, 500, 502, 503, 504} or attempt == 3:
                    raise
            except (urllib.error.URLError, TimeoutError):
                if attempt == 3:
                    raise
            time.sleep(5 * (attempt + 1))
        raise RuntimeError('Registry transport did not establish a response')

    def manifest(self, reference):
        with self.open('https://' + self.registry + '/v2/' + self.repo + '/manifests/' + reference, ACCEPT) as response:
            body = response.read()
            digest = 'sha256:' + hashlib.sha256(body).hexdigest()
            announced = response.headers.get('Docker-Content-Digest')
        if announced and digest != announced:
            raise RuntimeError('Registry manifest digest mismatch')
        if reference.startswith('sha256:') and reference != digest:
            raise RuntimeError('Manifest does not match requested immutable digest')
        return json.loads(body), digest, body

    def blob(self, digest, cache):
        if not re.fullmatch(r'sha256:[0-9a-f]{64}', digest):
            raise ValueError('Unsupported registry digest')
        path = cache / digest.split(':')[1]
        if path.exists():
            with path.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() == digest.split(':')[1]:
                    return path
        temporary = path.with_suffix('.partial')
        for attempt in range(3):
            try:
                hasher = hashlib.sha256()
                with self.open('https://' + self.registry + '/v2/' + self.repo + '/blobs/' + digest) as response, temporary.open('wb') as output:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        hasher.update(chunk)
                        output.write(chunk)
                if hasher.hexdigest() != digest.split(':')[1]:
                    raise RuntimeError('Registry blob digest mismatch')
                temporary.replace(path)
                return path
            except (urllib.error.URLError, TimeoutError, OSError):
                if attempt == 2:
                    raise
        raise RuntimeError('Registry blob fetch failed')


def fetch(image, directory, proxy, load=True, blob_cache=None, allow_deepswe_ecr=False):
    directory.mkdir(parents=True, exist_ok=True)
    registry, _, rest = image.partition('/')
    if registry != 'ghcr.io' and not (allow_deepswe_ecr and registry == 'public.ecr.aws'
            and rest.startswith('d3j8x8q7/swe-bench-202605:')):
        raise ValueError('Fallback is restricted to official public GHCR benchmark images')
    if '@' in rest:
        repo, reference = rest.split('@', 1)
    else:
        repo, reference = rest.rsplit(':', 1)
    client = Registry(registry, repo, proxy)
    manifest, root_digest, root_body = client.manifest(reference)
    selected_digest = root_digest
    if 'manifests' in manifest:
        matches = [m for m in manifest['manifests'] if m.get('platform', {}).get('os') == 'linux'
                   and m.get('platform', {}).get('architecture') == 'amd64']
        if len(matches) != 1:
            raise RuntimeError('No unique linux/amd64 image manifest')
        selected_digest = matches[0]['digest']
        manifest, _, _ = client.manifest(selected_digest)
    if manifest.get('schemaVersion') != 2 or 'config' not in manifest or 'layers' not in manifest:
        raise RuntimeError('Unsupported public image manifest')
    cache = Path(blob_cache) if blob_cache is not None else directory / 'blobs'
    cache.mkdir(parents=True, exist_ok=True)

    def blob(digest):
        if blob_cache is None:
            return client.blob(digest, cache)
        if not re.fullmatch(r'sha256:[0-9a-f]{64}', digest):
            raise ValueError('Unsupported registry digest')
        from .api_capacity import api_slot
        # Images often share large base layers. Serialize each content address
        # while retaining the same digest check on every reuse.
        with api_slot(cache / 'leases' / digest.split(':')[1], slots=1):
            return client.blob(digest, cache)

    config_blob = blob(manifest['config']['digest'])
    config = json.loads(config_blob.read_bytes())
    if config.get('architecture') != 'amd64' or config.get('os') != 'linux':
        raise RuntimeError('Image configuration platform mismatch')
    diff_ids = config['rootfs']['diff_ids']
    if len(diff_ids) != len(manifest['layers']):
        raise RuntimeError('Image rootfs/layer counts disagree')
    archive = directory / 'docker-image.tar.gz'
    config_name = manifest['config']['digest'].split(':')[1] + '.json'
    layer_names = []
    with tarfile.open(archive, 'w:gz', compresslevel=1) as tf:
        tf.add(config_blob, arcname=config_name)
        for index, (layer, diff_id) in enumerate(zip(manifest['layers'], diff_ids)):
            layer_blob = blob(layer['digest'])
            expanded = directory / 'expanded-layer.tar'
            expand_layer(layer_blob, expanded, diff_id)
            name = diff_id.split(':')[1] + '/layer.tar'
            layer_names.append(name)
            tf.add(expanded, arcname=name)
            expanded.unlink()
            print(json.dumps(dict(event='verified_layer', number=index + 1, total=len(diff_ids), digest=layer['digest'])), flush=True)
        content = json.dumps([dict(Config=config_name, RepoTags=[image.split('@')[0] if '@' not in image else registry + '/' + repo + ':sweflip-pinned'], Layers=layer_names)]).encode()
        import io
        item = tarfile.TarInfo('manifest.json')
        item.size = len(content)
        tf.addfile(item, io.BytesIO(content))
    if load:
        subprocess.run(['docker', 'load', '-i', str(archive)], check=True, timeout=1800)
        local_tag = image if '@' not in image else registry + '/' + repo + ':sweflip-pinned'
        inspected = json.loads(subprocess.check_output(['docker', 'image', 'inspect', local_tag]))[0]
        if inspected['Id'] != manifest['config']['digest']:
            raise RuntimeError('Imported Docker configuration differs from verified registry configuration')
    receipt = dict(image=image, image_id=manifest['config']['digest'], registry_digest=root_digest,
        selected_manifest_digest=selected_digest, pinned_image=registry + '/' + repo + '@' + root_digest,
        config_digest_verified=True, all_compressed_and_uncompressed_layers_verified=True,
        layer_count=len(diff_ids), imported=load,
        transport='anonymous public registry HTTPS; digest-checked Docker archive' + ('; docker load' if load else ''))
    (directory / 'receipt.json').write_text(json.dumps(receipt, indent=2))
    (directory / 'manifest.json').write_bytes(root_body)
    if load:
        archive.unlink()
    print(json.dumps(receipt), flush=True)
    return receipt


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--image', required=True)
    p.add_argument('--directory', type=Path, required=True)
    p.add_argument('--proxy', default='http://10.0.0.4:3128')
    p.add_argument('--download-only', action='store_true')
    args = p.parse_args()
    fetch(args.image, args.directory, args.proxy, load=not args.download_only)
