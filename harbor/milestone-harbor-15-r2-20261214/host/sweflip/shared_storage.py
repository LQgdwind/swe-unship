"""JuiceFS working paths and fail-closed storage checks for resumed construction."""
import json
import os
from pathlib import PurePosixPath
import re

PROJECT='/mnt/jfs/home/niufang/sweflip'
DEFAULT_ROOT=PROJECT+'/active-20261127'
CACHE_ROOT=PROJECT+'/runtime-cache'


def working_root():
    value=os.environ.get('SWEFLIP_REMOTE_ROOT',DEFAULT_ROOT)
    p=PurePosixPath(value)
    if (str(p)!=value or not value.startswith(PROJECT+'/') or '..' in p.parts
            or any(part.startswith('storage-migration-') for part in p.parts)):
        raise ValueError('SWEFlip working root must be a separate JuiceFS project directory')
    return value


def job_path(*parts):
    for value in parts:
        if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_.-]+',value) or value in {'.','..'}:
            raise ValueError('Invalid remote job path component')
    return working_root()+'/'+('/'.join(parts))


def bounded_docker_logs(args):
    args=list(args)
    if args[:2] in [['docker','run'],['docker','create']] and not any(a.startswith('--log-driver') for a in args):
        args[2:2]=['--log-driver=json-file','--log-opt=max-size=10m','--log-opt=max-file=2']
    return args


STORAGE_CHECK=r'''
import pathlib,os,json,subprocess,shutil,sys
root=pathlib.Path(sys.argv[1]);job=pathlib.Path(sys.argv[2])
mount=json.loads(subprocess.check_output(['findmnt','-J','-T','/mnt/jfs']))['filesystems'][0]
if os.getuid()!=20024 or mount.get('target')!='/mnt/jfs' or mount.get('fstype')!='fuse.juicefs':
 raise RuntimeError('Required niufang JuiceFS mount is unavailable; no fallback to local/CFS storage')
if root.resolve()!=root or job.resolve()!=job or not str(job).startswith(str(root)+'/'):
 raise RuntimeError('Working path is a symlink or leaves the authorized shared root')
if shutil.disk_usage('/mnt/jfs').free<50*1024**3:
 raise RuntimeError('Less than50GiB free on shared filesystem')
if shutil.disk_usage('/data/home/niufang').free<30*1024**3:
 raise RuntimeError('Insufficient local space for disposable Docker execution')
os.umask(0o077);root.mkdir(parents=True,exist_ok=True);root.chmod(0o700);job.mkdir(parents=True,exist_ok=True)
print(json.dumps(dict(shared_working_root=str(root),job=str(job),filesystem=mount['fstype'],
 persistent_outputs_on_juicefs=True,legacy_archive_not_a_worktree=True,docker_logs_max_bytes=20*1024**2)))
'''


def ensure_shared_storage(remote):
    if getattr(remote,'_shared_storage_checked',False):return
    result=json.loads(remote.shell(['python3','-c',STORAGE_CHECK,working_root(),remote.remote]))
    if result.get('persistent_outputs_on_juicefs') is not True:
        raise RuntimeError('Missing JuiceFS storage attestation')
    remote._shared_storage_checked=True
    from .bulk_review import save
    save(remote.job/'shared-storage.json',result)


def preflight_construction_row(row,job,campaign):
    """Reject missing execution prerequisites before spending on a model repair."""
    from pathlib import Path
    from .new_bench_remote import E2ERemote
    remote=E2ERemote(row['host'],Path(job),row['source_row'],campaign)
    ensure_shared_storage(remote)
    from .construction_reference_mapping import construction_environment
    env=construction_environment(row)
    images=sorted({env[k] for k in ['original_image_id','reference_image_id','base_image_id','browser_image_id'] if env.get(k)})
    observed=json.loads(remote.shell(['docker','image','inspect',*images],timeout=90))
    if set(images)!={x['Id'] for x in observed}:
        raise RuntimeError('Pinned construction images differ; repair admission denied')
    from .bulk_review import save
    save(Path(job)/'shared-storage-prerequisites.json',dict(host=row['host'],images=images,
        inspected_before_model_call=True,remote_job=remote.remote,
        construction_reference_mapping=env.get('construction_reference_mapping'),
        construction_base_mapping=env.get('construction_base_mapping')))


IMAGE_CHECKPOINT=r'''
import pathlib,sys,os,json,fcntl,subprocess,gzip,hashlib,time
image=sys.argv[1];root=pathlib.Path(sys.argv[2])
if root.resolve()!=root or not str(root).startswith('/mnt/jfs/home/niufang/sweflip/'):
 raise RuntimeError('Unsafe image checkpoint root')
os.umask(0o077);root.mkdir(parents=True,exist_ok=True)
name=image.split(':')[1];archive=root/(name+'.tar.gz');receipt=root/(name+'.json')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(8*1024**2),b''):h.update(block)
 return h.hexdigest()
with (root/(name+'.lock')).open('a+b') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX)
 if archive.is_file() and receipt.is_file():
  r=json.loads(receipt.read_text())
  if r['image_id']!=image or r['bytes']!=archive.stat().st_size:raise RuntimeError('Image checkpoint receipt differs')
 else:
  tmp=archive.with_suffix('.gz.partial')
  with tmp.open('wb') as output:
   saver=subprocess.Popen(['docker','save',image],stdout=subprocess.PIPE)
   zipper=subprocess.Popen(['gzip','-1'],stdin=saver.stdout,stdout=output)
   saver.stdout.close();zipper.wait(timeout=7200);saver.wait(timeout=7200)
   if saver.returncode or zipper.returncode:raise RuntimeError('Image checkpoint export failed')
   output.flush();os.fsync(output.fileno())
  subprocess.run(['gzip','-t',str(tmp)],check=True,timeout=7200)
  identity=sha(tmp);os.replace(tmp,archive)
  r=dict(image_id=image,archive=str(archive),sha256=identity,bytes=archive.stat().st_size,
   gzip_verified=True,created_unix=time.time(),scope='Construction reference only; never a solver start image')
  pending=receipt.with_suffix('.json.tmp');pending.write_text(json.dumps(r,indent=2)+'\n');os.replace(pending,receipt)
print(json.dumps(r))
'''


def checkpoint_reference_images(remote,images):
    ensure_shared_storage(remote)
    records=[]
    for image in dict.fromkeys(images):
        if not re.fullmatch(r'sha256:[a-f0-9]{64}',image):raise ValueError('Checkpoint needs immutable image ID')
        records.append(json.loads(remote.shell(['python3','-c',IMAGE_CHECKPOINT,image,CACHE_ROOT+'/images'],timeout=15000)))
    from .bulk_review import save
    save(remote.job/'shared-image-checkpoints.json',dict(images=records,persistent_root=CACHE_ROOT))
    return records
