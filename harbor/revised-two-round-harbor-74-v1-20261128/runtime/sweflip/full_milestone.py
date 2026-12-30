"""One construction unit per complete, frozen SWE-Milestone workspace."""
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

from .milestone_sources import ROOT, SNAPSHOT, inventory, prepare
from .milestone_identity import canonicalizer


def benchmark_recovery_configuration(obligations):
    """Measure required Go benchmarks even if an excluded test stops them.

    All original configurations still execute unchanged. Go suppresses every
    benchmark in a package when any ordinary test fails, including an officially
    excluded test. This additional invocation runs the original benchmark code;
    it cannot satisfy or suppress any ordinary test obligation.
    """
    packages = sorted({node.split('/Benchmark', 1)[0] for node in obligations
                       if re.fullmatch(r'[\w./-]+/Benchmark\w+(?:/[^\s]+)*', node)})
    if not packages:
        return None
    import shlex
    return {'name': 'original-required-benchmark-recovery', 'framework': 'go_test',
            'description': 'Additional real benchmark invocation; original test commands and all test obligations retained.',
            'test_cmd': 'go test -json -timeout {timeout}s -parallel {workers} -run "^$" '
                        '-bench=. -benchtime=1x ' + shlex.join(packages) +
                        ' 2>&1 | tee /output/{output_file}',
            'required_original_benchmark_ids': [node for node in obligations
                                               if '/Benchmark' in node]}


