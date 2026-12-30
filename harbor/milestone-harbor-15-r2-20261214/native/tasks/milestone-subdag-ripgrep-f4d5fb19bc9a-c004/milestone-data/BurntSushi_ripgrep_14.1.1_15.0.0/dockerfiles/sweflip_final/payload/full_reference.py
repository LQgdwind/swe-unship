"""Assemble all original milestone deltas inside an isolated evaluator container.

Never used in the solver session: a solver always retains its own working tree.
Each delta has its original start as parent, so cherry-pick performs a genuine
three-way merge instead of replacing earlier independent branches.
"""
import ast
import hashlib
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


_projected_blobs = {}
_rust_test_signatures = {}


def format_original_java(request, partition, results):
    """Run the original Dubbo formatting obligation before freezing completion."""
    if request.get('original_java_formatting') != 'dubbo-spotless-v1':
        return None
    paths = [Path(p) for p in git('ls-files').stdout.splitlines() if p.endswith(('.java', 'pom.xml'))]
    before = {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}
    receipt = {'protocol': 'dubbo-spotless-v1', 'commands': [], 'changed_java': []}
    try:
        from .milestone_adapter import maven_transport_settings
    except ImportError:
        from milestone_adapter import maven_transport_settings
    settings = maven_transport_settings()
    try:
        for goal in ['apply', 'check']:
            # The carrier image need not cache the formatter's own artifacts.
            # Resolve them during apply; the following offline check verifies
            # the same formatter without suppressing the original obligation.
            argv = ['mvn', '-s', str(settings), *([] if goal == 'apply' else ['-o']),
                    'spotless:' + goal, '-Dspotless.check.skip=false']
            for attempt in range(1, 4 if goal == 'apply' else 2):
                log_path = results / ('original-spotless-' + goal + '.log')
                with log_path.open('wb') as output:
                    process = subprocess.run(argv, stdout=output, stderr=subprocess.STDOUT, timeout=1800)
                attempt_path = results / ('original-spotless-' + goal + '-attempt-' + str(attempt) + '.log')
                attempt_path.write_bytes(log_path.read_bytes())
                receipt['commands'].append({'argv': argv, 'returncode': process.returncode,
                                            'attempt': attempt, 'log': attempt_path.name})
                transient = any(marker in log_path.read_text(errors='replace') for marker in [
                    'Premature end of Content-Length delimited message body',
                    'Connection reset', 'Read timed out', '502 Bad Gateway', '503 Service Unavailable'])
                if process.returncode == 0 or not transient:
                    break
            if process.returncode:
                raise ValueError('Original mandatory Spotless ' + goal + ' failed; see original-spotless-' + goal + '.log')
        receipt['changed_java'] = [name for name, digest in before.items()
                                   if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest]
        changed_tests = [name for name in receipt['changed_java']
                         if partition.is_test_file(name) and not partition.is_modifiable_test_file(name)]
        if changed_tests:
            raise ValueError('Original formatting would change frozen test snapshots: ' + ', '.join(changed_tests))
        for name in receipt['changed_java']:
            git('add', '--', name)
        git('commit', '--allow-empty', '-m', 'Apply and verify original mandatory Spotless formatting')
        receipt['passed'] = True
        return receipt
    finally:
        (results / 'original-spotless.json').write_text(json.dumps(receipt, indent=2))


def restore_git_asset(ref, name):
    """Restore blob contents and Git file type, including fixture symlinks."""
    entry = git('ls-tree', ref, '--', name).stdout
    if not entry:
        raise ValueError('Missing original asset: ' + ref + ':' + name)
    mode = entry.split()[0]
    original = subprocess.check_output(['git', 'show', ref + ':' + name])
    target = Path(name)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() or (mode == '120000' and target.is_file()):
        target.unlink()
    if mode == '120000':
        target.symlink_to(os.fsdecode(original))
    else:
        target.write_bytes(original)
        target.chmod(0o755 if mode == '100755' else 0o644)
    return {'content_sha256': hashlib.sha256(original).hexdigest(), 'git_mode': mode}


def install_completed_dependency_lock(inputs_dir, results):
    """Bind the resolved lock to the final repaired manifest before installing."""
    go_receipt = inputs_dir / 'full-reference-completed-go-sum.json'
    if go_receipt.exists():
        receipt = json.loads(go_receipt.read_text())
        resolved = (inputs_dir / 'full-reference-completed-go.sum').read_bytes()
        if (receipt.get('protocol') != 'completed-original-go-sum-v1'
                or receipt.get('returncode') != 0
                or hashlib.sha256(Path('go.mod').read_bytes()).hexdigest() != receipt.get('manifest_sha256')
                or hashlib.sha256(resolved).hexdigest() != receipt.get('sum_sha256')):
            raise ValueError('Completed original Go sums do not match final repaired manifest')
        Path('go.sum').write_bytes(resolved)
        git('add', '--', 'go.sum')
        git('commit', '--allow-empty', '-m', 'Freeze verified checksums for completed original Go manifest')
        (results / 'original-completed-go-sum-authority.json').write_text(json.dumps(receipt, indent=2))
    cargo_receipt = inputs_dir / 'full-reference-completed-cargo-lock.json'
    if cargo_receipt.exists():
        receipt = json.loads(cargo_receipt.read_text())
        resolved = (inputs_dir / 'full-reference-completed-Cargo.lock').read_bytes()
        manifest_names = {name for name in git('ls-files').stdout.splitlines()
                          if Path(name).name == 'Cargo.toml'}
        if (manifest_names != set(receipt.get('manifest_sha256', {}))
                or any(not Path(name).is_file() or Path(name).is_symlink() for name in manifest_names)):
            raise ValueError('Completed original Cargo manifest paths differ or are missing')
        manifests = {name: hashlib.sha256(Path(name).read_bytes()).hexdigest() for name in manifest_names}
        if (receipt.get('protocol') != 'completed-original-cargo-lock-v1'
                or receipt.get('returncode') != 0
                or manifests != receipt.get('manifest_sha256')
                or hashlib.sha256(resolved).hexdigest() != receipt.get('lock_sha256')):
            raise ValueError('Completed original Cargo lock does not match final repaired manifests')
        Path('Cargo.lock').write_bytes(resolved)
        git('add', '--', 'Cargo.lock')
        git('commit', '--allow-empty', '-m', 'Freeze resolved dependencies for completed original Cargo manifests')
        (results / 'original-completed-cargo-lock-authority.json').write_text(json.dumps(receipt, indent=2))
    final_lock = inputs_dir / 'full-reference-completed-lock.json'
    if not final_lock.exists():
        return
    receipt = json.loads(final_lock.read_text())
    resolved = (inputs_dir / 'full-reference-completed-yarn.lock').read_bytes()
    if (hashlib.sha256(Path('package.json').read_bytes()).hexdigest() != receipt['manifest_sha256']
            or hashlib.sha256(resolved).hexdigest() != receipt['lock_sha256']):
        raise ValueError('Completed original dependency lock does not match final repaired manifest')
    Path('yarn.lock').write_bytes(resolved)
    git('add', '--', 'yarn.lock')
    git('commit', '--allow-empty', '-m', 'Resolve dependencies for completed original manifest')
    (results / 'original-completed-lock-authority.json').write_text(json.dumps(receipt, indent=2))


def git(*args, check=True, input=None, env=None):
    result = subprocess.run(['git', *args], input=input, capture_output=True, text=True,
                            errors='replace', timeout=180, env=env)
    if check and result.returncode:
        raise RuntimeError('git ' + ' '.join(args[:3]) + ': ' + result.stderr[-5000:] + result.stdout[-2000:])
    return result


def versioned_test_tools(metadata, inputs_dir):
    sys.path.insert(0, str(inputs_dir))
    binary = Path('/tmp/sweflip-reference-tools/ast-grep')
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_bytes((inputs_dir / 'ast-grep-linux').read_bytes())
    binary.chmod(0o755)
    os.environ['PATH'] = str(binary.parent) + os.pathsep + os.environ.get('PATH', '')
    from harness.utils.src_filter import SrcFileFilter
    from harness.utils.rust_test_filter import _analyze_test_regions, remove_test_regions, merge_src_with_gt_tests
    def find_test_ranges_from_content(content, name):
        # Keep nested test helper fields/functions anchored in their lexical
        # scopes. The official graft can replace those anchors but cannot
        # insert a removed struct initializer field into an expression.
        regions, _ = _analyze_test_regions(content, name)
        return [(region.start, region.end) for region in regions if not region.nested]
    partition = SrcFileFilter(src_dirs=metadata['repo_src_dirs'], test_dirs=metadata['test_dirs'],
                              exclude_patterns=metadata.get('exclude_patterns', []),
                              generated_patterns=metadata.get('generated_patterns', []),
                              modifiable_test_patterns=metadata.get('modifiable_test_patterns', []))
    return partition, find_test_ranges_from_content, remove_test_regions, merge_src_with_gt_tests


def project_tree(ref, partition, find_ranges, strip_tests, rust_paths):
    """Project original product deltas independently of their test authority."""
    entries = git('ls-tree', '-r', ref).stdout.splitlines()
    with tempfile.TemporaryDirectory(prefix='sweflip-projection-') as folder:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / 'index'))
        git('read-tree', ref, env=env)
        updates = []
        for entry in entries:
            mode, kind, rest = entry.split(' ', 2)
            blob, name = rest.split('\t', 1)
            if kind != 'blob':
                continue
            if partition.is_test_file(name) and not partition.is_modifiable_test_file(name):
                updates.append('0 ' + '0' * 40 + '\t' + name)
            elif name.endswith('.rs'):
                if blob in _projected_blobs:
                    updates.append(mode + ' ' + _projected_blobs[blob] + '\t' + name)
                    continue
                content = git('cat-file', 'blob', blob).stdout
                ranges = find_ranges(content, name)
                _rust_test_signatures[blob] = rust_test_tokens(content, ranges)
                if ranges:
                    source = strip_tests(content, ranges)
                    new_blob = git('hash-object', '-w', '--stdin', input=source).stdout.strip()
                    updates.append(mode + ' ' + new_blob + '\t' + name)
                    _projected_blobs[blob] = new_blob
                else:
                    _projected_blobs[blob] = blob
        if updates:
            git('update-index', '--index-info', input='\n'.join(updates) + '\n', env=env)
        return git('write-tree', env=env).stdout.strip()


