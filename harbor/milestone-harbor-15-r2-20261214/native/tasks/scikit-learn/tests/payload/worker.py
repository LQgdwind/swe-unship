"""Trusted, language-independent worker executed inside benchmark containers."""
import argparse
import ast
import hashlib
import fnmatch
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import traceback


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def is_test(path):
    parts = Path(path).parts
    return (any(p in {"test", "tests", "__tests__", "spec", "specs"} for p in parts[:-1])
            or bool(re.search(r"(^test_.*\.py$|^sweflip_.*\.rs$|_test\.(go|py)$|[.-](test|spec)\.[jt]sx?$|Test\.(ts|java)$)", Path(path).name)))


def safe_path(name):
    p = Path(name)
    if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name or p.parts[0] == ".git":
        raise ValueError("Unsafe artifact path: " + name)
    target = p.resolve()
    try:
        target.relative_to(Path.cwd().resolve())
    except ValueError:
        raise ValueError("Artifact path escapes repository")
    return p


def command(argv, timeout=120, **kwargs):
    return subprocess.run(argv, timeout=timeout, capture_output=True, text=True, errors="replace", **kwargs)


def rebuild_with_evidence(request, phase, failure_message):
    results = Path(os.environ.get('SWEFLIP_RESULTS', '/results'))
    results.mkdir(parents=True, exist_ok=True)
    argv = list(request['rebuild_argv'])
    if argv[:2] == ['yarn', 'install'] and '--offline' not in argv:
        argv.append('--offline')
    elif argv[:2] == ['cargo', 'build'] and '--offline' not in argv:
        argv.append('--offline')
    try:
        process = command(argv, timeout=1200, env=native_env(request))
    except subprocess.TimeoutExpired as error:
        for stream in ['stdout', 'stderr']:
            value = getattr(error, stream) or ''
            if isinstance(value, bytes):
                value = value.decode('utf-8', errors='replace')
            (results / (phase + '-rebuild.' + stream + '.log')).write_text(value, encoding='utf-8')
        write(results / (phase + '-rebuild.json'), {
            'argv': argv, 'returncode': None,
            'timed_out': True, 'timeout_seconds': error.timeout,
            'stdout': phase + '-rebuild.stdout.log', 'stderr': phase + '-rebuild.stderr.log'})
        raise
    for stream in ['stdout', 'stderr']:
        (results / (phase + '-rebuild.' + stream + '.log')).write_text(
            getattr(process, stream), encoding='utf-8')
    write(results / (phase + '-rebuild.json'), {
        'argv': argv, 'returncode': process.returncode,
        'stdout': phase + '-rebuild.stdout.log', 'stderr': phase + '-rebuild.stderr.log'})
    if process.returncode:
        raise ValueError(failure_message + ': ' + process.stderr[-4000:] + '\n' + process.stdout[-4000:]
                         + '\nComplete diagnostics: ' + str(results / (phase + '-rebuild.stderr.log')))
    return process


def native_command(argv, timeout=120, **kwargs):
    """Wait for the official wrapper, preserving output without daemon pipes.

    Some official wrappers leave Xvfb alive after pytest exits. An inherited
    PIPE delays communicate() until that daemon exits, falsely timing out a
    completed test run. Files preserve the actual wrapper's exit and output.
    """
    with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
        try:
            result = subprocess.run(argv, timeout=timeout, stdout=stdout, stderr=stderr, **kwargs)
        except subprocess.TimeoutExpired as error:
            stdout.seek(0)
            stderr.seek(0)
            error.stdout = stdout.read().decode('utf-8', errors='replace')
            error.stderr = stderr.read().decode('utf-8', errors='replace')
            raise
        stdout.seek(0)
        stderr.seek(0)
        result.stdout = stdout.read().decode('utf-8', errors='replace')
        result.stderr = stderr.read().decode('utf-8', errors='replace')
        return result


def native_infrastructure_errors(text):
    text = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', text)
    signatures = [r'^FAIL\s+\S+\s+\[(?:build|setup) failed\]',
                  r'Failed to compile\s+[^:\n]+:',
                  r'^error: could not compile\b', r'Test suite failed to run',
                  r'ERROR collecting\b', r'ImportError while loading conftest',
                  r'\[ERROR\]\s+COMPILATION ERROR', r'worker .* crashed while running',
                  r'XIO:\s+fatal IO error', r'^Fatal Python error:',
                  r'^Could not open [^\n]*\.json:']
    return [pattern for pattern in signatures if re.search(pattern, text, re.M)]


def unwaived_native_error_ids(record):
    authority=record.get('official_excluded_errors',{})
    excluded=set()
    if (authority.get('protocol')=='pinned-original-official-filter-provenance-v1'
            and re.fullmatch(r'[a-f0-9]{64}',authority.get('provenance_sha256',''))):
        excluded=set(authority.get('ids',[]))
    return {name for name,status in record.get('statuses',{}).items()if status=='ERROR' and name not in excluded}


