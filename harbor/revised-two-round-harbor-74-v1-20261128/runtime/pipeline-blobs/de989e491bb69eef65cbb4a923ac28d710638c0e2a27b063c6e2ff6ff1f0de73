"""Expose Linux-only source names through their unchanged, immutable archive."""
import hashlib
from pathlib import PurePosixPath
import re
import tarfile


def windows_unrepresentable(name):
    reserved = {'CON', 'PRN', 'AUX', 'NUL'} | {
        prefix+str(number) for prefix in ('COM', 'LPT') for number in range(1, 10)}
    return any(re.search(r'[<>:"|?*\x00-\x1f]', part) or part.endswith((' ', '.'))
               or part.split('.')[0].upper() in reserved for part in PurePosixPath(name).parts)


def archive_only_members(archive, prefixes, *, strip_top=False):
    """Inventory explicit documentation projections; never disguise unsafe paths."""
    allowed = [PurePosixPath(prefix) for prefix in prefixes]
    if any(p.is_absolute() or '..' in p.parts or '\\' in str(p) or ':' in str(p)
           or not p.parts for p in allowed):
        raise ValueError('Unsafe archive-backed source prefix')
    result = []
    with tarfile.open(archive, 'r:gz') as tf:
        for member in tf:
            full = PurePosixPath(member.name)
            if full.is_absolute() or '..' in full.parts or '\\' in member.name:
                raise ValueError('Unsafe archive member: '+member.name)
            parts = full.parts[1:] if strip_top else full.parts
            if not parts:
                continue
            path = PurePosixPath(*parts)
            if not windows_unrepresentable(str(path)):
                continue
            if not any(path.is_relative_to(prefix) for prefix in allowed):
                raise ValueError('Unapproved archive-backed source member: '+member.name)
            if not (member.isfile() or member.isdir()):
                raise ValueError('Archive-backed source must be a regular file or directory: '+member.name)
            entry = dict(archive_member=member.name, relative_path=str(path),
                         type='file' if member.isfile() else 'directory', bytes=member.size)
            if member.isfile():
                with tf.extractfile(member) as source:
                    entry['sha256'] = hashlib.file_digest(source, 'sha256').hexdigest()
            result.append(entry)
    return result
