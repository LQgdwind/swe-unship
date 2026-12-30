"""Scoped container runtime fixes; benchmark source and tests stay untouched."""
import doctest
import hashlib
from importlib.metadata import version, PackageNotFoundError
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


ELEMENT_PLAYWRIGHT_NOBLE = 'mcr.microsoft.com/playwright@sha256:146d046a8d79a1b3a87596c4457b0b1c47f811bf4fc2cc1b99e873ae7f1cbbbd'
ELEMENT_AXE_SHA256 = '0d9b2cf938de5e24d38ed8418e6d8c27a71ac2de6b2ef7dff098b2b9b2b96c13'
SUBDAG_GO_VERSION = '1.21.13'
SUBDAG_GO_SHA256 = '502fc16d5910562461e6a6631fb6377de2322aad7304bf2bcd23500ba9dab4a7'
CYTHON_WHEEL = 'Cython-3.0.12-cp311-cp311-manylinux_2_17_x86_64.manylinux2014_x86_64.whl'
CYTHON_WHEEL_SHA256 = '563de1728c8e48869d2380a1b76bbc1b1b1d01aba948480d68c1d05e52d20c92'


def validate_element_expect_descriptor(descriptor):
    review = descriptor.get('independent_review', {})
    if (descriptor.get('protocol') != 'element-locked-axe-v1'
            or descriptor.get('package_version') != '1.1.5'
            or descriptor.get('matcher_sha256') != ELEMENT_AXE_SHA256
            or review.get('approved') is not True or not review.get('artifact')
            or not re.fullmatch(r'[0-9a-f]{64}', review.get('sha256', ''))):
        raise ValueError('Unapproved or unrecognized original Element expect integration')


def element_playwright_expect_env(request, env, results, cwd):
    """Register only the locked official axe matcher; calibrate outside the repo.

    Called only for Playwright plans, after dependency installation. The original
    fixture keeps its checkA11y and screenshot extensions and all assertions.
    """
    descriptor = request.get('original_runtime_expect_integration')
    if descriptor is None:
        return env
    if (request.get('kind') != 'milestone'
            or request.get('construction_scope') != 'complete_workspace'
            or request.get('runtime_compatibility') != 'element-playwright-1.51.1'):
        raise ValueError('Original Element expect integration used outside its scope')
    validate_element_expect_descriptor(descriptor)
    results, cwd = Path(results).resolve(), Path(cwd).resolve()
    shim = results / 'original-accessibility-expect.cjs'
    shim.write_text('''const fs = require("node:fs");
const crypto = require("node:crypto");
const root = ROOT;
const apiPath = require.resolve("@playwright/test", { paths: [root] });
const original = require(apiPath);
const matcherPath = require.resolve("@element-hq/element-web-playwright-common/lib/expect/axe.js", { paths: [root] });
if (crypto.createHash("sha256").update(fs.readFileSync(matcherPath)).digest("hex") !== DIGEST) {
    throw new Error("Unrecognized original locked accessibility matcher");
}
const extended = require(matcherPath).expect;
if (typeof extended !== "function" || typeof extended.extend !== "function") {
    throw new Error("Invalid official accessibility expect export");
}
require.cache[apiPath].exports = { ...original, expect: extended };
'''.replace('ROOT', json.dumps(str(cwd))).replace('DIGEST', json.dumps(ELEMENT_AXE_SHA256)), encoding='utf-8')
    test = results / 'runtime-matcher-calibration.spec.cjs'
    test.write_text('const { test, expect } = require(' + json.dumps(str(cwd / 'node_modules/@playwright/test')) + ''');
test("official matcher accepts an actual empty violation result", async () => {
    await expect({ analyze: async () => ({ violations: [] }) }).toHaveNoViolations();
});
test("official matcher rejects a nonempty violation result", async () => {
    await expect(expect({ analyze: async () => ({ violations: [{ id: "intentional-runtime-calibration" }] }) }).toHaveNoViolations()).rejects.toThrow();
});
''', encoding='utf-8')
    config = results / 'runtime-matcher-calibration.config.cjs'
    config.write_text('module.exports = ' + json.dumps({'testDir': str(results),
        'testMatch': test.name, 'workers': 1, 'retries': 0,
        'outputDir': str(results / 'runtime-matcher-calibration-artifacts')}) + ';\n', encoding='utf-8')
    scoped = dict(env)
    scoped['NODE_OPTIONS'] = (scoped.get('NODE_OPTIONS', '') + ' --require=' + str(shim)).strip()
    process = subprocess.run([str(cwd / 'node_modules/.bin/playwright'), 'test',
        '--config=' + str(config), '--reporter=json'], capture_output=True, text=True,
        env=scoped, cwd=cwd, timeout=120)
    (results / 'runtime-matcher-calibration.json').write_text(process.stdout, encoding='utf-8')
    (results / 'runtime-matcher-calibration.stderr.log').write_text(process.stderr, encoding='utf-8')
    if process.returncode:
        raise ValueError('Original accessibility matcher calibration failed: ' + process.stderr[-2000:])
    report = json.loads(process.stdout)
    specs = []
    def collect(suite):
        specs.extend(suite.get('specs', []))
        for child in suite.get('suites', []):
            collect(child)
    collect(report)
    expected = {'official matcher accepts an actual empty violation result',
                'official matcher rejects a nonempty violation result'}
    if (report.get('errors') or len(specs) != 2
            or {s.get('title') for s in specs} != expected
            or any(len(s.get('tests', [])) != 1 for s in specs)):
        raise ValueError('Original accessibility matcher calibration report incomplete')
    for spec in specs:
        case = spec['tests'][0]
        observations = case.get('results', [])
        if (case.get('expectedStatus') != 'passed' or case.get('status') != 'expected'
                or len(observations) != 1 or observations[0].get('status') != 'passed'):
            raise ValueError('Original accessibility matcher calibration did not pass both controls')
    (results / 'original-runtime-expect-receipt.json').write_text(json.dumps({
        'descriptor': descriptor, 'shim_sha256': hashlib.sha256(shim.read_bytes()).hexdigest(),
        'calibration': 'Two actual Playwright controls passed, including rejection of violations',
        'scope': 'Playwright process only; frozen source, fixture and assertions unchanged'}, indent=2), encoding='utf-8')
    return scoped


