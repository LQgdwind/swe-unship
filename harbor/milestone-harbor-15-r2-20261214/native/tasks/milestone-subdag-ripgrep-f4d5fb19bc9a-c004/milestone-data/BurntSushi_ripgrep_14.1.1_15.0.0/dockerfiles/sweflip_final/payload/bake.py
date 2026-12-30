import json,os,subprocess
from pathlib import Path
from worker import apply_material
root=Path('/opt/sweflip')
request=json.loads((root/'request.json').read_text())
material=json.loads((root/'reference-full.json').read_text())
if request.get('runtime_compatibility'):
    from runtime_compat import ensure
    environment=dict(os.environ)
    ensure(request['runtime_compatibility'],environment)
os.chdir(request['repository_root'])
os.environ['GIT_AUTHOR_DATE']='2026-11-13T00:00:00+00:00'
os.environ['GIT_COMMITTER_DATE']='2026-11-13T00:00:00+00:00'
def git(*args):
    return subprocess.check_output(['git',*args],text=True).strip()
if request.get('construction_scope') == 'complete_workspace':
    from full_reference import assemble
    assemble(request,Path(request['repository_root']),root,
             json.loads((root/'upstream/metadata.json').read_text()))
git('checkout','--detach',request['end_ref'])
apply_material(material,'round1')
git('config','user.name','SWE Flip reference builder')
git('config','user.email','sweflip@localhost')
tests=list(material['test_files'])+[e['path'] for e in material.get('test_edits',[])]
git('add','--',*tests)
git('commit','--allow-empty','-m','Start state for sweflip_final: freeze final milestone contract probes')
git('tag','-f','milestone-sweflip_final-start')
start=git('rev-parse','HEAD')
apply_material({**material,'test_files':{},'test_edits':[]},'round2')
paths=[e['path'] for e in material.get('reference_edits',[])]+list(material.get('reference_create_files',{}))+material.get('reference_delete_files',[])
git('add','-A','--',*paths)
git('commit','--allow-empty','-m','End state for sweflip_final: reference final addition and retirement')
git('tag','-f','milestone-sweflip_final-end')
end=git('rev-parse','HEAD')
git('checkout','--detach','milestone-sweflip_final-start')
(root/'image-manifest.json').write_text(json.dumps({'start':start,'end':end}))
(root/'reference-full.json').unlink()
(root/'bake.py').unlink()