def grading_failures(groups, required_tests):
    failed = {}
    for group, nodes in required_tests.items():
        record = groups.get(group, {})
        statuses = record.get('statuses', {})
        if not record.get('ok') or record.get('native_infrastructure_errors') or unwaived_native_error_ids(record):
            failed[group + ':__native_execution__'] = 'ERROR'
        for node in nodes:
            outcome = statuses.get(node, 'MISSING')
            if outcome != 'PASSED':
                failed[group + ':' + node] = outcome
    return failed


def completed_go_failures(text):
    """Recover omitted top-level failures only from complete native Go events.

    A failure needs its RUN, timed FAIL, and failed-package terminal record.
    Standalone summaries, missing cases, and build failures establish nothing.
    """
    running, failed, outcomes = set(), set(), {}
    for line in text.splitlines():
        started = re.fullmatch(r'=== RUN\s+(Test\S+)', line)
        if started:
            running.add(started.group(1))
        ended = re.fullmatch(r'--- FAIL:\s+(Test\S+)\s+\([\d.]+s\)', line)
        if ended and ended.group(1) in running:
            failed.add(ended.group(1))
        terminal = re.match(r'^(FAIL|ok|\?)\s+\S+(?:\s|$)', line)
        if terminal:
            if terminal.group(1) == 'FAIL' and re.search(r'\s[\d.]+s(?:\s|$)', line):
                outcomes.update(dict.fromkeys(failed, 'FAILED'))
            running.clear()
            failed.clear()
    return outcomes


def decode(value):
    return ast.literal_eval(value) if isinstance(value, str) else value


