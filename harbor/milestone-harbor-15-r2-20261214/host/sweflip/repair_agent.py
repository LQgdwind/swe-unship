"""Run repair and independent review agents with complete on-disk workspaces."""
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import posixpath
from pathlib import Path, PurePosixPath
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

from .bulk_review import save
from .repair_evidence import CANDIDATE_REPAIR_SCOPE, bind_candidate_policy, digest
from .round_revision_remote import production_patch
from .windows_background import install
from .round_revision_policy import INSTRUCTION as DEFERRAL_INSTRUCTION, POLICY_ID, campaign_plan_issues, accepted_scope_spec

ROOT=Path(__file__).resolve().parents[1]
install()


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def filesystem_path(path):
    """Keep Linux-length repository paths usable through Windows file APIs."""
    path=Path(path)
    if os.name=='nt' and not str(path).startswith('\\\\?\\'):
        absolute=str(path.absolute())
        return Path('\\\\?\\UNC\\'+absolute[2:] if absolute.startswith('\\\\') else '\\\\?\\'+absolute)
    return path


def source_entries(root,ignored=frozenset()):
    """Enumerate regular files and links without traversing link targets."""
    pending=[filesystem_path(root)]
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                if entry.name in ignored:continue
                if entry.is_symlink():yield Path(entry.path),True
                elif entry.is_dir(follow_symlinks=False):pending.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):yield Path(entry.path),False


def file_identity(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def clone_immutable(source,target):
    # Immutable snapshots share unchanged file contents. Editable agent products
    # still get ordinary independent copies; patch writes below replace inodes.
    def link_or_copy(src,dst):
        try:os.link(src,dst)
        except OSError:shutil.copy2(src,dst)
        return dst
    return shutil.copytree(filesystem_path(source),filesystem_path(target),
                           symlinks=True,copy_function=link_or_copy)


def replace_file_bytes(path,body):
    """Changing a snapshot file must never change another hardlinked snapshot."""
    descriptor,name=tempfile.mkstemp(prefix='.sweflip-edit-',dir=path.parent)
    pending=Path(name)
    try:
        with os.fdopen(descriptor,'wb') as output:output.write(body)
        shutil.copystat(path,pending)
        os.replace(pending,path)
    finally:
        if pending.exists():pending.unlink()


def tree_identity(root):
    # Full dependency trees contain tens of thousands of small files. Reading
    # them sequentially on Windows makes even a read-only audit take minutes.
    # Every file is still read on every check; no mtime/content cache is used.
    root=filesystem_path(root)
    def identify(entry):
        path,symlink=entry
        value='symlink:'+path.readlink().as_posix() if symlink else file_identity(path)
        return path.relative_to(root).as_posix(),value
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(identify,source_entries(root)))


def symlink_identity(root):
    root=filesystem_path(root)
    return {p.relative_to(root).as_posix():p.readlink().as_posix()
            for p,symlink in source_entries(root) if symlink}


def relative_file(root,name):
    p=PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or ':' in name or '\\' in name or not p.parts:
        raise ValueError('Unsafe workspace-relative file: '+name)
    return filesystem_path(root).joinpath(*p.parts)


def extract_complete(archive,destination,strip_top=False,*,preserve_external_symlinks=False,
                     archive_backed_prefixes=()):
    destination=filesystem_path(destination);destination.mkdir(parents=True,exist_ok=True)
    hardlinks=[]
    archived_only=[]
    if archive_backed_prefixes:
        from sweflip.archive_projection import archive_only_members
        archived_only=archive_only_members(archive,archive_backed_prefixes,strip_top=strip_top)
    excluded={entry['archive_member'] for entry in archived_only}
    with tarfile.open(archive,'r:gz') as tf:
        for member in tf:
            if member.name in excluded:continue
            parts=PurePosixPath(member.name).parts
            if strip_top:parts=parts[1:]
            if not parts:continue
            path=relative_file(destination,'/'.join(parts))
            if any(parent.is_symlink() for parent in path.parents if parent.is_relative_to(destination)):
                raise ValueError('Archive entry traverses symlink: '+member.name)
            if member.isdir():path.mkdir(parents=True,exist_ok=True)
            elif member.isfile():
                if path.is_symlink():raise ValueError('Archive file replaces symlink: '+member.name)
                path.parent.mkdir(parents=True,exist_ok=True)
                with tf.extractfile(member) as src,path.open('wb') as out:shutil.copyfileobj(src,out)
            elif member.issym():
                link=PurePosixPath(member.linkname)
                target=posixpath.normpath(str(PurePosixPath(*parts).parent/link))
                # Pinned source repositories can deliberately contain external
                # fixture links (including Linux /dev/null and Windows targets).
                # Explicit trusted-source extraction preserves those links as
                # opaque entries. Parent traversal checks above still prevent
                # any archive write through them; identity checks never follow.
                external=(link.is_absolute() or (len(member.linkname)>2 and
                    member.linkname[0].isalpha() and member.linkname[1:3]==':/'))
                opaque=preserve_external_symlinks and external
                if not opaque:relative_file(destination,target)
                if (link.is_absolute() and not opaque) or (':' in member.linkname and not opaque) or '\\' in member.linkname:
                    raise ValueError('Unsafe archive symlink: '+member.name)
                path.parent.mkdir(parents=True,exist_ok=True)
                if path.is_symlink():
                    if path.readlink().as_posix()!=member.linkname:
                        raise ValueError('Archive symlink differs: '+member.name)
                elif path.exists():raise ValueError('Archive symlink replaces file: '+member.name)
                else:os.symlink(member.linkname,path,target_is_directory=(path.parent/member.linkname).is_dir())
            elif member.islnk():
                linkparts=PurePosixPath(member.linkname).parts
                if strip_top:linkparts=linkparts[1:]
                target=relative_file(destination,'/'.join(linkparts))
                hardlinks.append((path,target,member.name))
            else:raise ValueError('Non-regular source entry requires native workspace support: '+member.name)
    while hardlinks:
        waiting=[]
        for path,target,name in hardlinks:
            if target.is_symlink() or any(p.is_symlink() for p in target.parents if p.is_relative_to(destination)):
                raise ValueError('Archive hardlink traverses symlink: '+name)
            if not target.is_file():waiting.append((path,target,name));continue
            if path.is_symlink() or any(p.is_symlink() for p in path.parents if p.is_relative_to(destination)):
                raise ValueError('Archive hardlink destination traverses symlink: '+name)
            path.parent.mkdir(parents=True,exist_ok=True)
            if path.exists():
                if not path.is_file() or path.read_bytes()!=target.read_bytes():
                    raise ValueError('Archive hardlink replaces different file: '+name)
                if not os.path.samefile(path,target):
                    path.unlink();os.link(target,path)
            else:os.link(target,path)
        if len(waiting)==len(hardlinks):raise ValueError('Archive hardlink target missing or cyclic')
        hardlinks=waiting
    return archived_only


def export_image_source(row,image,archive):
    if archive.exists():return
    args=['docker','run','--rm','--network','none','--read-only','--log-driver=none',
          '--entrypoint','/bin/sh',image,'-c','tar -czf - -C /app .']
    ssh=['ssh','-n','-T','-o','BatchMode=yes','-o','ConnectTimeout=15',row['host'],shlex.join(args)]
    pending=archive.with_suffix('.gz.partial')
    with pending.open('wb') as out:
        result=subprocess.run(ssh,stdout=out,stderr=subprocess.PIPE,timeout=7200)
    if result.returncode:raise RuntimeError(result.stderr.decode(errors='replace'))
    with tarfile.open(pending,'r:gz') as tf:
        for _ in tf:pass
    pending.replace(archive)


