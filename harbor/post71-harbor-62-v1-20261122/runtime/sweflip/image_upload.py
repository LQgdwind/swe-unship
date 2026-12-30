"""Resume SSH image uploads only after verifying the existing byte prefix."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time
import uuid

from .bulk_review import save

UPLOAD_TIMEOUT = 7200
REMOTE_FINGERPRINT = '''import hashlib,json,pathlib,sys
p=pathlib.Path(sys.argv[1]); h=hashlib.sha256(); size=0
if p.exists():
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):
   size+=len(b); h.update(b)
print(json.dumps(dict(bytes=size,sha256=h.hexdigest())))'''


def prefix_digest(path, size):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        remaining = size
        while remaining:
            block = stream.read(min(remaining, 8*1024*1024))
            if not block:
                raise RuntimeError('Remote prefix exceeds local archive')
            remaining -= len(block)
            h.update(block)
    return h.hexdigest()


def sftp_quote(value):
    value = str(value)
    if '\n' in value or '\r' in value:
        raise ValueError('SFTP paths cannot contain newlines')
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def upload_archive(remote, archive, target, timeout=UPLOAD_TIMEOUT):
    """Caller owns the archive lease, including any earlier SCP process."""
    archive = Path(archive).resolve()
    local_size = archive.stat().st_size
    with archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    previous = json.loads(remote.shell(['python3', '-c', REMOTE_FINGERPRINT, target], timeout=300))
    offset = previous['bytes']
    quarantine = None
    if offset > local_size or prefix_digest(archive, offset) != previous['sha256']:
        quarantine = target + '.incompatible-' + uuid.uuid4().hex[:12]
        remote.shell(['mv', '--', target, quarantine])
        offset = 0
    record = dict(host=remote.host, target=target, source=str(archive), archive_bytes=local_size,
        archive_sha256=digest, resumed_bytes=offset, remaining_bytes=local_size-offset,
        verified_remote_prefix=True, incompatible_prior_file=quarantine,
        timeout_seconds=timeout, started_unix=time.time(), status='uploading')
    output = Path(remote.job) / 'image-uploads' / (hashlib.sha256(target.encode()).hexdigest()[:16]+'.json')
    save(output, record)
    try:
        if offset < local_size:
            command = 'reput' if offset else 'put'
            batch = command + ' ' + sftp_quote(archive.as_posix()) + ' ' + sftp_quote(target) + '\n'
            with tempfile.TemporaryDirectory(prefix='sweflip-sftp-') as folder:
                script = Path(folder) / 'upload.sftp'
                script.write_text(batch, encoding='utf-8')
                subprocess.run(['sftp', '-q', '-b', str(script), '-o', 'BatchMode=yes',
                    '-o', 'ConnectTimeout=15', '-o', 'ServerAliveInterval=30', remote.host],
                    check=True, timeout=timeout)
        actual = remote.shell(['sha256sum', target], timeout=300).split()[0]
        if actual != digest:
            raise RuntimeError('Transferred original Docker archive failed digest verification')
        record.update(status='verified', transferred_archive_verified=True, finished_unix=time.time())
        save(output, record)
        return record
    except Exception as error:
        record.update(status='interrupted', error=str(error), finished_unix=time.time(),
            partial_file_retained=True)
        save(output, record)
        raise
