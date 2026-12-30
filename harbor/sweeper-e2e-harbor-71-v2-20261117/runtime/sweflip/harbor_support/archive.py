"""Opaque workspace transport: never unpack candidate links on the controller."""
import hashlib
import posixpath
from pathlib import PurePosixPath
import tarfile


def validate_archive(path):
    receipt = path.with_suffix(path.suffix + '.sha256')
    expected = receipt.read_text(encoding='ascii').split()
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if len(expected) != 2 or expected[0] != actual or expected[1] != path.name:
        raise RuntimeError('Incomplete or corrupt collected workspace')
    names, links, external = set(), set(), set()
    with tarfile.open(path) as tf:
        for member in tf.getmembers():
            raw = PurePosixPath(member.name)
            if raw.is_absolute() or '..' in raw.parts:
                raise RuntimeError('Workspace archive path escapes root')
            name = posixpath.normpath(member.name)
            if name in names:
                raise RuntimeError('Duplicate workspace archive entry')
            names.add(name)
            if not (member.isdir() or member.isfile() or member.issym() or member.islnk()):
                raise RuntimeError('Unsupported workspace special file')
            if member.issym() or member.islnk():
                links.add(name)
                target = posixpath.normpath(member.linkname if member.islnk() else
                                            posixpath.join(posixpath.dirname(name), member.linkname))
                if target.startswith('/') or target == '..' or target.startswith('../'):
                    # Only frozen image dependency trees can supply external targets.
                    if not member.issym() or not target.startswith(('/opt/', '/usr/', '/lib/', '/lib64/', '/bin/', '/sbin/')):
                        raise RuntimeError('Workspace link escapes permitted image dependency trees')
                    external.add(target)
        for name in names:
            if any(str(parent) in links for parent in PurePosixPath(name).parents if str(parent) != '.'):
                raise RuntimeError('Workspace archive writes through a link')
        for member in tf.getmembers():
            if member.islnk() and posixpath.normpath(member.linkname) not in names:
                raise RuntimeError('Workspace hardlink target missing')
    return sorted(external)