def element_runtime_dockerfile(source_image):
    """Match the frozen Ubuntu 24.04 E2E runner without changing source blobs."""
    if not source_image or any(c.isspace() for c in source_image):
        raise ValueError('Invalid source image identity')
    return ('FROM ' + source_image + ' AS sweflip-original-source\n'
            'FROM ' + ELEMENT_PLAYWRIGHT_NOBLE + '\n'
            'COPY --from=sweflip-original-source /testbed /testbed\n'
            'RUN mkdir -p /root/.cache && ln -s /ms-playwright /root/.cache/ms-playwright\n'
            'WORKDIR /testbed\n')


def backport_doctest(path):
    """Backport CPython 3.14's missing-__code__ line-number handling."""
    path = Path(path)
    text = path.read_text(encoding='utf-8')
    old = '            obj = inspect.unwrap(obj).__code__'
    new = ('            obj = inspect.unwrap(obj)\n'
           '            try:\n'
           '                obj = obj.__code__\n'
           '            except AttributeError:\n'
           '                return None')
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    if old in text:
        if text.count(old) != 1:
            raise ValueError('Ambiguous standard-library doctest compatibility anchor')
        path.write_text(text.replace(old, new, 1), encoding='utf-8')
    elif 'obj = inspect.unwrap(obj)' not in text or 'except AttributeError:' not in text:
        raise ValueError('Unrecognized standard-library doctest implementation')
    return {'path': str(path), 'before_sha256': before,
            'after_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'scope': 'DocTestFinder docstring source-line discovery only; examples and assertions unchanged'}


def ensure(profile, env=None):
    if profile == 'subdag-go-1.21.13':
        if sys.platform != 'linux':
            raise RuntimeError('Scoped Go bootstrap is for Linux evaluator containers only')
        binary = Path('/usr/local/go/bin/go')
        expected = 'go version go' + SUBDAG_GO_VERSION + ' linux/amd64'
        install_env = dict(env or os.environ, GOROOT='/usr/local/go', GOTOOLCHAIN='local')
        probe = subprocess.run([str(binary), 'version'], capture_output=True, text=True,
                               env=install_env, timeout=30) if binary.is_file() else None
        installed = probe is not None and probe.returncode == 0 and probe.stdout.strip() == expected
        if not installed:
            import tempfile
            with tempfile.TemporaryDirectory(prefix='sweflip-go-') as directory:
                archive = Path(directory) / ('go' + SUBDAG_GO_VERSION + '.linux-amd64.tar.gz')
                url = 'https://go.dev/dl/' + archive.name
                fetched = subprocess.run(['curl', '--fail', '--location', '--http1.1',
                    '--silent', '--show-error', '--retry', '3', '--retry-all-errors',
                    '--connect-timeout', '30', '--max-time', '600', url, '-o', str(archive)],
                    capture_output=True, text=True, env=install_env, timeout=2500)
                if fetched.returncode:
                    raise RuntimeError('Scoped Go download failed: ' + fetched.stderr[-2000:])
                with archive.open('rb') as stream:
                    digest = hashlib.sha256()
                    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                        digest.update(chunk)
                    checksum = digest.hexdigest()
                if checksum != SUBDAG_GO_SHA256:
                    raise ValueError('Official Go archive checksum mismatch')
                destination = Path('/usr/local/go')
                backup = Path('/usr/local/go.sweflip-before-1.21.13')
                if destination.is_symlink() or backup.exists():
                    raise ValueError('Unexpected existing Go bootstrap destination')
                if destination.exists():
                    destination.rename(backup)
                subprocess.run(['tar', '-xzf', str(archive), '-C', '/usr/local'], check=True, timeout=120)
        for target_env in [os.environ, env] if env is not None else [os.environ]:
            target_env['GOROOT'] = '/usr/local/go'
            target_env['GOTOOLCHAIN'] = 'local'
            target_env['PATH'] = '/usr/local/go/bin:' + target_env.get('PATH', '')
        probe = subprocess.run([str(binary), 'version'], capture_output=True, text=True,
                               env=dict(os.environ), timeout=30)
        if probe.returncode or probe.stdout.strip() != expected:
            raise ValueError('Scoped original Go compiler version mismatch')
        return {'profile': profile, 'version': SUBDAG_GO_VERSION, 'already_installed': installed,
                'archive_sha256': SUBDAG_GO_SHA256, 'resolved': probe.stdout.strip(),
                'scope': 'M017 original dependency toolchain only; repository source and assertions unchanged'}
    if profile == 'element-playwright-1.51.1':
        browser_root = Path('/root/.cache/ms-playwright')
        executables = {'chromium': browser_root / 'chromium-1161/chrome-linux/chrome',
                       'firefox': browser_root / 'firefox-1475/firefox/firefox',
                       'webkit': browser_root / 'webkit-2140/pw_run.sh'}
        missing = [name for name, path in executables.items() if not path.is_file()]
        if missing:
            raise RuntimeError('Required original Playwright 1.51.1 browsers missing: ' + ', '.join(missing))
        os_release = Path('/etc/os-release').read_text()
        if not re.search(r'^ID=ubuntu$', os_release, re.M) or not re.search(
                r'^VERSION_ID="?24\.04"?$', os_release, re.M):
            raise RuntimeError('Frozen Element screenshots require the upstream Ubuntu 24.04 runtime')
        return {'profile': profile, 'playwright_version': '1.51.1',
                'os_release': os_release, 'runtime_base': ELEMENT_PLAYWRIGHT_NOBLE,
                'build_environment': {'CI_PACKAGE': 'true'},
                'executables': {name: str(path) for name, path in executables.items()},
                'scope': 'Original browsers and frozen upstream E2E workflow build environment; source/tests/assertions unchanged'}
    if profile == 'nushell-rust-1.88':
        # The complete original DAG explicitly upgrades the compiler to 1.88.0;
        # its runtime carrier image still ships 1.86.0. Keep this repo-scoped.
        pinned = '1.88.0'
        probe = subprocess.run(['rustup', 'run', pinned, 'rustc', '-Vv'],
                               capture_output=True, text=True, env=env, timeout=30)
        installed = probe.returncode == 0
        if not installed:
            # The carrier's reqwest backend times out through the cluster
            # proxy although the official distribution is reachable by curl.
            # Keep the official server and Rustup's checksum verification.
            install_env = dict(env or os.environ, RUSTUP_USE_CURL='1')
            # Tests intentionally disable HTTP proxies for local test servers.
            # Compiler setup still needs the same approved transport as Cargo.
            if install_env.get('CARGO_HTTP_PROXY'):
                for name in ['http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY']:
                    install_env[name] = install_env['CARGO_HTTP_PROXY']
            for attempt in range(3):
                install = subprocess.run(['rustup', 'toolchain', 'install', pinned, '--profile', 'minimal'],
                                         capture_output=True, text=True, env=install_env, timeout=600)
                if not install.returncode or not re.search(
                        r'TimedOut|[Tt]imeout|timed out|SSL_ERROR_SYSCALL|Failure when receiving|connection reset|unexpected EOF|502|503|429',
                        install.stderr):
                    break
            if install.returncode:
                raise RuntimeError('Required original Nushell Rust installation failed: ' + install.stderr[-3000:])
        resolved = {}
        for binary in ['rustc', 'cargo']:
            result = subprocess.run(['rustup', 'run', pinned, binary, '-Vv'],
                                    capture_output=True, text=True, env=env, timeout=30)
            if result.returncode or not result.stdout.startswith(binary + ' ' + pinned + ' '):
                raise ValueError('Required original Nushell compiler version mismatch: ' + binary)
            resolved[binary] = result.stdout
        return {'profile': profile, 'toolchain': pinned, 'already_installed': installed,
                'resolved': resolved, 'selection': 'RUSTUP_TOOLCHAIN=1.88.0',
                'scope': 'Original selected DAG compiler requirement; source, tests and assertions unchanged'}
    if profile == 'nodebb-fetch-proxy':
        # Node 22's built-in fetch ignores HTTP(S)_PROXY. Install only an
        # external transport dependency; leave app dependencies and code intact.
        directory = Path('/tmp/sweflip-node-proxy')
        package = directory / 'node_modules/undici/package.json'
        pinned = '6.21.3'
        before = json.loads(package.read_text()).get('version') if package.exists() else None
        if before != pinned:
            directory.mkdir(exist_ok=True)
            install_env = dict(env or os.environ)
            options = install_env.get('NODE_OPTIONS', '').replace(
                '--require=/tmp/sweflip-node-proxy/proxy.cjs', '').strip()
            if options:
                install_env['NODE_OPTIONS'] = options
            else:
                install_env.pop('NODE_OPTIONS', None)
            process = subprocess.run(['npm', 'install', '--prefix', str(directory),
                '--no-save', '--ignore-scripts', '--package-lock=false', '--no-audit', '--no-fund',
                '--registry=https://registry.npmjs.org', 'undici@' + pinned],
                capture_output=True, text=True, env=install_env, timeout=240)
            if process.returncode:
                raise RuntimeError('Node fetch proxy transport installation failed: ' + process.stderr[-2000:])
        after = json.loads(package.read_text()).get('version')
        if after != pinned:
            raise ValueError('Node fetch proxy transport version verification failed')
        helper = directory / 'proxy.cjs'
        helper.write_text("'use strict';\nconst {setGlobalDispatcher, EnvHttpProxyAgent} = require('./node_modules/undici');\n"
                          'setGlobalDispatcher(new EnvHttpProxyAgent());\n', encoding='utf-8')
        return {'profile': profile, 'transport': 'undici@' + after,
                'transport_package_sha256': hashlib.sha256(package.read_bytes()).hexdigest(),
                'helper_sha256': hashlib.sha256(helper.read_bytes()).hexdigest(),
                'scope': 'Native fetch proxy transport and NO_PROXY bypass only; URLs, responses, source and assertions unchanged'}
    if profile == 'ansible-pylint':
        root = next(p for p in [Path('/app'), Path('/testbed')] if (p / '.git').exists())
        requirements = root / 'test/lib/ansible_test/_data/requirements/sanity.pylint.txt'
        if not requirements.exists():
            # Older releases freeze pylint dependencies in shared constraints.
            constraints = root / 'test/lib/ansible_test/_data/requirements/constraints.txt'
            sanity = root / 'test/lib/ansible_test/_data/requirements/sanity.txt'
            if not constraints.is_file() or not sanity.is_file():
                raise ValueError('No recognized frozen Ansible sanity requirements')
            process = subprocess.run([sys.executable, '-m', 'pip', 'install',
                '--disable-pip-version-check', '--index-url', 'https://pypi.org/simple',
                '--retries', '2', '--timeout', '30', '-c', str(constraints),
                'astroid', 'pylint', 'voluptuous'], capture_output=True, text=True, env=env, timeout=240)
            if process.returncode:
                raise RuntimeError('Frozen old Ansible sanity dependency installation failed: ' +
                                   process.stdout[-3000:] + process.stderr[-3000:])
            resolved = {name: version(name) for name in ['astroid','pylint','voluptuous']}
            return {'profile': profile, 'dependency_install_performed': True,
                    'scope': 'Older shared-constraints layout: native dependency resolution obeys frozen constraints',
                    'resolved': resolved,
                    'requirements': {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                                     for path in [constraints, sanity]}}
        text = requirements.read_text(encoding='utf-8')
        pins = {}
        for line in text.splitlines():
            line = line.split('#', 1)[0].strip()
            if not line:
                continue
            match = re.fullmatch(r'([A-Za-z0-9_.-]+)==([A-Za-z0-9_.+!-]+)', line)
            if not match:
                raise ValueError('Unrecognized frozen Ansible pylint dependency pin: ' + line)
            pins[match.group(1)] = match.group(2)
        def installed():
            found = {}
            for name in pins:
                try:
                    found[name] = version(name)
                except PackageNotFoundError:
                    found[name] = None
            return found
        before = installed()
        if before != pins:
            process = subprocess.run([sys.executable, '-m', 'pip', 'install',
                '--disable-pip-version-check', '--index-url', 'https://pypi.org/simple',
                '--retries', '2', '--timeout', '30', '-r', str(requirements)],
                capture_output=True, text=True, env=env, timeout=240)
            if process.returncode:
                raise RuntimeError('Frozen Ansible pylint dependency installation failed: ' + process.stderr[-2000:])
        after = installed()
        if after != pins:
            raise ValueError('Frozen Ansible pylint dependency verification failed')
        return {'profile': profile, 'before': before, 'after': after, 'pins': pins,
                'requirements_sha256': hashlib.sha256(requirements.read_bytes()).hexdigest(),
                'source': str(requirements),
                'environment': {name: (env or os.environ).get(name) for name in
                                ['ANSIBLE_TEST_MODULES_PATH', 'ANSIBLE_TEST_MODULE_UTILS_PATH']}}
    if profile == 'qutebrowser-2020':
        # Old check_display fixtures require a real display even with Qt's
        # offscreen platform. Keep it alive for the entire container lifetime,
        # rather than letting pytest-xvfb tear it down while Qt still exits.
        display = (env or os.environ).get('DISPLAY') or ':99'
        match_display = re.fullmatch(r':(\d+)(?:\.\d+)?', display)
        if not match_display:
            raise ValueError('Unsupported local Qt display: ' + display)
        socket = Path('/tmp/.X11-unix/X' + match_display.group(1))
        display_process = None
        if not socket.exists():
            log = Path('/tmp/niufang-sweflip-xvfb.log')
            with log.open('w') as stream:
                display_process = subprocess.Popen(
                    ['Xvfb', display, '-screen', '0', '1280x1024x24', '-nolisten', 'tcp'],
                    stdout=stream, stderr=subprocess.STDOUT, env=env, start_new_session=True)
            deadline = time.monotonic() + 5
            while not socket.exists() and display_process.poll() is None and time.monotonic() < deadline:
                time.sleep(.05)
            if not socket.exists():
                raise RuntimeError('Qt display startup failed: ' + log.read_text(errors='replace')[-2000:])
        root = next((p for p in [Path('/app'), Path('/testbed')] if (p / '.git').exists()), Path.cwd())
        requirements = root / 'requirements.txt'
        text = requirements.read_text(encoding='utf-8') if requirements.exists() else ''
        match = re.search(r'^adblock==([A-Za-z0-9_.+-]+)\s*(?:#.*)?$', text, re.M)
        pinned = match.group(1) if match else None
        try:
            before = version('adblock')
        except PackageNotFoundError:
            before = None
        if pinned is not None and before != pinned:
            process = subprocess.run([sys.executable, '-m', 'pip', 'install',
                '--disable-pip-version-check', '--index-url', 'https://pypi.org/simple',
                '--retries', '2', '--timeout', '30', 'adblock==' + pinned],
                capture_output=True, text=True, env=env, timeout=240)
            if process.returncode:
                raise RuntimeError('Pinned qutebrowser dependency installation failed: ' + process.stderr[-2000:])
        if pinned is not None and version('adblock') != pinned:
            raise ValueError('qutebrowser dependency version verification failed')
        return {'profile': profile, 'adblock_before': before,
                'adblock_after': version('adblock') if pinned is not None else before,
                'pinned_requirement': pinned,
                'requirements_sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
                'source': 'Exact adblock pin from the immutable repository requirements.txt; no inferred version',
                'display': 'Real Xvfb kept alive until container exit; official offscreen Qt platform; pytest-xvfb teardown disabled, all tests retained',
                'display_address': display, 'display_socket': str(socket),
                'started_display_pid': display_process.pid if display_process else None}
    if profile != 'sklearn-2024':
        raise ValueError('Unknown runtime compatibility profile: ' + profile)
    before = version('Cython')
    if before != '3.0.12':
        wheel = Path('/tmp/sweflip-runtime-vendor') / CYTHON_WHEEL
        if wheel.exists():
            if hashlib.sha256(wheel.read_bytes()).hexdigest() != CYTHON_WHEEL_SHA256:
                raise ValueError('Pinned Cython wheel checksum mismatch')
            install = ['--no-index', '--no-deps', str(wheel)]
        else:
            install = ['--index-url', 'https://pypi.org/simple', 'Cython==3.0.12']
        process = subprocess.run([sys.executable, '-m', 'pip', 'install',
            '--disable-pip-version-check', '--no-cache-dir',
            *install],
            capture_output=True, text=True, env=env, timeout=240)
        if process.returncode:
            raise RuntimeError('Cython compatibility installation failed: ' + process.stderr[-2000:])
    if version('Cython') != '3.0.12':
        raise ValueError('Cython compatibility version verification failed')
    # Both packages are listed in the original 2024 Array API CI environment,
    # but omitted by the benchmark's base Dockerfile. Install reproducible
    # contemporary releases so required tests execute instead of skipping.
    array_pins = {'array-api-compat': '1.9.1', 'array-api-strict': '2.0'}
    array_before = {}
    for name in array_pins:
        try:
            array_before[name] = version(name)
        except PackageNotFoundError:
            array_before[name] = None
    if array_before != array_pins:
        process = subprocess.run([sys.executable, '-m', 'pip', 'install',
            '--disable-pip-version-check', '--index-url', 'https://pypi.org/simple',
            *[name + '==' + pinned for name, pinned in array_pins.items()]],
            capture_output=True, text=True, env=env, timeout=240)
        if process.returncode:
            raise RuntimeError('Array API test dependency installation failed: ' + process.stderr[-2000:])
    array_after = {name: version(name) for name in array_pins}
    if array_after != array_pins:
        raise ValueError('Array API test dependency verification failed')
    return {'profile': profile, 'cython_before': before, 'cython_after': version('Cython'),
            'array_api_dependencies': {'before': array_before, 'after': array_after},
            'cython_changed': before != '3.0.12', 'doctest': backport_doctest(doctest.__file__)}


if __name__ == '__main__':
    environment = dict(os.environ)
    explicit_proxy = environment.get('SWEFLIP_EVAL_HTTP_PROXY', '').strip()
    if explicit_proxy:
        for name in ['http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY']:
            environment[name] = explicit_proxy
    print(json.dumps(ensure(sys.argv[1], environment)))
