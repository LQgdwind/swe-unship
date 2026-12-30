"""Endpoint-specific, dependency-closed SWE-Milestone construction units."""
import csv
import hashlib
import json
from pathlib import Path

from .milestone_sources import SNAPSHOT, inventory
from .full_milestone import full_inventory, prepare_full


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ancestor_closure(target, nodes, edges):
    if target not in nodes:
        raise ValueError('Unknown endpoint: ' + target)
    closure = {target}
    while True:
        expanded = closure | {a for a, b in edges if b in closure}
        if not expanded <= nodes:
            raise ValueError('Dependency references unknown nodes: ' + str(expanded - nodes))
        if expanded == closure:
            return closure
        closure = expanded


def topological_subset(order, selected, edges):
    remaining = set(selected)
    result = []
    if not remaining <= set(order):
        raise ValueError('Topological order does not cover dependency closure')
    while remaining:
        ready = [n for n in order if n in remaining and
                 not any(b == n and a in remaining for a, b in edges)]
        if not ready:
            raise ValueError('Cycle in dependency closure')
        result.append(ready[0])
        remaining.remove(ready[0])
    return result


def subdag_inventory(min_stages=5):
    if min_stages < 2:
        raise ValueError('Need original stage and Flip stage')
    complete = {r['workspace']: r for r in full_inventory()}
    originals = inventory()
    result = []
    for original in originals:
        full = complete[original['workspace']]
        workspace = SNAPSHOT / original['workspace']
        metadata_file = workspace / 'metadata.json'
        metadata = json.loads(metadata_file.read_text(encoding='utf-8'))
        nodes = {s['id']: s for s in metadata['milestones']}
        edges = {(p, s['id']) for s in nodes.values() for p in s.get('parent_milestones', [])}
        sources = {'metadata.json': sha(metadata_file)}
        ignored = []
        for name in ['dependencies.csv', 'additional_dependencies.csv']:
            path = workspace / name
            if not path.exists():
                continue
            sources[name] = sha(path)
            with path.open(encoding='utf-8', newline='') as stream:
                for edge in csv.DictReader(stream):
                    pair = (edge['source_id'], edge['target_id'])
                    if set(pair) <= set(nodes):
                        edges.add(pair)
                    else:
                        ignored.append({'file': name, 'edge': list(pair)})
        selection_file = workspace / 'selected_milestone_ids.txt'
        if selection_file.exists():
            sources[selection_file.name] = sha(selection_file)
        closure = ancestor_closure(original['stage'], set(nodes), edges)
        selected = set(full['selected_original_stages'])
        if not closure <= selected:
            # Do not silently drop an ancestor, or introduce an unconfigured
            # stage into a sequence. Keep the endpoint inventoried and blocked.
            missing = sorted(closure - selected)
        else:
            missing = []
        scoped_edges = {(a, b) for a, b in edges if a in closure and b in closure}
        order = topological_subset(metadata['topological_order']['full_order'], closure, scoped_edges)
        chain = [{'id': name, 'start_ref': nodes[name]['tag_name_start'],
                  'end_ref': nodes[name]['tag_name_end'],
                  'parents': sorted(a for a, b in scoped_edges if b == name)} for name in order]
        eligible = len(order) + 1 >= min_stages and not missing
        record = {**full, **original,
            'id': 'milestone-subdag-' + original['repo'].rsplit('/', 1)[-1].lower() + '-' +
                  hashlib.sha256(original['instance_id'].encode()).hexdigest()[:12],
            'construction_scope': 'complete_workspace',
            'construction_unit': 'endpoint_ancestor_closure',
            'target_stage': original['stage'], 'stage_chain': chain,
            'reference_stage_chain': chain, 'selected_original_stages': order,
            'non_graded_original_stages': [n for n in full['non_graded_original_stages'] if n in closure],
            'final_parents': [original['stage']], 'metadata_sinks': [original['stage']],
            'original_stage_count': len(order), 'total_stage_count': len(order) + 1,
            'minimum_total_stages': min_stages, 'eligible': eligible,
            'ineligibility_reason': ('unconfigured_dependency' if missing else
                'below_minimum_stage_count' if not eligible else None),
            'unconfigured_dependencies': missing,
            'dependency_edges': [list(e) for e in sorted(scoped_edges)],
            'dependency_source_sha256': sources, 'out_of_metadata_edges': ignored}
        result.append(record)
    return result


