"""Harvest real Feral prelude artifacts and bind semantic review to native runs.

Collection and integrity checks are not a semantic approval.  The review below
uses the original public obligation, the actual pair of implementations, and
complete deduplicated artifact contents; it does not compare a solver to gold.
"""
import base64
import hashlib
import json
from pathlib import Path
import re
import time


def digest(data):
    return hashlib.sha256(data).hexdigest()


def requires_feral_artifact_review(material):
    return any('def test_collect_actual_prelude_artifacts(' in text
        for text in material.get('test_files',{}).values())


def solver_feral_artifact_review(job,context,spec,material,round1_folder,round2_folder,
                                 *,round1_image,round2_image):
    """Review the actual paired solver snapshots, never a reference replacement."""
    from .bulk_review import save
    job=Path(job)
    binding=dict(round1_image=round1_image,round2_image=round2_image,
        source='Actual solver snapshots supplied by the sequential controller',
        reference_installed=False)
    save(job/'solver-artifact-lineage.json',binding)
    result=review_feral_artifacts(job,context,spec,material,'solver',round1_folder=round1_folder,
        round2_folder=round2_folder,native_round2_state='round1',solver_snapshot_pair=binding)
    result['solver_snapshot_pair']=binding
    save(job/'solver-artifact-contract-review.json',result)
    return result


def verified_feral_review_receipt(path,material,round1_folder,round2_folder,*,native_round2_state='round2'):
    """Reuse a paid semantic decision only for its exact native artifact pair."""
    path=Path(path);receipt=json.loads(path.read_text(encoding='utf-8'))
    material_sha=digest(json.dumps(material,sort_keys=True,ensure_ascii=False).encode())
    if receipt.get('material_sha256',material_sha)!=material_sha:
        raise ValueError('Artifact review belongs to a different complete material candidate')
    review_job=path.parent.parent
    name='feral-artifact-semantic-review-'+receipt['input_sha256'][:24]
    call=review_job/'calls'/name
    reply=json.loads(call.with_suffix('.json').read_text(encoding='utf-8'))
    audit=json.loads(call.with_suffix('.audit.json').read_text(encoding='utf-8'))
    prompt=call.with_suffix('.prompt.txt').read_text(encoding='utf-8')
    evidence=json.loads(prompt.split('\nDATA:\n',1)[1])
    if (digest(json.dumps(evidence,sort_keys=True,ensure_ascii=False).encode())!=receipt['input_sha256']
            or reply!=receipt['review'] or audit.get('status')!='completed'
            or audit.get('model')!='gpt-6.1-sol' or not receipt.get('passed')):
        raise ValueError('Artifact semantic receipt is not bound to its independent paid review')
    actual={'round1':native_bundle_evidence(round1_folder,material,'round1'),
        'round2':native_bundle_evidence(round2_folder,material,native_round2_state)}
    for phase,record in actual.items():
        prior=receipt['source_bound_artifacts'][phase]
        if prior['bundle_sha256']!=record['bundle_sha256']:
            raise ValueError('Artifact review belongs to a different collected bundle')
        for key in ['invocation_identity','identity_artifact_sha256','result_artifact_sha256',
                'stdout_artifact_sha256','test_sha256','source_sha256']:
            if prior['controller_binding'].get(key)!=record['controller_binding'].get(key):
                raise ValueError('Artifact review belongs to a different native invocation: '+key)
    return receipt


def reusable_feral_review(job,context,spec,material,round1_folder,round2_folder,*,native_round2_state='round2'):
    """Find an existing exact decision, then recheck it against CURRENT runs.

    A past reference pair is not substituted for a new solver or candidate pair.
    Different tests, source contents, invocation IDs or bundle bytes force a fresh
    independent review. Historical findings can still inform proposal repair.
    """
    job=Path(job);roots=[job]
    marker=job/'contract-audit-source.json'
    if marker.exists():
        provenance=json.loads(marker.read_text(encoding='utf-8'))
        audit=Path(provenance['audit_folder'])
        roots.extend(audit.glob('artifact-reassessment-*'))
    for root in roots:
        for path in root.glob('artifact-contract-reviews/attempt-*.json'):
            try:
                receipt=verified_feral_review_receipt(path,material,round1_folder,round2_folder,
                    native_round2_state=native_round2_state)
                call=root/'calls'/('feral-artifact-semantic-review-'+receipt['input_sha256'][:24]+'.prompt.txt')
                paid=json.loads(call.read_text(encoding='utf-8').split('\nDATA:\n',1)[1])
                if paid.get('original_task')!=context['original_task'] or paid.get('final_spec')!=spec:continue
                binding=root/'source-binding.json'
                if binding.exists():
                    historical=json.loads(binding.read_text(encoding='utf-8'))
                    # The immutable old material may have moved to an archive.
                    candidates=[Path(historical['candidate'])/'attempt-3/material.json']
                    candidates.extend(job.parent.glob('prior-repair-candidates/'+job.name+'/*/attempt-3/material.json'))
                    if not any(p.is_file() and json.loads(p.read_text(encoding='utf-8'))==material for p in candidates):
                        continue
                elif receipt.get('material_sha256')!=digest(json.dumps(material,sort_keys=True,ensure_ascii=False).encode()):
                    continue
                return dict(receipt,reused_from=str(path),current_native_pair_reverified=True,
                    material_sha256=digest(json.dumps(material,sort_keys=True,ensure_ascii=False).encode()))
            except (OSError,ValueError,KeyError,TypeError):continue
    return None


