"""Independent approval and source checks for versioned evaluator corrections."""
import hashlib
import difflib
import json
import time
from pathlib import Path

from .e2e_worker import (assertion_policy_hash,corrected_assertion_files,
    embedded_assertion_projection,embedded_rust_unit)


class AssertionRepairRejected(ValueError):
    pass


def embedded_unit_approval(selected,repairs,*,round_revision_authority=None):
    # Existing controllers may have loaded an older worker before this helper
    # was introduced. Keep the exact same checks without a new eager import.
    from . import e2e_worker
    implementation=getattr(e2e_worker,'embedded_assertion_units',None)
    if callable(implementation):
        return implementation(selected,repairs,round_revision_authority=round_revision_authority)
    projected=[repair for repair in repairs if embedded_assertion_projection(repair)]
    if not projected:return {}
    effective={str(phase):corrected_assertion_files(selected,repairs,phase,
        round_revision_authority=round_revision_authority) for phase in [1,2]}
    units={}
    for repair in projected:
        key=(repair['root'],repair['path']);name='/'.join(key)
        if name in units:raise ValueError('Duplicate embedded assertion projection')
        _,_,canonical=embedded_rust_unit(selected[key],repair)
        units[name]=dict(projection=repair['projection'],canonical_unit=canonical,
            canonical_unit_sha256=hashlib.sha256(canonical.encode()).hexdigest(),effective_units={})
        for phase in [1,2]:
            _,_,unit=embedded_rust_unit(effective[str(phase)][key],repair)
            units[name]['effective_units'][str(phase)]=dict(content=unit,sha256=hashlib.sha256(unit.encode()).hexdigest())
    return units


def validate_portable_assertion_approval(material, receipt, kind):
    """Verify a trusted release receipt without construction paths or model calls."""
    repairs=(material or {}).get('assertion_repairs',[])
    if kind not in {'e2e','deepswe','sweeper'} or not repairs or not isinstance(receipt,dict):
        raise AssertionRepairRejected('Portable correction approval has no supported exact policy')
    revised = receipt.get('format') == 'sweflip.round-revision-assertion-approval.v1'
    if revised:
        from .round_revision_assertions import verify_revision_receipt
        try:
            verify_revision_receipt(material, receipt)
        except (ValueError, KeyError, TypeError) as error:
            raise AssertionRepairRejected(str(error)) from error
    if (receipt.get('passed') is not True or receipt.get('source_files_verified') is not True
            or receipt.get('policy_sha256')!=assertion_policy_hash(repairs)
            or (receipt.get('original_artifacts_preserved') if revised else receipt.get('original_task_and_start_image_unchanged')) is not True
            or receipt.get('corrected_evaluation_is_versioned') is not True):
        raise AssertionRepairRejected('Portable correction approval does not match the exact policy')
    root='official_tests' if kind in {'e2e','sweeper'} else 'app'
    keys={r.get('root','')+'/'+r.get('path','') for r in repairs}
    canonical=receipt.get('canonical_test_files')
    if (not isinstance(canonical,dict) or set(canonical)!=keys
            or any(not isinstance(body,str) for body in canonical.values())
            or any(r.get('root')!=root for r in repairs)):
        raise AssertionRepairRejected('Portable approval lacks complete canonical target files')
    digests={key:hashlib.sha256(body.encode()).hexdigest() for key,body in canonical.items()}
    if receipt.get('canonical_source_sha256')!=digests:
        raise AssertionRepairRejected('Portable approval canonical source digest mismatch')
    selected={(root,key[len(root)+1:]):body for key,body in canonical.items()}
    try:
        effective={str(phase):{a+'/'+b:hashlib.sha256(body.encode()).hexdigest()
            for (a,b),body in corrected_assertion_files(selected,repairs,phase,
                round_revision_authority=receipt.get('round_revision_authority')).items()}
            for phase in [1,2]}
    except (ValueError,SyntaxError,KeyError,TypeError) as error:
        raise AssertionRepairRejected('Portable exact correction failed: '+str(error)) from error
    if receipt.get('effective_source_sha256')!=effective:
        raise AssertionRepairRejected('Portable approval effective phase source digest mismatch')
    units=embedded_unit_approval(selected,repairs,
        round_revision_authority=receipt.get('round_revision_authority'))
    if units and receipt.get('embedded_unit_approval')!=units:
        raise AssertionRepairRejected('Portable approval embedded unit phase binding mismatch')
    if kind=='sweeper':
        from .sweeper_workflow_corrections import check_workflow_copies
        check_workflow_copies(canonical.get('official_tests/workflows.yaml'),repairs,
            round_revision_authority=receipt.get('round_revision_authority'))
    review=receipt.get('review',{});decisions=review.get('repairs',[])
    ids=[r.get('id') for r in repairs]
    if (review.get('passed') is not True or review.get('blockers')
            or not isinstance(decisions,list) or len(decisions)!=len(ids)
            or len(set(ids))!=len(ids) or {r.get('id') for r in decisions}!=set(ids)
            or any(r.get('approved') is not True or not r.get('retained_assertions_checked')
                for r in decisions)):
        raise AssertionRepairRejected('Portable approval lacks independent approval for every correction')
    return receipt


