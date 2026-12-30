"""Bound repaired-audit prompts while retaining every literal evidence byte."""
from concurrent.futures import ThreadPoolExecutor
import copy
import hashlib
import json

TARGET_CHARS = 650000


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def prepare(common, originals, target_chars=TARGET_CHARS):
    common = copy.deepcopy(common)
    artifacts = {}

    def literal(body, role):
        metadata = {}
        if isinstance(body, dict) and isinstance(body.get('content'), str):
            metadata = {k: v for k, v in body.items() if k != 'content'}
            body = body['content']
        if not isinstance(body, str):
            body = encoded(body)
            metadata['serialization'] = 'complete sorted JSON'
        digest = hashlib.sha256(body.encode('utf-8')).hexdigest()
        record = artifacts.setdefault(digest, dict(content=body, roles=[]))
        record['roles'].append(dict(role=role, **metadata))
        return dict(literal_source_sha256=digest, characters=len(body), role=role)

    original_refs = {path: literal(body, ['original_assertion', path]) for path, body in originals.items()}
    for category in ['base_source_files', 'completed_source_files']:
        common[category] = {path: literal(body, [category, path])
                            for path, body in common.get(category, {}).items()}
    scoring = common.get('scoring_and_execution', {})
    if 'code' in scoring:
        scoring['code'] = {path: literal(body, ['controller_code', path])
                           for path, body in scoring['code'].items()}
    expected = scoring.get('exported_expected_json', {})
    if isinstance(expected.get('original_tests'), list):
        original_ids = expected['original_tests']
        expected['original_tests'] = literal(json.dumps(original_ids, ensure_ascii=False, indent=1),
                                              ['complete_original_score_id_inventory'])
        expected['original_tests']['identity_count'] = len(original_ids)
    effective = common.get('effective_original_test_corrections', {})
    common['effective_original_test_corrections'] = {
        phase: {path: literal(body, ['effective_original', str(phase), path]) for path, body in files.items()}
        for phase, files in effective.items()}
    # Approval receipts and supplemental controller evidence sometimes repeat
    # precisely the same bodies. Refer to their actual identical artifact, not
    # another expanded copy, preserving metadata and every distinct body.
    by_body = {record['content']: digest for digest, record in artifacts.items()}

    def deduplicate(value):
        if isinstance(value, dict):return {k: deduplicate(v) for k, v in value.items()}
        if isinstance(value, list):return [deduplicate(v) for v in value]
        if isinstance(value, str) and len(value) > 2000 and value in by_body:
            digest = by_body[value]
            return dict(literal_source_sha256=digest, characters=len(value), identical_body_already_in_manifest=True)
        return value

    common = deduplicate(common)
    # Supplemental receipts, complete caller sources and large execution maps
    # are literal evidence too. Previously only the named source fields were
    # extracted, leaving multi-megabyte nested receipts in every shard's common
    # metadata. Preserve each full body under its exact JSON role/path instead
    # of truncating it or omitting an inconvenient controller/native record.
    def externalize(value, path):
        if isinstance(value, dict) and 'literal_source_sha256' in value:
            return value
        if isinstance(value,str):
            if len(encoded(value))<=16000:return value
            role=['common_evidence',*path]
            if any('controller' in str(part).lower() or str(part).endswith('.py') for part in path):
                role=['supplemental_controller_code',*path]
            return literal(value,role)
        if isinstance(value,dict):
            updated={key:externalize(body,path+[str(key)]) for key,body in value.items()}
        elif isinstance(value,list):
            updated=[externalize(body,path+[str(index)]) for index,body in enumerate(value)]
        else:return value
        if len(encoded(updated))>50000:
            # Pass already serialized text so a coincidental 'content' member
            # cannot move all remaining receipt fields into oversized roles.
            reference=literal(encoded(updated),['common_evidence',*path])
            reference['serialization']='complete sorted JSON with exact nested literal references'
            return reference
        return updated
    common={key:(value if key in {'original_task','public_round2'} and len(encoded(value))<=target_chars//3
        else externalize(value,[str(key)])) for key,value in common.items()}
    manifest = {digest: dict(characters=len(record['content']), roles=record['roles'])
                for digest, record in artifacts.items()}
    # Repeating thousands of source-path/digest mappings in every request can
    # leave almost no room for the actual bodies.  Every role travels with its
    # literal segment; the complete manifest is saved once in the durable plan.
    # Source inventories are also literal artifacts, so no path is discarded.
    inventories = dict(original_assertion_sources=original_refs)
    for category in ['base_source_files', 'completed_source_files',
                     'effective_original_test_corrections', 'native_test_inventory',
                     'selection_keywords']:
        if category in common:
            inventories[category] = common.pop(category)
    common['source_inventory'] = literal(inventories, ['complete_source_role_inventory'])
    manifest = {digest: dict(characters=len(record['content']), roles=record['roles'])
                for digest, record in artifacts.items()}
    common['literal_evidence_manifest_receipt'] = dict(
        source_count=len(manifest),
        sha256=hashlib.sha256(encoded(manifest).encode('utf-8')).hexdigest(),
        every_segment_carries_original_roles=True, full_manifest_retained_in_plan=True)
    common['bounded_evidence_protocol'] = dict(version=1, all_source_bytes_retained=True,
        duplicate_full_bodies_stored_once=True, canonical_and_both_effective_phases_retained=True,
        partial_segments_explicit=True, complete_nested_metadata_literals_retained=True,
        literal_reference_json_paths_are_roles=True, publication_or_acceptance_claim=False)
    fixed = len(encoded(common))
    available = target_chars - fixed - 120000
    if available < 36000:
        raise ValueError('Common audit metadata exceeds bounded prompt budget; evidence was not truncated')
    segment_limit = min(130000, available - 2000)
    overlap = min(12000, segment_limit // 4)
    units = []
    for digest, record in artifacts.items():
        text = record['content']
        # Bound serialized bytes, including escaped newlines/quotes. Dynamic
        # reductions retain contiguous coverage plus explicit overlap.
        start = 0
        while start < len(text) or (start == 0 and not text):
            end = min(len(text), start + segment_limit)
            while len(encoded(text[start:end])) > available - 16000:
                end = start + max(1, (end - start) // 2)
            unit = dict(source_sha256=digest, roles=record['roles'], content=text[start:end],
                              offset=start, end=end, total_characters=len(text),
                              complete=start == 0 and end == len(text))
            if len(encoded([unit])) > available:
                raise ValueError('Literal source role metadata exceeds bounded prompt budget; evidence was not truncated')
            units.append(unit)
            if end == len(text):break
            start = max(start + 1, end - overlap)
    shards = []
    current = []
    for unit in units:
        if current and len(encoded(current + [unit])) > available:
            shards.append(current);current=[]
        current.append(unit)
    if current:shards.append(current)
    if not shards:shards=[[]]
    identity = hashlib.sha256(encoded(dict(common=common, shards=shards)).encode('utf-8')).hexdigest()
    return common, shards, identity, manifest


def summary(review):
    result = {key: review.get(key) for key in ['verdict', 'evidence_sufficient', 'findings',
        'needed_paths', 'coverage_gaps', 'limits', 'adjudication','blocker_resolutions',
        'requirement_test_map'] if key in review}
    for key in ['assertions_reviewed']:
        if key in review:
            result[key + '_receipt'] = dict(count=len(review[key]),
                sha256=hashlib.sha256(encoded(review[key]).encode('utf-8')).hexdigest(),
                full_review_retained=True)
    return result


def resolving_evidence(blockers, final, shards, manifest):
    """Accept an adjudication only with quotations from supplied literal units."""
    resolutions={row.get('blocker_key'):row for row in final.get('blocker_resolutions',[])
                 if isinstance(row,dict)}
    unresolved=[];verified=[]
    for blocker in blockers:
        row=resolutions.get(blocker['blocker_key'],{})
        quotes=row.get('evidence',[])
        if not isinstance(quotes,list):quotes=[]
        valid=bool(row.get('resolved') is True and row.get('reason') and quotes)
        for quote in quotes:
            if not isinstance(quote,dict):
                valid=False;continue
            digest=quote.get('source_sha256');text=quote.get('quote')
            if (not isinstance(text,str) or len(text.strip())<20 or digest not in manifest
                or not any(unit['source_sha256']==digest and text in unit['content']
                           for group in shards for unit in group)):
                valid=False
        if valid:verified.append(row)
        else:unresolved.append(blocker)
    return verified,unresolved


def select_bridge_units(blockers,shards):
    """Select actual assigned sources for concrete cross-shard evidence requests."""
    text=encoded(blockers).lower()
    # Match actual original paths/basenames, not guessed repository contents.
    # Controller closure is supplied because routing is commonly distributed
    # across a native worker, adapter, trial and final score entrypoint.
    routing=any(word in text for word in ['scor','worker','grader','controller','infrastructure',
                                          'subprocess','execution','state-label','routing'])
    inventory=any(word in text for word in ['score','identit','registration','registry','inventory'])
    authority=any(word in text for word in ['requirement','original','public','specification','contract'])
    result=[];seen=set()
    for group in shards:
        for unit in group:
            selected=False
            for entry in unit['roles']:
                role=entry['role'];kind=role[0]
                if kind in {'controller_code','common_frozen_controller','current_controller_code'} and routing:selected=True
                if kind=='supplemental_controller_code' and routing:selected=True
                if kind=='common_evidence' and authority and any(part in {'original_task','public_round2'} for part in role[1:]):selected=True
                if kind=='common_evidence' and (routing or inventory):
                    # Such roles retain their complete original JSON path.
                    # Caller/source receipts and outcome inventories cannot be
                    # waived merely because they moved out of repeated common.
                    if any(any(word in str(part).lower() for word in ['scor','controller','native',
                            'execution','attestation','approval','policy','provenance','identity','inventory'])
                            for part in role[1:]):selected=True
                if kind=='complete_original_score_id_inventory' and inventory:selected=True
                for path in role[1:]:
                    lower=str(path).lower()
                    basename=lower.rsplit('/',1)[-1]
                    if len(basename)>3 and (lower in text or basename in text):selected=True
            key=(unit['source_sha256'],unit['offset'],unit['end'])
            if selected and key not in seen:result.append(unit);seen.add(key)
    return result


def resume_retained(folder,retained_prefix,common,originals,contract,model_call,save,
                    target_chars=TARGET_CHARS):
    """Reuse complete paid literal reviews, then independently bridge current code.

    Candidate requirements, assertions, inventories and original source roles
    must remain identical. Changed controller bodies are reviewed in full as
    explicit current-source updates; historical source reviews stay historical.
    """
    folder=__import__('pathlib').Path(folder)
    plan=json.loads((folder/(retained_prefix+'-plan.json')).read_text(encoding='utf8'))
    manifest=plan['literal_evidence_manifest'];shards=[];reviews=[];old_common=None
    for shard in plan['shards']:
        index=shard['index'];base=folder/'calls'/f'{retained_prefix}-review-{index:03d}'
        prompt=base.with_suffix('.prompt.txt').read_text(encoding='utf8')
        data=json.loads(prompt.split('\nDATA:\n',1)[1])
        group=data.pop('literal_evidence_shard');data.pop('shard_index');data.pop('total_shards')
        if old_common is None:old_common=data
        elif old_common!=data:raise ValueError('Retained paid shard common inputs differ')
        if [{k:v for k,v in unit.items() if k!='content'} for unit in group]!=shard['segments']:
            raise ValueError('Retained paid literal units differ from saved plan')
        first=json.loads(base.with_suffix('.json').read_text(encoding='utf8'))
        critical_base=folder/'calls'/f'{retained_prefix}-critical-{index:03d}'
        critical_data=json.loads(critical_base.with_suffix('.prompt.txt').read_text(encoding='utf8').split('\nDATA:\n',1)[1])
        if critical_data.get('literal_evidence_shard')!=group:
            raise ValueError('Retained independent critical did not read the exact same literal units')
        critical_common={key:value for key,value in critical_data.items() if key not in {
            'literal_evidence_shard','shard_index','total_shards','first_review'}}
        if critical_common!=old_common:raise ValueError('Retained independent critical common inputs differ')
        critical=json.loads(critical_base.with_suffix('.json').read_text(encoding='utf8'))
        shards.append(group);reviews.append(dict(shard_index=index,first_review=summary(first),critical=summary(critical)))
    if hashlib.sha256(encoded(dict(common=old_common,shards=shards)).encode('utf8')).hexdigest()!=plan['identity']:
        raise ValueError('Retained full literal plan identity differs')
    # Reconstruct every body with overlap verification before trusting a stored
    # digest or reusing a paid review against it.
    for digest,info in manifest.items():
        text=''
        for unit in sorted((u for group in shards for u in group if u['source_sha256']==digest),key=lambda u:u['offset']):
            overlap=max(0,len(text)-unit['offset'])
            if unit['offset']>len(text) or text[unit['offset']:unit['offset']+overlap]!=unit['content'][:overlap]:
                raise ValueError('Retained source segment coverage/overlap changed')
            text+=unit['content'][overlap:]
        if len(text)!=info['characters'] or hashlib.sha256(text.encode('utf8')).hexdigest()!=digest:
            raise ValueError('Retained literal source identity changed')
    current,_,_,current_manifest=prepare(common,originals,target_chars)
    for key in ['task_id','public_round2','original_task','generated_test_files','groups','reference_edits',
                'upstream_reclassifications','assertion_repairs','upstream_subcase_retirements']:
        if current.get(key)!=old_common.get(key):
            raise ValueError('Cannot reuse literal review after candidate changed: '+key)
    def roles(source_manifest):
        result={}
        for digest,info in source_manifest.items():
            for entry in info['roles']:
                role=tuple(entry['role'])
                if role[0] not in {'controller_code','complete_source_role_inventory'}:result[role]=digest
        return result
    if roles(manifest)!=roles(current_manifest):
        raise ValueError('Cannot reuse literal review after original/assertion/source/inventory roles changed')
    old_controllers={entry['role'][1]:digest for digest,info in manifest.items() for entry in info['roles']
                     if entry['role'][0]=='controller_code'}
    updates={path:body for path,body in common.get('scoring_and_execution',{}).get('code',{}).items()
             if hashlib.sha256(body.encode('utf8')).hexdigest()!=old_controllers.get(path)}
    current_controllers=set(common.get('scoring_and_execution',{}).get('code',{}))
    if set(old_controllers)-current_controllers:raise ValueError('A reviewed controller body disappeared')
    base_prefix=retained_prefix.rsplit('-bounded-v1-',1)[0]
    return run(folder,base_prefix,common,originals,contract,model_call,save,target_chars,
        retained_prepared=(old_common,shards,plan['identity'],manifest),
        retained_reviews=reviews,current_source_updates=updates)


def run(folder, prefix, common, originals, contract, model_call, save, target_chars=TARGET_CHARS,
        *, retained_prepared=None, retained_reviews=None,current_source_updates=None):
    if retained_prepared is None:
        common, shards, identity, manifest = prepare(common, originals, target_chars)
    else:
        common,shards,identity,manifest=copy.deepcopy(retained_prepared)
    prefix += '-bounded-v1-' + identity[:12]
    save(folder / (prefix + '-plan.json'), dict(identity=identity, target_chars=target_chars,
        literal_evidence_manifest=manifest,
        shards=[dict(index=i, segments=[{k: v for k, v in unit.items() if k != 'content'} for unit in group])
                for i, group in enumerate(shards)],
        every_literal_byte_retained=True, canonical_and_effective_assertions_covered=True))
    rules = '''
BOUNDED LITERAL EVIDENCE: This is one shard of the complete literal-source plan. All canonical,
phase-1 effective, phase-2 effective, base/completed source and actual controller bodies are retained
byte-for-byte across the declared shards. Identical bodies occur once with all original roles listed.
literal_evidence_shard is the actual source, not merely a digest; manifest references identify the other
independently reviewed shards. Review every supplied literal segment and all generated assertions in
assigned to this shard. Large generated files, complete supplemental receipts and execution mappings
also carry their exact original JSON-path roles and literal references. Those references never certify
an unseen body; the other full bodies/segments have their own mandatory independent shard reviews.
A complete:false segment explicitly discloses its exact offset/end/total and overlaps adjacent
segments. Do not claim you read other segments or waive a concrete unresolved cross-shard issue.
Do not demand duplication of another already assigned shard merely because its body is not repeated
here. Flag any concrete necessary cross-shard evidence using exact paths/roles and counterexamples.
The full original score-ID inventory is also retained literally across shards; inventory names alone
do not establish native execution or behavioral coverage. Every independent shard review and the final
cross-shard adjudication are mandatory. No source, assertion, approval or score requirement is dropped.
'''

    def checked_call(name, instruction, data):
        # Account for JSON escaping and both instruction blocks, rather than
        # assuming raw source characters equal the transmitted prompt length.
        actual=len(instruction + '\nDATA:\n' + json.dumps(data, ensure_ascii=False))
        if actual > target_chars:
            raise ValueError(f'Bounded audit payload exceeds budget: {name} ({actual} > {target_chars}); no evidence truncated')
        return model_call(folder, name, instruction, data)

    def review_one(item):
        index, group = item
        data = dict(common, literal_evidence_shard=group, shard_index=index, total_shards=len(shards))
        first = checked_call(f'{prefix}-review-{index:03d}', contract + rules, data)
        critical = checked_call(f'{prefix}-critical-{index:03d}', contract + rules + '''
You are a fresh independent critical reviewer. Reinspect every literal segment in THIS shard and all
generated assertions. Challenge the attached first review using exact public obligations and source
quotes. Independently examine canonical/effective differences when present, real controller routing,
and possible compliant alternative implementations. The first review is evidence, not authority.
Return the same schema plus adjudication. Subsequent publication/export gates remain mandatory.
''', dict(data, first_review=summary(first)))
        for label, result in [('first', first), ('critical', critical)]:
            if result.get('verdict') not in {'consistent', 'mismatch', 'needs_evidence'}:
                raise ValueError('Invalid bounded audit ' + label + ' response')
        save(folder / f'{prefix}-shard-{index:03d}.json', dict(index=index, first=first, critical=critical))
        return dict(shard_index=index, first_review=summary(first), critical=summary(critical))

    if retained_reviews is None:
        with ThreadPoolExecutor(max_workers=4) as pool:
            reviews = list(pool.map(review_one, enumerate(shards)))
    else:reviews=retained_reviews
    aggregate_rules = contract + '''
Adjudicate these independently read literal-evidence shard audits across the complete source plan.
Every source byte and both effective assertion phases were assigned and reviewed in full by an initial
and an independent critical model. Sources are not duplicated into this aggregation. Do not pretend to
read unseen code here. Reconcile findings using their literal quotes, original/public obligations and
counterexamples. Retain concrete missing evidence and actual blockers. Do not introduce new universal
coverage obligations. Return the same schema plus adjudication; no publication acceptance is implied.
For each supplied critical_blocker, also return blocker_resolutions:[{blocker_key:string,
resolved:boolean,reason:string,evidence:[{source_sha256:string,quote:string}]}]. A cross-shard request may
be resolved only by explicit reasoning from another shard's reviewed actual source. Include contiguous
literal source quotes (not a manifest, operator assurance, review opinion, or an invented snippet) and
the matching source_sha256. A concrete finding can be rejected only with the same explicit source
evidence and qualified explanation. If the source evidence is unavailable, leave it unresolved. Never
silently change needs_evidence or a mismatch into consistent. Do not require a repeated body when the
complete assigned source has already been independently reviewed and its relevant quote is supplied.
'''
    blockers=[]
    for record in reviews:
        review=record['critical']; index=record['shard_index']
        if (review.get('verdict')=='consistent' and review.get('evidence_sufficient') is True
                and not review.get('coverage_gaps') and not review.get('needed_paths')):
            continue
        for field in ['findings','coverage_gaps','needed_paths']:
            for position,value in enumerate(review.get(field,[])):
                blockers.append(dict(blocker_key=f'shard-{index}:{field}-{position}',
                                     shard_index=index,field=field,value=value))
        if (review.get('verdict')!='consistent' or review.get('evidence_sufficient') is not True) and not any(
                row['shard_index']==index for row in blockers):
            blockers.append(dict(blocker_key=f'shard-{index}:unresolved-verdict',shard_index=index,
                field='verdict',value=dict(verdict=review.get('verdict'),
                                          evidence_sufficient=review.get('evidence_sufficient'))))
    quote_shards=list(shards);quote_manifest=dict(manifest)
    update_receipt={}
    def aggregate(version,bridges=None):
        level=0;current=reviews
        while True:
            batches=[];batch=[]
            aggregation_fixed=dict(task_id=common['task_id'], public_round2=common['public_round2'],
                         original_task=common.get('original_task'),
                         critical_blockers=blockers,
                         reviewed_literal_source_role_manifest=quote_manifest,
                         all_shards_reviewed=len(reviews)==len(shards),
                         original_shard_count=len(shards), literal_plan_identity=identity)
            if bridges is not None:
                aggregation_fixed['independent_targeted_literal_bridges']=bridges
                aggregation_fixed['bridge_authority']='These contain newly and independently reread exact assigned source, with verified contiguous quotations. They are evidence, not approval; concrete defects and unsupported claims still block.'
                aggregation_fixed['current_controller_source_updates']=update_receipt
            aggregate_available=target_chars-len(encoded(aggregation_fixed))-len(aggregate_rules)-1000
            for record in current:
                if len(encoded([record])) > aggregate_available:
                    raise ValueError('A complete shard finding exceeds aggregation budget; full finding retained and not truncated')
                if batch and len(encoded(batch + [record])) > aggregate_available:
                    batches.append(batch);batch=[]
                batch.append(record)
            if batch:batches.append(batch)
            results=[]
            for index, batch in enumerate(batches):
                result=checked_call(f'{prefix}-aggregate-{version}-{level:02d}-{index:03d}', aggregate_rules,
                    dict(aggregation_fixed, shard_reviews=batch))
                if result.get('verdict') not in {'consistent', 'mismatch', 'needs_evidence'}:
                    raise ValueError('Invalid bounded audit aggregation response')
                results.append(result)
            if len(results)==1:return results[0]
            next_level=[summary(result) for result in results]
            if level>=6 or len(encoded(next_level))>=len(encoded(current)):
                raise ValueError('Bounded audit aggregation did not contract; all paid reviews retained for explicit adjudication')
            current=next_level;level+=1
    final=aggregate('v2')
    _,missing_quotes=resolving_evidence(blockers,final,quote_shards,quote_manifest)
    bridge_requests=[row for row in missing_quotes if row['field'] in {'needed_paths','coverage_gaps'}]
    # Some frozen native controllers were supplied literally in common rather
    # than in a source role. Give these same exact bytes an attributable bridge
    # unit; the historical paid plan and its identity remain unchanged.
    extra=[]
    frozen=common.get('scoring_and_execution',{}).get('actual_frozen_original_controller_bodies',{})
    for category,sources in [('common_frozen_controller',frozen),('current_controller_code',current_source_updates or {})]:
        for path,body in sources.items():
            if not isinstance(body,str):raise ValueError('Targeted controller source update lacks literal body')
            digest=hashlib.sha256(body.encode('utf8')).hexdigest()
            if category=='current_controller_code':
                update_receipt[path]=dict(current_source_sha256=digest,
                    historical_sources=[d for d,info in manifest.items() if any(
                        role['role']==['controller_code',path] for role in info['roles'])],
                    complete_current_body_independently_reviewed_by_bridge=True)
            if digest in quote_manifest:continue
            roles=[dict(role=[category,path])]
            quote_manifest[digest]=dict(characters=len(body),roles=roles)
            for start in range(0,max(1,len(body)),118000):
                end=min(len(body),start+130000)
                extra.append(dict(source_sha256=digest,roles=roles,content=body[start:end],
                    offset=start,end=end,total_characters=len(body),complete=start==0 and end==len(body)))
    if extra:quote_shards.append(extra)
    units=select_bridge_units(bridge_requests,quote_shards)
    # A changed controller body must receive a complete independent review,
    # even when a prior blocker did not mention its filename.
    for unit in extra:
        if any(role['role'][0]=='current_controller_code' for role in unit['roles']) and unit not in units:
            units.append(unit)
    if units:
        bridge_rules=contract+rules+'''
TARGETED LITERAL BRIDGE: The complete initial and independent shard reviews were paid and retained.
Their aggregation could not close specific cross-shard questions because the summaries did not carry
enough actual source quotations. You are independently reading the attached exact assigned literal
units specifically for these concrete blockers. Do not repeat a whole general audit or certify absent
code. For each question that these units actually answer, return blocker_resolutions with exact
blocker_key, resolved, qualified reason and evidence [{source_sha256,quote}]. Quote contiguous actual
source, including enough native registration, assertion or routing context to support the conclusion.
Keep a true defect or unsupported requirement unresolved. Partial facts may be quoted even when the
whole blocker remains unresolved; final cross-unit adjudication combines the independently read facts.
Do not claim another missing excerpt is absent from the full plan. Return the normal review schema,
including any actual findings and needed_paths, plus blocker_resolutions. Every quoted byte is checked.
'''
        fixed=dict(common,critical_blockers=bridge_requests,previous_aggregate=summary(final),
                   current_controller_source_updates=update_receipt)
        available=target_chars-len(bridge_rules)-len(encoded(fixed))-35000
        groups=[];group=[]
        for unit in units:
            if len(encoded([unit]))>available:
                raise ValueError('Targeted literal bridge source exceeds prompt budget; retained without truncation')
            if group and len(encoded(group+[unit]))>available:groups.append(group);group=[]
            group.append(unit)
        if group:groups.append(group)
        bridge_identity=hashlib.sha256(encoded(dict(requests=bridge_requests,groups=groups)).encode()).hexdigest()[:12]
        def bridge_one(item):
            index,group=item
            data=dict(fixed,literal_evidence_shard=group,bridge_index=index,bridge_count=len(groups))
            base=f'{prefix}-bridge-v1-{bridge_identity}'
            first=checked_call(f'{base}-review-{index:03d}',bridge_rules,data)
            critical=checked_call(f'{base}-critical-{index:03d}',bridge_rules+'''
You are the independent critical reader of this targeted bridge. Read these actual literal units again.
Challenge every first-review bridge, quotation and claimed resolution. Retain precise verified partial
facts that the next cross-unit adjudication can combine; do not grant acceptance or waive real defects.
''',dict(data,first_review=summary(first)))
            for review in [first,critical]:
                if review.get('verdict') not in {'consistent','mismatch','needs_evidence'}:
                    raise ValueError('Invalid targeted literal bridge response')
            verified_quotes=[];invalid=[]
            for row in critical.get('blocker_resolutions',[]):
                for quote in row.get('evidence',[]):
                    digest=quote.get('source_sha256');literal=quote.get('quote')
                    if (isinstance(literal,str) and len(literal.strip())>=20 and any(
                        unit['source_sha256']==digest and literal in unit['content'] for unit in group)):
                        verified_quotes.append(dict(blocker_key=row.get('blocker_key'),**quote))
                    else:invalid.append(dict(blocker_key=row.get('blocker_key'),evidence=quote))
            record=dict(bridge_index=index,first=first,critical=critical,
                mechanically_verified_literal_quotes=verified_quotes,invalid_quotation_evidence=invalid,
                exact_assigned_unit_identities=[{k:v for k,v in unit.items() if k!='content'} for unit in group])
            save(folder/f'{base}-{index:03d}.json',record)
            # Invalid supplied claims are visible rather than silently repaired.
            return dict(bridge_index=index,critical=summary(critical),
                mechanically_verified_literal_quotes=verified_quotes,invalid_quotation_evidence=invalid)
        with ThreadPoolExecutor(max_workers=4) as pool:
            bridges=list(pool.map(bridge_one,enumerate(groups)))
        for record in bridges:
            critical=record['critical'];index=record['bridge_index']
            for field in ['findings','coverage_gaps','needed_paths']:
                for position,value in enumerate(critical.get(field,[])):
                    blockers.append(dict(blocker_key=f'bridge-{index}:{field}-{position}',
                        shard_index=None,bridge_index=index,field=field,value=value))
            if critical.get('verdict')!='consistent' and not any(
                    row.get('bridge_index')==index for row in blockers):
                blockers.append(dict(blocker_key=f'bridge-{index}:unresolved-verdict',shard_index=None,
                    bridge_index=index,field='verdict',value=critical.get('verdict')))
        save(folder/f'{prefix}-targeted-bridge-v1-{bridge_identity}.json',dict(
            original_paid_shards_retained=True,bridge_requests=bridge_requests,bridges=bridges))
        final=aggregate('v3-'+bridge_identity,bridges)
    # A cross-shard gap is allowed to close after explicit adjudication, while
    # a bare consistent verdict never silently waives a concrete blocker.
    # Bind every resolving quotation to the actual already-reviewed literal.
    verified,unresolved=resolving_evidence(blockers,final,quote_shards,quote_manifest)
    if unresolved and final.get('verdict')=='consistent':
        unresolved_shards={row['shard_index'] for row in unresolved}
        blocked=[record['critical'] for record in reviews if record['shard_index'] in unresolved_shards]
        blocked += [record['critical'] for record in locals().get('bridges',[]) if any(
            row.get('bridge_index')==record['bridge_index'] for row in unresolved if 'bridge_index' in row)]
        final=dict(final,verdict='mismatch' if any(r.get('verdict')=='mismatch' for r in blocked) else 'needs_evidence',
            evidence_sufficient=False, findings=final.get('findings',[])+[f for r in blocked for f in r.get('findings',[])],
            coverage_gaps=final.get('coverage_gaps',[])+[g for r in blocked for g in r.get('coverage_gaps',[])],
            needed_paths=final.get('needed_paths',[])+[p for r in blocked for p in r.get('needed_paths',[])])
    final['cross_shard_adjudication_evidence']=dict(
        all_blockers_explicitly_resolved=not unresolved,
        verified_resolutions=verified,unresolved_blockers=unresolved,
        actual_reviewed_literal_quotes_required=True)
    return dict(final,audit_protocol_version=3,original_assertion_shards=len(shards),
                critical_assertion_shards=len(shards),literal_native_sources_provided_to_critical=True,
                bounded_literal_plan_identity=identity,all_literal_source_bytes_retained=True)
