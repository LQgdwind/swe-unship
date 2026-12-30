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


def safe(name):
    p = Path('/app') / name
    if Path(name).is_absolute() or '..' in Path(name).parts or not p.resolve().is_relative_to(Path('/app').resolve()):
        raise ValueError('Unsafe material path: ' + name)
    return p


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
            statuses[node] = 'FAILED' if when == 'call' else 'ERROR'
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
    if args.state == 'round2':
        apply_reference(material)
    if material.get('test_edits'):
        raise ValueError('E2E adapter requires standalone probes, no original test edits')
    if args.group != 'upstream':
        for name, body in material['test_files'].items():
            p = safe(name)
            if p.exists() or 'flip' not in p.name or p.name == 'conftest.py' or not p.name.startswith('test_'):
                raise ValueError('Invalid generated test path: ' + name)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
            hashes[name] = sha(p)
    source_paths = set(request.get('source_paths', [])) | {e['path'] for e in material.get('reference_edits', [])}
    source_paths |= set(material.get('reference_create_files', {})) | set(material.get('reference_delete_files', []))
    source_hashes = {name: sha(safe(name)) if safe(name).is_file() else None for name in sorted(source_paths)}
    capture = results / 'capture.json'
    env = dict(os.environ, SWEFLIP_CAPTURE=str(capture), PYTHONPATH='/payload:' + os.environ.get('PYTHONPATH', ''))
    env['PYTEST_ADDOPTS'] = '-p capture_plugin ' + os.environ.get('PYTEST_ADDOPTS', '')
    start = time.time()
    if args.group == 'upstream':
        argv = ['bash', '/tests/test.sh']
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
            setup_argv=['bash','/tests/test.sh']
        with (results / 'setup.stdout.txt').open('w') as out, (results / 'setup.stderr.txt').open('w') as err:
            setup = subprocess.run(setup_argv, env=setup_env, stdout=out, stderr=err,
                                   timeout=request.get('test_timeout', 900))
        if setup.returncode and not request.get('trial_probe_setup_follow_official_driver', False):
            raise RuntimeError('Offline candidate setup failed: ' + (results / 'setup.stderr.txt').read_text()[-4000:])
        env['PYTHONPATH'] = '/payload/probe-libs:' + env['PYTHONPATH']
        env['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'
        argv = [sys.executable, '-m', 'pytest', '-c', '/payload/pytest.ini', '--noconftest', '--rootdir=/app', '-v', '-rA', *selectors]
    with (results / 'stdout.txt').open('w') as out, (results / 'stderr.txt').open('w') as err:
        remaining = max(1, request.get('test_timeout', 900) - (time.time() - start))
        run = subprocess.run(argv, env=env, stdout=out, stderr=err, timeout=remaining)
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
               for name, value in original_hashes.items()):
            infra.append('Original hidden test source changed during native execution')
        examples, omitted_tests = test_evidence()
        save(results / 'failed-test-context.json', examples)
        save(results / 'omitted-test-context.json', omitted_tests)
    save(results / 'result.json', dict(ok=True, state=args.state, group=args.group, statuses=statuses,
        test_sha256=hashes, source_sha256=source_hashes, selectors=selectors,
        original_test_manifest_sha256=original_manifest, original_test_file_count=len(original_hashes),
        native_returncode=run.returncode, native_infrastructure_errors=infra,
        elapsed_seconds=round(time.time() - start, 2)))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        Path('/results').mkdir(exist_ok=True)
        save('/results/result.json', dict(ok=False, statuses={}, error=str(error), traceback=traceback.format_exc()))
        raise