def apply_product_patch(root,patch):
    patch=production_patch(patch)
    for edit in patch['reference_edits']:
        path=relative_file(root,edit['path']);body=path.read_text(encoding='utf-8')
        if body.count(edit['old'])!=1:raise ValueError('Production anchor differs: '+edit['path'])
        replace_file_bytes(path,body.replace(edit['old'],edit['new'],1).encode('utf-8'))
    for name,body in patch['reference_create_files'].items():
        path=relative_file(root,name)
        if path.exists():raise ValueError('Production creation already exists: '+name)
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(body.encode('utf-8'))
    for name in patch['reference_delete_files']:relative_file(root,name).unlink()


def prepare_workspace(row,job,docs,feedback):
    from .construction_reference_mapping import construction_environment
    environment=construction_environment(row) if (row.get('construction_reference_mapping') or row.get('construction_base_mapping')) else None
    reference_mapping=(environment or {}).get('construction_reference_mapping')
    base_mapping=(environment or {}).get('construction_base_mapping')
    job=Path(job);workspace=job/'agent-workspace'
    location=job/'agent-workspace-location.json'
    if location.exists():workspace=Path(read(location)['workspace'])
    ready=workspace/'workspace-ready.json'
    if ready.exists():
        if read(ready).get('construction_reference_mapping')!=reference_mapping:
            raise ValueError('Repair workspace belongs to a different construction reference mapping')
        if read(ready).get('construction_base_mapping')!=base_mapping:
            raise ValueError('Repair workspace belongs to a different construction base mapping')
        if reference_mapping:
            from .application_source_archive import FORMATS,application_source,source_tree
            mapping=read(Path(reference_mapping['mapping_file']['path']))
            if mapping.get('format') in FORMATS:
                _,expected=application_source(row,job,environment,mapping,export_image_source)
                if source_tree(workspace/'snapshots/full-completion')!=expected:
                    raise ValueError('Ready application full source differs from approved after tree')
        if not (job/'agent-repair-mode.json').exists():
            save(job/'agent-repair-mode.json',dict(workspace=str(workspace),backend='persistent-shell-agent',
                model='gpt-6.1-sol',full_source_files_available=True))
        return workspace
    if os.name=='nt' and not location.exists():
        # Linux repositories routinely contain file names that fit within the
        # component limit but exceed MAX_PATH under a long campaign directory.
        # Keep every file and its relative name; shorten only the local root.
        root_config=ROOT/'work/agent-work-root.json'
        preferred=os.environ.get('SWEFLIP_AGENT_WORK_ROOT')
        if not preferred and root_config.exists():preferred=read(root_config)['root']
        work_root=Path(preferred) if preferred else ROOT/'work/agents'
        if not work_root.is_absolute():raise ValueError('Agent workspace root must be absolute')
        workspace=work_root/digest(str(job.resolve()))[:12]
        save(location,dict(workspace=str(workspace),reason='Configured Windows source root; full repository preserved'))
        ready=workspace/'workspace-ready.json'
    workspace.mkdir(parents=True,exist_ok=True)
    original=Path(row['source_job']);environment=environment or read(original/'environment.json')
    snapshots=workspace/'snapshots';snapshots.mkdir(exist_ok=True)
    if row['kind']=='sweeper':
        archives={'original':original/'base-source.tar.gz','full-completion':original/'reference-source.tar.gz'}
    else:
        archives={}
        for name,key in [('original','original_image_id'),('full-completion','reference_image_id')]:
            archive=job/(name+'-complete-source.tar.gz')
            if name=='full-completion' and reference_mapping:
                mapping=read(Path(reference_mapping['mapping_file']['path']))
                from .application_source_archive import FORMATS,application_source
                if mapping.get('format') in FORMATS:
                    archive,_=application_source(row,job,environment,mapping,export_image_source)
                else:
                    source_archive=Path(mapping['complete_source_archive']['path'])
                    if archive.exists() and file_identity(archive)!=mapping['complete_source_archive']['sha256']:
                        raise ValueError('Existing complete source archive differs from reviewed replay proof')
                    if not archive.exists():shutil.copy2(source_archive,archive)
            else:export_image_source(row,environment[key],archive)
            archives[name]=archive
    archive_evidence={}
    # Only explicitly admitted documentation may remain archive-backed on
    # Windows. Product source and all native image contents remain unchanged.
    prefixes=row.get('archive_backed_source_prefixes',[]) if os.name=='nt' else []
    for name,archive in archives.items():
        target=snapshots/name
        # Without a ready manifest, a prior interrupted extraction is not proof
        # of completeness. Replay the frozen archive, including missing files.
        archived_only=extract_complete(archive,target,strip_top=row['kind']=='sweeper',
            preserve_external_symlinks=True,archive_backed_prefixes=prefixes)
        if archived_only:
            evidence=workspace/'source-archives'/(name+'.tar.gz')
            evidence.parent.mkdir(exist_ok=True)
            shutil.copy2(archive,evidence)
            archive_evidence[name]=dict(archive=str(evidence),
                sha256=file_identity(evidence),archive_only_members=archived_only)
        if name=='full-completion' and reference_mapping:
            from .application_source_archive import FORMATS,source_tree
            mapping=read(Path(reference_mapping['mapping_file']['path']))
            if mapping.get('format') in FORMATS:
                from .construction_reference_mapping import _bound
                if source_tree(target)!=read(_bound(mapping['complete_source_tree']))['after']:
                    raise ValueError('Extracted application full source differs from approved after tree')
    reduced=snapshots/'round1-completion'
    if not reduced.exists():
        clone_immutable(snapshots/'full-completion',reduced)
        apply_product_patch(reduced,docs['plan'].get('completion_reduction',{}))
    product=workspace/'round2-product'
    if not product.exists():
        shutil.copytree(filesystem_path(reduced),filesystem_path(product),symlinks=True);apply_product_patch(product,docs['material'])
    baseline=deepcopy(docs)
    save(workspace/'initial-documents.json',baseline)
    save(workspace/'audit-feedback.json',feedback)
    save(workspace/'candidate.json',docs)
    tests=workspace/'generated-tests';tests.mkdir(exist_ok=True)
    for name,body in docs['material'].get('test_files',{}).items():
        path=relative_file(tests,name);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(body.encode('utf-8'))
    task=workspace/'benchmark'
    if row.get('upstream') and Path(row['upstream']).is_dir() and not task.exists():
        shutil.copytree(row['upstream'],task)
    elif not task.exists():
        task.mkdir()
        if row.get('original_task_path'):
            shutil.copy2(row['original_task_path'],task/'instruction.md')
    accepted=job/'accepted-baseline'
    if accepted.exists() and not (task/'accepted-flip').exists():
        shutil.copytree(accepted,task/'accepted-flip')
    if (job/'deferral-hints.json').exists():
        shutil.copy2(job/'deferral-hints.json',workspace/'deferral-hints.json')
    contextpath=job/'prior-artifacts/generation-source.json'
    if contextpath.exists():
        context=read(contextpath)
        (workspace/'original-task.txt').write_text(context.get('archived_original_task',context['original_task']),encoding='utf-8')
    save(workspace/'workspace-config.json',dict(row=row,job=str(job),campaign=job.parent.name,
        repository_root=str(ROOT),python=sys.executable,initial_documents_sha256=digest(baseline),
        active_round1_snapshot='round1-completion',snapshot_reduction=docs['plan'].get('completion_reduction',{})))
    if contextpath.exists():save(workspace/'native-runner-context.json',read(contextpath))
    save(workspace/'canonical-test-inventory.json',read(original/'baseline.json')['runs']['round1']['statuses']
         if (original/'baseline.json').exists() else {})
    (workspace/'AGENTS.md').write_text('''# Repair workspace
Read audit-feedback.json and original-task.txt before changing candidate files.
Original/full/reduced source is immutable evidence under snapshots/.
If archive-source-manifest.json exists, read its archive-backed documentation notice below;
that manifest explicitly identifies source bytes present in archives rather than local files.
Complete canonical benchmark files are under benchmark/. The controller repository is recorded in workspace-config.json.
Edit candidate.json (plan/spec/material/public), generated-tests/, and round2-product/ directly.
Use scratch/ for temporary checks; do not put caches or temporary tests into round2-product/.
Never edit snapshots/, benchmark/, initial-documents.json, controller code, credentials, or other tasks.
Run the native helper documented in the task prompt. Archive missing requirements precisely, never invent a pass.
Server writes must use /mnt/jfs/home/niufang/sweflip/active-20261127; never /data/home, old CFS paths, or migration archives.
''',encoding='utf-8')
    if archive_evidence:
        save(workspace/'archive-source-manifest.json',archive_evidence)
        with (workspace/'AGENTS.md').open('a',encoding='utf-8') as out:
            out.write('''
## Archive-backed documentation
The snapshot directories are NOT a fully materialized source tree on Windows.
archive-source-manifest.json lists documentation entries whose original Linux
names cannot be represented by Windows. Every original byte and original name
is preserved in source-archives/*.tar.gz, with immutable archive SHA256 binding.
Read these entries using Python tarfile.open(...).extractfile(archive_member).
They remain present and unchanged in the native images. Their absence from the
local projection must never be interpreted as a production deletion or rename.
Do not edit these archives or their manifest. Product patches targeting these
unmaterialized names are unsupported; report a blocker instead of dropping them.
''')
    identity={name:tree_identity(snapshots/name) for name in ['original','full-completion','round1-completion']}
    identity['benchmark']=tree_identity(task)
    save(ready,dict(protocol='archive-backed-files-shell-agent-v1' if archive_evidence else 'complete-files-shell-agent-v1',immutable_files=identity,
        construction_reference_mapping=reference_mapping,
        construction_base_mapping=base_mapping,
        archive_sha256={k:hashlib.sha256(v.read_bytes()).hexdigest() for k,v in archives.items()},
        full_source_files_available=True,all_source_files_materialized=not bool(archive_evidence),
        archive_evidence=archive_evidence,
        archive_manifest_sha256=file_identity(workspace/'archive-source-manifest.json') if archive_evidence else None,
        model='gpt-6.1-sol',prepared_unix=time.time()))
    save(job/'agent-repair-mode.json',dict(workspace=str(workspace),backend='persistent-shell-agent',
        model='gpt-6.1-sol',full_source_files_available=True))
    return workspace


