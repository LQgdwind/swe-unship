"""Bind concrete audit findings to the exact inputs supplied to a repair model."""
import ast
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

CANDIDATE_REPAIR_SCOPE='''
AUTHORITATIVE REPAIR SCOPE FOR BOTH AUTHORS AND INDEPENDENT REVIEWERS:
The user requested "审核完毕以后应该按照审核结果对应修改题面或评测器" and
"审核拒收现在允许打回重修，给上审核意见，修完之后再二次审核".
Candidate plan/spec/generated tests/public prose are revisable drafts. An unsupported
extra promise introduced by this construction is not an immutable original benchmark
obligation merely because an earlier rejected draft called it binding. Correct its
scope to a precise observable product contract when the review demonstrates a real
observability/specification defect. For example, correct an unsupported universal
ban on effect-free private computation to observable rejection/non-use/effect
boundaries, consistently in all docs and generated tests. Independently check that
the repair implements substantive original requirement deferral, keeps a valid
deletion scope (unchanged accepted scope), and retains all genuine archived original
obligations. This authorization is in THIS controller instruction, not inferred from
the model's own resolution claims. It is not approval of any particular proposed fix.
Preserve every unretired canonical assertion and meaningful deletion-adjacent P2P.
Do not require new exhaustive tests for every unrelated, previously untested original
feature merely because a broad P* label summarizes it. This never permits declaring
an original contract violation acceptable. Generated assertions must exercise the
changed requirements and real adjacent preserved boundaries; every tested behavioral
change must be described in spec without disclosing hidden test inputs.
Unsupported ancillary construction promises can be corrected in the Flip description
without changing archived originals. Real mismatches in remaining active changed or
adjacent preserved promises still fail. Preserve actual missing-call, side-effect,
fixture, transition and native-execution findings; do not waive them as scope notes.
Historical plan approval is never current approval of a revised artifact. Every
independent semantic, byte-bound assertion, native, critical and export gate remains.
'''


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def project_review(value):
    if isinstance(value,list):return [project_review(x) for x in value]
    if not isinstance(value,dict):return value
    # Review observations stay verbatim. Large proposed artifacts have their own inputs.
    excluded={'proposal','response','spec','material','source','plan','round_revision',
              'current_documents','proposed_documents','old_documents','traceback'}
    return {k:project_review(v) for k,v in value.items()
            if k not in excluded or not isinstance(v,(dict,list))}


