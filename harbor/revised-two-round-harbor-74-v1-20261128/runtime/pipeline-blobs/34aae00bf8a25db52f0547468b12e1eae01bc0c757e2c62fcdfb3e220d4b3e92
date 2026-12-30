"""DeepSWE native verifier plus isolated, named requirement-transition probes."""
import argparse
import importlib.util
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import time
import traceback

try:
    from e2e_worker import (apply_reference, capture_statuses, complete_capture, load,
        safe, save, sha, source_files, test_evidence, assertion_policy_hash, apply_assertion_repairs, reset_verifier_output,
        executed_assertion_attestation, install_generated_probes, verify_generated_probes, generated_probe_selectors,
        embedded_assertion_projection, assertion_production_sha,freeze_upstream_assertions,attest_upstream_assertions)
except ModuleNotFoundError:
    from .e2e_worker import (apply_reference, capture_statuses, complete_capture, load,
        safe, save, sha, source_files, test_evidence, assertion_policy_hash, apply_assertion_repairs, reset_verifier_output,
        executed_assertion_attestation, install_generated_probes, verify_generated_probes, generated_probe_selectors,
        embedded_assertion_projection, assertion_production_sha,freeze_upstream_assertions,attest_upstream_assertions)


def grader_module():
    spec = importlib.util.spec_from_file_location('official_grader', '/tests/grader.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def install_probe_assertions(material, request, state, result, app_root='/app'):
    """Restore approved copies after official preparation for native probe builds."""
    phase=2 if state=='round2' or request.get('enable_reviewed_subcase_retirements') else 1
    if material.get('assertion_repairs'):
        apply_assertion_repairs(material,request,phase,result,app_root=app_root)
    return phase


def official_results(config, directory=Path('/logs/verifier')):
    """Keep missing, skipped and harness outcomes distinct from named assertion failures."""
    module = grader_module()
    grade = config['grade']
    parser = module.PARSERS[grade.get('format', 'ctrf')]
    seen = {}
    for name in grade['reports']:
        path = Path(name)
        if not path.exists():
            path = directory / 'reports' / path.name
        for node, (status, message) in parser(path, grade).items():
            module.add(seen, node, status, message)
    expected = set(config['f2p_node_ids'] + config['p2p_node_ids'])
    statuses, infra = {}, []
    for node in sorted(expected):
        # The official grader strips whitelist IDs before lookup. Keep frozen
        # inventory keys for downstream audits while using its exact lookup rule.
        entry = seen.get(str(node).strip())
        statuses[node] = {'passed':'PASSED','failed':'FAILED','skipped':'SKIPPED'}.get(entry[0], 'ERROR') if entry else 'MISSING'
    if any(value in {'MISSING','ERROR','SKIPPED'} for value in statuses.values()):
        infra.append('Original required cases missing, skipped, or invalid in native reports')
    # Pytest JUnit marks setup, teardown and collection errors with <error>.
    if grade['format'] == 'junit':
        import xml.etree.ElementTree as ET
        for name in grade['reports']:
            path = Path(name)
            if not path.exists():
                path = directory / 'reports' / path.name
            if not path.exists():
                infra.append('Original native report missing: ' + path.name)
                continue
            root = ET.parse(path).getroot()
            if any(element.tag.rsplit('}',1)[-1] == 'error' for element in root.iter()):
                infra.append('Original native collection/setup/teardown error: ' + path.name)
    reward_file = directory / 'reward.json'
    reward = load(reward_file) if reward_file.exists() else {}
    if reward.get('apply_failed') or reward.get('reward') not in {0,1}:
        infra.append('Official verifier did not produce a valid applied-patch verdict')
    elif bool(reward['reward']) != all(v == 'PASSED' for v in statuses.values()):
        infra.append('Official binary reward disagrees with complete native results')
    return statuses, infra, seen, reward


def run_logged(argv, env, prefix, timeout):
    with Path(str(prefix)+'.stdout.txt').open('w') as out, Path(str(prefix)+'.stderr.txt').open('w') as err:
        return subprocess.run(argv, env=env, stdout=out, stderr=err, timeout=timeout)


def pin_test_preimage(root, config, patch_paths):
    """Pin only test ancestry in a disposable clone; preserve product bytes.

    Keep this self-contained for controllers already running before the repair.
    """
    from pathlib import PurePosixPath
    root = Path(root).resolve()
    def git(*args):
        return subprocess.check_output(['git', '-c', 'safe.directory='+str(root), *args], cwd=root).decode().strip()
    base = git('rev-parse', '--verify', config['base_commit']+'^{commit}')
    before = git('rev-parse', 'HEAD')
    paths = []
    for value in patch_paths:
        name = PurePosixPath(value)
        if name.is_absolute() or '..' in name.parts or not name.parts or name.parts[0] == '.git':
            raise ValueError('Invalid official test patch path')
        target = root.joinpath(*name.parts)
        if any(p.is_symlink() for p in [target, *target.parents] if p.is_relative_to(root)):
            raise ValueError('Symlink in official test patch path')
        if target.is_dir():
            raise ValueError('Directory collides with official test file')
        paths.append(name.as_posix())
    git('update-ref', '--no-deref', 'HEAD', base)
    if git('rev-parse', 'HEAD') != base:
        raise RuntimeError('Cannot pin official test preimage')
    return dict(previous_solver_head=before, pinned_test_preimage=base,
        official_test_paths=paths, production_checkout_reset=False,
        original_test_patch_changed=False, only_disposable_grading_clone=True)


def restore_canonical_test_preimage(root, config, canonical):
    """Restore only independently inventoried tests in a disposable clone."""
    from pathlib import PurePosixPath
    root=Path(root).resolve()
    if not canonical.get('independently_prepared_original_image') or not canonical.get('files'):
        raise ValueError('Missing independent canonical test preimage authority')
    base=subprocess.check_output(['git','-c','safe.directory='+str(root),'rev-parse','--verify',config['base_commit']+'^{commit}'],cwd=root).decode().strip()
    records=[]
    for name in sorted(canonical['files']):
        relative=PurePosixPath(name)
        if relative.is_absolute() or '..' in relative.parts or not relative.parts or relative.parts[0]=='.git':
            raise ValueError('Unsafe canonical test preimage path')
        target=root.joinpath(*relative.parts)
        if any(p.is_symlink() for p in [target,*target.parents] if p.is_relative_to(root)) or target.is_dir():
            raise ValueError('Unsafe canonical test preimage target')
        previous=sha(target) if target.is_file() else None
        query=subprocess.run(['git','-c','safe.directory='+str(root),'cat-file','-e',base+':'+name],cwd=root,capture_output=True)
        if query.returncode:
            if target.exists():target.unlink()
            after=None
        else:
            body=subprocess.check_output(['git','-c','safe.directory='+str(root),'show',base+':'+name],cwd=root)
            target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(body);after=sha(target)
        records.append(dict(path=name,before_sha256=previous,base_preimage_sha256=after))
    return dict(files=records,only_independently_inventoried_test_files=True,production_checkout_reset=False,
        original_patch_applied_later=True,post_prepare_canonical_attestation_still_required=True)


def prepare_test_preimage(config, result, request=None):
    module=grader_module()
    patch=Path('/tests/test.patch').read_text()
    receipt=pin_test_preimage('/app',config,module.patch_paths(patch))
    if request and request.get('canonical_upstream_assertion_manifest'):
        receipt['canonical_preimages']=restore_canonical_test_preimage('/app',config,request['canonical_upstream_assertion_manifest'])
    save(result/'test-preimage.json',receipt)


def account_retired_subcases(statuses, seen, config, policies, root='/app'):
    """Score a mixed Go parent only after checking its retained assertions.

    Official raw reports are unchanged. The only supported parent shape has
    all assertions inside named native subtests, verified by frozen source.
    """
    import hashlib
    output=dict(statuses);receipts=[]
    expected=set(config['f2p_node_ids']+config['p2p_node_ids'])
    parents=set()
    for policy in policies:
        parent=policy['parent_id'];retired=set(policy['retired_child_ids'])
        retained=set(policy['retained_child_ids'])
        if parent in parents or parent not in expected or not retired or not retained:
            raise ValueError('Invalid reviewed aggregate parent')
        parents.add(parent)
        if any(not n.startswith(parent+'/') for n in retired|retained) or retired&retained:
            raise ValueError('Invalid reviewed aggregate child')
        canonical={n for n in expected if n.startswith(parent+'/')}
        if canonical-retired != retained:
            raise ValueError('Aggregate policy does not preserve every frozen original child')
        assertion=policy['assertion_source'];path=Path(assertion['path'])
        if path.is_absolute() or '..' in path.parts or '.git' in path.parts:
            raise ValueError('Invalid reviewed assertion path')
        text=assertion['content']
        if not text or hashlib.sha256(text.encode()).hexdigest()!=assertion['sha256']:
            raise ValueError('Invalid reviewed assertion identity')
        if (Path(root)/path).read_text().count(text)!=1:
            raise ValueError('Reviewed aggregate assertion source changed')
        children={n:v[0] for n,v in seen.items() if n.startswith(parent+'/')}
        missing=retained-set(children)
        bad={n:s for n,s in children.items() if n not in retired and s!='passed'}
        parent_status=seen.get(parent,('missing',''))[0]
        retired_failed={n for n in retired if children.get(n)=='failed'}
        valid=(not missing and not bad and parent_status in {'passed','failed'}
            and (parent_status=='passed' or bool(retired_failed))
            and all(s in {'passed','failed'} for s in children.values()))
        # A failed parent can be discounted only for a retired child failure;
        # missing, skipped and errored retained children never count as passes.
        if valid:output[parent]='PASSED'
        receipts.append(dict(parent_id=parent,raw_parent_status=parent_status,
            interpreted_parent_status=output.get(parent),retired_failed=sorted(retired_failed),
            retained_required=sorted(retained),missing_retained=sorted(missing),
            retained_nonpassing=bad,all_observed_children=children,policy_applied=valid,
            assertion_source_path=assertion['path'],assertion_source_sha256=assertion['sha256'],
            retired_declared=sorted(retired),retained_declared=sorted(retained),
            original_assertion_source_verified=True,raw_official_report_changed=False))
    return output,receipts


def enforce_original_typecheck(material, result, env, app=Path('/app')):
    """Run the existing strict compiler contract independently of runtime tests."""
    policy=material.get('original_typecheck_gate')
    if not policy:return None
    if policy!={'policy':'dynamodb_existing_strict_tsc_v1'}:
        raise ValueError('Unsupported original typecheck policy')
    command=['node','node_modules/typescript/bin/tsc','--noEmit','--pretty','false']
    receipt=dict(policy=policy['policy'],command=command,passed=False,
        runtime_test_outcomes_not_substituted=True,behavioral_transition_credit=False)
    try:
        with (result/'typecheck.stdout.txt').open('w') as out,(result/'typecheck.stderr.txt').open('w') as err:
            process=subprocess.run(command,cwd=app,env=env,stdout=out,stderr=err,timeout=600)
        receipt.update(returncode=process.returncode,passed=process.returncode==0)
    except (OSError,subprocess.TimeoutExpired) as error:
        receipt['execution_error']=str(error)
    save(result/'original-typecheck-gate.json',receipt)
    if not receipt['passed']:
        raise RuntimeError('Required original strict typecheck failed; no behavioral transition credit')
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare','test','apply'])
    parser.add_argument('--state', default='round1')
    parser.add_argument('--group', default='upstream')
    args = parser.parse_args()
    os.chdir('/app')
    result = Path('/results'); result.mkdir(exist_ok=True)
    request = load('/payload/request.json')
    material = load('/payload/material.json') if Path('/payload/material.json').exists() else {}
    if request.get('original_typecheck_gate_policy') and material.get('original_typecheck_gate')!={'policy':request['original_typecheck_gate_policy']}:
        raise ValueError('Required original typecheck policy removed from material')
    if args.action == 'apply':
        apply_reference(material); return
    config = load('/tests/config.json')
    reset_verifier_output()
    original_hashes = {p.relative_to('/tests').as_posix():sha(p) for p in Path('/tests').rglob('*') if p.is_file()}
    assert original_hashes == request['original_test_sha256'], 'Frozen official tests changed'
    prepare_test_preimage(config,result,request=request)
    if args.action == 'prepare':
        env = dict(os.environ)
        subprocess.run(['python3','/tests/grader.py','prepare'],check=True,env=env,capture_output=True)
        paths = request.get('context_source_paths',[])
        files = source_files()
        selected = [p for p in files if any(p.relative_to('/app').as_posix()==n or p.relative_to('/app').as_posix().startswith(n.rstrip('/')+'/') for n in paths)]
        source, base, omitted, used = {}, {}, [], 0
        for p in selected:
            name = p.relative_to('/app').as_posix()
            try:
                text = p.read_text()
            except (UnicodeError,OSError):
                omitted.append(dict(path=name,reason='not readable text')); continue
            if len(text)>800000 or used+len(text)>1600000:
                omitted.append(dict(path=name,reason='context budget')); continue
            source[name] = dict(content=text,complete=True,sha256=sha(p)); used+=len(text)
            old = subprocess.run(['git','show',request['base_commit']+':'+name],capture_output=True)
            base[name] = old.stdout.decode(errors='replace') if old.returncode==0 else None
        examples = {'official-test.patch':dict(content=Path('/tests/test.patch').read_text(),complete=True)}
        save(result/'context.json',dict(repository_root='/app',source_files=source,base_source_files=base,
            source_paths=list(source),neighbor_paths=[p.relative_to('/app').as_posix() for p in files],
            omitted_source_files=omitted,omitted_test_files=[],test_examples=examples,
            original_test_manifest_sha256=__import__('hashlib').sha256(json.dumps(original_hashes,sort_keys=True).encode()).hexdigest()))
        return
    if args.state == 'round2':
        apply_reference(material)
    if material.get('test_edits'):
        raise ValueError('Original tests are immutable')
    names=set(request.get('source_paths',[])) | {x['path'] for x in material.get('reference_edits',[])}
    names |= set(material.get('reference_create_files',{})) | set(material.get('reference_delete_files',[]))
    names -= {r['path'] for r in material.get('assertion_repairs',[]) if r.get('root')=='app' and not embedded_assertion_projection(r)}
    names |= {r['path'] for r in material.get('assertion_repairs',[]) if embedded_assertion_projection(r)}
    sources={name:assertion_production_sha(name,material.get('assertion_repairs',[])) for name in names}
    env=dict(os.environ,PYTHONPATH='/payload:'+os.environ.get('PYTHONPATH',''))
    env.pop('PYTEST_ADDOPTS',None)
    start=time.time(); timeout=request.get('test_timeout',1800)
    hashes={}; infra=[]; statuses={};subcase_accounting=None
    if args.group=='upstream':
        effective_original_hashes=dict(original_hashes)
        import shlex
        driver=Path('/tests/test.sh');before=driver.read_text()
        anchor='python3 /tests/grader.py prepare || exit $?'
        if before.count(anchor)!=1:raise ValueError('Unsupported original preparation frame')
        phase=2 if args.state=='round2' or request.get('enable_reviewed_subcase_retirements') else 1
        script=('import sys;sys.path.insert(0,"/payload"); '
            'from e2e_worker import load,apply_assertion_repairs,freeze_upstream_assertions; '
            'm=load("/payload/material.json"); r=load("/payload/request.json"); '
            f'apply_assertion_repairs(m,r,{phase},"/results"); '
            f'freeze_upstream_assertions(r,m,{phase},"/results",kind="deepswe",root="/app")')
        driver.write_text(before.replace(anchor,anchor+'\npython3 -c '+shlex.quote(script)+' || exit $?',1))
        effective_original_hashes['test.sh']=sha(driver)
        (result/'original-test-driver.sh').write_text(before)
        save(result/'test-driver-hook.json',dict(original_sha256=original_hashes['test.sh'],
            effective_sha256=sha(driver),only_post_prepare_assertion_hook=True,
            includes_independent_canonical_original_assertion_freeze=True,
            original_source_artifact_changed=False))
        native=run_logged(['bash','/tests/test.sh'],env,result/'native',timeout)
        upstream_attestation=attest_upstream_assertions(result,root='/app')
        hashes=upstream_attestation['actual_executed_source_sha256']
        if Path('/logs/verifier').exists():
            shutil.copytree('/logs/verifier',result/'native-verifier',dirs_exist_ok=True)
        statuses,infra,seen,reward=official_results(config)
        save(result/'official-native-results.json',dict(seen=seen,reward=reward,
            evaluation_test_contract='corrected' if material.get('assertion_repairs') else 'original'))
        if material.get('upstream_subcase_retirements') and (args.state=='round2' or
                request.get('enable_reviewed_subcase_retirements') is True):
            raw_statuses=dict(statuses)
            statuses,receipts=account_retired_subcases(statuses,seen,config,
                material['upstream_subcase_retirements'])
            subcase_accounting=dict(raw_statuses=raw_statuses,interpreted_statuses=statuses,parents=receipts)
            save(result/'reviewed-subcase-accounting.json',subcase_accounting)
        save(result/'original-test-sha256.json',original_hashes)
        # Full assertion files for any actually failing whitelisted test, not only its name.
        evidence={'official-test.patch':dict(content=Path('/tests/test.patch').read_text(),complete=True)}
        for node,outcome in statuses.items():
            if outcome=='PASSED':continue
            # Native graders may use file paths, suite names, or arbitrary
            # punctuation in a test identity. Resolve only valid non-root
            # candidates; a malformed identity must not discard the complete
            # native result and turn an ordinary report into adapter failure.
            file_part=node.split(': ',1)[0]
            # Some JavaScript suites encode the full test title in the
            # reported id.  Do not feed an unbounded title to Path.is_file():
            # an overlong or otherwise malformed id is missing evidence, not
            # a verifier transport failure.  The native status already records
            # the authoritative outcome.
            if len(file_part) > 240:
                continue
            direct=Path('/app') / file_part if file_part else None
            try:
                if direct and direct.is_file():
                    evidence[direct.relative_to('/app').as_posix()]=dict(content=direct.read_text(),complete=True)
                    continue
            except OSError:
                continue
            parts=file_part.split('.') if file_part else []
            for end in range(len(parts),0,-1):
                candidate=Path('/app').joinpath(*parts[:end])
                if not candidate.name:
                    continue
                try:
                    path=candidate.with_suffix('.py')
                    if path.is_file():
                        evidence[path.relative_to('/app').as_posix()]=dict(content=path.read_text(),complete=True)
                        break
                except OSError:
                    continue
        save(result/'failed-test-context.json',evidence)
        (result/'stdout.txt').write_bytes((result/'native.stdout.txt').read_bytes())
        (result/'stderr.txt').write_bytes((result/'native.stderr.txt').read_bytes())
    else:
        # Only install official held-out assertions; no reference patch, generated setup, or network.
        subprocess.run(['python3','/tests/grader.py','prepare'],env=env,check=True,capture_output=True)
        phase=install_probe_assertions(material,request,args.state,result)
        for name in material['test_files']:
            if not name.startswith('tests/') or not Path(name).name.startswith('test_sweflip_'):
                raise ValueError('Invalid generated probe path: '+name)
        hashes=install_generated_probes(material)
        env.update(PYTHONPATH='/payload/probe-libs:/app:'+env['PYTHONPATH'],PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',
            SWEFLIP_CAPTURE=str(result/'capture.json'),PYTEST_ADDOPTS='-p capture_plugin',
            SWEFLIP_GENERATED_ROOT='/payload/generated-probes')
        selectors=material['groups'][args.group]['selectors']
        argv=[sys.executable,'-m','pytest','-c','/payload/pytest.ini','--noconftest','--rootdir=/app','-v','-rA',*generated_probe_selectors(selectors)]
        verify_generated_probes(hashes)
        native=run_logged(argv,env,result/'probe',timeout)
        generated_attestation=verify_generated_probes(hashes)
        save(result/'generated-probe-attestation.json',generated_attestation)
        cap=complete_capture(result/'capture.json'); save(result/'capture.json',cap)
        statuses=capture_statuses(cap)
        if cap.get('exitstatus') not in {0,1} or not statuses or any(v in {'ERROR','MISSING','SKIPPED'} for v in statuses.values()):
            infra.append('Generated collection/setup/teardown/skip or incomplete execution')
        (result/'stdout.txt').write_bytes((result/'probe.stdout.txt').read_bytes())
        (result/'stderr.txt').write_bytes((result/'probe.stderr.txt').read_bytes())
    typecheck=enforce_original_typecheck(material,result,env)
    expected_official=effective_original_hashes if args.group=='upstream' else original_hashes
    if expected_official!={p.relative_to('/tests').as_posix():sha(p) for p in Path('/tests').rglob('*') if p.is_file() and '__pycache__' not in p.parts}:
        infra.append('Official test files changed')
    for name,digest in sources.items():
        if assertion_production_sha(name,material.get('assertion_repairs',[]))!=digest:
            infra.append('Official preparation changed selected production source: '+name)
    attestation={}
    if material.get('assertion_repairs'):
        try:
            attestation=executed_assertion_attestation(material,request,phase,result)
        except ValueError as error:
            infra.append(str(error))
    elif args.group=='upstream':
        attestation=upstream_attestation
    try:
        from source_cleanup_review import collect_cleanup_source
    except ModuleNotFoundError:
        from .source_cleanup_review import collect_cleanup_source
    cleanup=collect_cleanup_source(request,result,state=args.state,group=args.group)
    module_semantics=None
    if request.get('module_semantics_review_policy'):
        try:
            from module_semantics_review import collect_module_source
        except ModuleNotFoundError:
            from .module_semantics_review import collect_module_source
        module_semantics=collect_module_source(request,result,state=args.state,group=args.group)
    pest_semantics=None
    if request.get('pest_semantics_review_policy'):
        try:
            from pest_semantics_review import collect_pest_source
        except ModuleNotFoundError:
            from .pest_semantics_review import collect_pest_source
        pest_semantics=collect_pest_source(request,result,state=args.state,group=args.group)
    mobly_barrier_semantics=None
    if request.get('mobly_barrier_semantics_review_policy'):
        try:
            from mobly_barrier_semantics_review import collect_mobly_barrier_source
        except ModuleNotFoundError:
            from .mobly_barrier_semantics_review import collect_mobly_barrier_source
        mobly_barrier_semantics=collect_mobly_barrier_source(request,result,state=args.state,group=args.group)
    save(result/'result.json',dict(ok=True,state=args.state,group=args.group,statuses=statuses,
        test_sha256=hashes,source_sha256=sources,native_returncode=native.returncode,
        original_test_manifest_sha256=__import__('hashlib').sha256(json.dumps(original_hashes,sort_keys=True).encode()).hexdigest(),
        original_test_file_count=len(original_hashes),original_source_artifacts_preserved=True,
        executed_assertion_attestation=attestation,
        original_upstream_execution_attestation=upstream_attestation if args.group=='upstream' else None,
        reviewed_subcase_accounting=subcase_accounting,
        generated_probe_attestation=generated_attestation if args.group!='upstream' else None,
        source_cleanup_collection=cleanup,
        module_semantics_collection=module_semantics,
        pest_semantics_collection=pest_semantics,
        mobly_barrier_semantics_collection=mobly_barrier_semantics,
        original_typecheck_gate=typecheck,
        assertion_repair_policy_sha256=assertion_policy_hash(material['assertion_repairs'])
            if material.get('assertion_repairs') else None,
        native_infrastructure_errors=infra,elapsed_seconds=round(time.time()-start,2)))


if __name__=='__main__':
    try:main()
    except Exception as error:
        Path('/results').mkdir(exist_ok=True)
        save('/results/result.json',dict(ok=False,statuses={},error=str(error),traceback=traceback.format_exc()))
        raise