def verify_immutable(workspace):
    ready=read(workspace/'workspace-ready.json')
    if ready.get('archive_evidence'):
        if file_identity(workspace/'archive-source-manifest.json')!=ready['archive_manifest_sha256']:
            raise ValueError('Agent changed archive-backed source manifest')
        for name,entry in ready['archive_evidence'].items():
            if file_identity(Path(entry['archive']))!=entry['sha256']:
                raise ValueError('Agent changed immutable source archive: '+name)
    expected=ready['immutable_files']
    for name,wanted in expected.items():
        root=workspace/'benchmark' if name=='benchmark' else workspace/'snapshots'/name
        if tree_identity(root)!=wanted:raise ValueError('Agent changed immutable evidence: '+name)


def product_files(root):
    root=filesystem_path(root)
    ignored={'.git','__pycache__','.pytest_cache','.mypy_cache','.ruff_cache'}
    return {p.relative_to(root).as_posix():p for p,symlink in source_entries(root,ignored) if not symlink}


def phase_baseline(workspace):
    config=read(workspace/'workspace-config.json')
    return relative_file(workspace/'snapshots',config.get('active_round1_snapshot','round1-completion'))


def sync_phase_snapshot(workspace,plan):
    """A changed phase split creates a new snapshot; old witnesses stay intact."""
    config=read(workspace/'workspace-config.json')
    recipe=production_patch(plan.get('completion_reduction',{}))
    previous=production_patch(config.get('snapshot_reduction',{}))
    if recipe==previous:return
    verify_immutable(workspace)
    name='round1-'+digest(recipe)[:20];target=workspace/'snapshots'/name
    if not target.exists():
        clone_immutable(workspace/'snapshots/full-completion',target)
        apply_product_patch(target,recipe)
    ready=read(workspace/'workspace-ready.json')
    identity=tree_identity(target)
    if name in ready['immutable_files'] and ready['immutable_files'][name]!=identity:
        raise ValueError('Previously created phase snapshot changed')
    ready['immutable_files'][name]=identity;save(workspace/'workspace-ready.json',ready)
    config.update(active_round1_snapshot=name,snapshot_reduction=recipe)
    save(workspace/'workspace-config.json',config)


def mutable_identity(workspace):
    def contents(root):
        def identify(item):
            name,path=item
            return name,file_identity(path)
        # Re-read every regular product/test file, including dependencies. Bounded
        # parallel reads preserve the identity while avoiding serial small-file IO.
        with ThreadPoolExecutor(max_workers=8) as pool:
            return dict(pool.map(identify,product_files(root).items()))
    return dict(candidate=digest(read(workspace/'candidate.json')),
        product_symlinks=symlink_identity(workspace/'round2-product'),
        tests=contents(workspace/'generated-tests'),
        product=contents(workspace/'round2-product'))


