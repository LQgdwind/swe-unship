"""SSH transport for bounded, reproducible native benchmark executions."""
import io
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import tarfile
import uuid
from .image_cache import active_tag

ROOT = Path(__file__).resolve().parents[1]


def upstream_bytes(path):
    data = Path(path).read_bytes()
    # Git's Windows checkout converts uniform LF text to uniform CRLF. Mixed
    # endings in a patch are intentional (for example HTTP fixture payloads).
    if data.count(b'\r\n') == data.count(b'\n'):
        return data.replace(b'\r\n', b'\n')
    return data


class Remote:
    def __init__(self, host, job, request, upstream, campaign):
        self.host, self.job, self.request, self.upstream = host, Path(job), request, Path(upstream)
        self.remote = '/mnt/cfs/home/niufang/sweflip/' + campaign + '/' + self.job.name
        self.local_remote = '/data/home/niufang/sweflip/' + campaign + '/' + self.job.name
        # Sub-DAG payloads and export archives are copied back by SSH. Keep
        # them together on the host: some workers do not mount the CFS home.
        if request.get('subdag_scope'):
            self.remote = self.local_remote
        self.payload_remote = self.local_remote + '/payload'
        self.ssh = ['ssh', '-n', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=15',
                    '-o', 'ServerAliveInterval=30', host]
        self.image = request['image']
        self.active_job_tags = []

    def shell(self, command, timeout=180):
        readonly = command.startswith(('docker image inspect ', 'cat ', 'test ', 'mkdir -p '))
        for attempt in range(2 if readonly else 1):
            try:
                run = subprocess.run(self.ssh + [command], capture_output=True, text=True,
                                     stdin=subprocess.DEVNULL, errors='replace',
                                     timeout=min(timeout, 30) if readonly else timeout)
                break
            except subprocess.TimeoutExpired:
                if not readonly or attempt:
                    raise
        if run.returncode:
            raise RuntimeError('SSH operation failed (exit ' + str(run.returncode) + '): ' + run.stderr[-2000:] + run.stdout[-1000:])
        return run.stdout

    def sync(self, material=None):
        # Bind cached evidence to the actual frozen payload, not just a label.
        # A repaired runner/request must never inherit a previous runner verdict.
        files = sorted(p for p in self.upstream.rglob('*') if p.is_file() and p.suffix != '.pyc')
        runtime_vendor = None
        if self.request.get('runtime_compatibility') == 'sklearn-2024':
            from .runtime_compat import CYTHON_WHEEL, CYTHON_WHEEL_SHA256
            runtime_vendor = ROOT / 'work/subdag-runtime-wheels' / CYTHON_WHEEL
            if hashlib.sha256(runtime_vendor.read_bytes()).hexdigest() != CYTHON_WHEEL_SHA256:
                raise ValueError('Pinned local Cython wheel checksum mismatch')
        self.execution_inputs = {
            'request': json.loads(json.dumps(self.request)),
            'material': json.loads(json.dumps(material)),
            'upstream': {p.relative_to(self.upstream).as_posix(): hashlib.sha256(
                upstream_bytes(p)).hexdigest() for p in files},
            'runner': {name: hashlib.sha256((ROOT / 'sweflip' / name).read_bytes()).hexdigest()
                       for name in ['bulk_worker.py', 'milestone_adapter.py', 'bulk_remote.py', 'runtime_compat.py', 'full_reference.py']},
        }
        if runtime_vendor:
            self.execution_inputs['runtime_vendor'] = {runtime_vendor.name: CYTHON_WHEEL_SHA256}
        archive = self.job / 'payload.tar.gz'
        with tarfile.open(archive, 'w:gz') as tf:
            if runtime_vendor:
                tf.add(runtime_vendor, arcname='vendor/' + runtime_vendor.name)
            for path in self.upstream.rglob('*'):
                if path.is_file() and path.suffix not in {'.pyc'}:
                    # A patch can contain intentional CRLF fixture bytes even
                    # when its own diff headers use LF. Preserve frozen bytes.
                    data = upstream_bytes(path)
                    info = tarfile.TarInfo('upstream/' + path.relative_to(self.upstream).as_posix())
                    info.size = len(data)
                    tf.addfile(info, io.BytesIO(data))
            tf.add(ROOT / 'sweflip/bulk_worker.py', arcname='worker.py')
            tf.add(ROOT / 'sweflip/runtime_compat.py', arcname='runtime_compat.py')
            tf.add(ROOT / 'sweflip/full_reference.py', arcname='full_reference.py')
            tf.add(ROOT / 'sweflip/image_pull_proxy.py', arcname='image_pull_proxy.py')
            tf.add(ROOT / 'sweflip/image_cache.py', arcname='image_cache.py')
            tf.add(ROOT / 'sweflip/registry_blob_cache.py', arcname='registry_blob_cache.py')
            if self.request['kind'] == 'milestone':
                tf.add(ROOT / 'sweflip/milestone_adapter.py', arcname='milestone_adapter.py')
            for name, value in [('request.json', self.request), ('material.json', material)]:
                if value is None:
                    continue
                data = json.dumps(value, ensure_ascii=False).encode()
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
        # Each sync is a fresh immutable mount. Extracting over a prior payload
        # leaves deleted descriptors or material in place, so the executed
        # inputs can differ from the hash-bound local inventory.
        self.payload_remote = self.local_remote + '/payload-' + uuid.uuid4().hex
        self.shell('mkdir -p ' + shlex.quote(self.payload_remote) + ' ' + shlex.quote(self.remote))
        target = self.local_remote + '/payload.tar.gz'
        subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', str(archive), self.host + ':' + target], check=True, timeout=120)
        self.shell('tar -xzf ' + shlex.quote(target) + ' -C ' + shlex.quote(self.payload_remote))

    def image_ready(self):
        record = self.job / 'environment.json'
        prior = json.loads(record.read_text(encoding='utf-8')) if record.exists() else {}
        changed_pin = ('@sha256:' in self.request['image'] and prior.get('pinned_image')
                       and prior['pinned_image'].split('@')[-1] != self.request['image'].split('@')[-1])
        if prior and (prior.get('original_image') != self.request['image'] or changed_pin):
            # A repaired scoped carrier is a different immutable input. Never
            # relabel the previous image or pin as the newly requested carrier.
            digest = hashlib.sha256(record.read_bytes()).hexdigest()
            (self.job / ('environment-prior-image-' + digest[:16] + '.json')).write_bytes(record.read_bytes())
            prior = {}
        public = prior.get('pinned_image', self.request['image'])
        cache_tag = 'niufang-sweflip-cache:' + hashlib.sha256(self.request['image'].encode()).hexdigest()[:24]
        cache_directory = '/data/home/niufang/sweflip/image-cache'
        receipt_path = cache_directory + '/' + cache_tag.split(':')[1] + '.json'
        candidates = [self.request['image'], cache_tag]
        if prior.get('host') == self.host:
            candidates.insert(0, prior['image_id'])
        data = None
        for candidate in candidates:
            raw = self.shell('docker image inspect ' + shlex.quote(candidate) + ' 2>/dev/null || true').strip()
            if raw and raw != '[]':
                data = json.loads(raw)[0]
                break
        preexisting = data is not None
        relay = None
        if data is None:
            output = self.local_remote + '/pull-result.json'
            command = ['timeout', '3700', 'python3', self.payload_remote + '/image_pull_proxy.py', public, output]
            blob_cache = self.request.get('registry_blob_cache_directory')
            if not blob_cache and self.request.get('subdag_scope'):
                shared_cache = self.shell('test -w /mnt/cfs/home/niufang/sweflip && echo writable || true').strip()
                if shared_cache != 'writable':
                    blob_cache = '/data/home/niufang/sweflip/registry-blobs'
            if blob_cache:
                command = ['env', 'SWEFLIP_REGISTRY_BLOB_CACHE=' + blob_cache, *command]
            try:
                self.shell(shlex.join(command) + ' > ' + shlex.quote(self.local_remote + '/pull.log') + ' 2>&1', timeout=3730)
            except RuntimeError as error:
                detail = self.shell('tail -c 3000 ' + shlex.quote(self.local_remote + '/pull.log') + ' 2>/dev/null || true')
                raise RuntimeError(str(error) + '\nRegistry relay: ' + detail) from error
            relay = json.loads(self.shell('cat ' + shlex.quote(output)))
            self.shell('docker tag ' + shlex.quote(relay['local_tag']) + ' ' + shlex.quote(cache_tag))
            data = json.loads(self.shell('docker image inspect ' + shlex.quote(relay['image_id'])))[0]
            pinned = relay['public_pinned_image']
        else:
            digests = [d for d in data.get('RepoDigests', []) if not d.startswith('127.0.0.1:')]
            receipt = self.shell('cat ' + shlex.quote(receipt_path) + ' 2>/dev/null || true').strip()
            cached_pin = json.loads(receipt).get('pinned_image') if receipt else None
            pinned = prior.get('pinned_image') or cached_pin or (digests[0] if digests else self.request['image'])
        # A job may spend minutes generating/reviewing between containers.
        # Docker's "in use" check cannot protect that gap from our bounded
        # cache eviction. Keep a separate owned tag for the full job lifetime.
        active_tags = [active_tag(Path(self.remote).parent.name, self.job.name)]
        self.shell(shlex.join(['docker', 'tag', data['Id'], active_tags[0]]))
        self.active_job_tags = active_tags
        use_owned_cache = '@sha256:' in pinned and (bool(relay) or candidate == cache_tag or prior.get('bounded_owned_cache', False))
        if use_owned_cache:
            cache_command = ['python3', self.payload_remote + '/image_cache.py', cache_directory,
                             cache_tag, pinned, data['Id']]
            if relay:
                cache_command += ['--relay-tag', relay['local_tag']]
            self.shell(shlex.join(cache_command))
        # Execute the verified local image ID; retain its public immutable identity for export.
        self.image = data['Id']
        source_image_id = self.image
        runtime_bootstrap = None
        runtime_cache_recipe = None
        python = self.shell(shlex.join(['docker', 'run', '--rm', '--network', 'none', '--entrypoint', 'sh', self.image,
                                       '-c', 'command -v python3']) + ' 2>/dev/null || true').strip()
        if not python:
            # The cluster proxy rejects plain HTTP apt repositories. Preserve
            # repository identities and signature checks while using HTTPS.
            runtime_bootstrap = ("find /etc/apt -type f \\( -name '*.list' -o -name '*.sources' \\) "
                "-exec sed -i 's|http://archive.ubuntu.com/|https://archive.ubuntu.com/|g;"
                "s|http://security.ubuntu.com/|https://security.ubuntu.com/|g;"
                "s|http://deb.debian.org/|https://deb.debian.org/|g;"
                "s|http://security.debian.org/|https://security.debian.org/|g' {} + && "
                'apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*')
            runtime_tag = 'niufang-sweflip-python:' + self.image.split(':')[-1][:24]
            existing = self.shell('docker image inspect ' + shlex.quote(runtime_tag) + ' 2>/dev/null || true').strip()
            if not existing or existing == '[]':
                cname = 'niufang-sweflip-' + self.job.name + '-python-runtime'
                argv = ['docker', 'run', '--name', cname, '--label', 'sweflip.owner=niufang',
                        '--cpus', '2', '--memory', '4g', '--user', '0',
                        '-e', 'http_proxy=http://10.0.0.4:3128', '-e', 'https_proxy=http://10.0.0.4:3128',
                        '-e', 'DEBIAN_FRONTEND=noninteractive', '--entrypoint', 'sh', self.image, '-c', runtime_bootstrap]
                try:
                    try:
                        self.shell(shlex.join(argv) + ' > ' + shlex.quote(self.local_remote + '/python-runtime.log') + ' 2>&1', timeout=1200)
                    except RuntimeError as error:
                        detail = self.shell('cat ' + shlex.quote(self.local_remote + '/python-runtime.log'))[-6000:]
                        raise RuntimeError(str(error) + '\nPython runtime bootstrap: ' + detail) from error
                    self.shell(shlex.join(['docker', 'commit', cname, runtime_tag]), timeout=180)
                finally:
                    self.shell(shlex.join(['docker', 'rm', cname]) + ' >/dev/null 2>&1 || true')
            self.image = json.loads(self.shell('docker image inspect ' + shlex.quote(runtime_tag)))[0]['Id']
            active_tags.append(active_tag(Path(self.remote).parent.name, self.job.name, 'runtime'))
            self.shell(shlex.join(['docker', 'tag', self.image, active_tags[-1]]))
        if self.request.get('runtime_compatibility') in {'sklearn-2024', 'subdag-go-1.21.13'}:
            # Reuse only the already-required dependency/runtime preparation.
            # Every worker still verifies pins; no repository tree is modified.
            runtime_source = (ROOT / 'sweflip/runtime_compat.py').read_bytes()
            profile = self.request['runtime_compatibility']
            recipe = ('FROM ' + self.image + '\n'
                      'COPY runtime_compat.py /tmp/sweflip-runtime-compat.py\n'
                      + ('COPY vendor/ /tmp/sweflip-runtime-vendor/\n' if profile == 'sklearn-2024' else '')
                      +
                      'RUN python3 /tmp/sweflip-runtime-compat.py ' + profile + '\n')
            vendor_hash = self.execution_inputs.get('runtime_vendor', {})
            recipe_hash = hashlib.sha256(recipe.encode() + runtime_source + json.dumps(vendor_hash, sort_keys=True).encode()).hexdigest()
            runtime_cache_recipe = {'dockerfile': recipe, 'sha256': recipe_hash,
                                    'runtime_compat_sha256': hashlib.sha256(runtime_source).hexdigest(),
                                    'runtime_vendor': vendor_hash,
                                    'scope': ('Exact required Cython/Array API pins and stdlib doctest compatibility only'
                                              if profile == 'sklearn-2024' else
                                              'Checksum-verified original M017 Go 1.21.13 compiler only')}
            runtime_tag = ('niufang-sweflip-sklearn-runtime:' if profile == 'sklearn-2024'
                           else 'niufang-sweflip-go12113-runtime:') + recipe_hash[:24]
            existing = self.shell('docker image inspect ' + shlex.quote(runtime_tag) + ' 2>/dev/null || true').strip()
            if not existing or existing == '[]':
                directory = self.local_remote + '/' + profile + '-runtime-build'
                code = ('import pathlib,shutil; p=pathlib.Path(' + repr(directory) + '); '
                        'p.mkdir(parents=True,exist_ok=True); '
                        '(p/"Dockerfile").write_text(' + repr(recipe) + '); '
                        'shutil.copyfile(' + repr(self.payload_remote + '/runtime_compat.py') + ',p/"runtime_compat.py")')
                if profile == 'sklearn-2024':
                    code += '; shutil.copytree(' + repr(self.payload_remote + '/vendor') + ',p/"vendor",dirs_exist_ok=True)'
                self.shell(shlex.join(['python3', '-c', code]))
                log = self.local_remote + '/' + profile + '-runtime-build.log'
                try:
                    self.shell(shlex.join(['docker', 'build', '--tag', runtime_tag, directory]) +
                               ' > ' + shlex.quote(log) + ' 2>&1', timeout=1200)
                except RuntimeError as error:
                    raise RuntimeError(str(error) + '\n' + self.shell('tail -c 4000 ' + shlex.quote(log))) from error
            self.image = json.loads(self.shell('docker image inspect ' + shlex.quote(runtime_tag)))[0]['Id']
            active_tags.append(active_tag(Path(self.remote).parent.name, self.job.name, 'runtime'))
            self.shell(shlex.join(['docker', 'tag', self.image, active_tags[-1]]))
        if self.request.get('runtime_compatibility') == 'nushell-rust-1.88':
            compiler_bootstrap = ('for rust_attempt in 1 2 3; do '
                'RUSTUP_USE_CURL=1 rustup toolchain install 1.88.0 --profile minimal && exit 0; '
                '[ "$rust_attempt" -lt 3 ] || exit 1; sleep 3; done')
            runtime_tag = 'niufang-sweflip-rust188:' + self.image.split(':')[-1][:24]
            existing = self.shell('docker image inspect ' + shlex.quote(runtime_tag) + ' 2>/dev/null || true').strip()
            if not existing or existing == '[]':
                cname = 'niufang-sweflip-' + self.job.name + '-rust188-runtime'
                argv = ['docker', 'run', '--name', cname, '--label', 'sweflip.owner=niufang',
                        '--cpus', '4', '--memory', '8g',
                        '-e', 'http_proxy=http://10.0.0.4:3128', '-e', 'https_proxy=http://10.0.0.4:3128',
                        '--entrypoint', 'sh', self.image, '-c', compiler_bootstrap]
                try:
                    self.shell(shlex.join(argv), timeout=1200)
                    self.shell(shlex.join(['docker', 'commit', cname, runtime_tag]), timeout=180)
                finally:
                    self.shell(shlex.join(['docker', 'rm', cname]) + ' >/dev/null 2>&1 || true')
            self.image = json.loads(self.shell('docker image inspect ' + shlex.quote(runtime_tag)))[0]['Id']
            runtime_bootstrap = ((runtime_bootstrap + ' && ') if runtime_bootstrap else '') + compiler_bootstrap
            active_tags.append(active_tag(Path(self.remote).parent.name, self.job.name, 'runtime'))
            self.shell(shlex.join(['docker', 'tag', self.image, active_tags[-1]]))
        if self.request.get('runtime_compatibility') == 'element-playwright-1.51.1':
            from .runtime_compat import element_runtime_dockerfile
            # Frozen screenshot expectations come from the upstream Ubuntu
            # 24.04 workflow. A Debian browser installation renders differently.
            dockerfile = element_runtime_dockerfile(source_image_id)
            runtime_tag = 'niufang-sweflip-elementnoble1511:' + hashlib.sha256(dockerfile.encode()).hexdigest()[:24]
            existing = self.shell('docker image inspect ' + shlex.quote(runtime_tag) + ' 2>/dev/null || true').strip()
            if not existing or existing == '[]':
                local = self.job / 'element-runtime.Dockerfile'
                local.write_text(dockerfile, encoding='utf-8')
                build_dir = self.local_remote + '/element-runtime-build'
                self.shell(shlex.join(['mkdir', '-p', build_dir]))
                destination = build_dir + '/Dockerfile'
                subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', str(local),
                                self.host + ':' + destination], check=True, timeout=120)
                self.shell(shlex.join(['docker', 'build', '--network=none', '-t', runtime_tag,
                                      '-f', destination, build_dir]) + ' > '
                           + shlex.quote(self.local_remote + '/browser-runtime.log') + ' 2>&1', timeout=1800)
            self.image = json.loads(self.shell('docker image inspect ' + shlex.quote(runtime_tag)))[0]['Id']
            runtime_bootstrap = None
            active_tags.append(active_tag(Path(self.remote).parent.name, self.job.name, 'runtime'))
            self.shell(shlex.join(['docker', 'tag', self.image, active_tags[-1]]))
        record.write_text(json.dumps({'host': self.host, 'original_image': self.request['image'],
            'pinned_image': pinned, 'image_id': data['Id'], 'cpu': self.request.get('cpus', 4),
            'runtime_image_id': self.image, 'source_image_id': source_image_id, 'runtime_bootstrap': runtime_bootstrap,
            'runtime_cache_recipe': runtime_cache_recipe,
            'memory_gib': self.request.get('memory_gib', 16),
            'preexisting_image': prior.get('preexisting_image', preexisting),
            'owned_tags': [relay['local_tag'], cache_tag] if relay else prior.get('owned_tags', []),
            'registry_transport': relay['transport'] if relay else 'cached local image',
            'bounded_owned_cache': use_owned_cache,
            'active_job_tags': active_tags,
            'network': 'bridge; native dependency setup permitted', 'no_gpu_requested': True}, indent=2), encoding='utf-8')

    def cleanup_owned_image(self):
        record = self.job / 'environment.json'
        env = json.loads(record.read_text(encoding='utf-8')) if record.exists() else {}
        expected = {active_tag(Path(self.remote).parent.name, self.job.name, role) for role in ['source', 'runtime']}
        owned_active = sorted(set(tag for tag in self.active_job_tags + env.get('active_job_tags', []) if tag in expected))
        if owned_active:
            self.shell(shlex.join(['docker', 'image', 'rm', *owned_active]) + ' >/dev/null 2>&1 || true')
        if not record.exists():
            return
        if env.get('bounded_owned_cache'):
            return
        if env.get('preexisting_image') is not False:
            return
        # No force or global prune: in-use/shared images remain Docker's responsibility.
        names = env.get('owned_tags') or [env['original_image'], env['pinned_image']]
        names = names + [env['image_id']]
        self.shell('docker image rm ' + ' '.join(shlex.quote(n) for n in dict.fromkeys(names)) + ' >/dev/null 2>&1 || true')

    def execution_identity(self, action, state, group):
        inputs = dict(self.execution_inputs)
        if action == 'prepare' or (action == 'test' and group == 'upstream' and state != 'round2'):
            inputs.pop('material', None)
        return hashlib.sha256(json.dumps({'action': action, 'state': state, 'group': group,
            'inputs': inputs}, sort_keys=True, ensure_ascii=True).encode()).hexdigest()

    def cached_execution(self, out, expected, identity):
        result_path, receipt = out / expected, out / 'execution-identity.json'
        if not result_path.exists():
            if out.exists() and any(out.iterdir()):
                history = self.job / 'execution-history' / out.name / uuid.uuid4().hex
                history.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(out), str(history))
            return None
        result = json.loads(result_path.read_text(encoding='utf-8'))
        if (receipt.exists() and json.loads(receipt.read_text(encoding='utf-8')).get('sha256') == identity
                and result.get('ok', expected == 'context.json')
                and not result.get('native_infrastructure_errors')):
            return result
        # Retain every superseded result and its original native logs.
        history = self.job / 'execution-history' / out.name / uuid.uuid4().hex
        history.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(out), str(history))
        return None

    def execute(self, action, state='round1', group='upstream', label=None):
        label = label or action + '-' + state + '-' + group
        out = self.job / 'execution' / label
        expected = 'context.json' if action == 'prepare' else 'result.json'
        identity = self.execution_identity(action, state, group)
        cached = self.cached_execution(out, expected, identity)
        if cached is not None:
            return cached
        # Fresh output directories also prevent stale native JSON/XML reports
        # from satisfying a failed retry within the container mount.
        run_label = label + '-' + uuid.uuid4().hex[:12]
        remote_out = self.local_remote + '/execution/' + run_label
        self.shell('mkdir -p ' + shlex.quote(remote_out))
        cname = 'niufang-sweflip-' + self.job.name + '-' + run_label
        argv = ['timeout', str(self.request.get('test_timeout', 1800) + 1500), 'docker', 'run', '--rm', '--init', '--name', cname,
                '--label', 'sweflip.owner=niufang', '--label', 'sweflip.job=' + self.job.name,
                '--cpus', str(self.request.get('cpus', 4)), '--memory', str(self.request.get('memory_gib', 16)) + 'g',
                '--pids-limit', '2048', '--network', 'bridge',
                '--security-opt', 'no-new-privileges',
                '--mount', 'type=bind,src=' + self.payload_remote + ',dst=/payload,readonly',
                '--mount', 'type=bind,src=' + remote_out + ',dst=/results',
                '--entrypoint', 'python3', self.image, '/payload/worker.py', action, '--state', state, '--group', group]
        if any(c.get('requires_docker_socket') for c in self.request.get('native_configs', [])):
            # Match the frozen official harness's testcontainers launch contract.
            at = argv.index('--network')
            argv[at + 1] = 'host'
            at = argv.index('--entrypoint')
            argv[at:at] = ['--mount', 'type=bind,src=/var/run/docker.sock,dst=/var/run/docker.sock',
                           '-e', 'TESTCONTAINERS_RYUK_DISABLED=true']
        process = subprocess.run(self.ssh + [shlex.join(argv)], capture_output=True, text=True, errors='replace',
                                 stdin=subprocess.DEVNULL,
                                 timeout=self.request.get('test_timeout', 1800) + 1550)
        out.mkdir(parents=True, exist_ok=True)
        (out / 'transport.log').write_text(process.stdout + '\n' + process.stderr, encoding='utf-8')
        files = [expected] if action in {'prepare', 'grade'} else ['result.json', 'stdout.txt', 'stderr.txt', 'parsed.json']
        if self.request.get('rebuild_argv'):
            files += [phase + '-rebuild' + suffix for phase in ['milestone', 'reference', 'grading']
                      for suffix in ['.json', '.stdout.log', '.stderr.log']]
        if self.request.get('construction_scope') == 'complete_workspace':
            files.insert(0, 'full-reference-assembly.json')
            files.append('original-completion-anchor-conflict.json')
            files.append('reference-reconciliation-anchor-conflict.json')
            files.insert(0, 'original-test-authority.json')
            files.insert(0, 'original-test-snapshot-authority.json')
            files.insert(0, 'original-contract-lifecycle-authority.json')
            files.insert(0, 'original-evolution-source-diagnostic.json')
            files.insert(0, 'original-test-item-authority.json')
            files.insert(0, 'original-dependency-authority.json')
            files.insert(0, 'original-completed-cargo-lock-authority.json')
            files.insert(0, 'original-pytest-config-authority.json')
            files.insert(0, 'original-generated-authority.json')
            files.insert(0, 'original-prepared-source-authority.json')
            files.insert(0, 'original-preservation-audit-authority.json')
            files.insert(0, 'original-test-identity-observations.json')
        if self.request.get('original_java_formatting'):
            files += ['original-spotless.json', 'original-spotless-apply.log',
                      'original-spotless-check.log', 'mandatory-spotless-check.json',
                      'mandatory-spotless-check-process.stdout.log',
                      'mandatory-spotless-check-process.stderr.log']
        if action == 'test':
            files += ['original-test-sha256.json', 'native-abort.json', 'native-identity-collisions.json', 'native-selection.json',
                      'original-test-identity-observations.json']
        if self.request.get('runtime_compatibility'):
            files.append('runtime-compatibility.json')
        if action == 'test' and group == 'upstream':
            files.append('failed-test-context.json')
        if action == 'prepare' and self.request['kind'] == 'milestone':
            files += ['stage-' + s['id'] + '.patch' for s in self.request.get('stage_chain', [])]
        missing_expected = None
        # Fetch only artifacts that exist, using one metadata request instead
        # of a separate SSH handshake for every optional absent diagnostic.
        inventory = subprocess.run(self.ssh + [shlex.join(['find', remote_out, '-maxdepth', '1', '-type', 'f', '-printf', '%f\n'])],
                                   capture_output=True, text=True, timeout=45)
        available = set(inventory.stdout.splitlines()) if inventory.returncode == 0 else None
        if action == 'test' and available is not None:
            import re
            # Preserve each native plan's exact report, including the first
            # compiler failure before later combined-output truncation.
            files += sorted(name for name in available if re.fullmatch(r'native-\d+\.json', name))
        for name in files:
            if available is not None and name not in available and name != expected:
                continue
            incoming = out / ('.' + name + '.incoming')
            copy = subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', self.host + ':' + remote_out + '/' + name,
                                   str(incoming)], capture_output=True, timeout=120)
            if copy.returncode == 0:
                incoming.replace(out / name)
            if name == expected and copy.returncode:
                fallback_incoming = out / '.result.json.incoming'
                fallback = subprocess.run(['scp', '-q', '-o', 'BatchMode=yes', self.host + ':' + remote_out + '/result.json',
                                   str(fallback_incoming)], capture_output=True, timeout=120)
                if fallback.returncode == 0:
                    fallback_incoming.replace(out / 'result.json')
                detail = (out / 'result.json').read_text(encoding='utf-8') if fallback.returncode == 0 else process.stderr[-1500:]
                # Fetch the remaining diagnostics before reporting failure.
                # Preparation failures commonly precede context creation.
                missing_expected = 'Worker produced no ' + expected + ': ' + label + ': ' + detail[:4000]
        if missing_expected:
            raise RuntimeError(missing_expected)
        result = json.loads((out / expected).read_text(encoding='utf-8'))
        (out / 'execution-identity.json').write_text(json.dumps({'sha256': identity,
            'remote_output': remote_out, 'inputs': self.execution_inputs}, indent=2), encoding='utf-8')
        if action != 'prepare' and not result.get('ok'):
            # Keep the complete failed record for repair rather than misclassifying it as P2F.
            return result
        if process.returncode:
            raise RuntimeError('Worker failed: ' + str(result)[:2000])
        return result
