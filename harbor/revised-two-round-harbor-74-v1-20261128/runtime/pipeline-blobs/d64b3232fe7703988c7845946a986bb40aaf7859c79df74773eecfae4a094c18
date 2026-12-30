"""Export a real milestone DAG overlay, with a native graded final stage."""
import csv
import hashlib
import io
import json
from pathlib import Path
import shlex
import shutil
import tarfile
import uuid
from .bulk_review import save
from .milestone_sources import SNAPSHOT, ROOT


def evaluator_runtime_args(request):
    """Preserve the official testcontainers launch contract in exported smoke runs."""
    if any(config.get('requires_docker_socket') for config in request.get('native_configs', [])):
        return ['--network', 'host', '--mount',
                'type=bind,src=/var/run/docker.sock,dst=/var/run/docker.sock',
                '-e', 'TESTCONTAINERS_RYUK_DISABLED=true']
    return []


def evaluator_test_config(request):
    return [{'name': 'default', 'test_states': ['start', 'end'], 'framework': 'pytest',
             'test_cmd': 'python3 /opt/sweflip/native_report.py /output/{output_file}',
             'requires_docker_socket': bool(evaluator_runtime_args(request)),
             'description': 'Actual native framework results normalized by the frozen official parsers; includes P2F audit probes'}]


def cached_overlay_smoke(job, name, identity):
    """Reject unbound/changed smoke evidence without losing failed executions."""
    local = job / ('overlay-smoke-' + name + '.json')
    receipt = job / ('overlay-smoke-' + name + '-execution.json')
    if local.exists() and receipt.exists():
        evidence = json.loads(receipt.read_text(encoding='utf-8'))
        digest = hashlib.sha256(local.read_bytes()).hexdigest()
        if evidence.get('identity') == identity and evidence.get('result_sha256') == digest:
            return json.loads(local.read_text(encoding='utf-8'))
    if local.exists() or receipt.exists():
        history = job / 'execution-history' / ('overlay-smoke-' + name) / uuid.uuid4().hex
        history.mkdir(parents=True)
        for path in [local, receipt]:
            if path.exists():
                shutil.move(str(path), str(history / path.name))
    return None

BAKE = '''import json,os,subprocess
from pathlib import Path
from worker import apply_material
root=Path('/opt/sweflip')
request=json.loads((root/'request.json').read_text())
material=json.loads((root/'reference-full.json').read_text())
if request.get('runtime_compatibility'):
    from runtime_compat import ensure
    environment=dict(os.environ,http_proxy='http://10.0.0.4:3128',https_proxy='http://10.0.0.4:3128')
    ensure(request['runtime_compatibility'],environment)
os.chdir(request['repository_root'])
os.environ['GIT_AUTHOR_DATE']='2026-11-13T00:00:00+00:00'
os.environ['GIT_COMMITTER_DATE']='2026-11-13T00:00:00+00:00'
def git(*args):
    return subprocess.check_output(['git',*args],text=True).strip()
if request.get('construction_scope') == 'complete_workspace':
    from full_reference import assemble
    assemble(request,Path(request['repository_root']),root,
             json.loads((root/'upstream/metadata.json').read_text()))
git('checkout','--detach',request['end_ref'])
apply_material(material,'round1')
git('config','user.name','SWE Flip reference builder')
git('config','user.email','sweflip@localhost')
tests=list(material['test_files'])+[e['path'] for e in material.get('test_edits',[])]
git('add','--',*tests)
git('commit','--allow-empty','-m','Start state for sweflip_final: freeze final milestone contract probes')
git('tag','-f','milestone-sweflip_final-start')
start=git('rev-parse','HEAD')
apply_material({**material,'test_files':{},'test_edits':[]},'round2')
paths=[e['path'] for e in material.get('reference_edits',[])]+list(material.get('reference_create_files',{}))+material.get('reference_delete_files',[])
git('add','-A','--',*paths)
git('commit','--allow-empty','-m','End state for sweflip_final: reference final addition and retirement')
git('tag','-f','milestone-sweflip_final-end')
end=git('rev-parse','HEAD')
git('checkout','--detach','milestone-sweflip_final-start')
(root/'image-manifest.json').write_text(json.dumps({'start':start,'end':end}))
(root/'reference-full.json').unlink()
(root/'bake.py').unlink()
'''

NATIVE_REPORT = '''import json,os,subprocess,sys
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
'''


