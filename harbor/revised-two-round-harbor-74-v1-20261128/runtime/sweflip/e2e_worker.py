"""Container-side E2E-SWE adapter: unchanged official driver plus named pytest probes."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
import traceback


def load(p):
    return json.loads(Path(p).read_text())


def save(p, value):
    Path(p).write_text(json.dumps(value, indent=2))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def install_generated_probes(material, app_root='/app', payload_root='/payload', readonly=False):
    """Validate evaluator-owned read-only probes without overlaying candidate files."""
    payload=(Path(payload_root)/'generated-probes').resolve()
    if not os.statvfs(payload).f_flag & os.ST_RDONLY:
        raise RuntimeError('Generated probe payload must be mounted read-only')
    hashes={}
    for name,body in material.get('test_files',{}).items():
        relative=Path(name)
        if relative.is_absolute() or any(p in {'..','.'} for p in relative.parts):
            raise ValueError('Invalid generated probe path: '+name)
        if relative.name=='conftest.py' or not relative.name.startswith('test_') or 'flip' not in relative.name:
            raise ValueError('Invalid generated probe name: '+name)
        frozen=payload/relative
        expected=hashlib.sha256(body.encode('utf-8')).hexdigest()
        if (frozen.is_symlink() or not frozen.resolve().is_relative_to(payload)
                or not frozen.is_file() or sha(frozen)!=expected):
            raise RuntimeError('Frozen generated probe payload differs: '+name)
        hashes[name]=expected
    verify_generated_probes(hashes,app_root,payload_root,readonly=readonly)
    return hashes


def verify_generated_probes(hashes,app_root='/app',payload_root='/payload',readonly=False):
    """Verify the exact immutable execution files before and after the runner."""
    payload=(Path(payload_root)/'generated-probes').resolve()
    for name,expected in hashes.items():
        frozen=payload/name
        if (frozen.is_symlink() or not frozen.is_file() or not frozen.resolve().is_relative_to(payload)
                or sha(frozen)!=expected):
            raise RuntimeError('Generated probe identity changed during execution: '+name)
        if not os.statvfs(frozen).f_flag & os.ST_RDONLY:
            raise RuntimeError('Generated probe read-only mount changed: '+name)
    return dict(policy='readonly-external-generated-probes-v1',
                passed=True,test_sha256=dict(hashes))


def generated_probe_selectors(selectors,payload_root='/payload'):
    root=(Path(payload_root)/'generated-probes').resolve()
    result=[]
    for selector in selectors:
        name,separator,suffix=selector.partition('::')
        path=root/name
        if not path.resolve().is_relative_to(root) or not path.is_file():
            raise ValueError('Invalid generated selector: '+selector)
        result.append(str(path)+(separator+suffix if separator else ''))
    return result

def harvest_artifact_payloads(results,source='/logs/verifier/path_fmt_artifacts',*,state,group,
                              source_hashes,test_hashes):
    """Retain full current-invocation collector evidence before its container exits.

    These files are unapproved evidence, never fabricated test outcomes. Source
    and test manifests bind them to this worker invocation for host-side review.
    """
    source=Path(source);results=Path(results)
    if not source.exists():return None
    if source.is_symlink() or not source.is_dir():raise ValueError('Invalid artifact evidence directory')
    destination=results/'artifact-payloads';destination.mkdir(exist_ok=True)
    rows=[]
    for path in sorted(source.iterdir()):
        if path.is_symlink() or not path.is_file() or path.suffix!='.json':
            raise ValueError('Unexpected artifact evidence entry')
        with path.open(encoding='utf-8') as handle:bundle=json.load(handle)
        if bundle.get('schema')!='path-fmt-artifact-evidence-v2':
            raise ValueError('Unsupported artifact collector payload')
        identity=bundle.get('bundle_id')
        if not isinstance(identity,str) or not re.fullmatch('[0-9a-f]{32}',identity):
            raise ValueError('Invalid collector bundle identity')
        name=identity+'.json';target=destination/name
        if target.exists():raise ValueError('Duplicate artifact bundle identity')
        # Evidence transport is independent of an implementation's source or
        # debug-symbol size. Copy/hash chunks rather than imposing a product
        # byte ceiling or holding another complete payload in memory.
        checksum=hashlib.sha256();size=0
        with path.open('rb') as original,target.open('wb') as copied:
            for chunk in iter(lambda:original.read(1024*1024),b''):
                copied.write(chunk);checksum.update(chunk);size+=len(chunk)
        rows.append(dict(path='artifact-payloads/'+name,sha256=checksum.hexdigest(),
            bytes=size,bundle_id=identity))
    manifest=dict(schema='native-artifact-collection-v1',state=state,group=group,
        source_sha256=source_hashes,test_sha256=test_hashes,files=rows,
        collected_unix=time.time(),semantic_approval=False)
    save(results/'artifact-collection.json',manifest)
    return manifest


def reset_verifier_output(directory='/logs/verifier'):
    """Reports must come from this invocation, including reused solver images."""
    import shutil
    target=Path(directory).absolute()
    if target.name!='verifier' or target.parent.is_symlink():
        raise ValueError('Unsafe verifier output directory')
    if target.is_symlink():target.unlink()
    elif target.exists():
        if target.resolve().parent!=target.parent.resolve():raise ValueError('Unsafe verifier output location')
        shutil.rmtree(target)
    target.mkdir(parents=True,exist_ok=True)


def assertion_policy_hash(repairs):
    return hashlib.sha256(json.dumps(repairs,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def inherited_assertion_files(policy):
    """Verify a frozen legacy policy; this grants no new-plan execution approval."""
    if (not isinstance(policy,dict) or policy.get('format')!='sweflip.inherited-assertion-policy.v1'
            or policy.get('kind') not in {'e2e','deepswe','sweeper'}):
        raise ValueError('Unsupported inherited assertion policy')
    if (not isinstance(policy.get('source_spec'),dict) or not policy['source_spec']
            or not isinstance(policy.get('source_round2_instruction'),str)
            or not policy['source_round2_instruction'].strip()):
        raise ValueError('Inherited policy lacks the accepted original deletion contract')
    repairs=policy.get('repairs',[]);approval=policy.get('approval',{})
    if (not repairs or not isinstance(approval,dict) or approval.get('format')
            or approval.get('passed') is not True or approval.get('source_files_verified') is not True
            or approval.get('original_task_and_start_image_unchanged') is not True
            or approval.get('corrected_evaluation_is_versioned') is not True
            or approval.get('policy_sha256')!=assertion_policy_hash(repairs)
            or policy.get('policy_sha256')!=assertion_policy_hash(repairs)
            or policy.get('approval_sha256')!=assertion_policy_hash(approval)
            or any(r.get('kind')=='deferred_assertion' for r in repairs)):
        raise ValueError('Inherited assertion policy lacks unchanged legacy approval')
    ids=[r.get('id') for r in repairs]
    review=approval.get('review',{});decisions=review.get('repairs',[])
    if (review.get('passed') is not True or review.get('blockers') or len(ids)!=len(set(ids))
            or len(decisions)!=len(ids) or {r.get('id') for r in decisions}!=set(ids)
            or any(r.get('approved') is not True or not r.get('retained_assertions_checked') for r in decisions)):
        raise ValueError('Inherited assertion review is incomplete')
    root='app' if policy['kind']=='deepswe' else 'official_tests'
    canonical=approval.get('canonical_test_files',{})
    keys={r.get('root','')+'/'+r.get('path','') for r in repairs}
    if (not isinstance(canonical,dict) or set(canonical)!=keys
            or any(r.get('root')!=root for r in repairs)
            or any(not isinstance(body,str) for body in canonical.values())):
        raise ValueError('Inherited assertion canonical files are incomplete')
    digests={key:hashlib.sha256(body.encode('utf8')).hexdigest() for key,body in canonical.items()}
    if digests!=approval.get('canonical_source_sha256'):
        raise ValueError('Inherited canonical source differs from legacy approval')
    files={tuple(key.split('/',1)):body for key,body in canonical.items()}
    effective={str(phase):corrected_assertion_files(files,repairs,phase) for phase in [1,2]}
    expected={phase:{a+'/'+b:hashlib.sha256(body.encode('utf8')).hexdigest()
        for (a,b),body in bodies.items()} for phase,bodies in effective.items()}
    if expected!=approval.get('effective_source_sha256'):
        raise ValueError('Inherited effective phases differ from legacy approval')
    units=embedded_assertion_units(files,repairs)
    if units and (policy['kind']!='deepswe' or approval.get('embedded_unit_approval')!=units):
        raise ValueError('Inherited embedded assertion units differ from legacy approval')
    if policy['kind']=='sweeper':
        from .sweeper_workflow_corrections import check_workflow_copies
        check_workflow_copies(canonical.get('official_tests/workflows.yaml'),repairs)
    return effective


def validate_round_revision_assertion_authority(repairs, authority):
    """Validate the explicit new-round contract; old repair policies grant no deferral."""
    if not isinstance(authority, dict) or authority.get('format') != 'sweflip.round-revision-assertion-authority.v1':
        raise ValueError('Deferred assertions require explicit round-revision authority')
    plan = authority.get('plan', {})
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False,
        separators=(',', ':')).encode()).hexdigest()
    if plan.get('schema') != 'sweflip.round-plan.v1' or authority.get('plan_sha256') != digest:
        raise ValueError('Round-revision assertion plan binding differs')
    prompts = authority.get('phase_prompts', {})
    hashes = {phase: assertion_policy_hash(body) for phase, body in prompts.items()}
    if set(prompts) != {'1', '2'} or hashes != authority.get('phase_prompt_sha256'):
        raise ValueError('Round-revision assertion prompt binding differs')
    if prompts['1'] != plan.get('round1_instruction') or not prompts['2']:
        raise ValueError('Round-revision assertion prompts are incomplete')
    fields = ['id','root','path','phases','old','new','public_quote','reason',
        'test_ids','requirement_ids','retained_requirements','retained_assertions','dependency_review']
    edits = plan.get('phase_assertion_edits', [])
    expected = {}
    for edit in edits:
        row = {key: edit[key] for key in fields if key in edit}
        row.update(kind=edit.get('purpose'), round_plan_sha256=digest)
        if row.get('id') in expected:
            raise ValueError('Duplicate round-revision assertion edit')
        expected[row.get('id')] = row
    inherited=authority.get('inherited_assertion_policy')
    if inherited is not None:
        inherited_assertion_files(inherited)
        old=inherited['repairs']
        if {row.get('id') for row in old}&set(expected):
            raise ValueError('Phase assertion identity collides with inherited policy')
        if repairs!=old+list(expected.values()):
            raise ValueError('Combined assertion policy changed inherited edits, order or phases')
    actual = {row.get('id'): row for row in repairs if row.get('id') in expected}
    if actual != expected:
        raise ValueError('Round-revision assertion edits differ from approved plan')
    for row in repairs:
        if row.get('kind') == 'deferred_assertion' and (row.get('id') not in expected or row.get('phases') != [1]):
            raise ValueError('Deferred assertions require a phase-one plan edit')
    return authority


def native_assertion_manifest(root):
    """Read standalone assertions, helpers and testdata oracles, never production bodies."""
    root=Path(root).resolve();files={};omitted=[]
    excluded={'.git','node_modules','vendor','.venv','venv','target','dist','build','__pycache__'}
    suffixes={'.py','.go','.js','.jsx','.mjs','.cjs','.ts','.tsx','.rs','.java','.cs','.rb','.cpp','.c','.h','.hpp'}
    # Go tests also read golden outputs and binary inputs under testdata.
    # Freeze these complete original-image files regardless of extension, so
    # projection, restoration and post-execution attestation share one boundary.
    for directory,dirs,names in os.walk(root):
        dirs[:]=[name for name in dirs if name not in excluded and not (Path(directory)/name).is_symlink()]
        for name in names:
            path=Path(directory)/name;relative=path.relative_to(root);parts=relative.parts
            owned=(any(part in {'test','tests','__tests','__tests__','spec','specs'} for part in parts[:-1])
                or name.startswith(('test_','test-')) or name in {'test.py','test.rs'}
                or name.endswith(('_test.go','_test.rs','.test.js','.spec.js','.test.jsx','.spec.jsx',
                                  '.test.ts','.spec.ts','.test.tsx','.spec.tsx')))
            fixture='testdata' in parts[:-1]
            if not fixture and (not owned or path.suffix not in suffixes):continue
            if path.is_symlink():
                # Filesystem-behaviour fixtures deliberately include dangling
                # and /dev/null links. They aren't editable oracle bodies; do
                # not dereference them or certify them as regular assertions.
                # A symlink matching the original assertion-source policy still
                # fails closed, as does any proposed edit outside this map.
                if fixture and not (owned and path.suffix in suffixes):continue
                omitted.append(dict(path=relative.as_posix(),reason='symlink assertion source'));continue
            if path.is_file():files[relative.as_posix()]=sha(path)
    return dict(files=files,omitted=omitted,scope='standalone native assertion and test-helper source files plus regular testdata fixtures; symlink fixtures are not editable assertion bodies; embedded production units require separate unit-level evidence')


def freeze_upstream_assertions(request, material, phase, result, *, kind, root):
    """Bind actual prepared test bytes to an independently frozen canonical map."""
    root=Path(root).resolve();repairs=material.get('assertion_repairs',[])
    if kind=='deepswe':
        canonical=request.get('canonical_upstream_assertion_manifest')
        if not isinstance(canonical,dict) or not canonical.get('independently_prepared_original_image'):
            raise ValueError('Missing independent original-image upstream assertion manifest')
        expected=dict(canonical['files']);label='app'
    else:
        canonical=dict(files={name:digest for name,digest in request['original_test_sha256'].items()
            if Path(name).suffix in {'.py','.go','.js','.ts','.rs','.java','.cs','.rb','.cpp','.c','.h'}},
            frozen_official_tests=True)
        expected=dict(canonical['files']);label='official_tests'
    if not expected:raise ValueError('Canonical upstream assertion inventory is empty')
    effective=dict(expected);approval=request.get('assertion_repair_approval',{})
    for repair in repairs:
        if repair['root']!=label or embedded_assertion_projection(repair):continue
        name=repair['path']
        if name not in expected:raise ValueError('Correction is outside canonical upstream assertion inventory: '+name)
        digest=approval.get('effective_source_sha256',{}).get(str(phase),{}).get(label+'/'+name)
        if not digest:raise ValueError('Canonical upstream correction lacks effective phase digest')
        effective[name]=digest
    actual={}
    for name,wanted in effective.items():
        path=root/name
        if not path.resolve().is_relative_to(root) or path.is_symlink() or not path.is_file():
            raise ValueError('Prepared upstream assertion missing or unsafe: '+name)
        actual[name]=sha(path)
        if actual[name]!=wanted:raise ValueError('Prepared upstream assertion differs from canonical effective bytes: '+name)
    receipt=dict(phase=phase,kind=kind,root=str(root),canonical_source_sha256=expected,
        effective_source_sha256=actual,canonical_manifest_sha256=assertion_policy_hash(canonical),
        canonical_source=canonical,verified_after_original_prepare=True,
        before_native_execution=True,embedded_units_not_treated_as_full_production_files=True)
    save(Path(result)/'canonical-upstream-before-execution.json',receipt)
    return receipt


def attest_upstream_assertions(result, *, root):
    receipt=load(Path(result)/'canonical-upstream-before-execution.json');root=Path(root).resolve()
    if receipt.get('root')!=str(root):raise ValueError('Upstream assertion attestation root changed')
    actual={}
    for name,wanted in receipt['effective_source_sha256'].items():
        path=root/name
        if not path.resolve().is_relative_to(root) or path.is_symlink() or not path.is_file():
            raise ValueError('Executed upstream assertion missing or unsafe: '+name)
        actual[name]=sha(path)
        if actual[name]!=wanted:raise ValueError('Native execution changed an original assertion: '+name)
    receipt.update(verified_after_native_execution=True,actual_executed_source_sha256=actual)
    save(Path(result)/'canonical-upstream-executed-attestation.json',receipt)
    return receipt


def embedded_assertion_projection(repair):
    """Only the independently reviewed Pest rotate unit may inhabit production."""
    projection=repair.get('projection')
    if projection is None:return None
    if (projection!={'policy':'pest_rotate_embedded_test_v1','function':'rotate'}
            or repair.get('root')!='app' or repair.get('path')!='meta/src/optimizer/mod.rs'
            or repair.get('kind')!='unsupported_assumption' or repair.get('phases')!=[1,2]):
        raise ValueError('Unsupported embedded assertion projection')
    return projection


def embedded_rust_unit(text, repair):
    """Locate one attributed unit without treating Rust literals as braces/code."""
    if not embedded_assertion_projection(repair):raise ValueError('Missing embedded unit projection')
    # Mask comments, escaped strings/chars, raw strings and lifetimes, retaining
    # offsets. Fail closed on malformed literals rather than guessing a range.
    token=re.compile(r'//[^\n]*|/\*|(?:br|r)(?P<hashes>\#*)"|b?"|b?\'(?:\\.|[^\'\\\n])\'')
    code=list(text);pos=0
    while True:
        match=token.search(text,pos)
        if not match:break
        start=match.start();literal=match.group();end=match.end()
        if literal=='/*':
            depth=1
            while depth:
                opening=text.find('/*',end);closing=text.find('*/',end)
                if closing<0:raise ValueError('Unterminated Rust block comment')
                if opening>=0 and opening<closing:depth+=1;end=opening+2
                else:depth-=1;end=closing+2
        elif match.group('hashes') is not None:
            closing=text.find('"'+match.group('hashes'),end)
            if closing<0:raise ValueError('Unterminated Rust raw string')
            end=closing+1+len(match.group('hashes'))
        elif literal in {'"','b"'}:
            while end<len(text):
                if text[end]=='\\':end+=2
                elif text[end]=='"':end+=1;break
                else:end+=1
            else:raise ValueError('Unterminated Rust string')
        code[start:end]=['\n' if c=='\n' else ' ' for c in text[start:end]];pos=end
    masked=''.join(code)
    matches=list(re.finditer(r'(?m)^[ \t]*#\[test\][ \t]*\r?\n[ \t]*fn[ \t]+rotate[ \t]*\([ \t]*\)[ \t]*\{',masked))
    if len(matches)!=1:raise ValueError('Embedded Rust test identity is not unique')
    match=matches[0];start=match.start();opening=match.end()-1;depth=1;end=opening+1
    while end<len(masked) and depth:
        depth+=(masked[end]=='{')-(masked[end]=='}');end+=1
    if depth:raise ValueError('Unterminated embedded Rust test unit')
    # Require a lexical cfg(test) module containing this function, never a
    # production function or a string spelling a test attribute.
    modules=list(re.finditer(r'#\[cfg\(test\)\]\s*mod\s+tests\s*\{',masked[:start]))
    if not modules:raise ValueError('Embedded Rust unit is outside cfg(test) tests module')
    body=masked[modules[-1].end():start]
    if body.count('{')!=body.count('}'):raise ValueError('Embedded Rust unit is not a direct test-module member')
    return start,end,text[start:end]


def embedded_assertion_units(selected,repairs,*,round_revision_authority=None):
    """Bind exact embedded test units, never the surrounding solver production."""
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


def assertion_production_sha(path, repairs):
    """Keep embedded-test production files in source gates with only units omitted."""
    applicable=[r for r in repairs if r.get('path')==str(path).replace('\\','/').removeprefix('/app/')
        and r.get('root')=='app' and embedded_assertion_projection(r)]
    target=safe(path)
    if not applicable:return sha(target) if target.is_file() else None
    text=target.read_bytes().decode('utf-8')
    for repair in applicable:
        start,end,_=embedded_rust_unit(text,repair);text=text[:start]+text[end:]
    return hashlib.sha256(text.encode()).hexdigest()


def corrected_assertion_files(files, repairs, phase, *, round_revision_authority=None):
    """Apply exact reviewed assertion/fixture corrections to copied test text."""
    import ast
    output=dict(files);ids=set()
    protected={'test.sh','grader.py','config.json','setup.sh','conftest.py'}
    for repair in repairs:
        name=repair['path'];root=repair['root'];key=(root,name)
        path=Path(name)
        fixture=(root=='app' and 'testdata' in path.parts[:-1]
            and isinstance(round_revision_authority,dict)
            and any(edit.get('id')==repair.get('id')
                for edit in round_revision_authority.get('plan',{}).get('phase_assertion_edits',[])))
        if fixture:
            validate_round_revision_assertion_authority(repairs,round_revision_authority)
        if (not repair.get('id') or repair['id'] in ids or root not in {'official_tests','app'}
                or path.is_absolute() or '..' in path.parts or '.git' in path.parts
                or path.name in protected or (path.suffix not in {'.py','.go','.js','.ts','.rs','.java','.cs','.rb','.cpp','.c','.h'}
                    and not fixture and not (root=='official_tests' and name=='workflows.yaml'))):
            raise ValueError('Invalid assertion repair target')
        ids.add(repair['id'])
        if repair.get('kind') not in {'unsupported_assumption','retired_assertion','deferred_assertion'}:
            raise ValueError('Invalid assertion repair purpose')
        if repair.get('kind') == 'deferred_assertion':
            validate_round_revision_assertion_authority(repairs, round_revision_authority)
            if repair.get('phases') != [1]:
                raise ValueError('Deferred assertions may be changed only in round one')
        phases=repair.get('phases',[])
        if not phases or set(phases)-{1,2} or (repair['kind']=='retired_assertion' and phases!=[2]):
            raise ValueError('Retired assertions may be changed only in round two')
        if not repair.get('public_quote') or not repair.get('reason'):
            raise ValueError('Assertion correction requires public grounding')
        if phase not in phases:continue
        projection=embedded_assertion_projection(repair)
        if root=='app' and not fixture and not projection and not (any(p in {'test','tests','__tests__','spec','specs'} for p in path.parts)
                or path.name.startswith('test_') or path.name.endswith(('_test.go','.test.js','.spec.js','.test.ts','.spec.ts'))):
            raise ValueError('Application correction must target a native test file')
        if key not in output:raise ValueError('Assertion target is not in frozen native evidence: '+name)
        before=output[key];old=repair.get('old','');new=repair.get('new','')
        if not old or before.count(old)!=1:
            raise ValueError('Assertion repair anchor is not unique: '+repair['id'])
        after=before.replace(old,new,1)
        if projection:
            a,b,unit=embedded_rust_unit(before,repair)
            c,d,_=embedded_rust_unit(after,repair)
            if (old not in unit or before[:a]+before[b:]!=after[:c]+after[d:]):
                raise ValueError('Embedded assertion correction changed production or another unit')
        # Test identities and collection remain mandatory. No skip, exit or
        # runner hooks can be introduced as a substitute for corrected checks.
        for token in ['pytest.skip','pytest.xfail','pytest.exit','pytest.importorskip','mark.skip',
                'mark.xfail','os._exit','pytest_collection_modifyitems']:
            if after.count(token)>before.count(token):raise ValueError('Assertion repair introduces a bypass')
        if path.suffix=='.py':
            def names(text):
                tree=ast.parse(text)
                return {(n.name,n.__class__.__name__) for n in ast.walk(tree)
                    if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))
                    and (n.name.startswith('test') or n.name.startswith('Test'))}
            if names(before)!=names(after):raise ValueError('Assertion repair changed test identities')
        output[key]=after
    return output


def apply_assertion_repairs(material, request, phase, result, official_root='/tests', app_root='/app'):
    repairs=material.get('assertion_repairs',[])
    if not repairs:return {}
    identity=assertion_policy_hash(repairs)
    approval=request.get('assertion_repair_approval',{})
    if (approval.get('passed') is not True or approval.get('policy_sha256')!=identity
            or approval.get('source_files_verified') is not True):
        raise ValueError('Assertion corrections lack independent approval for these exact bytes')
    roots={'official_tests':Path(official_root).resolve(),'app':Path(app_root).resolve()}
    files={};paths={}
    for r in repairs:
        key=(r['root'],r['path']);base=roots[r['root']];path=base/r['path']
        if not path.resolve().is_relative_to(base) or path.is_symlink() or not path.is_file():
            raise ValueError('Unsafe or missing assertion repair file')
        paths[key]=path
        canonical=approval.get('canonical_test_files',{}).get(r['root']+'/'+r['path'])
        if (not isinstance(canonical,str) or hashlib.sha256(canonical.encode()).hexdigest()!=
                approval.get('canonical_source_sha256',{}).get(r['root']+'/'+r['path'])):
            raise ValueError('Approved canonical assertion bytes missing')
        # Install trusted tests into this grading copy, just as the official
        # patch does. Solver snapshots and production files remain untouched.
        files[key]=canonical
    authority=approval.get('round_revision_authority')
    if authority is not None:
        validate_round_revision_assertion_authority(repairs, authority)
        if request.get('round_revision_assertion_authority_sha256') != assertion_policy_hash(authority):
            raise ValueError('Runtime round-revision authority differs from controller approval')
    corrected=corrected_assertion_files(files,repairs,phase,round_revision_authority=authority)
    receipt=dict(policy_sha256=identity,phase=phase,independently_approved=True,
        frozen_upstream_artifacts_modified=False,evaluation_assertions_corrected=True,files=[])
    for key,after in corrected.items():
        path=paths[key];before=files[key]
        record=dict(root=key[0],path=key[1],
            before_sha256=hashlib.sha256(before.encode()).hexdigest(),
            after_sha256=hashlib.sha256(after.encode()).hexdigest(),changed=before!=after)
        projected=[r for r in repairs if (r['root'],r['path'])==key and embedded_assertion_projection(r)]
        if projected:
            if len(projected)!=1:raise ValueError('Multiple embedded projections for one production file')
            repair=projected[0];_,_,canonical_unit=embedded_rust_unit(before,repair)
            _,_,effective_unit=embedded_rust_unit(after,repair)
            actual=path.read_bytes().decode('utf-8');start,end,previous=embedded_rust_unit(actual,repair)
            installed=actual[:start]+effective_unit+actual[end:]
            a,b,_=embedded_rust_unit(installed,repair)
            surrounding=actual[:start]+actual[end:]
            if surrounding!=installed[:a]+installed[b:]:raise ValueError('Embedded install changed production bytes')
            record.update(projection=repair['projection'],canonical_unit_sha256=hashlib.sha256(canonical_unit.encode()).hexdigest(),
                effective_unit_sha256=hashlib.sha256(effective_unit.encode()).hexdigest(),
                actual_surrounding_sha256=hashlib.sha256(surrounding.encode()).hexdigest(),
                surrounding_production_bytes_preserved=True,actual_before_unit_sha256=hashlib.sha256(previous.encode()).hexdigest())
            path.write_bytes(installed.encode('utf-8'))
        elif path.read_bytes()!=after.encode('utf-8'):path.write_bytes(after.encode('utf-8'))
        receipt['files'].append(record)
    save(Path(result)/'assertion-repairs.json',receipt)
    return receipt


def install_probe_assertions(material,request,state,result,official_root='/tests',app_root='/app'):
    """Make approved phase copies available to probes importing official tests."""
    phase=2 if state=='round2' or request.get('enable_reviewed_subcase_retirements') else 1
    apply_assertion_repairs(material,request,phase,result,official_root,app_root)
    return phase


def executed_assertion_attestation(material, request, phase, result,
                                   official_root='/tests', app_root='/app'):
    """Verify the phase-effective assertion bytes present after native execution."""
    if not material.get('assertion_repairs'):
        return {}
    approval=request.get('assertion_repair_approval',{})
    if (approval.get('passed') is not True or
            approval.get('policy_sha256')!=assertion_policy_hash(material['assertion_repairs'])):
        raise ValueError('Executed assertion attestation lacks matching approval')
    roots={'official_tests':Path(official_root).resolve(),'app':Path(app_root).resolve()}
    expected=approval.get('effective_source_sha256',{}).get(str(phase),{})
    rows={}
    projection_rows={}
    for repair in material['assertion_repairs']:
        name=repair['root']+'/'+repair['path']
        base=roots[repair['root']];path=base/repair['path']
        if not path.resolve().is_relative_to(base) or path.is_symlink() or not path.is_file():
            raise ValueError('Executed assertion path is unsafe or absent: '+name)
        projection=embedded_assertion_projection(repair)
        if projection:
            canonical=approval['canonical_test_files'][name]
            effective=corrected_assertion_files({(repair['root'],repair['path']):canonical},[repair],phase,
                round_revision_authority=approval.get('round_revision_authority'))
            _,_,wanted=embedded_rust_unit(effective[(repair['root'],repair['path'])],repair)
            text=path.read_bytes().decode('utf-8');start,end,unit=embedded_rust_unit(text,repair)
            actual=hashlib.sha256(unit.encode()).hexdigest()
            install=load(Path(result)/'assertion-repairs.json')
            records=[r for r in install.get('files',[]) if r['root']+'/'+r['path']==name]
            surrounding=hashlib.sha256((text[:start]+text[end:]).encode()).hexdigest()
            if (unit!=wanted or len(records)!=1 or install.get('phase')!=phase
                    or records[0].get('effective_unit_sha256')!=actual
                    or records[0].get('actual_surrounding_sha256')!=surrounding):
                raise ValueError('Executed embedded unit or production context changed: '+name)
            projection_rows[name]=dict(projection=projection,phase=phase,unit_sha256=actual,
                surrounding_sha256=surrounding,surrounding_production_bytes_preserved=True)
            continue
        actual=sha(path)
        if actual!=expected.get(name):
            raise ValueError('Executed assertion bytes differ from approved phase: '+name)
        rows[name]=actual
    receipt=dict(phase=phase,policy_sha256=approval['policy_sha256'],
        canonical_source_sha256=approval.get('canonical_source_sha256',{}),
        effective_source_sha256=rows,embedded_unit_projections=projection_rows,verified_after_native_execution=True)
    save(Path(result)/'executed-assertion-attestation.json',receipt)
    return receipt


def safe(name):
    p = Path('/app') / name
    if Path(name).is_absolute() or '..' in Path(name).parts or not p.resolve().is_relative_to(Path('/app').resolve()):
        raise ValueError('Unsafe material path: ' + name)
    return p


def optional_source_identity(names, root='/app'):
    """Read diagnostic source bytes without imposing mutation-path constraints.

    Repository-visible source symlinks may legitimately point to installed code.
    These optional hashes neither authorize writes nor establish canonical tests.
    Missing/unreadable source identities must not change a behavioral result.
    """
    hashes, unavailable = {}, {}
    root = Path(root)
    for name in sorted(names):
        try:
            relative = Path(name)
            if relative.is_absolute() or '..' in relative.parts:
                raise ValueError('not a repository-relative source path')
            path = root / relative
            if not path.is_file():
                raise OSError('source is missing or is not a file')
            hashes[name] = sha(path)
        except (OSError, ValueError, RuntimeError) as error:
            hashes[name] = None
            unavailable[name] = dict(status='unavailable', reason=str(error))
    return hashes, unavailable


def source_files():
    excluded = {'.git', 'node_modules', '__pycache__', '.venv', 'target', 'build', 'dist', '.pytest_cache'}
    root = Path('/app')
    roots = [root]
    # Some official reference recipes implement the required public API by
    # re-exporting an installed npm package. Include that actual implementation
    # in construction evidence, while skipping unrelated installed dependencies.
    for entry in root.glob('*.js'):
        if entry.stat().st_size > 10000:
            continue
        for name in re.findall(r'require\([\'"](@?[^\'".][^\'"]*)[\'"]\)', entry.read_text(errors='replace')):
            parts = name.split('/')
            package = '/'.join(parts[:2]) if name.startswith('@') else parts[0]
            candidate = root / 'node_modules' / package
            if candidate.is_dir() and candidate.resolve().is_relative_to(root.resolve()):
                roots.append(candidate)
                manifest = candidate / 'package.json'
                if manifest.is_file():
                    try:
                        main = candidate / json.loads(manifest.read_text()).get('main', 'index.js')
                        if main.is_file() and main.resolve().is_relative_to(candidate.resolve()):
                            roots.append(main.parent)
                    except (ValueError, OSError):
                        pass
    files = set()
    for start in roots:
        for directory, dirs, names in os.walk(start):
            dirs[:] = [d for d in dirs if d not in excluded and not (Path(directory) / d).is_symlink()]
            for name in names:
                p = Path(directory) / name
                if p.is_file() and not p.is_symlink() and p.suffix not in {'.pyc', '.so', '.a', '.o', '.png', '.jpg', '.gif', '.pdf'}:
                    files.add(p)
    return sorted(files)


def test_evidence(root=Path('/tests')):
    examples, omitted, used = {}, [], 0
    assertion_suffixes = {'.py', '.java', '.go', '.js', '.mjs', '.ts', '.mts', '.rs', '.cpp', '.c',
                          '.h', '.hpp', '.kt', '.cs', '.swift', '.sh'}
    files = sorted(root.rglob('*'), key=lambda p: (p.suffix not in assertion_suffixes, p.as_posix()))
    for p in files:
        if not p.is_file():
            continue
        name = p.relative_to(root).as_posix()
        assertion_source = p.suffix in assertion_suffixes
        try:
            text = p.read_text()
        except (OSError, UnicodeError):
            omitted.append(dict(path=name, reason='non-text fixture', assertion_source=assertion_source,
                                sha256=sha(p), bytes=p.stat().st_size))
            continue
        limit = 650000 if assertion_source else 120000
        if len(text) > limit or used + len(text) > 2000000:
            omitted.append(dict(path=name, reason='context budget', size=len(text),
                                assertion_source=assertion_source, sha256=sha(p)))
            continue
        examples[name] = dict(content=text, complete=True)
        used += len(text)
    return examples, omitted


def node_id(node):
    file, sep, tail = node.partition('::')
    if '/tests/' in file or file.startswith('tests/'):
        file = 'tests/' + file.split('/tests/')[-1].removeprefix('tests/')
    elif '/app/' in file:
        file = file.split('/app/', 1)[1]
    return file + sep + tail


def complete_capture(path):
    """Keep every native pytest session when the official driver isolates files."""
    path = Path(path)
    records = sorted(path.with_name(path.name + '.sessions').glob('*.json'))
    if not records:
        return load(path) if path.exists() else {}
    sessions = [load(p) for p in records]
    exits = [s.get('exitstatus') for s in sessions]
    return dict(exitstatus=next((e for e in exits if e not in {0, 1}), max(exits)),
        collected=sorted({n for s in sessions for n in s.get('collected', [])}),
        events=[e for s in sessions for e in s.get('events', [])],
        native_session_count=len(sessions))


def capture_statuses(capture):
    statuses = {node_id(n): 'MISSING' for n in capture.get('collected', [])}
    for event in capture.get('events', []):
        node = node_id(event['nodeid'])
        when, outcome = event['when'], event['outcome']
        if outcome == 'failed':
            statuses[node] = ('FAILED' if when == 'call' and not event.get('infrastructure_error')
                              else 'ERROR')
        elif outcome == 'skipped' and statuses.get(node) not in {'FAILED', 'ERROR'}:
            statuses[node] = 'SKIPPED'
        elif when == 'call' and outcome == 'passed' and statuses.get(node) not in {'ERROR', 'FAILED'}:
            statuses[node] = 'PASSED'
    return statuses


def ctrf_statuses(tests):
    statuses, infra = {}, []
    for test in tests:
        node = 'ctrf::' + json.dumps([test.get('suite'), test.get('filePath'), test['name']], separators=(',', ':'))
        if node in statuses:
            infra.append('Duplicate official CTRF case identity')
        outcome = {'passed': 'PASSED', 'failed': 'FAILED', 'skipped': 'SKIPPED'}.get(test['status'], 'ERROR')
        diagnostic = str(test.get('message', '')) + '\n' + str(test.get('trace', ''))
        structural = (re.fullmatch(r'missing-\d+', test['name']) is not None or
            test['name'] in {'<harness>', '<build>'} or
            any(marker in diagnostic.lower() for marker in [
                'no result (harness did not run this case)', 'timed out', 'timeoutexception',
                'timeoutexpired', 'timeout exceeded', 'classnotfoundexception: harness',
                'could not find or load main class', 'error while loading shared libraries',
                'candidate setup.sh did not install', 'did not emit a ctrf']) or diagnostic.strip().lower() == 'timeout')
        if outcome != 'PASSED' and structural:
            outcome = 'ERROR'
            infra.append('Native harness/build/loading/timeout failure: ' + node)
        statuses[node] = outcome
    return statuses, infra


def apply_reference(material):
    for edit in material.get('reference_edits', []):
        p = safe(edit['path'])
        if '/tests/' in str(p) or p.name.startswith('test_'):
            raise ValueError('Reference edit targets a test')
        body = p.read_text()
        if body.count(edit['old']) != 1:
            raise ValueError('Reference anchor not unique: ' + edit['path'])
        p.write_text(body.replace(edit['old'], edit['new'], 1))
    for name, body in material.get('reference_create_files', {}).items():
        p = safe(name)
        if p.exists():
            raise ValueError('Reference creation overwrites source')
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body)
    for name in material.get('reference_delete_files', []):
        safe(name).unlink()


def prepare_official_git_ownership(request, env, app):
    """Preserve the frozen driver's preparation before its checked setup."""
    command=['bash','-c',"git config --system --add safe.directory '*' 2>/dev/null || true"]
    process=subprocess.run(command,cwd=app,env=env,capture_output=True,text=True,
        timeout=request.get('test_timeout',900))
    return dict(command=command,returncode=process.returncode,
        ordering='before_checked_setup',same_as_official_git_ownership_preparation=True)


