"""Bind SWEeper construction archives to immutable reference snapshots.

These archives are private construction inputs. Solver evaluation never uses
them to replace a solver's source or first-round result.
"""
from copy import copy
import gzip
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import subprocess
import tarfile
import uuid


def extract_patch_inputs(archive, destination, material):
    """Materialize only the actual archive files consumed by apply_reference.

    Product execution keeps the complete selected image. This private patch
    workspace never executes source or supplies dependencies to product tests.
    """
    destination=Path(destination)
    edits={row['path'] for row in material.get('reference_edits',[])}
    deletes=set(material.get('reference_delete_files',[]))
    creates=set(material.get('reference_create_files',{}))
    needed=edits|deletes
    with tarfile.open(archive,'r:gz') as source:
        entries={};prefixes=set()
        for member in source.getmembers():
            path=PurePosixPath(member.name)
            if not path.parts or path.is_absolute() or '..' in path.parts or '\\' in member.name:
                raise ValueError('Unsafe construction archive member: '+member.name)
            prefixes.add(path.parts[0]);name='/'.join(path.parts[1:])
            if not name:
                if not member.isdir():raise ValueError('Construction archive root is not a directory')
                continue
            if name in entries:raise ValueError('Duplicate construction archive member: '+name)
            entries[name]=member
        if len(prefixes)!=1:raise ValueError('Construction archive must have one root')
        for name in needed|creates:
            path=PurePosixPath(name)
            if (not path.parts or path.is_absolute() or path.as_posix()!=name or '..' in path.parts
                    or '\\' in name or ':' in name):
                raise ValueError('Unsafe construction patch path: '+name)
            for count in range(1,len(path.parts)):
                parent=entries.get('/'.join(path.parts[:count]))
                if parent is not None and not parent.isdir():
                    raise ValueError('Non-directory construction patch ancestor: '+name)
            if name in creates and (name in entries or any(item.startswith(name+'/') for item in entries)):
                raise ValueError('Construction creation overwrites archived source: '+name)
        for name in sorted(needed):
            member=entries.get(name)
            if member is None or not member.isfile():
                raise ValueError('Construction patch needs an existing regular file: '+name)
            target=destination.joinpath(*PurePosixPath(name).parts)
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists() or target.is_symlink():raise ValueError('Construction patch destination already exists')
            target.write_bytes(source.extractfile(member).read())
            os.chmod(target,member.mode & 0o7777)
    return sorted(needed)