def audit_dependencies(job, target):
    """Check reference evidence using the same original obligation policy."""
    import hashlib
    sequence = json.loads((target / 'sequence.json').read_text(encoding='utf-8'))
    if sequence.get('construction_scope') == 'complete_workspace':
        baseline_file = job / 'baseline.json'
        baseline = json.loads(baseline_file.read_text(encoding='utf-8')) if baseline_file.exists() else {}
        run = baseline.get('runs', {}).get('round1', {})
        stages = baseline.get('original_stage_tests', {})
        upstream = target / 'tests/payload/upstream'
        filters_file = upstream / 'original-official-filter-provenance.json'
        filters = json.loads(filters_file.read_text(encoding='utf-8')) if filters_file.exists() else {}
        excluded = set(filters.get('excluded_ids', []))
        request = json.loads((job / 'request.json').read_text(encoding='utf-8'))
        retired = {n for entry in request.get('original_contract_supersessions', [])
                   for n in entry['original_ids']}
        replacements = {n for entry in request.get('original_contract_supersessions', [])
                        for n in entry['replacement_ids']}
        context = json.loads((job / 'context.json').read_text(encoding='utf-8'))
        effective = {n for nodes in context.get('original_tests', {}).values() for n in nodes}
        historical = {n for groups in stages.values() for nodes in groups.values() for n in nodes}
        from .full_milestone import mandatory_preservation_obligations
        preservation = set(mandatory_preservation_obligations(upstream, []))
        policy_matches = bool(effective) and effective == ((historical - excluded - retired)
                                                          | replacements | preservation)
        replacement_failures = {n: run.get('statuses', {}).get(n, 'MISSING') for n in replacements
                                if run.get('statuses', {}).get(n) != 'PASSED'}
        preservation_failures = {n: run.get('statuses', {}).get(n, 'MISSING') for n in preservation
                                 if run.get('statuses', {}).get(n) != 'PASSED'}
        checks = []
        for stage in sequence['dependency_evidence_required']:
            original = {n for nodes in stages.get(stage, {}).values() for n in nodes}
            required = original & effective
            wrong = {n: run.get('statuses', {}).get(n, 'MISSING') for n in required
                     if run.get('statuses', {}).get(n) != 'PASSED'}
            checks.append({'stage': stage, 'required_count': len(required), 'wrong': wrong,
                           'official_exclusions': sorted(original & excluded),
                           'superseded_by_original_stages': sorted(original & retired),
                           'passed': stage in stages and not wrong})
        audit = {'passed': bool(run.get('ok')) and not run.get('native_infrastructure_errors')
                 and not baseline.get('completed_baseline_issues', ['unchecked'])
                 and policy_matches and not replacement_failures and not preservation_failures
                 and bool(checks) and all(c['passed'] for c in checks),
                 'construction_scope': 'complete_workspace',
                 'validation_scope': 'all effective final original obligations on the complete original-contract reference; historical per-stage scores remain unchanged',
                 'obligation_policy_matches': policy_matches,
                 'effective_original_count': len(effective),
                 'replacement_contract_failures': replacement_failures,
                 'mandatory_preservation_count': len(preservation),
                 'mandatory_preservation_failures': preservation_failures,
                 'original_stage_checks': checks, 'unreproducible_ancestors': [],
                 'solver_rollout_verified': False,
                 'baseline_sha256': hashlib.sha256(baseline_file.read_bytes()).hexdigest() if baseline_file.exists() else None}
        save(job / 'dependency-audit.json', audit)
        save(target / 'dependency-audit.json', audit)
        return audit
    checks = []
    for stage in sequence['dependency_evidence_required']:
        source = sequence['workspace'] + '/' + stage
        key = 'milestone-' + hashlib.sha256(source.encode()).hexdigest()[:16]
        evidence = job.parent / key / 'baseline.json'
        baseline = json.loads(evidence.read_text(encoding='utf-8')) if evidence.exists() else {}
        status_path = job.parent / key / 'status.json'
        state = json.loads(status_path.read_text(encoding='utf-8')) if status_path.exists() else {}
        source_audit_path = job.parent / key / 'source-reproduction-audit/decision.json'
        source_audit = json.loads(source_audit_path.read_text(encoding='utf-8')) if source_audit_path.exists() else {}
        source_defect = (source_audit.get('decision') == 'rejected_source_reproduction'
                         and bool(source_audit.get('source_commit'))
                         and source_audit['source_commit'] == baseline.get('runs', {}).get('round1', {}).get('head_commit'))
        checks.append({'source': source, 'job': key,
                       'passed': bool(baseline.get('runs', {}).get('round1', {}).get('ok'))
                                 and not baseline.get('completed_baseline_issues', ['not checked']),
                       'source_status': state.get('status', 'pending'),
                       'independently_proven_source_defect': source_defect, 'evidence': str(evidence)})
    audit = {'passed': all(c['passed'] for c in checks), 'scored_ancestor_checks': checks,
             'unreproducible_ancestors': [c['source'] for c in checks if not c['passed']
                                         and (c['source_status'] == 'rejected_source_reproduction'
                                              or c['independently_proven_source_defect'])],
             'unscored_ancestors': json.loads((target / 'sequence.json').read_text(encoding='utf-8')).get('unscored_original_stages', [])}
    save(job / 'dependency-audit.json', audit)
    save(target / 'dependency-audit.json', audit)
    return audit


