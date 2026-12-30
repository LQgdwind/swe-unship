"""One explicit runtime correction for Kafka broker scratch storage."""
import hashlib
import json
from pathlib import Path
import os

PROFILE='kafka-broker-tmpfs-1g-v1'
TASK='e2e-kafka-python'
DESTINATION='/tmp/kraft-combined-logs'
SIZE=1024**3
MOUNT=DESTINATION+':rw,nosuid,nodev,size=1g,mode=1777'


def contract():
    value=dict(profile=PROFILE,task_id=TASK,destination=DESTINATION,size_bytes=SIZE,
               docker_tmpfs=MOUNT,scope='temporary broker data only; canonical harness and product unchanged')
    value['profile_sha256']=hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
    return value


def profile_for(row,request):
    selected=request.get('native_runtime_profile')
    if selected is None:return None
    if selected!=PROFILE:raise ValueError('Unknown native runtime profile')
    if row.get('id')!=TASK or row.get('kind')!='e2e':
        raise ValueError('Kafka broker runtime profile is restricted to its canonical task')
    return contract()


def public_environment(row,request):
    selected=profile_for(row,request)
    return {'native_runtime_profile':selected} if selected else {}


def compose_options(environment):
    selected=environment.get('native_runtime_profile')
    if selected is None:return {}
    if selected!=contract():raise ValueError('Public Kafka runtime profile differs from the fixed contract')
    return dict(tmpfs=[MOUNT])


def require_receipt(receipt,profile):
    if not isinstance(receipt,dict) or receipt.get('verified') is not True or receipt.get('contract')!=profile:
        raise ValueError('Missing or mismatched measured Kafka runtime profile')
    if receipt.get('filesystem')!='tmpfs' or receipt.get('capacity_bytes')!=SIZE:
        raise ValueError('Kafka broker scratch mount is not the bound 1GiB tmpfs')
    return receipt


def attest(request,*,mounts=Path('/proc/mounts'),statvfs=None):
    selected=profile_for(dict(id=request.get('native_runtime_task_id'),kind=request.get('kind')),request)
    if selected is None:return None
    entries=[line.split() for line in Path(mounts).read_text().splitlines()]
    matching=[e for e in entries if len(e)>=4 and e[1]==DESTINATION]
    if len(matching)!=1:raise ValueError('Kafka broker scratch requires its own measured mount')
    entry=matching[0];options=set(entry[3].split(','));fs=(statvfs or os.statvfs)(DESTINATION)
    receipt=dict(verified=True,contract=selected,filesystem=entry[2],
                 capacity_bytes=fs.f_blocks*fs.f_frsize,mount_options=sorted(options))
    if not {'rw','nosuid','nodev'}<=options:raise ValueError('Kafka tmpfs protection options differ')
    return require_receipt(receipt,selected)
