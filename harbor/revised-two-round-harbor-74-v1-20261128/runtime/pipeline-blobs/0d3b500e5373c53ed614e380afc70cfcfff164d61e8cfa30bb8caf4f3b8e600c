"""Read dependency source missing from the original small construction context."""
import hashlib
import json
import base64
import re
import zlib
from pathlib import Path
import time

COLLECT=r'''import ast,json,pathlib,re,sys
request=json.loads(sys.argv[1]);root=pathlib.Path('/app');selected={};omitted=[];queue=[]
suffixes={'.py','.go','.js','.ts','.tsx','.jsx','.rs','.java','.cs','.c','.h','.cpp','.hpp','.fer'}
def add(name):
 p=root/name
 try:
  if not p.resolve().is_relative_to(root) or not p.is_file():return
 except OSError:return
 name=p.relative_to(root).as_posix()
 if name not in selected and name not in queue:queue.append(name)
for name in request['known_paths']:add(name)
for text in request['test_bodies']:
 for module in re.findall(r'(?:from|import)\s+([\w.]+)',text):
  add(module.replace('.','/')+'.py');add(module.replace('.','/')+'/__init__.py')
terms=set(request['search_terms'])
for name in request['neighbor_paths']:
 if pathlib.Path(name).suffix in suffixes and any(term.lower() in name.lower() for term in terms):add(name)
total=0
while queue:
 name=queue.pop(0);p=root/name
 try:text=p.read_text(encoding='utf-8')
 except (OSError,UnicodeError):omitted.append({'path':name,'reason':'unreadable'});continue
 if len(text)>2000000 or total+len(text)>2000000:
  omitted.append({'path':name,'reason':'size_limit','characters':len(text)});continue
 selected[name]=text;total+=len(text)
 if p.suffix!='.py':continue
 try:tree=ast.parse(text)
 except SyntaxError:continue
 for node in ast.walk(tree):
  if isinstance(node,ast.Import):modules=[a.name for a in node.names]
  elif isinstance(node,ast.ImportFrom):
   base=name.split('/')[:-1]
   prefix=base[:len(base)-node.level+1] if node.level else []
   module='.'.join(prefix+([node.module] if node.module else []))
   modules=[module]+[module+'.'+a.name for a in node.names]
  else:continue
  for module in modules:
   add(module.replace('.','/')+'.py');add(module.replace('.','/')+'/__init__.py')
print(json.dumps({'source_files':selected,'omitted':omitted,'characters':total}))
'''