def filtered_csv(source, destination, keep):
    if not source.exists():
        return
    with source.open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = reader.fieldnames
    rows = [r for r in rows if (r.get('id') in keep if 'id' in fields else
                               r.get('source_id') in keep and r.get('target_id') in keep)]
    with destination.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        writer.writerows(rows)


def export_overlay(job, remote, target, context, material):
    job, target = Path(job), Path(target)
    request = remote.request
    final_parents = request.get('final_parents') or [request['stage_chain'][-1]['id']]
    workspace_name = context['instance_id'].split('/')[0]
    original = SNAPSHOT / workspace_name
    overlay_root = target / 'milestone-data'
    workspace = overlay_root / workspace_name
    workspace.mkdir(parents=True, exist_ok=True)
    keep = {s['id'] for s in request['stage_chain']}
    metadata = json.loads((original / 'metadata.json').read_text(encoding='utf-8'))
    metadata['repo_name'] = context['repo']
    metadata['milestones'] = [s for s in metadata['milestones'] if s['id'] in keep]
    if request.get('subdag_scope'):
        scoped_parents = {s['id']: s['parents'] for s in request['stage_chain']}
        for stage in metadata['milestones']:
            stage['parent_milestones'] = scoped_parents[stage['id']]
    selected_file = original / 'selected_milestone_ids.txt'
    original_selected = set(selected_file.read_text().splitlines()) if selected_file.exists() else set(keep)
    selected = [s['id'] for s in request['stage_chain'] if s['id'] in original_selected]
    # Repository-wide evaluator hooks live alongside the stage directories.
    # Preserve their exact upstream bytes as well as the per-stage payloads.
    for path in (original / 'dockerfiles').iterdir():
        if path.is_file():
            destination = workspace / 'dockerfiles' / path.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
    for stage in keep:
        for folder in ['srs', 'dockerfiles', 'test_results']:
            path = original / folder / stage
            if path.exists():
                shutil.copytree(path, workspace / folder / stage, dirs_exist_ok=True)
    for name in ['milestones.csv', 'dependencies.csv', 'additional_dependencies.csv']:
        filtered_csv(original / name, workspace / name, keep)
    for path in (SNAPSHOT / 'config').glob('*'):
        if path.is_file():
            dest = overlay_root / 'config' / path.name
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(path, dest)
    # A derived stage may make an upstream-excluded resource editable (for
    # example en_EN.json). Capture and evaluation must use the same scope.
    import yaml
    from .capture_contract import preserve_required_sources
    repo_config_path = overlay_root / 'config' / (workspace_name + '.yaml')
    repo_config = yaml.safe_load(repo_config_path.read_text(encoding='utf-8'))
    if preserve_required_sources(metadata, repo_config, material):
        repo_config_path.write_text(yaml.safe_dump(repo_config, sort_keys=False), encoding='utf-8')
    final = 'sweflip_final'
    stage_dir = workspace / 'dockerfiles' / final
    stage_dir.mkdir(parents=True, exist_ok=True)
    payload = stage_dir / 'payload'
    shutil.copytree(target / 'tests/payload', payload, dirs_exist_ok=True)
    installed = {**material, 'reference_edits': [], 'reference_create_files': {}, 'reference_delete_files': [],
                 'test_files': {}, 'test_edits': []}
    save(payload / 'material.json', installed)
    save(payload / 'reference-full.json', material)
    save(payload / 'request.json', {**request, 'repository_root': context['repository_root'], 'prepared_baseline': True})
    (payload / 'bake.py').write_text(BAKE, encoding='utf-8')
    (payload / 'native_report.py').write_text(NATIVE_REPORT, encoding='utf-8')
    env_record = json.loads((job / 'environment.json').read_text())
    pin = env_record['pinned_image']
    bootstrap = ('RUN http_proxy=http://10.0.0.4:3128 https_proxy=http://10.0.0.4:3128 sh -c '
                 + shlex.quote(env_record['runtime_bootstrap']) + '\n') if env_record.get('runtime_bootstrap') else ''
    (stage_dir / 'Dockerfile').write_text('FROM ' + pin + '\n' + bootstrap + 'COPY payload /opt/sweflip\n'
        'RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py\n'
        'ENTRYPOINT []\nCMD ["tail", "-f", "/dev/null"]\n', encoding='utf-8')
    save(stage_dir / 'test_config.json', evaluator_test_config(request))
    final_srs = workspace / 'srs' / final
    final_srs.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(target / 'instruction.md', final_srs / 'SRS.md')
    classification = {'fail_to_pass': [t['id'] for t in material['groups']['new_f2p']['tests']],
                      'pass_to_pass': sorted(set([t['id'] for t in material['groups']['p2p']['tests']]
                                                 + request['graded_original_tests'])),
                      'pass_to_fail': sorted(set([t['id'] for t in material['groups']['legacy_p2f']['tests']]
                                                 + [r['test_id'] for r in material.get('upstream_reclassifications', [])]))}
    final_reports = workspace / 'test_results' / final
    final_reports.mkdir(parents=True, exist_ok=True)
    save(final_reports / (final + '_classification.json'), {'classification': classification, 'stable_classification': classification,
         'summary': {k: len(v) for k, v in classification.items()}, 'flaky_tests': [],
         'evidence': 'The six measured before/after suites, retained upstream runs, and actual final grading smoke are in the source job.'})
    metadata['milestones'].append({'id': final, 'title': 'Final addition and requirement retirement',
        'parent_milestones': final_parents,
        'tag_name_start': 'milestone-sweflip_final-start', 'tag_name_end': 'milestone-sweflip_final-end',
        'commit_sha_start': None, 'commit_sha_end': None})
    metadata['total_milestones'] = len(keep) + 1
    metadata['topological_order']['full_order'] = [s['id'] for s in request['stage_chain']] + [final]
    metadata['topological_order']['independent_milestones'] = [s['id'] for s in metadata['milestones']
                                                              if not s.get('parent_milestones')]
    metadata['sweflip_provenance'] = {'source_version': 'v1.0.2', 'source_instance': context['instance_id'],
                                     'derived_benchmark': True, 'final_stage_adds_and_removes': True}
    save(workspace / 'metadata.json', metadata)
    (workspace / 'selected_milestone_ids.txt').write_text('\n'.join(selected + [final]) + '\n', encoding='utf-8')
    non_graded = request.get('non_graded_original_stages', sorted(keep - set(selected)))
    (workspace / 'non-graded_milestone_ids.txt').write_text('\n'.join(non_graded) + '\n', encoding='utf-8')
    with (workspace / 'milestones.csv').open('a', encoding='utf-8', newline='') as stream:
        fields = next(csv.reader((workspace / 'milestones.csv').open(encoding='utf-8')))
        row = dict.fromkeys(fields, '')
        row.update({k: v for k, v in {'id': final, 'title': 'Final addition and requirement retirement',
                                    'mini_srs': 'See srs/sweflip_final/SRS.md'}.items() if k in fields})
        csv.DictWriter(stream, fields).writerow(row)
    with (workspace / 'dependencies.csv').open('a', encoding='utf-8', newline='') as stream:
        fields = next(csv.reader((workspace / 'dependencies.csv').open(encoding='utf-8')))
        writer = csv.DictWriter(stream, fields)
        for parent in final_parents:
            row = dict.fromkeys(fields, '')
            row.update({k: v for k, v in {'source_id': parent, 'target_id': final,
                                        'type': 'FUNC', 'strength': 'Strong', 'rationale': 'Final contract follows completion of every original branch',
                                        'confidence_score': '1.0'}.items() if k in fields})
            writer.writerow(row)
    save(target / 'sequence.json', {'workspace': workspace_name, 'original_dependency_closure': request['stage_chain'],
         **({'subdag_scope': request['subdag_scope']} if request.get('subdag_scope') else {}),
         'final_stage': final, 'selected_original_stages': selected,
         'construction_scope': request.get('construction_scope', 'dependency_closure'),
         'final_parents': final_parents,
         'grading': {'f2p': classification['fail_to_pass'], 'p2p': classification['pass_to_pass'],
                     'historical_audit_p2f': classification['pass_to_fail']},
         'dependency_evidence_required': selected,
         'unscored_original_stages': sorted(keep - set(selected)),
         'total_stages': len(selected) + 1 if request.get('construction_scope') == 'complete_workspace' else len(keep) + 1,
         'metadata_stage_count': len(keep) + 1,
         'sequence_kind': 'multi_stage' if len(keep) >= 2 else 'two_stage'})
    shutil.copyfile(ROOT / 'sweflip/sequence_prepare.py', target / 'prepare_sequence.py')
    (target / 'tools').mkdir(exist_ok=True)
    shutil.copyfile(ROOT / 'sweflip/image_pull_proxy.py', target / 'tools/image_pull_proxy.py')
    shutil.copyfile(ROOT / 'sweflip/registry_blob_cache.py', target / 'tools/registry_blob_cache.py')
    import subprocess
    harness_commit = subprocess.check_output(['git', '-C', str(ROOT / 'benchmarks/swe-milestone'),
                                             'rev-parse', 'HEAD'], text=True).strip()
    save(target / 'sequence-provenance.json', {'harness_commit': harness_commit, 'original_data_version': 'v1.0.2',
                                            'derived_release': True})
    # Bake a bounded evaluator image; only this explicitly named container is committed/removed.
    archive = job / 'milestone-overlay-input.tar.gz'
    with tarfile.open(archive, 'w:gz') as tf:
        tf.add(payload, arcname='payload')
    remote_dir = remote.remote + '/overlay'
    remote.shell('mkdir -p ' + shlex.quote(remote_dir))
    subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', str(archive), remote.host + ':' + remote_dir + '/input.tar.gz'],
                   check=True, timeout=180)
    remote.shell('tar -xzf ' + shlex.quote(remote_dir + '/input.tar.gz') + ' -C ' + shlex.quote(remote_dir))
    cname = 'niufang-sweflip-' + job.name + '-milestone-bake'
    version = 'v0.1-sweflip-' + job.name.removeprefix('milestone-')
    image_name = 'swe-milestone/' + workspace_name.lower() + '__sweflip_final:' + version
    if not (job / 'milestone-overlay-image.json').exists():
        argv = ['docker', 'run', '--name', cname, '--label', 'sweflip.owner=niufang',
                '--cpus', str(request.get('cpus', 16)), '--memory', str(request.get('memory_gib', 96)) + 'g',
                '--network', 'bridge' if (request.get('runtime_compatibility')
                                          or request.get('original_java_formatting')) else 'none',
                '--mount', 'type=bind,src=' + remote_dir + '/payload,dst=/build-input,readonly',
                '--entrypoint', 'bash', remote.image, '-c',
                'cp -r /build-input /opt/sweflip && ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py']
        try:
            remote.shell(shlex.join(argv), timeout=1200)
            remote.shell(shlex.join(['docker', 'commit', '--change', 'ENTRYPOINT []',
                '--change', 'CMD ["tail", "-f", "/dev/null"]', cname, image_name]), timeout=300)
            manifest = json.loads(remote.shell(shlex.join(['docker', 'run', '--rm', '--network', 'none',
                '--entrypoint', 'cat', image_name, '/opt/sweflip/image-manifest.json'])))
            info = json.loads(remote.shell('docker image inspect ' + shlex.quote(image_name)))[0]
            save(job / 'milestone-overlay-image.json', {'image': image_name, 'image_id': info['Id'],
                 'version': version, 'reference_commits': manifest, 'host': remote.host})
        finally:
            remote.shell(shlex.join(['docker', 'rm', cname]) + ' >/dev/null 2>&1 || true')
    baked = json.loads((job / 'milestone-overlay-image.json').read_text())
    # Test the actual baked stage image at both reference tags. This catches
    # export/registration errors independently of the construction worker runs.
    smoke = {}
    for name, ref, expected in [('start', 'milestone-sweflip_final-start', 0),
                                ('end', 'milestone-sweflip_final-end', 1)]:
        local = job / ('overlay-smoke-' + name + '.json')
        identity = {'protocol': 'overlay-smoke-v1', 'image_id': baked['image_id'], 'reference': ref,
                    'request_sha256': hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest(),
                    'material_sha256': hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest(),
                    'runtime_args': evaluator_runtime_args(request),
                    'reporter_sha256': hashlib.sha256(NATIVE_REPORT.encode()).hexdigest()}
        smoke[name] = cached_overlay_smoke(job, name, identity)
        if smoke[name] is None:
            # Each attempt keeps its complete remote logs, even after interruption.
            out = remote_dir + '/smoke-' + name + '-' + uuid.uuid4().hex[:12]
            remote.shell('mkdir -p ' + shlex.quote(out))
            argv = ['docker', 'run', '--rm', '--init', '--name', 'niufang-sweflip-' + job.name + '-overlay-' + name,
                '--label', 'sweflip.owner=niufang', '--cpus', str(request.get('cpus', 16)),
                '--memory', str(request.get('memory_gib', 96)) + 'g', '--pids-limit', '2048',
                *evaluator_runtime_args(request),
                '--mount', 'type=bind,src=' + out + ',dst=/output', '--entrypoint', 'bash', baked['image_id'],
                '-c', 'cd ' + shlex.quote(context['repository_root']) + ' && git checkout --detach ' + ref
                + ' && python3 /opt/sweflip/native_report.py /output/report.json']
            remote.shell(shlex.join(argv), timeout=request.get('test_timeout', 7200) * 4 + 1200)
            subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', remote.host + ':' + out
                            + '/sweflip-evidence-report/result.json', str(local)], check=True, timeout=180)
            save(job / ('overlay-smoke-' + name + '-execution.json'),
                 {'identity': identity, 'remote_output': out,
                  'result_sha256': hashlib.sha256(local.read_bytes()).hexdigest()})
            smoke[name] = json.loads(local.read_text())
        if smoke[name].get('reward') != expected:
            raise ValueError('Baked milestone evaluator smoke failed: ' + name)
    save(target / 'milestone-overlay-smoke.json', {'start_reward': smoke['start']['reward'],
         'end_reward': smoke['end']['reward'], 'native_evidence': 'overlay-smoke-{start,end}.json in source job'})
    metadata['milestones'][-1].update({'commit_sha_start': baked['reference_commits']['start'],
                                     'commit_sha_end': baked['reference_commits']['end']})
    save(workspace / 'metadata.json', metadata)
    shutil.copyfile(job / 'milestone-overlay-image.json', target / 'milestone-overlay-image.json')
    all_pins = dict(line.split('\t', 1) for line in (ROOT / 'benchmarks/swe-milestone/manifests/digests-v1.0.2.tsv')
                    .read_text().splitlines() if '\t' in line)
    aliases = {}
    for stage in ['base', 'base-offline', *selected]:
        base = 'swe-milestone/' + workspace_name.lower() + '__' + stage.lower()
        if base + ':v1.0.2' in all_pins:
            aliases[base + ':' + version] = all_pins[base + ':v1.0.2']
    save(target / 'inherited-image-pins.json', aliases)
    original_scope = ('the selected endpoint and its complete ancestor dependency closure '
                      if request.get('subdag_scope') else
                      'the complete original workspace and its official selected DAG '
                      if request.get('construction_scope') == 'complete_workspace' else 'the original dependency closure ')
    (target / 'MULTI_STAGE.md').write_text('This is a derived SWE-Milestone workspace, containing ' + original_scope
        + 'and a final stage with both an addition and a retirement. Use `milestone-data` as the data root for the pinned '
        'SWE-Milestone harness. The standalone task environment grades the final stage; it is not the starting point '
        'of the full sequence. Start the sequence from the original benchmark base and retain its normal checkpoint/tag workflow. '
        'The baked evaluator image and exact reference commits are recorded in `milestone-overlay-image.json`. '
        'Run `python3 prepare_sequence.py --harness /path/to/pinned/SWE-Milestone --relay` on the CPU cluster to pull '
        'immutable inherited images, build the final evaluator, initialize and tag derived data, and validate the official '
        'version gate. Omit --relay on hosts with direct registry access. Then source sequence-env.sh and launch the '
        'printed sequence-trial.yaml command with your solver credentials configured separately. '
        'Historical P2F probes are audit cases; final acceptance requires all listed F2P and P2P tests.\n', encoding='utf-8')
    return baked
