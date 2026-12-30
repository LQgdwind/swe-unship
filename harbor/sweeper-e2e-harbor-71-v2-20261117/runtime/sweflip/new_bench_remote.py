"""SSH transport for new benchmarks; keeps solver and verifier images distinct."""
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile
import uuid
import zipfile
import time

from .bulk_review import save

ROOT = Path(__file__).resolve().parents[1]


def payload_identity(archive, controller_paths=(), source_row=None):
    """Cache extracted contents and controller semantics, not gzip timestamps."""
    with tarfile.open(archive, 'r:gz') as tf:
        members = {m.name: hashlib.sha256(tf.extractfile(m).read()).hexdigest()
                   for m in tf.getmembers() if m.isfile()}
    controller = {str(Path(p).name): hashlib.sha256(Path(p).read_bytes()).hexdigest()
                  for p in controller_paths}
    return hashlib.sha256(json.dumps(dict(files=members, controller=controller,
        source=source_row), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class E2ERemote:
    def __init__(self, host, job, row, campaign):
        self.host, self.job, self.row = host, Path(job), row
        self.remote = '/data/home/niufang/sweflip/' + campaign + '/' + job.name
        self.request = dict(kind='e2e', image=row['original_image'],
            test_timeout=900, original_test_case_count=row['original_test_case_count'],
            cpus=6, memory_gib=8)
        saved = job / 'request.json'
        if saved.exists():
            self.request = json.loads(saved.read_text(encoding='utf-8'))
        self.material = None
        self.reference_image = 'niufang-sweflip-new-reference:' + row['id']
        self.ssh = ['ssh', '-n', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15',
                    '-o', 'ServerAliveInterval=30', host]

    def shell(self, args, timeout=120):
        run = subprocess.run(self.ssh + [shlex.join(args)], capture_output=True, text=True,
                             errors='replace', timeout=timeout)
        if run.returncode:
            raise RuntimeError(run.stderr[-3000:] + run.stdout[-3000:])
        return run.stdout

    def pull(self, image, timeout=1200):
        mode_path = ROOT / 'work/new-bench-runtime/registry-transport.json'
        mode = json.loads(mode_path.read_text(encoding='utf-8')) if mode_path.exists() else {}
        if mode.get('mode') == 'local_verified_import':
            from .registry_transport import inspect, verified_import
            try:
                cached = inspect(self, image)
            except Exception:
                cached = {}
            if cached.get('RepoDigests'):
                return 'Using pinned cached official image: ' + cached['Id']
            return verified_import(self, image)
        folder = self.job / 'registry-transport' / hashlib.sha256(image.encode()).hexdigest()[:16]
        folder.mkdir(parents=True, exist_ok=True)
        for attempt in range(1, 4):
            try:
                output = self.shell(['docker', 'pull', image], timeout=timeout)
                save(folder / ('attempt-' + str(attempt) + '-' + uuid.uuid4().hex[:8] + '.json'),
                     dict(image=image, ok=True, output=output))
                return output
            except Exception as error:
                save(folder / ('attempt-' + str(attempt) + '-' + uuid.uuid4().hex[:8] + '.json'),
                     dict(image=image, ok=False, error=str(error)))
                # A previously downloaded official image with registry digest
                # remains a reproducible immutable input during a registry outage.
                try:
                    cached = json.loads(self.shell(['docker', 'image', 'inspect', image]))[0]
                except Exception:
                    cached = {}
                if cached.get('RepoDigests'):
                    save(folder / 'cached-fallback.json', dict(image=image, image_id=cached['Id'],
                        registry_digests=cached['RepoDigests'], pull_error=str(error)))
                    return 'Using cached official registry image: ' + cached['Id']
                if attempt == 3:
                    raise
                time.sleep(10 * attempt)

    def sync(self, material=None):
        self.material = material
        upstream = ROOT / self.row['source_directory']
        for name, digest in self.row.get('frozen_files', {}).items():
            path = upstream / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise RuntimeError('Official frozen source changed: ' + name)
        self.request['original_test_sha256'] = {
            p.relative_to(upstream / 'tests').as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((upstream / 'tests').rglob('*')) if p.is_file()}
        self.request['original_solution_sha256'] = {
            p.relative_to(upstream / 'solution').as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((upstream / 'solution').rglob('*')) if p.is_file()}
        archive = self.job / 'payload.tar.gz'
        with tarfile.open(archive, 'w:gz') as tf:
            for source, name in [(ROOT / 'sweflip/e2e_worker.py', 'worker.py'),
                                 (ROOT / 'sweflip/capture_plugin.py', 'capture_plugin.py')]:
                tf.add(source, arcname=name)
            for wheel in sorted((ROOT / 'work/new-bench-runtime/wheels').glob('*.whl')):
                with zipfile.ZipFile(wheel) as z:
                    for name in z.namelist():
                        if name.endswith('/'):
                            continue
                        body = z.read(name)
                        info = tarfile.TarInfo('probe-libs/' + name)
                        info.size = len(body)
                        tf.addfile(info, io.BytesIO(body))
            for source in (upstream / 'tests').rglob('*'):
                if source.is_file():
                    body = source.read_bytes()
                    item = tarfile.TarInfo('tests/' + source.relative_to(upstream / 'tests').as_posix())
                    item.size = len(body)
                    tf.addfile(item, io.BytesIO(body))
            solve = (upstream / 'solution/solve.sh').read_bytes()
            for source in sorted((upstream / 'solution').rglob('*')):
                if not source.is_file() or source == upstream / 'solution/solve.sh':
                    continue
                name = source.relative_to(upstream / 'solution').as_posix()
                if name in {'worker.py', 'request.json', 'material.json', 'capture_plugin.py', 'pytest.ini'} or name.startswith(('tests/', 'probe-libs/')):
                    raise RuntimeError('Official solution helper collides with trusted payload: ' + name)
                body = source.read_bytes()
                item = tarfile.TarInfo(name)
                item.size = len(body)
                tf.addfile(item, io.BytesIO(body))
            values = {'request.json': json.dumps(self.request).encode(), 'solve.sh': solve,
                      'pytest.ini': b'[pytest]\n'}
            if material is not None:
                values['material.json'] = json.dumps(material).encode()
            for name, body in values.items():
                item = tarfile.TarInfo(name)
                item.size = len(body)
                tf.addfile(item, io.BytesIO(body))
        self.identity = payload_identity(archive, [Path(__file__)], self.row)
        self.payload = self.remote + '/payload-' + self.identity[:16]
        self.shell(['mkdir', '-p', self.payload])
        subprocess.run(['scp', '-q', str(archive), self.host + ':' + self.payload + '/payload.tar.gz'], check=True, timeout=120)
        self.shell(['tar', '-xzf', self.payload + '/payload.tar.gz', '-C', self.payload])
        save(self.job / 'request.json', self.request)

    def prepare_reference(self):
        record = self.job / 'environment.json'
        if record.exists():
            env = json.loads(record.read_text())
            if env['host'] != self.host:
                raise RuntimeError('Resume on original reference host: ' + env['host'])
            self.reference_image = env['reference_image_id']
            return
        log = self.job / 'image-pull.log'
        try:
            output = self.pull(self.row['original_image'], timeout=900)
            log.write_text(output, encoding='utf-8')
        except Exception as error:
            log.write_text(str(error), encoding='utf-8')
            raise
        from .registry_transport import inspect
        original = inspect(self, self.row['original_image'])
        # Match the official GT recipe verbatim. Network is permitted only in
        # reference assembly; generated tests and official grading are offline.
        container = 'niufang-sweflip-reference-' + self.job.name + '-' + uuid.uuid4().hex[:8]
        args = ['docker', 'run', '--name', container, '--label', 'sweflip.owner=niufang',
                '--cpus', '6', '--memory', '8g', '-e', 'http_proxy=http://10.0.0.4:3128',
                '-e', 'https_proxy=http://10.0.0.4:3128',
                '-e', 'HTTP_PROXY=http://10.0.0.4:3128', '-e', 'HTTPS_PROXY=http://10.0.0.4:3128',
                '-e', 'no_proxy=127.0.0.1,localhost', '-e', 'NO_PROXY=127.0.0.1,localhost',
                '--mount', 'type=bind,src=' + self.payload + ',dst=/solution,readonly',
                '--entrypoint', 'bash', original['Id'], '-c',
                "find /etc/apt -type f \\( -name '*.list' -o -name '*.sources' \\) "
                "-exec sed -i 's|http://archive.ubuntu.com/|https://archive.ubuntu.com/|g;"
                "s|http://security.ubuntu.com/|https://security.ubuntu.com/|g;"
                "s|http://deb.debian.org/|https://deb.debian.org/|g;"
                "s|http://security.debian.org/|https://security.debian.org/|g' {} + && "
                'bash /solution/solve.sh']
        for attempt in range(1, 4):
            try:
                output = self.shell(args, timeout=900)
                (self.job / 'reference-build.log').write_text(output, encoding='utf-8')
                self.shell(['docker', 'commit', container, self.reference_image], timeout=180)
                break
            except Exception as error:
                message = str(error)
                (self.job / 'reference-build.log').write_text(message, encoding='utf-8')
                history = self.job / 'reference-build-history'
                history.mkdir(exist_ok=True)
                save(history / (uuid.uuid4().hex + '.json'), dict(attempt=attempt,
                    error=message, official_solution_unchanged=True, semantic_budget_reset=False))
                transient_git = any(marker in message for marker in [
                    'GnuTLS recv error', 'fetch-pack: unexpected disconnect',
                    'fatal: early EOF', 'Could not resolve host: github.com'])
                if not transient_git or attempt == 3:
                    raise
            finally:
                self.shell(['docker', 'rm', '-f', container])
        completed = json.loads(self.shell(['docker', 'image', 'inspect', self.reference_image]))[0]
        self.reference_image = completed['Id']
        save(record, dict(host=self.host, original_image=self.row['original_image'],
            original_image_id=original['Id'], original_pinned_image=original.get('RepoDigests', []),
            reference_image_id=completed['Id'], reference_implementation='official solution/solve.sh',
            reference_transport_compatibility='APT sources use HTTPS with the same distribution and signature verification; official solve.sh unchanged',
            original_first_round_start='empty /app in ORIGINAL image; reference never shown to solver',
            solver_rollout_verified=False))

    def execute(self, action, state='round1', group='upstream', label=None):
        label = label or action + '-' + state + '-' + group
        out = self.job / 'execution' / label
        expected = 'context.json' if action == 'prepare' else 'result.json'
        identity = hashlib.sha256(json.dumps([self.identity, self.reference_image, action, state, group]).encode()).hexdigest()
        if (out / expected).exists() and (out / 'identity.json').exists():
            record = json.loads((out / expected).read_text())
            if json.loads((out / 'identity.json').read_text()) == identity and record.get('ok', action == 'prepare') and not record.get('native_infrastructure_errors'):
                return record
        suffix = label + '-' + uuid.uuid4().hex[:10]
        destination = self.remote + '/execution/' + suffix
        self.shell(['mkdir', '-p', destination])
        args = ['docker', 'run', '--rm', '--init', '--name', 'niufang-sweflip-' + self.job.name + '-' + suffix,
                '--label', 'sweflip.owner=niufang', '--cpus', str(self.request['cpus']),
                '--memory', str(self.request['memory_gib']) + 'g', '--pids-limit', '1024',
                '--network', 'none', '--mount', 'type=bind,src=' + self.payload + ',dst=/payload,readonly',
                '--mount', 'type=bind,src=' + destination + ',dst=/results',
                '--entrypoint', 'bash', self.reference_image, '-c',
                'mkdir -p /logs/verifier /tests && cp -a /payload/tests/. /tests/ && python3 /payload/worker.py ' + shlex.join([action, '--state', state, '--group', group])]
        if self.row['id'] == 'e2e-pipelinedp':
            # Spark resolves the container hostname even in local mode. The
            # offline Docker namespace has no DNS; use its real loopback name.
            index = args.index('--network')
            args[index:index] = ['--hostname', 'localhost']
        if self.row['id'] == 'e2e-polygon-clipping':
            # Jest uses CPU affinity, not Docker's CPU quota, to size its pool.
            # Exposing all 192 host CPUs exhausted the PID cap before tests ran.
            index = args.index('--cpus')
            args[index:index] = ['--cpuset-cpus', '0-' + str(self.request['cpus'] - 1)]
        if self.row['id'] == 'e2e-pinyin_pro':
            index = args.index('--network')
            args[index:index] = ['-e', 'VITEST_MAX_THREADS=6', '-e', 'VITEST_MIN_THREADS=1',
                                '-e', 'VITEST_MAX_FORKS=6', '-e', 'VITEST_MIN_FORKS=1']
        try:
            process = subprocess.run(self.ssh + [shlex.join(args)], capture_output=True, text=True,
                                     errors='replace', timeout=self.request['test_timeout'] + 120)
        except subprocess.TimeoutExpired:
            self.shell(['docker', 'rm', '-f', 'niufang-sweflip-' + self.job.name + '-' + suffix])
            raise
        if out.exists():
            import shutil
            history = self.job / 'execution-history' / suffix
            history.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(out), str(history))
        out.mkdir(parents=True)
        (out / 'transport.log').write_text(process.stdout + '\n' + process.stderr, encoding='utf-8')
        subprocess.run(['scp', '-q', '-r', self.host + ':' + destination + '/.', str(out)], check=True, timeout=120)
        if not (out / expected).exists():
            raise RuntimeError('Native adapter missing ' + expected + ': ' + process.stderr[-1500:])
        save(out / 'identity.json', identity)
        return json.loads((out / expected).read_text())