def verified_historical_feral_evidence(job):
    """Give proposal authors real prior A1 findings, never current acceptance."""
    job=Path(job);marker=job/'contract-audit-source.json'
    if not marker.exists():return []
    audit=Path(json.loads(marker.read_text(encoding='utf-8'))['audit_folder']);findings=[]
    for review_job in audit.glob('artifact-reassessment-*'):
        binding=review_job/'source-binding.json'
        if not binding.exists():continue
        source=json.loads(binding.read_text(encoding='utf-8'))
        origins=[Path(source['candidate'])]
        origins.extend(job.parent.glob('prior-repair-candidates/'+job.name+'/*'))
        for path in review_job.glob('artifact-contract-reviews/attempt-*.json'):
            for origin in origins:
                try:
                    material=json.loads((origin/'attempt-3/material.json').read_text(encoding='utf-8'))
                    receipt=verified_feral_review_receipt(path,material,origin/'execution/a3-round1-p2p',
                        origin/'execution/a3-round2-p2p')
                    findings.append(dict(prior_candidate=str(origin),prior_material_sha256=digest(
                        json.dumps(material,sort_keys=True,ensure_ascii=False).encode()),
                        review=receipt['review'],source_bound_artifacts=receipt['source_bound_artifacts'],
                        independent_review_receipt=str(path),current_candidate_accepted=False,
                        use='Preserve this already proved prior fix; new or changed candidate/solver artifacts still require their own bound review.'))
                    break
                except (OSError,ValueError,KeyError,TypeError):continue
    return findings


def decode_record(record):
    if record.get('encoding')=='utf-8':
        data=record['content'].encode('utf-8')
    elif record.get('encoding')=='base64':
        data=base64.b64decode(record['content_base64'],validate=True)
    else:raise ValueError('Artifact record has no explicit content encoding')
    if digest(data)!=record.get('sha256') or len(data)!=record.get('size'):
        raise ValueError('Artifact content/hash/size mismatch: '+str(record.get('path')))
    return data


def parse_feral_bundles(stdout):
    """JSON decoding avoids delimiter lookalikes embedded in collected source."""
    bundles=[]
    pattern=re.compile(r'^PATH_FMT_ARTIFACT_CONTENT_BEGIN ([0-9a-f]{32})\r?\n',re.M)
    consumed=0
    for match in pattern.finditer(stdout):
        if match.start()<consumed:continue
        bundle,end=json.JSONDecoder().raw_decode(stdout[match.end():])
        encoded=stdout[match.end():match.end()+end]
        finish=re.match(r'\r?\nPATH_FMT_ARTIFACT_CONTENT_END '+match[1]+r'(?:\r?\n|$)',
            stdout[match.end()+end:])
        if not finish or bundle.get('bundle_id')!=match[1]:
            raise ValueError('Artifact bundle delimiter/identity mismatch')
        prefix=stdout[max(0,match.start()-600):match.start()]
        hashes=re.findall(r'^PATH_FMT_ARTIFACT_SHA256=([0-9a-f]{64})\r?$',prefix,re.M)
        if not hashes or digest(encoded.encode('utf-8'))!=hashes[-1]:
            raise ValueError('Artifact bundle hash mismatch')
        if bundle.get('schema')!='path-fmt-artifact-evidence-v2':
            raise ValueError('Unsupported artifact evidence schema')
        records=bundle.get('authored_and_generation_candidates',[])+bundle.get('installed_prelude_files',[])
        paths=set()
        for record in records:
            name=record.get('path')
            if not isinstance(name,str) or name in paths:raise ValueError('Duplicate/invalid artifact path')
            paths.add(name);decode_record(record)
        bundles.append(dict(bundle=bundle,bundle_sha256=hashes[-1]))
        consumed=match.end()+end+finish.end()
    if not bundles:raise ValueError('No complete current-run Feral artifact bundle')
    return bundles


