"""Select and pin an audited release without changing historical trials."""
import hashlib
import json
from pathlib import Path


def task_inputs(root, task, state=None):
    root=Path(root)
    # A pre-release trial remains on its original frozen payload, even after
    # activation. New trials pin an explicit manifest and file identities.
    if state is not None and 'dataset_release' not in state:
        return None
    pin=state.get('dataset_release') if state else None
    active=root/'data/active_dataset.json'
    if pin is None and not active.exists():
        return None
    record=pin or json.loads(active.read_text(encoding='utf-8'))
    manifest_path=root/record['manifest']
    digest=hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    if digest!=record['manifest_sha256']:
        raise ValueError('Dataset release manifest identity changed')
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest.get('sealed') is not True:
        raise ValueError('Dataset release has not passed its release gate')
    row=next((r for r in manifest['tasks'] if r['id']==task),None)
    if row is None:
        raise ValueError('Task is outside the active dataset release: '+task)
    for field in ['instruction','material']:
        path=root/row[field]
        if hashlib.sha256(path.read_bytes()).hexdigest()!=row[field+'_sha256']:
            raise ValueError('Dataset release file identity changed: '+str(path))
    if row.get('request_overrides'):
        path=root/row['request_overrides']
        if hashlib.sha256(path.read_bytes()).hexdigest()!=row['request_overrides_sha256']:
            raise ValueError('Dataset release request identity changed')
    return {**row,'pin':{'version':manifest['version'],'manifest':record['manifest'],'manifest_sha256':digest}}
