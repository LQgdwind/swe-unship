"""Grade an actual solver image without installing the reference completion."""
import argparse
import json
from pathlib import Path
import sys
import uuid

HERE = Path(__file__).resolve().parent
PIPELINE = HERE / 'pipeline'
if not PIPELINE.exists():
    PIPELINE = HERE.parent
sys.path.insert(0, str(PIPELINE))
from sweflip.bulk_review import save
from sweflip.new_bench_remote import E2ERemote
from sweflip.assertion_repairs import bind_exported_assertion_approval


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def reward_for(checks, expected):
    return int(all(record.get('ok') and not record.get('native_infrastructure_errors')
        and all(record.get('statuses', {}).get(node) == 'PASSED' for node in expected[group])
        for group, record in checks.items()) and set(checks) == set(expected))


def configure_probe_setup(remote, row):
    """Match E2E's official driver on the actual installed solver product."""
    if row['kind'] == 'e2e':
        remote.request['trial_probe_setup_follow_official_driver'] = True


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--package', type=Path, default=HERE)
    p.add_argument('--image', required=True, help='Actual solver completion image on the evaluation host')
    p.add_argument('--round1-image',help='Same solver\'s saved first-round image, required for conditional artifact preservation')
    p.add_argument('--host', required=True)
    args = p.parse_args()
    package = args.package.resolve()
    row = read(package / 'source.json')
    job = package / 'grading-runs' / uuid.uuid4().hex
    job.mkdir(parents=True)
    save(job / 'request.json', read(package / 'request.json'))
    if row['kind'] == 'sweeper':
        from sweflip.sweeper_php_compat import sweeper_adapter
        adapter = sweeper_adapter(row)
    elif row['kind'] == 'deepswe':
        from sweflip.deepswe_remote import DeepSWERemote
        adapter = DeepSWERemote
    else:
        adapter = E2ERemote
    remote = adapter(args.host, job, row, 'new-bench-solver-grading')
    remote.request['controller_runtime_original_image_id']=read(package/'reference-environment.json')['original_image_id']
    configure_probe_setup(remote, row)
    # Candidate image is the ONLY product source used during this evaluation.
    # Reference preparation, archive extraction and deletion edits are unused.
    remote.reference_image = args.image
    remote.request['enable_reviewed_subcase_retirements'] = True
    if row['kind'] == 'sweeper':
        env = read(package / 'reference-environment.json')
        runtime = read(package / 'runtime-config.json')
        if runtime['original_image_id'] != env['original_image_id']:
            raise RuntimeError('Product startup metadata differs from the frozen original image')
        remote.original_runtime_config = dict(Entrypoint=runtime['entrypoint'], Cmd=runtime['command'])
        remote.browser_image = env['browser_pinned_image'][0]
        remote.base_image = args.image
        remote.pull(remote.browser_image)
        from sweflip.registry_transport import inspect
        browser = inspect(remote, remote.browser_image)
        if browser['Id'] != env['browser_image_id']:
            raise RuntimeError('Evaluation browser differs from the frozen original image')
        remote.browser_image = browser['Id']
    material=read(package/'material.json')
    from sweflip.reference_completion_correction import packaged_correction_metadata
    reference_correction=packaged_correction_metadata(package,read(package/'reference-environment.json'))
    bind_exported_assertion_approval(remote,package,material)
    remote.sync(material)
    expected = read(package / 'expected.json')
    nodes = {**expected['groups'], 'upstream': expected['original_tests']}
    checks = {group: remote.execute('test', 'round1', group, 'grade-' + group) for group in nodes}
    artifact_review=None
    from sweflip.artifact_contract_evidence import requires_feral_artifact_review,solver_feral_artifact_review
    if requires_feral_artifact_review(material):
        if not args.round1_image:
            artifact_review=dict(passed=False,infrastructure_error='Missing the actual paired solver round1 image for conditional artifact preservation; no reference substituted')
        else:
            first=job/'round1-artifact-evaluation';first.mkdir(exist_ok=True)
            save(first/'request.json',read(package/'request.json'))
            first_remote=adapter(args.host,first,row,'new-bench-solver-grading')
            configure_probe_setup(first_remote, row)
            first_remote.reference_image=args.round1_image
            first_remote.request['enable_reviewed_subcase_retirements']=False
            bind_exported_assertion_approval(first_remote,package,material)
            first_remote.sync(material)
            first_remote.execute('test','round1','p2p','solver-round1-p2p')
            original=(PIPELINE/row['original_task']).read_text(encoding='utf-8')
            try:
                artifact_review=solver_feral_artifact_review(job,{'original_task':original},read(package/'spec.json'),
                    material,first/'execution/solver-round1-p2p',job/'execution/grade-p2p',
                    round1_image=args.round1_image,round2_image=args.image)
            except (ValueError,OSError) as error:
                artifact_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
    result = dict(reward=reward_for(checks, nodes), checks=checks,
        assertion_contract_corrected=bool(read(package/'material.json').get('assertion_repairs')),
        evaluation_protocol_corrected=bool(remote.request.get('evaluation_build_gate')),
        reference_completion_corrected=bool(reference_correction),reference_completion_correction=reference_correction,
        original_benchmark_score_equivalent=not bool(material.get('assertion_repairs') or remote.request.get('evaluation_build_gate') or reference_correction),
        solver_image=args.image, host=args.host, reference_installed=False)
    if artifact_review is not None:
        result['artifact_contract_review']=artifact_review
        result['reward']=int(result['reward']==1 and artifact_review.get('passed') is True)
    from sweflip.source_cleanup_review import requires_cleanup_review,review_cleanup_sources
    if requires_cleanup_review(material):
        cleanup=dict(passed=False,infrastructure_error='Actual paired solver round1 image is required; no reference substituted')
        if args.round1_image:
            first=job/'round1-source-evaluation';first.mkdir(exist_ok=True)
            save(first/'request.json',read(package/'request.json'))
            first_remote=adapter(args.host,first,row,'new-bench-solver-grading')
            configure_probe_setup(first_remote, row)
            first_remote.reference_image=args.round1_image
            bind_exported_assertion_approval(first_remote,package,material)
            first_remote.sync(material)
            first_remote.execute('test','round1','p2p','solver-round1-p2p')
            original=(PIPELINE/row['original_task']).read_text(encoding='utf-8')
            try:
                cleanup=review_cleanup_sources(job,{'original_task':original},read(package/'spec.json'),
                    material,first/'execution/solver-round1-p2p',job/'execution/grade-p2p',
                    round2_native_state='round1',round1_semantics_required=False)
            except (ValueError,OSError) as error:
                cleanup=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
        result['source_cleanup_review']=cleanup
        result['reward']=int(result['reward']==1 and cleanup.get('passed') is True)
    from sweflip.module_semantics_review import requires_module_semantics,review_module_sources
    if requires_module_semantics(material):
        module_review=dict(passed=False,infrastructure_error='Actual paired solver round1 image required; no reference substituted')
        if args.round1_image:
            first=job/'round1-module-evaluation';first.mkdir(exist_ok=True)
            save(first/'request.json',read(package/'request.json'))
            first_remote=adapter(args.host,first,row,'new-bench-solver-grading')
            configure_probe_setup(first_remote, row)
            first_remote.reference_image=args.round1_image
            bind_exported_assertion_approval(first_remote,package,material)
            first_remote.sync(material)
            first_remote.execute('test','round1','p2p','solver-round1-p2p')
            original=(PIPELINE/row['original_task']).read_text(encoding='utf-8')
            try:
                module_review=review_module_sources(job,{'original_task':original},read(package/'spec.json'),
                    material,first/'execution/solver-round1-p2p',job/'execution/grade-p2p',
                    round2_native_state='round1',round1_semantics_required=False)
            except (ValueError,OSError) as error:
                module_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
        result['module_semantics_review']=module_review
        result['reward']=int(result['reward']==1 and module_review.get('passed') is True)
    from sweflip.pest_semantics_review import requires_pest_semantics,review_pest_sources
    if requires_pest_semantics(material):
        pest_review=dict(passed=False,infrastructure_error='Actual paired solver round1 image required; no reference substituted')
        if args.round1_image:
            first=job/'round1-pest-evaluation';first.mkdir(exist_ok=True)
            save(first/'request.json',read(package/'request.json'))
            first_remote=adapter(args.host,first,row,'new-bench-solver-grading')
            configure_probe_setup(first_remote, row)
            first_remote.reference_image=args.round1_image
            bind_exported_assertion_approval(first_remote,package,material)
            first_remote.sync(material)
            first_remote.execute('test','round1','p2p','solver-round1-p2p')
            original=(PIPELINE/row['original_task']).read_text(encoding='utf-8')
            try:
                pest_review=review_pest_sources(job,{'original_task':original},read(package/'spec.json'),
                    material,first/'execution/solver-round1-p2p',job/'execution/grade-p2p',
                    round2_native_state='round1',round1_semantics_required=False)
            except (ValueError,OSError) as error:
                pest_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
        result['pest_semantics_review']=pest_review
        result['reward']=int(result['reward']==1 and pest_review.get('passed') is True)
    from sweflip.pysmt_cnf_semantics_review import requires_pysmt_cnf_semantics,review_pysmt_cnf_sources
    if requires_pysmt_cnf_semantics(material):
        cnf_review=dict(passed=False,infrastructure_error='Actual paired solver round1 image required; no reference substituted')
        if args.round1_image:
            first=job/'round1-cnf-evaluation';first.mkdir(exist_ok=True)
            save(first/'request.json',read(package/'request.json'))
            first_remote=adapter(args.host,first,row,'new-bench-solver-grading')
            configure_probe_setup(first_remote, row)
            first_remote.reference_image=args.round1_image
            bind_exported_assertion_approval(first_remote,package,material)
            first_remote.sync(material)
            first_remote.execute('test','round1','p2p','solver-round1-p2p')
            original=(PIPELINE/row['original_task']).read_text(encoding='utf-8')
            try:
                cnf_review=review_pysmt_cnf_sources(job,{'original_task':original},read(package/'spec.json'),
                    material,first/'execution/solver-round1-p2p',job/'execution/grade-p2p',
                    round2_native_state='round1',round1_semantics_required=False)
            except (ValueError,OSError) as error:
                cnf_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
        result['pysmt_cnf_semantics_review']=cnf_review
        result['reward']=int(result['reward']==1 and cnf_review.get('passed') is True)
    from sweflip.mongita_boundary_semantics_review import requires_mongita_boundary_semantics,review_mongita_boundary_sources
    if requires_mongita_boundary_semantics(material):
        mongita_review=dict(passed=False,infrastructure_error='Actual paired solver round1 image required; no reference substituted')
        if args.round1_image:
            first=job/'round1-mongita-evaluation';first.mkdir(exist_ok=True)
            save(first/'request.json',read(package/'request.json'))
            first_remote=adapter(args.host,first,row,'new-bench-solver-grading')
            configure_probe_setup(first_remote, row)
            first_remote.reference_image=args.round1_image
            bind_exported_assertion_approval(first_remote,package,material)
            first_remote.sync(material)
            first_remote.execute('test','round1','p2p','solver-round1-p2p')
            original=(PIPELINE/row['original_task']).read_text(encoding='utf-8')
            try:
                mongita_review=review_mongita_boundary_sources(job,{'original_task':original},read(package/'spec.json'),
                    material,first/'execution/solver-round1-p2p',job/'execution/grade-p2p',
                    round2_native_state='round1',round1_semantics_required=False)
            except (ValueError,OSError) as error:
                mongita_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
        result['mongita_boundary_semantics_review']=mongita_review
        result['reward']=int(result['reward']==1 and mongita_review.get('passed') is True)
    from sweflip.invoke_call_semantics_review import requires_invoke_call_semantics,review_invoke_call_sources
    if requires_invoke_call_semantics(material):
        invoke_review=dict(passed=False,infrastructure_error='Actual paired solver round1 image required; no reference substituted')
        if args.round1_image:
            first=job/'round1-invoke-evaluation';first.mkdir(exist_ok=True)
            save(first/'request.json',read(package/'request.json'))
            first_remote=adapter(args.host,first,row,'new-bench-solver-grading')
            configure_probe_setup(first_remote, row)
            first_remote.reference_image=args.round1_image
            bind_exported_assertion_approval(first_remote,package,material)
            first_remote.sync(material)
            first_remote.execute('test','round1','p2p','solver-round1-p2p')
            original=(PIPELINE/row['original_task']).read_text(encoding='utf-8')
            try:
                invoke_review=review_invoke_call_sources(job,{'original_task':original},read(package/'spec.json'),
                    material,first/'execution/solver-round1-p2p',job/'execution/grade-p2p',
                    round2_native_state='round1',round1_semantics_required=False)
            except (ValueError,OSError) as error:
                invoke_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
        result['invoke_call_semantics_review']=invoke_review
        result['reward']=int(result['reward']==1 and invoke_review.get('passed') is True)
    from sweflip.mobly_barrier_semantics_review import requires_mobly_barrier_semantics,review_mobly_barrier_sources
    if requires_mobly_barrier_semantics(material):
        mobly_review=dict(passed=False,infrastructure_error='Actual paired solver round1 image required; no reference substituted')
        if args.round1_image:
            first=job/'round1-mobly-evaluation';first.mkdir(exist_ok=True)
            save(first/'request.json',read(package/'request.json'))
            first_remote=adapter(args.host,first,row,'new-bench-solver-grading')
            configure_probe_setup(first_remote, row)
            first_remote.reference_image=args.round1_image
            bind_exported_assertion_approval(first_remote,package,material)
            first_remote.sync(material)
            first_remote.execute('test','round1','p2p','solver-round1-p2p')
            original=(PIPELINE/row['original_task']).read_text(encoding='utf-8')
            try:
                mobly_review=review_mobly_barrier_sources(job,{'original_task':original},read(package/'spec.json'),
                    material,first/'execution/solver-round1-p2p',job/'execution/grade-p2p',
                    round2_native_state='round1',round1_semantics_required=False)
            except (ValueError,OSError) as error:
                mobly_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
        result['mobly_barrier_semantics_review']=mobly_review
        result['reward']=int(result['reward']==1 and mobly_review.get('passed') is True)
    from sweflip.actionlint_diagnostic_semantics_review import requires_actionlint_diagnostic_semantics,review_actionlint_diagnostics
    if requires_actionlint_diagnostic_semantics(material):
        actionlint_review=dict(passed=False,infrastructure_error='Actual paired solver round1 image required; no reference substituted')
        if args.round1_image:
            first=job/'round1-actionlint-evaluation';first.mkdir(exist_ok=True)
            save(first/'request.json',read(package/'request.json'))
            first_remote=adapter(args.host,first,row,'new-bench-solver-grading')
            configure_probe_setup(first_remote, row)
            first_remote.reference_image=args.round1_image
            bind_exported_assertion_approval(first_remote,package,material)
            first_remote.sync(material)
            first_remote.execute('test','round1','p2p','solver-round1-p2p')
            original=(PIPELINE/row['original_task']).read_text(encoding='utf-8')
            try:
                actionlint_review=review_actionlint_diagnostics(job,{'original_task':original},read(package/'spec.json'),
                    material,first/'execution/solver-round1-p2p',job/'execution/grade-p2p',
                    round2_native_state='round1',round1_semantics_required=False)
            except (ValueError,OSError) as error:
                actionlint_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
        result['actionlint_diagnostic_semantics_review']=actionlint_review
        result['reward']=int(result['reward']==1 and actionlint_review.get('passed') is True)
    from sweflip.beaker_hmac_semantics_review import requires_beaker_hmac_semantics,review_beaker_hmac_sources
    if requires_beaker_hmac_semantics(material):
        beaker_review=dict(passed=False,infrastructure_error='Actual paired solver round1 image required; no reference substituted')
        if args.round1_image:
            first=job/'round1-beaker-evaluation';first.mkdir(exist_ok=True)
            save(first/'request.json',read(package/'request.json'))
            first_remote=adapter(args.host,first,row,'new-bench-solver-grading')
            configure_probe_setup(first_remote, row)
            first_remote.reference_image=args.round1_image
            bind_exported_assertion_approval(first_remote,package,material)
            first_remote.sync(material)
            first_remote.execute('test','round1','p2p','solver-round1-p2p')
            original=(PIPELINE/row['original_task']).read_text(encoding='utf-8')
            try:
                beaker_review=review_beaker_hmac_sources(job,{'original_task':original},read(package/'spec.json'),
                    material,first/'execution/solver-round1-p2p',job/'execution/grade-p2p',
                    round2_native_state='round1',round1_semantics_required=False)
            except (ValueError,OSError) as error:
                beaker_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
        result['beaker_hmac_semantics_review']=beaker_review
        result['reward']=int(result['reward']==1 and beaker_review.get('passed') is True)
    from sweflip.openapi_unknown_semantics_review import requires_openapi_unknown_semantics,review_openapi_unknown_sources
    if requires_openapi_unknown_semantics(material):
        openapi_review=dict(passed=False,infrastructure_error='Actual paired solver round1 image required; no reference substituted')
        if args.round1_image:
            first=job/'round1-openapi-evaluation';first.mkdir(exist_ok=True)
            save(first/'request.json',read(package/'request.json'))
            first_remote=adapter(args.host,first,row,'new-bench-solver-grading')
            configure_probe_setup(first_remote, row)
            first_remote.reference_image=args.round1_image
            bind_exported_assertion_approval(first_remote,package,material)
            first_remote.sync(material)
            first_remote.execute('test','round1','p2p','solver-round1-p2p')
            original=(PIPELINE/row['original_task']).read_text(encoding='utf-8')
            try:
                openapi_review=review_openapi_unknown_sources(job,{'original_task':original},read(package/'spec.json'),
                    material,first/'execution/solver-round1-p2p',job/'execution/grade-p2p',
                    round2_native_state='round1',round1_semantics_required=False)
            except (ValueError,OSError) as error:
                openapi_review=dict(passed=False,infrastructure_error=str(error),reference_installed=False)
        result['openapi_unknown_semantics_review']=openapi_review
        result['reward']=int(result['reward']==1 and openapi_review.get('passed') is True)
    save(job / 'grade.json', result)
    print(json.dumps(dict(reward=result['reward'], evidence=str(job / 'grade.json'))))


if __name__ == '__main__':
    main()