def assert_scope(row):
    selected = set(row['selected_original_stages'])
    target = row['target_stage']
    edges = {tuple(e) for e in row['dependency_edges']}
    if not row['eligible'] or len(selected) + 1 < row['minimum_total_stages']:
        raise ValueError('Endpoint does not satisfy minimum sequence length')
    if ancestor_closure(target, selected, edges) != selected:
        raise ValueError('Sequence includes an unrelated branch')
    if row['final_parents'] != [target]:
        raise ValueError('Flip must follow the selected endpoint')
    if row['reference_stage_chain'] != row['stage_chain']:
        raise ValueError('Reference deltas differ from public original stages')
    if [s['id'] for s in row['stage_chain']] != row['selected_original_stages']:
        raise ValueError('Reference order differs from public sequence')
    expected = topological_subset(row['selected_original_stages'], selected, edges)
    if expected != row['selected_original_stages']:
        raise ValueError('Sequence violates a dependency')
    workspace = SNAPSHOT / row['workspace']
    for name, expected_hash in row['dependency_source_sha256'].items():
        if sha(workspace / name) != expected_hash:
            raise ValueError('Frozen dependency input changed: ' + name)
    authority = next((r for r in subdag_inventory(row['minimum_total_stages'])
                      if r['instance_id'] == row['instance_id']), None)
    bound_keys = ['id', 'workspace', 'repo', 'target_stage', 'selected_original_stages', 'dependency_edges',
                  'dependency_source_sha256', 'stage_chain', 'reference_stage_chain', 'final_parents',
                  'non_graded_original_stages', 'original_stage_count', 'total_stage_count']
    if authority is None or any(row[k] != authority[k] for k in bound_keys):
        raise ValueError('Scoped sequence differs from authoritative dependency closure')