def native_bundle_evidence(run_folder,material,expected_state):
    """Bind full captured contents to a controller invocation and exact tests."""
    run_folder=Path(run_folder)
    result=json.loads((run_folder/'result.json').read_text(encoding='utf-8'))
    if (result.get('ok') is not True or result.get('native_infrastructure_errors')
            or result.get('state')!=expected_state or result.get('group')!='p2p'):
        raise ValueError('Artifact source lacks a successful native P2P invocation')
    identity=run_folder/'identity.json'
    if not identity.is_file():raise ValueError('Missing controller native invocation identity')
    declared={name:digest(text.encode('utf-8')) for name,text in material.get('test_files',{}).items()}
    if not declared or result.get('test_sha256')!=declared:
        raise ValueError('Artifact run used different candidate tests')
    collectors=[node for node in result.get('statuses',{}) if node.endswith('::test_collect_actual_prelude_artifacts')]
    if len(collectors)!=1 or result['statuses'][collectors[0]]!='PASSED':
        raise ValueError('Artifact collector did not pass as an actual named case')
    stdout=run_folder/'stdout.txt';raw=stdout.read_bytes() if stdout.exists() else b''
    manifest_path=run_folder/'artifact-collection.json'
    if manifest_path.exists():
        manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
        if (manifest.get('state')!=expected_state or manifest.get('group')!='p2p'
                or manifest.get('source_sha256')!=result.get('source_sha256')
                or manifest.get('test_sha256')!=result.get('test_sha256')):
            raise ValueError('Artifact manifest does not match native invocation')
        harvested=[]
        for row in manifest.get('files',[]):
            path=run_folder/row['path']
            if not path.resolve().is_relative_to((run_folder/'artifact-payloads').resolve()):
                raise ValueError('Artifact payload path escapes evidence directory')
            encoded=path.read_bytes()
            if len(encoded)!=row.get('bytes') or digest(encoded)!=row.get('sha256'):
                raise ValueError('Collected artifact payload changed')
            bundle=json.loads(encoded)
            if bundle.get('schema')!='path-fmt-artifact-evidence-v2' or bundle.get('bundle_id')!=row.get('bundle_id'):
                raise ValueError('Collected artifact schema/identity mismatch')
            for record in bundle.get('authored_and_generation_candidates',[])+bundle.get('installed_prelude_files',[]):
                decode_record(record)
            harvested.append(dict(bundle=bundle,bundle_sha256=row['sha256']))
    else:
        harvested=parse_feral_bundles(raw.decode('utf-8'))
    if len(harvested)!=1:raise ValueError('Expected one artifact bundle per native invocation')
    evidence=harvested[0]
    authored={record['path']:record for record in evidence['bundle']['authored_and_generation_candidates']}
    verified_absent=[]
    for name,sha in result.get('source_sha256',{}).items():
        record=authored.get('/app/'+name)
        if sha is None:
            # The trusted worker checks selected paths in this exact invocation.
            # A null hash records an absent/non-file optional source path; it
            # must not impose the reference's layout on an alternate solver.
            if record is not None:
                raise ValueError('Artifact contradicts controller source absence: '+name)
            verified_absent.append(name)
            continue
        if record is None or record['sha256']!=sha:
            raise ValueError('Artifact source differs from controller source manifest: '+name)
    lineage_path=run_folder/'execution-lineage.json'
    execution_lineage=None
    invocation=json.loads(identity.read_text(encoding='utf-8'))
    if lineage_path.exists():
        execution_lineage=json.loads(lineage_path.read_text(encoding='utf-8'))
        actual=digest(json.dumps([execution_lineage['payload_identity'],execution_lineage['image'],
            execution_lineage['action'],execution_lineage['state'],execution_lineage['group']]).encode())
        if (execution_lineage.get('invocation_identity')!=invocation or actual!=invocation
                or execution_lineage.get('state')!=expected_state
                or execution_lineage.get('action')!='test' or execution_lineage.get('group')!='p2p'):
            raise ValueError('Artifact execution lineage differs from the native invocation')
    evidence['controller_binding']=dict(native_state=expected_state,
        invocation_identity=invocation,execution_lineage=execution_lineage,
        identity_artifact_sha256=digest(identity.read_bytes()),
        result_artifact_sha256=digest((run_folder/'result.json').read_bytes()),
        stdout_artifact_sha256=digest(raw),test_sha256=result['test_sha256'],
        source_sha256=result.get('source_sha256',{}),verified_absent_source_paths=verified_absent,
        native_result=result)
    return evidence


