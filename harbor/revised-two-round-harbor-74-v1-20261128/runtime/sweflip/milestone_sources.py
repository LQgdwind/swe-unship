"""Frozen SWE-Milestone DAG and native execution metadata."""
import ast
import hashlib
import json
from pathlib import Path
import shutil
from .milestone_identity import canonicalizer, source as identity_source

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / 'benchmarks/swe-milestone-data-snapshot'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def inventory():
    pins = dict(line.split('\t', 1) for line in (ROOT / 'benchmarks/swe-milestone/manifests/digests-v1.0.2.tsv').read_text().splitlines() if '\t' in line)
    rows = []
    for path in sorted(SNAPSHOT.glob('*/metadata.json')):
        meta = read(path)
        workspace = path.parent
        stages = {s['id']: s for s in meta['milestones']}
        selected_file = workspace / 'selected_milestone_ids.txt'
        selected = set(selected_file.read_text(encoding='utf-8').splitlines()) if selected_file.exists() else set(stages)
        order = meta['topological_order']['full_order']
        for stage in stages.values():
            if stage['id'] not in selected:
                continue
            closure = set()
            def visit(name):
                if name in closure:
                    return
                for parent in stages[name].get('parent_milestones', []):
                    visit(parent)
                closure.add(name)
            visit(stage['id'])
            chain = [{'id': name, 'start_ref': stages[name]['tag_name_start'],
                      'end_ref': stages[name]['tag_name_end'], 'parents': stages[name].get('parent_milestones', [])}
                     for name in order if name in closure]
            source = workspace.name + '/' + stage['id']
            image_key = f'swe-milestone/{workspace.name.lower()}__{stage["id"].lower()}:v1.0.2'
            image = pins.get(image_key)
            rows.append({'id': 'milestone-' + hashlib.sha256(source.encode()).hexdigest()[:16],
                         'kind': 'milestone', 'instance_id': source, 'workspace': workspace.name,
                         'repo': meta['repo_name'] if meta['repo_name'] != 'repo/data' else 'apache/dubbo',
                         'stage': stage['id'], 'stage_chain': chain, 'image': image,
                         'start_ref': stage['tag_name_start'], 'end_ref': stage['tag_name_end']})
    return rows