def prepare_subdag(row, job):
    assert_scope(row)
    request, upstream, extras = prepare_full(row, job)
    scope = {key: row[key] for key in [
        'construction_unit', 'target_stage', 'selected_original_stages', 'dependency_edges',
        'dependency_source_sha256', 'original_stage_count', 'total_stage_count',
        'minimum_total_stages', 'non_graded_original_stages']}
    protocol = (
        'This unit is ONLY the endpoint and its transitive ancestor closure, not the entire repository DAG. '
        'Run every scoped original stage in dependency order, then append ONE addition-and-retirement Flip stage. '
        'The minimum total is five stages INCLUDING the Flip. Do not add unrelated branches or duplicate stages. '
        'Metadata and additional CSV dependency edges are authoritative and bound by hashes. '
        'Use ONLY these original stage deltas and SRS for the immutable completed baseline. '
        'Unselected future stage implementations, SRS, repairs and Flip designs from old tasks are not inputs. '
        'Ground the retirement in a public requirement introduced or evolved in this scoped sequence; '
        'prefer the endpoint change or its retained dependency interactions, not a generic unrelated library feature. '
        'The useful added capability must coexist with preserved behavior. The original baseline must pass '
        'all effective scoped obligations before authoring the Flip. Preserve every unrelated original assertion. '
        'P2F requires the SAME historical assertion to PASS before and behaviorally FAIL after; build, import, '
        'collection, missing-test and infrastructure failures never count. Require F2P and P2P native evidence. '
        'Repair promising candidates or generate another design after failure; never use old source rejections '
        'as fresh terminal decisions. No solver or end-to-end difficulty claims follow from construction acceptance.')
    extras.update(subdag_scope=scope, construction_protocol=protocol,
                  final_stage='append-addition-and-retirement-after-' + row['target_stage'])
    request.update(subdag_scope=scope)
    migration = 'milestone_seed_119407d_1_sub-02'
    if row['repo'] == 'BurntSushi/ripgrep' and migration in row['selected_original_stages']:
        integration = upstream / 'original-test-integration.json'
        if not integration.exists():
            integration.write_text(json.dumps({'protocol': 'named-rust-test-union-v1',
                'paths': ['tests/regression.rs', 'tests/binary.rs', 'tests/json.rs',
                          'crates/printer/src/standard.rs', 'crates/printer/src/hyperlink/mod.rs',
                          'crates/searcher/src/searcher/glue.rs'],
                'supporting_files': ['tests/tests.rs'],
                'selection_evidence': {'reason': 'Union exact named original assertions only from scoped end refs; retain independent original stages and explicit evolved tests rather than base-only snapshots.'}},
                indent=2) + '\n', encoding='utf-8')
        maintenance = 'maintenance_fixes_1_sub-02'
        if maintenance in row['selected_original_stages']:
            selection = upstream / 'original-test-snapshot-selection.json'
            document = json.loads(selection.read_text(encoding='utf-8')) if selection.exists() else {
                'protocol': 'original-frozen-file-selection-v1', 'files': []}
            if document.get('protocol') != 'original-frozen-file-selection-v1':
                raise ValueError('Unsupported scoped test snapshot selection')
            existing = {entry['path'] for entry in document['files']}
            for name, digest, reason in [
                ('tests/util.rs', '895e672f2d4de0bbc8c42f4f80392ee71771bebf2db77a8b364544fb4102edf4',
                 'Scoped maintenance helper resolves test working directories under the test fixture root. Independent later snapshots carry the stale helper; do not select by chronological position.'),
                ('crates/ignore/tests/gitignore_skip_bom.rs', '93b70f641a87f2c1efb78f93f50b81d69a1c50bdc1b302e8c502f8071a12cb93',
                 'Restore the exact original standalone BOM assertion required by the scoped official obligation lists.'),
                ('crates/ignore/tests/gitignore_skip_bom.gitignore', 'efe6f6479615a9f83b6c080e3fe9c55e4702e9d3c9ad2c49354c4b78fa79e64b',
                 'Restore the byte-identical original BOM fixture paired with the standalone assertion.')]:
                if name not in existing:
                    document['files'].append({'path': name, 'authority_ref': 'milestone-' + maintenance + '-end',
                        'content_sha256': digest, 'selection_evidence': {'reason': reason,
                            'inspection': 'original-snapshot-inspection-1795357798.json'}})
            selection.write_text(json.dumps(document, indent=2) + '\n', encoding='utf-8')
        srs = (upstream / ('SRS-' + migration + '.md')).read_text(encoding='utf-8')
        quote = 'Ensure alias data remains sorted lexicographically by name for binary search lookup'
        if quote not in srs:
            raise ValueError('Original hyperlink migration authority changed')
        aliases = []
        for before, after in [('is_sorted', 'aliases_are_sorted'),
                              ('alias_names_are_reasonable', 'alias_names_are_reasonable'),
                              ('aliases_are_valid_formats', 'aliases_are_valid_formats')]:
            original_id = 'hyperlink_aliases::tests::' + before
            if original_id in extras['original_tests']['p2p']:
                aliases.append({'original_id': original_id, 'current_id': 'hyperlink::tests::' + after,
                    'migration_evidence': {'stage': migration, 'requirement_quote': quote,
                        'original_ref': row['original_base_ref'],
                        'original_path': 'crates/printer/src/hyperlink_aliases.rs',
                        'original_sha256': '493ef1c9b7ec904a61396d9ed0c06af14258984cd22e4319debf68aa01f9831b',
                        'current_ref': 'milestone-' + migration + '-end',
                        'current_path': 'crates/printer/src/hyperlink/mod.rs',
                        'current_sha256': 'a8930c1e9c4c606e341594bf85d512ee2cb00ab9022bf7585e34d6ee68a60a64',
                        'inspection': 'runs/milestone-subdag-min5-20261122/milestone-subdag-ripgrep-f4d5fb19bc9a/original-snapshot-inspection-1795356592.json',
                        'reason': 'Same original sorting, alias-character and format-validity invariants moved to the required new module. Alias follows the actually observed current test outcome; absence never becomes a pass.'}})
        request['original_test_identity_aliases'] = aliases
        (upstream / 'original-test-identity-aliases.json').write_text(json.dumps(aliases, indent=2) + '\n', encoding='utf-8')
    if row['repo'] == 'zeromicro/go-zero' and 'M017' in row['selected_original_stages']:
        carrier = next(r for r in inventory() if r['workspace'] == row['workspace'] and r['stage'] == 'M017')
        request['image'] = carrier['image']
        request['runtime_compatibility'] = 'subdag-go-1.21.13'
        request['original_toolchain_authority'] = {
            'stage': 'M017', 'version': '1.21.13',
            'carrier_image': carrier['image'],
            'source_sha256': sha(SNAPSHOT / row['workspace'] / 'dockerfiles/M017/Dockerfile'),
            'reason': 'Use the pinned scoped prerequisite runtime carrier to preserve its Go upgrade; source is still rebuilt exclusively from the scoped delta chain.'}
    (upstream / 'subdag-scope.json').write_text(json.dumps(scope, indent=2) + '\n', encoding='utf-8')
    return request, upstream, extras
