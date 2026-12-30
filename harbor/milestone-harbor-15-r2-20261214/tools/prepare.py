"""Deploy trusted native inputs and prepare public agent images, without inference."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import tarfile


DEPLOY = r'''
import hashlib,json,os,subprocess,sys,tarfile
from pathlib import Path
root=Path(sys.argv[1]);repo=sys.argv[2];cached=sys.argv[3]=='1'
if sys.argv[4]:os.environ['SWEFLIP_BOOTSTRAP_PROXY']=sys.argv[4]
root.mkdir(parents=True,exist_ok=True)
if sys.argv[4]:(root/'deployment.json').write_text(json.dumps({'bootstrap_proxy':sys.argv[4]}))
if sys.argv[5]=='1':
    with tarfile.open(fileobj=sys.stdin.buffer,mode='r|gz') as archive:
        archive.extractall(root,filter='data')
index=json.loads((root/'native-inputs.json').read_text())
for name,expected in index.items():
    if hashlib.sha256((root/name).read_bytes()).hexdigest()!=expected:
        raise RuntimeError('Native input digest mismatch: '+name)
harness=root/'harness'
if not harness.exists():
    subprocess.run(['git','clone',str(root/'harness.bundle'),str(harness)],check=True)
manifest=json.loads((root/'manifest.json').read_text())
assert subprocess.check_output(['git','-C',str(harness),'rev-parse','HEAD'],text=True).strip()==manifest['harness_commit']
task=root/'tasks'/repo
env=dict(os.environ,PYTHONPATH=str(root/'deps')+':'+str(root)+':'+str(harness))
def inspect(name):
    p=subprocess.run(['docker','image','inspect',name],capture_output=True,text=True)
    return json.loads(p.stdout)[0] if p.returncode==0 else None
if cached:
    aliases=json.loads((task/'inherited-image-pins.json').read_text())
    cache=json.loads((root/'cached-images.json').read_text()) if (root/'cached-images.json').exists() else {}
    for alias,pin in aliases.items():
        # The cached workflow uses the protected base-offline and stage images;
        # the unprotected base is a rebuild input only, retained in the manifest.
        if '__base:' in alias:continue
        image=inspect(pin)
        if not image and pin in cache:
            image=inspect(cache[pin])
            if image and image['Id']!=cache[pin]:raise RuntimeError('Cached image ID mismatch')
        if not image:raise RuntimeError('Missing pinned input; omit --cached-images to pull: '+pin)
        subprocess.run(['docker','tag',image['Id'],alias],check=True)
    baked=json.loads((task/'milestone-overlay-image.json').read_text())
    image=inspect(baked['image_id'])
    if not image or image['Id']!=baked['image_id']:raise RuntimeError('Missing verified final image')
    subprocess.run(['docker','tag',baked['image_id'],baked['image']],check=True)
    reference=json.loads(subprocess.check_output(['docker','run','--rm','--network','none','--entrypoint','cat',baked['image_id'],'/opt/sweflip/image-manifest.json'],text=True))
    if reference!=baked['reference_commits']:raise RuntimeError('Final image reference mismatch')
command=['python3',str(task/'prepare_sequence.py'),'--harness',str(harness)]
if cached:command+=['--metadata-only']
elif sys.argv[6]=='1':command+=['--relay']
subprocess.run(command,check=True,env=env)
subprocess.run(['python3',str(root/'sweflip/harbor_support/milestone_native.py'),'seed','--root',str(root),'--repo',repo,'--output',str(root/'preparation'/repo)],check=True,env=env)
print(json.dumps({'prepared':True,'repo':repo,'root':str(root),'model_called':False}))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--repo', action='append')
    parser.add_argument('--host')
    parser.add_argument('--remote-root', default='/mnt/jfs/home/niufang/sweflip/active-20261127/milestone-harbor-15-r2-20261214/native-r2')
    parser.add_argument('--cached-images', action='store_true')
    parser.add_argument('--load-agent-images', action='store_true')
    parser.add_argument('--bootstrap-proxy', default='', help='Optional HTTP proxy for system-tool bootstrap only')
    parser.add_argument('--relay', action='store_true', help='Use the bundled original registry relay when pulling inputs')
    args = parser.parse_args()
    root = args.release.resolve()
    manifest = json.loads((root / 'manifest.json').read_text())
    rows = [row for row in manifest['tasks'] if not args.repo or row['repo'] in args.repo]
    if not rows or (args.repo and set(args.repo) - {row['repo'] for row in rows}):
        parser.error('Unknown repository selection')
    work = root / 'preparation'
    work.mkdir(exist_ok=True)
    archive = work / 'native-inputs.tar.gz'
    identity = hashlib.sha256((root / 'native-inputs.json').read_bytes()).hexdigest()
    identity_file = work / 'native-inputs.identity'
    if not archive.exists() or not identity_file.exists() or identity_file.read_text().strip() != identity:
        with tarfile.open(archive, 'w:gz') as tf:
            for p in sorted((root / 'native').rglob('*')):
                if p.is_file() and not any(x in p.parts for x in ['__pycache__', 'evaluations', '.git']):
                    tf.add(p, arcname=p.relative_to(root / 'native').as_posix(), recursive=False)
            tf.add(root / 'native-inputs.json', arcname='native-inputs.json')
        identity_file.write_text(identity + '\n')
    receipts = []
    for row in rows:
        host = args.host or row['host']
        check = "from pathlib import Path; import hashlib,sys; p=Path(sys.argv[1])/'native-inputs.json'; print(hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else '')"
        found = subprocess.run(['ssh', '-T', '-o', 'BatchMode=yes', host,
            shlex.join(['python3', '-c', check, args.remote_root])], capture_output=True, text=True, check=True)
        upload = found.stdout.strip() != identity
        command = shlex.join(['python3', '-c', DEPLOY, args.remote_root, row['repo'], str(int(args.cached_images)), args.bootstrap_proxy, str(int(upload)), str(int(args.relay))])
        with archive.open('rb') as stream, (work / (row['repo'] + '.log')).open('wb') as log:
            subprocess.run(['ssh', '-T', '-o', 'BatchMode=yes', host, command],
                           stdin=stream if upload else subprocess.DEVNULL,
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        if args.load_agent_images:
            producer = subprocess.Popen(['ssh', '-T', '-o', 'BatchMode=yes', host,
                shlex.join(['docker', 'save', row['agent_image']])], stdout=subprocess.PIPE)
            try:
                subprocess.run(['docker', 'load'], stdin=producer.stdout, check=True)
            finally:
                producer.stdout.close()
                status = producer.wait()
            if status:
                raise RuntimeError('Public agent image transfer failed')
        receipts.append(dict(repo=row['repo'], host=host, native_root=args.remote_root,
                             prepared=True, agent_loaded=args.load_agent_images, model_called=False))
        print(json.dumps(receipts[-1]))
    (work / 'receipt.json').write_text(json.dumps(receipts, indent=2) + '\n')


if __name__ == '__main__':
    main()