def bind_exported_assertion_approval(remote,package,material):
    """Bind the trusted evaluator's separate receipt to its packaged request."""
    if not (material or {}).get('assertion_repairs'):
        return
    path=Path(package)/'assertion-repair-approval.json'
    try:
        receipt=json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError) as error:
        raise AssertionRepairRejected('Exported evaluator is missing its approval receipt') from error
    if remote.request.get('assertion_repair_approval')!=receipt:
        raise AssertionRepairRejected('Exported request and separate approval receipt differ')
    validate_portable_assertion_approval(material,receipt,remote.row['kind'])
    if receipt.get('round_revision_authority'):
        from .round_revision import plan_digest
        plan_path=Path(package)/'round-plan.json'
        spec_path=Path(package)/'spec.json'
        if not plan_path.exists() or not spec_path.exists():
            raise AssertionRepairRejected('Revised export lacks bound plan and phase-two contract')
        plan=json.loads(plan_path.read_text(encoding='utf-8'))
        spec=json.loads(spec_path.read_text(encoding='utf-8'))
        authority=receipt['round_revision_authority']
        if (plan_digest(plan)!=authority['plan_sha256']
                or spec!=authority['phase_prompts']['2']):
            raise AssertionRepairRejected('Exported round plan or phase-two contract changed after approval')
        remote.request['round_revision_assertion_authority_sha256']=assertion_policy_hash(authority)
    remote.assertion_repair_release_receipt=receipt


