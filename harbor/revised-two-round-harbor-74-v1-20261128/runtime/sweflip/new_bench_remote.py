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
import re
import random

from .bulk_review import save
from .shared_storage import job_path,ensure_shared_storage,bounded_docker_logs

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
        self.remote = job_path(campaign, self.job.name)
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
        args=bounded_docker_logs(args)
        command=shlex.join(args)
        argv=self.ssh+[command]
        extra={}
        if len(subprocess.list2cmdline(argv))>24000:
            # Full native case inventories can exceed Windows' argv limit.
            # Transport literal shell code through stdin without changing it.
            argv=[arg for arg in self.ssh if arg!='-n']+['bash -s']
            extra=dict(input='exec '+command+'\n',encoding='utf-8')
        run=self._run_transport(argv,timeout=timeout,**extra)
        if run.returncode:
            stderr = run.stderr[-3000:] if run.stderr else '<empty>'
            stdout = run.stdout[-3000:] if run.stdout else '<empty>'
            raise RuntimeError(
                f'remote command failed (host={self.host}, exit_code={run.returncode})\n'
                f'command: {command}\n'
                f'stderr:\n{stderr}\nstdout:\n{stdout}')
        return run.stdout

    def _run_transport(self, argv, timeout=120, **extra):
        for attempt in range(1,4):
            run = subprocess.run(argv,capture_output=True,text=True,
                                 errors='replace',timeout=timeout,**extra)
            if run.returncode == 255:
                # CalledProcessError.__str__ omits captured stderr. Retain the
                # actual transport failure even when a controller serializes
                # only that exception; do not change replay eligibility.
                save(self.job/'transport-failures'/(uuid.uuid4().hex+'.json'),
                     dict(host=self.host,attempt=attempt,returncode=run.returncode,
                          transport=Path(argv[0]).name,
                          stderr=(run.stderr or '')[-6000:],
                          stdout=(run.stdout or '')[-6000:],
                          command_sha256=hashlib.sha256(
                              subprocess.list2cmdline(argv).encode()).hexdigest(),
                          updated_unix=time.time()))
            # A banner-exchange timeout precedes authentication and remote
            # command execution. Never replay a possibly executed command.
            banner_timeout=(run.returncode==255 and not run.stdout
                and 'connection timed out during banner exchange' in (run.stderr or '').lower())
            if not banner_timeout or attempt==3:
                break
            save(self.job/'transport-retries'/(uuid.uuid4().hex+'.json'),
                 dict(host=self.host,attempt=attempt,returncode=run.returncode,
                      reason='SSH banner exchange timed out before remote command execution',
                      stderr=run.stderr,command_sha256=hashlib.sha256(
                          subprocess.list2cmdline(argv).encode()).hexdigest(),
                      updated_unix=time.time()))
            time.sleep(2**attempt+random.uniform(0,2))
        return run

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

    def controller_runtime(self):
        """Resolve only verifier launch tools in the trusted frozen original.

        This prevents candidate PATH wrappers intercepting worker startup. It
        does not claim isolation from an image that replaces absolute binaries
        or arbitrary malicious product processes running with evaluator access.
        Product CLI subprocess PATH remains unchanged.
        """
        environment=self.job/'environment.json'
        if environment.exists():
            original=json.loads(environment.read_text(encoding='utf8'))['original_image_id']
        elif self.request.get('controller_runtime_original_image_id'):
            original=self.request['controller_runtime_original_image_id']
        else:
            original=json.loads(self.shell(['docker','image','inspect',self.row['original_image']]))[0]['Id']
        if not re.fullmatch('sha256:[a-f0-9]{64}',original):
            raise ValueError('Verifier runtime requires immutable original image identity')
        record=self.job/'controller-runtime.json'
        if record.exists():
            runtime=json.loads(record.read_text(encoding='utf8'))
            if runtime.get('original_image_id')==original and runtime.get('policy')=='original-absolute-verifier-entrypoint-v1':
                return runtime
        path=self.shell(['docker','run','--rm','--network','none','--entrypoint','/bin/bash',original,
            '-c','command -v python3'],timeout=60).strip()
        if not re.fullmatch(r'/[A-Za-z0-9_./+-]+',path) or '..' in Path(path).parts:
            raise ValueError('Original verifier Python resolution is not a safe absolute path')
        runtime=dict(policy='original-absolute-verifier-entrypoint-v1',original_image_id=original,
            python_executable=path,shell_executable='/bin/bash',candidate_path_used_for_verifier_entrypoint=False,
            product_cli_path_unchanged=True,scope='Blocks PATH-based interpreter/shell interception only; not arbitrary root process isolation')
        save(record,runtime)
        return runtime

    def bind_controller_runtime(self):
        runtime=self.controller_runtime()
        self.request['controller_runtime_original_image_id']=runtime['original_image_id']
        self.request['controller_runtime']=runtime
        return runtime

    def sync(self, material=None):
        ensure_shared_storage(self)
        self.bind_controller_runtime()
        from .kafka_runtime import profile_for
        profile=profile_for(self.row,self.request)
        if profile:self.request['native_runtime_task_id']=self.row['id']
        correction = self.job / 'reference-completion-correction.json'
        if correction.exists():
            proposal = json.loads(correction.read_text(encoding='utf-8'))
            self.request['source_paths'] = sorted(set(self.request.get('source_paths', [])) |
                {patch['path'] for patch in proposal.get('patches', [])})
        self.material = material
        from .invoke_call_semantics_review import POLICY as INVOKE_POLICY,requires_invoke_call_semantics
        marker=self.job/'contract-audit-source.json'
        if marker.exists() and self.row['id']=='e2e-invoke':
            audit_folder=Path(json.loads(marker.read_text(encoding='utf8'))['audit_folder'])
            if (audit_folder/'invoke-call-semantic-policy-implementation-v1.json').exists() and not requires_invoke_call_semantics(material or {}):
                raise ValueError('Required Invoke clone semantic policy removed from audited material')
        if requires_invoke_call_semantics(material or {}):
            if self.row['id']!='e2e-invoke':raise ValueError('Invoke semantic policy is task-scoped')
            self.request['invoke_call_semantics_review_policy']=INVOKE_POLICY
        elif self.request.get('invoke_call_semantics_review_policy'):
            raise ValueError('Required Invoke clone semantic policy removed from actual material')
        from .mongita_boundary_semantics_review import POLICY as MONGITA_POLICY,requires_mongita_boundary_semantics
        if marker.exists() and self.row['id']=='e2e-mongita':
            audit_folder=Path(json.loads(marker.read_text(encoding='utf8'))['audit_folder'])
            if (audit_folder/'mongita-boundary-semantic-policy-implementation-v1.json').exists() and not requires_mongita_boundary_semantics(material or {}):
                raise ValueError('Required Mongita lookup boundary semantic policy removed')
        if requires_mongita_boundary_semantics(material or {}):
            if self.row['id']!='e2e-mongita':raise ValueError('Mongita boundary policy is task scoped')
            self.request['mongita_boundary_semantics_review_policy']=MONGITA_POLICY
        elif self.request.get('mongita_boundary_semantics_review_policy'):
            raise ValueError('Required Mongita boundary policy removed from actual material')
        from .beaker_hmac_semantics_review import POLICY as BEAKER_POLICY,requires_beaker_hmac_semantics
        if self.row['id']=='e2e-beaker' and requires_beaker_hmac_semantics(material or {}):
            self.request['beaker_hmac_semantics_review_policy']=BEAKER_POLICY
        from .openapi_unknown_semantics_review import POLICY as OPENAPI_POLICY,requires_openapi_unknown_semantics
        if requires_openapi_unknown_semantics(material or {}):
            self.request['openapi_unknown_semantics_review_policy']=OPENAPI_POLICY
        elif self.request.get('openapi_unknown_semantics_review_policy'):
            raise ValueError('Required OpenAPI semantic policy removed from actual material')
        from .pysmt_cnf_semantics_review import POLICY as CNF_POLICY,requires_pysmt_cnf_semantics
        if self.row['id']=='e2e-pysmt' and requires_pysmt_cnf_semantics(material or {}):
            self.request['pysmt_cnf_semantics_review_policy']=CNF_POLICY
        if self.row['id']=='e2e-goawk' and (self.job/'contract-audit-source.json').exists():
            self.request['evaluation_build_gate']='goawk_offline_build_v1'
        if (self.row['id']=='e2e-formulaic' or
                self.row['id'] in {'e2e-apscheduler','e2e-graphql-core','e2e-django-computedfields'}
                and (self.job/'contract-audit-source.json').exists()):
            # Approved correction: the official wrapper ignores setup's status.
            # Enforce installation on each grading clone, including solver images.
            # Formulaic's current independent audit confirms the same defect;
            # its frozen historical audit files must remain unchanged.
            self.request['evaluation_build_gate']='e2e_offline_setup_v1'
        if self.row['id']=='e2e-cement' and (self.job/'contract-audit-source.json').exists():
            self.request['evaluation_build_gate']='cement_offline_setup_redis_v1'
        if (material or {}).get('assertion_repairs') or self.request.get('assertion_repair_approval'):
            from .assertion_repairs import configure_assertion_repairs
            configure_assertion_repairs(self,material)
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
            tf.add(ROOT/'sweflip/kafka_runtime.py',arcname='kafka_runtime.py')
            tf.add(ROOT/'sweflip/pysmt_cnf_semantics_review.py',arcname='pysmt_cnf_semantics_review.py')
            tf.add(ROOT/'sweflip/beaker_hmac_semantics_review.py',arcname='beaker_hmac_semantics_review.py')
            tf.add(ROOT/'sweflip/mongita_boundary_semantics_review.py',arcname='mongita_boundary_semantics_review.py')
            tf.add(ROOT/'sweflip/invoke_call_semantics_review.py',arcname='invoke_call_semantics_review.py')
            tf.add(ROOT/'sweflip/openapi_unknown_semantics_review.py',arcname='openapi_unknown_semantics_review.py')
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
            for name, body in (material or {}).get('test_files', {}).items():
                parts = name.replace('\\', '/').split('/')
                if not name or name.startswith('/') or any(p in {'', '.', '..'} for p in parts):
                    raise ValueError('Invalid generated payload path: ' + name)
                values['generated-probes/' + '/'.join(parts)] = body.encode('utf-8')
            for name, body in values.items():
                item = tarfile.TarInfo(name)
                item.size = len(body)
                tf.addfile(item, io.BytesIO(body))
        self.identity = payload_identity(archive, [Path(__file__),ROOT/'sweflip/kafka_runtime.py'], self.row)
        self.payload = self.remote + '/payload-' + self.identity[:16]
        self.shell(['mkdir', '-p', self.payload])
        self._run_transport(['scp', '-q', str(archive), self.host + ':' + self.payload + '/payload.tar.gz'], timeout=120).check_returncode()
        self.shell(['tar', '-xzf', self.payload + '/payload.tar.gz', '-C', self.payload])
        save(self.job / 'request.json', self.request)

    def prepare_reference(self):
        record = self.job / 'environment.json'
        if record.exists():
            env = json.loads(record.read_text())
            if env['host'] != self.host:
                raise RuntimeError('Resume on original reference host: ' + env['host'])
            self.reference_image = env['reference_image_id']
            from .reference_completion_correction import maybe_correct_reference
            maybe_correct_reference(self)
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
        from .reference_completion_correction import maybe_correct_reference
        maybe_correct_reference(self)

    def execute(self, action, state='round1', group='upstream', label=None):
        runtime=self.bind_controller_runtime()
        from .kafka_runtime import profile_for,require_receipt
        profile=profile_for(self.row,self.request)
        label = label or action + '-' + state + '-' + group
        out = self.job / 'execution' / label
        expected = 'context.json' if action == 'prepare' else 'result.json'
        inputs=[self.identity,self.reference_image,action,state,group]
        if profile:inputs.append(profile)
        identity = hashlib.sha256(json.dumps(inputs).encode()).hexdigest()
        lineage=dict(payload_identity=self.identity,image=self.reference_image,action=action,
            state=state,group=group,invocation_identity=identity)
        if profile:lineage['native_runtime_profile']=profile
        if (out / expected).exists() and (out / 'identity.json').exists():
            record = json.loads((out / expected).read_text())
            measured=out/'native-runtime-profile.json'
            profile_ok=not profile
            if profile and measured.exists():
                try:require_receipt(json.loads(measured.read_text('utf8')),profile);profile_ok=True
                except ValueError:pass
            if json.loads((out / 'identity.json').read_text()) == identity and record.get('ok', action == 'prepare') and not record.get('native_infrastructure_errors') and profile_ok:
                save(out/'execution-lineage.json',lineage)
                return record
        suffix = label + '-' + uuid.uuid4().hex[:10]
        destination = self.remote + '/execution/' + suffix
        self.shell(['mkdir', '-p', destination])
        args = ['docker', 'run', '--rm', '--init', '--name', 'niufang-sweflip-' + self.job.name + '-' + suffix,
                '--label', 'sweflip.owner=niufang', '--cpus', str(self.request['cpus']),
                '--memory', str(self.request['memory_gib']) + 'g', '--pids-limit', '1024',
                '--network', 'none', '--mount', 'type=bind,src=' + self.payload + ',dst=/payload,readonly',
                '--mount', 'type=bind,src=' + destination + ',dst=/results',
                '--entrypoint', runtime['shell_executable'], self.reference_image, '-c',
                'mkdir -p /logs/verifier /tests && cp -a /payload/tests/. /tests/ && '+shlex.join([runtime['python_executable'],'/payload/worker.py',action, '--state', state, '--group', group])]
        if profile:
            at=args.index('--network');args[at:at]=['--tmpfs',profile['docker_tmpfs']]
        if self.request.get('kind') == 'deepswe' and self.request.get('cpu_affinity'):
            # Native Node runners size their pools from affinity, not quotas.
            # Bound discovery to the CPUs actually reserved for this container.
            args[args.index('--cpus'):args.index('--cpus')] = [
                '--cpuset-cpus', self.request['cpu_affinity']]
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
            process = self._run_transport(self.ssh + [shlex.join(bounded_docker_logs(args))],
                                          timeout=self.request['test_timeout'] + 120)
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
        self._run_transport(['scp', '-q', '-r', self.host + ':' + destination + '/.', str(out)], timeout=120).check_returncode()
        if not (out / expected).exists():
            raise RuntimeError('Native adapter missing ' + expected + ': ' + process.stderr[-1500:])
        save(out / 'identity.json', identity)
        save(out/'execution-lineage.json',lineage)
        save(out/'controller-runtime.json',runtime)
        if profile:require_receipt(json.loads((out/'native-runtime-profile.json').read_text('utf8')),profile)
        return json.loads((out / expected).read_text())