def collect_documents(workspace):
    workspace=Path(workspace);verify_immutable(workspace)
    docs=read(workspace/'candidate.json')
    sync_phase_snapshot(workspace,docs['plan'])
    if symlink_identity(phase_baseline(workspace))!=symlink_identity(workspace/'round2-product'):
        raise ValueError('Production symlinks changed; native patch format cannot authorize link edits')
    docs['material']['test_files']={p.relative_to(workspace/'generated-tests').as_posix():p.read_text(encoding='utf-8')
        for p in (workspace/'generated-tests').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    old=product_files(phase_baseline(workspace));new=product_files(workspace/'round2-product')
    edits=[];creates={};deletes=[]
    def compare(name):
        if name not in old:return 'create',name,new[name].read_bytes().decode('utf-8')
        if name not in new:return 'delete',name,None
        if file_identity(old[name])!=file_identity(new[name]):
            return 'edit',name,dict(path=name,old=old[name].read_bytes().decode('utf-8'),
                                   new=new[name].read_bytes().decode('utf-8'))
        return None
    with ThreadPoolExecutor(max_workers=8) as pool:
        for change in pool.map(compare,sorted(old.keys() | new.keys())):
            if change is None:continue
            kind,name,value=change
            if kind=='create':creates[name]=value
            elif kind=='delete':deletes.append(name)
            else:edits.append(value)
    patch=production_patch(dict(reference_edits=edits,reference_create_files=creates,reference_delete_files=deletes))
    docs['material'].update(patch)
    # Keep assertion hashes and duplicated plan inventory controller-derived.
    docs['plan']['generated_tests']=[dict(id=t['id'],group=g,requirement_ids=t['requirement_ids'])
        for g,b in docs['material']['groups'].items() for t in b['tests']]
    docs['spec']['round_revision']=deepcopy(docs['plan'])
    bind_candidate_policy(read(workspace/'initial-documents.json'),docs)
    return docs


def codex_executable():
    configured=os.environ.get('SWEFLIP_CODEX_EXE')
    if configured:return configured
    if os.name=='nt':
        npm=Path(os.environ['APPDATA'])/'npm/node_modules/@openai/codex/node_modules/@openai'
        found=list(npm.glob('codex-win32-*/vendor/*/bin/codex.exe'))
        if found:return str(found[0])
    executable=shutil.which('codex')
    if not executable:raise RuntimeError('Codex CLI is required for agent repair; no text-only API fallback')
    return executable


def run_agent(workspace,label,prompt,schema=None):
    from .shell_repair_agent import run_shell_agent
    return run_shell_agent(workspace,label,prompt,schema)


def gate_output_schema(name,context=None):
    """Require the actual decisions consumed by each downstream controller gate."""
    def obj(**fields):
        return dict(type='object',properties=fields,required=list(fields))
    string={'type':'string'};boolean={'type':'boolean'}
    def array(item=string):return {'type':'array','items':item}
    if name.startswith('round1_solvability_focused_review'):
        return obj(**{key:boolean for key in ['passed','round1_self_contained',
            'round1_solvable','round2_conflict_free','deletion_scope_valid','deferral_valid']},issues=array())
    if name.startswith('round1_review_issue_classification'):
        # Findings must survive classification byte for byte, including Unicode.
        # A malformed saved report receives ordinary agent schema correction;
        # the controller still checks the complete partition with Counter.
        issues = (context or {}).get('review', {}).get('issues', [])
        exact_issue = {**string, 'enum': issues} if issues else string
        return obj(blocking_issues=array(exact_issue), stage_observations=array(exact_issue))
    if name.startswith('06_quality'):
        return obj(passed=boolean,baseline_contract_conflict=boolean,issues=array(),repair_instructions=string)
    if name.startswith('05b_upstream_classification'):
        regressions=(context or {}).get('original_regressions')
        retirement_id=regression_id=string
        eligible=None
        if isinstance(regressions,dict):
            before=(context or {}).get('before',{})
            has_before=isinstance(before,dict) and 'statuses' in before
            statuses=before.get('statuses') if has_before else None
            eligible=[test_id for test_id,status in regressions.items() if status=='FAILED'
                and (not has_before or isinstance(statuses,dict) and statuses.get(test_id)=='PASSED')]
            # IDs are literal native-result keys. In particular, an extra JSON
            # backslash is a different ID, never an alias for a measured test.
            if eligible:retirement_id={**string,'enum':eligible}
            if regressions:regression_id={**string,'enum':list(regressions)}
        removed_ids=(context or {}).get('allowed_removed_requirement_ids')
        removed=array({**string,'enum':removed_ids}) if removed_ids else array()
        if removed_ids==[]:removed['maxItems']=0
        reclassifications=array(obj(test_id=retirement_id,removed_requirement_ids=removed,
            reason=string,assertion_evidence=string))
        unjustified=array(obj(test_id=regression_id,reason=string))
        if eligible==[]:reclassifications['maxItems']=0
        if regressions=={}:unjustified['maxItems']=0
        return obj(reclassifications=reclassifications,unjustified_regressions=unjustified)
    if name.startswith('08_critical'):
        from .spec_revision_contract import nullable_spec_schema
        return obj(coverage_complete=boolean,conflicts=array(),
            uncovered_requirements=array(obj(id=string,detail=string)),undeclared_tests=array(),
            core_requirement_missing=boolean,spec_revision=nullable_spec_schema((context or {}).get('spec')),
            coverage_map=array(obj(requirement_id=string,test_ids=array(),evidence=string)),
            retired_upstream_tests=array(obj(test_id=string,reason=string)),verdict=string)
    if name.startswith('08b_spec_revision'):
        from .spec_revision_contract import nullable_spec_schema,complete_spec_schema
        current=(context or {}).get('spec')
        schema=obj(revisable=boolean,spec_revision=nullable_spec_schema(current))
        schema['anyOf']=[obj(revisable={'enum':[True]},spec_revision=complete_spec_schema(current)),
                         obj(revisable={'enum':[False]},spec_revision={'type':'null'})]
        return schema
    if name.startswith('08c_material_notes_alignment'):
        return obj(material_notes_edits=array({'type':'object'}),unresolved=array())
    if name.startswith('09_post_critical_material_'):
        return obj(coverage_complete=boolean,core_scope_preserved=boolean,conflicts=array(),issues=array())
    if name.startswith('revision_final_review'):
        return obj(**{key:boolean for key in ['passed','round1_self_contained','round1_solvable',
            'round2_conflict_free','deletion_scope_valid','coverage_complete']},issues=array(),
            inherited_reference_limitations=array(),coverage_map=array(obj(requirement_id=string,evidence=string)))
    if name.startswith('revision_source_selection'):
        return obj(paths={**array(),'maxItems':16},reason=string)
    if name.startswith('rework_actual_source_alignment'):
        return obj(passed=boolean,issues=array())
    if name.startswith(('round_assertion_approval_','round_assertion_exact_ids_')):
        evidence=(context or {}).get('evidence',context or {})
        edits=evidence.get('repairs',[])
        literal_ids=sorted({rid for edit in edits for rid in edit.get('retained_requirements',[])})
        identifiers={**string,'enum':literal_ids} if edits else string
        edit_id={**string,'enum':[edit['id'] for edit in edits]} if edits else string
        return obj(passed=boolean,blockers=array(),repairs=array(obj(id=edit_id,approved=boolean,
            reason=string,retained_assertions_checked=array(),retained_requirements_checked=array(identifiers),
            dependency_closure_checked=boolean)),limits=array())
    if name.startswith('public_author_'):
        pattern=(r'(?ms)\A(?!.*```)(?!.*^#(?:\s|$))(?!.*^#{3,}(?:\s|$))'
            r'## Task Description\n(?:(?!^## ).)*'
            r'^## Requirement Changes\n(?:(?!^## ).)*'
            r'^## (?:Features to Preserve|New Requirements)\n(?:(?!^## ).)*'
            r'^## API Contract\n(?:(?!^## ).)*\Z')
        return obj(tasks=array(obj(id=string,markdown={**string,'pattern':pattern})))
    if name.startswith('public_review_'):
        return obj(reviews=array(obj(id=string,passed=boolean,all_tested_requirements_described=boolean,
            scope_unchanged=boolean,missing_requirements=array(),changed_requirements=array(),
            leaked_test_information=array(),unsupported_requirements=array(),
            coverage=array(obj(requirement=string,public_quote=string)))))
    return {'type':'object'}


def agent_context_call(job,name,instruction,context):
    """Route downstream semantic gates through independent filesystem agents."""
    job=Path(job);workspace=Path(read(job/'agent-repair-mode.json')['workspace'])
    identity=digest(dict(instruction=instruction,context=context))
    label='gate-'+identity[:20];folder=workspace/'agent-review-inputs';folder.mkdir(exist_ok=True)
    evidence=folder/(identity[:20]+'.json')
    save(evidence,dict(logical_call=name,instruction=instruction,context=context))
    protected=mutable_identity(workspace)
    from .shell_repair_agent import schema_errors
    schema_context=context
    if name.startswith(('08_critical','08b_spec_revision')) and (job/'spec.json').exists():
        # Large prompt compaction can replace repeated plan/spec values with
        # exact references. Structural output validation uses the complete
        # current disk artifact, never a reference object's keys as a template.
        schema_context={**context,'spec':read(job/'spec.json')}
    schema=gate_output_schema(name,schema_context)
    format_note=''
    replay_prompt=None
    base_label=label
    # Retain malformed completed verdicts verbatim. The agent, not an alias map,
    # must explicitly supply every semantic decision required by this gate.
    previous=workspace/'agent-rollouts'/label/'final.json'
    reports=list((workspace/'agent-rollouts').glob(base_label+'-schema-*/final.json'))
    if previous.exists():reports.append(previous)
    valid_reports=[p for p in reports if not schema_errors(read(p),schema)]
    if reports:previous=max(valid_reports or reports,key=lambda p:p.stat().st_mtime)
    else:
        pending=list((workspace/'agent-rollouts').glob(base_label+'*/state.json'))
        pending=[p for p in pending if not read(p).get('completed')]
        if pending:previous=max(pending,key=lambda p:p.stat().st_mtime).parent/'final.json'
    partial=previous.parent/'state.json'
    if previous.exists() and schema_errors(read(previous),schema):
        format_note=f'''The earlier completed review at {previous} has missing or incorrectly
named output fields. Read its full verdict and the exact gate evidence. Reconcile
its conclusions into the required output schema, retaining all substantive issues.
Do not treat approved/accept as a waiver of any individual judgement. Inspect actual
files if a required judgement was not established. This is report correction on the
same gate input, not a request to reauthor the task or repeat completed native runs.
The original report remains unchanged and is not itself controller approval.'''
    required_schema=schema
    if schema.get('required') and not previous.exists() and partial.exists():
        # Preserve paid tool history when a worker is restarted at a checkpoint.
        # Its original system/schema remains binding for that rollout; any
        # missing controller decisions receive a separate explicit correction.
        schema=json.loads((previous.parent/'system.txt').read_text(encoding='utf8').split(
            'Return exactly one final JSON object matching this schema when finished: ',1)[1])
        label=previous.parent.name
        replay_prompt=(previous.parent/'prompt.txt').read_text(encoding='utf8')
    elif schema.get('required') and not previous.exists():
        label+='-schema-v1'
    elif schema.get('required') and format_note:
        label+='-schema-v1'
    elif schema.get('required'):
        # An already valid exact-input verdict needs no paid re-review. Its old
        # schema is part of the persisted agent identity, so do not resume that
        # rollout with a different system prompt/schema.
        schema=json.loads((previous.parent/'system.txt').read_text(encoding='utf8').split(
            'Return exactly one final JSON object matching this schema when finished: ',1)[1])
        label=previous.parent.name
        replay_prompt=(previous.parent/'prompt.txt').read_text(encoding='utf8')
    # A tightened report schema must not collide with a completed older schema
    # correction. Keep both immutable rollouts and name the new schema explicitly.
    prompt=f'''You are an independent controller-gate AGENT for {name}.
Read AGENTS.md and {evidence}. Execute the instruction recorded in that file against
the actual complete source, canonical benchmark files, generated tests and supplied execution
evidence. Use shell searches and read needed full files; do not rely only on context excerpts.
The recorded context is the current controller gate input; candidate.json may predate later
controller prose or metadata edits. Do not mistake an earlier working draft for that current input.
You may inspect the pipeline implementation and data/policy.json in the repository recorded
in workspace-config.json. Do not edit candidate/test/product files or controller code. Do not
call another model or invoke the native helper recursively from a controller gate. Supplied
native results must be assessed at their actual gate order: later release checks remain later.
Return exactly the JSON object required by the recorded instruction, with no prose fence.
{CANDIDATE_REPAIR_SCOPE}
{DEFERRAL_INSTRUCTION}'''+('\n'+format_note if format_note else '')
    if replay_prompt is not None:prompt=replay_prompt
    selected=workspace/'agent-rollouts'/label
    if (selected/'state.json').exists() and label.endswith('-schema-v1'):
        old_system=(selected/'system.txt').read_text(encoding='utf8')
        old_schema=json.loads(old_system.split(
            'Return exactly one final JSON object matching this schema when finished: ',1)[1])
        old_prompt=(selected/'prompt.txt').read_text(encoding='utf8')
        if old_schema!=schema or old_prompt!=prompt:label+='-'+digest(dict(schema=schema,prompt=prompt))[:10]
    result=run_agent(workspace,label,prompt,schema)
    verify_immutable(workspace)
    if mutable_identity(workspace)!=protected:raise ValueError('Controller-gate agent modified candidate files')
    if schema_errors(result,required_schema):
        return agent_context_call(job,name,instruction,context)
    save(job/'calls'/(name+'.json'),result)
    save(job/'calls'/(name+'.agent-receipt.json'),dict(backend='persistent-shell-agent',
        rollout=str(workspace/'agent-rollouts'/label),input_identity=identity))
    return result


def run_codex_cli_agent(workspace,label,prompt,schema=None):
    """Optional CLI transport for channels accepting its tool protocol."""
    folder=workspace/'agent-rollouts'/label;folder.mkdir(parents=True,exist_ok=True)
    final=folder/'final.json';events=folder/'events.jsonl'
    if final.exists() and (folder/'process.json').exists() and read(folder/'process.json').get('exit_code')==0:
        return read(final)
    schema_path=folder/'output-schema.json'
    if schema:save(schema_path,schema)
    (folder/'prompt.txt').write_text(prompt,encoding='utf-8')
    argv=[codex_executable(),'exec','--model','gpt-6.1-sol','--sandbox','danger-full-access',
          '-c','approval_policy="never"','-c','model_reasoning_effort="high"',
          '--skip-git-repo-check','--ephemeral','--json','--color','never',
          '--cd',str(workspace),'--output-last-message',str(final)]
    if schema:argv += ['--output-schema',str(schema_path)]
    argv+=['-']
    started=time.time()
    with events.open('wb') as out,(folder/'stderr.log').open('wb') as err:
        child=subprocess.Popen(argv,cwd=workspace,stdin=subprocess.PIPE,stdout=out,stderr=err)
        save(folder/'process.json',dict(pid=child.pid,argv=argv,started_unix=started,backend='codex-exec'))
        child.communicate(input=prompt.encode('utf-8'))
    save(folder/'process.json',dict(pid=child.pid,argv=argv,started_unix=started,
        finished_unix=time.time(),exit_code=child.returncode,backend='codex-exec'))
    if child.returncode:raise RuntimeError('Repair agent failed; inspect '+str(folder/'stderr.log'))
    if not final.exists():raise RuntimeError('Agent exited without a final report')
    return read(final)


REPAIR_SCHEMA={'type':'object','additionalProperties':False,'properties':{
    'summary':{'type':'string'},'resolutions':{'type':'array','items':{'type':'object','additionalProperties':False,
        'properties':{'issue_id':{'type':'string'},'change':{'type':'string'},'evidence':{'type':'string'}},
        'required':['issue_id','change','evidence']}},
    'unresolved':{'type':'array','items':{'type':'string'}},
    'pending_validation':{'type':'array','items':{'type':'string'}},
    'validation_files':{'type':'array','items':{'type':'string'}}},
    'required':['summary','resolutions','unresolved','pending_validation','validation_files']}

REVIEW_SCHEMA={'type':'object','additionalProperties':False,'properties':{
    **{key:{'type':'boolean'} for key in ['passed','round1_self_contained','round1_solvable',
        'round2_conflict_free','deletion_scope_valid','deferral_valid','all_prior_issues_resolved']},
    'issues':{'type':'array','items':{'type':'string'}},
    'issue_reviews':{'type':'array','items':{'type':'object','additionalProperties':False,'properties':{
        'issue_id':{'type':'string'},'resolved':{'type':'boolean'},'evidence':{'type':'string'}},
        'required':['issue_id','resolved','evidence']}},
    'difficulty_reason':{'type':'string'}},
    'required':['passed','round1_self_contained','round1_solvable','round2_conflict_free','deletion_scope_valid',
                'deferral_valid','all_prior_issues_resolved','issues','issue_reviews','difficulty_reason']}


def repair_report_schema(workspace,label,feedback):
    system=Path(workspace)/'agent-rollouts'/label/'system.txt'
    if system.exists():
        # Preserve the exact schema identity of an already paid rollout.
        return json.loads(system.read_text(encoding='utf8').split(
            'Return exactly one final JSON object matching this schema when finished: ',1)[1])
    schema=deepcopy(REPAIR_SCHEMA)
    ids=[row['id'] for row in feedback['required_issues']]
    schema['properties']['resolutions']['items']['properties']['issue_id']['enum']=ids
    schema['properties']['resolutions']['maxItems']=len(ids)
    return schema


def bind_review_report_ids(job,workspace,feedback,verdict,attempt):
    """Correct reviewer report shape without sending the candidate back to repair."""
    ids=[row['id'] for row in feedback['required_issues']]
    actual=[row.get('issue_id') for row in verdict.get('issue_reviews',[])]
    if len(actual)==len(ids) and set(actual)==set(ids):return verdict
    before=job/f'rework-second-audit-{attempt}.before-id-binding.json'
    save(before,verdict)
    schema=deepcopy(REVIEW_SCHEMA)
    schema['properties']['issue_reviews']['maxItems']=len(ids)
    schema['properties']['issue_reviews']['items']['properties']['issue_id']['enum']=ids
    return run_agent(workspace,f'review-{attempt}-id-binding',f'''Correct the issue checklist in the
independent review at {before}. Read that complete report and audit-feedback.json.
Return exactly one issue_reviews entry for EACH required_issues ID, and no invented IDs.
Retain every substantive finding and negative decision; do not waive or silently drop issues.
Extra checklist topics belong in evidence for the relevant required ID or in issues if unresolved.
This is a review report correction, not a product repair. Do not edit candidate files or repeat
completed native runs. Inspect actual files if an individual required judgement is missing.''',schema)


def register_review_findings(job,workspace,feedback,verdict,attempt):
    """Give newly discovered findings stable IDs before the next repair report."""
    updated=deepcopy(feedback)
    rows={row['id']:row for row in updated['required_issues']}
    for finding in verdict.get('issues',[]):
        key='entry-review-'+digest(finding)[:16]
        rows.setdefault(key,dict(id=key,finding=finding,
            source=str(Path(job)/f'rework-second-audit-{attempt}.json')))
    updated['required_issues']=list(rows.values())
    updated.setdefault('exact_reviews',{})['latest_entry_review']=verdict
    for path in [Path(job)/'rework-feedback.json',Path(job)/'required-repair-issues.json',
                 Path(workspace)/'audit-feedback.json']:
        save(path,updated)
    return updated


def bind_repair_report_ids(job,workspace,feedback,report,attempt):
    """Have the agent bind its evidence to exact findings without editing artifacts."""
    expected=[row['id'] for row in feedback['required_issues']]
    actual=[row['issue_id'] for row in report['resolutions']]
    if report['unresolved'] or (len(actual)==len(set(actual)) and set(actual)==set(expected)):
        return report
    protected=mutable_identity(workspace)
    label='repair-report-binding-'+digest(dict(report=report,feedback=feedback,artifacts=protected))[:20]
    save(Path(job)/f'agent-repair-report-{attempt}.before-id-binding.json',report)
    result=run_agent(workspace,label,f'''Correct ONLY the repair REPORT binding for this completed candidate.
Read AGENTS.md, audit-feedback.json, candidate.json, actual current source/tests and native receipts.
All candidate, source, generated tests, snapshots and benchmark files are FROZEN during this call.
Do not rerun native tests or edit artifacts. Use scratch only if necessary. The earlier report used
unregistered aliases; no alias may be accepted automatically. Independently determine whether each
EXACT finding below has actually been resolved in present artifacts. Return exactly one resolution
for each literal ID, with concrete current evidence. Put genuinely unresolved findings in unresolved;
do not infer closure or repeat future acceptance claims. Additional historical repair notes belong
in summary, not new issue IDs. Exact required findings: {json.dumps(feedback['required_issues'],ensure_ascii=False)}
Earlier actual report: {json.dumps(report,ensure_ascii=False)}''',
        repair_report_schema(workspace,label,feedback))
    verify_immutable(workspace)
    if mutable_identity(workspace)!=protected:
        raise ValueError('Report-binding agent modified frozen candidate artifacts')
    save(Path(job)/f'agent-repair-report-{attempt}.id-binding.json',result)
    return result


def raw_assertion_policy_issues(row,raw,initial):
    """Only explicitly enrolled rejected drafts can revise ordinary proposals."""
    actual=raw['material'].get('assertion_repairs',[])
    previous=initial['material'].get('assertion_repairs',[])
    if row.get('source_repair_admission') is None:
        return [] if actual==previous else ['Agent edited protected compiled assertion policy instead of plan projections']
    if raw['material'].get('inherited_assertion_policy') is not None:
        return ['Rejected source draft cannot inherit accepted assertion authority']
    projected=lambda repairs:[r for r in repairs if r.get('kind') in {'deferred_assertion','retired_assertion'}]
    if projected(actual)!=projected(previous):
        return ['Agent edited protected compiled phase projections instead of the round plan']
    return []


def repair_existing_agent(row,job,*,start_attempt=1):
    from scripts import build_round2_expansion as build
    from .round_revision import round_plan_issues,plan_digest
    from .round_revision_rework import validate_rework
    from .bulk_review import material_issues
    job=Path(job);prior=job/'prior-artifacts'
    authored=all((prior/name).exists() for name in ['round-plan.json','spec.json','material.json'])
    if authored:
        docs=dict(plan=read(prior/'round-plan.json'),spec=read(prior/'spec.json'),material=read(prior/'material.json'),
                  public=(prior/'instruction.md').read_text(encoding='utf-8') if (prior/'instruction.md').exists() else '')
    else:
        source=Path(row['source_job']);context=read(prior/'generation-source.json')
        original=context.get('archived_original_task',context['original_task'])
        docs=dict(spec=read(source/'spec.json'),material=read(source/'material.json'),
            public=(source/'instruction.md').read_text(encoding='utf-8') if (source/'instruction.md').exists() else '',
            plan=dict(schema='sweflip.round-plan.v1',mode='defer_and_delete',round1_instruction=original,
                round1_deliverable='Implement all original task requirements.',requirements=[],round1_omissions=[],
                deletion_scope=dict(previous_scope='See accepted original Flip spec',expanded_scope='',capabilities=[]),
                completion_reduction=dict(reference_edits=[],reference_create_files={},reference_delete_files=[]),
                upstream_tests=[],generated_tests=[],phase_assertion_edits=[]))
        docs['spec']['format']='sweflip.two_round.revision.v1'
    bind_candidate_policy(deepcopy(docs),docs)
    feedback=read(job/'rework-feedback.json')
    workspace=prepare_workspace(row,job,docs,feedback)
    if not authored or not docs['plan'].get('requirements'):
        (workspace/'seed-authoring-contract.txt').write_text(build.PLAN,encoding='utf-8')
    helper=ROOT/'scripts/agent_round2_tools.py'
    native=f'& "{sys.executable}" -X utf8 "{helper}" --workspace "{workspace}" native'
    assertion_guidance=('This is explicitly enrolled SOURCE-DRAFT REPAIR. Ordinary assertion_repairs entries '
        'are editable proposals: repair their exact old/new text, phases and original-contract justification '
        'where the original audit found a defect. Read the complete canonical files and both effective phases. '
        'Do not edit compiled deferred_assertion/retired_assertion entries; author those only in '
        'plan.phase_assertion_edits. No old receipt grants execution approval for changed corrections. '
        'Every ordinary correction and phase projection must pass the fresh independent canonical/effective '
        'assertion gate and actual native identity/behavior checks. Historical approval is baseline provenance only.'
        if row.get('source_repair_admission') is not None else
        'Do not edit derived assertion_repairs; author phase changes only in plan.phase_assertion_edits.')
    previous=''
    if type(start_attempt) is not int or not 1<=start_attempt<=3:
        raise ValueError('Repair resume attempt must remain within the original three-attempt budget')
    for attempt in range(start_attempt,4):
        build.state(job,'agent_repairing',attempt=attempt,workspace=str(workspace))
        prompt=f'''You are the repair AGENT for this two-round candidate. Work directly on disk.
Read AGENTS.md, audit-feedback.json, original-task.txt, and candidate.json. Inspect any files you
need in snapshots/, benchmark/, generated-tests/, and round2-product/ using your shell tools.
The complete repository files are available, not excerpts selected into an API prompt.
First read required_issues as compact ID/finding/source rows, separately from the bulky
exact_reviews archive. Read in bounded chunks; truncated shell output is not a complete read.
For each concrete failing input or mutation supplied by a reviewer, reproduce that exact
counterexample on current files, then verify that same counterexample after the repair before
running broad suites. If it does not reproduce, record the actual output and explain the
artifact difference. Passing neighboring examples or an existing suite does not resolve the
reported counterexample. Bind each resolution to its exact finding text, not just its ID.
If seed-authoring-contract.txt exists, use that exact planning schema, full original task and
canonical-test-inventory.json to construct the phase plan in candidate.json and actual files.
If benchmark/accepted-flip exists, it is the frozen accepted task. Keep its deletion requirement
IDs and functional retirement behavior exactly, adapting tests only where needed for deferral.
Inspect deferral-hints.json if present for reusable original requirement selections.
The starter accepted Flip supplies the fixed deletion obligation; do not expand it.
Mandatory original requirement deferral must be implemented. A changed completion_reduction
is supported: the native/collect helper creates a new immutable aligned round1 snapshot and derives
the final production patch against it. Old snapshot directories remain historical evidence.
Fix every concrete audit finding in the actual candidate files. Mandatory original requirement deferral,
unchanged accepted deletion scope,
>=6 independent P2F and >=6 F2P, >=3 adjacent P2P, coherent solvable round1, and conflict-free round2.
When a finding identifies a shared dispatch, lifecycle or classification defect, inspect its affected
sibling branches together (for example true/false predicates and ordinary add/change/remove events).
Use a compact boundary matrix to check the actual shared contract before reporting completion;
fixing only the supplied positive example is insufficient. Stay within changed and genuinely adjacent
preserved behavior; do not expand deletion or audit unrelated functionality.
Public instruction must have exactly four headings, no hashes/JSONL/hidden test bodies or inputs.
Edit generated-tests/ and round2-product/ as real files; the controller derives material.test_files
and production patches from them. Edit plan/spec/groups/public in candidate.json. Do not manually
calculate plan digests or edit derived assertion_repairs. Never change original snapshots,
benchmark files, initial-documents.json, pipeline code, or evidence to fake a pass.
{assertion_guidance}
If material.inherited_assertion_policy exists, keep it immutable and inspect its original approval,
accepted source_spec, old phase contracts and both legacy effective test copies. New phase edit
anchors and retained quotes refer to the complete body AFTER the unchanged legacy edits for that
phase, not to the raw canonical body. Preserve all old phases and ordering. Report any genuine
old/new contract conflict precisely; the old receipt grants no approval or waiver for this new plan.
After substantive changes, run the actual native probe via PowerShell:
{native}
Read its raw results from native-runs/, fix failures within scope, and rerun as needed. Only
claim outcomes you actually observed. The helper does not grant release acceptance. Ask no
permission to correct candidate spec/test mismatches already authorized by the user.
For unavailable prerequisites, report exact unresolved issues; never replace a read/test with a
guess. Do not use a text-only model endpoint or launch another model yourself.
Only actual present defects or missing prerequisites belong in unresolved. Put future
independent review, quality/critical, export/no-op/oracle and release checks in
pending_validation; their absence at this entry repair stage is expected, not a repair blocker.
Do not exceed three distinct native probe/repair attempts in this agent session;
if still blocked, report the concrete unresolved failure and its raw evidence.
This is a ceiling, not a target: do not spend remaining attempts repeating an unchanged
controller-metadata or execution-prerequisite blocker. Report that precise prerequisite
after confirming it; only retry after an actual repair or restored prerequisite.
Report one resolution per audit-feedback.json required_issues ID and concrete file/line evidence.
Previous repair/review feedback: {previous or 'See complete audit-feedback.json.'}
{CANDIDATE_REPAIR_SCOPE}
{DEFERRAL_INSTRUCTION}'''
        previous_report=job/f'agent-repair-report-{attempt}.json'
        previous_docs=job/f'rework-documents-{attempt}.json'
        if previous_report.exists() and previous_docs.exists() and digest(collect_documents(workspace))==digest(read(previous_docs)):
            report=read(previous_report)
        else:
            report=run_agent(workspace,f'repair-{attempt}',prompt,
                repair_report_schema(workspace,f'repair-{attempt}',feedback))
        report=bind_repair_report_ids(job,workspace,feedback,report,attempt)
        save(job/f'agent-repair-report-{attempt}.json',report)
        unresolved=list(report['unresolved'])
        stage_notes=job/f'controller-stage-observations-{attempt}.json'
        if stage_notes.exists():
            notes=read(stage_notes)
            if notes['report_sha256']!=digest(report) or not set(notes['pending_validation'])<=set(unresolved):
                raise ValueError('Controller stage-note classification differs from exact agent report')
            unresolved=[s for s in unresolved if s not in notes['pending_validation']]
            save(workspace/'controller-stage-observations.json',notes)
        revised=collect_documents(workspace)
        raw=read(workspace/'candidate.json')
        proposal=dict(resolutions=report['resolutions'])
        # Generated projection hashes are trusted compilation, not model edits.
        check=deepcopy(revised);check['material']['assertion_repairs']=deepcopy(docs['material'].get('assertion_repairs',[]))
        problems=validate_rework(docs,check,proposal,[r['id'] for r in feedback['required_issues']])
        problems+=raw_assertion_policy_issues(row,raw,read(workspace/'initial-documents.json'))
        probe=workspace/'native-runs'/digest(revised)[:20]/'summary.json'
        if not probe.exists():problems.append('Run native helper on the exact current candidate; its probe receipt is missing')
        elif read(probe).get('generated_probe_passed') is not True:
            problems.append('Current candidate has failed generated native probes; read '+str(probe))
        upstream=sorted(read(Path(row['source_job'])/'baseline.json')['runs']['round1']['statuses'])
        original=(workspace/'original-task.txt').read_text(encoding='utf-8')
        problems+=round_plan_issues(revised['plan'],upstream_ids=upstream,material=revised['material'],original_task=original)
        problems+=material_issues(revised['material'])
        problems+=campaign_plan_issues(revised['plan'], require_test_coverage=True,
            accepted_spec=accepted_scope_spec(job))
        save(job/f'rework-documents-{attempt}.json',revised)
        if problems or unresolved:
            previous=json.dumps(dict(mechanical_issues=problems,unresolved=unresolved),ensure_ascii=False)
            save(workspace/f'repair-feedback-{attempt}.json',json.loads(previous));docs=revised
            if unresolved:
                build.state(job,'needs_repair_support',request=unresolved);return False
            continue
        build.state(job,'agent_independent_review',attempt=attempt)
        save(workspace/'compiled-candidate.json',revised)
        protected=mutable_identity(workspace)
        review_prompt=f'''Independently audit this proposed repair.
Read AGENTS.md, complete audit-feedback.json, original-task.txt, compiled-candidate.json, and
agent-rollouts/repair-{attempt}/final.json. Inspect complete original/full/round1 source,
If present, controller-stage-observations.json records exact later-stage notes only; it
does not resolve semantic defects or grant any current/future gate approval.
canonical benchmark assertions, real generated test files and round2-product. Read actual
native-runs receipts and raw outputs; no reports or old measurements imply current validity.
Do not edit candidate.json, generated-tests/, round2-product/, immutable evidence, or controller
code. You may use shell searches and read/run checks. Return all fields in the output schema.
Each original issue ID must appear once in issue_reviews, with actual file/line evidence.
Compare with benchmark/accepted-flip when present: removed requirement IDs and deletion semantics
must match that accepted baseline, with no expanded removal or stricter rejection contract.
Review the actual deferred functionality and affected preserved paths; do not redesign unaffected
accepted behavior. Require substantive original requirement deferral and unchanged deletion scope,
coherent solvable remaining first-round requirements,
valid restored deferrals, conflict-free final requirements, actual behavior/test correspondence,
implementation-independent fixtures, adjacent P2P, and no hidden test disclosure in public prose.
This is entry review, not release certification. Later exact assertion approval, complete native
quality/critical/final and exported-grader gates remain mandatory.
Use issues ONLY for concrete current entry blockers. Put qualifications, historical operational
limits and still-required later gates in difficulty_reason and the relevant issue_reviews evidence;
do not put statements such as "entry passes" or "release gates remain pending" in issues.
For this ENTRY report, resolved and all_prior_issues_resolved mean that each finding has a grounded
entry-stage disposition, not that every future release gate has already completed. A finding about
a still-unexecuted later gate may have resolved=true ONLY when its actual source/test/proposal
defect is corrected, current required entry evidence exists, and its evidence explicitly carries
the exact still-mandatory gate forward without claiming execution or approval. Missing current
generated native receipts, uncorrected semantic defects and unavailable ENTRY prerequisites remain
resolved=false and must block entry. Historical quota or HTTP failures are not administratively
resolved by a successful filesystem review; record that limitation and require each applicable
subsequent provider call to succeed on its own evidence. These definitions waive no later gate.
{CANDIDATE_REPAIR_SCOPE}
{DEFERRAL_INSTRUCTION}'''
        # Existing paid reviews retain their exact prompt identity on resume.
        saved_review_prompt=workspace/'agent-rollouts'/f'review-{attempt}'/'prompt.txt'
        if saved_review_prompt.exists():
            review_prompt=saved_review_prompt.read_text(encoding='utf-8')
        verdict=run_agent(workspace,f'review-{attempt}',review_prompt,REVIEW_SCHEMA)
        verdict=bind_review_report_ids(job,workspace,feedback,verdict,attempt)
        save(job/f'rework-second-audit-{attempt}.json',verdict)
        verify_immutable(workspace)
        if protected!=mutable_identity(workspace):
            raise ValueError('Independent reviewer modified the candidate')
        reviews=verdict.get('issue_reviews',[])
        passed=(all(verdict[k] is True for k in ['passed','round1_self_contained','round1_solvable','round2_conflict_free',
                'deletion_scope_valid','deferral_valid','all_prior_issues_resolved']) and not verdict['issues']
                and len(reviews)==len(feedback['required_issues'])
                and {r['issue_id'] for r in reviews}=={r['id'] for r in feedback['required_issues']}
                and all(r['resolved'] and r['evidence'] for r in reviews))
        if not passed:
            feedback=register_review_findings(job,workspace,feedback,verdict,attempt)
            previous=json.dumps(verdict,ensure_ascii=False);docs=revised;continue
        save(job/'rework-proposed-documents.json',revised)
        save(job/'round-plan.json',revised['plan'])
        save(job/'plan-approved.json',dict(plan_sha256=plan_digest(revised['plan']),review=verdict,
            version='agent-rejection-rework-v1',policy_id=POLICY_ID,attempt=attempt))
        save(job/'rework-approved-candidate.json',dict(plan_sha256=plan_digest(revised['plan']),
            documents_sha256=digest(revised),review=verdict))
        return True
    build.state(job,'rework_unresolved',feedback=json.loads(previous) if previous else {});return False


def hydrate_candidate(workspace,docs):
    """Reconcile real editable files with a controller's current native candidate."""
    workspace=Path(workspace);verify_immutable(workspace)
    product=workspace/'round2-product';baseline=phase_baseline(workspace)
    for name,path in product_files(product).items():
        if not relative_file(baseline,name).is_file():path.unlink()
    for name,path in product_files(baseline).items():
        target=relative_file(product,name);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
    apply_product_patch(product,docs['material'])
    testroot=workspace/'generated-tests';bodies=docs['material']['test_files']
    for name,path in product_files(testroot).items():
        if name not in bodies:path.unlink()
    for name,body in bodies.items():
        target=relative_file(testroot,name);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(body.encode('utf-8'))
    save(workspace/'candidate.json',docs)


def repair_quality_agent(job,attempt,context,spec,material,review_context,quality):
    """Native-quality corrections keep the approved plan fixed and use tools."""
    from .round_revision_rework import validate_rework
    from .shell_repair_agent import schema_errors
    errors=schema_errors(quality,gate_output_schema('06_quality'))
    if errors:
        raise ValueError('Malformed quality verdict must be corrected before candidate repair: '+str(errors))
    job=Path(job);workspace=Path(read(job/'agent-repair-mode.json')['workspace'])
    docs=dict(plan=context['round_revision'],spec=spec,material=material,public='')
    hydrate_candidate(workspace,docs)
    rows=[dict(id='quality-'+str(i),finding=v) for i,v in enumerate(quality.get('issues',[]),1)]
    evidence=workspace/f'quality-feedback-{attempt}.json'
    save(evidence,dict(required_issues=rows,quality_review=quality,native_review=review_context))
    helper=ROOT/'scripts/agent_round2_tools.py'
    report=run_agent(workspace,f'quality-repair-{attempt}',f'''You are the repair AGENT for native quality attempt {attempt}.
Read AGENTS.md, {evidence}, candidate.json, complete source and actual test files. Fix the
recorded concrete defects directly in generated-tests/, round2-product/, and spec/material
in candidate.json. Keep plan and public EXACTLY unchanged at this stage. Fixing a phase-plan
defect requires a precise unresolved report, not an unreviewed phase change. Do not edit
protected assertion policy, original evidence, or controller code. Do not launch another model.
Run targeted checks and the native helper when useful:
& "{sys.executable}" -X utf8 "{helper}" --workspace "{workspace}" native
Report one concrete resolution for every quality issue ID, plus actual raw validation files.
{CANDIDATE_REPAIR_SCOPE}
{DEFERRAL_INSTRUCTION}''',REPAIR_SCHEMA)
    save(job/f'attempt-{attempt}'/'agent-quality-repair.json',report)
    raw=read(workspace/'candidate.json');revised=collect_documents(workspace)
    revised['plan']=deepcopy(docs['plan']);revised['spec']['round_revision']=deepcopy(docs['plan'])
    bind_candidate_policy(docs,revised)
    check=deepcopy(revised);check['material']['assertion_repairs']=deepcopy(material.get('assertion_repairs',[]))
    problems=validate_rework(docs,check,dict(resolutions=report['resolutions']),[r['id'] for r in rows])
    if raw['plan']!=docs['plan'] or raw['public']!=docs['public']:
        problems.append('Quality agent changed approved plan or public document')
    if raw['material'].get('assertion_repairs',[])!=material.get('assertion_repairs',[]):
        problems.append('Quality agent changed protected assertion policy')
    if problems or report['unresolved']:
        save(job/f'attempt-{attempt}'/'rework-repair-rejection.json',dict(issues=problems,unresolved=report['unresolved']))
        return None,None
    for key in ['spec','material']:
        save(job/(key+'.json'),revised[key]);save(job/f'attempt-{attempt+1}'/(key+'.json'),revised[key])
    return revised['spec'],revised['material']