def archive_hash(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def initialize_bindings(remote, archives):
    """Keep the frozen full/base archives intact, including on resume."""
    remote._revision_source_bindings = {}
    for state in ('base', 'reference'):
        image = getattr(remote, state + '_image')
        path = remote.job / (state + '-source.tar.gz')
        expected = archives[state]['sha256']
        if archive_hash(path) != expected:
            raise ValueError('Frozen construction archive differs: ' + state)
        remote._revision_source_bindings[image] = dict(image_id=image,
            local_archive=str(path), remote_archive=remote.remote + '/' + path.name,
            archive_sha256=expected, original_state=state)


def image_binding(remote, image_id):
    bindings = getattr(remote, '_revision_source_bindings', None)
    if bindings is None or image_id not in bindings:
        raise ValueError('No paired SWEeper construction source for image: ' + image_id)
    binding = bindings[image_id]
    if binding['image_id'] != image_id or archive_hash(binding['local_archive']) != binding['archive_sha256']:
        raise ValueError('SWEeper construction source binding changed')
    return dict(binding)


def construction_binding(remote, state):
    """Unknown construction images fail closed once revision mode is active."""
    if not hasattr(remote, '_revision_source_bindings'):
        return None
    return image_binding(remote, remote.base_image if state == 'base' else remote.reference_image)


def derive_archive(source, destination, patch, expected_changes):
    """Apply exact byte edits without extracting links onto the controller.

    Retain every untouched member and its metadata. Changed file hashes must
    match the bytes read from and written to the actual Docker image.
    """
    source, destination = Path(source), Path(destination)
    with tarfile.open(source, 'r:gz') as archive:
        members = archive.getmembers()
        entries, prefixes = {}, set()
        for item in members:
            name = PurePosixPath(item.name)
            if name.is_absolute() or '..' in name.parts or '\\' in item.name:
                raise ValueError('Unsafe construction archive member: ' + item.name)
            if not name.parts:
                raise ValueError('Empty construction archive member')
            prefixes.add(name.parts[0])
            relative = '/'.join(name.parts[1:])
            if not relative:
                if not item.isdir():
                    raise ValueError('Construction archive must have one directory root')
                continue
            if relative in entries:
                raise ValueError('Duplicate construction archive member: ' + relative)
            entries[relative] = item
        if len(prefixes) != 1:
            raise ValueError('Construction archive must have one root')
        prefix = next(iter(prefixes))
        touched = {edit['path'] for edit in patch['reference_edits']} | set(patch['reference_create_files']) | set(patch['reference_delete_files'])
        for name in touched:
            parts = PurePosixPath(name).parts
            for count in range(1, len(parts) + 1):
                entry = entries.get('/'.join(parts[:count]))
                if entry and not (entry.isfile() if count == len(parts) else entry.isdir()):
                    raise ValueError('Nonregular production archive path: ' + name)
        bodies, changes = {}, {}
        digest = lambda body: hashlib.sha256(body).hexdigest() if body is not None else None
        def read(name):
            if name not in bodies:
                entry = entries.get(name)
                if entry is None or not entry.isfile():
                    raise ValueError('Missing production archive file: ' + name)
                bodies[name] = archive.extractfile(entry).read()
            return bodies[name]
        for edit in patch['reference_edits']:
            name = edit['path']
            before = read(name)
            text = before.decode('utf-8')
            normalized = False
            if text.count(edit['old']) != 1 and '\r\n' in text:
                canonical = text.replace('\r\n', '\n')
                if canonical.count(edit['old']) == 1:
                    text, normalized = canonical, True
            if text.count(edit['old']) != 1:
                raise ValueError('Nonunique production archive anchor: ' + name)
            changes.setdefault(name, dict(before=digest(before)))
            if normalized:
                changes[name]['input_newline_normalization'] = 'CRLF-to-LF exact anchor'
            bodies[name] = text.replace(edit['old'], edit['new'], 1).encode('utf-8')
            changes[name]['after'] = digest(bodies[name])
        for name, body in patch['reference_create_files'].items():
            if name in entries:
                raise ValueError('Production archive creation already exists: ' + name)
            # Implicit directories in a tar are real directories after extraction.
            if any(key.startswith(name + '/') for key in entries):
                raise ValueError('Production archive creation replaces a directory: ' + name)
            bodies[name] = body.encode('utf-8')
            changes[name] = dict(before=None, after=digest(bodies[name]))
        for name in patch['reference_delete_files']:
            changes[name] = dict(before=digest(read(name)), after=None)
            bodies[name] = None
        if changes != expected_changes:
            raise ValueError('Construction archive bytes disagree with actual image production changes')
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + '.tmp-' + uuid.uuid4().hex)
        try:
            # Fixed gzip metadata lets resumed builds verify the entire artifact.
            with temporary.open('wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', filename='', mtime=0) as compressed, tarfile.open(fileobj=compressed, mode='w', format=tarfile.PAX_FORMAT) as output:
                for original in members:
                    name = '/'.join(PurePosixPath(original.name).parts[1:])
                    if name in bodies:
                        if bodies[name] is None:
                            continue
                        member = copy(original)
                        member.pax_headers = dict(original.pax_headers)
                        # A source PAX size must not override the edited size.
                        member.pax_headers.pop('size', None)
                        member.size = len(bodies[name])
                        output.addfile(member, io.BytesIO(bodies[name]))
                    else:
                        output.addfile(copy(original), archive.extractfile(original) if original.isfile() else None)
                for name in sorted(patch['reference_create_files']):
                    member = tarfile.TarInfo(prefix + '/' + name)
                    member.mode = 0o644
                    member.size = len(bodies[name])
                    output.addfile(member, io.BytesIO(bodies[name]))
            expected = archive_hash(temporary)
            if destination.exists():
                if archive_hash(destination) != expected:
                    raise ValueError('Cached derived construction archive changed')
            else:
                temporary.replace(destination)
            return expected
        finally:
            temporary.unlink(missing_ok=True)


def bind_snapshot_archive(remote, source_image, patch, receipt, folder, *, timeout=7200):
    """Verify, transport and register the source paired with a built image."""
    if receipt.get('source_image_id') != source_image:
        raise ValueError('Snapshot source image differs from construction archive parent')
    source = image_binding(remote, source_image)
    path = Path(folder) / 'construction-source.tar.gz'
    sha = derive_archive(source['local_archive'], path, patch, receipt['production_changes'])
    target = remote.remote + '/round-revision/sources/' + receipt['identity'] + '.tar.gz'
    evidence = dict(image_id=receipt['image_id'], source_image_id=source_image,
        source_archive_sha256=source['archive_sha256'], archive_sha256=sha,
        snapshot_identity=receipt['identity'], production_changes=receipt['production_changes'],
        local_archive=str(path), remote_archive=target)
    if 'construction_source' in receipt and receipt['construction_source'] != evidence:
        raise ValueError('Cached snapshot construction source binding changed')
    remote.shell(['mkdir', '-p', str(PurePosixPath(target).parent)])
    subprocess.run(['scp', '-q', str(path), remote.host + ':' + target], check=True, timeout=timeout)
    if remote.shell(['sha256sum', target], timeout=timeout).split()[0] != sha:
        raise ValueError('Derived construction archive upload differs')
    remote._revision_source_bindings[receipt['image_id']] = evidence
    receipt['construction_source'] = evidence
    return evidence