def native_env(request):
    workers = str(request.get('workers', 4))
    env = dict(os.environ, PYTEST_XDIST_AUTO_NUM_WORKERS=workers, MAKEFLAGS='-j' + workers, GOMAXPROCS=workers,
               OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', NUMEXPR_NUM_THREADS='1',
               PYTHONDONTWRITEBYTECODE='1')
    # A login-shell launcher can drop the Go directory from the image's PATH.
    # Use the already installed compiler; do not install or change toolchains.
    go_directory = '/usr/local/go/bin'
    if (Path(go_directory) / 'go').is_file() and go_directory not in env.get('PATH', '').split(os.pathsep):
        env['PATH'] = go_directory + os.pathsep + env.get('PATH', '')
    if request.get('pytest_import_mode') == 'importlib':
        env['PYTEST_ADDOPTS'] = (env.get('PYTEST_ADDOPTS', '') + ' --import-mode=importlib').strip()
    # Never force a cluster-specific proxy inside offline or DinD containers.
    # Only propagate proxy variables when explicitly supplied by the runtime.
    explicit_proxy = env.get('SWEFLIP_EVAL_HTTP_PROXY', '').strip()
    if explicit_proxy:
        for name in ['http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'CARGO_HTTP_PROXY']:
            env[name] = explicit_proxy
    has_proxy = any(env.get(name) for name in ['http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY'])
    if has_proxy:
        no_proxy = 'localhost,127.0.0.1,0.0.0.0,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,.svc,.cluster.local'
        existing_no_proxy = env.get('NO_PROXY') or env.get('no_proxy') or ''
        merged = ','.join(dict.fromkeys(p for p in (existing_no_proxy + ',' + no_proxy).split(',') if p))
        env['no_proxy'] = env['NO_PROXY'] = merged
    if request.get('runtime_compatibility') == 'nodebb-fetch-proxy':
        env['NODE_OPTIONS'] = (env.get('NODE_OPTIONS', '') +
                               ' --require=/tmp/sweflip-node-proxy/proxy.cjs').strip()
    if request.get('runtime_compatibility') == 'nushell-rust-1.88':
        env['RUSTUP_TOOLCHAIN'] = '1.88.0'
        # Registry requests can stall through a host proxy. Retry dependency
        # transport while keeping the exact manifest and lock graph.
        env['CARGO_HTTP_TIMEOUT'] = '180'
        env['CARGO_NET_RETRY'] = '5'
    if request.get('runtime_compatibility') == 'subdag-go-1.21.13':
        env['GOPROXY'] = 'https://proxy.golang.org,direct'
        env['GOSUMDB'] = 'sum.golang.org'
    if request.get('runtime_compatibility') == 'element-playwright-1.51.1':
        # The frozen upstream E2E workflow builds with CI_PACKAGE=true. Without
        # it webpack removes data-testid before Playwright can use the original
        # selectors. Keep the upstream test/build commands and assertions intact.
        env['CI_PACKAGE'] = 'true'
        # Testcontainers publishes Dendrite/Pinecone on the bridge gateway.
        # Proxying this private traffic drops the homeserver's CORS headers.
        # Literal addresses work with Node proxy clients that ignore CIDRs.
        if has_proxy:
            extra_no_proxy = '172.30.0.1,172.17.0.1,172.18.0.1,172.19.0.1,172.20.0.1'
            env['no_proxy'] = env['NO_PROXY'] = env['NO_PROXY'] + ',' + extra_no_proxy
    if request.get('native_jest_ipc_guard'):
        env['NODE_OPTIONS'] = (env.get('NODE_OPTIONS', '') +
                               ' --require=/payload/upstream/jest_ipc_guard.js').strip()
    if request.get('runtime_compatibility') == 'ansible-pylint':
        root = next(p for p in [Path('/app'), Path('/testbed')] if (p / '.git').exists())
        env['ANSIBLE_TEST_MODULES_PATH'] = str(root / 'lib/ansible/modules')
        env['ANSIBLE_TEST_MODULE_UTILS_PATH'] = str(root / 'lib/ansible/module_utils')
    if request.get('runtime_compatibility') == 'qutebrowser-2020':
        env.setdefault('DISPLAY', ':99')
        env['QTWEBENGINE_DISABLE_SANDBOX'] = '1'
        # Let qutebrowser own Chromium argument handling. Injecting flags here
        # produces a real warning that the upstream environment tests reject.
        # The official wrapper selects Qt's offscreen platform and starts its
        # own Xvfb. A second pytest-xvfb display crashes Qt during teardown.
        env['PYTEST_ADDOPTS'] = (env.get('PYTEST_ADDOPTS', '') + ' --no-xvfb').strip()
    # Official Node images already include the matching headers. Native addon
    # builds otherwise try to download them again through the cluster proxy.
    node_headers = Path('/usr/local/include/node/node_version.h')
    if node_headers.is_file():
        header = node_headers.read_text()
        parts = [re.search(r'^#define NODE_' + part + r'_VERSION\s+(\d+)', header, re.M)
                 for part in ['MAJOR', 'MINOR', 'PATCH']]
        if all(parts):
            expected = 'v' + '.'.join(part.group(1) for part in parts)
            node = command(['node', '--version'], timeout=10)
            if node.returncode == 0 and node.stdout.strip() == expected:
                env['npm_config_nodedir'] = '/usr/local'
    if request.get('test_without_http_proxy'):
        for name in ['http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'all_proxy']:
            env.pop(name, None)
    return env


def initialize(request, state):
    root = next((p for p in [Path('/app'), Path('/testbed')] if (p / '.git').exists()), None)
    if root is None:
        raise ValueError("No benchmark repository")
    os.chdir(root)
    if request.get('runtime_compatibility') == 'sklearn-2024':
        # Compiler changes do not always invalidate Ninja's generated C++.
        # Touch contents unchanged, including for exported prepared baselines.
        for pattern in ['*.pyx', '*.pxd']:
            for path in (root / 'sklearn').rglob(pattern):
                path.touch()
    if request.get('prepared_baseline'):
        return root
    if request['kind'] == 'pro':
        head = command(['git', 'rev-parse', 'HEAD']).stdout.strip()
        if request.get('base_commit') and head != request['base_commit']:
            raise ValueError('Image/base commit mismatch')
        if state != 'base':
            p = command(['git', 'apply', '/payload/upstream/solution/gold_patch.diff'])
            if p.returncode:
                raise ValueError('Reference patch failed: ' + p.stderr)
        p = command(['git', 'apply', '/payload/upstream/tests/test_patch.patch'])
        if p.returncode:
            raise ValueError('Upstream test patch failed: ' + p.stderr)
    else:
        if request.get('construction_scope') == 'complete_workspace':
            from full_reference import assemble
            assemble(request, root, Path(os.environ.get('SWEFLIP_RESULTS', '/results')))
        ref = request['start_ref'] if state == 'base' else request['end_ref']
        p = command(['git', 'checkout', '--detach', ref])
        if p.returncode:
            raise ValueError('Milestone ref unavailable: ' + p.stderr)
        if request.get('generated_framework') == 'cargo':
            # Match the official harness: baked test artifacts must not hide
            # tests restored by checkout or newly registered Rust test files.
            for path in root.rglob('*.rs'):
                if 'target' not in path.parts and ('tests' in path.parts or 'test' in path.name):
                    path.touch()
        if request.get('rebuild_argv') and not request.get('_prepare_only'):
            rebuild_with_evidence(request, 'milestone', 'Milestone rebuild failed')
    return root


def views(paths, total_limit=210000, search_terms=()):
    result = {}
    used = 0
    excerpt_remaining = 65000
    names = list(dict.fromkeys(paths))
    for index, name in enumerate(names):
        if Path(name).is_absolute():
            try:
                name = Path(name).resolve().relative_to(Path.cwd().resolve()).as_posix()
            except ValueError:
                continue
        p = safe_path(name)
        if not p.is_file():
            continue
        try:
            content = p.read_text(encoding='utf-8')
        except (UnicodeError, OSError):
            continue
        # Reserve a share for every requested file. Large early test modules
        # must not hide a later production file entirely from repair evidence.
        limit = min(65000, (total_limit - used) // (len(names) - index))
        if limit <= 0:
            break
        complete = len(content) <= limit
        head_limit = limit if complete else (limit + 1) // 2
        clipped = content[:head_limit]
        result[name] = {'content': clipped, 'complete': complete,
                        'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
        if not complete:
            result[name]['tail_excerpt'] = content[-(limit - head_limit):] if limit > head_limit else ''
            result[name]['omitted_characters'] = len(content) - limit
            # A matching method in the middle must remain available to the
            # repair model, even when repeated whole-file requests are clipped.
            lines = content.splitlines(keepends=True)
            functions = []
            if p.suffix == '.py':
                try:
                    functions = [n for n in ast.walk(ast.parse(content))
                                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
                except SyntaxError:
                    pass
            ranges = set()
            for index, line in enumerate(lines, 1):
                if not any(term and term in line for term in search_terms):
                    continue
                enclosing = [n for n in functions if n.lineno <= index <= n.end_lineno]
                if enclosing:
                    node = min(enclosing, key=lambda n: n.end_lineno - n.lineno)
                    first = min([node.lineno] + [d.lineno for d in node.decorator_list])
                    ranges.add((first, node.end_lineno))
                else:
                    ranges.add((max(1, index - 35), min(len(lines), index + 70)))
            excerpts = []
            excerpt_used = 0
            for first, last in sorted(ranges):
                text = ''.join(lines[first - 1:last])
                if excerpt_used + len(text) > excerpt_remaining:
                    continue
                excerpts.append({'first_line': first, 'last_line': last, 'content': text})
                excerpt_used += len(text)
            if excerpts:
                result[name]['search_excerpts'] = excerpts
                excerpt_remaining -= excerpt_used
        used += min(len(content), limit)
    return result


def failed_python_test_views(paths, statuses, total_limit=65000):
    """Keep the exact failed functions visible even near the end of large files."""
    result={}
    used=0
    for name in dict.fromkeys(paths):
        if Path(name).suffix!='.py' or not Path(name).is_file():
            continue
        wanted={node.split('::')[-1].split('[',1)[0] for node,status in statuses.items()
                if status=='FAILED' and node.split('::',1)[0]==name}
        if not wanted:continue
        data=Path(name).read_bytes()
        try:
            content=data.decode('utf-8');tree=ast.parse(content)
        except (UnicodeError,SyntaxError):continue
        functions={node.lineno:node for node in ast.walk(tree) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
        selected={key for key,node in functions.items() if node.name in wanted}
        # Include same-file assertion helpers called by the failed tests.
        for _ in range(3):
            called={call.func.id for key in list(selected) for call in ast.walk(functions[key])
                    if isinstance(call,ast.Call) and isinstance(call.func,ast.Name)}
            selected.update(key for key,node in functions.items() if node.name in called)
        lines=content.splitlines(keepends=True);excerpts=[]
        for key in sorted(selected,key=lambda k:(functions[k].name not in wanted,functions[k].lineno)):
            node=functions[key]
            first=min([node.lineno]+[d.lineno for d in node.decorator_list]);last=node.end_lineno
            text=''.join(lines[first-1:last])
            if used+len(text)>total_limit:continue
            excerpts.append({'function':node.name,'first_line':first,'last_line':last,'content':text})
            used+=len(text)
        if excerpts:
            result[name]={'complete':False,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),
                          'excerpts':excerpts,'note':'Exact unchanged original AST function excerpts; full file remains in native evidence.'}
    return result


def native_assertion_locations(output_text, original_files):
    """Resolve native Go/Rust failure locations to unchanged local sources."""
    result = []
    for name, number in re.findall(
            r'(?:/testbed/|/app/)?([\w./-]+(?:_test\.go|\.rs)):(\d+)', output_text):
        if Path(name).is_absolute() or '..' in Path(name).parts:
            continue
        if not Path(name).is_file():
            matches = [p for p in original_files if Path(p).name == Path(name).name]
            if len(matches) != 1:
                continue
            name = matches[0]
        if Path(name).is_absolute() or '..' in Path(name).parts:
            continue
        key = (name, int(number))
        if key not in result:
            result.append(key)
    return result


def prepare(request, root, results):
    diff = command(['git', 'diff', '--unified=18', 'HEAD']).stdout
    if request['kind'] == 'milestone':
        diff = command(['git', 'diff', '--unified=18', request['start_ref'], request['end_ref']]).stdout
    changed = [line.split(' b/', 1)[1] for line in diff.splitlines() if line.startswith('diff --git ') and ' b/' in line]
    source_paths = request.get('context_source_paths') or [p for p in changed if not is_test(p)]
    test_paths = [p for p in changed if is_test(p)]
    for entry in request.get('selected_test_files', []):
        name = entry.split(' | ')[0].split('::')[0]
        if Path(name).is_file() and name not in test_paths:
            test_paths.append(name)
    all_files = command(['git', 'ls-files']).stdout.splitlines()
    requested_examples = request.get('context_test_example_paths', [])
    if requested_examples:
        if (len(requested_examples) > 12 or any(not isinstance(p, str) or Path(p).is_absolute()
                or '..' in Path(p).parts for p in requested_examples)):
            raise ValueError('Invalid requested original test example paths')
        preferred_tests = [p for p in requested_examples if p in all_files and is_test(p) and Path(p).is_file()]
        test_paths = list(dict.fromkeys(preferred_tests + test_paths))
    source_search_results = {}
    for term in request.get('context_search_terms', [])[:8]:
        if not isinstance(term, str) or not term or len(term) > 160 or '\n' in term:
            raise ValueError('Invalid literal source search term')
        matches = command(['git', 'grep', '-n', '-F', '-e', term, '--'], timeout=30)
        if matches.returncode not in {0, 1}:
            raise ValueError('Original source evidence search failed')
        source_search_results[term] = matches.stdout[:24000]
    if request.get('context_source_paths'):
        expanded = []
        for path in source_paths:
            if Path(path).is_dir():
                expanded.extend(p for p in all_files if p.startswith(path.rstrip('/') + '/') and not is_test(p))
            elif Path(path).is_file():
                expanded.append(path)
            else:
                matches = [p for p in all_files if Path(p).name == Path(path).name]
                if len(matches) == 1:
                    expanded.extend(matches)
        source_paths = list(dict.fromkeys(expanded))
        if Path('go.mod').is_file():
            module = re.search(r'(?m)^module\s+(\S+)', Path('go.mod').read_text())
            requested_types = {}
            if module:
                for name in list(source_paths):
                    if not name.endswith('.go'):
                        continue
                    content = Path(name).read_text(encoding='utf-8', errors='replace')
                    for alias, imported in re.findall(r'(?m)^\s*(?:(\w+)\s+)?"([^"\n]+)"', content):
                        if not imported.startswith(module[1] + '/'):
                            continue
                        package = imported[len(module[1]) + 1:]
                        qualifier = alias or package.rsplit('/', 1)[-1]
                        requested_types.setdefault(package, set()).update(
                            re.findall(r'\b' + re.escape(qualifier) + r'\.(\w+)', content))
                for name in all_files:
                    types = requested_types.get(Path(name).parent.as_posix())
                    if not types or not name.endswith('.go') or is_test(name) or name in source_paths:
                        continue
                    text = Path(name).read_text(encoding='utf-8', errors='replace')
                    if any(re.search(r'\btype\s+' + re.escape(t) + r'\s+interface\s*\{', text) for t in types):
                        source_paths.append(name)
    parents = {str(Path(p).parent) for p in source_paths + test_paths}
    neighbors = [p for p in all_files if any(p.startswith(parent + '/') for parent in parents)][:400]
    config_paths = [p for p in ['pyproject.toml', 'pytest.ini', 'go.mod', 'package.json', 'jest.config.js', 'jest.config.ts', 'tsconfig.json', 'Cargo.toml'] if Path(p).is_file()]
    context = {'repository_root': str(root), 'head_commit': command(['git', 'rev-parse', 'HEAD']).stdout.strip(),
               'source_files': views(source_paths, search_terms=request.get('context_search_terms', [])),
               'test_examples': views(test_paths[:12] if requested_examples else test_paths[:5], 120000 if requested_examples else 95000),
               'available_test_paths': [p for p in all_files if is_test(p)],
               'unavailable_requested_test_examples': [p for p in requested_examples if p not in test_paths],
               'project_config': views(config_paths, 25000), 'neighbor_paths': neighbors,
               'patch_context': diff[:180000], 'patch_context_complete': len(diff) <= 180000,
               'source_paths': source_paths, 'source_search_results': source_search_results}
    if request.get('construction_scope') == 'complete_workspace':
        metadata = json.loads(Path('/payload/upstream/metadata.json').read_text())
        patterns = metadata.get('modifiable_test_patterns', [])
        context['official_mutable_helpers'] = [p for p in all_files
            if any(fnmatch.fnmatch(p, pattern) for pattern in patterns)]
    if request['kind'] == 'milestone':
        context['available_refs'] = command(['git', 'tag', '-l', 'milestone-*']).stdout.splitlines()
        context['stage_diffs'] = {}
        for stage in request.get('stage_chain', []):
            d = command(['git', 'diff', '--stat', stage['start_ref'], stage['end_ref']])
            context['stage_diffs'][stage['id']] = {'stat': d.stdout[:15000], 'returncode': d.returncode}
            p = command(['git', 'diff', '--binary', stage['start_ref'], stage['end_ref']])
            (results / ('stage-' + stage['id'] + '.patch')).write_text(p.stdout, encoding='utf-8')
        context['reference_commits'] = {name: command(['git', 'rev-parse', request[name]]).stdout.strip()
                                        for name in ['start_ref', 'end_ref']}
    write(results / 'context.json', context)


def rust_test_registration(name, old, new, test_files):
    """Allow only additive cfg(test) module declarations pointing at new probes."""
    if Path(name).suffix != '.rs' or not old or not new.endswith(old):
        return False
    prefix = new[:-len(old)]
    declaration = re.compile(r'\s*#\[cfg\(test\)\]\s*'
                             r'(?:#\[path\s*=\s*"(sweflip_[A-Za-z0-9_]+\.rs)"\]\s*)?'
                             r'mod\s+(sweflip_[A-Za-z0-9_]+)\s*;')
    count = 0
    while prefix.strip():
        match = declaration.match(prefix)
        if not match:
            return False
        if match.group(1):
            target = Path(name).parent / match.group(1)
        else:
            parent = Path(name).parent
            if Path(name).name not in {'lib.rs', 'main.rs', 'mod.rs'}:
                parent /= Path(name).stem
            target = parent / (match.group(2) + '.rs')
        target = target.as_posix()
        if target not in test_files or Path(target).exists():
            return False
        prefix = prefix[match.end():]
        count += 1
    return count > 0


def apply_edits(edits, test_edits=False, test_files=()):
    touched = []
    for edit in edits:
        name = edit['path']
        p = safe_path(name)
        registration = (test_edits and not is_test(name)
                        and rust_test_registration(name, edit['old'], edit['new'], test_files))
        if (is_test(name) != test_edits and not registration) or p.name == 'conftest.py':
            raise ValueError('Edit crosses source/test boundary: ' + name)
        old, new = edit['old'], edit['new']
        if not old or not p.is_file():
            raise ValueError('Edits require an existing unique nonempty anchor: ' + name)
        text = p.read_text(encoding='utf-8')
        if text.count(old) != 1:
            raise ValueError('Edit anchor is not unique: ' + name)
        p.write_text(text.replace(old, new, 1), encoding='utf-8')
        touched.append(name)
    return touched


def apply_material(material, state):
    if state == 'round2':
        apply_edits(material.get('reference_edits', []))
        for name, content in material.get('reference_create_files', {}).items():
            p = safe_path(name)
            if is_test(name) or p.exists():
                raise ValueError('Invalid new source file: ' + name)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding='utf-8')
        for name in material.get('reference_delete_files', []):
            p = safe_path(name)
            if is_test(name) or not p.is_file():
                raise ValueError('Invalid source deletion: ' + name)
            p.unlink()
    apply_edits(material.get('test_edits', []), test_edits=True, test_files=material.get('test_files', {}))
    hashes = {}
    for name, content in material['test_files'].items():
        p = safe_path(name)
        if not is_test(name) or p.exists() or p.name == 'conftest.py' or 'flip' not in name.lower():
            raise ValueError('Generated tests must be new, clearly named test files: ' + name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding='utf-8')
        hashes[name] = hashlib.sha256(p.read_bytes()).hexdigest()
    for name in {e['path'] for e in material.get('test_edits', [])}:
        if is_test(name):
            data = safe_path(name).read_bytes()
        else:
            # The additive Rust registration is test material; the surrounding
            # production implementation intentionally differs across states.
            # apply_edits already validates every declaration and its target.
            data = json.dumps([e for e in material['test_edits'] if e['path'] == name],
                              sort_keys=True).encode('utf-8')
        hashes[name] = hashlib.sha256(data).hexdigest()
    return hashes


def run_suite(request, state, group, root, results, material=None):
    original_test_hashes = {}
    original_files = command(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z']).stdout.split('\0')
    for name in original_files:
        if name and is_test(name) and Path(name).suffix in {'.py', '.go', '.rs', '.js', '.jsx', '.ts', '.tsx', '.java'}:
            path = safe_path(name)
            if path.is_file():
                original_test_hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    original_manifest = hashlib.sha256(json.dumps(original_test_hashes, sort_keys=True).encode()).hexdigest()
    write(results / 'original-test-sha256.json', original_test_hashes)
    hashes = apply_material(material, state) if material is not None else {}
    if request.get('contract_revision'):
        from contract_repair import apply
        policy_path = Path('/payload/contract-policy.json')
        policy_bytes = policy_path.read_bytes()
        if hashlib.sha256(policy_bytes).hexdigest() != request['contract_revision']['policy_sha256']:
            raise ValueError('Contract repair policy hash mismatch')
        write(results / 'contract-repair.json', apply(root, json.loads(policy_bytes)))
    if group == 'generated_all':
        selectors = list(dict.fromkeys(selector for name in ['legacy_p2f', 'new_f2p', 'p2p']
                                       for selector in material['groups'][name]['selectors']))
    else:
        selectors = ([] if group == 'default_audit' else request['selected_test_files']
                     if group == 'upstream' else material['groups'][group]['selectors'])
    env = native_env(request)
    started = time.time()
    supplements = {}
    if request['kind'] == 'milestone':
        from milestone_adapter import execute
        if state == 'round2' and request.get('rebuild_argv'):
            rebuild_with_evidence(request, 'reference', 'Reference rebuild failed')
        statuses, returncode, diagnostics = execute(request, selectors, group, results, env,
                                                    native_error_check=native_infrastructure_errors)
    else:
        argv = ['bash', '/payload/upstream/tests/run_script.sh']
        if group != 'default_audit':
            argv.append(','.join(selectors))
        try:
            if request.get('isolate_native_selectors') and selectors and group != 'default_audit':
                # Some public APIs cache process state without exposing a reset
                # contract. Isolate cases instead of referring to private cache
                # variables in generated fixtures. Keep the official runner and
                # parser, and retain every case's real exit status and output.
                runs = [native_command(argv[:-1] + [selector],
                        timeout=request.get('test_timeout', 1800), env=env) for selector in selectors]
                native = subprocess.CompletedProcess(argv, next((r.returncode for r in runs if r.returncode != 0), 0),
                    ''.join(r.stdout for r in runs), ''.join(r.stderr for r in runs))
                write(results / 'selector-processes.json', [
                    {'selector': selector, 'returncode': run.returncode}
                    for selector, run in zip(selectors, runs)])
            else:
                native = native_command(argv, timeout=request.get('test_timeout', 1800), env=env)
        except subprocess.TimeoutExpired as error:
            for name, value in [('stdout.txt', error.stdout), ('stderr.txt', error.stderr)]:
                if isinstance(value, bytes):
                    value = value.decode('utf-8', errors='replace')
                (results / name).write_text(value or '', encoding='utf-8')
            raise
        (results / 'stdout.txt').write_text(native.stdout, encoding='utf-8')
        (results / 'stderr.txt').write_text(native.stderr, encoding='utf-8')
        parser = command(['python3', '/payload/upstream/tests/parser.py', str(results / 'stdout.txt'), str(results / 'stderr.txt'), str(results / 'parsed.json')])
        if parser.returncode or not (results / 'parsed.json').exists():
            raise ValueError('Native parser failed: ' + parser.stderr[-3000:])
        parsed = json.loads((results / 'parsed.json').read_text())
        statuses = {}
        for item in parsed.get('tests', []):
            name, status = item.get('name'), item.get('status')
            if name in statuses and statuses[name] != status:
                statuses[name] = 'ERROR'
            else:
                statuses[name] = status
        runner = Path('/payload/upstream/tests/run_script.sh').read_text()
        if re.search(r'\bgo\s+test\b', runner):
            native_failures = completed_go_failures(native.stdout)
            for name, outcome in native_failures.items():
                if name not in statuses:
                    statuses[name] = outcome
                    supplements[name] = outcome
                elif statuses[name] != outcome:
                    statuses[name] = 'ERROR'
        returncode = native.returncode
        diagnostics = (native.stdout[-12000:] + '\n' + native.stderr[-6000:]) if any(
            s not in {'PASSED', 'SKIPPED'} for s in statuses.values()) or native.returncode else ''
    source_hashes = {}
    output_text = '\n'.join((results / name).read_text(encoding='utf-8', errors='replace')
                            for name in ['stdout.txt', 'stderr.txt'] if (results / name).exists())
    infrastructure_errors = native_infrastructure_errors(output_text)
    if infrastructure_errors:
        statuses['__sweflip_native_build_or_collection_error__'] = 'ERROR'
    if group == 'upstream' and any(s == 'FAILED' for s in statuses.values()):
        paths = []
        # Ginkgo names describe behavior rather than source files. Its
        # failure diagnostics provide the original assertion locations.
        locations = native_assertion_locations(output_text, original_files)
        paths.extend(name for name, _ in locations)
        for node, outcome in statuses.items():
            if outcome != 'FAILED':
                continue
            first = node.split(' | ', 1)[0].split('::', 1)[0]
            if Path(first).is_file():
                paths.append(first)
            pieces = node.split('::')
            if len(pieces) >= 3:
                java = pieces[0] + '/src/test/java/' + pieces[1].replace('.', '/') + '.java'
                if Path(java).is_file(): paths.append(java)
            case = node.split('/')[-1].split('::')[0]
            if re.fullmatch(r'Test\w+', case):
                found = command(['git', 'grep', '-l', '-F', 'func ' + case + '(', '--', '*_test.go'])
                paths.extend(found.stdout.splitlines())
        source_paths=[e['path'] for e in (material or {}).get('reference_edits',[])]
        def source_distance(name):
            parts=Path(name).parts
            return max((sum(a==b for a,b in zip(parts,Path(p).parts)) for p in source_paths),default=0)
        paths=sorted(dict.fromkeys(paths),key=lambda name:-source_distance(name))
        context = views(paths[:10], 65000)
        context['__failed_python_assertions__']=failed_python_test_views(paths,statuses)
        excerpts, excerpt_size, seen = [], 0, set()
        for name, number in locations:
            key = (name, number)
            if key in seen or Path(name).is_absolute() or '..' in Path(name).parts:
                continue
            seen.add(key)
            lines = Path(name).read_text(encoding='utf-8', errors='replace').splitlines()
            first, last = max(0, key[1] - 80), min(len(lines), key[1] + 30)
            snippet = '\n'.join(f'{i + 1}: {lines[i]}' for i in range(first, last))
            if excerpt_size + len(snippet) > 65000:
                break
            excerpts.append({'path': name, 'assertion_line': key[1], 'content': snippet})
            excerpt_size += len(snippet)
        context['__assertion_excerpts__'] = excerpts
        write(results / 'failed-test-context.json', context)
    paths = set(request.get('source_paths', []))
    if material:
        paths.update(e['path'] for e in material.get('reference_edits', []))
        paths.update(material.get('reference_create_files', {}))
        paths.update(material.get('reference_delete_files', []))
    for name in sorted(paths):
        p = safe_path(name)
        source_hashes[name] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
    official_excluded_errors={}
    official_filter_path=Path('/payload/upstream/original-official-filter-provenance.json')
    if group=='upstream' and request.get('construction_scope')=='complete_workspace' and official_filter_path.is_file():
        provenance=json.loads(official_filter_path.read_text(encoding='utf-8'))
        excluded=set(provenance['excluded_ids'])
        official_excluded_errors={'protocol':'pinned-original-official-filter-provenance-v1',
            'provenance_sha256':hashlib.sha256(official_filter_path.read_bytes()).hexdigest(),
            'ids':sorted(name for name,status in statuses.items()if status=='ERROR'and name in excluded),
            'note':'Raw ERROR retained. Only pinned pre-existing official unconditional exclusions; build/collection signatures remain fatal and every effective original ID is checked separately.'}
    write(results / 'result.json', {'ok': True, 'state': state, 'group': group, 'statuses': statuses,
          'official_excluded_errors':official_excluded_errors,
          'native_returncode': returncode, 'elapsed_seconds': round(time.time() - started, 2),
          'test_sha256': hashes, 'source_sha256': source_hashes, 'selectors': selectors,
          'head_commit': command(['git', 'rev-parse', 'HEAD']).stdout.strip(),
          'native_infrastructure_errors': infrastructure_errors,
          'trusted_go_failure_supplement': supplements,
          'original_test_manifest_sha256': original_manifest, 'original_test_file_count': len(original_test_hashes),
          'diagnostics': diagnostics})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'test', 'grade'])
    parser.add_argument('--state', default='round1', choices=['base', 'round1', 'round2'])
    parser.add_argument('--group', default='upstream')
    args = parser.parse_args()
    results = Path(os.environ.get('SWEFLIP_RESULTS', '/results'))
    results.mkdir(parents=True, exist_ok=True)
    request = json.loads(Path('/payload/request.json').read_text())
    if args.action == 'prepare' and request.get('construction_scope') == 'complete_workspace':
        request['_prepare_only'] = True
    try:
        if request.get('runtime_compatibility'):
            from runtime_compat import ensure
            write(results / 'runtime-compatibility.json',
                  ensure(request['runtime_compatibility'], native_env(request)))
        root = initialize(request, args.state)
        material_path = Path('/payload/material.json')
        if material_path.exists() and args.action != 'prepare':
            # Versioned evaluator-only additions complete defective original
            # mock protocols. Existing tests and production files are immutable.
            fixture_material = json.loads(material_path.read_text())
            # Repair fixture injection only; all original behavioral assertions
            # must remain byte-for-byte equivalent as Python AST nodes.
            for edit in fixture_material.get('fixture_setup_edits', []):
                import ast
                path = safe_path(edit['path'])
                if not is_test(edit['path']) or path.suffix != '.py':
                    raise ValueError('Invalid fixture setup correction')
                before = path.read_text(encoding='utf-8')
                if before.count(edit['old']) != 1:
                    raise ValueError('Fixture setup anchor mismatch')
                after = before.replace(edit['old'], edit['new'], 1)
                def assertion_nodes(text):
                    return [ast.dump(n, include_attributes=False) for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Assert)]
                if assertion_nodes(before) != assertion_nodes(after):
                    raise ValueError('Fixture correction changes an original assertion')
                path.write_text(after, encoding='utf-8')
            overlays = fixture_material.get('fixture_protocol_files', {})
            for name, content in overlays.items():
                path = safe_path(name)
                if not is_test(name) or 'sweflip_fixture_protocol' not in path.name or path.exists():
                    raise ValueError('Invalid fixture protocol addition: ' + name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding='utf-8')
        if args.action == 'prepare':
            prepare(request, root, results)
        elif args.action == 'grade':
            material = json.loads(Path('/payload/material.json').read_text())
            apply_material(material, args.state)
            if request.get('rebuild_argv'):
                rebuild_with_evidence(request, 'grading', 'Grading rebuild failed')
            installed = {**material, 'reference_edits': [], 'reference_create_files': {},
                         'reference_delete_files': [], 'test_files': {}, 'test_edits': []}
            groups = {}
            for group in ['new_f2p', 'p2p', 'upstream']:
                folder = results / group
                folder.mkdir(exist_ok=True)
                run_suite(request, 'round1', group, root, folder, installed if group != 'upstream' else None)
                groups[group] = json.loads((folder / 'result.json').read_text())
            failed = grading_failures(groups, {
                'new_f2p': [t['id'] for t in material['groups']['new_f2p']['tests']],
                'p2p': [t['id'] for t in material['groups']['p2p']['tests']],
                'upstream': request['graded_original_tests']})
            write(results / 'result.json', {'ok': True, 'reward': int(not failed), 'failures': failed,
                                           'groups': groups})
        else:
            path = Path('/payload/material.json')
            material = json.loads(path.read_text()) if args.group != 'upstream' else None
            if args.group == 'upstream' and args.state == 'round2':
                full = json.loads(path.read_text())
                # Apply only the reference code edits, preserving the upstream tests.
                apply_edits(full.get('reference_edits', []))
                for name, content in full.get('reference_create_files', {}).items():
                    p = safe_path(name)
                    if is_test(name) or p.exists(): raise ValueError('Invalid new source')
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(content, encoding='utf-8')
                for name in full.get('reference_delete_files', []):
                    p = safe_path(name)
                    if is_test(name): raise ValueError('Invalid deletion')
                    p.unlink()
            run_suite(request, args.state, args.group, root, results, material)
    except Exception as error:
        write(results / 'result.json', {'ok': False, 'error': str(error), 'traceback': traceback.format_exc()[-6000:]})
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
