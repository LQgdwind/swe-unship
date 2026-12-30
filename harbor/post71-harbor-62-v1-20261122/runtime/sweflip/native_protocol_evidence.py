"""Expose actual nested-run receipts already retained by the native adapter."""
import hashlib
import json
from pathlib import Path

MARKERS=('SWEFLIP_FAILURE_CLASSIFICATION_RECEIPTS ', 'SWEFLIP_EXECUTED_ASSERTION_ATTESTATION=')

def retained_protocol_evidence(job, material):
    job=Path(job)
    expected={name:hashlib.sha256(body.encode('utf-8')).hexdigest()
              for name,body in material.get('test_files',{}).items()}
    records=[]
    for folder in sorted((job/'execution').glob('a[123]-*')):
        result_path=folder/'result.json';stdout_path=folder/'stdout.txt'
        if not result_path.exists() or not stdout_path.exists():continue
        result=json.loads(result_path.read_text(encoding='utf-8'))
        if result.get('group')=='upstream':continue
        measured=result.get('test_sha256',{})
        if not expected or any(measured.get(name)!=sha for name,sha in expected.items()):continue
        raw=stdout_path.read_bytes();payloads=[]
        for line in raw.decode('utf-8').splitlines():
            for marker in MARKERS:
                if marker not in line:continue
                payload=line.split(marker,1)[1]
                try:value=json.loads(payload)
                except ValueError:continue
                payloads.append(dict(marker=marker,value=value))
        if payloads:
            records.append(dict(execution=folder.name,state=result.get('state'),group=result.get('group'),
                test_sha256=measured,source_sha256=result.get('source_sha256'),
                statuses=result.get('statuses'),native_infrastructure_errors=result.get('native_infrastructure_errors'),
                stdout_sha256=hashlib.sha256(raw).hexdigest(),stdout_path=str(stdout_path),receipts=payloads))
    return dict(actual_retained_native_stdout=True,current_generated_files_match=True,
                acceptance_granted=False,records=records)