def prepare(row, job):
    workspace = SNAPSHOT / row['workspace']
    stage = row['stage']
    if not row['image']:
        raise ValueError('No frozen official image digest for ' + row['instance_id'])
    configs = read(workspace / 'dockerfiles' / stage / 'test_config.json')
    for cfg in configs:
        if not cfg.get('framework'):
            cmd = cfg['test_cmd']
            cfg['framework'] = ('pytest' if 'pytest' in cmd else 'cargo' if 'cargo ' in cmd
                                else 'maven' if 'mvn ' in cmd else 'go_test' if 'go test' in cmd
                                else 'jest' if 'jest' in cmd else 'ginkgo' if 'ginkgo' in cmd else None)
        if not cfg['framework']:
            raise ValueError('Unknown official native framework: ' + str(cfg))
    classifications = sorted((workspace / 'test_results' / stage).glob('*classification.json'))
    if not classifications:
        raise ValueError('Frozen test classification missing')
    groups = {'f2p': [], 'p2p': [], 'completed_only': []}
    raw_groups = {'f2p': [], 'p2p': [], 'completed_only': []}
    source_harness = ROOT / 'benchmarks/swe-milestone/harness'
    canonical = canonicalizer(source_harness)
    for file in classifications:
        report = read(file)
        stable = report.get('stable_classification') or report['classification']
        matching = next((c for c in configs if c['name'] != 'default' and c['name'] in file.name), configs[0])
        frontend = next((c for c in configs if c['framework'] in {'vitest', 'jest', 'playwright'}), None)
        def identity(node):
            # Some frozen classifications merge Go and frontend reports into
            # one file. Never apply Ginkgo's prefix removal to a JS test ID.
            js = Path(node.split('::', 1)[0]).suffix in {'.js', '.jsx', '.ts', '.tsx'}
            framework = frontend['framework'] if frontend and js else matching['framework']
            return canonical(node, framework)
        for target, source in [('f2p', 'fail_to_pass'), ('p2p', 'pass_to_pass')]:
            raw_groups[target].extend(stable.get(source, []))
            groups[target].extend(identity(n) for n in stable.get(source, []))
        # Newly added or newly unskipped original tests are also obligations of
        # the completed first-round state, without pretending they were F2P.
        for source in ['none_to_pass', 'skipped_to_pass']:
            raw_groups['completed_only'].extend(stable.get(source, []))
            groups['completed_only'].extend(identity(n) for n in stable.get(source, []))
    groups = {k: sorted(set(v)) for k, v in groups.items()}
    framework = configs[0]['framework']
    generated = 'go_test' if framework == 'ginkgo' else framework
    request = {'kind': 'milestone', 'image': row['image'], 'start_ref': row['start_ref'], 'end_ref': row['end_ref'],
               'test_timeout': 7200, 'selected_test_files': [], 'native_configs': configs,
               'generated_framework': generated, 'stage_chain': row['stage_chain'],
               'cpus': 16, 'memory_gib': 96, 'workers': 16}
    if row['repo'] == 'element-hq/element-web':
        # Use the frozen official harness's IPC-only cycle guard. Serial Jest
        # makes an async error terminate the entire run before its report is
        # written; worker isolation preserves the remaining real outcomes.
        request['native_jest_ipc_guard'] = True
        request['workers'] = 4
        # Images include tests for later split stages, including imports of
        # production modules not yet introduced. Select every file containing
        # a frozen obligation for THIS stage, as Pro does with its selectors.
        # All required IDs remain individually checked by the execution gate.
        request['native_jest_required_files'] = sorted({
            node.split('::', 1)[0] for nodes in groups.values() for node in nodes})
        request['native_selection_provenance'] = {
            'policy': 'All files containing any frozen F2P, P2P, none-to-pass, or skipped-to-pass obligation; no assertion edits',
            'classification_sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in classifications},
            'required_counts': {group: len(nodes) for group, nodes in groups.items()}}
    if row['repo'] == 'scikit-learn/scikit-learn':
        request['runtime_compatibility'] = 'sklearn-2024'
        request['rebuild_argv'] = ['python', '-m', 'pip', 'install', '--no-build-isolation',
                                   '-Ccompile-args=-j4', '--editable', '.']
        # Each HiGHS instance may create a hardware-sized native pool. Keep
        # concurrent processes below the bounded container PID budget.
        request['workers'] = 4
    if row['repo'] == 'nushell/nushell':
        request['rebuild_argv'] = ['cargo', 'build', '--workspace', '--profile', 'ci', '--bins']
        request['test_without_http_proxy'] = True
    if row['repo'] == 'BurntSushi/ripgrep':
        request['cargo_package_features'] = {'ripgrep': 'pcre2', 'grep': 'pcre2'}
    upstream = job / 'upstream'
    upstream.mkdir(exist_ok=True)
    if request.get('native_jest_ipc_guard'):
        shutil.copyfile(source_harness / 'e2e/assets/jest_ipc_guard.js', upstream / 'jest_ipc_guard.js')
    (upstream / 'scoring_identity.py').write_text(identity_source(source_harness), encoding='utf-8')
    shutil.copyfile(source_harness.parent / 'LICENSE', upstream / 'SWE-Milestone-LICENSE')
    # Copy only official parser modules and package markers (all stdlib).
    for directory in ['utils', 'test_runner/core']:
        for path in (source_harness / directory).glob('*.py'):
            destination = upstream / 'harness' / directory / path.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
    for chain_stage in row['stage_chain']:
        srs = workspace / 'srs' / chain_stage['id'] / 'SRS.md'
        if srs.exists():
            shutil.copyfile(srs, upstream / ('SRS-' + chain_stage['id'] + '.md'))
    shutil.copyfile(workspace / 'metadata.json', upstream / 'metadata.json')
    shutil.copyfile(workspace / 'dockerfiles' / stage / 'test_config.json', upstream / 'test_config.json')
    parser_source = (source_harness / 'test_runner/core/report_parser.py').read_text(encoding='utf-8')
    tree = ast.parse(parser_source)
    selected = {'parse_test_report', 'normalize_outcome', 'parse_' + framework + '_report', 'parse_' + generated + '_report'}
    selected.update('parse_' + cfg['framework'] + '_report' for cfg in configs)
    parser_excerpt = '\n\n'.join(ast.get_source_segment(parser_source, node) for node in tree.body
                                    if isinstance(node, ast.FunctionDef) and node.name in selected)
    if generated == 'go_test':
        parser_excerpt += '\n' + (source_harness / 'utils/go_report_utils.py').read_text(encoding='utf-8')[:18000]
    extras = {'original_task': (upstream / ('SRS-' + stage + '.md')).read_text(encoding='utf-8'),
              'native_runner': (ROOT / 'sweflip/milestone_adapter.py').read_text(encoding='utf-8'),
              'native_parser': parser_excerpt, 'original_tests': groups,
              'original_raw_test_ids': raw_groups,
              'stage_chain': row['stage_chain'], 'final_stage': 'append-addition-and-removal',
              'native_framework': generated}
    return request, upstream, extras


def adapt_generated_framework(request, context, extras):
    """Use the native UI framework for stages changing only UI production code."""
    code = [p for p in context.get('source_paths', [])
            if Path(p).suffix in {'.js', '.jsx', '.ts', '.tsx', '.go', '.rs', '.py', '.java'}]
    if (code and all(p.startswith('ui/') for p in code)
            and any(c['framework'] == 'vitest' for c in request.get('native_configs', []))):
        request['generated_framework'] = 'vitest'
        request['generated_workdir'] = 'ui'
        extras['native_framework'] = 'vitest'
        extras['generated_test_workdir'] = 'ui'