def official_filter_entries(row, name, groups, configs):
    """Read pinned upstream waivers; never create an exclusion from run failures."""
    path = SNAPSHOT / row['workspace'] / 'test_results' / name / (name + '_filter_list.json')
    if not path.exists():
        return []
    document = json.loads(path.read_text(encoding='utf-8'))
    if document.get('version', 1) != 1:
        raise ValueError('Unsupported official filter schema: ' + str(path))
    canonical = canonicalizer(ROOT / 'benchmarks/swe-milestone/harness')
    records, seen = [], set()
    known = set(n for nodes in groups.values() for n in nodes)
    for key in ['invalid_fail_to_pass', 'invalid_none_to_pass', 'invalid_pass_to_pass']:
        for entry in document.get(key, []):
            record = {'test_id': entry} if isinstance(entry, str) else dict(entry)
            if record.get('condition') is not None or not record.get('test_id'):
                raise ValueError('Invalid/conditional official filter entry: ' + str(path))
            raw_id = record['test_id']
            # Mixed Ginkgo/frontend classifications retain JS file IDs.
            js = Path(raw_id.split('::', 1)[0]).suffix in {'.js', '.jsx', '.ts', '.tsx'}
            frameworks = [c['framework'] for c in configs if not js or c['framework'] in {'jest', 'vitest', 'playwright'}]
            possibilities = {canonical(raw_id, f) for f in frameworks}
            matched = possibilities & known
            if len(matched) != 1:
                raise ValueError('Official filter ID does not identify exactly one obligation: ' + str(path) + ': ' + raw_id)
            node = matched.pop()
            if raw_id in seen:
                raise ValueError('Duplicate official filter ID: ' + raw_id)
            seen.add(raw_id)
            records.append({**record, 'canonical_test_id': node, 'stage': name, 'bucket': key,
                            'source_path': path.relative_to(ROOT).as_posix(),
                            'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    return records


def full_inventory():
    originals = inventory()
    rows = []
    for path in sorted(SNAPSHOT.glob('*/metadata.json')):
        metadata = json.loads(path.read_text(encoding='utf-8'))
        workspace = path.parent.name
        stages = {s['id']: s for s in metadata['milestones']}
        order = metadata['topological_order']['full_order']
        if len(order) != len(set(order)) or set(order) != set(stages):
            raise ValueError('Incomplete topological order: ' + workspace)
        seen, parents = set(), set()
        for name in order:
            required = set(stages[name].get('parent_milestones', []))
            if not required <= seen:
                raise ValueError('Invalid original DAG: ' + workspace + '/' + name)
            parents.update(required)
            seen.add(name)
        candidates = {r['stage']: r for r in originals if r['workspace'] == workspace}
        # This chooses a dependency/runtime image, NOT the completed source state.
        carrier = next(candidates[name] for name in reversed(order) if name in candidates)
        chain = [{'id': name, 'start_ref': stages[name]['tag_name_start'],
                  'end_ref': stages[name]['tag_name_end'],
                  'parents': stages[name].get('parent_milestones', [])} for name in order]
        # The official harness executes its selected set (including a few
        # explicitly non-graded nodes); unused metadata nodes are not new tasks.
        active = set(candidates)
        active_edges = set()
        for filename in ['dependencies.csv', 'additional_dependencies.csv']:
            edge_file = path.parent / filename
            if edge_file.exists():
                with edge_file.open(encoding='utf-8', newline='') as stream:
                    for edge in csv.DictReader(stream):
                        a, b = edge['source_id'], edge['target_id']
                        if a in active and b in active:
                            active_edges.add((a, b))
        active_order, remaining = [], set(active)
        while remaining:
            ready = [name for name in order if name in remaining and
                     not any(b == name and a in remaining for a, b in active_edges)]
            if not ready:
                raise ValueError('Cycle in official selected DAG: ' + workspace)
            # Stable topological ordering: do not advance every independent
            # root ahead of the benchmark's later API evolutions.
            active_order.append(ready[0])
            remaining.remove(ready[0])
        dockerfile = (path.parent / 'dockerfiles/base/Dockerfile').read_text(encoding='utf-8')
        checkout = re.search(r'\bgit checkout\s+([0-9a-f]{7,40})\b', dockerfile)
        fallback = re.search(r'target commit\s+([0-9a-f]{7,40})\b', dockerfile)
        if not checkout and not fallback:
            raise ValueError('Cannot identify official initial source: ' + workspace)
        reference_base = (checkout or fallback).group(1)
        ungraded_file = path.parent / 'non-graded_milestone_ids.txt'
        ungraded = ungraded_file.read_text().split() if ungraded_file.exists() else []
        rows.append({**carrier,
            'id': 'milestone-full-' + workspace.split('_')[1].lower() + '-' + hashlib.sha256(workspace.encode()).hexdigest()[:8],
            'instance_id': workspace + '/complete-dag', 'stage_chain': chain,
            'construction_scope': 'complete_workspace',
            'final_parents': [name for name in active_order if not any(a == name for a, b in active_edges)],
            'metadata_sinks': [name for name in order if name not in parents],
            'selected_original_stages': active_order, 'non_graded_original_stages': ungraded,
            'reference_stage_chain': [next(s for s in chain if s['id'] == name) for name in active_order],
            'original_base_tag': metadata['base_tag'], 'original_base_ref': reference_base,
            'runtime_stage': carrier['stage']})
    return rows


def mandatory_preservation_obligations(upstream, obligations):
    preservation = upstream / 'original-preservation-audits.json'
    if not preservation.exists():
        return list(obligations)
    audits = json.loads(preservation.read_text(encoding='utf-8'))
    if audits.get('protocol') != 'original-preservation-audit-v1':
        raise ValueError('Unsupported original preservation audit protocol')
    extra_ids = [node for entry in audits['files'] for node in entry.get('test_ids', [])]
    if any(not isinstance(node, str) or not node for node in extra_ids):
        raise ValueError('Invalid mandatory preservation test identity')
    # Assertions are verified against original blobs inside the isolated runner.
    return sorted(set(obligations) | set(extra_ids))


def original_contract_supersessions(row, upstream, obligations):
    """Audit explicit original API removals separately from benchmark waivers."""
    path = upstream / 'original-contract-supersessions.json'
    if not path.exists():
        return [], list(obligations)
    document = json.loads(path.read_text(encoding='utf-8'))
    if document.get('protocol') != 'original-api-removal-v1':
        raise ValueError('Unsupported original contract supersession protocol')
    stages = {s['id']: s for s in row['reference_stage_chain']}
    known, retired = set(obligations), set()
    for entry in document['entries']:
        stage = stages.get(entry.get('superseded_by_stage'))
        quote = entry.get('requirement_quote', '')
        srs = upstream / ('SRS-' + entry.get('superseded_by_stage', '') + '.md')
        old, replacements = set(entry.get('original_ids', [])), set(entry.get('replacement_ids', []))
        test_file = entry.get('original_test_file', '')
        same_file = {n for n in known if n.startswith(test_file + '::')}
        snapshot = entry.get('original_snapshot', {})
        if (not stage or not quote or not srs.exists() or quote not in srs.read_text(encoding='utf-8')
                or not old or not old <= known or old & retired or not replacements
                or not replacements <= known or replacements & old or same_file != old
                or not entry.get('source_removal_path') or not entry.get('reason')
                or snapshot.get('ref') not in {row['original_base_ref'], *(s['end_ref'] for s in stages.values())}
                or not re.fullmatch(r'[0-9a-f]{64}', snapshot.get('sha256', ''))):
            raise ValueError('Unbound original API removal evidence: ' + str(test_file))
        entry['removal_start_ref'] = stage['start_ref']
        entry['removal_end_ref'] = stage['end_ref']
        entry['srs_sha256'] = hashlib.sha256(srs.read_bytes()).hexdigest()
        entry['historical_outcome'] = 'SUPERSEDED_BY_ORIGINAL_STAGE; not PASSED and not a new Flip P2F'
        retired.update(old)
    if any(set(e['replacement_ids']) & retired for e in document['entries']):
        raise ValueError('Original API removal replacement is itself retired')
    return document['entries'], sorted(known - retired)


def original_contract_evolutions(row, upstream, obligations):
    """Bind an explicitly replaced original contract to its versioned evidence.

    Historical scores and frozen tests remain unchanged. Only the final-state
    obligation set evolves, and replacement tests remain mandatory.
    """
    path = upstream / 'original-contract-evolutions.json'
    if not path.exists():
        return [], list(obligations)
    document = json.loads(path.read_text(encoding='utf-8'))
    if document.get('protocol') != 'original-contract-evolution-v1':
        raise ValueError('Unsupported original contract evolution protocol')
    stages = {s['id']: s for s in row['reference_stage_chain']}
    refs = {row['original_base_ref'], *(s['end_ref'] for s in stages.values())}
    audit_path = upstream / 'original-preservation-audits.json'
    audits = json.loads(audit_path.read_text(encoding='utf-8')) if audit_path.exists() else {}
    audit_files = {f['path']: f for f in audits.get('files', [])}
    repair_path = upstream / 'original-completion-repairs.json'
    repairs = json.loads(repair_path.read_text(encoding='utf-8')) if repair_path.exists() else []
    known, retired, replacement_obligations = set(obligations), set(), set()
    for entry in document['entries']:
        stage = stages.get(entry.get('superseded_by_stage'))
        quote = entry.get('requirement_quote', '')
        srs = upstream / ('SRS-' + entry.get('superseded_by_stage', '') + '.md')
        old, replacements = set(entry.get('original_ids', [])), set(entry.get('replacement_ids', []))
        histories, successors = entry.get('historical_tests', []), entry.get('replacement_tests', [])
        unscored = entry.get('unscored_snapshot_reconciliations', [])
        variants = entry.get('historical_assertion_variants', [])
        sources = entry.get('source_evolutions', [])
        if (not stage or not quote or not srs.exists() or quote not in srs.read_text(encoding='utf-8')
                or not entry.get('reason') or not sources or not old or not old <= known
                or old & retired or not replacements or old & replacements
                or {r.get('id') for r in histories} != old
                or {r.get('id') for r in successors} != replacements):
            raise ValueError('Unbound original contract evolution evidence')
        for reconciliation in unscored:
            record = reconciliation.get('historical_test', {})
            if (record.get('id') in known or not record.get('id')
                    or reconciliation.get('historical_outcome') != 'SUPERSEDED_UNSCORED_ORIGINAL_ASSERTION; not PASSED and not Flip P2F'
                    or not reconciliation.get('assertion_partition')
                    or not reconciliation.get('replacement_ids')
                    or not set(reconciliation['replacement_ids']) <= replacements):
                raise ValueError('Unbound unscored original snapshot reconciliation')
        for variant in variants:
            if (variant.get('historical_test', {}).get('id') not in old | replacements
                    or variant.get('historical_outcome') != 'SUPERSEDED_ORIGINAL_SNAPSHOT_VARIANT; not PASSED and not Flip P2F'
                    or not variant.get('assertion_partition')
                    or not variant.get('replacement_ids')
                    or not set(variant['replacement_ids']) <= replacements):
                raise ValueError('Unbound original assertion variant')
        for record in histories + successors + [r['historical_test'] for r in unscored + variants]:
            target = Path(record.get('path', ''))
            audit = audit_files.get(record.get('path')) if record.get('kind') == 'preservation_audit' else None
            bound_audit = (record in successors and audits.get('protocol') == 'original-preservation-audit-v1'
                           and audit and record.get('id') in audit.get('test_ids', [])
                           and record.get('sha256') == audit.get('content_sha256'))
            if (not record.get('path') or target.is_absolute() or '..' in target.parts
                    or (record.get('kind') == 'preservation_audit' and not bound_audit)
                    or (not bound_audit and record.get('ref') not in refs)
                    or not re.fullmatch(r'[0-9a-f]{64}', record.get('sha256', ''))
                    or len(record.get('assertion_excerpt', '')) < 20):
                raise ValueError('Unbound original evolution test evidence')
        for source in sources:
            target = Path(source.get('path', ''))
            completion = source.get('completion_repair')
            if completion:
                matches = [r for r in repairs if hashlib.sha256(json.dumps(
                    r, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest() == completion.get('sha256')]
                if (len(matches) != 1 or source.get('after_ref') or source.get('after_sha256')
                        or matches[0].get('recipe_version') != 'source-and-versioned-tests-v2'
                        or not completion.get('requirement_id', '').startswith(stage['id'] + '.FR')
                        or completion['requirement_id'] not in matches[0].get('original_requirement_ids', [])
                        or not any(e.get('path') == source.get('path')
                                   and e.get('old') == source.get('removed_text')
                                   and e.get('new') == source.get('added_text')
                                   for e in matches[0].get('reference_edits', []))):
                    raise ValueError('Unbound original completion evolution repair')
            if (not source.get('path') or target.is_absolute() or '..' in target.parts
                    or source.get('before_ref') not in refs | {stage['start_ref']}
                    or (not completion and source.get('after_ref') != stage['end_ref'])
                    or not all(re.fullmatch(r'[0-9a-f]{64}', source.get(k, ''))
                               for k in (['before_sha256'] if completion else ['before_sha256', 'after_sha256']))
                    or not source.get('removed_text') or not source.get('added_text')
                    or source['removed_text'] == source['added_text']):
                raise ValueError('Unbound original evolution source evidence')
        entry.update(kind='contract_evolution', srs_sha256=hashlib.sha256(srs.read_bytes()).hexdigest(),
                     historical_outcome='SUPERSEDED_BY_ORIGINAL_STAGE; not PASSED and not a new Flip P2F')
        retired.update(old)
        replacement_obligations.update(replacements)
    if any(set(e['replacement_ids']) & retired for e in document['entries']):
        raise ValueError('Original contract evolution replacement is itself retired')
    return document['entries'], sorted((known - retired) | replacement_obligations)


def prepare_full(row, job):
    """Retain all stages; collect the complete original scoring obligations."""
    job = Path(job)
    request, upstream, extras = prepare(row, job)
    vendor = ROOT / 'work/full-milestone-vendor/pathspec-0.12.1-py3-none-any.whl'
    if not vendor.exists():
        raise ValueError('Missing pinned pathspec wheel for the official source filter: ' + str(vendor))
    with zipfile.ZipFile(vendor) as wheel:
        for name in wheel.namelist():
            if name.startswith('pathspec/') and not name.endswith('/'):
                destination = upstream / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(wheel.read(name))
    for name in ['src_filter.py', 'rust_test_filter.py']:
        shutil.copyfile(ROOT / 'benchmarks/swe-milestone/harness/utils' / name,
                        upstream / 'harness/utils' / name)
    detector = upstream / 'harness/prepare_repo/split_test_patches/test_detector.py'
    detector.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / 'benchmarks/swe-milestone/harness/prepare_repo/split_test_patches/test_detector.py', detector)
    if row.get('construction_unit') == 'endpoint_ancestor_closure':
        # Large Nushell modules can exceed the original 10-second AST scan
        # budget under native validation load. Keep strict failure semantics,
        # parser rules and assertions intact; extend only the subprocess bound.
        detector_text = detector.read_text(encoding='utf-8')
        if detector_text.count('timeout=10,') + detector_text.count('timeout=60,') != 1:
            raise ValueError('Original AST detector timeout anchor changed')
        detector.write_text(detector_text.replace('timeout=10,', 'timeout=60,', 1), encoding='utf-8')
    for directory in [detector.parent, detector.parent.parent]:
        (directory / '__init__.py').write_text('', encoding='utf-8')
    ast_wheel = next((ROOT / 'work/full-milestone-vendor').glob('ast_grep_cli-0.36.3-*manylinux*.whl'))
    with zipfile.ZipFile(ast_wheel) as wheel:
        binary = next(n for n in wheel.namelist() if n.endswith('/ast-grep'))
        (upstream / 'ast-grep-linux').write_bytes(wheel.read(binary))
    all_tests = {'f2p': [], 'p2p': [], 'completed_only': []}
    stage_tests, configurations, stage_configurations, official_filters = {}, [], {}, []
    # Reuse the exact official identity/configuration logic, without mutating
    # the historical 101-stage campaign or copying its rejection decisions.
    available = {r['stage']: r for r in inventory() if r['workspace'] == row['workspace']}
    for name in row['selected_original_stages']:
        original = available[name]
        stage_job = job / 'original-obligations' / name
        stage_job.mkdir(parents=True, exist_ok=True)
        stage_request, _, stage_extras = prepare(original, stage_job)
        stage_tests[name] = stage_extras['original_tests']
        stage_configurations[name] = stage_request['native_configs']
        official_filters.extend(official_filter_entries(row, name, stage_extras['original_tests'], stage_request['native_configs']))
        for key, values in stage_extras['original_tests'].items():
            all_tests[key].extend(values)
        for cfg in stage_request['native_configs']:
            equivalent = next((c for c in configurations if all(c.get(k) == cfg.get(k)
                for k in ['test_cmd', 'framework', 'requires_docker_socket'])), None)
            if equivalent is None:
                configurations.append(cfg)
            elif cfg.get('run_timeout_seconds', 0) > equivalent.get('run_timeout_seconds', 0):
                equivalent['run_timeout_seconds'] = cfg['run_timeout_seconds']
    obligations = sorted(set(n for nodes in all_tests.values() for n in nodes))
    excluded = {record['canonical_test_id'] for record in official_filters}
    original_unfiltered = list(obligations)
    obligations = sorted(set(obligations) - excluded)
    (upstream / 'original-official-filter-provenance.json').write_text(json.dumps({
        'policy': 'Append stage inherits pinned official unconditional invalid-obligation waivers across its complete original DAG. Tests remain intact and execute; build/collection errors remain fatal.',
        'unfiltered_count': len(original_unfiltered), 'active_count': len(obligations),
        'excluded_ids': sorted(excluded), 'entries': official_filters}, indent=2), encoding='utf-8')
    supersessions, obligations = original_contract_supersessions(row, upstream, obligations)
    evolutions, obligations = original_contract_evolutions(row, upstream, obligations)
    supersessions += evolutions
    obligations = mandatory_preservation_obligations(upstream, obligations)
    if any(c['framework'] == 'go_test' for c in configurations):
        recovery = benchmark_recovery_configuration(obligations)
        if recovery:
            configurations.append(recovery)
    if supersessions:
        (upstream / 'original-contract-lifecycle-provenance.json').write_text(json.dumps({
            'policy': 'Original stage scoring is unchanged. Explicit original API removals replace historical final-state obligations; every replacement remains a required real test.',
            'entries': supersessions, 'active_final_count': len(obligations)}, indent=2), encoding='utf-8')
    # At the complete OLD-contract state, every original positive obligation
    # must already pass. Original per-stage F2P are not final-stage additions.
    extras['original_tests'] = {'f2p': [], 'p2p': obligations, 'completed_only': []}
    extras['original_stage_tests'] = stage_tests
    extras['original_official_filters'] = official_filters
    extras['original_contract_supersessions'] = supersessions
    extras['original_task'] = '\n\n'.join(
        'ORIGINAL STAGE ' + s['id'] + '\n' +
        (upstream / ('SRS-' + s['id'] + '.md')).read_text(encoding='utf-8')
        for s in row['reference_stage_chain'] if (upstream / ('SRS-' + s['id'] + '.md')).exists())
    extras['construction_scope'] = 'complete_workspace'
    extras['final_parents'] = row['final_parents']
    extras['construction_protocol'] = (
        'Preserve the ENTIRE original DAG, including all independent branches. '
        'Append exactly one addition-and-retirement stage AFTER ALL original sinks. '
        'The frozen completed baseline is assembled from ALL original stage deltas; '
        'the runtime carrier stage is not the final source state. '
        'Ground changed capabilities in original SRS or pre-existing repository behavior, '
        'not accidental extras in a gold patch. Genuine additions must go beyond rejection.')
    request.update(construction_scope='complete_workspace',
        reference_recipe_version='source-and-versioned-tests-v2',
        original_base_tag=row['original_base_tag'], final_parents=row['final_parents'],
        original_base_ref=row['original_base_ref'], reference_stage_chain=row['reference_stage_chain'],
        non_graded_original_stages=row['non_graded_original_stages'],
        selected_original_stages=row['selected_original_stages'],
        original_contract_supersessions=supersessions,
        native_configs=configurations, start_ref='sweflip-full-original-base',
        end_ref='sweflip-full-original-complete')
    aliases = upstream / 'original-test-identity-aliases.json'
    if aliases.exists():
        records = json.loads(aliases.read_text(encoding='utf-8'))
        if any(r.get('original_id') not in obligations or not r.get('current_id')
               or r['original_id'] == r['current_id'] or not r.get('migration_evidence') for r in records):
            raise ValueError('Invalid original test migration identity evidence')
        request['original_test_identity_aliases'] = records
    if row['repo'] == 'element-hq/element-web':
        request['rebuild_argv'] = ['yarn', 'install', '--frozen-lockfile', '--network-timeout', '300000']
        request['runtime_compatibility'] = 'element-playwright-1.51.1'
        integration = upstream / 'original-runtime-expect-integration.json'
        if integration.exists():
            from .runtime_compat import validate_element_expect_descriptor
            descriptor = json.loads(integration.read_text(encoding='utf-8'))
            validate_element_expect_descriptor(descriptor)
            request['original_runtime_expect_integration'] = descriptor
    if row['repo'] == 'apache/dubbo':
        request['original_java_formatting'] = 'dubbo-spotless-v1'
    if row['repo'] == 'nushell/nushell':
        request['runtime_compatibility'] = 'nushell-rust-1.88'
        if (upstream / 'full-reference-completed-cargo-lock.json').exists():
            if '--locked' not in request.get('rebuild_argv', []):
                request['rebuild_argv'] = [*request['rebuild_argv'], '--locked']
    if request.get('native_jest_required_files') is not None:
        request['native_jest_required_files'] = sorted({n.split('::')[0] for n in obligations
                                                       if n.startswith('test/')})
        request['native_selection_provenance']['policy'] = 'Union of all frozen original scoring obligation files across the complete DAG'
    (upstream / 'full-workspace.json').write_text(json.dumps({
        'workspace': row['workspace'], 'metadata': json.loads((upstream / 'metadata.json').read_text(encoding='utf-8')),
        'stage_chain': row['stage_chain'], 'final_parents': row['final_parents'],
        'selected_original_stages': row['selected_original_stages'],
        'original_contract_supersessions': supersessions,
        'original_stage_tests': stage_tests, 'original_stage_native_configs': stage_configurations,
        'final_native_config_policy': 'Deduplicate identical commands/frameworks/socket contracts; retain all distinct execution configurations. Jest files follow its test/ root; Playwright obligations retain their original runners.'}, indent=2), encoding='utf-8')
    return request, upstream, extras