def enforce_offline_build(request, results, env, app=Path('/app')):
    """Enforce an explicitly approved offline setup protocol before every suite."""
    policy=request.get('evaluation_build_gate')
    if not policy:return None
    if policy not in {'goawk_offline_build_v1','e2e_offline_setup_v1','cement_offline_setup_redis_v1'}:
        raise ValueError('Unsupported evaluation build gate')
    artifact=app/'goawk' if policy=='goawk_offline_build_v1' else None
    receipt=dict(protocol=policy,command=['bash','./setup.sh'],passed=False,
        failure_classification='infrastructure',official_setup_script_modified=False)
    # The frozen E2E driver prepares Git ownership BEFORE setup. Preserve that
    # prerequisite when moving its single checked setup into the controller:
    # build tools may strip environment-only GIT_CONFIG_* workarounds.
    receipt['pre_setup_preparation']=prepare_official_git_ownership(request,env,app)
    if artifact is not None:
        before=sha(artifact) if artifact.is_file() else None
        if artifact.exists() or artifact.is_symlink():artifact.unlink()
        receipt.update(preexisting_artifact_sha256=before,artifact='/app/goawk',
            stale_artifact_removed=True)
    with (results/'build.stdout.txt').open('w') as out,(results/'build.stderr.txt').open('w') as err:
        try:
            build=subprocess.run(receipt['command'],cwd=app,env=env,stdout=out,stderr=err,
                timeout=request.get('test_timeout',900))
        except subprocess.TimeoutExpired:
            receipt.update(timed_out=True,returncode=None)
            save(results/'offline-build-gate.json',receipt)
            raise RuntimeError('Required offline setup timed out; infrastructure failure')
    receipt['returncode']=build.returncode
    receipt['passed']=build.returncode==0
    if artifact is not None:
        receipt['artifact_produced']=artifact.is_file() and os.access(artifact,os.X_OK)
        receipt['passed']=receipt['passed'] and receipt['artifact_produced']
        if artifact.is_file():receipt['artifact_sha256']=sha(artifact)
    save(results/'offline-build-gate.json',receipt)
    if not receipt['passed']:
        if artifact is None:
            raise RuntimeError('Required offline setup failed; infrastructure failure cannot be bypassed by the official driver')
        raise RuntimeError('Required offline GoAWK build failed; stale executable cannot satisfy the build contract')
    if policy=='cement_offline_setup_redis_v1':
        receipt['redis_startup_passed']=False
        for label,command in [('redis-start',['redis-server','--daemonize','yes']),
                              ('redis-ready',['redis-cli','ping'])]:
            try:
                process=subprocess.run(command,cwd=app,env=env,capture_output=True,text=True,timeout=30)
            except (OSError,subprocess.TimeoutExpired) as error:
                receipt.update(passed=False,redis_infrastructure_error=str(error))
                save(results/'offline-build-gate.json',receipt)
                raise RuntimeError('Required Redis startup/readiness failed; infrastructure failure') from error
            (results/(label+'.stdout.txt')).write_text(process.stdout)
            (results/(label+'.stderr.txt')).write_text(process.stderr)
            receipt[label]=dict(command=command,returncode=process.returncode)
            if process.returncode or (label=='redis-ready' and process.stdout.strip()!='PONG'):
                receipt['passed']=False;save(results/'offline-build-gate.json',receipt)
                raise RuntimeError('Required Redis startup/readiness failed; infrastructure failure')
        receipt['redis_startup_passed']=True
        save(results/'offline-build-gate.json',receipt)
    return receipt