def completed_review_lineage(job):
    """Recover the nearest completed gates even after a status advances/restart.

    Only one review per gate is supplied. Earlier distinct issues remain in the
    inherited issue list, without copying every historical candidate snapshot.
    """
    patterns=['rework-second-audit-*.json','critical_review.json','post_critical.json','revision-final-review.json',
              'round1-solvability-review.json','round-assertion-rejection.json']
    found={};visited=set();folder=Path(job)
    for _ in range(64):
        identity=str(folder.resolve())
        if identity in visited:break
        visited.add(identity)
        for pattern in patterns:
            if pattern in found:continue
            paths=list(folder.glob(pattern))
            if '*' in pattern:
                paths=[p for p in paths if p.stem.rsplit('-',1)[1].isdigit()]
            if not paths:continue
            path=max(paths,key=(lambda p:int(p.stem.rsplit('-',1)[1]))
                     if '*' in pattern else (lambda p:p.stat().st_mtime))
            record=dict(path=str(path),review=json.loads(path.read_text(encoding='utf-8')),
                        review_file_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            if pattern=='rework-second-audit-*.json':
                draft=folder/('rework-documents-'+path.stem.rsplit('-',1)[1]+'.json')
                if draft.exists():
                    documents=json.loads(draft.read_text(encoding='utf-8'))
                    record['evaluated_artifacts']=dict(path=str(draft),documents_sha256=digest(documents),
                        document_sha256={k:digest(v) for k,v in documents.items()})
            found[pattern]=record
        provenance=folder/'prior-artifacts/provenance.json'
        if not provenance.exists():break
        provenance=json.loads(provenance.read_text(encoding='utf-8'))
        parent=provenance.get('previous_job',provenance.get('original_job'))
        if not parent or not Path(parent).is_dir():break
        folder=Path(parent)
    return found


def native_execution_evidence(job, max_runs=8, excerpt_characters=10000):
    """Attach bounded raw traces and measured identities, without approving them."""
    job=Path(job);runs=[]
    for root in [job/'execution',job/'execution-history']:
        for path in root.glob('*/result.json'):
            try:result=json.loads(path.read_text(encoding='utf8'))
            except (OSError,ValueError):continue
            statuses=result.get('statuses',{})
            failed={k:v for k,v in statuses.items() if v not in {'PASSED','SKIPPED'}}
            baseline=path.parent.name.startswith(('revision-full-original','revision-reduced-original'))
            if not baseline and not failed and not result.get('infrastructure_errors'):continue
            runs.append((not baseline,-path.stat().st_mtime,path,result,failed))
    records=[]
    for _,_,path,result,failed in sorted(runs,key=lambda x:x[:2])[:max_runs]:
        folder=path.parent
        record=dict(directory=str(folder),result_file_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            state=result.get('state'),group=result.get('group'),failures=failed,
            status_counts={s:list(result.get('statuses',{}).values()).count(s)
                           for s in sorted(set(result.get('statuses',{}).values()))},
            infrastructure_errors=result.get('infrastructure_errors'),files={})
        for name in ['execution-lineage.json','canonical-upstream-executed-attestation.json',
                     'executed-assertion-attestation.json']:
            evidence=folder/name
            if evidence.exists():
                record[name]=json.loads(evidence.read_text(encoding='utf8'))
                record['files'][name]=dict(path=str(evidence),sha256=hashlib.sha256(evidence.read_bytes()).hexdigest())
        for name in ['stdout.txt','stderr.txt']:
            log=folder/name
            if not log.exists():continue
            body=log.read_bytes();lines=body.decode('utf8',errors='replace').splitlines()
            start=next((i for i,line in enumerate(lines) if ' FAILURES ' in line or ' ERRORS ' in line),
                       max(0,len(lines)-50))
            selected=[];size=0
            for i in range(start,len(lines)):
                text=f'{i+1}: {lines[i]}'
                if size+len(text)+1>excerpt_characters:break
                selected.append(text);size+=len(text)+1
            record['files'][name]=dict(path=str(log),sha256=hashlib.sha256(body).hexdigest(),
                total_lines=len(lines),excerpt_start_line=start+1,excerpt='\n'.join(selected),
                excerpt_truncated=start+len(selected)<len(lines))
        records.append(record)
    return dict(rule='Diagnostic observations only; compare measured image and assertion identities. '
                'Historical success is not a current pass and cannot waive failed assertions.',runs=records)


def validator_sources():
    wanted={
        'sweflip/bulk_review.py':{'material_issues'},
        'sweflip/round_revision.py':{'_phase_edit_inventory','round_plan_issues','requirement_partitions'},
        'sweflip/round_revision_assertions.py':{'compile_phase_assertion_edits','compile_assertion_policy'},
        'sweflip/round_revision_rework.py':{'validate_rework'},
    }
    result={}
    for name,functions in wanted.items():
        text=(ROOT/name).read_text(encoding='utf-8');lines=text.splitlines()
        tree=ast.parse(text)
        definitions={node.name:node for node in tree.body
                     if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
        selected=set(functions)
        while True:
            dependencies={node.id for key in selected for node in ast.walk(definitions[key])
                          if isinstance(node,ast.Name)} & definitions.keys()
            expanded=selected | dependencies
            if expanded==selected:break
            selected=expanded
        constants=[node for node in tree.body if isinstance(node,ast.Assign)
                   and any(isinstance(t,ast.Name) and t.id.isupper() for t in node.targets)]
        result[name]={key:'\n'.join(lines[node.lineno-1:node.end_lineno])
                      for key,node in definitions.items() if key in selected}
        result[name]['module_constants']='\n'.join('\n'.join(lines[n.lineno-1:n.end_lineno]) for n in constants)
    return result


def build_evidence(row,job,context,documents,feedback):
    job=Path(job);source=Path(row['source_job']);evidence={};receipts=[]
    for origin,folder in [('prior',job/'prior-artifacts'),('current',job),('original',source)]:
        for name in ['full-completion-source.json','generation-source.json','environment.json',
                     'full-original-validation.json','round1-native-validation.json',
                     'round1-solvability-review.json','reduced-reference.json',
                     'assertion-repair-approval.json','round-revision-assertion-approval.json']:
            path=folder/name
            if not path.is_file():continue
            body=path.read_bytes();key=origin+'/'+name
            evidence[key]=json.loads(body)
            receipts.append(dict(key=key,path=str(path),sha256=hashlib.sha256(body).hexdigest()))
    packet=dict(protocol='audit-findings-to-executable-repair-v2',source=context,
        current_documents=documents,required_issues=feedback['required_issues'],
        exact_prior_reviews=project_review(feedback['exact_reviews']),
        source_and_execution_evidence=evidence,evidence_files=receipts,
        executable_validator_definitions=validator_sources(),
        evidence_interpretation='Full and reduced snapshots are separate evidence. Read their identities and receipts; never infer an unrecorded historical relationship or certify a baseline from prose.',
        repair_scope=dict(candidate_edits=['plan','spec','material','public'],
            executable_changes_allowed=['generated test bodies','second-round reference edits','coherent phase split'],
            archive_rule='Preserve historical originals. Any needed baseline/controller change must be returned as a concrete controller_request, not silently waived.',
            obligations='Implement mandatory original requirement deferral, valid deletion scope (unchanged accepted scope), coherent round1, and all independent/native release gates.'))
    manifest=dict(protocol=packet['protocol'],required_issues_sha256=digest(packet['required_issues']),
        issue_ids=[r['id'] for r in packet['required_issues']],documents_sha256=digest(documents),
        evidence_files=receipts,validator_definitions_sha256=digest(packet['executable_validator_definitions']),
        packet_sha256=digest(packet))
    return packet,manifest


def support_request(proposal):
    """A missing prerequisite returns to the controller instead of another blind repair."""
    requests=proposal.get('controller_requests',[])
    if requests:return dict(kind='controller_action',requests=requests,unresolved=proposal.get('unresolved',[]))
    if proposal.get('unresolved') and not proposal.get('edits') and not proposal.get('additional_source_paths'):
        return dict(kind='missing_prerequisite',requests=[],unresolved=proposal['unresolved'])
    return None


def bind_candidate_policy(before, after):
    """Compile plan projections as proposals, never as execution approvals.

    The model cannot calculate the controller's complete-plan digest. Retain
    unrelated inherited repairs and reject collisions with their identities.
    """
    from .round_revision import plan_digest
    from .round_revision_assertions import compile_phase_assertion_edits, compile_assertion_policy
    previous={e['id'] for e in before['plan'].get('phase_assertion_edits',[])}
    compiled=compile_phase_assertion_edits(after['plan'])
    current={e['id'] for e in compiled}
    material=after['material']
    original=material.get('assertion_repairs',[])
    inherited=before['material'].get('inherited_assertion_policy')
    if inherited!=material.get('inherited_assertion_policy'):
        raise ValueError('Inherited assertion provenance is immutable controller evidence')
    if inherited is not None:
        expected_previous=compile_assertion_policy(before['plan'],inherited)
        if original!=expected_previous:
            raise ValueError('Inherited assertion policy or existing phase edits changed outside the compiler')
        material['assertion_repairs']=compile_assertion_policy(after['plan'],inherited)
        material['round_plan_sha256']=plan_digest(after['plan'])
        return dict(operation='compile_unapproved_phase_policy',approved=False,
            previous_policy_sha256=digest(original),proposed_policy_sha256=digest(material['assertion_repairs']),
            plan_sha256=plan_digest(after['plan']),
            mandatory_next_gate='Independent inherited/current phase assertion review and native attestation')
    retained=[]
    for entry in original:
        if entry.get('id') in previous | current:
            if entry.get('kind') not in {'deferred_assertion','retired_assertion'}:
                raise ValueError('Phase proposal collides with unrelated inherited assertion repair')
        else:retained.append(entry)
    if previous or current:
        material['assertion_repairs']=retained+compiled
        material['round_plan_sha256']=plan_digest(after['plan'])
    return dict(operation='compile_unapproved_phase_policy',approved=False,
                previous_policy_sha256=digest(original),
                proposed_policy_sha256=digest(material.get('assertion_repairs',[])),
                plan_sha256=plan_digest(after['plan']),
                mandatory_next_gate='Independent canonical/effective assertion review and native attestation')
