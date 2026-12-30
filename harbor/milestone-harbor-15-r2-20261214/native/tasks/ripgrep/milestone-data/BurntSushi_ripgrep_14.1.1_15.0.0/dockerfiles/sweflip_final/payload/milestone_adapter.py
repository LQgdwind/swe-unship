"""Trusted native invocations backed by SWE-Milestone's frozen report parsers."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
sys.path.insert(0, '/payload/upstream')
from harness.test_runner.core.report_parser import parse_test_report, parse_maven_report, parse_ginkgo_report
try:
    from scoring_identity import canonical
except ImportError:
    canonical = lambda node, framework: node


def completed_benchmarks(text):
    """Recover split benchmark timing lines misattributed by Go's JSON stream.

    Require a real timing record AND a successful package terminal event.
    Names/aggregate summaries alone never establish a pass.
    """
    output, terminal = {}, {}
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, TypeError):
            continue
        package = event.get('Package')
        if not package:
            continue
        if event.get('Action') == 'output':
            output.setdefault(package, []).append(event.get('Output', ''))
        if not event.get('Test') and event.get('Action') in {'pass', 'fail', 'skip'}:
            terminal[package] = event['Action']
    found = {}
    for package, fragments in output.items():
        if terminal.get(package) != 'pass':
            continue
        for match in re.finditer(r'^\s*(Benchmark\S+)-\d+\s+\d+\s+[\d.]+\s+ns/op(?:[^\n]*)$', ''.join(fragments), re.M):
            found[package + '/' + match.group(1)] = 'PASSED'
    return found


def native_plan_command(argv, results, label, timeout, env, cwd, merge=False):
    """Retain live native logs and wait for the process, not daemon pipes."""
    out_path = results / (label + '-process.stdout.log')
    err_path = results / (label + '-process.stderr.log')
    with out_path.open('wb') as out, err_path.open('wb') as err:
        try:
            process = subprocess.run(argv, stdout=out,
                                     stderr=out if merge else err,
                                     timeout=timeout, env=env, cwd=cwd)
        except subprocess.TimeoutExpired as error:
            out.flush()
            err.flush()
            error.stdout = out_path.read_text(encoding='utf-8', errors='replace')
            error.stderr = err_path.read_text(encoding='utf-8', errors='replace')
            raise
    process.stdout = out_path.read_text(encoding='utf-8', errors='replace')
    process.stderr = err_path.read_text(encoding='utf-8', errors='replace')
    return process


def maven_transport_settings():
    """Keep inherited Maven settings while configuring optional artifact proxy only."""
    from urllib.parse import urlparse
    original = Path.home() / '.m2/settings.xml'
    tree = ET.parse(original) if original.is_file() else ET.ElementTree(ET.Element('settings'))
    root = tree.getroot()
    namespace = root.tag.partition('}')[0] + '}' if root.tag.startswith('{') else ''
    proxy_url = (os.environ.get('SWEFLIP_EVAL_HTTP_PROXY') or os.environ.get('https_proxy')
                 or os.environ.get('HTTPS_PROXY') or os.environ.get('http_proxy')
                 or os.environ.get('HTTP_PROXY') or '').strip()
    parsed = urlparse(proxy_url) if proxy_url else None
    if parsed and parsed.hostname:
        proxies = root.find(namespace + 'proxies')
        if proxies is None:
            proxies = ET.SubElement(root, namespace + 'proxies')
        for protocol in ['http', 'https']:
            # An explicitly inherited active proxy takes precedence for its protocol.
            if any(p.findtext(namespace + 'active', 'true') == 'true'
                   and p.findtext(namespace + 'protocol', 'http') == protocol for p in proxies):
                continue
            proxy = ET.SubElement(proxies, namespace + 'proxy')
            for key, value in {'id': 'sweflip-' + protocol, 'active': 'true', 'protocol': protocol,
                               'host': parsed.hostname, 'port': str(parsed.port or (443 if parsed.scheme == 'https' else 80)),
                               'nonProxyHosts': 'localhost|127.*|[::1]|10.*|172.16.*|192.168.*|*.svc|*.cluster.local'}.items():
                ET.SubElement(proxy, namespace + key).text = value
    handle = tempfile.NamedTemporaryFile(prefix='sweflip-maven-', suffix='.xml', delete=False)
    with handle:
        tree.write(handle, encoding='utf-8', xml_declaration=True)
    # This container-local file can contain inherited server settings. It is
    # never included in result artifacts or printed into diagnostics.
    return Path(handle.name)


def execute(request, selectors, group, results, env, native_error_check=None):
    reports, stdout, stderr = [], [], []
    codes = []
    workdir = Path.cwd()
    if request.get('original_java_formatting') == 'dubbo-spotless-v1':
        check = native_plan_command(
            ['mvn', '-o', 'spotless:check', '-Dspotless.check.skip=false'],
            results, 'mandatory-spotless-check', 1800, env, workdir)
        (results / 'mandatory-spotless-check.json').write_text(json.dumps({
            'returncode': check.returncode, 'passed': check.returncode == 0,
            'purpose': 'Original SRS formatting obligation; never skipped by native test profiles'}, indent=2))
        if check.returncode:
            raise ValueError('Mandatory original Spotless check failed before native tests')
    if group != 'upstream' and request.get('generated_workdir'):
        prefix = request['generated_workdir'].strip('/')
        if prefix != 'ui':
            raise ValueError('Unsupported generated test working directory')
        workdir /= prefix
        selectors = [s[len(prefix) + 1:] if s.startswith(prefix + '/') else s for s in selectors]
    maven_settings = (maven_transport_settings() if request.get('generated_framework') == 'maven'
                      or any(c.get('framework') == 'maven' for c in request.get('native_configs', [])) else None)
    if group == 'upstream':
        plans = []
        for index, cfg in enumerate(request['native_configs']):
            report = results / ('native-' + str(index) + '.json')
            template = cfg['test_cmd']
            workers = request.get('workers', 16)
            shell = template.format(workers=workers, timeout=180, output_file=report.name)
            shell = shell.replace('/output/' + report.name, str(report))
            shell = re.sub(r'(?<=-n )16\b', str(workers), shell)
            if cfg['framework'] == 'maven':
                shell = re.sub(r'\bmvn\s+', 'mvn -s ' + str(maven_settings) + ' ', shell, count=1)
            if cfg['framework'] == 'vitest':
                # Host CPU discovery ignores Docker CPU quotas in Vitest 3.
                # Bound only concurrency; keep every original test and assertion.
                shell += ' --maxWorkers=4 --minWorkers=1'
            if cfg['framework'] == 'jest' and request.get('native_jest_run_in_band'):
                shell = re.sub(r'--maxWorkers(?:=|\s+)\S+', '', shell)
                shell += ' --runInBand'
            if cfg['framework'] == 'jest' and 'native_jest_required_files' in request:
                required = request['native_jest_required_files']
                if not required or any(not isinstance(p, str) or not p or p.startswith('-')
                                       or Path(p).is_absolute() or '..' in Path(p).parts for p in required):
                    raise ValueError('Invalid frozen Jest obligation file selection')
                shell += ' --runTestsByPath ' + shlex.join(required)
                (results / 'native-selection.json').write_text(json.dumps({
                    'files': required, 'provenance': request.get('native_selection_provenance', {})
                }, indent=2), encoding='utf-8')
            plans.append((['bash', '-o', 'pipefail', '-c', shell], cfg['framework'], report))
    else:
        framework = request['generated_framework']
        report = results / 'native-generated.json'
        plans = []
        if framework == 'pytest':
            plans = [(['python', '-m', 'pytest', '-v', '-n', '4', '--timeout=180', '--json-report',
                       '--json-report-file=' + str(report), *selectors], framework, report)]
        elif framework == 'jest':
            concurrency = '--runInBand' if request.get('native_jest_run_in_band') else '--maxWorkers=4'
            plans = [(['./node_modules/.bin/jest', '--json', '--outputFile=' + str(report), concurrency,
                       '--testTimeout=180000', '--runTestsByPath', *selectors], framework, report)]
        elif framework == 'vitest':
            plans = [(['./node_modules/.bin/vitest', 'run', '--reporter=json', '--outputFile=' + str(report),
                       '--maxWorkers=4', '--minWorkers=1',
                       *selectors], framework, report)]
        elif framework == 'playwright':
            plans = [(['./node_modules/.bin/playwright', 'test', '--reporter=json', '--workers=4', *selectors], framework, report)]
        elif framework == 'go_test':
            # Each selector is ./package::TestName; names are anchored, not shell code.
            packages = {}
            for selector in selectors:
                package, case = selector.split('::', 1)
                if not package.startswith('./') or not re.fullmatch(r'Test[A-Za-z0-9_]+', case):
                    raise ValueError('Go selector must be ./package::TestName')
                packages.setdefault(package, []).append(case)
            for i, (package, cases) in enumerate(packages.items()):
                path = results / f'native-generated-{i}.jsonl'
                plans.append((['go', 'test', '-json', '-count=1', '-tags', 'netgo', '-timeout', '600s',
                               '-parallel', '4', '-run', '^(' + '|'.join(cases) + ')$', package], framework, path))
        elif framework == 'cargo':
            for i, selector in enumerate(selectors):
                # A Rust selector is package::filter; use unique sweflip test function names.
                package, case = selector.split('::', 1)
                if not re.fullmatch(r'[\w-]+', package) or not re.fullmatch(r'[\w:]+', case):
                    raise ValueError('Cargo selector must be package::test_filter')
                path = results / f'native-generated-{i}.log'
                argv = ['cargo', 'test', '-p', package]
                features = request.get('cargo_package_features', {}).get(package)
                if features:
                    argv += ['--features', features]
                argv += [case, '--', '--test-threads=4']
                plans.append((argv, framework, path))
        elif framework == 'maven':
            if not all(re.fullmatch(r'[\w.$#]+', s) for s in selectors):
                raise ValueError('Maven selectors must be TestClass#method')
            plans = [(['mvn', '-s', str(maven_settings), 'test', '-Dtest=' + ','.join(selectors), '-DfailIfNoTests=false',
                       '-Dsurefire.failIfNoSpecifiedTests=false', '-Pskip-spotless', '-Dcheckstyle.skip=true',
                       '-Drat.skip=true'], framework, report)]
        else:
            raise ValueError('Unknown generated native framework: ' + framework)
    statuses = {}
    identity_observations = {}
    playwright_env = None
    for argv, framework, report in plans:
        plan_env = env
        if framework == 'playwright':
            if playwright_env is None:
                try:
                    from runtime_compat import element_playwright_expect_env
                except ImportError:
                    from .runtime_compat import element_playwright_expect_env
                playwright_env = element_playwright_expect_env(request, env, results, workdir)
            plan_env = playwright_env
        if framework == 'maven':
            # Baked/stale Surefire results must never satisfy a failed fresh build.
            for stale in Path.cwd().glob('**/target/surefire-reports/TEST-*.xml'):
                stale.unlink()
        try:
            # Cargo writes suite headers to stderr and named outcomes to
            # stdout. Its official parser needs their real interleaving.
            process = native_plan_command(
                argv, results, report.stem, request.get('test_timeout', 3600),
                plan_env, workdir, merge=framework == 'cargo')
        except subprocess.TimeoutExpired as error:
            def decoded(value):
                return value.decode('utf-8', errors='replace') if isinstance(value, bytes) else (value or '')
            (results / 'stdout.txt').write_text('\n'.join(stdout) + decoded(error.stdout), encoding='utf-8')
            (results / 'stderr.txt').write_text('\n'.join(stderr) + decoded(error.stderr), encoding='utf-8')
            raise
        stdout.append(process.stdout or '')
        stderr.append(process.stderr or '')
        codes.append(process.returncode)
        (results / 'stdout.txt').write_text('\n'.join(stdout), encoding='utf-8')
        (results / 'stderr.txt').write_text('\n'.join(stderr), encoding='utf-8')
        if framework in {'go_test', 'cargo', 'maven'}:
            report.write_text((process.stdout or '') + '\n' + (process.stderr or ''), encoding='utf-8')
        if framework == 'playwright' and group != 'upstream':
            report.write_text(process.stdout, encoding='utf-8')
        if not report.exists():
            raise ValueError('Native report missing: ' + framework + ' (exit ' + str(process.returncode)
                             + '): ' + (process.stdout or '')[-2500:] + (process.stderr or '')[-2500:])
        if framework == 'maven':
            parsed = parse_maven_report(report, surefire_path=Path.cwd())
        elif framework == 'ginkgo':
            module = next((line.split()[1] for line in Path('go.mod').read_text().splitlines()
                           if line.startswith('module ')), '')
            parsed = parse_ginkgo_report(report, go_module=module)
        else:
            parsed = parse_test_report(report, framework)
        reports.append(report.name)
        def observe(node, outcome):
            seen = identity_observations.setdefault(node, set())
            seen.add(outcome)
            # Duplicate native IDs across suites are an identity ambiguity,
            # not an observed build/collection/runtime error. Never turn an
            # ambiguity into a pass, failure, or benchmark transition.
            statuses[node] = 'ERROR' if 'ERROR' in seen else (
                next(iter(seen)) if len(seen) == 1 else 'AMBIGUOUS')
        for test in parsed.get('tests', []):
            observe(test['nodeid'], test['outcome'].upper())
        if framework == 'go_test':
            for node, outcome in completed_benchmarks(report.read_text(encoding='utf-8')).items():
                statuses.setdefault(node, outcome)
        logical = {}
        for test in parsed.get('tests', []):
            logical.setdefault(canonical(test['nodeid'], framework), []).append(test['outcome'].upper())
        for node, outcomes in logical.items():
            # A canonical alias can have multiple concrete native test IDs.
            # Preserve its full outcome set instead of silently selecting one.
            for observed in outcomes:
                observe(node, observed)
        # Zero test reports never count as successful execution.
        if not parsed.get('tests'):
            diagnostic = ((process.stdout or '') + '\n' + (process.stderr or ''))[-6000:]
            raise ValueError('Native parser found zero tests: ' + framework + ': ' + diagnostic)
        if native_error_check and native_error_check((process.stdout or '') + '\n' + (process.stderr or '')):
            # An unloadable suite already invalidates this execution. Do not
            # spend hours on later e2e plans or imply they were measured.
            (results / 'native-abort.json').write_text(json.dumps({
                'reason': 'Native build/collection error; remaining plans not executed',
                'completed_reports': reports,
                'not_run_reports': [p.name for _, _, p in plans[len(reports):]],
            }, indent=2), encoding='utf-8')
            break
    alias_observations = []
    if group == 'upstream':
        for alias in request.get('original_test_identity_aliases', []):
            old, current = alias['original_id'], alias['current_id']
            if current in statuses:
                observe(old, statuses[current])
                alias_observations.append({**alias, 'observed_status': statuses[current]})
    (results / 'original-test-identity-observations.json').write_text(json.dumps(alias_observations, indent=2), encoding='utf-8')
    (results / 'stdout.txt').write_text('\n'.join(stdout), encoding='utf-8')
    (results / 'stderr.txt').write_text('\n'.join(stderr), encoding='utf-8')
    (results / 'native-identity-collisions.json').write_text(json.dumps({
        node: sorted(outcomes) for node, outcomes in identity_observations.items()
        if len(outcomes) > 1}, indent=2), encoding='utf-8')
    (results / 'parsed.json').write_text(json.dumps({'tests': [{'name': n, 'status': s} for n, s in statuses.items()],
                                                    'native_reports': reports}), encoding='utf-8')
    return statuses, max(codes), '\n'.join(stdout)[-12000:] + '\n' + '\n'.join(stderr)[-6000:]
