"""Content-verified public registry blobs shared by niufang's CPU workers."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import os
from pathlib import Path
import re
import time

CACHE = Path(os.environ.get('SWEFLIP_REGISTRY_BLOB_CACHE', '/mnt/jfs/home/niufang/sweflip/runtime-cache/registry-blobs'))
# The approved cluster proxy reliably completes 64 KiB ranged responses;
# larger responses can be truncated after exactly that amount of content.
CHUNK = 64 * 1024


def cached_blob(digest, size, fetch):
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', digest):
        raise ValueError('Unsupported public content digest')
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / (digest.split(':')[1] + '.blob')
    lock = target.with_suffix('.lock')
    with lock.open('a+b') as handle:
        while True:
            if target.exists() and target.stat().st_size == size:
                target.touch()
                return target
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(1)
        if target.exists() and target.stat().st_size == size:
            target.touch()
            return target
        partial = target.with_suffix('.partial')
        def download(start):
            if target.exists() and target.stat().st_size == size:
                return start, None
            end = min(start + CHUNK, size) - 1
            for attempt in range(3):
                try:
                    if target.exists() and target.stat().st_size == size:
                        return start, None
                    with fetch(digest, f'bytes={start}-{end}') as response:
                        if target.exists() and target.stat().st_size == size:
                            return start, None
                        content_range = response.headers.get('Content-Range')
                        if response.status == 200:
                            if start != 0 or int(response.headers.get('Content-Length', -1)) != size:
                                raise ValueError('Registry ignored a partial blob range')
                            value = response.read()
                            if len(value) != size:
                                raise ValueError('Incomplete full registry blob')
                            return start, value
                        if response.status != 206 or content_range != f'bytes {start}-{end}/{size}':
                            raise ValueError('Registry returned an incorrect blob range')
                        value = response.read()
                        if len(value) != end - start + 1:
                            raise ValueError('Incomplete registry blob range')
                        return start, value
                except Exception:
                    if target.exists() and target.stat().st_size == size:
                        return start, None
                    if attempt == 2:
                        raise
                    time.sleep(attempt + 1)
        print('prefetch public blob ' + digest[:20] + ' bytes=' + str(size), flush=True)
        try:
            with partial.open('w+b') as output:
                output.truncate(size)
                with ThreadPoolExecutor(max_workers=16) as pool:
                    for start, value in pool.map(download, range(0, size, CHUNK)):
                        if value is None:
                            continue
                        output.seek(start)
                        output.write(value)
                output.flush()
                if target.exists() and target.stat().st_size == size:
                    output.close()
                    partial.unlink(missing_ok=True)
                    return target
                output.seek(0)
                actual = hashlib.file_digest(output, 'sha256').hexdigest()
                if actual != digest.split(':')[1]:
                    raise ValueError('Public registry blob content digest mismatch')
            partial.replace(target)
            return target
        except Exception:
            partial.unlink(missing_ok=True)
            if target.exists() and target.stat().st_size == size:
                return target
            raise


def evict():
    """Bound only this tool's own verified public-blob cache to 96 GiB."""
    if not CACHE.exists():
        return
    files = []
    for path in CACHE.glob('*.blob'):
        try:
            info = path.stat()
        except FileNotFoundError:
            # Other CPU nodes evict from the same personal shared cache.
            continue
        files.append((info.st_mtime, info.st_size, path))
    files.sort()
    total = sum(size for _, size, _ in files)
    for _, _, path in files:
        if total <= 96 * 1024 ** 3:
            break
        # Active pulls and newly prefetched blobs receive a grace period.
        try:
            with path.with_suffix('.lock').open('a+b') as handle:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                info = path.stat()
                if time.time() - info.st_mtime < 1800:
                    continue
                size = info.st_size
                path.unlink()
                total -= size
        except (BlockingIOError, FileNotFoundError):
            continue