def rust_test_tokens(content, ranges):
    """Ignore code formatting while retaining whitespace inside Rust strings."""
    lines = content.splitlines(keepends=True)
    regions = '\n'.join(''.join(lines[start - 1:end]) for start, end in ranges)
    return re.findall(r'r\#*"[\s\S]*?"\#*|"(?:\\.|[^"\\])*"|\w+|[^\s]', regions)


def rust_original_attribute_start(lines, start, attributes):
    first = start - 1
    retained = []
    while first > 0:
        previous = next(((a, b, text) for a, b, text in sorted(attributes, reverse=True)
                         if b <= first and rust_original_trivia_only(''.join(lines[b:first]))), None)
        if previous:
            segment = ''.join(lines[previous[0]-1:previous[1]])
            prefix, found, suffix = segment.partition(previous[2])
            if not found or not rust_original_trivia_only(prefix) or not rust_original_trivia_only(suffix):
                raise ValueError('Unsupported original Rust attribute sharing a source line')
            retained.append(previous[2])
            first = previous[0] - 1
        elif lines[first - 1].lstrip().startswith('///'):
            first -= 1
        else:
            break
    return first, retained


def rust_original_trivia_only(text):
    """Recognize whitespace and Rust comments, including nested block comments."""
    index = 0
    while index < len(text):
        if text[index].isspace():
            index += 1
        elif text.startswith('//', index):
            end = text.find('\n', index)
            index = len(text) if end == -1 else end + 1
        elif text.startswith('/*', index):
            depth = 1
            index += 2
            while index < len(text) and depth:
                if text.startswith('/*', index):
                    depth += 1
                    index += 2
                elif text.startswith('*/', index):
                    depth -= 1
                    index += 2
                else:
                    index += 1
            if depth:
                return False
        else:
            return False
    return True


def original_rust_insertion_line(content, module):
    lines = content.splitlines(keepends=True)
    first, last, _ = module
    if first == last or lines[last - 1].strip() != '}':
        raise ValueError('Unsupported original Rust module insertion boundary')
    return last - 1


def rust_original_module_scope(module, modules):
    start, end, name = module
    return tuple(m[2] for m in sorted(modules) if m[0] < start and end < m[1]) + (name,)


def missing_original_rust_module(content, name, scope, current_modules, incoming_modules):
    """Recover a whole absent official test module, including its imports/cfg."""
    existing = {rust_original_module_scope(m, current_modules) for m in current_modules}
    missing = next((scope[:n] for n in range(1, len(scope) + 1) if scope[:n] not in existing), None)
    if missing is None:
        return None
    matches = [m for m in incoming_modules if rust_original_module_scope(m, incoming_modules) == missing]
    if len(matches) != 1:
        raise ValueError('Ambiguous original Rust module: ' + name + ': ' + str(missing))
    from harness.prepare_repo.split_test_patches.test_detector import _get_kind_ranges_by_kind
    with tempfile.NamedTemporaryFile(mode='w', suffix='.rs', encoding='utf-8', delete=False) as stream:
        stream.write(content)
        temp_name = stream.name
    try:
        attrs = _get_kind_ranges_by_kind(temp_name, ['attribute_item'], strict=True)['attribute_item']
    finally:
        Path(temp_name).unlink(missing_ok=True)
    start, end, _ = matches[0]
    lines = content.splitlines(keepends=True)
    first, _ = rust_original_attribute_start(lines, start, attrs)
    return {'scope': missing, 'content': ''.join(lines[first:end])}


def original_rust_direct_import(content, first, last, literal):
    from harness.prepare_repo.split_test_patches.test_detector import _run_ast_grep_json, _get_kind_ranges_by_kind
    rule = ('id: direct-module-import\nlanguage: rust\nrule:\n  kind: use_declaration\n'
            '  any:\n    - inside:\n        kind: source_file\n'
            '    - inside:\n        kind: declaration_list\n        inside:\n          kind: mod_item\n')
    with tempfile.NamedTemporaryFile(mode='w', suffix='.rs', encoding='utf-8', delete=False) as stream:
        stream.write(content)
        temp_name = stream.name
    try:
        matches = _run_ast_grep_json(['ast-grep', 'scan', '--inline-rules', rule, '--json', temp_name],
                                    purpose='Check direct original Rust module imports', strict=True)
        modules = _get_kind_ranges_by_kind(temp_name, ['mod_item'], strict=True)['mod_item']
    finally:
        Path(temp_name).unlink(missing_ok=True)
    for match in matches:
        start, end = match['range']['start']['line'] + 1, match['range']['end']['line'] + 1
        text = match['text']
        if not (first < start <= end < last and text.strip() == literal.strip()):
            continue
        if any(first < a <= start and end <= b < last for a, b, _ in modules):
            continue
        return True
    return False


def original_rust_module_parent_ranges(path):
    from harness.prepare_repo.split_test_patches.test_detector import _run_ast_grep_json
    rule = ('id: direct-original-module\nlanguage: rust\nrule:\n  kind: mod_item\n'
            '  any:\n    - inside:\n        kind: source_file\n'
            '    - inside:\n        kind: declaration_list\n        inside:\n          kind: mod_item\n')
    matches = _run_ast_grep_json(['ast-grep', 'scan', '--inline-rules', rule, '--json', path],
                                purpose='Check original Rust module lexical parents', strict=True)
    return {(m['range']['start']['line']+1, m['range']['end']['line']+1) for m in matches}


def original_rust_direct_item_ranges(content):
    from harness.prepare_repo.split_test_patches.test_detector import _run_ast_grep_json
    kinds = ['function_item', 'macro_invocation', 'struct_item', 'enum_item', 'type_item', 'const_item', 'static_item']
    rule = ('id: direct-original-item\nlanguage: rust\nrule:\n  all:\n    - any:\n'
            + ''.join('        - kind: '+kind+'\n' for kind in kinds)
            + '    - any:\n        - inside:\n            kind: source_file\n'
            '        - inside:\n            kind: declaration_list\n            inside:\n              kind: mod_item\n'
            # A semicolon-terminated item macro is wrapped in an expression
            # statement by tree-sitter Rust. Still require a direct file/module
            # parent; accepting arbitrary ancestors would admit nested blocks.
            '        - all:\n            - kind: macro_invocation\n'
            '            - inside:\n                kind: expression_statement\n'
            '                any:\n                  - inside:\n                      kind: source_file\n'
            '                  - inside:\n                      kind: declaration_list\n'
            '                      inside:\n                        kind: mod_item\n')
    with tempfile.NamedTemporaryFile(mode='w', suffix='.rs', encoding='utf-8', delete=False) as stream:
        stream.write(content)
        temp_name=stream.name
    try:
        matches = _run_ast_grep_json(['ast-grep','scan','--inline-rules',rule,'--json',temp_name],
                                    purpose='Check original Rust item lexical parents', strict=True)
    finally:
        Path(temp_name).unlink(missing_ok=True)
    return {(m['range']['start']['line']+1,m['range']['end']['line']+1) for m in matches}


def original_rust_items(content, name, standalone, *, qualified_visibility=False):
    """Locate complete named original test items with the official Rust AST."""
    from harness.prepare_repo.split_test_patches.test_detector import _get_kind_ranges_by_kind
    with tempfile.NamedTemporaryFile(mode='w', suffix='.rs', encoding='utf-8', delete=False) as stream:
        stream.write(content)
        temp_name = stream.name
    try:
        nodes = _get_kind_ranges_by_kind(temp_name, ['mod_item', 'impl_item', 'attribute_item', 'function_item', 'macro_invocation',
                                                    'struct_item', 'enum_item', 'type_item', 'const_item', 'static_item'], strict=True)
        direct_modules = original_rust_module_parent_ranges(temp_name) if nodes['mod_item'] else set()
    finally:
        Path(temp_name).unlink(missing_ok=True)
    lines = content.splitlines(keepends=True)
    modules = []
    for start, end, text in nodes['mod_item']:
        if (start, end) not in direct_modules:
            raise ValueError('Unsupported original Rust module lexical parent: ' + name)
        match = re.match(r'\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+(\w+)\s*\{', text)
        if match:
            if (not re.match(r'\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+' + re.escape(match.group(1)) + r'\b', lines[start-1])
                    or lines[end-1].strip() != '}'):
                raise ValueError('Unsupported original Rust module source boundary: ' + name)
            modules.append((start, end, match.group(1)))
        else:
            external = re.fullmatch(r'\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+(\w+)\s*;\s*', text)
            if not external:
                raise ValueError('Unsupported original Rust module declaration: ' + name)
            modules.append((start,end,external.group(1)))
    if any((a, b) != (c, d) and (a == c or b == d) and a <= c and d <= b
           for a, b, _ in modules for c, d, _ in modules):
        raise ValueError('Unsupported original Rust modules sharing line boundaries: ' + name)
    items = {}
    for kind in ['function_item', 'macro_invocation', 'struct_item', 'enum_item', 'type_item', 'const_item', 'static_item']:
        for start, end, text in nodes[kind]:
            if any(a <= start and end <= b and (a == start or b == end) for a, b, _ in modules):
                raise ValueError('Unsupported original Rust item sharing module boundary: ' + name)
            if any(a <= start and end <= b for a, b, _ in nodes['impl_item']):
                continue
            if any(a < start and end <= b for a, b, _ in nodes['function_item']):
                continue
            scope = tuple(m[2] for m in sorted(modules) if m[0] < start and end < m[1])
            if not standalone and not any(part == 'tests' or part.endswith('_tests') for part in scope):
                continue
            if kind == 'function_item':
                pattern = (r'\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+(\w+)'
                           if qualified_visibility else r'\s*(?:pub\s+)?(?:async\s+)?fn\s+(\w+)')
            elif kind == 'macro_invocation':
                pattern = r'\s*(?:rgtest|test\w*)!\s*\(\s*(\w+)\s*,'
            else:
                pattern = r'\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|type|const|static)\s+(?:mut\s+)?(\w+)'
            match = re.match(pattern, text)
            if not match:
                continue
            segment=''.join(lines[start-1:end])
            prefix,found,suffix=segment.partition(text)
            if kind=='macro_invocation' and suffix.lstrip().startswith(';'):
                suffix=suffix.lstrip()[1:]
            if not found or not rust_original_trivia_only(prefix) or not rust_original_trivia_only(suffix):
                raise ValueError('Unsupported original Rust item sharing a source line: '+name)
            # Attributes are sibling AST nodes and can span many lines (for
            # example rstest cases containing JSON). Keep the complete nodes;
            # scanning only lines starting with #[ loses those assertions.
            first, attributes = rust_original_attribute_start(lines, start, nodes['attribute_item'])
            key = (*scope, kind, match.group(1))
            conditions = [re.sub(r'\s+', '', attr) for attr in reversed(attributes)
                          if re.match(r'\s*#\[\s*cfg(?:_attr)?\s*\(', attr)]
            if conditions:
                key += ('cfg', hashlib.sha256('\n'.join(conditions).encode()).hexdigest())
            if key in items:
                raise ValueError('Ambiguous original Rust item: ' + name + ': ' + str(key))
            items[key] = {'start': first, 'node_start': start, 'end': end, 'content': ''.join(lines[first:end]),
                          'scope': scope, 'attributes': list(reversed(attributes))}
    return items, modules


