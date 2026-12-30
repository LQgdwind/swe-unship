"""Exact phase-specific assertion projections for explicitly revised rounds.

Plans and proposed edits are not approvals.  Native execution remains gated by
an independent decision bound to both phase contracts and complete test files.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import time

from .e2e_worker import (assertion_policy_hash, corrected_assertion_files,
    validate_round_revision_assertion_authority, inherited_assertion_files)
from .assertion_repairs import AssertionRepairRejected,embedded_unit_approval


FIELDS = ['id', 'root', 'path', 'phases', 'old', 'new', 'public_quote', 'reason',
    'test_ids', 'requirement_ids', 'retained_requirements', 'retained_assertions', 'dependency_review']


class RoundAssertionReviewRejected(AssertionRepairRejected):
    """An explicit independent negative verdict must return to candidate repair."""


def compile_phase_assertion_edits(plan):
    from .round_revision import plan_digest
    return [dict({key: deepcopy(edit[key]) for key in FIELDS if key in edit},
        kind=edit.get('purpose'), round_plan_sha256=plan_digest(plan))
        for edit in plan.get('phase_assertion_edits', [])]


def load_inherited_assertion_policy(source_job, kind, *, source_repair_admission=None):
    """Admit only the exact ordinary policy of a currently accepted source task."""
    from .assertion_repairs import validate_portable_assertion_approval
    source_job=Path(source_job)
    status=json.loads((source_job/'status.json').read_text(encoding='utf8'))
    if status.get('status')!='accepted':
        if source_repair_admission is None:
            raise ValueError('Inherited assertion source must currently be accepted')
        from .source_repair_admission import load_source_repair_admission
        proposal=load_source_repair_admission(source_job.name,
            source_repair_admission['enrollment_path'],source_repair_admission['authorization_path'])
        if Path(proposal['authorization_binding']['source_job']).resolve()!=source_job.resolve():
            raise ValueError('Source repair admission is bound to another source directory')
    material=json.loads((source_job/'material.json').read_text(encoding='utf8'))
    receipt=json.loads((source_job/'assertion-repair-approval.json').read_text(encoding='utf8'))
    validate_portable_assertion_approval(material,receipt,kind)
    policy=dict(format='sweflip.inherited-assertion-policy.v1',kind=kind,
        repairs=deepcopy(material['assertion_repairs']),approval=deepcopy(receipt),
        policy_sha256=assertion_policy_hash(material['assertion_repairs']),
        approval_sha256=assertion_policy_hash(receipt))
    for name,key in [('spec.json','source_spec'),('instruction.md','source_round2_instruction')]:
        path=source_job/name
        if not path.is_file():
            raise ValueError('Inherited source lacks its accepted contract: '+name)
        policy[key]=json.loads(path.read_text(encoding='utf8')) if name.endswith('.json') else path.read_text(encoding='utf8')
    inherited_assertion_files(policy)
    return policy


def construction_inherited_assertion_policy(row):
    """A rejected draft needs explicit enrollment, never historical acceptance."""
    return load_inherited_assertion_policy(row['source_job'], row['kind'],
        source_repair_admission=row.get('source_repair_admission'))


def construction_assertion_policies(row, source_material, plan, job):
    """Separate historical control evidence from newly repaired draft proposals."""
    baseline=(construction_inherited_assertion_policy(row)
        if source_material.get('assertion_repairs') else None)
    if row.get('source_repair_admission') is None:
        return baseline,baseline,compile_assertion_policy(plan,baseline)
    from .source_repair_admission import verify_construction_admission
    from .round_revision import plan_digest
    from .repair_evidence import digest
    verify_construction_admission(row,job)
    job=Path(job)
    documents=json.loads((job/'rework-proposed-documents.json').read_text(encoding='utf8'))
    approval=json.loads((job/'rework-approved-candidate.json').read_text(encoding='utf8'))
    review=approval.get('review',{})
    if (documents.get('plan')!=plan or approval.get('plan_sha256')!=plan_digest(plan)
            or approval.get('documents_sha256')!=digest(documents)
            or review.get('passed') is not True or review.get('issues')):
        raise ValueError('Draft assertion proposals lack exact independent candidate review')
    material=documents['material']
    if material.get('inherited_assertion_policy') is not None:
        raise ValueError('Rejected source draft cannot inherit accepted assertion authority')
    projected=compile_phase_assertion_edits(plan)
    # The compiler owns projections. Ordinary corrections remain editable only
    # as exact proposals under the existing mandatory independent assertion gate.
    ordinary=[deepcopy(r) for r in material.get('assertion_repairs',[])
        if r.get('kind') not in {'deferred_assertion','retired_assertion'}]
    if {r.get('id') for r in ordinary}&{r['id'] for r in projected}:
        raise ValueError('Draft correction collides with a phase assertion identity')
    return baseline,None,ordinary+projected


def compile_assertion_policy(plan, inherited_policy=None):
    """Old exact phase corrections run first, followed by new unapproved edits."""
    compiled=compile_phase_assertion_edits(plan)
    if inherited_policy is None:
        return compiled
    inherited_assertion_files(inherited_policy)
    old=inherited_policy['repairs']
    if {row['id'] for row in old}&{row['id'] for row in compiled}:
        raise ValueError('Phase assertion identity collides with inherited policy')
    return deepcopy(old)+compiled


def compile_current_assertion_policy(plan, material):
    """Keep current reviewed ordinary corrections through release recompilation."""
    inherited=material.get('inherited_assertion_policy')
    if inherited is not None:
        return compile_assertion_policy(plan,inherited)
    compiled=compile_phase_assertion_edits(plan)
    ordinary=[deepcopy(row) for row in material.get('assertion_repairs',[])
        if row.get('kind') not in {'deferred_assertion','retired_assertion'}]
    if {row.get('id') for row in ordinary}&{row['id'] for row in compiled}:
        raise ValueError('Ordinary correction collides with phase assertion identity')
    return ordinary+compiled


def bind_inherited_assertion_policy(material, plan, inherited_policy):
    from .round_revision import plan_digest
    result=deepcopy(material)
    result.update(assertion_repairs=compile_assertion_policy(plan,inherited_policy),
        inherited_assertion_policy=deepcopy(inherited_policy),round_plan_sha256=plan_digest(plan))
    return result


def inherited_baseline_control(remote, source_material, inherited_policy):
    """An isolated old-contract control; never approve the revised evaluator.

    The initial full-completion control needs the accepted corrected phase-one
    evaluator before new deferral projections. Keep that legacy receipt in a
    separate job with no new round-plan file; the revised job must obtain its
    own complete independent approval afterwards.
    """
    from copy import copy
    import shutil
    inherited_assertion_files(inherited_policy)
    if source_material.get('assertion_repairs')!=inherited_policy['repairs']:
        raise ValueError('Baseline control policy differs from accepted source')
    control=copy(remote)
    control.job=Path(remote.job)/'inherited-original-control'
    control.job.mkdir(parents=True,exist_ok=True)
    if (control.job/'round-plan.json').exists():
        raise ValueError('Legacy baseline control cannot contain a revised round plan')
    control.remote=remote.remote+'/inherited-original-control'
    control.request=deepcopy(remote.request)
    control.request.pop('round_revision_assertion_authority_sha256',None)
    control.request['assertion_repair_approval']=deepcopy(inherited_policy['approval'])
    control.assertion_repair_release_receipt=deepcopy(inherited_policy['approval'])
    control._shared_storage_checked=False
    for name in ['environment.json','controller-runtime.json','runtime-config.json',
                 'canonical-upstream-assertion-manifest.json']:
        source=Path(remote.job)/name
        if source.exists():
            target=control.job/name
            if target.exists() and target.read_bytes()!=source.read_bytes():
                raise ValueError('Legacy baseline control immutable runtime changed: '+name)
            if not target.exists():shutil.copy2(source,target)
    control.sync(deepcopy(source_material))
    return control


def make_authority(plan, original_task, phase2_contract, inherited_policy=None):
    from .round_revision import plan_digest
    prompts = {'1': plan['round1_instruction'], '2': deepcopy(phase2_contract)}
    authority=dict(format='sweflip.round-revision-assertion-authority.v1',
        plan=deepcopy(plan), plan_sha256=plan_digest(plan), original_task=original_task,
        phase_prompts=prompts,
        phase_prompt_sha256={key: assertion_policy_hash(value) for key, value in prompts.items()})
    if inherited_policy is not None:
        inherited_assertion_files(inherited_policy)
        authority['inherited_assertion_policy']=deepcopy(inherited_policy)
    return authority


def _content(value):
    return value.get('content') if isinstance(value, dict) else value


def canonical_targets(remote, repairs):
    """Select complete original bodies and compare their frozen source identity."""
    if remote.row['kind']=='sweeper':
        # Workflows are frozen in the benchmark row, not ordinary /tests files.
        # Neither an old approval nor generated context may substitute their body.
        from .sweeper_workflow_corrections import canonical_workflow_source
        body,_=canonical_workflow_source(remote.row,remote.request)
        if any(r.get('root')!='official_tests' or r.get('path')!='workflows.yaml' for r in repairs):
            raise ValueError('Phase workflow target is outside frozen workflows.yaml')
        return {('official_tests','workflows.yaml'):body}
    root = 'app' if remote.row['kind'] == 'deepswe' else 'official_tests'
    expected = remote.request.get('canonical_upstream_assertion_manifest', {}).get('files', {}) if root == 'app' else remote.request.get('original_test_sha256', {})
    candidates = {}
    job = Path(remote.job)
    for name in ['generation-source.json', 'context.json', 'source-context.json']:
        path = job / name
        if not path.exists():
            continue
        context = json.loads(path.read_text(encoding='utf-8'))
        for target, value in context.get('test_examples', {}).items():
            body = _content(value)
            if isinstance(body, str):
                candidates[target] = body
    source = json.loads((job / 'source.json').read_text(encoding='utf-8')) if (job / 'source.json').exists() else {}
    source_job = Path(source['source_job']) if source.get('source_job') else None
    if source_job:
        for name in ['generation-source.json', 'context.json']:
            path = source_job / name
            if path.exists():
                context = json.loads(path.read_text(encoding='utf-8'))
                for target, value in context.get('test_examples', {}).items():
                    body = _content(value)
                    if isinstance(body, str):
                        candidates.setdefault(target, body)
        prior = source_job / 'assertion-repair-approval.json'
        if prior.exists():
            for target, body in json.loads(prior.read_text(encoding='utf-8')).get('canonical_test_files', {}).items():
                candidates.setdefault(target.split('/', 1)[1], body)
        source_request = source_job / 'request.json'
        if source_request.exists() and not expected:
            request = json.loads(source_request.read_text(encoding='utf-8'))
            expected = request.get('canonical_upstream_assertion_manifest', {}).get('files', {}) if root == 'app' else request.get('original_test_sha256', {})
    # E2E original files are immutable local artifacts. No reference source is used.
    source_directory = remote.row.get('source_directory')
    if root == 'official_tests' and source_directory:
        directory = Path(__file__).resolve().parents[1] / source_directory / 'tests'
        for repair in repairs:
            path = directory / repair['path']
            if path.is_file():
                body = path.read_bytes().decode('utf-8')
                candidates[repair['path']] = body
                # Request construction occurs after configure in older adapters.
                frozen = remote.row.get('frozen_files', {}).get('tests/' + repair['path'])
                if frozen:
                    expected = dict(expected, **{repair['path']: frozen})
    # DeepSWE installs its frozen test.patch only during native preparation;
    # these complete files need not exist in the exported production snapshots.
    # Fetch missing bodies from an independently prepared ORIGINAL clone, then
    # enforce the same complete-file hashes as for all other canonical sources.
    missing=sorted({r['path'] for r in repairs if r['root']==root and r['path'] in expected
        and (r['path'] not in candidates or hashlib.sha256(candidates[r['path']].encode('utf8')).hexdigest()!=expected[r['path']])})
    if root=='app' and missing and callable(getattr(remote,'canonical_test_files',None)):
        candidates.update(remote.canonical_test_files(missing))
    selected = {}
    for repair in repairs:
        name = repair['path']
        if repair['root'] != root or name not in candidates or name not in expected:
            raise ValueError('Phase assertion target lacks frozen complete canonical evidence: ' + name)
        body = candidates[name]
        if hashlib.sha256(body.encode('utf-8')).hexdigest() != expected[name]:
            raise ValueError('Phase assertion canonical source differs: ' + name)
        selected[(root, name)] = body
    return selected


def validate_phase_proof(authority, repairs, canonical):
    """Mechanical proof supplement; the independent semantic audit is mandatory."""
    validate_round_revision_assertion_authority(repairs, authority)
    plan = authority['plan']
    requirements = {row['id']: row for row in plan.get('requirements', [])}
    cases = {row['id']: row for row in plan.get('upstream_tests', [])}
    compiled = compile_phase_assertion_edits(plan)
    baseline={str(phase):dict(canonical) for phase in [1,2]}
    if authority.get('inherited_assertion_policy') is not None:
        inherited=authority['inherited_assertion_policy']
        approved=inherited['approval']['canonical_test_files']
        for target,body in approved.items():
            if canonical.get(tuple(target.split('/',1)))!=body:
                raise ValueError('Inherited policy canonical bytes differ from current frozen target')
        for phase,files in inherited_assertion_files(inherited).items():
            baseline[phase].update(files)
    else:
        projected_ids={edit['id'] for edit in compiled}
        ordinary=[repair for repair in repairs if repair.get('id') not in projected_ids]
        for phase in [1,2]:
            baseline[str(phase)]=corrected_assertion_files(canonical,ordinary,phase)
    effective = {str(phase): corrected_assertion_files(canonical, repairs, phase,
        round_revision_authority=authority) for phase in [1, 2]}
    for edit in compiled:
        phase = 1 if edit['kind'] == 'deferred_assertion' else 2
        if edit.get('kind') not in {'deferred_assertion', 'retired_assertion'} or edit.get('phases') != [phase]:
            raise ValueError('Invalid phase assertion purpose or phase')
        rids = edit.get('requirement_ids', [])
        if not rids or any(rid not in requirements for rid in rids):
            raise ValueError('Phase assertion has unknown requirement')
        for rid in rids:
            row = requirements[rid]
            if row.get('round' + str(phase)) is not False or row.get('round' + str(3-phase)) is not True:
                raise ValueError('Phase assertion changes an active requirement')
            if phase == 1 and row.get('origin') != 'original':
                raise ValueError('Only an original requirement may be deferred')
        deps = edit.get('dependency_review', {})
        if (set(deps.get('exclusive_to', [])) != set(rids)
                or not isinstance(deps.get('producer_statements'), list)
                or deps.get('later_uses_checked') is not True
                or deps.get('retained_order_preserved') is not True):
            raise ValueError('Phase assertion lacks dependency-closure proof')
        key = (edit['root'], edit['path'])
        before, after = baseline[str(phase)][key], effective[str(phase)][key]
        proofs = edit.get('retained_assertions', [])
        retained = set(edit.get('retained_requirements', []))
        if not proofs or not retained:
            raise ValueError('Phase assertion lacks explicit retained assertion proof')
        proved = set()
        for proof in proofs:
            rid, old, new = proof.get('requirement_id'), proof.get('original_quote'), proof.get('effective_quote')
            if (rid not in retained or not old or old != new or old not in before or new not in after
                    or before.count(old) != after.count(new)):
                raise ValueError('Phase assertion changes or omits a retained assertion')
            if old in edit['old'] and edit['old'].count(old) != edit['new'].count(new):
                raise ValueError('Phase assertion edit removes a retained assertion')
            proved.add(rid)
        if retained != proved:
            raise ValueError('Phase assertion lacks proof for each retained requirement')
        for tid in edit.get('test_ids', []):
            if tid not in cases or cases[tid].get('round'+str(phase)) != 'required':
                raise ValueError('Projected mixed test must remain required')
            active = {rid for rid in cases[tid]['requirement_ids'] if requirements[rid].get('round'+str(phase)) is True}
            if not active or not active <= retained:
                raise ValueError('Projected test lacks every active requirement proof')
    return effective


def verify_revision_receipt(material, receipt):
    authority = receipt.get('round_revision_authority')
    repairs = material.get('assertion_repairs', [])
    if receipt.get('format') != 'sweflip.round-revision-assertion-approval.v1':
        raise ValueError('Invalid round-revision approval format')
    from .round_revision import require_round_plan
    require_round_plan(authority['plan'], original_task=authority.get('original_task'))
    if (authority['plan'].get('phase_assertion_edits') or authority.get('inherited_assertion_policy')) and material.get('round_plan_sha256') != authority['plan_sha256']:
        raise ValueError('Material round-plan binding differs from assertion approval')
    if material.get('inherited_assertion_policy')!=authority.get('inherited_assertion_policy'):
        raise ValueError('Material inherited policy differs from current assertion approval')
    canonical = {tuple(key.split('/', 1)): body for key, body in receipt.get('canonical_test_files', {}).items()}
    effective = validate_phase_proof(authority, repairs, canonical)
    if receipt.get('round_revision_authority_sha256') != assertion_policy_hash(authority):
        raise ValueError('Round-revision approval authority digest differs')
    decisions = {row.get('id'): row for row in receipt.get('review', {}).get('repairs', [])}
    for edit in compile_phase_assertion_edits(authority['plan']):
        row = decisions.get(edit['id'], {})
        if (row.get('approved') is not True or row.get('dependency_closure_checked') is not True
                or not set(edit['retained_requirements']) <= set(row.get('retained_requirements_checked', []))):
            raise ValueError('Independent phase assertion proof is incomplete')
    expected = {phase: {a+'/'+b: hashlib.sha256(body.encode()).hexdigest()
        for (a,b), body in files.items()} for phase, files in effective.items()}
    if expected != receipt.get('effective_source_sha256'):
        raise ValueError('Round-revision approval effective source differs')
    units=embedded_unit_approval(canonical,repairs,round_revision_authority=authority)
    if units and receipt.get('embedded_unit_approval')!=units:
        raise ValueError('Round-revision approval embedded unit binding differs')
    return receipt


REVIEW = '''Independently approve or reject these exact phase-specific test edits.
The user explicitly requested revised two-round tasks, including original requirements deferred
to round two. E2E starts empty: completed source is not preexisting original-image functionality.
Review the full original task, revised phase-one task, phase-two contract, plan, canonical files,
both complete effective test copies and all source context. A proposed plan is not approval.
Phase-one deferred_assertion edits may remove ONLY dependency-closed obligations deferred to
round two and exclusive fixture producers; phase two must restore those original obligations.
Phase-two retired_assertion edits may remove ONLY expressly retired obligations. Every active
requirement and mixed-test prefix/suffix/remaining assertion must still execute, with meaningful
original inputs and sequencing. Reject whole-test skip, early return, swallowed exceptions,
partial reports, weakened retained checks, gold-only requirements or broken fixture dependencies.
Existing unsupported_assumption edits require independent original-contract justification.
An inherited_assertion_policy is frozen historical provenance, NOT approval of this new plan.
Its exact legacy phases and ordering must remain unchanged. Compare its archived source_spec,
old approval and both old effective copies against this plan and both final effective copies.
Reject and report concrete blockers if an old correction removes any newly active requirement,
retirement exceeds the unchanged accepted deletion scope, or old/new fixture edits conflict.
New projection anchors and retained quotes refer to that phase's legacy-corrected full body.
Every inherited repair ID also requires a fresh decision under the complete new phase contracts.
Return {passed:boolean,blockers:[string],repairs:[{id,approved:boolean,reason:string,
retained_assertions_checked:[string],retained_requirements_checked:[string],
dependency_closure_checked:boolean}],limits:[string]}. Include exactly every repair ID once.
retained_requirements_checked must contain ONLY literal requirement IDs from that repair's
retained_requirements, one ID per string (no descriptions, grouped IDs or ranges).
Put explanations in reason; include each ID only after checking its actual retained assertions.
This approves only exact execution proposals; actual native transitions remain required later.'''


def configure_revision_assertions(remote, material):
    from .bulk_review import save
    from .bulk_generate import call
    job = Path(remote.job)
    plan = json.loads((job/'round-plan.json').read_text(encoding='utf-8'))
    spec_path = job/'spec.json'
    spec = json.loads(spec_path.read_text(encoding='utf-8')) if spec_path.exists() else plan
    source_path = job/'source.json'
    source = json.loads(source_path.read_text(encoding='utf-8')) if source_path.exists() else {}
    original_path = Path(source['original_task_path']) if source.get('original_task_path') else None
    if original_path and original_path.is_file():
        original = original_path.read_text(encoding='utf-8')
    else:
        context_path = next((job/name for name in ['generation-source.json', 'context.json', 'source-context.json']
            if (job/name).exists()), None)
        context = json.loads(context_path.read_text(encoding='utf-8')) if context_path else {}
        original = context.get('archived_original_task', context.get('original_task'))
    if not isinstance(original, str) or not original:
        raise ValueError('Round-revision approval lacks original task authority')
    from .round_revision import plan_digest, require_round_plan
    require_round_plan(plan, original_task=original)
    inherited=material.get('inherited_assertion_policy')
    if (plan.get('phase_assertion_edits') or inherited) and material.get('round_plan_sha256') != plan_digest(plan):
        raise ValueError('Material lacks current round-plan assertion binding')
    authority = make_authority(plan, original, spec, inherited)
    repairs = material.get('assertion_repairs', [])
    canonical = canonical_targets(remote, repairs)
    effective = validate_phase_proof(authority, repairs, canonical)
    evidence = dict(authority=authority, repairs=repairs,
        canonical_test_files={a+'/'+b:body for (a,b),body in canonical.items()},
        effective_test_files={phase:{a+'/'+b:body for (a,b),body in files.items()}
            for phase,files in effective.items()},
        generated_tests=material.get('test_files', {}), groups=material.get('groups', {}))
    units=embedded_unit_approval(canonical,repairs,round_revision_authority=authority)
    if units:
        evidence['embedded_unit_projection']=dict(exact_units=units,
            surrounding_production_is_solver_owned=True,
            execution='Install only the exact reviewed attributed test unit into the actual solver file, preserving all surrounding production bytes.')
    if inherited is not None:
        evidence['inherited_effective_test_files']={phase:{a+'/'+b:body for (a,b),body in files.items()}
            for phase,files in inherited_assertion_files(inherited).items()}
    # Source context contains dependencies needed to distinguish real fixtures from gold extras.
    for path in [job/'generation-source.json', job/'context.json', job/'source-context.json']:
        if path.exists():
            context = json.loads(path.read_text(encoding='utf-8'))
            evidence['source_context'] = {key:value for key,value in context.items()
                if key in {'kind','source_files','base_source_files','native_runner','archived_original_task'}}
            break
    identity = assertion_policy_hash(evidence)
    previous = remote.request.get('assertion_repair_approval', {})
    if previous.get('evidence_sha256') == identity:
        try:
            verify_revision_receipt(material, previous)
            remote.request['round_revision_assertion_authority_sha256'] = assertion_policy_hash(authority)
            return previous
        except (ValueError, KeyError, TypeError):
            # A receipt produced under the earlier prose-ID schema is stale. Keep
            # it as audit evidence, but obtain a fresh independently reviewed v2 receipt.
            save(job/'stale-round-assertion-approval.json', previous)
            previous = {}
    # The schema was tightened to require literal IDs. Version the call name so
    # an older cached prose-ID verdict cannot collide with the new prompt.
    verdict = call(job, 'round_assertion_approval_v2_'+identity[:20], REVIEW, evidence)
    decisions = verdict.get('repairs', [])
    ids = [row.get('id') for row in decisions]
    if (verdict.get('passed') is not True or verdict.get('blockers') or len(ids) != len(set(ids))
            or set(ids) != {row['id'] for row in repairs}
            or any(row.get('approved') is not True or not row.get('retained_assertions_checked') for row in decisions)):
        save(job/'round-assertion-rejection.json', dict(evidence_sha256=identity, review=verdict))
        raise RoundAssertionReviewRejected('Independent round-revision assertion review rejected exact edits')
    initial_verdict = None
    by_id = {row['id']: row for row in decisions}
    incomplete = [edit['id'] for edit in repairs
        if not set(edit.get('retained_requirements', [])) <= set(by_id[edit['id']].get('retained_requirements_checked', []))]
    # Never infer approval from prose prefixes/ranges. An old affirmative review
    # with descriptive IDs needs one independent recheck of the complete evidence.
    if incomplete and all(by_id[rid].get('retained_requirements_checked') for rid in incomplete):
        initial_verdict = verdict
        confirmation = dict(evidence=evidence, prior_review=verdict,
            repairs_needing_exact_ids=incomplete)
        confirmation_id = assertion_policy_hash(confirmation)
        verdict = call(job, 'round_assertion_exact_ids_v2_'+confirmation_id[:20],
            REVIEW + '\nRecheck the evidence independently. A prior affirmative decision with prose '
            'in its ID array is not sufficient. Confirm each literal retained requirement ID '
            'against its assertions, or reject with concrete blockers. Do not merely reformat.', confirmation)
        save(job/'round-assertion-id-confirmation.json', dict(evidence_sha256=identity,
            initial_review=initial_verdict, review=verdict))
        decisions = verdict.get('repairs', [])
        ids = [row.get('id') for row in decisions]
        by_id = {row.get('id'): row for row in decisions}
    if (verdict.get('passed') is not True or verdict.get('blockers') or len(ids) != len(set(ids))
            or set(ids) != {row['id'] for row in repairs}
            or any(by_id.get(edit['id'], {}).get('approved') is not True
                or by_id.get(edit['id'], {}).get('dependency_closure_checked') is not True
                or not by_id.get(edit['id'], {}).get('retained_assertions_checked')
                or not set(edit.get('retained_requirements', [])) <= set(by_id.get(edit['id'], {}).get('retained_requirements_checked', []))
                for edit in repairs)):
        save(job/'round-assertion-rejection.json', dict(evidence_sha256=identity,
            initial_review=initial_verdict, review=verdict))
        raise RoundAssertionReviewRejected('Independent phase assertion proof is incomplete')
    receipt = dict(format='sweflip.round-revision-assertion-approval.v1', passed=True,
        policy_sha256=assertion_policy_hash(repairs), source_files_verified=True,
        canonical_test_files=evidence['canonical_test_files'],
        canonical_source_sha256={a+'/'+b:hashlib.sha256(body.encode()).hexdigest() for (a,b),body in canonical.items()},
        effective_source_sha256={phase:{a+'/'+b:hashlib.sha256(body.encode()).hexdigest()
            for (a,b),body in files.items()} for phase,files in effective.items()},
        round_revision_authority=authority, round_revision_authority_sha256=assertion_policy_hash(authority),
        evidence_sha256=identity, review=verdict, initial_review=initial_verdict, approved_unix=time.time(),
        original_artifacts_preserved=True, corrected_evaluation_is_versioned=True,
        original_task_and_start_image_unchanged=False)
    if units:receipt['embedded_unit_approval']=units
    verify_revision_receipt(material, receipt)
    save(job/'assertion-repair-approval.json', receipt)
    remote.request['assertion_repair_approval'] = receipt
    remote.request['round_revision_assertion_authority_sha256'] = assertion_policy_hash(authority)
    return receipt