def completed_source_supplement(folder,issues):
    from .requirements_audit import read
    from .bulk_review import save
    folder=Path(folder);original=folder/'original';frozen=read(folder/'snapshot.json')
    row=frozen['row']
    if row['kind'] not in {'e2e','deepswe'}:return {}
    context=read(original/'generation-source.json');env=read(original/'environment.json')
    material=read(original/'material.json')
    def body(value):return value.get('content','') if isinstance(value,dict) else value
    bodies=[body(value) for value in list(material.get('test_files',{}).values())+
        list(context.get('test_examples',{}).values()) if isinstance(value,(dict,str))]
    # Linux limits each argv element independently, even over SSH stdin.
    request=dict(collector_version=3,known_paths=list(context.get('source_files',{})),neighbor_paths=context.get('neighbor_paths',[]),
        test_bodies=['\n'.join(re.findall(r'(?:from|import)\s+[\w.]+',text)) for text in bodies],
        search_terms=sorted(set(re.findall(r'\b(?:[A-Z][A-Za-z0-9_]{3,}|[a-z]+_[a-z][A-Za-z0-9_]{3,})\b',
            json.dumps(issues,ensure_ascii=False)))))
    identity=hashlib.sha256(json.dumps(request,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    path=folder/'completed-source-supplements'/(identity+'.json')
    if path.exists():return read(path)
    from .new_bench_remote import E2ERemote
    local=folder/'source-collection';local.mkdir(exist_ok=True)
    transport=E2ERemote(env['host'],local,dict(row,original_image=env['original_image_id']),
        'post71-contract-source-evidence')
    image=env['reference_image_id'];image_provenance='frozen_reference_image'
    try:
        transport.shell(['docker','image','inspect','--format','{{.Id}}',image],timeout=30)
    except RuntimeError:
        # A subsequent official reference rebuild can have a new image ID.
        # Its own pinned original and same-host provenance must match first.
        alternatives=[]
        from .requirements_audit import ROOT
        # A versioned correction is not frozen historical evidence. Prefer its
        # independently bound preimage, then still compare every known byte.
        authority_path=folder/'reference-completion-authority.json'
        receipt_path=folder/'reference-completion-correction-receipt.json'
        if authority_path.exists() and receipt_path.exists():
            from .reference_completion_correction import digest
            authority=read(authority_path);receipt=read(receipt_path)
            proposal=authority.get('proposal',{})
            if (receipt.get('passed') is True and proposal.get('task_id')==row['id']
                    and receipt.get('proposal_sha256')==authority.get('proposal_sha256')==digest(proposal)
                    and proposal.get('original_image_id')==env['original_image_id']):
                alternatives.append((float('inf'),authority_path,proposal['base_reference_image_id']))
        for environment in (ROOT/'runs').glob('*/'+row['id']+'/environment.json'):
            candidate=read(environment)
            if (candidate.get('host')==env['host'] and candidate.get('original_image_id')==env['original_image_id']
                    and candidate.get('reference_image_id')!=image
                    and not candidate.get('reference_completion_correction')
                    and not candidate.get('diagnostic_only')):
                alternatives.append((environment.stat().st_mtime,environment,candidate['reference_image_id']))
        for _,environment,candidate_image in sorted(alternatives,reverse=True):
            try:transport.shell(['docker','image','inspect','--format','{{.Id}}',candidate_image],timeout=30)
            except RuntimeError:continue
            image=candidate_image;image_provenance=str(environment);break
        else:
            if row['kind']!='deepswe':
                raise RuntimeError('Completed reference source unavailable on '+env['host']+' for '+row['id'])
            from .deepswe_remote import DeepSWERemote
            from .api_capacity import api_slot
            rebuild=folder/'reference-source-rebuild';rebuild.mkdir(exist_ok=True)
            builder=DeepSWERemote(env['host'],rebuild,row,'post71-contract-source-rebuild-'+row['id'])
            with api_slot(ROOT/'work/post71-host-leases'/env['host'],slots=2,poll_interval=0.5):
                record=rebuild/'environment.json'
                if record.exists():
                    prior=read(record)
                    try:builder.shell(['docker','image','inspect',prior['reference_image_id']],timeout=30)
                    except RuntimeError:
                        record.rename(rebuild/('environment-missing-image-'+str(time.time_ns())+'.json'))
                builder.sync();builder.prepare_reference()
                built=read(record)
                if built['original_image_id']!=env['original_image_id']:
                    raise RuntimeError('Official reference rebuild changed original image identity')
                image=built['reference_image_id'];image_provenance=str(record)
    encoded=base64.b64encode(zlib.compress(json.dumps(request,ensure_ascii=False).encode())).decode()
    collector="import base64,zlib,sys;sys.argv[1]=zlib.decompress(base64.b64decode(sys.argv[1])).decode();"+COLLECT
    output=transport.shell(['docker','run','--rm','--read-only','--network','none','--cpus','1','--memory','1g',
        '--label','sweflip.owner=niufang','--entrypoint','python3',image,
        '-c',collector,encoded],timeout=180)
    result=json.loads(output)
    # Never silently substitute a different implementation for frozen evidence.
    for name,text in context.get('source_files',{}).items():
        if name in result['source_files'] and result['source_files'][name]!=body(text):
            raise RuntimeError('Completed source supplement differs from frozen context: '+name)
    result.update(task_id=row['id'],reference_image_id=image,reference_image_provenance=image_provenance,
        source_sha256={n:hashlib.sha256(t.encode()).hexdigest() for n,t in result['source_files'].items()},
        observed_unix=time.time(),read_only_collection=True,request_sha256=identity)
    save(path,result)
    return result