def restore_selected_original_tests(request, inputs_dir, partition, results):
    """Restore explicitly audited frozen files omitted by source-only deltas."""
    config = inputs_dir / 'original-test-snapshot-selection.json'
    if not config.exists():
        return
    spec = json.loads(config.read_text())
    if spec.get('protocol') != 'original-frozen-file-selection-v1':
        raise ValueError('Unsupported original frozen file selection protocol')
    stages = request.get('reference_stage_chain', request['stage_chain'])
    refs = {request.get('original_base_ref'), *(s['end_ref'] for s in stages)}
    records, seen = [], set()
    for entry in spec['files']:
        name, ref = entry['path'], entry['authority_ref']
        destination = entry.get('destination', name)
        target = Path(destination)
        if (target.is_absolute() or '..' in target.parts or destination in seen
                or ref not in refs or not entry.get('selection_evidence')
                or not partition.is_test_file(name) or partition.is_modifiable_test_file(name)
                or not partition.is_test_file(destination) or partition.is_modifiable_test_file(destination)
                or target.parent != Path(name).parent):
            raise ValueError('Invalid original frozen file selection: ' + name)
        seen.add(destination)
        data = subprocess.run(['git', 'show', ref + ':' + name], capture_output=True, check=True).stdout
        digest = hashlib.sha256(data).hexdigest()
        if digest != entry.get('content_sha256'):
            raise ValueError('Original frozen file hash mismatch: ' + name)
        if destination == name:
            receipt = restore_git_asset(ref, name)
        else:
            if target.exists() and target.read_bytes() != data:
                raise ValueError('Original frozen supplement would overwrite another file: ' + destination)
            target.write_bytes(data)
            receipt = {'content_sha256': digest, 'supplement_of': name}
        git('add', '--', destination)
        records.append({**entry, **receipt})
    for entry in spec.get('file_migrations', []):
        name, replacement, ref = entry['path'], entry['replacement_path'], entry['authority_ref']
        if (ref not in refs or not entry.get('selection_evidence') or name in seen
                or any(Path(p).is_absolute() or '..' in Path(p).parts for p in [name, replacement])
                or Path(name).parent != Path(replacement).parent
                or not all(partition.is_test_file(p) and not partition.is_modifiable_test_file(p)
                           for p in [name, replacement])
                or git('cat-file', '-e', ref + ':' + name, check=False).returncode == 0):
            raise ValueError('Invalid original test file migration: ' + name)
        original = entry['original_snapshot']
        if original['ref'] not in refs:
            raise ValueError('Unselected original migration snapshot')
        before = subprocess.run(['git', 'show', original['ref'] + ':' + name], capture_output=True, check=True).stdout
        after = subprocess.run(['git', 'show', ref + ':' + replacement], capture_output=True, check=True).stdout
        if (hashlib.sha256(before).hexdigest() != original['sha256']
                or hashlib.sha256(after).hexdigest() != entry['replacement_sha256']):
            raise ValueError('Original migration snapshot hash mismatch')
        # Go function IDs are package-scoped and survive file relocation.
        functions = lambda b: set(re.findall(rb'(?m)^func\s+((?:Test|Benchmark)\w+)\(', b))
        if Path(name).suffix != '.go' or not functions(before) or not functions(before) <= functions(after):
            raise ValueError('Original migration loses named test obligations')
        Path(name).unlink(missing_ok=True)
        receipt = restore_git_asset(ref, replacement)
        git('add', '-A', '--', name, replacement, check=False)
        seen.add(name)
        records.append({**entry, **receipt})
    git('commit', '--allow-empty', '-m', 'Restore audited original frozen test snapshots')
    (results / 'original-test-snapshot-authority.json').write_text(json.dumps(records, indent=2))


def apply_original_api_removals(request, partition, results, inputs_dir=None):
    """Honor original source deletions only with hash-bound historical tests."""
    records = []
    for entry in request.get('original_contract_supersessions', []):
        if entry.get('kind') == 'contract_evolution':
            try:
                validate_original_contract_evolution(entry, partition, inputs_dir)
            except Exception:
                # Capture the actual assembled production text for every
                # evolution before this fail-closed gate aborts. Independent
                # stages can change incidental context around an earlier hunk.
                sources = {}
                for evolution in request.get('original_contract_supersessions', []):
                    for binding in evolution.get('source_evolutions', []):
                        name = binding['path']
                        target = Path(name)
                        if target.is_absolute() or '..' in target.parts or not target.is_file():
                            continue
                        data = target.read_bytes()
                        sources[name] = {'sha256': hashlib.sha256(data).hexdigest(),
                                         'content': data.decode('utf-8')}
                (results / 'original-evolution-source-diagnostic.json').write_text(json.dumps({
                    'purpose': 'Actual assembled production evidence; validation aborted, no test outcomes',
                    'sources': sources}, indent=2), encoding='utf-8')
                raise
            records.append(entry)
            continue
        name, source = entry['original_test_file'], entry['source_removal_path']
        if any(Path(p).is_absolute() or '..' in Path(p).parts for p in [name, source]):
            raise ValueError('Unsafe original API removal path')
        if not partition.is_test_file(name) or partition.is_modifiable_test_file(name):
            raise ValueError('Original API removal must identify a frozen test file')
        original = entry['original_snapshot']
        data = subprocess.run(['git', 'show', original['ref'] + ':' + name], capture_output=True, check=True).stdout
        deleted = git('diff', '--name-only', '--diff-filter=D', entry['removal_start_ref'],
                      entry['removal_end_ref'], '--', source).stdout.splitlines()
        if (hashlib.sha256(data).hexdigest() != original['sha256'] or source not in deleted
                or git('cat-file', '-e', entry['removal_end_ref'] + ':' + name, check=False).returncode == 0
                or Path(source).exists()):
            raise ValueError('Original API removal is not established by original snapshots: ' + name)
        target = Path(name)
        target.unlink(missing_ok=True)
        git('add', '-A', '--', name, check=False)
        records.append(entry)
    if records:
        git('commit', '--allow-empty', '-m', 'Honor explicit original API removals and retain lifecycle evidence')
        (results / 'original-contract-lifecycle-authority.json').write_text(json.dumps(records, indent=2))


def original_embedded_rust_test_evidence(record, content):
    """Recognize one exact attributed Rust test inside a production source file."""
    if (record.get('kind') != 'original_rust_test_item'
            or Path(record.get('path', '')).suffix != '.rs'
            or not record.get('scope') or not isinstance(record['scope'], list)
            or not all(isinstance(p, str) and re.fullmatch(r'\w+', p) for p in record['scope'])
            or not any(p in {'test', 'tests'} or p.endswith('_tests') for p in record['scope'])
            or not re.fullmatch(r'\w+', record.get('function', ''))):
        return False
    items, _ = original_rust_items(content, record['path'], True)
    key = (*record['scope'], 'function_item', record['function'])
    item = items.get(key)
    if not item:
        return False
    literal = item['content']
    if (hashlib.sha256(literal.encode()).hexdigest() != record.get('test_item_sha256')
            or record.get('assertion_excerpt', '') not in literal
            or len(record.get('assertion_excerpt', '')) < 20):
        return False
    # Match full attached AST attributes. A doc string or comment mentioning
    # "#[test]" cannot turn a helper into original test evidence.
    return any(re.fullmatch(r'#\[\s*(?:test|rstest|rstest::rstest)\s*\]', attr.strip())
               for attr in item['attributes'])


