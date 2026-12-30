"""Credential-free preparation of an official full-DAG E2E trial (remote)."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tarfile
import time
import traceback
import fcntl

protocol_path,task_id,root_path=sys.argv[1:]
root=Path(root_path)
bootstrap=Path(__file__).resolve().parent
protocol=json.loads(Path(protocol_path).read_text())
task=next(x for x in protocol['tasks']if x['id']==task_id)
sys.path.insert(0,str(bootstrap/'deps'))

def save(name,value):
    (root/name).write_text(json.dumps(value,indent=2))

def run(argv,timeout=600,env=None):
    result=subprocess.run(argv,capture_output=True,text=True,errors='replace',timeout=timeout,env=env)
    if result.returncode:
        raise RuntimeError(shlex.join(argv[:5])+': '+result.stderr[-3000:]+result.stdout[-2000:])
    return result.stdout.strip()

try:
    save('status.json',{'status':'preparing_official_images','model':protocol['model'],'reasoning_effort':'high'})
    # Reuse the already verified reviewed task archive on shared storage.
    archive_path=Path(task['archive']['shared_path'])
    with archive_path.open('rb')as stream:
        assert hashlib.file_digest(stream,'sha256').hexdigest()==task['archive']['sha256']
    target=root/'task'
    if not target.exists():
        target.mkdir()
        prefix=task_id+'/task/'
        with tarfile.open(archive_path)as archive:
            for member in archive.getmembers():
                if not member.name.startswith(prefix):continue
                relative=Path(member.name[len(prefix):])
                if not relative.parts:continue
                assert not relative.is_absolute()and '..'not in relative.parts
                member.name=relative.as_posix()
                archive.extract(member,target,filter='data')
    assert hashlib.sha256((target/'instruction.md').read_bytes()).hexdigest()==task['instruction_sha256']
    assert hashlib.sha256((target/'sequence.json').read_bytes()).hexdigest()==task['sequence_sha256']
    harness=root/'harness'
    expected=json.loads((bootstrap/'harness-provenance.json').read_text())['commit']
    if not harness.exists():
        run(['git','clone',str(bootstrap/'harness.bundle'),str(harness)])
    assert run(['git','-C',str(harness),'rev-parse','HEAD'])==expected
    binary=root/'codex-distribution'
    if not binary.exists():
        binary.mkdir()
        with tarfile.open(bootstrap/'codex-linux-x64.tgz')as archive:
            archive.extractall(binary,filter='data')
    executables=list(binary.rglob('codex'))
    codex=next(p for p in executables if p.is_file())
    rg=next(p for p in binary.rglob('rg')if p.is_file())
    codex.chmod(0o755);rg.chmod(0o755)
    assert '0.136.0'in run([str(codex),'--version'])
    save('cli.json',{'codex':str(codex),'rg':str(rg),'version':'0.136.0'})
    baked=task['image']
    actual=run(['docker','image','inspect','--format','{{.Id}}',baked['image_id']])
    assert actual==baked['image_id']
    run(['docker','tag',actual,baked['image']])
    environment=dict(os.environ,PYTHONPATH=str(bootstrap/'deps')+os.pathsep+str(harness))
    run([sys.executable,str(target/'prepare_sequence.py'),'--harness',str(harness),'--metadata-only'],env=environment)
    def start_solver():
        with (root/'solver-launch.lock').open('a')as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            pidfile=root/'trial.pid'
            if pidfile.exists():
                pid=int(pidfile.read_text())
                try:os.kill(pid,0);return
                except ProcessLookupError:
                    # Resume is an explicit infrastructure operation, never
                    # silently restart a terminal model trial here.
                    return
            log=open(root/'trial.log','a')
            process=subprocess.Popen([sys.executable,str(bootstrap/'worker.py'),str(root),str(protocol_path),task_id],
                stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,env=environment,start_new_session=True)
            pidfile.write_text(str(process.pid))
            save('status.json',{'status':'solver_running','pid':process.pid,'model':protocol['model'],'reasoning_effort':'high'})
            print(json.dumps({'solver_started_pid':process.pid,'remaining_image_preparation':'parallel'}),flush=True)
    aliases=json.loads((target/'inherited-image-pins.json').read_text())
    pull_dir=root/'image-pulls';pull_dir.mkdir(exist_ok=True)
    def ensure_image(item):
        index,(alias,pin)=item
        result=subprocess.run(['docker','image','inspect',pin],capture_output=True,text=True)
        image=pin
        if result.returncode:
            receipt=pull_dir/(str(index)+'.json')
            log=pull_dir/(str(index)+'.log')
            if receipt.exists()and json.loads(receipt.read_text()).get('image_id'):
                prior=json.loads(receipt.read_text())
                if subprocess.run(['docker','image','inspect',prior['image_id']],capture_output=True).returncode==0:
                    image=prior['image_id']
                else:image=None
            else:image=None
            if image is None:
                with log.open('a')as output:
                    args=[sys.executable,str(bootstrap/'image_pull_proxy.py'),pin,str(receipt)]
                    result=subprocess.run(args,stdout=output,stderr=subprocess.STDOUT,
                        env=dict(os.environ,SWEFLIP_REGISTRY_BLOB_CACHE='/data/home/niufang/sweflip/registry-blobs'),timeout=7200)
                assert result.returncode==0,log.read_text()[-2500:]
                image=json.loads(receipt.read_text())['image_id']
        run(['docker','tag',image,alias])
        resolved=run(['docker','image','inspect','--format','{{.Id}}',alias])
        save('image-'+str(index)+'.json',{'alias':alias,'pin':pin,'image_id':resolved})
        print(json.dumps({'image_ready':alias,'image_id':resolved}),flush=True)
        if '__base-offline:'in alias:
            start_solver()
    # Base and base-offline first, then remaining official stage images.
    with ThreadPoolExecutor(max_workers=2)as pool:
        list(pool.map(ensure_image,enumerate(aliases.items())))
    save('image-preparation-complete.json',{'images_ready':len(aliases),'all_pinned':True})
    start_solver()
except Exception as error:
    save('preparation-error.json',{'error':str(error),'traceback':traceback.format_exc()})
    save('status.json',{'status':'preparation_failed','error':str(error)})
    raise