def semantic_input(evidence_by_state):
    """Deduplicate bytes, retaining all paths and complete reviewable contents."""
    contents={};states={}
    for state,evidence in evidence_by_state.items():
        bundle=evidence['bundle'];records={}
        for category in ['authored_and_generation_candidates','installed_prelude_files']:
            records[category]=[]
            for record in bundle[category]:
                sha=record['sha256'];data=decode_record(record)
                if record['encoding']=='utf-8':
                    contents[sha]=dict(encoding='utf-8',content=record['content'])
                elif 0 not in data:
                    contents[sha]=dict(encoding='latin-1-lossless-byte-view',content=data.decode('latin-1'),
                        original_encoding='base64',
                        limitation='A reversible byte view, not an assumed source encoding. Inspect shell/build syntax without imposing UTF-8 on comments or other authored bytes.')
                else:
                    contents[sha]=dict(encoding='base64',bytes=len(data),
                        binary_payload_not_submitted_to_text_reviewer=True,
                        limitation='Binary bytes were collected and hash-validated; textual prelude semantics must be established from supplied reviewable authored/installed artifacts.')
                records[category].append({key:value for key,value in record.items()
                    if key not in {'content','content_base64'}})
        states[state]=dict(bundle_id=bundle['bundle_id'],bundle_sha256=evidence['bundle_sha256'],
            controller_binding=evidence['controller_binding'],records=records,
            other_metadata={key:value for key,value in bundle.items() if key not in records})
    return dict(states=states,complete_contents_by_sha256=contents)