def validate_original_contract_evolution(entry, partition, inputs_dir=None):
    """Verify original immutable source/assertion evidence without editing tests."""
    def snapshot(ref, name, digest):
        target = Path(name)
        if target.is_absolute() or '..' in target.parts:
            raise ValueError('Unsafe original contract evolution path')
        data = subprocess.run(['git', 'show', ref + ':' + name], capture_output=True, check=True).stdout
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('Original evolution snapshot hash mismatch: ' + name)
        return data.decode('utf-8')
    for record in (entry.get('historical_tests', []) + entry.get('replacement_tests', [])
                   + [r['historical_test'] for r in entry.get('unscored_snapshot_reconciliations', [])
                      + entry.get('historical_assertion_variants', [])]):
        name = record['path']
        if record.get('kind') == 'preservation_audit':
            data = Path(name).read_bytes()
            if hashlib.sha256(data).hexdigest() != record['sha256']:
                raise ValueError('Original preservation audit hash mismatch: ' + name)
            content = data.decode('utf-8')
        else:
            content = snapshot(record['ref'], name, record['sha256'])
        if (partition.is_modifiable_test_file(name)
                or (not partition.is_test_file(name)
                    and not original_embedded_rust_test_evidence(record, content))):
            raise ValueError('Original evolution requires frozen test evidence')
        if record['assertion_excerpt'] not in content:
            raise ValueError('Original evolution assertion evidence is absent: ' + record['id'])
    for source in entry.get('source_evolutions', []):
        name = source['path']
        if partition.is_test_file(name):
            raise ValueError('Original contract evolution requires production source')
        before = snapshot(source['before_ref'], name, source['before_sha256'])
        removed, added = source['removed_text'], source['added_text']
        current = Path(name).read_text(encoding='utf-8')
        completion = source.get('completion_repair')
        if completion:
            repairs_file = Path(inputs_dir or '/payload/upstream') / 'original-completion-repairs.json'
            repairs = json.loads(repairs_file.read_text())
            bound = [r for r in repairs if hashlib.sha256(json.dumps(
                r, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest() == completion['sha256']]
            if (len(bound) != 1 or bound[0].get('recipe_version') != 'source-and-versioned-tests-v2'
                    or completion['requirement_id'] not in bound[0].get('original_requirement_ids', [])
                    or not any(e.get('path') == name and e.get('old') == removed and e.get('new') == added
                               for e in bound[0].get('reference_edits', []))):
                raise ValueError('Original completion evolution repair hash mismatch: ' + name)
            after = current
        else:
            after = snapshot(source['after_ref'], name, source['after_sha256'])
        # A completion repair can add a method after an unchanged constructor;
        # its old anchor is then intentionally a proper substring of its new
        # text. Require no residual old anchor OUTSIDE the exact bound repair.
        after_without_repair = after.replace(added, '') if completion else after
        current_without_repair = current.replace(added, '') if completion else current
        if (removed not in before or removed in after_without_repair or added in before or added not in after
                or removed in current_without_repair or added not in current):
            raise ValueError('Original contract evolution not established by source: ' + name)


def original_assertion_source_allowed(source, partition, content):
    """Allow frozen tests, or an explicitly bound complete original checker.

    sklearn keeps executable common-test assertions outside its test directories.
    Copying a whole hash-bound checker preserves those assertions without editing
    the current production checker or silently accepting an empty tag domain.
    """
    if partition.is_test_file(source['path']):
        return True
    if (source.get('kind') != 'original_estimator_checker'
            or source['path'] != 'sklearn/utils/estimator_checks.py'
            or not source.get('function', '').startswith('check_')):
        return False
    try:
        functions = [node for node in ast.parse(content).body
                     if isinstance(node, ast.FunctionDef) and node.name == source['function']]
    except SyntaxError:
        return False
    return (len(functions) == 1
            and ast.get_source_segment(content, functions[0]) == source['assertion_literal'])


def install_original_preservation_audits(request, inputs_dir, partition, results):
    """Add explicit probes for retained behavior whose old caller API was removed.

    Official frozen files are never modified. Every inherited assertion is
    bound to its original blob and retained literally in the additive probe.
    """
    config = inputs_dir / 'original-preservation-audits.json'
    if not config.exists():
        return
    spec = json.loads(config.read_text())
    if spec.get('protocol') != 'original-preservation-audit-v1':
        raise ValueError('Unsupported original preservation audit protocol')
    refs = {request['original_base_ref'], *(s['end_ref'] for s in request['reference_stage_chain'])}
    seen, records = set(), []
    for file in spec['files']:
        name, content = file['path'], file['content']
        target = Path(name)
        if (target.is_absolute() or '..' in target.parts or target.exists() or name in seen
                or not partition.is_test_file(name) or partition.is_modifiable_test_file(name)
                or not file.get('test_ids') or not file.get('original_assertion_sources')
                or any(git('cat-file', '-e', ref + ':' + name, check=False).returncode == 0 for ref in refs)
                or hashlib.sha256(content.encode('utf-8')).hexdigest() != file['content_sha256']):
            raise ValueError('Invalid additive original preservation audit: ' + name)
        for source in file['original_assertion_sources']:
            if source['ref'] not in refs:
                raise ValueError('Unselected original preservation assertion source')
            data = subprocess.run(['git', 'show', source['ref'] + ':' + source['path']],
                                  capture_output=True, check=True).stdout
            if not original_assertion_source_allowed(source, partition, data.decode('utf-8')):
                raise ValueError('Unselected original preservation assertion source')
            literal = source['assertion_literal']
            if (hashlib.sha256(data).hexdigest() != source['sha256'] or len(literal) < 20
                    or literal not in data.decode('utf-8') or literal not in content):
                raise ValueError('Original preservation assertion was not retained literally')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode('utf-8'))
        git('add', '--', name)
        seen.add(name)
        records.append({k: v for k, v in file.items() if k != 'content'})
    git('commit', '--allow-empty', '-m', 'Add audited probes for retained original behavior')
    (results / 'original-preservation-audit-authority.json').write_text(json.dumps(records, indent=2))


def restore_original_rust_helpers(spec, allowed_refs, *, plan_only=False, planned_files=None):
    """Restore exact official test-only helpers without touching any assertions."""
    updates, receipts = {}, []
    seen = set()
    for entry in spec.get('test_helpers', []):
        name, scope, helper = entry['path'], tuple(entry['scope']), entry['name']
        target = Path(name)
        key = (*scope, 'function_item', helper)
        if (target.is_absolute() or '..' in target.parts or target.suffix != '.rs'
                or not scope or not any(p == 'tests' or p.endswith('_tests') for p in scope)
                or any(not re.fullmatch(r'\w+', p) for p in scope)
                or not re.fullmatch(r'\w+', helper) or helper.startswith('test_')
                or (name, key) in seen):
            raise ValueError('Invalid original Rust test helper selection')
        seen.add((name, key))
        selected = []
        for ref_key, hash_key in [('replace_authority_ref', 'replace_source_sha256'),
                                  ('authority_ref', 'source_sha256')]:
            ref = entry[ref_key]
            if ref not in allowed_refs:
                raise ValueError('Unselected original Rust test helper authority')
            snapshot = git('show', ref + ':' + name).stdout
            if hashlib.sha256(snapshot.encode()).hexdigest() != entry[hash_key]:
                raise ValueError('Original Rust test helper authority hash mismatch')
            items, _ = original_rust_items(snapshot, name, False, qualified_visibility=True)
            item = items.get(key)
            if (not item or (item['node_start'], item['end']) not in original_rust_direct_item_ranges(snapshot)
                    or '#[' in item['content']
                    or re.search(r'\b(?:assert\w*|debug_assert\w*|panic|todo|unreachable)\s*!', item['content'])):
                raise ValueError('Original Rust helper is absent, attributed, nested, or contains assertions')
            selected.append(item)
        current = updates.get(name, (planned_files or {}).get(name, target.read_text(encoding='utf-8')))
        items, _ = original_rust_items(current, name, False, qualified_visibility=True)
        present = items.get(key)
        old, new = selected
        if (not present or (present['node_start'], present['end']) not in original_rust_direct_item_ranges(current)
                or present['content'] not in (old['content'], new['content'])):
            raise ValueError('Original Rust helper differs from both immutable authorities')
        if present['content'] != new['content']:
            lines = current.splitlines(keepends=True)
            lines[present['start']:present['end']] = [new['content']]
            updates[name] = ''.join(lines)
        receipts.append({**entry, 'role': 'exact immutable test-only helper recovery',
                         'helper_content_sha256': hashlib.sha256(new['content'].encode()).hexdigest()})
    if plan_only:
        return updates, receipts
    # Validate every authority before changing any file.
    for name, content in updates.items():
        Path(name).write_text(content, encoding='utf-8')
        git('add', '--', name)
    return receipts


def restore_original_rust_optional_none_calls(spec, allowed_refs, *, planned_files=None, plan_only=False):
    """Adapt retained test calls to an audited optional-argument helper migration."""
    from harness.prepare_repo.split_test_patches.test_detector import _get_kind_ranges_by_kind
    updates, receipts, seen = {}, [], set()
    for entry in spec.get('test_optional_none_calls', []):
        name, scope, function = entry['path'], tuple(entry['scope']), entry['name']
        target = Path(name)
        key = (*scope, 'function_item', function)
        old_call = entry['old_call']
        helper = entry['helper']
        bindings = [h for h in spec.get('test_helpers', [])
                    if h['path'] == helper['path'] and h['name'] == helper['name']
                    and h['scope'] == helper['scope']]
        if (target.is_absolute() or '..' in target.parts or target.suffix != '.rs'
                or not scope or not any(p == 'tests' or p.endswith('_tests') for p in scope)
                or any(not re.fullmatch(r'\w+', p) for p in (*scope, function))
                or (name, key) in seen or len(bindings) != 1
                or not re.fullmatch(r'\w+\([^();!\n]*\)', old_call)
                or old_call.split('(', 1)[0] != helper['name']):
            raise ValueError('Invalid original optional-argument test call selection')
        seen.add((name, key))
        binding = bindings[0]
        helper_items = []
        for ref_key, hash_key in [('replace_authority_ref', 'replace_source_sha256'),
                                  ('authority_ref', 'source_sha256')]:
            if binding[ref_key] not in allowed_refs:
                raise ValueError('Unselected original optional-argument helper authority')
            text = git('show', binding[ref_key] + ':' + helper['path']).stdout
            if hashlib.sha256(text.encode()).hexdigest() != binding[hash_key]:
                raise ValueError('Original optional-argument helper authority hash mismatch')
            helper_key = (*helper['scope'], 'function_item', helper['name'])
            item = original_rust_items(text, helper['path'], False, qualified_visibility=True)[0].get(helper_key)
            if (not item or (item['node_start'], item['end']) not in original_rust_direct_item_ranges(text)):
                raise ValueError('Original optional-argument helper is not a direct function')
            signature = re.search(r'\bfn\s+' + re.escape(helper['name']) + r'\s*\((.*?)\)\s*->',
                                  item['content'], re.S)
            if not signature:
                raise ValueError('Unsupported original optional-argument helper signature')
            helper_items.append((item, re.sub(r'\s+', '', signature[1]).rstrip(',')))
        old_signature, new_signature = (value[1] for value in helper_items)
        if (new_signature.rsplit(',', 1)[0] != old_signature
                or not re.fullmatch(r'\w+:Option<String>', new_signature.rsplit(',', 1)[-1])):
            raise ValueError('Helper migration must append exactly one optional string parameter')
        current_helper = (planned_files or {}).get(helper['path'])
        if current_helper is None:
            current_helper = Path(helper['path']).read_text(encoding='utf-8')
        present_helper = original_rust_items(current_helper, helper['path'], False,
                                            qualified_visibility=True)[0].get(helper_key)
        if (not present_helper or present_helper['content'] != helper_items[1][0]['content']
                or (present_helper['node_start'], present_helper['end']) not in original_rust_direct_item_ranges(current_helper)):
            raise ValueError('Optional-argument helper has not been restored to its audited new authority')
        ref = entry['authority_ref']
        if ref not in allowed_refs:
            raise ValueError('Unselected original optional-argument caller authority')
        original = git('show', ref + ':' + name).stdout
        if hashlib.sha256(original.encode()).hexdigest() != entry['source_sha256']:
            raise ValueError('Original optional-argument caller authority hash mismatch')
        items, _ = original_rust_items(original, name, False, qualified_visibility=True)
        old = items.get(key)
        if (not old or (old['node_start'], old['end']) not in original_rust_direct_item_ranges(original)
                or not re.search(r'#\[test\]', old['content']) or old['content'].count(old_call) != 1):
            raise ValueError('Original optional-argument caller is not a unique direct test')
        # Match an actual call node; text in comments, strings or a macro is insufficient.
        with tempfile.NamedTemporaryFile(mode='w', suffix='.rs', encoding='utf-8', delete=False) as stream:
            stream.write(original)
            filename = stream.name
        try:
            calls = _get_kind_ranges_by_kind(filename, ['call_expression'], strict=True)['call_expression']
        finally:
            Path(filename).unlink(missing_ok=True)
        if sum(a >= old['node_start'] and b <= old['end'] and text == old_call
               for a, b, text in calls) != 1:
            raise ValueError('Original optional-argument invocation is not a unique real call')
        new_call = old_call[:-1] + ', None)'
        new = old['content'].replace(old_call, new_call, 1)
        current = updates.get(name, (planned_files or {}).get(name, target.read_text(encoding='utf-8')))
        present = original_rust_items(current, name, False, qualified_visibility=True)[0].get(key)
        if (not present or (present['node_start'], present['end']) not in original_rust_direct_item_ranges(current)
                or present['content'] not in (old['content'], new)):
            raise ValueError('Original optional-argument test differs outside its audited invocation')
        if present['content'] != new:
            lines = current.splitlines(keepends=True)
            lines[present['start']:present['end']] = [new]
            updates[name] = ''.join(lines)
        receipts.append({**entry, 'role': 'optional None call plumbing; assertions and test inputs unchanged',
                         'old_test_sha256': hashlib.sha256(old['content'].encode()).hexdigest(),
                         'new_test_sha256': hashlib.sha256(new.encode()).hexdigest(), 'new_call': new_call})
    if plan_only:
        return updates, receipts
    for name, content in updates.items():
        Path(name).write_text(content, encoding='utf-8')
        git('add', '--', name)
    return receipts


def restore_original_rust_helper_migrations(spec, allowed_refs, *, planned_files=None, plan_only=False):
    """Validate the complete file-bound helper/caller transaction before writes."""
    if not spec.get('test_optional_none_calls'):
        return restore_original_rust_helpers(spec, allowed_refs)
    names = {e['path'] for e in spec.get('test_helpers', [])} | {
        e['path'] for e in spec['test_optional_none_calls']}
    states = spec.get('test_optional_none_file_states', {})
    if set(states) != names:
        raise ValueError('Optional-argument transaction must bind every touched file')
    before = {}
    for name in names:
        path = Path(name)
        if path.is_absolute() or '..' in path.parts or path.is_symlink() or not path.is_file():
            raise ValueError('Invalid optional-argument transaction path')
        before[name] = ((planned_files or {})[name].encode('utf-8')
                        if name in (planned_files or {}) else path.read_bytes())
        transitions = states[name] if isinstance(states[name], list) else [states[name]]
        digest = hashlib.sha256(before[name]).hexdigest()
        if (not transitions or any(set(pair) != {'before_sha256', 'after_sha256'}
                or any(not re.fullmatch(r'[0-9a-f]{64}', value) for value in pair.values())
                for pair in transitions) or not any(digest in pair.values() for pair in transitions)):
            raise ValueError('Unapproved optional-argument whole-file integration state')
    updates, receipts = restore_original_rust_helpers(spec, allowed_refs, plan_only=True, planned_files=planned_files)
    available = {**(planned_files or {}), **updates}
    calls, call_receipts = restore_original_rust_optional_none_calls(
        spec, allowed_refs, planned_files=available, plan_only=True)
    if set(updates) & set(calls):
        raise ValueError('Overlapping helper and caller migration files are unsupported')
    updates.update(calls)
    for name in names:
        content = updates[name].encode('utf-8') if name in updates else before[name]
        transitions = states[name] if isinstance(states[name], list) else [states[name]]
        before_digest = hashlib.sha256(before[name]).hexdigest()
        if not any(before_digest in pair.values() and hashlib.sha256(content).hexdigest() == pair['after_sha256']
                   for pair in transitions):
            raise ValueError('Optional-argument transaction output differs from approved file state')
        if name not in (planned_files or {}) and Path(name).read_bytes() != before[name]:
            raise ValueError('Optional-argument file changed during validation')
    if plan_only:
        return updates, receipts + call_receipts
    for name, content in updates.items():
        Path(name).write_bytes(content.encode('utf-8'))
        git('add', '--', name)
    return receipts + call_receipts


def integrate_original_rust_tests(request, inputs_dir, partition, results):
    """Union independently prepared test items, preserving original assertions."""
    config = inputs_dir / 'original-test-integration.json'
    if not config.exists():
        return
    spec = json.loads(config.read_text())
    if spec.get('protocol') != 'named-rust-test-union-v1':
        raise ValueError('Unsupported original test integration protocol')
    missing_only = spec.get('item_policy') == 'restore_missing_only'
    if spec.get('item_policy') not in {None, 'restore_missing_only'}:
        raise ValueError('Unsupported original Rust item preservation policy')
    pending = {} if spec.get('test_optional_none_calls') else None
    if pending is not None and spec.get('supporting_files'):
        raise ValueError('Optional-argument transaction does not support whole supporting-file recovery')
    if pending is not None:
        names = {e['path'] for e in spec.get('test_helpers', [])} | {
            e['path'] for e in spec['test_optional_none_calls']}
        initial_states = spec.get('test_optional_none_initial_file_hashes', {})
        if set(initial_states) != names:
            raise ValueError('Optional-argument transaction must bind actual pre-planning files')
        initial_evidence = {'protocol': 'optional-call-pre-planning-file-evidence-v1', 'files': {}}
        for name in sorted(names):
            path = Path(name)
            if path.is_absolute() or '..' in path.parts or path.is_symlink() or not path.is_file():
                raise ValueError('Invalid actual pre-planning optional-argument path')
            data = path.read_bytes()
            initial_evidence['files'][name] = {'sha256': hashlib.sha256(data).hexdigest(),
                                              'content': data.decode('utf-8')}
        (results / 'original-optional-call-initial-files.json').write_text(json.dumps(initial_evidence, indent=2))
        for name in names:
            path = Path(name)
            hashes = initial_states[name]
            if (path.is_absolute() or '..' in path.parts or path.is_symlink() or not path.is_file()
                    or not isinstance(hashes, list) or not hashes
                    or any(not re.fullmatch(r'[0-9a-f]{64}', value) for value in hashes)
                    or hashlib.sha256(path.read_bytes()).hexdigest() not in hashes):
                raise ValueError('Unapproved actual pre-planning optional-argument file state: ' + name
                                 + '; actual sha256=' + hashlib.sha256(path.read_bytes()).hexdigest())
    disk_before = {}

    def read_current(name):
        if pending is not None and name in pending:
            return pending[name]
        return Path(name).read_text(encoding='utf-8')

    def write_current(name, content):
        if pending is not None:
            disk_before.setdefault(name, Path(name).read_bytes())
            pending[name] = content
        else:
            Path(name).write_text(content, encoding='utf-8')
            git('add', '--', name)
    stages = request.get('reference_stage_chain', request['stage_chain'])
    base_ref = request.get('original_base_ref', request.get('original_base_tag'))
    records = []
    for name in spec.get('supporting_files', []):
        target = Path(name)
        if target.is_absolute() or '..' in target.parts or not partition.is_test_file(name):
            raise ValueError('Invalid original test supporting file: ' + name)
        initial = git('show', base_ref + ':' + name, check=False).stdout
        chosen = base_ref
        for stage in stages:
            value = git('show', stage['end_ref'] + ':' + name, check=False)
            if value.returncode == 0 and value.stdout != initial:
                chosen = stage['end_ref']
        receipt = restore_git_asset(chosen, name)
        git('add', '--', name)
        records.append({'path': name, 'authority_ref': chosen, 'role': 'original test supporting file', **receipt})
    for name in spec['paths']:
        target = Path(name)
        if target.is_absolute() or '..' in target.parts or target.suffix != '.rs' or not target.is_file():
            raise ValueError('Invalid original Rust test integration path: ' + name)
        standalone = partition.is_test_file(name)
        initial = git('show', base_ref + ':' + name, check=False).stdout
        base_items, _ = original_rust_items(initial, name, standalone)
        current = read_current(name)
        seen_snapshots = set()
        snapshots = ([{'end_ref': base_ref}] if missing_only else []) + stages
        for stage in snapshots:
            ref = stage['end_ref']
            snapshot = git('show', ref + ':' + name, check=False)
            if snapshot.returncode:
                continue
            digest = hashlib.sha256(snapshot.stdout.encode()).hexdigest()
            if digest in seen_snapshots:
                continue
            seen_snapshots.add(digest)
            incoming, incoming_modules = original_rust_items(snapshot.stdout, name, standalone)
            existing, modules = original_rust_items(current, name, standalone)
            operations = []
            recovered_scopes = []
            direct_items = None
            for key, item in incoming.items():
                if any(item['scope'][:len(scope)] == scope for scope in recovered_scopes):
                    continue
                tokens = rust_test_tokens(item['content'], [(1, len(item['content'].splitlines()))])
                old = base_items.get(key)
                present = existing.get(key)
                if missing_only and present:
                    # Independent originals may parameterize or extend an old
                    # same-named test. Never replace its frozen assertions in
                    # an additive restoration pass; all effective IDs remain
                    # required by the separate native acceptance gate.
                    continue
                if old and (present or not missing_only) and tokens == rust_test_tokens(old['content'], [(1, len(old['content'].splitlines()))]):
                    continue
                if present and tokens == rust_test_tokens(present['content'], [(1, len(present['content'].splitlines()))]):
                    continue
                if item.get('node_start') is not None:
                    if direct_items is None:
                        direct_items=original_rust_direct_item_ranges(snapshot.stdout)
                    if (item['node_start'],item['end']) not in direct_items:
                        raise ValueError('Unsupported original Rust restored item lexical parent: '+name+': '+str(key))
                if present:
                    operations.append((present['start'], present['end'], item['content']))
                elif item['scope']:
                    recovered = missing_original_rust_module(snapshot.stdout, name, item['scope'], modules, incoming_modules)
                    if recovered:
                        if not standalone and not any(part == 'tests' or part.endswith('_tests') for part in recovered['scope']):
                            raise ValueError('Cannot recover production module as original tests: ' + name)
                        parent = recovered['scope'][:-1]
                        if parent:
                            parents = [m for m in modules if rust_original_module_scope(m, modules) == parent]
                            if len(parents) != 1:
                                raise ValueError('Ambiguous original Rust parent module: ' + name)
                            line = original_rust_insertion_line(current, parents[0])
                        else:
                            line = len(current.splitlines(keepends=True))
                        operations.append((line, line, '\n' + recovered['content']))
                        recovered_scopes.append(recovered['scope'])
                        records.append({'path': name, 'module': list(recovered['scope']), 'authority_ref': ref,
                                        'content_sha256': hashlib.sha256(recovered['content'].encode()).hexdigest()})
                        continue
                    candidates = [m for m in modules if rust_original_module_scope(m, modules) == item['scope']]
                    if len(candidates) != 1:
                        raise ValueError('Cannot locate original Rust test scope: ' + name + ': ' + str(key))
                    line = original_rust_insertion_line(current, candidates[0])
                    operations.append((line, line, '\n' + item['content']))
                else:
                    line = len(current.splitlines(keepends=True))
                    operations.append((line, line, '\n' + item['content']))
                records.append({'path': name, 'item': list(key), 'authority_ref': ref,
                                'content_sha256': hashlib.sha256(item['content'].encode()).hexdigest()})
            lines = current.splitlines(keepends=True)
            for first, last, replacement in sorted(operations, reverse=True):
                lines[first:last] = [replacement]
            current = ''.join(lines)
        write_current(name, current)
    allowed_refs = {base_ref, *(stage['end_ref'] for stage in stages)}
    for entry in spec.get('test_imports', []):
        name, ref, scope, literal = (entry[k] for k in ['path', 'authority_ref', 'scope', 'literal'])
        target = Path(name)
        standalone = partition.is_test_file(name)
        if (name not in spec['paths'] or ref not in allowed_refs
                or (not scope and not standalone)
                or (scope and not standalone and not any(part == 'tests' or part.endswith('_tests') for part in scope))
                or any(not re.fullmatch(r'\w+', part) for part in scope)
                or not re.match(r'\s*use\s+', literal) or not literal.rstrip().endswith(';')):
            raise ValueError('Invalid original Rust test import recovery')
        snapshot = git('show', ref + ':' + name).stdout
        if hashlib.sha256(snapshot.encode()).hexdigest() != entry['source_sha256']:
            raise ValueError('Original Rust test import authority hash mismatch')
        _, official_modules = original_rust_items(snapshot, name, False)
        _, current_modules = original_rust_items(read_current(name), name, False)
        def selected_module(modules, text):
            if not scope:
                return 0, len(text.splitlines())+1
            matches = [(a, b) for a, b, part in modules
                       if rust_original_module_scope((a, b, part), modules) == tuple(scope)]
            if len(matches) != 1:
                raise ValueError('Ambiguous original Rust test import scope')
            return matches[0]
        first, last = selected_module(official_modules, snapshot)
        if not original_rust_direct_import(snapshot, first, last, literal):
            raise ValueError('Original Rust test import absent in declared authority scope')
        old = entry.get('replace_literal')
        if old:
            old_ref=entry.get('replace_authority_ref')
            if old_ref not in allowed_refs:
                raise ValueError('Invalid original Rust replacement import authority')
            old_snapshot=git('show',old_ref+':'+name).stdout
            if hashlib.sha256(old_snapshot.encode()).hexdigest()!=entry.get('replace_source_sha256'):
                raise ValueError('Original Rust replacement import authority hash mismatch')
            _,old_modules=original_rust_items(old_snapshot,name,False)
            old_first,old_last=selected_module(old_modules,old_snapshot)
            if not original_rust_direct_import(old_snapshot,old_first,old_last,old):
                raise ValueError('Original Rust replacement import absent in declared authority scope')
        current = read_current(name)
        first, last = selected_module(current_modules, current)
        lines = current.splitlines(keepends=True)
        if not original_rust_direct_import(current, first, last, literal):
            if old:
                start, stop = (first-1, last) if scope else (0, len(lines))
                region=''.join(lines[start:stop])
                if (not original_rust_direct_import(current, first, last, old) or region.count(old)!=1):
                    raise ValueError('Original Rust import replacement lacks unique direct authority')
                lines[start:stop]=[region.replace(old,literal,1)]
            elif scope:
                if not lines[first-1].rstrip().endswith('{'):
                    raise ValueError('Unsupported original Rust import module opening')
                lines[first:first] = ['    ' + literal.strip() + '\n']
            else:
                lines.append('\n'+literal.strip()+'\n')
            write_current(name, ''.join(lines))
            records.append({**entry, 'role': 'immutable original test import'})
    if pending is None:
        records.extend(restore_original_rust_helper_migrations(spec, allowed_refs))
    else:
        updates, receipts = restore_original_rust_helper_migrations(
            spec, allowed_refs, planned_files=pending, plan_only=True)
        for name in updates:
            disk_before.setdefault(name, Path(name).read_bytes())
        pending.update(updates)
        if any(Path(name).read_bytes() != content for name, content in disk_before.items()):
            raise ValueError('Original Rust integration files changed during validation')
        for name, content in pending.items():
            Path(name).write_bytes(content.encode('utf-8'))
            git('add', '--', name)
        records.extend(receipts)
    git('commit', '--allow-empty', '-m', 'Integrate independent original Rust test items without changing assertions')
    (results / 'original-test-item-authority.json').write_text(json.dumps(records, indent=2))


def restore_missing_prepared_sources(request, inputs_dir, partition, results):
    """Recover audited source companions already present in original STARTs."""
    config = inputs_dir / 'original-prepared-source-selection.json'
    if not config.exists():
        return
    spec = json.loads(config.read_text())
    if spec.get('protocol') != 'original-prepared-source-selection-v1':
        raise ValueError('Unsupported prepared source selection protocol')
    stages = request.get('reference_stage_chain', request.get('stage_chain', []))
    refs = {request.get('original_base_ref'), *(s['end_ref'] for s in stages)}
    records, seen = [], set()
    for entry in spec['files']:
        name, ref = entry['path'], entry['authority_ref']
        target = Path(name)
        if (target.is_absolute() or '..' in target.parts or name in seen or ref not in refs
                or not partition.is_src_file(name) or not entry.get('selection_evidence')):
            raise ValueError('Invalid prepared original source selection: ' + name)
        seen.add(name)
        data = subprocess.check_output(['git', 'show', ref + ':' + name])
        if hashlib.sha256(data).hexdigest() != entry.get('content_sha256'):
            raise ValueError('Prepared original source hash mismatch: ' + name)
        if target.exists() or target.is_symlink():
            raise ValueError('Prepared original source recovery would overwrite source: ' + name)
        receipt = restore_git_asset(ref, name)
        git('add', '--', name)
        records.append({**entry, **receipt})
    git('commit', '--allow-empty', '-m', 'Restore audited original prepared source companions')
    (results / 'original-prepared-source-authority.json').write_text(json.dumps(records, indent=2))


def graft_versioned_tests(stages, metadata, base, partition, merge_tests, results, find_ranges=None,
                          restrict_to_source_stems=False):
    """Use the latest relevant ORIGINAL test snapshot, without rewriting assertions."""
    base_paths = git('ls-tree', '-r', '--name-only', base).stdout.splitlines()
    trees = {}
    def blobs(ref):
        if ref not in trees:
            trees[ref] = {line.split('\t', 1)[1]: line.split('\t', 1)[0].split()[2]
                          for line in git('ls-tree', '-r', ref).stdout.splitlines()}
        return trees[ref]
    base_blobs = blobs(base)
    authority = {p: base for p in base_paths if partition.is_test_file(p) or p.endswith('.rs')}
    changes = []
    rust_signatures = {}
    def test_signature(ref, name):
        key = (ref, name)
        if key not in rust_signatures:
            blob = blobs(ref).get(name)
            if blob in _rust_test_signatures:
                rust_signatures[key] = _rust_test_signatures[blob]
            else:
                content = git('show', ref + ':' + name, check=False).stdout
                rust_signatures[key] = rust_test_tokens(content, find_ranges(content, name))
        return rust_signatures[key]
    for stage in stages:
        paths = git('diff', '--name-only', stage['start_ref'], stage['end_ref']).stdout.splitlines()
        production = [p for p in paths if not partition.is_test_file(p) or partition.is_modifiable_test_file(p)]
        end_paths = git('ls-tree', '-r', '--name-only', stage['end_ref']).stdout.splitlines()
        end_blobs = blobs(stage['end_ref'])
        tests = [p for p in end_paths if partition.is_test_file(p) and not partition.is_modifiable_test_file(p)]
        for path in paths:
            if partition.is_test_file(path) and not partition.is_modifiable_test_file(path):
                authority[path] = stage['end_ref']
        for path in production:
            if path.endswith('.rs'):
                # An independent formatting/source stage may carry the base
                # tests. It must not erase tests added by an earlier branch.
                # Compare original test regions, not the source file hash.
                if (find_ranges and authority.get(path, base) != base
                        and test_signature(stage['end_ref'], path) == test_signature(base, path)):
                    continue
                authority[path] = stage['end_ref']
        scopes = set()
        stems = set()
        scoped_stems = {}
        for path in production:
            item = Path(path)
            scopes.add(item.parent.as_posix())
            stems.add(item.stem.lstrip('_').lower())
            scoped_stems.setdefault(item.parent.as_posix(), set()).add(item.stem.lstrip('_').lower())
        # A prepared later snapshot can already have removed an old test
        # file before its source delta starts (e.g. a renamed Go module).
        for path in list(authority):
            if not partition.is_test_file(path) or path in end_blobs:
                continue
            parent = Path(path).parent.as_posix()
            stem = re.sub(r'(^test_|_test$|[-.]test$|[-.]spec$|Tests?$)', '', Path(path).stem).lstrip('_').lower()
            related_parents = {parent, parent.replace('/src/test/', '/src/main/'),
                               parent.replace('test/unit-tests/', 'src/')}
            same_source = any(stem in scoped_stems.get(parent, set()) for parent in related_parents)
            if related_parents & scopes and (same_source or path in paths):
                authority[path] = stage['end_ref']
        for path in tests:
            item = Path(path)
            stem = re.sub(r'(^test_|_test$|[-.]test$|[-.]spec$|Tests?$)', '', item.stem).lstrip('_').lower()
            parent = item.parent.as_posix()
            source_parents = {parent, parent.replace('/tests', ''),
                              parent.removesuffix('/testdata'),
                              parent.replace('/src/test/', '/src/main/'),
                              parent.replace('/tests', '/src'),
                              parent.replace('test/unit-tests/', 'src/')}
            for marker in ['/tests/', '/testdata/']:
                if marker in parent:
                    source_parents.add(parent.split(marker, 1)[0])
            source_parents.update(p.removesuffix('/__snapshots__') for p in list(source_parents))
            # A basename is not a repository-wide identity: independent Go
            # packages often all have api_test.go, as do Java modules.
            related = bool(source_parents & scopes)
            same_source = any(stem in scoped_stems.get(parent, set()) for parent in source_parents)
            # Frozen standalone tests/fixtures can change before the source
            # delta starts, so start->end alone omits their updates. An
            # unchanged base fixture in an unrelated branch must not undo an
            # already selected newer fixture (notably Go interface mocks).
            changed_from_initial = end_blobs[path] != base_blobs.get(path)
            scoped_match = not restrict_to_source_stems or same_source
            if path in paths or (related and scoped_match and (authority.get(path, base) == base or
                                                               (same_source and changed_from_initial))):
                authority[path] = stage['end_ref']
        changes.append({'stage': stage['id'], 'production_paths': production})
    # Tests and their imported Java fixture classes must come from compatible
    # original snapshots. A fixture can live outside the changed source
    # package (PojoUtilsTest imports model.person.BigPerson, for example).
    ranks = {base: 0, **{s['end_ref']: i + 1 for i, s in enumerate(stages)}}
    dependency_origins = {}
    queue = [(p, ref) for p, ref in authority.items() if p.endswith('.java') and ref != base]
    visited = set()
    while queue:
        name, ref = queue.pop()
        if (name, ref) in visited:
            continue
        visited.add((name, ref))
        text = git('show', ref + ':' + name, check=False).stdout
        imports = re.findall(r'(?m)^import\s+(?:static\s+)?([\w.]+)\s*;', text)
        candidates = set()
        for imported in imports:
            parts = imported.split('.')
            while parts:
                suffix = '/src/test/java/' + '/'.join(parts) + '.java'
                candidates.update(p for p in blobs(ref) if p.endswith(suffix))
                parts.pop()
        parent = Path(name).parent
        candidates.update((parent / (word + '.java')).as_posix()
                          for word in set(re.findall(r'\b[A-Z]\w*\b', text)))
        for candidate in candidates:
            if (candidate != name and candidate in blobs(ref) and partition.is_test_file(candidate)
                    and not partition.is_modifiable_test_file(candidate)
                    and ranks.get(authority.get(candidate, base), 0) < ranks[ref]):
                authority[candidate] = ref
                dependency_origins[candidate] = name
                queue.append((candidate, ref))
    module_text = git('show', base + ':go.mod', check=False).stdout
    module = re.search(r'(?m)^module\s+(\S+)', module_text)
    queue = [(p, ref) for p, ref in authority.items() if p.endswith('.go') and ref != base]
    visited = set()
    while module and queue:
        name, ref = queue.pop()
        if (name, ref) in visited:
            continue
        visited.add((name, ref))
        text = git('show', ref + ':' + name, check=False).stdout
        imports = re.findall(r'(?m)^\s*(?:[.\w]+\s+)?"([^"\n]+)"', text)
        packages = {p[len(module[1]) + 1:] for p in imports if p.startswith(module[1] + '/')}
        for candidate, blob in blobs(ref).items():
            if (Path(candidate).parent.as_posix() in packages and candidate.endswith('.go')
                    and not candidate.endswith('_test.go') and partition.is_test_file(candidate)
                    and not partition.is_modifiable_test_file(candidate)
                    and blob != base_blobs.get(candidate)
                    and ranks.get(authority.get(candidate, base), 0) < ranks[ref]):
                authority[candidate] = ref
                dependency_origins[candidate] = name
                queue.append((candidate, ref))
    grafted = []
    for name, ref in sorted(authority.items()):
        value = git('show', ref + ':' + name, check=False)
        target = Path(name)
        if value.returncode:
            continue
        if partition.is_test_file(name):
            if partition.is_modifiable_test_file(name):
                continue
            receipt = restore_git_asset(ref, name)
            grafted.append({'path': name, 'authority_ref': ref, **receipt,
                            **({'required_by_test': dependency_origins[name]} if name in dependency_origins else {})})
        elif name.endswith('.rs') and target.is_file():
            content, stats = merge_tests(target.read_text(encoding='utf-8'), value.stdout, name)
            if stats.get('gt_test_regions_unplaced'):
                raise RuntimeError('Cannot place original inline tests: ' + name)
            target.write_text(content, encoding='utf-8')
            grafted.append({'path': name, 'authority_ref': ref, 'rust_graft': stats})
    git('add', '-A')
    git('commit', '--allow-empty', '-m', 'Restore original versioned test authorities after source integration')
    report = {'protocol': 'Original source deltas and versioned frozen test authorities are integrated separately',
              'files': grafted, 'stage_source_changes': changes,
              'restrict_to_source_stems': restrict_to_source_stems}
    (results / 'original-test-authority.json').write_text(json.dumps(report, indent=2))
    return report


def restore_generated_companions(stages, base, results, partition=None):
    """Restore immutable generated bindings already prepared in START tags."""
    authority = {}
    for stage in stages:
        for path in git('diff', '--name-only', base, stage['end_ref']).stdout.splitlines():
            if (path.endswith(('.pb.go', '.pb.gw.go')) or
                    (partition and partition.is_excluded(path) and not partition.is_test_file(path)
                     and path not in {'package.json', 'yarn.lock'})):
                authority[path] = stage['end_ref']
    restored = []
    for name, ref in sorted(authority.items()):
        value = subprocess.run(['git', 'show', ref + ':' + name], capture_output=True)
        if value.returncode:
            continue
        receipt = restore_git_asset(ref, name)
        git('add', '-f', '--', name)
        restored.append({'path': name, 'authority_ref': ref,
                         'sha256': receipt['content_sha256'], 'git_mode': receipt['git_mode']})
    if restored:
        git('commit', '--allow-empty', '-m', 'Restore generated bindings prepared in original snapshots')
    (results / 'original-generated-authority.json').write_text(json.dumps(restored, indent=2))


def restore_prepared_dependencies(stages, base, results, inputs_dir=None):
    """Merge immutable Node dependencies baked into stage START snapshots.

    They are required by the original source, but often absent from the
    start->end product delta because the benchmark prepared them in advance.
    """
    # Pytest configuration is prepared alongside its versioned hooks. A newer
    # base setup.cfg can register a plugin that an original snapshot replaced
    # with conftest hooks, resulting in duplicate parametrization.
    pytest_configs = []
    for name in ['setup.cfg', 'pytest.ini', '.pytest.ini']:
        original = git('show', base + ':' + name, check=False)
        if original.returncode:
            continue
        chosen = base
        for stage in stages:
            value = git('show', stage['end_ref'] + ':' + name, check=False)
            if value.returncode == 0 and value.stdout != original.stdout:
                chosen = stage['end_ref']
        if chosen != base:
            receipt = restore_git_asset(chosen, name)
            git('add', '--', name)
            pytest_configs.append({'path': name, 'authority_ref': chosen, **receipt})
    if pytest_configs:
        git('commit', '--allow-empty', '-m', 'Restore original pytest configuration paired with original hooks')
        (results / 'original-pytest-config-authority.json').write_text(json.dumps(pytest_configs, indent=2))
    manifest = Path('package.json')
    if not manifest.is_file() or not Path('yarn.lock').is_file():
        return
    combined = json.loads(manifest.read_text())
    origins = {}
    locks = {}
    preamble = '# THIS IS AN AUTOGENERATED FILE. DO NOT EDIT THIS FILE DIRECTLY.\n# yarn lockfile v1\n'
    for ref in [base] + [s['end_ref'] for s in stages]:
        value = git('show', ref + ':package.json', check=False)
        if value.returncode:
            continue
        data = json.loads(value.stdout)
        for section in ['dependencies', 'devDependencies', 'optionalDependencies', 'resolutions']:
            for name, version in data.get(section, {}).items():
                combined.setdefault(section, {})[name] = version
                origins[section + '/' + name] = {'ref': ref, 'version': version}
        lock = git('show', ref + ':yarn.lock', check=False)
        if not lock.returncode:
            for block in lock.stdout.split('\n\n'):
                lines = block.splitlines()
                if lines and not lines[0].startswith('#') and lines[0].endswith(':'):
                    selectors = next(csv.reader([lines[0][:-1]], skipinitialspace=True))
                    for selector in selectors:
                        locks[selector] = '\n'.join(lines[1:])
    manifest.write_text(json.dumps(combined, indent=4) + '\n', encoding='utf-8')
    Path('yarn.lock').write_text(preamble + '\n' + '\n\n'.join(
        json.dumps(selector) + ':\n' + body for selector, body in locks.items()) + '\n', encoding='utf-8')
    lock_receipt = None
    if inputs_dir and (Path(inputs_dir) / 'full-reference-dependency-lock.json').exists():
        lock_receipt = json.loads((Path(inputs_dir) / 'full-reference-dependency-lock.json').read_text())
        if hashlib.sha256(manifest.read_bytes()).hexdigest() != lock_receipt['manifest_sha256']:
            raise ValueError('Resolved dependency lock does not match the original merged manifest')
        resolved = (Path(inputs_dir) / 'full-reference-yarn.lock').read_bytes()
        if hashlib.sha256(resolved).hexdigest() != lock_receipt['lock_sha256']:
            raise ValueError('Resolved dependency lock checksum mismatch')
        Path('yarn.lock').write_bytes(resolved)
    git('add', '--', 'package.json', 'yarn.lock')
    git('commit', '--allow-empty', '-m', 'Restore dependencies prepared in original milestone snapshots')
    (results / 'original-dependency-authority.json').write_text(json.dumps({
        'policy': 'Union original dependency declarations and frozen Yarn lock blocks in original evolution order; no new package versions invented',
        'declarations': origins, 'lock_blocks': len(locks), 'resolved_lock_receipt': lock_receipt,
        'manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest()}, indent=2))


def assemble(request, root, results, metadata=None, inputs_dir=None):
    _projected_blobs.clear()
    _rust_test_signatures.clear()
    os.chdir(root)
    metadata = metadata or json.loads(Path('/payload/upstream/metadata.json').read_text())
    base = request.get('original_base_ref') or metadata['base_tag']
    git('config', 'user.name', 'SWE Flip full reference builder')
    git('config', 'user.email', 'sweflip@localhost')
    os.environ['GIT_AUTHOR_DATE'] = '2026-11-15T00:00:00+00:00'
    os.environ['GIT_COMMITTER_DATE'] = '2026-11-15T00:00:00+00:00'
    stages, records = request.get('reference_stage_chain', request['stage_chain']), []
    inputs_dir = Path(inputs_dir or '/payload/upstream')
    resolution_path = inputs_dir / 'reference-resolutions.json'
    resolutions = json.loads(resolution_path.read_text()) if resolution_path.exists() else []
    versioned = request.get('reference_recipe_version') == 'source-and-versioned-tests-v2'
    partition = None
    if versioned:
        partition, find_ranges, strip_tests, merge_tests = versioned_test_tools(metadata, inputs_dir)
        resolutions = [r for r in resolutions if r.get('recipe_version') == request['reference_recipe_version']]
    # This is a fresh disposable reference container. The official carrier can
    # leave files untracked that are tracked at the initial prepared revision.
    # Use the authoritative baseline tree without deleting dependency caches.
    git('checkout', '--force', '--detach', base)
    if versioned:
        rust_paths = {p for p in git('ls-tree', '-r', '--name-only', base).stdout.splitlines() if p.endswith('.rs')}
        tree = project_tree(base, partition, find_ranges, strip_tests, rust_paths)
        commit = git('commit-tree', tree, '-p', base, input='Original initial source projection\n').stdout.strip()
        git('checkout', '--force', '--detach', commit)
    git('tag', '-f', 'sweflip-full-original-base')
    for stage in stages:
        start = git('rev-parse', stage['start_ref']).stdout.strip()
        end = git('rev-parse', stage['end_ref']).stdout.strip()
        if versioned:
            changed = set(git('diff', '--name-only', start, end).stdout.splitlines())
            start_tree = project_tree(start, partition, find_ranges, strip_tests, changed)
            tree = project_tree(end, partition, find_ranges, strip_tests, changed)
            delta_parent = git('commit-tree', start_tree, '-p', start,
                               input='Original stage source base ' + stage['id'] + '\n').stdout.strip()
        else:
            tree = git('rev-parse', end + '^{tree}').stdout.strip()
            delta_parent = start
        synthetic = git('commit-tree', tree, '-p', delta_parent,
                        input='Original milestone delta: ' + stage['id'] + '\n').stdout.strip()
        before = git('rev-parse', 'HEAD').stdout.strip()
        applied = git('cherry-pick', '--allow-empty', '--keep-redundant-commits', synthetic, check=False)
        record = {'stage': stage['id'], 'original_start': start, 'original_end': end,
                  'synthetic_delta': synthetic, 'aggregate_before': before,
                  'returncode': applied.returncode,
                  'stdout': applied.stdout[-5000:], 'stderr': applied.stderr[-5000:]}
        if applied.returncode:
            record['unmerged'] = git('diff', '--name-only', '--diff-filter=U').stdout.splitlines()
            record['conflict_diff'] = git('diff').stdout[-60000:]
            related = git('diff', '--name-only', start, end).stdout.splitlines()
            related = [p for p in related if Path(p).is_file() and Path(p).suffix in
                       {'.rs', '.go', '.py', '.ts', '.tsx', '.java', '.cpp', '.h'}][:16]
            record['related_source_files'] = {p: Path(p).read_text(encoding='utf-8', errors='replace')[:85000]
                                              for p in related}
            conflicts = []
            for name in record['unmerged']:
                versions = {}
                for number, label in [(1, 'base'), (2, 'ours'), (3, 'theirs')]:
                    value = git('show', ':' + str(number) + ':' + name, check=False)
                    versions[label] = value.stdout if value.returncode == 0 else None
                identity = {key: hashlib.sha256(value.encode()).hexdigest() if value is not None else None
                            for key, value in versions.items()}
                # Removing inline test blocks can leave a different number of
                # trailing blank lines. That is not an independent source edit
                # to preserve against an original module deletion/refactor.
                if (versioned and versions['theirs'] is None and versions['ours'] is not None
                        and versions['base'] is not None
                        and versions['ours'].rstrip() == versions['base'].rstrip()):
                    Path(name).unlink(missing_ok=True)
                    git('add', '-A', '--', name)
                    record.setdefault('projection_only_resolutions', []).append({
                        'path': name, 'input_sha256': identity,
                        'reason': 'Only trailing whitespace differs after original tests are projected out; honor original deletion'})
                    continue
                approved = next((r for r in resolutions if r.get('stage') == stage['id']
                                 and r.get('path') == name and r.get('input_sha256') == identity), None)
                if approved is not None:
                    if approved.get('kind') == 'native-cargo-lock-seed-v1':
                        if (name != 'Cargo.lock' or (not request.get('_native_dependency_resolution')
                                and not (inputs_dir / 'full-reference-completed-cargo-lock.json').exists())):
                            raise ValueError('Original Cargo merge seed requires authenticated final native lock resolution')
                    target = Path(name)
                    if target.is_absolute() or '..' in target.parts:
                        raise ValueError('Unsafe reference reconciliation path')
                    if approved['content'] is None:
                        target.unlink(missing_ok=True)
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text(approved['content'], encoding='utf-8')
                    git('add', '-A', '--', name)
                    for edit in approved.get('additional_edits', []):
                        extra = Path(edit['path'])
                        if extra.is_absolute() or '..' in extra.parts:
                            raise ValueError('Unsafe additional reconciliation path')
                        content = extra.read_text(encoding='utf-8')
                        if not edit['old'] or content.count(edit['old']) != 1:
                            (results / 'reference-reconciliation-anchor-conflict.json').write_text(json.dumps({
                                'stage': stage['id'], 'path': extra.as_posix(),
                                'content': content, 'content_sha256': hashlib.sha256(content.encode()).hexdigest(),
                                'rejected_edit': edit,
                                'reason': 'Exact additional reconciliation anchor absent or ambiguous; no edit applied'
                            }, indent=2), encoding='utf-8')
                            raise ValueError('Additional reconciliation anchor mismatch: ' + str(extra))
                        extra.write_text(content.replace(edit['old'], edit['new'], 1), encoding='utf-8')
                        git('add', '--', extra.as_posix())
                else:
                    conflicts.append({'stage': stage['id'], 'path': name,
                                      'input_sha256': identity, **versions})
            if not conflicts and record['unmerged']:
                git('commit', '--allow-empty', '--no-edit')
                record['reconciled'] = True
                record['aggregate_after'] = git('rev-parse', 'HEAD').stdout.strip()
                records.append(record)
                continue
            record['conflicts'] = conflicts
            records.append(record)
            (results / 'full-reference-assembly.json').write_text(json.dumps({
                'passed': False, 'base': base, 'stages': records,
                'blocked_at': stage['id'], 'reason': 'Original reference deltas require explicit reconciliation'}, indent=2))
            raise RuntimeError('Full reference merge conflict at ' + stage['id'] + ': ' + ', '.join(record['unmerged']))
        record['aggregate_after'] = git('rev-parse', 'HEAD').stdout.strip()
        records.append(record)
    if versioned:
        restore_missing_prepared_sources(request, inputs_dir, partition, results)
    test_authority = graft_versioned_tests(stages, metadata, base, partition, merge_tests, results, find_ranges,
        restrict_to_source_stems=bool(request.get('subdag_scope'))) if versioned else None
    if versioned:
        restore_generated_companions(stages, base, results, partition)
        restore_prepared_dependencies(stages, base, results, inputs_dir)
        restore_selected_original_tests(request, inputs_dir, partition, results)
        install_original_preservation_audits(request, inputs_dir, partition, results)
        integrate_original_rust_tests(request, inputs_dir, partition, results)
    # Repairs here construct a solution to the ORIGINAL contracts. They are
    # recorded separately and frozen before any appended-stage generation.
    repair_path = inputs_dir / 'original-completion-repairs.json'
    repairs = json.loads(repair_path.read_text()) if repair_path.exists() else []
    if versioned:
        repairs = [r for r in repairs if r.get('recipe_version') == request['reference_recipe_version']]
    for revision in repairs:
        for edit in [*revision.get('reference_edits', []), *[
                {**entry, 'create': True} for entry in revision.get('reference_create_files', [])]]:
            target = Path(edit['path'])
            allowed_fixture = partition and partition.is_modifiable_test_file(target.as_posix())
            if (target.is_absolute() or '..' in target.parts or (not allowed_fixture and (
                    any(p in {'test', 'tests', '__tests__', 'spec', 'specs'} for p in target.parts[:-1]) or
                    re.search(r'(^test_.*\.py$|_test\.(go|py)$|[.-](test|spec)\.[jt]sx?$|Tests?\.java$)', target.name)))):
                raise ValueError('Original-completion repairs must not change tests: ' + str(target))
            if edit.get('create'):
                if target.exists() or not edit.get('content'):
                    raise ValueError('Original-completion creation requires a missing file: ' + str(target))
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(edit['content'], encoding='utf-8')
            else:
                content = target.read_text(encoding='utf-8')
                if not edit['old'] or content.count(edit['old']) != 1:
                    (results / 'original-completion-anchor-conflict.json').write_text(json.dumps({
                        'path': target.as_posix(), 'revision': revision.get('revision'),
                        'content_sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
                        'content': content, 'rejected_edit': edit,
                        'reason': 'Exact original-completion anchor is absent or ambiguous; no edit applied'}, indent=2))
                    raise ValueError('Original-completion repair anchor mismatch: ' + str(target)
                                     + '; anchor_sha256=' + hashlib.sha256(edit['old'].encode()).hexdigest()
                                     + '; old_matches=' + str(content.count(edit['old']))
                                     + '; new_matches=' + str(content.count(edit['new'])))
                target.write_text(content.replace(edit['old'], edit['new'], 1), encoding='utf-8')
            git('add', '--', target.as_posix())
        git('commit', '--allow-empty', '-m', 'Recorded original-contract completion repair ' + str(revision['revision']))
    if versioned:
        apply_original_api_removals(request, partition, results, inputs_dir)
    install_completed_dependency_lock(inputs_dir, results)
    formatting = format_original_java(request, partition, results)
    git('tag', '-f', 'sweflip-full-original-complete')
    manifest = {'passed': True, 'base': base, 'base_commit': git('rev-parse', base).stdout.strip(),
                'completed_commit': git('rev-parse', 'HEAD').stdout.strip(),
                'completed_tree': git('rev-parse', 'HEAD^{tree}').stdout.strip(),
                'final_parents': request['final_parents'], 'stages': records,
                'original_completion_repairs': repairs,
                'original_formatting': formatting,
                'reference_recipe_version': request.get('reference_recipe_version', 'whole-tree-v1'),
                'test_authority_count': len(test_authority['files']) if test_authority else None,
                'purpose': 'Construction reference only; never substitute for agent code between stages'}
    (results / 'full-reference-assembly.json').write_text(json.dumps(manifest, indent=2))
    return manifest
