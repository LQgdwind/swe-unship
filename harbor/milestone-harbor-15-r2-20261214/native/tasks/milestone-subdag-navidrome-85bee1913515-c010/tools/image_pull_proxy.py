"""Anonymous per-job registry relay; no shared Docker daemon configuration changes.

Run on the CPU node. Docker talks to loopback; upstream traffic uses its approved
HTTP proxy. Registry content is streamed unchanged, so manifest digests survive.
"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from registry_blob_cache import cached_blob, evict

ACCEPT = ', '.join(['application/vnd.oci.image.index.v1+json', 'application/vnd.docker.distribution.manifest.list.v2+json',
                    'application/vnd.oci.image.manifest.v1+json', 'application/vnd.docker.distribution.manifest.v2+json'])


def registry_open(opener, request, timeout):
    """Retry a bounded set of transient relay errors without changing bytes."""
    for attempt in range(6):
        try:
            return opener.open(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            if error.code not in {429, 502, 503, 504} or attempt == 5:
                raise
            retry_after = error.headers.get('Retry-After', '')
            delay = min(60, max(2 ** (attempt + 1), int(retry_after) if retry_after.isdigit() else 0))
            error.close()
        except (urllib.error.URLError, TimeoutError):
            if attempt == 5:
                raise
            delay = min(60, 2 ** (attempt + 1))
        time.sleep(delay)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('image')
    parser.add_argument('output')
    args = parser.parse_args()
    image = args.image
    first, _, rest = image.partition('/')
    if '.' in first or ':' in first:
        registry, name = first, rest
    else:
        registry, name = 'registry-1.docker.io', image
    if registry in {'docker.io', 'index.docker.io'}:
        registry = 'registry-1.docker.io'
    if '@' in name:
        repository, ref = name.split('@', 1)
    else:
        repository, separator, ref = name.rpartition(':')
        if not separator:
            repository, ref = name, 'latest'
    if registry == 'registry-1.docker.io' and '/' not in repository:
        repository = 'library/' + repository
    proxy_url = (os.environ.get('SWEFLIP_REGISTRY_PROXY') or os.environ.get('https_proxy')
                 or os.environ.get('HTTPS_PROXY') or os.environ.get('http_proxy')
                 or os.environ.get('HTTP_PROXY') or '').strip()
    opener = (urllib.request.build_opener(urllib.request.ProxyHandler({'http': proxy_url, 'https': proxy_url}))
              if proxy_url else urllib.request.build_opener())
    token = None
    token_lock = threading.Lock()
    manifests = {}
    local_reference = 'sha-' + ref.split(':')[-1][:32] if ':' in ref else ref
    def fetch(path, range_header=None):
        nonlocal token
        headers = {'Accept': ACCEPT, 'User-Agent': 'sweflip-registry-relay/1'}
        if range_header:
            headers['Range'] = range_header
        if token:
            headers['Authorization'] = 'Bearer ' + token
        url = 'https://' + registry + path
        try:
            return registry_open(opener, urllib.request.Request(url, headers=headers), timeout=180)
        except urllib.error.HTTPError as error:
            if error.code != 401:
                raise
            challenge = error.headers.get('WWW-Authenticate', '')
            fields = dict(re.findall(r'(\w+)="([^"]*)"', challenge))
            realm = fields.pop('realm')
            if not realm.startswith('https://'):
                raise ValueError('Registry token realm must use HTTPS')
            with token_lock:
                with registry_open(opener, realm + '?' + urllib.parse.urlencode(fields), timeout=60) as response:
                    auth = json.load(response)
                token = auth.get('token') or auth['access_token']
            headers['Authorization'] = 'Bearer ' + token
            return registry_open(opener, urllib.request.Request(url, headers=headers), timeout=180)
    blob_paths = {}
    def prefetch_manifest(reference):
        with fetch('/v2/' + repository + '/manifests/' + reference) as response:
            document = json.load(response)
            if response.headers.get('Docker-Content-Digest'):
                manifests[reference] = response.headers['Docker-Content-Digest']
        if document.get('manifests'):
            for entry in document['manifests']:
                platform = entry.get('platform', {})
                if platform.get('os') == 'linux' and platform.get('architecture') == 'amd64':
                    prefetch_manifest(entry['digest'])
            return
        descriptors = [document['config'], *document.get('layers', [])]
        def load_blob(descriptor):
            digest = descriptor['digest']
            path = cached_blob(digest, descriptor['size'],
                               lambda blob, byte_range: fetch('/v2/' + repository + '/blobs/' + blob, byte_range))
            return digest, path
        with ThreadPoolExecutor(max_workers=3) as pool:
            blob_paths.update(pool.map(load_blob, descriptors))
    # Finish and hash-check shared blobs before Docker connects, so slow
    # proxy transfers cannot trigger daemon stream timeouts/restart loops.
    prefetch_manifest(ref)
    evict()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass
        def do_HEAD(self):
            self.serve(False)
        def do_GET(self):
            self.serve(True)
        def serve(self, body):
            received = 0
            started = __import__('time').time()
            if self.path.rstrip('/') == '/v2':
                self.send_response(200)
                self.send_header('Content-Length', '2')
                self.end_headers()
                if body:
                    self.wfile.write(b'{}')
                return
            prefix = '/v2/sweflip-image/'
            if not self.path.startswith(prefix):
                self.send_error(404)
                return
            suffix = self.path[len(prefix):]
            if suffix == 'manifests/' + local_reference:
                suffix = 'manifests/' + ref
            try:
                digest = suffix.removeprefix('blobs/') if suffix.startswith('blobs/') else None
                if digest in blob_paths:
                    path = blob_paths[digest]
                    total = path.stat().st_size
                    requested = self.headers.get('Range', '')
                    match = re.fullmatch(r'bytes=(\d+)-(\d*)', requested) if requested else None
                    if requested and not match:
                        raise ValueError('Unsupported cached blob range')
                    start = int(match.group(1)) if match else 0
                    end = min(int(match.group(2)), total - 1) if match and match.group(2) else total - 1
                    if start > end:
                        self.send_error(416)
                        return
                    self.send_response(206 if requested else 200)
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Length', str(end - start + 1))
                    self.send_header('Docker-Content-Digest', digest)
                    self.send_header('Accept-Ranges', 'bytes')
                    if requested:
                        self.send_header('Content-Range', f'bytes {start}-{end}/{total}')
                    self.end_headers()
                    if body:
                        with path.open('rb') as source:
                            source.seek(start)
                            left = end - start + 1
                            while left:
                                chunk = source.read(min(left, 1024 * 1024))
                                if not chunk:
                                    raise ValueError('Verified blob cache became incomplete')
                                self.wfile.write(chunk)
                                left -= len(chunk)
                                received += len(chunk)
                    return
                if suffix.startswith('blobs/'):
                    # The cluster proxy stalls long unbounded blob streams.
                    # Bound upstream ranges while preserving the exact blob
                    # bytes and the client's original HTTP range semantics.
                    requested = self.headers.get('Range', '')
                    match = re.fullmatch(r'bytes=(\d+)-(\d*)', requested) if requested else None
                    if requested and not match:
                        raise ValueError('Unsupported blob range')
                    start = int(match.group(1)) if match else 0
                    wanted_end = int(match.group(2)) if match and match.group(2) else None
                    size = 4 * 1024 * 1024
                    offset = start
                    upstream = fetch('/v2/' + repository + '/' + suffix,
                                     f'bytes={offset}-{min(offset + size - 1, wanted_end) if wanted_end is not None else offset + size - 1}')
                    if upstream.status == 206:
                        def range_info(response):
                            value = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', response.headers.get('Content-Range', ''))
                            if not value:
                                raise ValueError('Registry omitted exact range identity')
                            return tuple(map(int, value.groups()))
                        first, last, total = range_info(upstream)
                        if first != start:
                            raise ValueError('Registry returned a different range')
                        end = min(wanted_end, total - 1) if wanted_end is not None else total - 1
                        self.send_response(206 if requested else 200)
                        self.send_header('Content-Type', upstream.headers.get('Content-Type', 'application/octet-stream'))
                        self.send_header('Content-Length', str(end - start + 1))
                        self.send_header('Accept-Ranges', 'bytes')
                        if requested:
                            self.send_header('Content-Range', f'bytes {start}-{end}/{total}')
                        self.end_headers()
                        if not body:
                            upstream.close()
                            return
                        while offset <= end:
                            first, last, observed_total = range_info(upstream)
                            if first != offset or observed_total != total or last > end:
                                raise ValueError('Registry changed blob range identity')
                            chunk_bytes = 0
                            while True:
                                chunk = upstream.read(65536)
                                if not chunk:
                                    break
                                chunk_bytes += len(chunk)
                                self.wfile.write(chunk)
                                received += len(chunk)
                            upstream.close()
                            if chunk_bytes != last - first + 1:
                                raise ValueError('Incomplete registry range')
                            offset = last + 1
                            if offset <= end:
                                upstream = fetch('/v2/' + repository + '/' + suffix,
                                                 f'bytes={offset}-{min(offset + size - 1, end)}')
                        return
                    upstream.close()
                upstream = fetch('/v2/' + repository + '/' + suffix, self.headers.get('Range'))
                print('registry response ' + suffix.split('/')[-1][:20] + ' ' + str(upstream.status)
                      + ' bytes=' + str(upstream.headers.get('Content-Length'))
                      + ' range=' + str(upstream.headers.get('Content-Range')), flush=True)
                if suffix.startswith('manifests/'):
                    digest = upstream.headers.get('Docker-Content-Digest')
                    if digest:
                        manifests[suffix.split('/', 1)[1]] = digest
                self.send_response(upstream.status)
                for header in ['Content-Type', 'Content-Length', 'Content-Range', 'Docker-Content-Digest', 'Accept-Ranges']:
                    if upstream.headers.get(header):
                        self.send_header(header, upstream.headers[header])
                self.end_headers()
                if body:
                    while True:
                        chunk = upstream.read(65536)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        received += len(chunk)
                upstream.close()
            except (BrokenPipeError, ConnectionResetError):
                print('registry client disconnected; bytes=' + str(received), flush=True)
            except Exception as error:
                # No authorization headers or signed blob URLs enter logs.
                print('upstream failure: ' + type(error).__name__, flush=True)
                try:
                    self.send_error(502, 'Upstream registry unavailable')
                except OSError:
                    pass
            finally:
                if body:
                    print('registry transfer bytes=' + str(received) + ' seconds='
                          + str(round(__import__('time').time() - started, 1)), flush=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    local_image = f'127.0.0.1:{server.server_port}/sweflip-image:' + local_reference
    try:
        run = subprocess.run(['docker', 'pull', local_image], timeout=3600)
        if run.returncode:
            raise RuntimeError('Loopback registry pull failed')
        data = json.loads(subprocess.check_output(['docker', 'image', 'inspect', local_image]))[0]
        digest = manifests.get(ref) or (ref if ref.startswith('sha256:') else None)
        if not digest:
            raise ValueError('Registry omitted immutable manifest digest')
        public_registry = 'docker.io' if registry == 'registry-1.docker.io' else registry
        result = {'original_image': image, 'local_tag': local_image, 'image_id': data['Id'],
                  'public_pinned_image': public_registry + '/' + repository + '@' + digest,
                  'manifest_digest': digest, 'transport': 'anonymous loopback relay via approved HTTP proxy'}
        Path(args.output).write_text(json.dumps(result, indent=2))
        print(json.dumps(result), flush=True)
    finally:
        server.shutdown()


if __name__ == '__main__':
    main()
