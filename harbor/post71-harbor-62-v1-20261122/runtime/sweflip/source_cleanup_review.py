"""Bind a semantic cleanup review to actual evaluated production source bytes."""
import hashlib
import json
import io
from pathlib import Path
import tokenize

POLICY='narwhals_rolling_quantile_v1'


def digest(value):
    return hashlib.sha256(value).hexdigest()


def requires_cleanup_review(material):
    policy=material.get('source_cleanup_review') or material.get('groups',{}).get('p2p',{}).get('source_cleanup_review',{})
    return policy.get('policy')==POLICY


def collect_cleanup_source(request,result,*,state,group,app=Path('/app')):
    if request.get('source_cleanup_review_policy')!=POLICY or group!='p2p':return None
    app=Path(app).resolve();files={};omitted=[]
    # Names, suffixes and helper placement are not public requirements.
    import os
    visited={}
    for directory,dirs,names in os.walk(app,followlinks=True):
        resolved=str(Path(directory).resolve())
        relative=Path(directory).relative_to(app).as_posix()
        if resolved in visited:
            omitted.append(dict(path=relative,reason='directory alias already collected',
                collected_as=visited[resolved],not_assumed_irrelevant=True))
            dirs[:]=[]
            continue
        visited[resolved]=relative
        for name in names:
            path=Path(directory)/name
            if not path.is_file():
                omitted.append(dict(path=path.relative_to(app).as_posix(),
                    reason='nonregular filesystem entry; availability unresolved if reachable',
                    not_assumed_irrelevant=True))
                continue
            data=path.read_bytes()
            try:
                encoding=tokenize.detect_encoding(io.BytesIO(data).readline)[0]
                text=data.decode(encoding)
            except (SyntaxError,UnicodeError,LookupError):
                encoding,text='latin-1',data.decode('latin-1')
            files[path.relative_to(app).as_posix()]=dict(content=text,
                raw_sha256=digest(data),text_sha256=digest(text.encode()),bytes=len(data),encoding=encoding)
    if not files:raise ValueError('No reviewable actual production Python source')
    value=dict(policy=POLICY,state=state,group=group,files=files,omitted_inventory=omitted,
        collection='Actual evaluated product regular files with lossless bytes and directory aliases')
    encoded=json.dumps(value,ensure_ascii=False,sort_keys=True).encode()
    path=Path(result)/'source-cleanup-bundle.json';path.write_bytes(encoded)
    return dict(policy=POLICY,bundle_sha256=digest(encoded),files=len(files),bytes=len(encoded))


def native_cleanup_source(folder,material,expected_state,*,require_passing_p2p=True):
    folder=Path(folder)
    result=json.loads((folder/'result.json').read_text(encoding='utf-8'))
    expected={name:digest(text.encode()) for name,text in material['test_files'].items()}
    if (not result.get('ok') or (require_passing_p2p and result.get('native_infrastructure_errors')) or
            result.get('state')!=expected_state or result.get('group')!='p2p' or
            result.get('test_sha256')!=expected):
        raise ValueError('Source cleanup lacks complete current native P2P binding')
    statuses=result.get('statuses',{})
    required={test['id'] for test in material['groups']['p2p']['tests']}
    # The semantic pair phase, not the native runner's state label, determines
    # scoring: exported final checks also use native state='round1'.
    if require_passing_p2p and (not required or any(statuses.get(node)!='PASSED' for node in required)):
        raise ValueError('Paired source review requires all final native P2P identities passing')
    raw=(folder/'source-cleanup-bundle.json').read_bytes()
    recorded=result.get('source_cleanup_collection') or {}
    if recorded.get('policy')!=POLICY or recorded.get('bundle_sha256')!=digest(raw):
        raise ValueError('Source cleanup collection differs from native result')
    bundle=json.loads(raw)
    if bundle.get('state')!=expected_state or bundle.get('group')!='p2p' or bundle.get('policy')!=POLICY:
        raise ValueError('Source cleanup phase or policy mismatch')
    if not bundle.get('files') or len(bundle['files'])!=recorded.get('files'):
        raise ValueError('Source cleanup inventory is missing')
    for name,row in bundle['files'].items():
        if Path(name).is_absolute() or '..' in Path(name).parts:
            raise ValueError('Source cleanup path escapes product')
        if digest(row['content'].encode())!=row.get('text_sha256'):
            raise ValueError('Source cleanup text changed')
        if row.get('encoding') and digest(row['content'].encode(row['encoding']))!=row.get('raw_sha256'):
            raise ValueError('Source cleanup original bytes changed')
    invocation=(folder/'identity.json').read_bytes()
    native_identity=json.loads(invocation)
    lineage=json.loads((folder/'execution-lineage.json').read_text(encoding='utf-8'))
    wanted=digest(json.dumps([lineage['payload_identity'],lineage['image'],
        lineage['action'],lineage['state'],lineage['group']]).encode())
    if (native_identity!=wanted or lineage.get('invocation_identity')!=wanted
            or lineage.get('action')!='test' or lineage.get('state')!=expected_state
            or lineage.get('group')!='p2p'):
        raise ValueError('Source cleanup invocation lineage differs from native run')
    return dict(files=bundle['files'],omitted_inventory=bundle.get('omitted_inventory',[]),
        complete_bound_native_result=result,
        runtime_outcomes={node:statuses.get(node,'MISSING') for node in sorted(required)}, diagnostic_native_infrastructure_errors=result.get('native_infrastructure_errors',[]),
        historical_generated_outcomes_are_diagnostic=not require_passing_p2p,
        binding=dict(native_identity=native_identity,execution_lineage=lineage,
        native_result_sha256=digest((folder/'result.json').read_bytes()),
        bundle_sha256=digest(raw),state=expected_state,reference_replacement_used=False))