def official_driver_after_checked_setup(request, results, original=Path('/tests/test.sh')):
    """Run the rest of the official driver after the single checked setup call.

    Preserve the frozen original; the private execution copy removes exactly
    its standalone duplicate setup invocation, never assertion or reward code.
    """
    policy=request.get('evaluation_build_gate')
    if not policy:return original
    if policy not in {'goawk_offline_build_v1','e2e_offline_setup_v1','cement_offline_setup_redis_v1'}:
        raise ValueError('Unsupported evaluation build gate')
    receipt_path=results/'offline-build-gate.json'
    receipt=load(receipt_path)
    if receipt.get('protocol')!=policy or receipt.get('passed') is not True:
        raise RuntimeError('Official driver requires successful checked setup first')
    body=original.read_text()
    pattern=r'(?m)^[ \t]*bash[ \t]+\./setup\.sh[ \t]*$'
    if len(re.findall(pattern,body))!=1:
        raise RuntimeError('Versioned setup correction requires one exact original setup invocation')
    corrected=re.sub(pattern,': # offline setup already executed successfully by the trusted controller',body,count=1)
    if policy=='cement_offline_setup_redis_v1':
        redis_pattern=r'(?m)^[ \t]*redis-server[ \t]+--daemonize[ \t]+yes[ \t]*$'
        if receipt.get('redis_startup_passed') is not True or len(re.findall(redis_pattern,body))!=1:
            raise RuntimeError('Versioned Redis correction requires successful startup and one exact original invocation')
        corrected=re.sub(redis_pattern,': # Redis startup and readiness already checked by the trusted controller',corrected,count=1)
        receipt['duplicate_redis_startup_invocations_removed']=1
    target=results/'checked-official-driver.sh';target.write_text(corrected)
    receipt.update(setup_execution_policy='exactly_once_before_driver',
        original_driver_sha256=sha(original),execution_driver_sha256=sha(target),
        original_driver_modified=False,duplicate_setup_invocations_removed=1)
    save(receipt_path,receipt)
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'test', 'apply'])
    parser.add_argument('--state', default='round1')
    parser.add_argument('--group', default='upstream')
    args = parser.parse_args()
    results = Path('/results')
    results.mkdir(exist_ok=True)
    os.chdir('/app')
    request = load('/payload/request.json')
    native_runtime_profile=None
    if request.get('native_runtime_profile'):
        try:from kafka_runtime import attest
        except ModuleNotFoundError:from .kafka_runtime import attest
        native_runtime_profile=attest(request)
        save(results/'native-runtime-profile.json',native_runtime_profile)
    material_path = Path('/payload/material.json')
    material = load(material_path) if material_path.exists() else {}
    if args.action == 'apply':
        apply_reference(material)
        return
    original_hashes = {p.relative_to('/tests').as_posix(): sha(p)
                       for p in sorted(Path('/tests').rglob('*')) if p.is_file()}
    if request.get('original_test_sha256') is not None and original_hashes != request['original_test_sha256']:
        raise RuntimeError('Original hidden tests differ from the frozen source bytes')
    original_manifest = hashlib.sha256(json.dumps(original_hashes, sort_keys=True).encode()).hexdigest()
    if args.action == 'prepare':
        files = source_files()
        paths = request.get('context_source_paths', [])
        selected = [p for p in files if any(p.relative_to('/app').as_posix() == n or
                    p.relative_to('/app').as_posix().startswith(n.rstrip('/') + '/') for n in paths)]
        source, used, omitted = {}, 0, []
        for p in selected:
            try:
                text = p.read_text()
            except (UnicodeError, OSError):
                omitted.append(dict(path=p.relative_to('/app').as_posix(), reason='unreadable text'))
                continue
            if len(text) > 800000 or used + len(text) > 1600000:
                omitted.append(dict(path=p.relative_to('/app').as_posix(), reason='context budget', size=len(text)))
                continue
            source[p.relative_to('/app').as_posix()] = dict(content=text, complete=True, sha256=sha(p))
            used += len(text)
        examples, omitted_tests = test_evidence()
        save(results / 'context.json', dict(repository_root='/app', source_files=source,
            source_paths=list(source), neighbor_paths=[p.relative_to('/app').as_posix() for p in files],
            omitted_source_files=omitted, omitted_test_files=omitted_tests,
            original_test_manifest_sha256=original_manifest,
            test_examples=examples))
        return
    hashes = {}
    reset_verifier_output()
    if args.state == 'round2':
        apply_reference(material)
    if material.get('test_edits'):
        raise ValueError('E2E adapter requires standalone probes, no original test edits')
    source_paths = set(request.get('source_paths', [])) | {e['path'] for e in material.get('reference_edits', [])}
    source_paths |= set(material.get('reference_create_files', {})) | set(material.get('reference_delete_files', []))
    source_paths -= {r['path'] for r in material.get('assertion_repairs',[]) if r.get('root')=='app'}
    source_hashes, unavailable_source_identities = optional_source_identity(source_paths)
    capture = results / 'capture.json'
    env = dict(os.environ, SWEFLIP_CAPTURE=str(capture), PYTHONPATH='/payload:' + os.environ.get('PYTHONPATH', ''))
    env['PYTEST_ADDOPTS'] = '-p capture_plugin ' + os.environ.get('PYTEST_ADDOPTS', '')
    if request.get('openapi_unknown_semantics_review_policy'):
        env['SWEFLIP_OPENAPI_EVIDENCE_DIR']=str(results/'openapi-generated-evidence')
    start = time.time()
    build_receipt=enforce_offline_build(request,results,env)
    official_driver=official_driver_after_checked_setup(request,results)
    if build_receipt is not None:build_receipt=load(results/'offline-build-gate.json')
    if args.group == 'upstream':
        phase=2 if args.state=='round2' or request.get('enable_reviewed_subcase_retirements') else 1
        corrections=apply_assertion_repairs(material,request,phase,results)
        freeze_upstream_assertions(request,material,phase,results,kind='e2e',root='/tests')
        effective_hashes={p.relative_to('/tests').as_posix():sha(p)
            for p in Path('/tests').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
        argv = ['bash', str(official_driver)]
        selectors = ['official:test.sh']
    else:
        selectors = material['groups'][args.group]['selectors']
        # Install the candidate exactly as the official driver does, offline.
        setup_env=env
        setup_argv=['bash','./setup.sh']
        if request.get('trial_probe_setup_follow_official_driver',False):
            # Official drivers may compile missing build outputs or copy Java
            # service registrations after setup.sh. Reproduce the entire
            # unchanged driver in this private clone before testing probes.
            # Capture its results separately; they are not probe outcomes.
            setup_env=dict(env,SWEFLIP_CAPTURE=str(results/'setup-capture.json'))
            setup_argv=['bash',str(official_driver)]
        with (results / 'setup.stdout.txt').open('w') as out, (results / 'setup.stderr.txt').open('w') as err:
            if build_receipt is not None and not request.get('trial_probe_setup_follow_official_driver',False):
                setup=subprocess.CompletedProcess(setup_argv,0)
                out.write('Offline setup already executed successfully by the trusted controller.\n')
            else:
                setup = subprocess.run(setup_argv, env=setup_env, stdout=out, stderr=err,
                                       timeout=request.get('test_timeout', 900))
        if setup.returncode and not request.get('trial_probe_setup_follow_official_driver', False):
            raise RuntimeError('Offline candidate setup failed: ' + (results / 'setup.stderr.txt').read_text()[-4000:])
        phase=install_probe_assertions(material,request,args.state,results)
        hashes=install_generated_probes(material)
        env['PYTHONPATH'] = '/payload/probe-libs:' + env['PYTHONPATH']
        env['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'
        env['SWEFLIP_GENERATED_ROOT']='/payload/generated-probes'
        argv = [sys.executable, '-m', 'pytest', '-c', '/payload/pytest.ini', '--noconftest', '--rootdir=/app', '-v', '-rA', *generated_probe_selectors(selectors)]
    generated_attestation=verify_generated_probes(hashes)
    with (results / 'stdout.txt').open('w') as out, (results / 'stderr.txt').open('w') as err:
        remaining = max(1, request.get('test_timeout', 900) - (time.time() - start))
        run = subprocess.run(argv, env=env, stdout=out, stderr=err, timeout=remaining)
    generated_attestation=verify_generated_probes(hashes)
    save(results/'generated-probe-attestation.json',generated_attestation)
    upstream_attestation=None
    if args.group=='upstream':
        upstream_attestation=attest_upstream_assertions(results,root='/tests')
        hashes=upstream_attestation['actual_executed_source_sha256']
    cap = complete_capture(capture)
    if cap:
        save(capture, cap)
    statuses = capture_statuses(cap)
    infra = []
    if args.group != 'upstream' and (not capture.exists() or cap.get('exitstatus') not in {0, 1}):
        infra.append('Native collection/setup execution did not complete normally')
    if any(v in {'ERROR', 'MISSING'} for v in statuses.values()):
        infra.append('Native collection/setup/teardown error or incomplete named result')
    if args.group == 'upstream':
        ctrf_path = Path('/logs/verifier/ctrf.json')
        ctrf = load(ctrf_path) if ctrf_path.exists() else {}
        save(results / 'ctrf.json', ctrf)
        reward = Path('/logs/verifier/reward.txt')
        if reward.exists():
            (results / 'official-reward.txt').write_text(reward.read_text())
        ctrf_tests = ctrf.get('results', {}).get('tests', [])
        if not capture.exists():
            # Non-Python official drivers already publish their own native CTRF
            # report. Preserve its identities and outcomes without inferring
            # failures from missing cases or parsing compilation messages.
            statuses, native_errors = ctrf_statuses(ctrf_tests)
            infra.extend(native_errors)
        elif cap.get('exitstatus') not in {0, 1}:
            infra.append('Official pytest collection/setup failed')
        if len(ctrf_tests) != request['original_test_case_count'] or len(statuses) != request['original_test_case_count']:
            infra.append('Official case count does not match complete native capture')
        if not reward.exists() or (reward.read_text().strip() == '1') != all(v == 'PASSED' for v in statuses.values()):
            infra.append('Official reward disagrees with native capture')
        if any(not (Path('/tests') / name).is_file() or sha(Path('/tests') / name) != value
               for name, value in effective_hashes.items()):
            infra.append('Effective native test source changed during execution')
        examples, omitted_tests = test_evidence()
        save(results / 'failed-test-context.json', examples)
        save(results / 'omitted-test-context.json', omitted_tests)
    if args.group=='p2p':
        try:
            harvest_artifact_payloads(results,state=args.state,group=args.group,
                source_hashes=source_hashes,test_hashes=hashes)
        except (OSError,ValueError,TypeError) as error:
            infra.append('Artifact evidence collection failed: '+str(error))
    attestation={}
    if material.get('assertion_repairs'):
        try:
            attestation=executed_assertion_attestation(material,request,phase,results)
        except ValueError as error:
            infra.append(str(error))
    elif upstream_attestation is not None:
        attestation=upstream_attestation
    openapi_semantics=None
    if request.get('openapi_unknown_semantics_review_policy'):
        try:
            from openapi_unknown_semantics_review import collect_openapi_unknown_source
        except ModuleNotFoundError:
            from .openapi_unknown_semantics_review import collect_openapi_unknown_source
        openapi_semantics=collect_openapi_unknown_source(request,results,state=args.state,group=args.group)
    cnf_semantics=None
    mongita_semantics=None
    if request.get('mongita_boundary_semantics_review_policy'):
        try:
            from mongita_boundary_semantics_review import collect_mongita_boundary_source
        except ModuleNotFoundError:
            from .mongita_boundary_semantics_review import collect_mongita_boundary_source
        mongita_semantics=collect_mongita_boundary_source(request,results,state=args.state,group=args.group)
    invoke_semantics=None
    if request.get('invoke_call_semantics_review_policy'):
        try:
            from invoke_call_semantics_review import collect_invoke_call_source
        except ImportError:
            from .invoke_call_semantics_review import collect_invoke_call_source
        invoke_semantics=collect_invoke_call_source(request,results,state=args.state,group=args.group)
    beaker_semantics=None
    if request.get('beaker_hmac_semantics_review_policy'):
        try:
            from beaker_hmac_semantics_review import collect_beaker_hmac_source
        except ModuleNotFoundError:
            from .beaker_hmac_semantics_review import collect_beaker_hmac_source
        beaker_semantics=collect_beaker_hmac_source(request,results,state=args.state,group=args.group)
    if request.get('pysmt_cnf_semantics_review_policy'):
        try:
            from pysmt_cnf_semantics_review import collect_pysmt_cnf_source
        except ModuleNotFoundError:
            from .pysmt_cnf_semantics_review import collect_pysmt_cnf_source
        cnf_semantics=collect_pysmt_cnf_source(request,results,state=args.state,group=args.group)
    save(results / 'result.json', dict(ok=True, state=args.state, group=args.group, statuses=statuses,
        test_sha256=hashes, source_sha256=source_hashes, selectors=selectors,
        optional_source_identity_unavailable=unavailable_source_identities,
        original_test_manifest_sha256=original_manifest, original_test_file_count=len(original_hashes),
        assertion_repair_policy_sha256=assertion_policy_hash(material['assertion_repairs'])
            if material.get('assertion_repairs') else None,
        original_source_artifacts_preserved=True,
        native_runtime_profile=native_runtime_profile,
        offline_build_gate=build_receipt,
        executed_assertion_attestation=attestation,
        original_upstream_execution_attestation=upstream_attestation,
        generated_probe_attestation=generated_attestation,
        openapi_unknown_semantics_collection=openapi_semantics,
        pysmt_cnf_semantics_collection=cnf_semantics,
        beaker_hmac_semantics_collection=beaker_semantics,
        mongita_boundary_semantics_collection=mongita_semantics,
        invoke_call_semantics_collection=invoke_semantics,
        native_returncode=run.returncode, native_infrastructure_errors=infra,
        elapsed_seconds=round(time.time() - start, 2)))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        Path('/results').mkdir(exist_ok=True)
        save('/results/result.json', dict(ok=False, statuses={}, error=str(error), traceback=traceback.format_exc()))
        raise