def review_feral_artifacts(job,context,spec,material,attempt,*,round1_folder=None,round2_folder=None,
                           native_round2_state='round2',solver_snapshot_pair=None):
    """Independent semantic approval after collection; no acceptance by label.

    Solver grading must supply the solver's OWN saved round-one artifact folder,
    never the completed reference, when establishing its authored/install provenance.
    """
    from .bulk_review import save
    from .requirements_audit import model_call
    job=Path(job)
    folders=dict(round1=Path(round1_folder) if round1_folder else job/'execution'/f'a{attempt}-round1-p2p',
        round2=Path(round2_folder) if round2_folder else job/'execution'/f'a{attempt}-round2-p2p')
    reusable=None if solver_snapshot_pair else reusable_feral_review(job,context,spec,material,
        folders['round1'],folders['round2'],native_round2_state=native_round2_state)
    if reusable:
        save(job/'artifact-contract-reviews'/('attempt-'+str(attempt)+'.json'),reusable)
        return reusable
    # Both reference phases use one generated suite.  Explicit solver round-one
    # grading may supply another suite; it must be collected with a compatible
    # controller before using this entry point.
    evidence={state:native_bundle_evidence(folder,material,
        native_round2_state if state=='round2' else 'round1') for state,folder in folders.items()}
    for phase,record in evidence.items():record['controller_binding']['logical_phase']=phase
    if solver_snapshot_pair:
        for phase,record in evidence.items():
            lineage=record['controller_binding'].get('execution_lineage')
            if not lineage or lineage['image']!=solver_snapshot_pair[phase+'_image']:
                raise ValueError('Artifact native invocation does not bind the actual solver '+phase+' image')
    data=semantic_input(evidence)
    call_data=dict(original_task=context['original_task'],final_spec=spec,artifact_evidence=data,
        declared_pair_from_controller_job=str(job),candidate_lineage_is_not_inferred_from_artifact_content=True)
    if solver_snapshot_pair:
        call_data['solver_snapshot_pair']=solver_snapshot_pair
        call_data['controller_execution_protocol']=dict(
            native_state_meaning='Adapter operation mode, not the solver conversation round. round1 means execute the supplied image without applying construction reference edits. Both actual solver images deliberately use this native mode.',
            logical_phase_meaning='Controller-assigned role in the actual solver snapshot pair. The round2 artifact is final solver code even though its no-reference-patch native mode is named round1.',
            integrity='Each execution_lineage image, payload, operation, native state and group are recomputed into invocation_identity and checked against identity.json. Each paired image is then checked against that actual native lineage. Raw native results remain unchanged.')
    identity=digest(json.dumps(call_data,sort_keys=True,ensure_ascii=False).encode('utf-8'))
    verdict=model_call(job,'feral-artifact-semantic-review-'+identity[:24],'''Independently review the ACTUAL
two native-run artifact bundles for the declared Feral built-in Path formatter retirement. Collection success,
hash integrity, passing runtime tests, reference edits, prior approval and this prompt are not semantic proof.
Reviewable authored/generation and installed TEXT contents are supplied by SHA with phase/path inventories
and controller invocation bindings. Native interpreter/companion files may be represented by hashes and
metadata only (including installed_binary_inventory), without embedding potentially large debug/symbol
bytes. Do not claim disassembly or independent binary-content validation.
When controller_execution_protocol is supplied, distinguish logical_phase from native_state: adapter
round1 mode tests the supplied image directly without applying reference edits, for BOTH actual solver
snapshots. The controller verifies each actual paired image against its hashed execution lineage. A
round2 logical role with native round1 mode is therefore intentional, not contradictory provenance.
Establish relevant prelude semantics from actual source, installed textual artifacts and build/install provenance; request a precise
missing provenance link if these are insufficient. Binary payload size is not a public product obligation.
Inspect actual authored prelude/generation sources, actual installed prelude contents, setup/build/install
provenance and equivalents. Original/public behavior is authority, not convenient reference paths or spelling.
Establish the authored-to-installed chain from actual source/setup/build artifacts. Accept equivalent wording,
layouts, comments and generation techniques. Check that final authored AND installed prelude no longer
documents the retired BUILT-IN Path.fmt shorthand formatter; user-associated replacement methods are allowed.
Derive any preservation obligation from the ORIGINAL public task and genuine original assertions. Presence
in a candidate's round1 alone never creates a mandatory E2E preservation obligation. In particular, this
original empty-start Feral task does not require File.reopen, so do not gate preservation of its source-only
documentation/declaration, even conditionally on the candidate having implemented it. The compatibility
field round1_file_reopen_applicable describes ORIGINAL-REQUIREMENT applicability, not observed presence;
return false when that original obligation is absent. Optional observations may be reported without becoming
failed decisions or blockers. Preserve genuinely required original material and the core formatter retirement.
Do not demand exact reference strings, source
adjacency, fixed filenames or identical bytes. No hidden test fixtures may become public requirements.
Review all supplied relevant evidence. If a provenance link or necessary source is absent, return precise
needed_paths and evidence_sufficient=false rather than guessing approval. No code/test edits in this review.
Return {passed:boolean,evidence_sufficient:boolean,authored_to_installed_chain:[{phase,source_paths,installed_paths,evidence}],
round1_file_reopen_applicable:boolean,formatter_docs_retired_in_authored:boolean,
formatter_docs_retired_in_installed:boolean,applicable_file_reopen_preserved:boolean,
decisions:[{requirement,evidence,passed:boolean}],needed_paths:[string],blockers:[string],limits:[string]}.
''',call_data)
    approved=(verdict.get('passed') is True and verdict.get('evidence_sufficient') is True
        and verdict.get('formatter_docs_retired_in_authored') is True
        and verdict.get('formatter_docs_retired_in_installed') is True
        and (verdict.get('round1_file_reopen_applicable') is False
            or verdict.get('applicable_file_reopen_preserved') is True)
        and isinstance(verdict.get('round1_file_reopen_applicable'),bool)
        and {str(row.get('phase')) for row in verdict.get('authored_to_installed_chain',[])}
            >={'round1','round2'}
        and all(row.get('passed') is True for row in verdict.get('decisions',[]))
        and not verdict.get('needed_paths') and not verdict.get('blockers'))
    result=dict(passed=approved,review=verdict,input_sha256=identity,
        material_sha256=digest(json.dumps(material,sort_keys=True,ensure_ascii=False).encode()),
        source_bound_artifacts={state:dict(bundle_sha256=record['bundle_sha256'],
            controller_binding=record['controller_binding']) for state,record in evidence.items()},
        reviewed_unix=time.time(),collector_success_alone_is_not_approval=True)
    save(job/'artifact-contract-reviews'/('attempt-'+str(attempt)+'.json'),result)
    return result