def configure_assertion_repairs(remote,material):
    repairs=(material or {}).get('assertion_repairs',[])
    if not repairs:
        remote.request.pop('assertion_repair_approval',None)
        remote.request.pop('round_revision_assertion_authority_sha256',None)
        return
    if (Path(remote.job)/'round-plan.json').exists():
        from .round_revision_assertions import configure_revision_assertions
        try:
            configure_revision_assertions(remote,material)
        except AssertionRepairRejected:
            raise
        except (ValueError, KeyError, TypeError) as error:
            raise AssertionRepairRejected(str(error)) from error
        return
    identity=assertion_policy_hash(repairs)
    existing=remote.request.get('assertion_repair_approval',{})
    marker=remote.job/'contract-audit-source.json'
    if not marker.exists():
        trusted=getattr(remote,'assertion_repair_release_receipt',None)
        if trusted is None or trusted!=existing:
            raise AssertionRepairRejected('New assertion corrections require the explicit post-71 audit provenance or a matching trusted release receipt')
        validate_portable_assertion_approval(material,trusted,remote.row['kind'])
        from .bulk_review import save
        save(remote.job/'assertion-repair-approval.json',trusted)
        return
    from .requirements_audit import installed_native_evidence,model_call,read
    from .bulk_review import save,supplemental_contract_evidence
    folder=Path(read(marker)['audit_folder'])
    if remote.row['kind'] not in {'e2e','deepswe','sweeper'}:
        raise AssertionRepairRejected('This adapter does not support assertion-source corrections')
    root='official_tests' if remote.row['kind'] in {'e2e','sweeper'} else 'app'
    if remote.row['kind']=='sweeper':
        from .sweeper_workflow_corrections import check_workflow_copies
        canonical=remote.row['source_row']['workflows']
        check_workflow_copies(canonical,repairs)
        files={(root,'workflows.yaml'):canonical}
    else:
        native=installed_native_evidence(folder)
        files={(root,n):t for n,t in native['selected'].items()}
    selected={}
    for r in repairs:
        key=(r.get('root'),r.get('path'))
        if key not in files:
            raise AssertionRepairRejected('Correction target lacks complete canonical test source: '+str(key))
        selected[key]=files[key]
    try:
        corrected={str(phase):corrected_assertion_files(selected,repairs,phase) for phase in [1,2]}
    except (ValueError,SyntaxError,KeyError,TypeError) as error:
        raise AssertionRepairRejected(str(error)) from error
    original=folder/'original';context=read(original/'generation-source.json')
    proposed=read(remote.job/'spec.json')
    evidence=dict(original_task=context['original_task'],
        historical_round2_instruction=(original/'instruction.md').read_text(encoding='utf-8'),
        proposed_round2_requirement_authority=proposed,
        proposed_contract_status='Current concrete candidate requirements pending independent approval; not a published or previously approved instruction',
        spec=proposed,repairs=repairs,
        original_test_files={a+'/'+b:t for (a,b),t in selected.items()},
        effective_test_files={phase:{a+'/'+b:t for (a,b),t in bodies.items()} for phase,bodies in corrected.items()})
    evidence['supplemental_contract_evidence']=supplemental_contract_evidence(remote.job)
    units=embedded_unit_approval(selected,repairs)
    if units:
        evidence['canonical_native_embedded_source_provenance']=native.get('embedded_source_provenance')
        evidence['embedded_unit_projection']=dict(exact_units=units,
            complete_original_and_completed_source_context={phase:context.get(key,{}) for phase,key in
                [('original','base_source_files'),('completed','source_files')]},
            runtime_scope='Only the exact attributed unit is installed in the actual solver production context. '
                'No gold production bytes or surrounding source digest is required from an unknown solver. '
                'Actual surrounding bytes are bound before/after installation and native execution; '
                'the complete actual production source remains subject to the Pest semantic gate.')
    # Generated checks are separate from frozen original evaluation-copy repairs.
    # Supply their complete provenance so prose describing a generated correction
    # cannot be mistaken for an undeclared fifth original assertion repair.
    generated_current=(material or {}).get('test_files',{})
    generated_history={}
    for prior_path in sorted(remote.job.glob('attempt-[123]/material.json'),reverse=True):
        prior_material=read(prior_path)
        bodies=prior_material.get('test_files',{})
        if not isinstance(bodies,dict):continue
        changed={}
        for path in sorted(set(bodies)|set(generated_current)):
            before=bodies.get(path);after=generated_current.get(path)
            if before==after:continue
            changed[path]=dict(before=before,after=after,
                before_sha256=hashlib.sha256(before.encode()).hexdigest() if isinstance(before,str) else None,
                after_sha256=hashlib.sha256(after.encode()).hexdigest() if isinstance(after,str) else None,
                exact_unified_diff=''.join(difflib.unified_diff((before or '').splitlines(keepends=True),
                    (after or '').splitlines(keepends=True),fromfile=prior_path.parent.name+'/'+path,
                    tofile='current-generated/'+path)))
        if changed:
            generated_history[prior_path.parent.name]=changed
            break
    affected={path for changes in generated_history.values() for path in changes}
    # A fresh prospective candidate has no attempt history. Its semantic
    # replacement must still be visible when original lexical assertions are
    # replaced by a required meaning gate; an empty diff inventory is not
    # evidence that no replacement exists.
    if (material or {}).get('actionlint_diagnostic_semantics_review',{}).get('policy')=='actionlint_dynamic_diagnostic_meaning_v1':
        affected.add('tests/test_sweflip_local_runtime.py')
        package=Path(__file__).resolve().parent
        routing={}
        for relative in ['sweflip/bulk_review.py','sweflip/new_bench_trial.py','scripts/grade_new_bench.py']:
            path=package.parent/relative;text=path.read_text(encoding='utf-8')
            lines=text.splitlines(keepends=True)
            begin=next(i for i,line in enumerate(lines)if line.lstrip().startswith('from ')and 'actionlint_diagnostic_semantics_review import' in line and 'review_actionlint_diagnostics' in line)
            end=next(i for i in range(begin+1,len(lines))if lines[i].lstrip().startswith('from ')and 'beaker_hmac_semantics_review import' in lines[i])
            routing[relative]=dict(source_sha256=hashlib.sha256(text.encode()).hexdigest(),first_line=begin+1,
                contiguous_exact_excerpt=''.join(lines[begin:end]),excerpt_scope='Complete active Actionlint gate dispatch and rejection block; unrelated neighboring policies omitted')
        evidence['actual_actionlint_semantic_replacement']=dict(
            activation=material['actionlint_diagnostic_semantics_review'],
            complete_controller_source=(package/'actionlint_diagnostic_semantics_review.py').read_text(encoding='utf-8'),
            complete_trusted_capture_source=(package/'capture_plugin.py').read_text(encoding='utf-8'),
            active_authoring_trial_export_dispatch=routing,
            pending_actual_native_validation=True)
        from .deepswe_remote import DeepSWERemote
        import inspect
        evidence['actual_actionlint_semantic_replacement']['complete_original_score_dispatch']=inspect.getsource(DeepSWERemote.execute)
        evidence['actual_actionlint_semantic_replacement']['original_score_scope']='Every actual upstream execution, including logical phase1, adjudicates captured original API diagnostic semantics. This replaces only original vocabulary predicates; no generated P2P is required in phase1.'
    if material.get('module_semantics_review',{}).get('original_scored_capture') is True:
        import inspect
        from .deepswe_remote import DeepSWERemote
        evidence['actual_original_abs_trace_semantic_replacement']=dict(
            activation=material['module_semantics_review'],
            complete_controller_source=(Path(__file__).parent/'module_semantics_review.py').read_text(encoding='utf8'),
            complete_original_score_dispatch=inspect.getsource(DeepSWERemote.execute),
            scope='Every actual upstream original-score execution separately enforces actual original runtime trace meaning; generated P2P is not required in original round1. Actual current original execution remains pending.',
            worker_collection_source=(Path(__file__).parent/'deepswe_worker.py').read_text(encoding='utf8'))
    evidence['generated_check_provenance']=dict(current_complete_files={p:b for p,b in generated_current.items() if p in affected},
        historical_differences=generated_history,
        scope='Generated checks only; not additional original assertion repairs. Review their public grounding independently. No approval or execution is implied.')
    evidence['controller_review_policy']='minimal-semantic-corrections-v3-prospective-exact-artifacts'
    evidence['mechanically_computed_phase_differences']={phase:{a+'/'+b:dict(
        canonical_sha256=hashlib.sha256(selected[(a,b)].encode()).hexdigest(),
        effective_sha256=hashlib.sha256(body.encode()).hexdigest(),
        byte_identical=selected[(a,b)]==body,
        exact_unified_diff=''.join(difflib.unified_diff(selected[(a,b)].splitlines(keepends=True),
            body.splitlines(keepends=True),fromfile='canonical/'+a+'/'+b,tofile='phase'+phase+'/'+a+'/'+b)))
        for (a,b),body in bodies.items()} for phase,bodies in corrected.items()}
    # A quality repair can update spec while retaining the same exact patches.
    # Bind a fresh approval to all evidence, preserving the old paid decision.
    if len(json.dumps(evidence,ensure_ascii=False))>1500000:
        from .repair_prompt_context import (deduplicate_evidence_text,
            deduplicate_evidence_values, reference_serialized_diagnostic_duplicates)
        evidence=deduplicate_evidence_text(deduplicate_evidence_values(
            reference_serialized_diagnostic_duplicates(evidence)))
    evidence_identity=hashlib.sha256(json.dumps(evidence,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    if (existing.get('passed') is True and existing.get('policy_sha256')==identity
            and existing.get('source_files_verified') is True
            and existing.get('evidence_sha256')==evidence_identity):return
    name='assertion-correction-approval-'+identity[:16]+'-evidence-'+evidence_identity[:16]
    verdict=model_call(folder,name,'''Independently approve or reject an EXACT evaluator assertion/fixture correction.
The user authorized comprehensive correction of post-71 specification/evaluation mismatches.
Large repeated literal bodies may use evidence_text_ref paths within this same input; resolve each path to
its complete identical text. No source is summarized by those references. Reference diagnostic command-log
objects/arrays may use evidence_value_ref to the complete identical earlier value in this same input;
resolve that path recursively. No event, assertion or source is omitted by these lossless references.
outputs may use serialized_json_evidence_ref only for a complete exactly equal parsed JSON value elsewhere
in this input; resolve that path for every event, source and result. Only duplicate serialization is removed.
samples/JUnit summaries are labeled and retain full-record digests; samples do not establish a test pass,
waive obligations or replace the mandatory native execution gates. All correction bodies remain complete.
Round1 retains the original task and image. Frozen official source artifacts remain archived; this separate release scores
explicitly corrected evaluation copies. Original benchmark scores must not be mislabeled as corrected scores.
Approve only the minimum removal of a PROVEN unsupported exactness/implementation assumption, a proven
outcome-underchecking correction, or round2-only retirement of assertions directly requiring the removed
capability. Outcome-underchecking corrections may require the actual public result category and value/error
semantics independently of the returned object: an evaluator error containing expected success text must not
stand in for a successful value, and a successful value containing validation text must not stand in for a
required error. This category is within the user's comprehensive evaluator-repair authorization; an older
removal-only eligibility rejection is not controlling. Independently verify every fixture's expected category
against its original public requirement. Retain all fixture identities, inputs, order, exact required values,
permitted diagnostics, execution contexts and all surrounding assertions. Do not infer new requirements from
gold behavior, add arbitrary exactness, or use result-category correction to discard a genuine obligation.
Preserve EVERY genuine retained assertion,
including mixed-test prefixes, suffixes, data setup and their sequential context. Inspect complete before/after
bodies for BOTH phases. Public requirements are authority; reference behavior and old tests cannot add promises.
No runner/configuration edits, broad suppression, early returns, test identity deletion, skips, xfails, swallowed
real exceptions, forged reports, weakened genuine assertions, or gold-only public requirements. A retirement
correction must leave the original round1 assertion intact. Unsupported-constraint correction may apply in both
phases, while preserving the genuine semantic obligation with an implementation-independent executable check.
FINITE-CHECK SCOPE: Decide whether the exact correction removes a PROVEN unsupported constraint while
retaining the other genuine original assertions and meaningful semantic checks. Do not turn this approval
into a new requirement that finite unit tests or fixed-reference source evidence certify the full asymptotic
complexity of every unknown future solver. Preserve the original polynomial OUTPUT-SIZE obligation, but do
not replace it with a tighter chosen linear bound, a new numerical constant or polynomial degree, universal
construction time, or arbitrary theory numeric-payload byte complexity. Finite checks and reference proofs
have limits; record those limits honestly rather than treating them as global solver certification. This does
not authorize weakening genuine assertions or ignoring a demonstrated semantic failure. When supplied,
compare conflicting prior decisions against the exact bodies and actual evidence independently; neither
prior approval nor prior rejection is authority and you must not be instructed to agree with either.
This is approval to execute, NOT proof of measured transitions or final acceptance. No test/source edits here.
The supplied proposed_round2_requirement_authority is the CURRENT concrete candidate specification pending
review. historical_round2_instruction is an archived earlier release, never the current candidate contract.
Judge exact repairs against the original round1 obligations and the proposed round2 requirements; independently
reject unauthorized semantic weakening. Do not silently replace a revised candidate's requirements with its
historical instruction, or claim the current candidate is already published or approved.
mechanically_computed_phase_differences provides exact controller-produced content hashes, byte equality and
unified diffs for the supplied complete bodies. Use those actual diffs when deciding whether an undeclared
change exists. If a phase body is byte-identical, do not infer changed fixtures from memory or other archived
versions; cite the exact supplied differing hunk for any unauthorized-change claim.
generated_check_provenance separately supplies complete current generated checks and exact historical
before/after differences. These are not frozen original test changes and do not require fictitious original
repair entries; independently inspect their public grounding and flag any actual inconsistency precisely.
The output repairs array MUST contain exactly the IDs declared in the supplied repairs array, once each.
Never add a generated-check provenance item as an original repair decision. Report any generated-check
defect in blockers (or harmless contextual observations in limits), without fabricating another repair ID.
An embedded_unit_projection, when present, is restricted to the exact Pest #[test] rotate unit in
meta/src/optimizer/mod.rs. Review its complete frozen original and both exact effective unit bodies,
along with complete original/completed source contexts. The runtime locates that attributed unit within
the ACTUAL solver file and replaces only that unit; all actual surrounding production/test bytes remain
unchanged and are separately hash-attested before/after installation and native execution. This never
restores gold production or requires an unknown solver to match gold source. The actual full production
file remains in the separate source-semantic gate. Reject any correction escaping the unit, changing
another test or weakening a genuine original obligation. Full-file test installation policy is unchanged.
Approval is necessarily BEFORE native execution. Only actual current semantic, authority or exact-body defects belong in blockers;
future corrected execution, current-source attestation, critical approval, publication and exported controls
belong in pending_validation/limits, remain mandatory, and are not prerequisites already completed here.
Return {passed:boolean,repairs:[{id,approved:boolean,reason,unsupported_or_retired_assertions:[string],
retained_assertions_checked:[string]}],blockers:[string],pending_validation:[string],limits:[string]}.
''',evidence)
    decisions={r.get('id'):r for r in verdict.get('repairs',[])}
    if (verdict.get('passed') is not True or verdict.get('blockers') or len(decisions)!=len(repairs)
            or set(decisions)!={r['id'] for r in repairs}
            or any(r.get('approved') is not True or not r.get('retained_assertions_checked') for r in decisions.values())):
        save(remote.job/'assertion-repair-rejection.json',dict(policy_sha256=identity,verdict=verdict))
        raise AssertionRepairRejected('Independent correction review rejected: '+json.dumps(verdict,ensure_ascii=False))
    receipt=dict(passed=True,policy_sha256=identity,source_files_verified=True,review=verdict,
        approved_unix=time.time(),evidence_sha256=evidence_identity,approval_call=name,
        canonical_source_sha256={a+'/'+b:hashlib.sha256(t.encode()).hexdigest() for (a,b),t in selected.items()},
        effective_source_sha256={phase:{a+'/'+b:hashlib.sha256(t.encode()).hexdigest()
            for (a,b),t in bodies.items()} for phase,bodies in corrected.items()},
        canonical_test_files={a+'/'+b:t for (a,b),t in selected.items()},
        original_task_and_start_image_unchanged=True,corrected_evaluation_is_versioned=True)
    if units:receipt['embedded_unit_approval']=units
    save(remote.job/'assertion-repair-approval.json',receipt)
    remote.request['assertion_repair_approval']=receipt
