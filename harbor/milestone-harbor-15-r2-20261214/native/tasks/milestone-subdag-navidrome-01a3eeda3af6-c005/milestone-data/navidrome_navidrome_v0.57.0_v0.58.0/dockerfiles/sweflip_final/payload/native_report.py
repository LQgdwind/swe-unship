import json,os,subprocess,sys
from pathlib import Path
destination=Path(sys.argv[1])
destination.parent.mkdir(parents=True,exist_ok=True)
evidence=destination.parent/('sweflip-evidence-'+destination.stem)
env=dict(os.environ,SWEFLIP_RESULTS=str(evidence))
subprocess.run(['python3','/opt/sweflip/worker.py','grade','--state','round1'],env=env,check=True)
result=json.loads((evidence/'result.json').read_text())
legacy=evidence/'legacy'
subprocess.run(['python3','/opt/sweflip/worker.py','test','--state','round1','--group','legacy_p2f'],
               env=dict(env,SWEFLIP_RESULTS=str(legacy)),check=True)
groups=[*result['groups'].values(),json.loads((legacy/'result.json').read_text())]
statuses={}
for group in groups:
    if not group.get('ok'): raise RuntimeError('Native execution failed')
    for node,status in group['statuses'].items():
        if node in statuses and statuses[node]!=status: statuses[node]='ERROR'
        else: statuses[node]=status
destination.write_text(json.dumps({'tests':[{'nodeid':n,'outcome':s.lower()} for n,s in statuses.items()],
                                    'summary':{**{s.lower():sum(v==s for v in statuses.values()) for s in ['PASSED','FAILED','ERROR','SKIPPED']},'total':len(statuses)},
                                    'duration':sum(g.get('elapsed_seconds',0) for g in groups),
                                    'native_evidence':str(evidence)}))
