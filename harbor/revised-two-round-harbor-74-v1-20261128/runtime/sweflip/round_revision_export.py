"""Portable two-round revision bundles and their independent native grader.

Only construction code may create reference snapshots.  The grader below
accepts immutable solver images, executes each suite in disposable clones, and
never invokes prepare_reference or applies production edits.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import importlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import uuid

from .bulk_review import save
from .public_instructions import instruction_issues
from .round_revision import (phase_expected, phase_result, plan_digest,
    require_round_plan, upstream_partition)


ROOT = Path(__file__).resolve().parents[1]
SEMANTIC_GATES = [
    ('source_cleanup_review', 'requires_cleanup_review', 'review_cleanup_sources'),
    ('module_semantics_review', 'requires_module_semantics', 'review_module_sources'),
    ('pest_semantics_review', 'requires_pest_semantics', 'review_pest_sources'),
    ('pysmt_cnf_semantics_review', 'requires_pysmt_cnf_semantics', 'review_pysmt_cnf_sources'),
    ('mongita_boundary_semantics_review', 'requires_mongita_boundary_semantics', 'review_mongita_boundary_sources'),
    ('invoke_call_semantics_review', 'requires_invoke_call_semantics', 'review_invoke_call_sources'),
    ('mobly_barrier_semantics_review', 'requires_mobly_barrier_semantics', 'review_mobly_barrier_sources'),
    ('actionlint_diagnostic_semantics_review', 'requires_actionlint_diagnostic_semantics', 'review_actionlint_diagnostics'),
    ('beaker_hmac_semantics_review', 'requires_beaker_hmac_semantics', 'review_beaker_hmac_sources'),
    ('openapi_unknown_semantics_review', 'requires_openapi_unknown_semantics', 'review_openapi_unknown_sources'),
]


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def digest_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def material_digest(material):
    return hashlib.sha256(json.dumps(material, ensure_ascii=False, sort_keys=True,
        separators=(',', ':')).encode('utf-8')).hexdigest()


def hidden_material(material):
    hidden = deepcopy(material)
    hidden.update(reference_edits=[], reference_create_files={}, reference_delete_files=[])
    return hidden


def _relative(path):
    path = str(path).replace('\\', '/')
    parts = PurePosixPath(path).parts
    if not parts or path.startswith('/') or ':' in path or '..' in parts:
        raise ValueError('Bundle source path must be relative: ' + path)
    return path


def _actual_row(row):
    # Campaign inventory entries wrap the canonical benchmark row.
    if isinstance(row.get('source_row'), dict) and 'original_image' not in row:
        return deepcopy(row['source_row'])
    return deepcopy(row)


def validate_revision_bindings(plan, material, spec, request, *, kind, receipt=None,
                               original_task=None):
    """Offline exact binding of the plan, compiled policy and two contracts."""
    expected = plan_digest(plan)
    phase_edits = plan.get('phase_assertion_edits', [])
    declared = material.get('round_plan_sha256')
    if (phase_edits and declared != expected) or (declared is not None and declared != expected):
        raise ValueError('Material is not bound to the final round plan; recompile and reapprove after changes')
    repairs = material.get('assertion_repairs', [])
    if not repairs:
        if phase_edits:
            raise ValueError('Phase assertion edits have no compiled execution policy')
        if request.get('assertion_repair_approval'):
            raise ValueError('Request contains an approval for an absent assertion policy')
        return
    if not isinstance(receipt, dict) or request.get('assertion_repair_approval') != receipt:
        raise ValueError('Request assertion approval differs from the separate private receipt')
    from .assertion_repairs import validate_portable_assertion_approval
    from .e2e_worker import assertion_policy_hash
    validate_portable_assertion_approval(material, receipt, kind)
    authority = receipt.get('round_revision_authority')
    if phase_edits and not isinstance(authority, dict):
        raise ValueError('Phase assertion edits require explicit round-revision authority')
    if authority:
        if (authority.get('plan') != plan or authority.get('plan_sha256') != expected
                or authority.get('phase_prompts', {}).get('1') != plan['round1_instruction']
                or authority.get('phase_prompts', {}).get('2') != spec):
            raise ValueError('Private spec or round plan differs from the approved phase assertion policy')
        if original_task is not None and authority.get('original_task') != original_task:
            raise ValueError('Assertion authority is bound to a different original task')
        if request.get('round_revision_assertion_authority_sha256') != assertion_policy_hash(authority):
            raise ValueError('Request phase assertion authority digest differs from private approval')


def verify_export_gates(job, plan, material):
    """Reject stale or incomplete approvals before writing any release files."""
    job = Path(job)
    approval = read(job / 'plan-approved.json')
    flags = ['passed', 'round1_self_contained', 'round1_solvable',
        'round2_conflict_free', 'deferral_valid']
    review = approval.get('review', {})
    scope_flag = 'deletion_scope_valid' if 'deletion_scope_valid' in review else 'broader_deletion'
    flags.append(scope_flag)
    if approval.get('plan_sha256') != plan_digest(plan) or approval.get('review', {}).get('issues') or any(
            approval.get('review', {}).get(flag) is not True for flag in flags):
        raise ValueError('Round plan has no exact independent approval')
    validation = read(job / 'validated-review.json')
    if validation.get('status') != 'validated' or validation.get('unexplained_upstream'):
        raise ValueError('Native validation is incomplete')
    if set(validation.get('retired_upstream', [])) != set(upstream_partition(plan, 2)['retired']):
        raise ValueError('Validated retirements differ from the exact round plan')
    if read(job / 'publication.json').get('passed') is not True:
        raise ValueError('Public instructions have not passed publication review')
    markdown = (job / 'instruction.md').read_text(encoding='utf-8')
    if instruction_issues(markdown, 'two_round', material):
        raise ValueError('Round-two public instruction format or privacy violation')
    smoke = read(job / 'grading_smoke.json')
    if smoke.get('noop', {}).get('reward') != 0 or smoke.get('oracle', {}).get('reward') != 1:
        raise ValueError('Native no-op/oracle controls must yield 0/1')
    deferred = upstream_partition(plan, 1)['deferred']
    oracle_original = smoke.get('oracle', {}).get('checks', {}).get('upstream', {})
    if deferred and (oracle_original.get('ok') is not True
            or oracle_original.get('native_infrastructure_errors') or oracle_original.get('error')
            or any(oracle_original.get('statuses', {}).get(cid) != 'PASSED' for cid in deferred)):
        raise ValueError('Final reference has not actually passed every deferred original test')
    final = read(job / 'revision-final-review.json')
    if final.get('passed') is not True:
        raise ValueError('Revision final review has not passed')
    expected = {'plan_sha256': plan_digest(plan), 'material_sha256': digest_file(job / 'material.json'),
        'public_instruction_sha256': digest_file(job / 'instruction.md')}
    if any(final.get(key) != value for key, value in expected.items()):
        raise ValueError('Final review is not bound to current plan/material/public instructions')
    return expected


def export_revision(job, row, remote):
    job = Path(job)
    plan, material = read(job / 'round-plan.json'), read(job / 'material.json')
    canonical = _actual_row(row)
    source_record = read(job / 'source.json') if (job / 'source.json').exists() else row
    source_job = Path(row.get('source_job') or source_record.get('source_job') or job)
    source_context = read(job / 'generation-source.json') if (job / 'generation-source.json').exists() else read(source_job / 'generation-source.json')
    original = source_context.get('archived_original_task', source_context['original_task'])
    original_inventory = sorted(read(source_job / 'baseline.json')['runs']['round1']['statuses'])
    require_round_plan(plan, material=material, original_task=original, upstream_ids=original_inventory)
    approval_path = job / 'assertion-repair-approval.json'
    validate_revision_bindings(plan, material, read(job / 'spec.json'), remote.request,
        kind=canonical['kind'], receipt=read(approval_path) if approval_path.exists() else None,
        original_task=original)
    bindings = verify_export_gates(job, plan, material)
    from .kafka_runtime import profile_for,public_environment
    native_profile=profile_for(canonical,remote.request)
    if native_profile:bindings['native_runtime_profile_sha256']=native_profile['profile_sha256']
    env = read(job / 'environment.json')
    if not re.fullmatch(r'sha256:[a-f0-9]{64}', env.get('original_image_id', '')):
        raise ValueError('Original start image is not frozen')
    release_name=job.name
    target = ROOT / 'tasks/round2-expansion' / release_name
    public = ROOT / 'agent_tasks/round2-expansion' / release_name
    # A repaired logical task can have more than one sealed release. Preserve
    # the old bytes and give the new, independently approved binding its own
    # deterministic version across public/private directories and archive.
    prior = target / 'bundle-manifest.json'
    if prior.exists() and read(prior).get('bindings')!=bindings:
        version=hashlib.sha256(json.dumps(bindings,sort_keys=True).encode()).hexdigest()[:16]
        release_name=job.name+'-r-'+version
        target=ROOT/'tasks/round2-expansion'/release_name
        public=ROOT/'agent_tasks/round2-expansion'/release_name
        prior=target/'bundle-manifest.json'
    if prior.exists():
        receipt = read(prior)
        if receipt.get('bindings') != bindings:
            raise ValueError('Existing release contains different reviewed artifacts')
        return receipt['paths']
    if target.exists() or public.exists():
        raise ValueError('Unsealed release path already exists; use a fresh versioned job')
    private = target / 'evaluator'
    pipeline = private / 'pipeline'
    public.mkdir(parents=True)
    try:
        for name in ['round1', 'round2']:
            (public / name).mkdir()
        if canonical['kind'] == 'sweeper':
            from .new_bench_export import export_paths, bundle_yaml_controller
            old_public = export_paths(source_job)[0] / 'round1'
            if not (old_public / 'original-checkout.tar.gz').is_file():
                raise ValueError('Missing frozen SWEeper original checkout/runtime for export')
            shutil.copytree(old_public, public / 'round1', dirs_exist_ok=True)
            start = read(old_public / 'environment.json')
            start['original_image_id'] = env['original_image_id']
        else:
            start = dict(image=(env.get('original_pinned_image') or [canonical['original_image']])[0],
                image_id=env['original_image_id'], workspace='/app', network='none',
                start='original repository' if canonical['kind'] == 'deepswe' else 'empty workspace')
        (public / 'round1/instruction.md').write_text(plan['round1_instruction'], encoding='utf-8')
        start.update(public_environment(canonical,remote.request))
        save(public / 'round1/environment.json', start)
        (public / 'round2/instruction.md').write_text((job / 'instruction.md').read_text(encoding='utf-8'), encoding='utf-8')
        save(public / 'round2/environment.json', dict(start='solver_round1_completion',
            rule='Continue the same solver workspace and its own saved first-round image. Never reset to a reference completion.'))
        (public / 'README.md').write_text('Complete round1/instruction.md in its original environment, then continue '
            'the same conversation and your own workspace with round2/instruction.md. '
            'Private evaluation files must not enter either solver workspace.\n', encoding='utf-8')
        shutil.copytree(public, target / 'solver')
        (pipeline / 'sweflip').mkdir(parents=True)
        for source in (ROOT / 'sweflip').glob('*.py'):
            shutil.copyfile(source, pipeline / 'sweflip' / source.name)
        if canonical.get('source_directory'):
            directory = _relative(canonical['source_directory'])
            shutil.copytree(ROOT / directory, pipeline / directory,
                ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        elif canonical['kind'] != 'sweeper':
            raise ValueError('Canonical row has no frozen source_directory')
        wheels = ROOT / 'work/new-bench-runtime/wheels'
        if wheels.exists():
            shutil.copytree(wheels, pipeline / 'work/new-bench-runtime/wheels')
        if canonical['kind'] == 'sweeper':
            runtime = ROOT / 'benchmarks/sweeper-bench/src/runtime'
            shutil.copytree(runtime, pipeline / 'benchmarks/sweeper-bench/src/runtime',
                ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            bundle_yaml_controller(pipeline)
            for name in ['base-source.tar.gz', 'reference-source.tar.gz']:
                source = job / name if (job / name).exists() else source_job / name
                if source.exists():
                    shutil.copyfile(source, private / name)
        policy = ROOT / 'data/policy.json'
        if policy.exists():
            save(pipeline / 'data/policy.json', read(policy))
        request = deepcopy(remote.request)
        changed = {edit['path'] for edit in material.get('reference_edits', [])}
        changed |= set(material.get('reference_create_files', {})) | set(material.get('reference_delete_files', []))
        request['source_paths'] = sorted(set(request.get('source_paths', [])) | changed)
        request['controller_runtime_original_image_id'] = env['original_image_id']
        save(private / 'source.json', canonical)
        save(private / 'request.json', request)
        if native_profile:save(private/'native-runtime-profile.json',native_profile)
        save(private / 'reference-environment.json', env)
        save(private / 'material.json', hidden_material(material))
        save(private / 'round-plan.json', plan)
        save(private / 'canonical-upstream-ids.json', original_inventory)
        save(private / 'expected.json', {str(phase): phase_expected(plan, material, phase,
            upstream_ids=original_inventory) for phase in (1, 2)})
        # Keep full construction material only in a clearly separate private archive.
        save(private / 'construction-material.json', material)
        (private / 'original-instruction.md').write_text(original, encoding='utf-8')
        for name in ['spec.json', 'plan-approved.json', 'validated-review.json', 'publication.json',
                'grading_smoke.json', 'revision-final-review.json', 'runtime-config.json',
                'assertion-repair-approval.json', 'reference-completion-correction.json',
                'reference-completion-correction-approval.json']:
            source = job / name
            if not source.exists() and name == 'runtime-config.json':
                source = source_job / name
            if source.exists():
                shutil.copyfile(source, private / name)
        (private / 'grade.py').write_text('from pathlib import Path\nimport sys\n'
            'HERE = Path(__file__).resolve().parent\n'
            'sys.path.insert(0, str(HERE / "pipeline"))\n'
            'from sweflip.round_revision_export import main\n'
            'if __name__ == "__main__": main(default_package=HERE)\n', encoding='utf-8')
        (private / 'README.md').write_text('Private evaluator; never mount into a solver workspace.\n\n'
            'Run `python grade.py --phase 1 --image sha256:IMAGE_ID --host HOST` and '
            '`python grade.py --phase 2 --image sha256:IMAGE_ID --host HOST`. '
            'For active paired semantic gates also supply `--round1-image sha256:FIRST_IMAGE_ID`. '
            'Both images must be the solver\'s own immutable snapshots. Each suite uses a disposable clone; '
            'reference production edits are never installed. Deferred original tests are mandatory in phase 2.\n', encoding='utf-8')
        archive = ROOT / 'artifacts/round2-expansion' / (release_name + '.tar.gz')
        archive.parent.mkdir(parents=True, exist_ok=True)
        paths = dict(public=str(public), task=str(target), evaluator=str(private), archive=str(archive))
        save(target / 'bundle-manifest.json', dict(schema='sweflip.revised-two-round-bundle.v1',
            bindings=bindings, paths=paths, canonical_source=canonical['id'],
            logical_task_id=job.name,release_name=release_name,
            original_start_image_preserved=True, round2_uses_own_round1=True,
            solver_grader_applies_reference_edits=False))
        with tarfile.open(archive, 'w:gz') as tar:
            tar.add(target, arcname=release_name,
                filter=lambda entry: None if '__pycache__' in Path(entry.name).parts or entry.name.endswith('.pyc') else entry)
        save(job / 'revision-export.json', dict(paths=paths, bindings=bindings,
            archive_sha256=digest_file(archive), archive_bytes=archive.stat().st_size))
        return paths
    except Exception:
        # Keep a failed attempt for inspection; never mistake it for a sealed release.
        save(job / 'revision-export-failure.json', dict(public=str(public), target=str(target), sealed=False))
        raise


def _adapter(row):
    if row['kind'] == 'sweeper':
        from .sweeper_php_compat import sweeper_adapter
        return sweeper_adapter(row)
    if row['kind'] == 'deepswe':
        from .deepswe_remote import DeepSWERemote
        return DeepSWERemote
    from .new_bench_remote import E2ERemote
    return E2ERemote


def configure_solver_remote(package, job, row, host, image, phase):
    """Bind a native adapter to the solver image without reference preparation."""
    if not re.fullmatch(r'sha256:[a-f0-9]{64}', image):
        raise ValueError('Solver image must be a full immutable sha256 image ID')
    save(job / 'request.json', read(package / 'request.json'))
    from .kafka_runtime import profile_for
    selected=profile_for(row,read(package/'request.json'))
    profile_file=package/'native-runtime-profile.json'
    declared=read(profile_file) if profile_file.exists() else None
    if selected!=declared:raise ValueError('Packaged native runtime profile differs from its execution request')
    env = read(package / 'reference-environment.json')
    save(job / 'environment.json', env)
    remote = _adapter(row)(host, job, row, 'round-revision-solver-grading')
    observed = json.loads(remote.shell(['docker', 'image', 'inspect', image]))[0]['Id']
    if observed != image:
        raise ValueError('Solver image identity mismatch')
    remote.reference_image = image
    remote.base_image = image
    remote.request['controller_runtime_original_image_id'] = env['original_image_id']
    remote.request['enable_reviewed_subcase_retirements'] = phase == 2
    if row['kind'] == 'e2e':
        remote.request['trial_probe_setup_follow_official_driver'] = True
    if row['kind'] == 'sweeper':
        runtime = read(package / 'runtime-config.json')
        if runtime['original_image_id'] != env['original_image_id']:
            raise ValueError('SWEeper runtime is not the frozen original runtime')
        remote.original_runtime_config = dict(Entrypoint=runtime['entrypoint'], Cmd=runtime['command'])
        remote.browser_image = env['browser_image_id']
        observed_browser = json.loads(remote.shell(['docker', 'image', 'inspect', remote.browser_image]))[0]['Id']
        if observed_browser != remote.browser_image:
            raise ValueError('Frozen browser image identity mismatch')
        remote.request['trial_solver_snapshot'] = True
    return remote


def evaluate_revision_image(remote, plan, material, phase):
    """Native phase scoring; state=round1 deliberately means no source patch."""
    expected = phase_expected(plan, material, phase)
    if any(material.get(key) for key in ['reference_edits', 'reference_create_files', 'reference_delete_files']):
        raise ValueError('Grading material must contain no production reference edits')
    remote.request['enable_reviewed_subcase_retirements'] = phase == 2
    remote.sync(material)
    results = {group: remote.execute('test', 'round1', group, 'solver-' + group) for group in expected}
    scored = phase_result(expected, results)
    from .module_semantics_review import original_module_trace_score
    original_trace=original_module_trace_score(material,results.get('upstream',{}),image=remote.reference_image)
    if not original_trace['passed']:scored['passed']=False
    attestation_issues = {}
    from .kafka_runtime import profile_for,require_receipt
    native_profile=profile_for(getattr(remote,'row',{}),remote.request)
    if native_profile:
        for group,result in results.items():
            try:require_receipt(result.get('native_runtime_profile'),native_profile)
            except ValueError as error:attestation_issues[group]=[str(error)];scored['passed']=False
    if material.get('assertion_repairs'):
        from .e2e_worker import assertion_policy_hash
        approval = remote.request.get('assertion_repair_approval', {})
        policy = assertion_policy_hash(material['assertion_repairs'])
        effective = approval.get('effective_source_sha256', {}).get(str(phase), {})
        for group, result in results.items():
            attestation = result.get('executed_assertion_attestation', {})
            issues = []
            if (attestation.get('verified_after_native_execution') is not True
                    or attestation.get('phase') != phase or attestation.get('policy_sha256') != policy
                    or attestation.get('canonical_source_sha256') != approval.get('canonical_source_sha256')):
                issues.append('missing or mismatched executed phase assertion attestation')
            projected = attestation.get('embedded_unit_projections', {})
            regular = {name: value for name, value in effective.items() if name not in projected}
            if not effective or attestation.get('effective_source_sha256') != regular:
                issues.append('executed assertion hashes differ from approved phase')
            if getattr(remote,'row',{}).get('kind')=='sweeper':
                if attestation.get('workflow_source_bound_for_phase') is not True:
                    issues.append('missing executed workflow source binding')
                if group=='upstream':
                    from .sweeper_remote import yaml
                    workflows=yaml.safe_load(approval['canonical_test_files']['official_tests/workflows.yaml'])['workflows']
                    if (attestation.get('official_workflows_executed') is not True
                            or attestation.get('executed_workflow_ids')!=[w['id'] for w in workflows]):
                        issues.append('complete official workflows were not executed in order')
            for name, projection in projected.items():
                unit = approval.get('embedded_unit_approval', {}).get(name, {}).get('effective_units', {}).get(str(phase), {})
                if (name not in effective or not unit or projection.get('unit_sha256') != unit.get('sha256')
                        or projection.get('surrounding_production_bytes_preserved') is not True):
                    issues.append('executed embedded assertion unit differs from approved phase')
            if issues:
                attestation_issues[group] = issues
        if attestation_issues:
            scored['passed'] = False
    return dict(scored, reward=int(scored['passed']), phase=phase,
        expected=expected, checks=results, solver_image=remote.reference_image,
        reference_installed=False, native_state='round1',
        assertion_attestation_issues=attestation_issues,
        original_semantic_reviews={'module_trace':original_trace} if original_trace['required'] else {},
        native_runtime_profile=native_profile,
        deferred_original_required_in_round2=upstream_partition(plan, 1)['deferred'] if phase == 2 else [])


def semantic_gates(material):
    active = []
    for name, predicate, reviewer in SEMANTIC_GATES:
        module = importlib.import_module('sweflip.' + name)
        if getattr(module, predicate)(material):
            active.append((name, getattr(module, reviewer)))
    from .artifact_contract_evidence import requires_feral_artifact_review, solver_feral_artifact_review
    if requires_feral_artifact_review(material):
        active.append(('artifact_contract_review', solver_feral_artifact_review))
    return active


def grade_revision(package, *, phase, image, host, round1_image=None):
    package = Path(package).resolve()
    plan, material = read(package / 'round-plan.json'), read(package / 'material.json')
    row = read(package / 'source.json')
    require_round_plan(plan, material=material,
        upstream_ids=read(package / 'canonical-upstream-ids.json'),
        original_task=(package / 'original-instruction.md').read_text(encoding='utf-8'))
    approval_path = package / 'assertion-repair-approval.json'
    validate_revision_bindings(plan, material, read(package / 'spec.json'), read(package / 'request.json'),
        kind=row['kind'], receipt=read(approval_path) if approval_path.exists() else None,
        original_task=(package / 'original-instruction.md').read_text(encoding='utf-8'))
    if read(package / 'expected.json')[str(phase)] != phase_expected(plan, material, phase):
        raise ValueError('Exported phase obligations do not match round plan')
    job = package / 'grading-runs' / uuid.uuid4().hex
    job.mkdir(parents=True)
    remote = configure_solver_remote(package, job, row, host, image, phase)
    from .assertion_repairs import bind_exported_assertion_approval
    bind_exported_assertion_approval(remote, package, material)
    result = evaluate_revision_image(remote, plan, material, phase)
    active = semantic_gates(material) if phase == 2 else []
    if active:
        if not round1_image:
            result['semantic_reviews'] = {name: dict(passed=False,
                infrastructure_error='Actual paired solver round1 image is required; no reference substituted') for name, _ in active}
            result['reward'] = 0
            result['passed'] = False
        else:
            first_job = job / 'paired-round1'
            first = configure_solver_remote(package, first_job, row, host, round1_image, 1)
            bind_exported_assertion_approval(first, package, material)
            first.sync(material)
            first.execute('test', 'round1', 'p2p', 'solver-p2p')
            context = {'original_task': plan['round1_instruction']}
            spec = read(package / 'spec.json')
            reviews = {}
            for name, reviewer in active:
                try:
                    args = (job, context, spec, material, first_job / 'execution/solver-p2p', job / 'execution/solver-p2p')
                    kwargs = (dict(round1_image=round1_image, round2_image=image) if name == 'artifact_contract_review'
                        else dict(round2_native_state='round1', round1_semantics_required=False))
                    reviews[name] = reviewer(*args, **kwargs)
                except Exception as error:
                    reviews[name] = dict(passed=False, infrastructure_error=str(error), reference_installed=False)
            result['semantic_reviews'] = reviews
            result['passed'] = result['passed'] and all(value.get('passed') is True for value in reviews.values())
            result['reward'] = int(result['passed'])
    save(job / 'result.json', result)
    result['result_path'] = str(job / 'result.json')
    return result


def _entrypoint_call(package, phase, image, host, output, *, round1_image=None,
                     timeout=14400):
    """Run the delivered Python entrypoint with isolated module resolution."""
    from .windows_background import install
    install()
    package, output = Path(package).resolve(), Path(output).resolve()
    argv = [sys.executable, '-I', str(package / 'grade.py'), '--package', str(package),
        '--phase', str(phase), '--image', image, '--host', host, '--output', str(output)]
    if round1_image:
        argv += ['--round1-image', round1_image]
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        run = subprocess.run(argv, cwd=package, capture_output=True, text=True,
            encoding='utf-8', errors='replace', timeout=timeout)
    except subprocess.TimeoutExpired as error:
        save(output.with_suffix('.invocation.json'), dict(argv=argv, timed_out=True, timeout=timeout))
        raise RuntimeError('Exported grader timed out in phase ' + str(phase)) from error
    output.with_suffix('.stdout.log').write_text(run.stdout, encoding='utf-8')
    output.with_suffix('.stderr.log').write_text(run.stderr, encoding='utf-8')
    save(output.with_suffix('.invocation.json'), dict(argv=argv, returncode=run.returncode,
        module_resolution='python isolated mode; only delivered pipeline added by grade.py'))
    if run.returncode != 0 or not output.is_file():
        raise RuntimeError('Exported grader entrypoint failed in phase ' + str(phase) + ': ' + run.stderr[-3000:])
    result = read(output)
    module = Path(result.get('grader_module_path', '')).resolve()
    if module != (package / 'pipeline/sweflip/round_revision_export.py').resolve():
        raise ValueError('Entrypoint did not execute the delivered grading module')
    return result


def _delivered_identity(package):
    package = Path(package)
    files = [path for path in package.rglob('*') if path.is_file()
        and not any(part in {'grading-runs', '__pycache__'} for part in path.relative_to(package).parts)
        and path.name != 'entrypoint-verification.json' and not path.name.endswith('.pyc')]
    return hashlib.sha256(json.dumps({path.relative_to(package).as_posix(): digest_file(path)
        for path in sorted(files)}, sort_keys=True).encode('utf-8')).hexdigest()


def verify_revision_export(job, row, remote, delivery, *, timeout=14400):
    """Replay both real reference witnesses through the delivered grader.

    This is an entrypoint/package verification, not a solver trial.  The final
    witness is built in a new construction-only clone.  The delivered grader
    then evaluates its exact immutable image without installing those edits.
    """
    from .round_revision_remote import build_reference_snapshot
    job = Path(job)
    paths = delivery.get('paths', delivery)
    package = Path(paths['evaluator']).resolve()
    plan, material = read(job / 'round-plan.json'), read(job / 'material.json')
    bindings = verify_export_gates(job, plan, material)
    from .kafka_runtime import profile_for
    native_profile=profile_for(_actual_row(row),remote.request)
    if native_profile:bindings['native_runtime_profile_sha256']=native_profile['profile_sha256']
    if profile_for(_actual_row(row),read(package/'request.json'))!=native_profile:
        raise ValueError('Delivered runtime profile differs from construction')
    if native_profile:
        public=Path(paths['public'])/'round1/environment.json'
        if read(public).get('native_runtime_profile')!=native_profile:
            raise ValueError('Delivered solver runtime does not guarantee the native profile')
    if (read(package / 'round-plan.json') != plan or read(package / 'material.json') != hidden_material(material)
            or read(package / 'construction-material.json') != material):
        raise ValueError('Delivered plan or executable material differs from current reviewed candidate')
    approval_path = package / 'assertion-repair-approval.json'
    validate_revision_bindings(plan, read(package / 'material.json'), read(package / 'spec.json'),
        read(package / 'request.json'), kind=_actual_row(row)['kind'],
        receipt=read(approval_path) if approval_path.exists() else None,
        original_task=(package / 'original-instruction.md').read_text(encoding='utf-8'))
    reduced = read(job / 'reduced-reference.json')
    image1 = reduced.get('image_id')
    if not re.fullmatch(r'sha256:[a-f0-9]{64}', image1 or ''):
        raise ValueError('Missing exact immutable reduced reference witness')
    patch = {key: material.get(key, {} if key == 'reference_create_files' else [])
             for key in ['reference_edits', 'reference_create_files', 'reference_delete_files']}
    final = build_reference_snapshot(remote, image1, patch, label='export-final-round2')
    save(job / 'final-reference.json', final)
    image2 = final['image_id']
    identity = dict(bindings=bindings, delivered_sha256=_delivered_identity(package),
        reduced_image_id=image1, final_image_id=image2, host=remote.host)
    if native_profile:identity['native_runtime_profile']=native_profile
    receipt_path = job / 'entrypoint-verification.json'
    if receipt_path.exists():
        prior = read(receipt_path)
        if prior.get('passed') is True and prior.get('identity') == identity:
            return prior
    folder = job / 'entrypoint-verification'
    first = _entrypoint_call(package, 1, image1, remote.host, folder / 'round1.json', timeout=timeout)
    second = _entrypoint_call(package, 2, image2, remote.host, folder / 'round2.json',
        round1_image=image1, timeout=timeout)
    issues = []
    for phase, image, result in [(1, image1, first), (2, image2, second)]:
        expected = phase_expected(plan, material, phase)
        if result.get('phase') != phase or result.get('solver_image') != image:
            issues.append('phase ' + str(phase) + ' returned different phase/image')
        if result.get('reference_installed') is not False or result.get('native_state') != 'round1':
            issues.append('phase ' + str(phase) + ' did not use the patch-free solver path')
        if result.get('expected') != expected or not phase_result(expected, result.get('checks', {}))['passed']:
            issues.append('phase ' + str(phase) + ' native obligations did not pass')
        if result.get('reward') != 1 or result.get('passed') is not True:
            issues.append('phase ' + str(phase) + ' complete grader did not pass')
        if native_profile and result.get('native_runtime_profile')!=native_profile:
            issues.append('phase '+str(phase)+' used a different native runtime profile')
    active = {name for name, _ in semantic_gates(hidden_material(material))}
    actual = second.get('semantic_reviews', {})
    if not active.issubset(actual) or any(actual.get(name, {}).get('passed') is not True for name in active):
        issues.append('required delivered semantic gates did not all execute and pass')
    receipt = dict(passed=not issues, identity=identity, issues=issues,
        round1=first, round2=second, invocation='exported grade.py via python -I',
        verification_kind='reference witnesses through actual delivered grader; not agent rollouts',
        required_semantic_gates=sorted(active), reference_edits_applied_by_grader=False)
    save(receipt_path, receipt)
    if issues:
        raise ValueError('Exported entrypoint verification failed: ' + '; '.join(issues))
    save(package / 'entrypoint-verification.json', receipt)
    # Verification evidence is part of the delivered archive as well.
    archive = Path(paths['archive'])
    target = Path(paths['task'])
    with tarfile.open(archive, 'w:gz') as tar:
        tar.add(target, arcname=target.name,
            filter=lambda entry: None if '__pycache__' in Path(entry.name).parts or entry.name.endswith('.pyc') else entry)
    export_receipt = read(job / 'revision-export.json')
    export_receipt.update(entrypoint_verified=True, entrypoint_verification=str(receipt_path),
        archive_sha256=digest_file(archive), archive_bytes=archive.stat().st_size)
    save(job / 'revision-export.json', export_receipt)
    return receipt


def main(default_package=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--package', type=Path, default=default_package)
    parser.add_argument('--phase', type=int, choices=[1, 2], required=True)
    parser.add_argument('--image', required=True)
    parser.add_argument('--host', required=True)
    parser.add_argument('--round1-image')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.package is None:
        parser.error('--package is required')
    result = grade_revision(args.package, phase=args.phase, image=args.image,
        host=args.host, round1_image=args.round1_image)
    result['grader_module_path'] = str(Path(__file__).resolve())
    if args.output is not None:
        save(args.output, result)
    # This JSON protocol must also work under an isolated Windows interpreter
    # whose stdout uses the local code page. Escapes preserve all Unicode IDs.
    print(json.dumps(result, ensure_ascii=True))


if __name__ == '__main__':
    main()
