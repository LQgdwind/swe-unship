"""Exact full source for explicitly reviewed application references, never replay."""
import hashlib
from pathlib import Path,PurePosixPath
import tarfile

FORMATS={'sweflip.reviewed-reference-application.v1',
    'sweflip.reviewed-kafka-reference-application.v1'}


def archive_tree(archive):
    """Match the immutable image tree convention, preserving all names/links."""
    tree={};links={};seen=set()
    def name(raw):
        value=raw[2:] if raw.startswith('./') else raw
        value=value.rstrip('/')
        path=PurePosixPath(value)
        if not value or path.is_absolute() or '..' in path.parts or '\\' in value or str(path)!=value:
            raise ValueError('Unsafe application source member: '+raw)
        return value
    with tarfile.open(archive,'r:gz') as stream:
        for member in stream:
            if member.name in {'.','./'} and member.isdir():continue
            path=name(member.name)
            if path in seen:raise ValueError('Duplicate application source member: '+path)
            seen.add(path)
            if member.isdir():continue
            if member.isfile():
                tree[path]=hashlib.file_digest(stream.extractfile(member),'sha256').hexdigest()
            elif member.issym():tree[path]='symlink:'+member.linkname
            elif member.islnk():links[path]=name(member.linkname)
            else:raise ValueError('Unsupported application source member: '+path)
    while links:
        progressed=False
        for path,target in list(links.items()):
            if target not in tree:continue
            if tree[target].startswith('symlink:'):raise ValueError('Application source hardlink targets symlink')
            tree[path]=tree[target];del links[path];progressed=True
        if not progressed:raise ValueError('Missing or cyclic application source hardlink')
    return tree


def source_tree(root):
    root=Path(root)
    return {p.relative_to(root).as_posix():('symlink:'+p.readlink().as_posix() if p.is_symlink()
        else hashlib.sha256(p.read_bytes()).hexdigest())
        for p in root.rglob('*') if p.is_symlink() or p.is_file()}


def application_source(row,job,environment,mapping,export):
    from .construction_reference_mapping import _bound
    from .reference_correction_agent import read,save
    from .reference_completion_correction import digest
    if mapping.get('format') not in FORMATS:raise ValueError('Explicit application source format required')
    image=environment['reference_image_id']
    if image!=mapping.get('new_reference_image_id'):raise ValueError('Application source image differs')
    expected=read(_bound(mapping['complete_source_tree']))['after']
    # Recovery deliberately carries the old frozen archive at its historical name.
    # Export into a distinct image-bound cache and leave that old archive intact.
    archive=Path(job)/('application-full-source-'+image[7:]+'.tar.gz')
    if archive.is_symlink():raise ValueError('Application source archive uses a symlink')
    export(row,image,archive)
    if archive_tree(archive)!=expected:raise ValueError('Complete application source archive differs from approved after tree')
    save(Path(job)/'application-full-source-receipt.json',dict(image_id=image,
        archive=str(archive.resolve()),sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        expected_tree_sha256=digest(expected),full_tree_exact=True,
        historical_full_source_archive_unchanged=True,source='Actual immutable corrected full image'))
    return archive,expected
