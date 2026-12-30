"""Snapshot tracked Git blobs without export-ignore/export-subst filtering."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile


def write_snapshot(repository, revision, destination):
    repository, destination = Path(repository), Path(destination)
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repository), *args])
    commit = git('rev-parse', revision + '^{commit}').decode().strip()
    checkout_timestamp = max(1, int(git('show', '-s', '--format=%ct', commit).strip()))
    entries = git('ls-tree', '-r', '-z', '--full-tree', commit).split(b'\0')
    objects = subprocess.Popen(['git', '-C', str(repository), 'cat-file', '--batch'],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    files = {}
    try:
        with tarfile.open(destination, 'w:gz') as archive:
            for entry in entries:
                if not entry:
                    continue
                metadata, raw_path = entry.split(b'\t', 1)
                mode, kind, oid = metadata.decode().split()
                name = raw_path.decode('utf-8')
                if kind == 'commit':
                    # The official nonrecursive clone does not initialize submodules.
                    files[name] = dict(mode=mode, object_id=oid, kind='uninitialized_gitlink')
                    continue
                if kind != 'blob' or mode not in {'100644', '100755', '120000'}:
                    raise RuntimeError('Unsupported Git tree entry: ' + name)
                objects.stdin.write(oid.encode() + b'\n')
                objects.stdin.flush()
                header = objects.stdout.readline().decode().split()
                if len(header) != 3 or header[:2] != [oid, 'blob']:
                    raise RuntimeError('Git object response mismatch: ' + name)
                body = objects.stdout.read(int(header[2]))
                if len(body) != int(header[2]) or objects.stdout.read(1) != b'\n':
                    raise RuntimeError('Incomplete Git blob: ' + name)
                actual_oid = hashlib.sha1(b'blob ' + str(len(body)).encode() + b'\0' + body).hexdigest()
                if actual_oid != oid:
                    raise RuntimeError('Git blob hash mismatch: ' + name)
                info = tarfile.TarInfo('snapshot/' + name)
                # Zero mtime prevents Yii's asset publisher from copying a
                # missing file (false destination mtime compares equal to 0).
                # A pinned positive commit time is reproducible and retains
                # the ordinary nonzero timestamps of an actual Git checkout.
                info.mtime = checkout_timestamp
                info.mode = 0o755 if mode == '100755' else 0o644
                if mode == '120000':
                    info.type, info.linkname = tarfile.SYMTYPE, body.decode('utf-8')
                    archive.addfile(info)
                else:
                    info.size = len(body)
                    archive.addfile(info, io.BytesIO(body))
                files[name] = dict(mode=mode, object_id=oid, sha256=hashlib.sha256(body).hexdigest())
    finally:
        objects.stdin.close()
        objects.wait(timeout=30)
        objects.stdout.close()
    return dict(commit=commit, files=files, archive_sha256=hashlib.sha256(destination.read_bytes()).hexdigest(),
        checkout_timestamp=checkout_timestamp,
        method='Full tracked Git blobs; attributes never filter or substitute source',
        submodules='Uninitialized, matching official git fetch/checkout without --recurse-submodules')


def _ensure_sources(remote):
    """Pin full snapshots; refuse silently reusing an older filtered environment."""
    from .bulk_review import save
    root = remote.job / 'git-source-snapshots'
    root.mkdir(exist_ok=True)
    manifest_path = root / 'manifest.json'
    record = json.loads(manifest_path.read_text()) if manifest_path.exists() else None
    source = remote.row['source_row']
    revisions = dict(base=source['base_commit'], reference=source['reference_commit'])
    if not record or any(record.get(state, {}).get('commit') != commit
            or not (root / (state + '.tar.gz')).exists()
            or hashlib.sha256((root / (state + '.tar.gz')).read_bytes()).hexdigest() != record[state]['archive_sha256']
            for state, commit in revisions.items()):
        checkout = remote.remote + '/git-snapshot-objects'
        remote.shell(['mkdir', '-p', checkout])
        remote.shell(['git', '-C', checkout, 'init'])
        worker = remote.remote + '/git-snapshot-worker.py'
        subprocess.run(['scp', '-q', str(Path(__file__).resolve()), remote.host + ':' + worker], check=True, timeout=120)
        record = {}
        for state, commit in revisions.items():
            from .api_capacity import api_slot
            fetch_leases = Path(__file__).resolve().parents[1] / 'work/new-bench-runtime/git-fetch-leases'
            for attempt in range(1, 4):
                try:
                    # Reuse already verified local objects after interrupted
                    # snapshot assembly; a second network fetch is unnecessary.
                    try:
                        existing = remote.shell(['git', '-C', checkout, 'rev-parse', '--verify',
                                                 commit + '^{commit}']).strip()
                    except RuntimeError:
                        existing = None
                    if existing == commit:
                        break
                    with api_slot(fetch_leases, slots=2):
                        remote.shell(['git', '-C', checkout, '-c', 'http.proxy=http://10.0.0.4:3128',
                            'fetch', '--depth', '1', remote.row['repo'], commit], timeout=600)
                    break
                except Exception as error:
                    message = str(error)
                    save(root / ('fetch-' + state + '-' + __import__('uuid').uuid4().hex + '.json'),
                        dict(attempt=attempt, commit=commit, error=message, pinned_revision_unchanged=True))
                    if attempt == 3 or not any(marker in message for marker in [
                            'GnuTLS recv error', 'fetch-pack: unexpected disconnect', 'fatal: early EOF']):
                        raise
            target = remote.remote + '/git-source-' + state + '.tar.gz'
            output = remote.shell(['python3', worker, checkout, commit, target], timeout=600)
            evidence = json.loads(output)
            if evidence['commit'] != commit:
                raise RuntimeError('Wrong pinned Git source commit')
            subprocess.run(['scp', '-q', remote.host + ':' + target, str(root / (state + '.tar.gz'))], check=True, timeout=180)
            if hashlib.sha256((root / (state + '.tar.gz')).read_bytes()).hexdigest() != evidence['archive_sha256']:
                raise RuntimeError('Git snapshot transport hash mismatch')
            record[state] = evidence
        save(manifest_path, record)
    environment = remote.job / 'environment.json'
    differences = {}
    for state in revisions:
        old = remote.job / (state + '-source.tar.gz')
        previous = {}
        if old.exists():
            with tarfile.open(old) as archive:
                for item in archive.getmembers():
                    if '/' not in item.name:
                        continue
                    name = item.name.split('/', 1)[1]
                    if item.isfile():
                        previous[name] = hashlib.sha256(archive.extractfile(item).read()).hexdigest()
                    elif item.issym():
                        previous[name] = hashlib.sha256(item.linkname.encode()).hexdigest()
        expected = {name: item['sha256'] for name, item in record[state]['files'].items() if 'sha256' in item}
        changed = sorted(name for name in expected.keys() | previous.keys() if expected.get(name) != previous.get(name))
        if old.exists() and changed:
            differences[state] = dict(missing=sorted(expected.keys() - previous.keys()),
                extra=sorted(previous.keys() - expected.keys()),
                changed=sorted(n for n in expected.keys() & previous.keys() if expected[n] != previous[n]))
    save(root / 'comparison.json', dict(full_git_snapshots_verified=True, differences=differences))
    if environment.exists() and differences:
        raise RuntimeError('Source transport audit: environment used filtered GitHub archive; full Git snapshot differs. '
                           'Frozen evidence must be reassessed before rebuilding: ' + str(root / 'comparison.json'))
    if not environment.exists():
        import shutil
        for state in revisions:
            old = remote.job / (state + '-source.tar.gz')
            if old.exists() and state in differences:
                history = root / ('previous-codeload-' + state + '.tar.gz')
                if not history.exists():
                    shutil.copyfile(old, history)
            shutil.copyfile(root / (state + '.tar.gz'), old)
    return record


def ensure_sources(remote):
    from .api_capacity import api_slot
    with api_slot(remote.job / 'git-source-snapshots' / 'leases', slots=1):
        return _ensure_sources(remote)


if __name__ == '__main__':
    import sys
    print(json.dumps(write_snapshot(*sys.argv[1:])))