def review_cleanup_sources(job,context,spec,material,round1_folder,round2_folder,
                           *,round2_native_state='round2', round1_semantics_required=True):
    from .bulk_review import save
    from .requirements_audit import model_call
    states={phase:native_cleanup_source(folder,material,state,require_passing_p2p=phase=='round2' or round1_semantics_required) for phase,folder,state in [
        ('round1',round1_folder,'round1'),('round2',round2_folder,round2_native_state)]}
    contents={};inventories={}
    available={name for value in states.values() for name in value['files']}
    selected={name for name in available if name.startswith('narwhals/') and name.endswith(('.py','.pyi'))}
    if not selected:selected={name for name in available if name.endswith(('.py','.pyi'))}
    for phase,value in states.items():
        inventories[phase]={key:item for key,item in value.items() if key!='files'}
        inventories[phase]['files']={}
        for name,row in value['files'].items():
            if name in selected:contents[row['text_sha256']]=row['content']
            inventories[phase]['files'][name]={k:v for k,v in row.items() if k!='content'}
    data=dict(round1_semantics_required=round1_semantics_required,original_task=context['original_task'],final_spec=spec,
        actual_native_source_by_phase=inventories,complete_source_contents=contents,
        supplied_source_paths=sorted(selected),
        collected_but_not_initially_supplied_paths=sorted(available-selected),
        identity_purpose='Bind review to actual native source, never require solver bytes to equal reference')
    identity=digest(json.dumps(data,sort_keys=True,ensure_ascii=False).encode())
    instruction='''Independently inspect the ACTUAL
paired production source collected from these native runs. The original task and final public retirement
requirements are authority. Hashes bind evidence only; they are never solver implementation requirements.
The final contract removes successful rolling_quantile computation and unnecessary specialized computation
code. Review every supplied backend and relevant shared utility. Report concrete surviving result-producing
paths, including earlier branches before a final raise. A public rejecting stub or validation is permitted.
Code genuinely shared with ANY retained capability may remain. Do not merge unrelated same-name methods,
infer a call edge from an arbitrary string, limit sharing roots to a chosen list, or prescribe reference
helper names/files/architecture. Inspect actual qualified calls and uses. Review final public rolling_quantile
docstrings/examples for contradictions promising removed success. Ordinary historical descriptions clearly
marked as retired are allowed. This is read-only source review authorized for the explicit cleanup obligation,
not a universal dead-code proof or a requirement to delete every occurrence of a token. Passing runtime tests,
collection, prior decisions and reference edits alone are not proof. If relevant implementation is omitted
or delegated to unavailable code, identify exact missing evidence and do not guess approval. Never substitute
the reference for a solver source pair. All regular product files, including test-named files, arbitrary
suffixes and symlink targets, are collected losslessly. Initially supplied bodies cover the package closure;
other exact paths and hashes remain inventoried and available for requested expansion. Directory aliases
identify an already collected location; unavailable entries are not presumed irrelevant. Follow actual
imports/delegation and request exact needed_paths for expansion. Do not require a chosen helper layout.
No edits here.
Return {passed:boolean,evidence_sufficient:boolean,cleanup_complete:boolean,documentation_consistent:boolean,
backend_inventory:[{paths:[string],decision:string,evidence:string}],
shared_code:[{paths:[string],retained_uses:[string],evidence:string}],
blockers:[{path,quote,reason}],needed_paths:[string],limits:[string]}.
'''
    instruction="SCORING PHASE AUTHORITY: Author reference validation requires both states' complete native evidence and original retained semantics. In actual solver grading, when round1_semantics_required is false, semantic phase round1 is provenance/context ONLY: its generated probe failures, errors, missing outcomes or source-semantic defects never create an extra original-round score or a final rejection if final code repairs them. Reject final phase round2 only for its own demonstrated retained-contract defects, missing trusted source/lineage, or final scored native failure. Do not demand any final deletion behavior in round1. Preserve original-round observations verbatim and keep no reference substitution. This explicit semantic phase rule overrides generic 'both phases' wording below. "+instruction
    for expansion in range(3):
        identity=digest(json.dumps(data,sort_keys=True,ensure_ascii=False).encode())
        verdict=model_call(Path(job),'cleanup-source-review-'+identity[:24],instruction,data)
        needed=verdict.get('needed_paths',[])
        additions=set(needed)-selected if isinstance(needed,list) else set()
        if not additions or not additions<=available or expansion==2:break
        selected.update(additions)
        data['complete_source_contents']={row['text_sha256']:row['content']
            for value in states.values() for name,row in value['files'].items() if name in selected}
        data['supplied_source_paths']=sorted(selected)
        data['collected_but_not_initially_supplied_paths']=sorted(available-selected)
    passed=(verdict.get('passed') is True and verdict.get('evidence_sufficient') is True
        and verdict.get('cleanup_complete') is True and verdict.get('documentation_consistent') is True
        and bool(verdict.get('backend_inventory')) and not verdict.get('blockers')
        and not verdict.get('needed_paths'))
    receipt=dict(passed=passed,input_sha256=identity,review=verdict,round1_semantics_required=round1_semantics_required,
        actual_native_bindings={phase:value['binding'] for phase,value in states.items()},
        same_source_pair_required=True,collection_alone_is_not_approval=True)
    save(Path(job)/'source-cleanup-review.json',receipt)
    return receipt
